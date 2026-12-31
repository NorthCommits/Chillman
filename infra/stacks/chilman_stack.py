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
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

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
                "CHILMAN_MODEL_ID": model_id,
                "CHILMAN_MODEL_REGION": model_region,
                "CHILMAN_MAIN_TABLE": main_table.table_name,
                "CHILMAN_KEYS_TABLE": keys_table.table_name,
                "CHILMAN_KMS_KEY_ID": user_key.key_arn,
                "CHILMAN_ARCHIVE_KMS_KEY_ID": archive_key.key_arn,
                "CHILMAN_ARCHIVE_BUCKET": archive_bucket.bucket_name,
                "CHILMAN_HASH_SECRET_PARAMETER": hash_secret_parameter,
                "CHILMAN_LOG_FILE": "",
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
        function.add_to_role_policy(
            iam.PolicyStatement(
                actions=["ssm:GetParameter"],
                resources=[
                    self.format_arn(
                        service="ssm",
                        resource="parameter",
                        resource_name=hash_secret_parameter.lstrip("/"),
                    )
                ],
            )
        )

        http_api = apigw.HttpApi(
            self,
            "HttpApi",
            default_integration=apigw_integrations.HttpLambdaIntegration(
                "LambdaIntegration", handler=function
            ),
        )
        default_stage = http_api.default_stage.node.default_child
        default_stage.default_route_settings = apigw.CfnStage.RouteSettingsProperty(
            throttling_rate_limit=API_THROTTLE_RATE_PER_SECOND,
            throttling_burst_limit=API_THROTTLE_BURST,
        )

        self.main_table = main_table
        self.keys_table = keys_table
        self.user_key = user_key
        self.archive_key = archive_key
        self.archive_bucket = archive_bucket
        self.function = function
        self.function_log_group = log_group
        self.http_api = http_api
