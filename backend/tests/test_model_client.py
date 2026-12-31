import pytest
from botocore.exceptions import ClientError, ConnectTimeoutError, ReadTimeoutError

from app.core.errors import ModelFailedError, ModelTimeoutError
from app.llm.client import BedrockModelClient, ChatMessage

MODEL_ID = "openai.gpt-oss-20b-1:0"
PROMPT = "synthetic prompt ABCPE1234F"
REASONING = {"reasoningContent": {"reasoningText": {"text": "hidden thoughts"}}}


class FakeBedrockClient:
    def __init__(self, response=None, raises=None):
        self._response = response
        self._raises = raises
        self.calls: list[dict] = []

    def converse(self, **kwargs):
        self.calls.append(kwargs)
        if self._raises:
            raise self._raises
        return self._response


class FakeSession:
    def __init__(self):
        self.requests: list[dict] = []

    def client(self, service_name, config, region_name=None):
        self.requests.append(
            {"service": service_name, "config": config, "region_name": region_name}
        )
        return FakeBedrockClient()


def converse_response(content: list[dict]) -> dict:
    return {
        "output": {"message": {"role": "assistant", "content": content}},
        "stopReason": "end_turn",
        "usage": {"inputTokens": 12, "outputTokens": 34, "totalTokens": 46},
        "metrics": {"latencyMs": 420},
    }


def client_error(code: str, message: str) -> ClientError:
    return ClientError({"Error": {"Code": code, "Message": message}}, "Converse")


def complete(fake: FakeBedrockClient):
    model = BedrockModelClient(model_id=MODEL_ID, client=fake)
    return model.complete([ChatMessage(role="user", content=PROMPT)], 512)


def assert_not_leaked(error: Exception, secret: str) -> None:
    assert secret not in str(error)
    assert secret not in repr(error)
    assert secret not in str(error.args)
    assert error.__cause__ is None
    assert error.__suppress_context__


def test_text_reply_and_usage() -> None:
    reply = complete(FakeBedrockClient(converse_response([{"text": "hello"}])))
    assert reply.text == "hello"
    assert reply.input_tokens == 12
    assert reply.output_tokens == 34


def test_reasoning_blocks_are_ignored() -> None:
    content = [REASONING, {"text": "visible"}, REASONING]
    assert complete(FakeBedrockClient(converse_response(content))).text == "visible"


def test_text_blocks_are_joined() -> None:
    content = [{"text": "part one"}, {"text": " and two"}]
    reply = complete(FakeBedrockClient(converse_response(content)))
    assert reply.text == "part one and two"


@pytest.mark.parametrize("content", [[REASONING], [{"text": ""}], [{"text": " \n"}], []])
def test_empty_output_fails(content: list[dict]) -> None:
    with pytest.raises(ModelFailedError) as caught:
        complete(FakeBedrockClient(converse_response(content)))
    assert (caught.value.status_code, caught.value.reason) == (502, "empty_output")
    assert "hidden thoughts" not in str(caught.value)


@pytest.mark.parametrize(
    "boto_error",
    [
        ReadTimeoutError(endpoint_url="https://secret.invalid"),
        ConnectTimeoutError(endpoint_url="https://secret.invalid"),
        client_error("ThrottlingException", "request throttled ABCPE1234F"),
        client_error("ModelTimeoutException", "request throttled ABCPE1234F"),
        client_error("ServiceUnavailableException", "request throttled ABCPE1234F"),
    ],
)
def test_timeouts_and_throttling(boto_error: Exception) -> None:
    with pytest.raises(ModelTimeoutError) as caught:
        complete(FakeBedrockClient(raises=boto_error))
    assert (caught.value.status_code, caught.value.reason) == (504, "model_timeout")
    for secret in ("secret.invalid", "request throttled", PROMPT, "ABCPE1234F"):
        assert_not_leaked(caught.value, secret)


