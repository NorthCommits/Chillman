import boto3

from app.core.settings import Settings


def create_session(settings: Settings) -> boto3.Session:
    if settings.aws_profile:
        return boto3.Session(
            profile_name=settings.aws_profile,
            region_name=settings.aws_region,
        )
    return boto3.Session(region_name=settings.aws_region)
