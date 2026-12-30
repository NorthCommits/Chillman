import os
from pathlib import Path

import aws_cdk as cdk

from stacks.chilman_stack import ChilmanStack

INFRA_DIR = Path(__file__).resolve().parent
BUILD_DIR = INFRA_DIR.parent / "backend" / "build" / "lambda"

STACK_REGION = "ap-south-1"
DEFAULT_MODEL_ID = "openai.gpt-oss-20b-1:0"
DEFAULT_PARAMETER = "/chilman/hash_secret"

app = cdk.App()
ChilmanStack(
    app,
    "ChilmanStack",
    code_asset_path=str(BUILD_DIR),
    model_id=os.environ.get("CHILMAN_MODEL_ID", DEFAULT_MODEL_ID),
    model_region=os.environ.get("CHILMAN_MODEL_REGION", STACK_REGION),
    hash_secret_parameter=os.environ.get("CHILMAN_HASH_SECRET_PARAMETER", DEFAULT_PARAMETER),
    env=cdk.Environment(
        account=os.environ.get("CDK_DEFAULT_ACCOUNT"),
        region=STACK_REGION,
    ),
)
app.synth()
