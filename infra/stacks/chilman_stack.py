from aws_cdk import Duration, RemovalPolicy, Stack
from aws_cdk import aws_apigatewayv2 as apigw
from aws_cdk import aws_apigatewayv2_integrations as apigw_integrations
from aws_cdk import aws_dynamodb as dynamodb
from aws_cdk import aws_iam as iam
from aws_cdk import aws_kms as kms
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_logs as logs
from aws_cdk import aws_s3 as s3
from constructs import Construct

LAMBDA_TIMEOUT_SECONDS = 28
ARCHIVE_RETENTION_DAYS = 365
LOG_RETENTION_DAYS = logs.RetentionDays.ONE_MONTH
API_THROTTLE_RATE_PER_SECOND = 50
API_THROTTLE_BURST = 100
PLAYGROUND_ROUTE_KEY = "POST /v1/playground/run"
PLAYGROUND_THROTTLE_RATE_PER_SECOND = 2
PLAYGROUND_THROTTLE_BURST = 5
PLAYGROUND_IP_LIMIT_PER_MINUTE = 5
PLAYGROUND_IP_LIMIT_PER_DAY = 30
PLAYGROUND_MODEL_LIMIT_PER_DAY = 300


class ChilmanStack(Stack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        code_asset_path: str,
        model_id: str,
        hash_secret_parameter: str,
        model_region: str,
        provider: str = "openai_compatible",
        llm_base_url: str | None = None,
        llm_api_key_parameter: str | None = None,
        web_origin: str | None = None,
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)
        if provider not in ("openai_compatible", "bedrock"):
            raise ValueError(f"unknown provider: {provider}")
        if provider == "openai_compatible" and (not llm_base_url or not llm_api_key_parameter):
            raise ValueError(
                "openai_compatible provider requires llm_base_url and llm_api_key_parameter"
            )

        main_table = dynamodb.Table(
            self,
            "MainTable",
            partition_key=dynamodb.Attribute(name="pk", type=dynamodb.AttributeType.STRING),
            sort_key=dynamodb.Attribute(name="sk", type=dynamodb.AttributeType.STRING),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            time_to_live_attribute="ttl",
            point_in_time_recovery_specification=dynamodb.PointInTimeRecoverySpecification(
                point_in_time_recovery_enabled=True,
            ),
            removal_policy=RemovalPolicy.RETAIN,
        )
        main_table.add_global_secondary_index(
            index_name="user-time-index",
            partition_key=dynamodb.Attribute(name="gsi_pk", type=dynamodb.AttributeType.STRING),
            sort_key=dynamodb.Attribute(name="gsi_sk", type=dynamodb.AttributeType.STRING),
            projection_type=dynamodb.ProjectionType.ALL,
        )

        keys_table = dynamodb.Table(
            self,
            "KeysTable",
            partition_key=dynamodb.Attribute(name="pk", type=dynamodb.AttributeType.STRING),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            point_in_time_recovery_specification=dynamodb.PointInTimeRecoverySpecification(
                point_in_time_recovery_enabled=False,
            ),
            removal_policy=RemovalPolicy.RETAIN,
        )

        user_key = kms.Key(
            self,
            "UserDataKey",
            enable_key_rotation=True,
            description="Wraps per-user data keys for Chilman token vault",
            removal_policy=RemovalPolicy.RETAIN,
        )
        archive_key = kms.Key(
            self,
            "ArchiveKey",
            enable_key_rotation=True,
            description="Encrypts the Chilman sealed archive",
            removal_policy=RemovalPolicy.RETAIN,
        )

        archive_bucket = s3.Bucket(
            self,
            "ArchiveBucket",
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            encryption=s3.BucketEncryption.KMS,
            encryption_key=archive_key,
            lifecycle_rules=[
                s3.LifecycleRule(expiration=Duration.days(ARCHIVE_RETENTION_DAYS)),
            ],
            removal_policy=RemovalPolicy.RETAIN,
            enforce_ssl=True,
            versioned=False,
        )

        log_group = logs.LogGroup(
            self,
            "ProxyFunctionLogs",
            retention=LOG_RETENTION_DAYS,
            removal_policy=RemovalPolicy.RETAIN,
        )

        function = lambda_.Function(
            self,
            "ProxyFunction",
            runtime=lambda_.Runtime.PYTHON_3_13,
            handler="app.lambda_handler.handler",
            code=lambda_.Code.from_asset(code_asset_path),
            timeout=Duration.seconds(LAMBDA_TIMEOUT_SECONDS),
            memory_size=512,
            log_group=log_group,
            environment={
                "CHILMAN_MODEL_PROVIDER": provider,
                "CHILMAN_MODEL_ID": model_id,
                "CHILMAN_MODEL_REGION": model_region,
                "CHILMAN_MAIN_TABLE": main_table.table_name,
                "CHILMAN_KEYS_TABLE": keys_table.table_name,
                "CHILMAN_KMS_KEY_ID": user_key.key_arn,
                "CHILMAN_ARCHIVE_KMS_KEY_ID": archive_key.key_arn,
                "CHILMAN_ARCHIVE_BUCKET": archive_bucket.bucket_name,
                "CHILMAN_HASH_SECRET_PARAMETER": hash_secret_parameter,
                "CHILMAN_LLM_BASE_URL": llm_base_url or "",
                "CHILMAN_LLM_API_KEY_PARAMETER": llm_api_key_parameter or "",
                "CHILMAN_LOG_FILE": "",
                "CHILMAN_PLAYGROUND_IP_LIMIT_PER_MINUTE": str(
                    PLAYGROUND_IP_LIMIT_PER_MINUTE
                ),
                "CHILMAN_PLAYGROUND_IP_LIMIT_PER_DAY": str(
                    PLAYGROUND_IP_LIMIT_PER_DAY
                ),
                "CHILMAN_PLAYGROUND_MODEL_LIMIT_PER_DAY": str(
                    PLAYGROUND_MODEL_LIMIT_PER_DAY
                ),
            },
        )

        main_table.grant_read_write_data(function)
        keys_table.grant_read_write_data(function)
        user_key.grant_encrypt_decrypt(function)

        function.add_to_role_policy(
            iam.PolicyStatement(
                actions=["kms:Encrypt", "kms:GenerateDataKey"],
                resources=[archive_key.key_arn],
            )
        )
        function.add_to_role_policy(
            iam.PolicyStatement(
                actions=["s3:PutObject"],
                resources=[f"{archive_bucket.bucket_arn}/*"],
            )
        )
        if provider == "bedrock":
            model_arn = self.format_arn(
                service="bedrock",
                region=model_region,
                account="",
                resource="foundation-model",
                resource_name=model_id,
            )
            function.add_to_role_policy(
                iam.PolicyStatement(
                    actions=["bedrock:InvokeModel"],
                    resources=[model_arn],
                )
            )

        ssm_parameter_names = [hash_secret_parameter]
        if provider == "openai_compatible" and llm_api_key_parameter:
            ssm_parameter_names.append(llm_api_key_parameter)
        function.add_to_role_policy(
            iam.PolicyStatement(
                actions=["ssm:GetParameter"],
                resources=[
                    self.format_arn(
                        service="ssm",
                        resource="parameter",
                        resource_name=name.lstrip("/"),
                    )
                    for name in ssm_parameter_names
                ],
            )
        )

        lambda_integration = apigw_integrations.HttpLambdaIntegration(
            "LambdaIntegration", handler=function
        )
        cors_preflight = (
            apigw.CorsPreflightOptions(
                allow_origins=[web_origin],
                allow_methods=[apigw.CorsHttpMethod.POST],
                allow_headers=["content-type"],
            )
            if web_origin
            else None
        )
        http_api = apigw.HttpApi(
            self,
            "HttpApi",
            default_integration=lambda_integration,
            cors_preflight=cors_preflight,
        )
        playground_routes = http_api.add_routes(
            path="/v1/playground/run",
            methods=[apigw.HttpMethod.POST],
            integration=lambda_integration,
        )
        playground_route_cfn = playground_routes[0].node.default_child
        default_stage = http_api.default_stage.node.default_child
        default_stage.default_route_settings = apigw.CfnStage.RouteSettingsProperty(
            throttling_rate_limit=API_THROTTLE_RATE_PER_SECOND,
            throttling_burst_limit=API_THROTTLE_BURST,
        )
        default_stage.add_property_override(
            f"RouteSettings.{PLAYGROUND_ROUTE_KEY}",
            {
                "ThrottlingRateLimit": PLAYGROUND_THROTTLE_RATE_PER_SECOND,
                "ThrottlingBurstLimit": PLAYGROUND_THROTTLE_BURST,
            },
        )
        default_stage.add_depends_on(playground_route_cfn)

        self.main_table = main_table
        self.keys_table = keys_table
        self.user_key = user_key
        self.archive_key = archive_key
        self.archive_bucket = archive_bucket
        self.function = function
        self.function_log_group = log_group
        self.http_api = http_api
