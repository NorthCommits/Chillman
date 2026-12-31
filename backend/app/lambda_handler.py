import os

import boto3
from mangum import Mangum


def _load_parameter(parameter_name_env: str, target_env: str) -> None:
    parameter_name = os.environ.get(parameter_name_env)
    if not parameter_name:
        return
    region = os.environ.get("AWS_REGION", "ap-south-1")
    ssm = boto3.client("ssm", region_name=region)
    response = ssm.get_parameter(Name=parameter_name, WithDecryption=True)
    os.environ[target_env] = response["Parameter"]["Value"]


def _load_secrets_from_ssm() -> None:
    _load_parameter("CHILMAN_HASH_SECRET_PARAMETER", "CHILMAN_HASH_SECRET")
    _load_parameter("CHILMAN_LLM_API_KEY_PARAMETER", "CHILMAN_LLM_API_KEY")


_load_secrets_from_ssm()

from app.main import create_app  # noqa: E402

handler = Mangum(create_app(), lifespan="off")
