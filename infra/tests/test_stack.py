import json

import aws_cdk as cdk
import pytest
from aws_cdk.assertions import Match, Template

from stacks.chilman_stack import ChilmanStack


@pytest.fixture(scope="module")
def code_asset(tmp_path_factory) -> str:
    asset = tmp_path_factory.mktemp("lambda-asset")
    (asset / "app").mkdir()
    (asset / "app" / "__init__.py").write_text("")
    (asset / "app" / "lambda_handler.py").write_text("def handler(event, context): return {}\n")
    return str(asset)


@pytest.fixture(scope="module")
def template(code_asset) -> Template:
    app = cdk.App()
    stack = ChilmanStack(
        app,
        "TestStack",
        code_asset_path=code_asset,
        model_id="openai.gpt-oss-20b-1:0",
        hash_secret_parameter="/chilman/hash_secret",
        model_region="ap-south-1",
        provider="bedrock",
        env=cdk.Environment(account="111111111111", region="ap-south-1"),
    )
    return Template.from_stack(stack)


@pytest.fixture(scope="module")
def us_west_template(code_asset) -> Template:
    app = cdk.App()
    stack = ChilmanStack(
        app,
        "UsWestStack",
        code_asset_path=code_asset,
        model_id="openai.gpt-oss-20b-1:0",
        hash_secret_parameter="/chilman/hash_secret",
        model_region="us-west-2",
        provider="bedrock",
        env=cdk.Environment(account="111111111111", region="ap-south-1"),
    )
    return Template.from_stack(stack)


@pytest.fixture(scope="module")
def openai_template(code_asset) -> Template:
    app = cdk.App()
    stack = ChilmanStack(
        app,
        "OpenAIStack",
        code_asset_path=code_asset,
        model_id="openai/gpt-oss-20b",
        hash_secret_parameter="/chilman/hash_secret",
        model_region="ap-south-1",
        provider="openai_compatible",
        llm_base_url="https://llm.example/v1",
        llm_api_key_parameter="/chilman/llm_api_key",
        env=cdk.Environment(account="111111111111", region="ap-south-1"),
    )
    return Template.from_stack(stack)


def _keys_table(template: Template) -> dict:
    tables = template.find_resources("AWS::DynamoDB::Table")
    for resource in tables.values():
        if resource["Properties"].get("KeySchema") == [{"AttributeName": "pk", "KeyType": "HASH"}]:
            return resource
    raise AssertionError("keys table not found")


def _lambda_role_policy_actions(template: Template) -> set[str]:
    actions: set[str] = set()
    policies = template.find_resources("AWS::IAM::Policy")
    for resource in policies.values():
        for statement in resource["Properties"]["PolicyDocument"]["Statement"]:
            action = statement.get("Action")
            if isinstance(action, str):
                actions.add(action)
            elif isinstance(action, list):
                for inner in action:
                    if isinstance(inner, str):
                        actions.add(inner)
    return actions


def test_keys_table_point_in_time_recovery_is_off(template: Template) -> None:
    keys = _keys_table(template)
    spec = keys["Properties"].get("PointInTimeRecoverySpecification")
    if spec is not None:
        assert spec.get("PointInTimeRecoveryEnabled") is False


def test_main_table_has_ttl_and_gsi(template: Template) -> None:
    template.has_resource_properties(
        "AWS::DynamoDB::Table",
        {
            "TimeToLiveSpecification": {"AttributeName": "ttl", "Enabled": True},
            "GlobalSecondaryIndexes": Match.array_with(
                [
                    Match.object_like(
                        {
                            "IndexName": "user-time-index",
                            "Projection": {"ProjectionType": "ALL"},
                        }
                    )
                ]
            ),
        },
    )


def test_lambda_role_has_no_s3_get_object(template: Template) -> None:
    actions = _lambda_role_policy_actions(template)
    assert "s3:GetObject" not in actions
    assert "s3:*" not in actions


def test_lambda_role_cannot_decrypt_archive_key(template: Template) -> None:
    policies = template.find_resources("AWS::IAM::Policy")
    archive_keys = template.find_resources("AWS::KMS::Key")
    archive_logical_ids = [
        logical_id
        for logical_id, resource in archive_keys.items()
        if "archive" in resource["Properties"].get("Description", "").lower()
    ]
    assert archive_logical_ids, "archive KMS key not found"
    archive_id = archive_logical_ids[0]

    for resource in policies.values():
        document = resource["Properties"]["PolicyDocument"]
        for statement in document["Statement"]:
            actions = statement.get("Action")
            if isinstance(actions, str):
                actions = [actions]
            if actions and any("kms:Decrypt" == a for a in actions):
                resources_field = statement.get("Resource")
                if not isinstance(resources_field, list):
                    resources_field = [resources_field]
                rendered = json.dumps(resources_field)
                assert archive_id not in rendered, (
                    f"Lambda policy grants kms:Decrypt on archive key {archive_id}: {statement}"
                )


def test_lambda_timeout_is_28_seconds(template: Template) -> None:
    template.has_resource_properties("AWS::Lambda::Function", {"Timeout": 28})


