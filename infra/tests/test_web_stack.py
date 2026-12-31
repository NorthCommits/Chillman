from pathlib import Path

import aws_cdk as cdk
import pytest
from aws_cdk.assertions import Match, Template


@pytest.fixture(scope="module")
def web_dist(tmp_path_factory) -> str:
    dist = tmp_path_factory.mktemp("web-dist")
    (dist / "index.html").write_text("<!doctype html><title>x</title>")
    assets = dist / "assets"
    assets.mkdir()
    (assets / "app.js").write_text("console.log('x')")
    return str(dist)


@pytest.fixture(scope="module")
def web_template(web_dist) -> Template:
    from stacks.web_stack import ChilmanWebStack

    app = cdk.App()
    stack = ChilmanWebStack(
        app,
        "WebStack",
        dist_path=web_dist,
        env=cdk.Environment(account="111111111111", region="ap-south-1"),
    )
    return Template.from_stack(stack)


def test_site_bucket_blocks_all_public_access(web_template: Template) -> None:
    web_template.has_resource_properties(
        "AWS::S3::Bucket",
        {
            "PublicAccessBlockConfiguration": {
                "BlockPublicAcls": True,
                "BlockPublicPolicy": True,
                "IgnorePublicAcls": True,
                "RestrictPublicBuckets": True,
            },
        },
    )


def test_origin_access_control_is_present(web_template: Template) -> None:
    oacs = web_template.find_resources("AWS::CloudFront::OriginAccessControl")
    assert oacs, "no OriginAccessControl resource found"


def test_distribution_origin_uses_origin_access_control(web_template: Template) -> None:
    distributions = web_template.find_resources("AWS::CloudFront::Distribution")
    assert distributions, "no CloudFront distribution found"
    for resource in distributions.values():
        origins = resource["Properties"]["DistributionConfig"]["Origins"]
        assert any(origin.get("OriginAccessControlId") for origin in origins), (
            f"no origin has OriginAccessControlId: {origins}"
        )


def test_distribution_default_root_object_is_index_html(web_template: Template) -> None:
    web_template.has_resource_properties(
        "AWS::CloudFront::Distribution",
        {"DistributionConfig": Match.object_like({"DefaultRootObject": "index.html"})},
    )


def test_distribution_maps_404_to_index_html_200(web_template: Template) -> None:
    web_template.has_resource_properties(
        "AWS::CloudFront::Distribution",
        {
            "DistributionConfig": Match.object_like(
                {
                    "CustomErrorResponses": Match.array_with(
                        [
                            Match.object_like(
                                {
                                    "ErrorCode": 404,
                                    "ResponseCode": 200,
                                    "ResponsePagePath": "/index.html",
                                }
                            )
                        ]
                    )
                }
            )
        },
    )


def test_distribution_maps_403_to_index_html_200(web_template: Template) -> None:
    web_template.has_resource_properties(
        "AWS::CloudFront::Distribution",
        {
            "DistributionConfig": Match.object_like(
                {
                    "CustomErrorResponses": Match.array_with(
                        [
                            Match.object_like(
                                {
                                    "ErrorCode": 403,
                                    "ResponseCode": 200,
                                    "ResponsePagePath": "/index.html",
                                }
                            )
                        ]
                    )
                }
            )
        },
    )


def test_site_url_output_is_published(web_template: Template) -> None:
    outputs = web_template.find_outputs("*")
    assert outputs, "no outputs found"
    site_outputs = [
        name
        for name, output in outputs.items()
        if "SiteUrl" in name or "siteurl" in name.lower()
    ]
    assert site_outputs, f"no SiteUrl output found; outputs={list(outputs)}"
    output = outputs[site_outputs[0]]
    rendered = str(output.get("Value"))
    assert "DomainName" in rendered or "domain_name" in rendered.lower()