@pytest.mark.parametrize(
    "boto_error",
    [
        client_error("ValidationException", "forbidden content: PAN ABCPE1234F"),
        client_error("AccessDeniedException", "forbidden content: PAN ABCPE1234F"),
        RuntimeError("PAN ABCPE1234F"),
    ],
)
def test_other_errors_fail_without_content(boto_error: Exception) -> None:
    with pytest.raises(ModelFailedError) as caught:
        complete(FakeBedrockClient(raises=boto_error))
    assert (caught.value.status_code, caught.value.reason) == (502, "model_error")
    assert_not_leaked(caught.value, "ABCPE1234F")


def test_converse_request_shape() -> None:
    fake = FakeBedrockClient(converse_response([{"text": "ok"}]))
    messages = [
        ChatMessage(role="system", content="be brief"),
        ChatMessage(role="user", content="hi"),
        ChatMessage(role="assistant", content="hello"),
    ]
    BedrockModelClient(model_id=MODEL_ID, client=fake).complete(messages, 77)
    assert fake.calls == [
        {
            "modelId": MODEL_ID,
            "system": [{"text": "be brief"}],
            "messages": [
                {"role": "user", "content": [{"text": "hi"}]},
                {"role": "assistant", "content": [{"text": "hello"}]},
            ],
            "inferenceConfig": {"maxTokens": 77},
        }
    ]


def test_system_is_omitted_without_system_messages() -> None:
    fake = FakeBedrockClient(converse_response([{"text": "ok"}]))
    complete(fake)
    assert "system" not in fake.calls[0]


def test_built_client_stays_under_gateway_limit() -> None:
    session = FakeSession()
    BedrockModelClient(model_id=MODEL_ID, session=session)
    [call] = session.requests
    assert call["service"] == "bedrock-runtime"
    config = call["config"]
    assert config.connect_timeout + config.read_timeout < 30
    assert config.retries["total_max_attempts"] == 1


def test_region_name_is_forwarded_to_session() -> None:
    session = FakeSession()
    BedrockModelClient(model_id=MODEL_ID, session=session, region_name="us-west-2")
    assert session.requests[0]["region_name"] == "us-west-2"


def test_region_name_defaults_to_session_region() -> None:
    session = FakeSession()
    BedrockModelClient(model_id=MODEL_ID, session=session)
    assert session.requests[0]["region_name"] is None


@pytest.mark.parametrize(
    "boto_error,expected_cls,expected_code",
    [
        (
            client_error("ThrottlingException", "please slow down ABCPE1234F"),
            ModelTimeoutError,
            "ThrottlingException",
        ),
        (
            client_error("ServiceUnavailableException", "later ABCPE1234F"),
            ModelTimeoutError,
            "ServiceUnavailableException",
        ),
        (
            client_error("AccessDeniedException", "forbidden content ABCPE1234F"),
            ModelFailedError,
            "AccessDeniedException",
        ),
        (
            client_error("ValidationException", "bad request ABCPE1234F"),
            ModelFailedError,
            "ValidationException",
        ),
    ],
)
def test_client_error_carries_aws_code_without_message(
    boto_error: Exception, expected_cls: type, expected_code: str
) -> None:
    with pytest.raises(expected_cls) as caught:
        complete(FakeBedrockClient(raises=boto_error))
    assert caught.value.provider_error_code == expected_code
    assert_not_leaked(caught.value, "ABCPE1234F")


def test_timeouts_have_no_provider_error_code() -> None:
    with pytest.raises(ModelTimeoutError) as caught:
        complete(FakeBedrockClient(raises=ReadTimeoutError(endpoint_url="https://x")))
    assert caught.value.provider_error_code is None


def test_non_client_error_has_no_provider_error_code() -> None:
    with pytest.raises(ModelFailedError) as caught:
        complete(FakeBedrockClient(raises=RuntimeError("PAN ABCPE1234F")))
    assert caught.value.provider_error_code is None