def test_lambda_handler_is_isolated(template: Template) -> None:
    template.has_resource_properties(
        "AWS::Lambda::Function", {"Handler": "app.lambda_handler.handler"}
    )


def test_archive_bucket_blocks_public_and_has_lifecycle(template: Template) -> None:
    template.has_resource_properties(
        "AWS::S3::Bucket",
        {
            "PublicAccessBlockConfiguration": {
                "BlockPublicAcls": True,
                "BlockPublicPolicy": True,
                "IgnorePublicAcls": True,
                "RestrictPublicBuckets": True,
            },
            "LifecycleConfiguration": {
                "Rules": Match.array_with(
                    [Match.object_like({"ExpirationInDays": 365, "Status": "Enabled"})]
                )
            },
        },
    )


def test_lambda_env_names_ssm_parameter(template: Template) -> None:
    template.has_resource_properties(
        "AWS::Lambda::Function",
        {
            "Environment": {
                "Variables": Match.object_like(
                    {"CHILMAN_HASH_SECRET_PARAMETER": "/chilman/hash_secret"}
                )
            }
        },
    )


def test_default_stage_has_throttle(template: Template) -> None:
    stages = template.find_resources("AWS::ApiGatewayV2::Stage")
    default_stages = [
        resource for resource in stages.values()
        if resource["Properties"].get("StageName") == "$default"
    ]
    assert len(default_stages) == 1
    settings = default_stages[0]["Properties"].get("DefaultRouteSettings")
    assert settings is not None
    assert settings["ThrottlingRateLimit"] > 0
    assert settings["ThrottlingBurstLimit"] > 0
    extra_stages = [
        name for name, resource in stages.items()
        if resource["Properties"].get("StageName") != "$default"
    ]
    assert not extra_stages, f"unexpected extra stages: {extra_stages}"


def test_bedrock_invoke_is_scoped_to_model_arn(template: Template) -> None:
    policies = template.find_resources("AWS::IAM::Policy")
    for resource in policies.values():
        for statement in resource["Properties"]["PolicyDocument"]["Statement"]:
            actions = statement.get("Action")
            if actions == "bedrock:InvokeModel" or (
                isinstance(actions, list) and "bedrock:InvokeModel" in actions
            ):
                resources_field = statement["Resource"]
                rendered = json.dumps(resources_field)
                assert "*" not in rendered.replace('"*"', ""), rendered
                assert "foundation-model/openai.gpt-oss-20b-1:0" in rendered
                assert "ap-south-1" in rendered
                return
    raise AssertionError("bedrock:InvokeModel statement not found")


def test_bedrock_arn_uses_configured_model_region(us_west_template: Template) -> None:
    policies = us_west_template.find_resources("AWS::IAM::Policy")
    for resource in policies.values():
        for statement in resource["Properties"]["PolicyDocument"]["Statement"]:
            actions = statement.get("Action")
            if actions == "bedrock:InvokeModel" or (
                isinstance(actions, list) and "bedrock:InvokeModel" in actions
            ):
                rendered = json.dumps(statement["Resource"])
                assert "us-west-2" in rendered
                assert "ap-south-1" not in rendered
                return
    raise AssertionError("bedrock:InvokeModel statement not found")


def test_us_west_template_passes_model_region_env(us_west_template: Template) -> None:
    us_west_template.has_resource_properties(
        "AWS::Lambda::Function",
        {"Environment": {"Variables": Match.object_like({"CHILMAN_MODEL_REGION": "us-west-2"})}},
    )


def test_lambda_has_explicit_log_group_with_30_day_retention(template: Template) -> None:
    log_groups = template.find_resources(
        "AWS::Logs::LogGroup", {"Properties": {"RetentionInDays": 30}}
    )
    assert len(log_groups) == 1, (
        f"expected one 30-day log group, found {list(log_groups.keys())}"
    )
    log_group_logical_id = next(iter(log_groups))

    functions = template.find_resources("AWS::Lambda::Function")
    assert functions, "no Lambda function in template"
    for resource in functions.values():
        logging_config = resource["Properties"].get("LoggingConfig")
        assert logging_config is not None, "Lambda is missing LoggingConfig"
        referenced = json.dumps(logging_config.get("LogGroup"))
        assert log_group_logical_id in referenced, (
            f"Lambda LoggingConfig does not reference {log_group_logical_id}: {logging_config}"
        )


def test_no_deprecated_log_retention_custom_resource(template: Template) -> None:
    deprecated = template.find_resources("Custom::LogRetention")
    assert not deprecated, (
        f"deprecated logRetention custom resource present: {list(deprecated.keys())}"
    )


def _ssm_parameter_resource_names(template: Template) -> list[str]:
    names: list[str] = []
    for resource in template.find_resources("AWS::IAM::Policy").values():
        for statement in resource["Properties"]["PolicyDocument"]["Statement"]:
            actions = statement.get("Action")
            action_list = [actions] if isinstance(actions, str) else (actions or [])
            if "ssm:GetParameter" not in action_list:
                continue
            resources_field = statement.get("Resource")
            if not isinstance(resources_field, list):
                resources_field = [resources_field]
            names.extend(json.dumps(item) for item in resources_field)
    return names


