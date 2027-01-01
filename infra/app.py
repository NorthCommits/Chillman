import os
from pathlib import Path

import aws_cdk as cdk

from stacks.chilman_stack import ChilmanStack
from stacks.web_stack import ChilmanWebStack

INFRA_DIR = Path(__file__).resolve().parent
BUILD_DIR = INFRA_DIR.parent / "backend" / "build" / "lambda"
WEB_DIST_DIR = INFRA_DIR.parent / "frontend" / "dist"

STACK_REGION = "ap-south-1"
DEFAULT_PROVIDER = "openai_compatible"
DEFAULT_BEDROCK_MODEL_ID = "openai.gpt-oss-20b-1:0"
DEFAULT_OPENAI_COMPAT_MODEL_ID = "openai/gpt-oss-20b"
DEFAULT_OPENAI_COMPAT_BASE_URL = "https://api.groq.com/openai/v1"
DEFAULT_LLM_API_KEY_PARAMETER = "/chilman/llm_api_key"
DEFAULT_HASH_SECRET_PARAMETER = "/chilman/hash_secret"

provider = os.environ.get("CHILMAN_MODEL_PROVIDER", DEFAULT_PROVIDER)
default_model_id = DEFAULT_BEDROCK_MODEL_ID if provider == "bedrock" else DEFAULT_OPENAI_COMPAT_MODEL_ID
model_id = os.environ.get("CHILMAN_MODEL_ID", default_model_id)
model_region = os.environ.get("CHILMAN_MODEL_REGION", STACK_REGION)
hash_secret_parameter = os.environ.get("CHILMAN_HASH_SECRET_PARAMETER", DEFAULT_HASH_SECRET_PARAMETER)
llm_base_url = os.environ.get(
    "CHILMAN_LLM_BASE_URL",
    DEFAULT_OPENAI_COMPAT_BASE_URL if provider == "openai_compatible" else None,
)
llm_api_key_parameter = os.environ.get(
    "CHILMAN_LLM_API_KEY_PARAMETER",
    DEFAULT_LLM_API_KEY_PARAMETER if provider == "openai_compatible" else None,
)

app = cdk.App()
env = cdk.Environment(
    account=os.environ.get("CDK_DEFAULT_ACCOUNT"),
    region=STACK_REGION,
)

web_origin: str | None = None
if WEB_DIST_DIR.exists():
    web_stack = ChilmanWebStack(
        app,
        "ChilmanWebStack",
        dist_path=str(WEB_DIST_DIR),
        env=env,
    )
    web_origin = f"https://{web_stack.distribution.domain_name}"

ChilmanStack(
    app,
    "ChilmanStack",
    code_asset_path=str(BUILD_DIR),
    model_id=model_id,
    model_region=model_region,
    hash_secret_parameter=hash_secret_parameter,
    provider=provider,
    llm_base_url=llm_base_url,
    llm_api_key_parameter=llm_api_key_parameter,
    web_origin=web_origin,
    env=env,
)
app.synth()
