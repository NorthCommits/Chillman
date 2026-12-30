import os

import boto3
from mangum import Mangum


def _load_hash_secret_from_ssm() -> None:
    parameter_name = os.environ.get("CHILMAN_HASH_SECRET_PARAMETER")
    if not parameter_name:
        return
    region = os.environ.get("AWS_REGION", "ap-south-1")
    ssm = boto3.client("ssm", region_name=region)
    response = ssm.get_parameter(Name=parameter_name, WithDecryption=True)
    os.environ["CHILMAN_HASH_SECRET"] = response["Parameter"]["Value"]


_load_hash_secret_from_ssm()

from app.main import create_app  # noqa: E402

handler = Mangum(create_app(), lifespan="off")