def test_openai_provider_has_no_bedrock_policy(openai_template: Template) -> None:
    actions = _lambda_role_policy_actions(openai_template)
    assert "bedrock:InvokeModel" not in actions
    assert "bedrock:*" not in actions


def test_openai_provider_ssm_covers_both_parameters(openai_template: Template) -> None:
    rendered = _ssm_parameter_resource_names(openai_template)
    assert any("hash_secret" in item for item in rendered)
    assert any("llm_api_key" in item for item in rendered)


def test_bedrock_provider_ssm_only_covers_hash_secret(template: Template) -> None:
    rendered = _ssm_parameter_resource_names(template)
    assert any("hash_secret" in item for item in rendered)
    assert not any("llm_api_key" in item for item in rendered)


def test_playground_route_exists(template: Template) -> None:
    routes = template.find_resources("AWS::ApiGatewayV2::Route")
    keys = [resource["Properties"].get("RouteKey") for resource in routes.values()]
    assert "POST /v1/playground/run" in keys


def test_default_stage_has_per_route_playground_throttle(template: Template) -> None:
    stages = template.find_resources("AWS::ApiGatewayV2::Stage")
    default_stages = [
        resource for resource in stages.values()
        if resource["Properties"].get("StageName") == "$default"
    ]
    assert len(default_stages) == 1
    route_settings = default_stages[0]["Properties"].get("RouteSettings")
    assert route_settings is not None
    entry = route_settings.get("POST /v1/playground/run")
    assert entry is not None
    assert entry["ThrottlingRateLimit"] == 2
    assert entry["ThrottlingBurstLimit"] == 5


def test_default_stage_depends_on_playground_route(template: Template) -> None:
    routes = template.find_resources("AWS::ApiGatewayV2::Route")
    playground_route_ids = [
        logical_id
        for logical_id, resource in routes.items()
        if resource["Properties"].get("RouteKey") == "POST /v1/playground/run"
    ]
    assert len(playground_route_ids) == 1
    route_logical_id = playground_route_ids[0]

    stages = template.find_resources("AWS::ApiGatewayV2::Stage")
    default_stages = [
        resource for resource in stages.values()
        if resource["Properties"].get("StageName") == "$default"
    ]
    assert len(default_stages) == 1
    depends_on = default_stages[0].get("DependsOn")
    assert depends_on is not None, "default stage has no DependsOn"
    if isinstance(depends_on, str):
        depends_on = [depends_on]
    assert route_logical_id in depends_on, (
        f"default stage DependsOn {depends_on} does not include {route_logical_id}"
    )


@pytest.fixture(scope="module")
def cors_template(code_asset) -> Template:
    app = cdk.App()
    stack = ChilmanStack(
        app,
        "CorsStack",
        code_asset_path=code_asset,
        model_id="openai.gpt-oss-20b-1:0",
        hash_secret_parameter="/chilman/hash_secret",
        model_region="ap-south-1",
        provider="bedrock",
        web_origin="https://example.com",
        env=cdk.Environment(account="111111111111", region="ap-south-1"),
    )
    return Template.from_stack(stack)


def test_http_api_has_cors_for_given_web_origin(cors_template: Template) -> None:
    cors_template.has_resource_properties(
        "AWS::ApiGatewayV2::Api",
        {
            "CorsConfiguration": Match.object_like(
                {
                    "AllowOrigins": ["https://example.com"],
                    "AllowMethods": Match.array_with(["POST"]),
                    "AllowHeaders": Match.array_with(["content-type"]),
                }
            )
        },
    )


def test_http_api_has_no_cors_without_web_origin(template: Template) -> None:
    apis = template.find_resources("AWS::ApiGatewayV2::Api")
    assert apis, "no HttpApi in template"
    for resource in apis.values():
        assert "CorsConfiguration" not in resource["Properties"], (
            f"HttpApi has CorsConfiguration when web_origin is None: {resource['Properties']}"
        )


def test_openai_provider_lambda_env_names_llm_fields(openai_template: Template) -> None:
    openai_template.has_resource_properties(
        "AWS::Lambda::Function",
        {
            "Environment": {
                "Variables": Match.object_like(
                    {
                        "CHILMAN_MODEL_PROVIDER": "openai_compatible",
                        "CHILMAN_LLM_BASE_URL": "https://llm.example/v1",
                        "CHILMAN_LLM_API_KEY_PARAMETER": "/chilman/llm_api_key",
                    }
                )
            }
        },
    )




def test_lambda_env_names_playground_throttle_defaults(template: Template) -> None:
    template.has_resource_properties(
        "AWS::Lambda::Function",
        {
            "Environment": {
                "Variables": Match.object_like(
                    {
                        "CHILMAN_PLAYGROUND_IP_LIMIT_PER_MINUTE": "5",
                        "CHILMAN_PLAYGROUND_IP_LIMIT_PER_DAY": "30",
                        "CHILMAN_PLAYGROUND_MODEL_LIMIT_PER_DAY": "300",
                    }
                )
            }
        },
    )
