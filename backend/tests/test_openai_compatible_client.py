from types import SimpleNamespace

import httpx2
import openai
import pytest

from app.core.errors import ModelFailedError, ModelTimeoutError
from app.llm.client import ChatMessage
from app.llm.openai_compatible import OpenAICompatibleModelClient

MODEL_ID = "openai/gpt-oss-20b"
PROMPT = "synthetic prompt ABCPE1234F"


class FakeCompletions:
    def __init__(self, response=None, raises=None):
        self._response = response
        self._raises = raises
        self.calls: list[dict] = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self._raises:
            raise self._raises
        return self._response


class FakeChat:
    def __init__(self, completions: FakeCompletions) -> None:
        self.completions = completions


class FakeOpenAIClient:
    def __init__(self, completions: FakeCompletions) -> None:
        self.chat = FakeChat(completions)


def _response(content: str, reasoning: str | None = None, prompt_tokens: int = 10, completion_tokens: int = 20):
    message = SimpleNamespace(content=content, reasoning=reasoning)
    choice = SimpleNamespace(message=message, index=0, finish_reason="stop")
    usage = SimpleNamespace(prompt_tokens=prompt_tokens, completion_tokens=completion_tokens)
    return SimpleNamespace(choices=[choice], usage=usage)


def _request() -> httpx2.Request:
    return httpx2.Request("POST", "https://llm.example/v1/chat/completions")


def _status_error(status: int, body=None):
    request = _request()
    response = httpx2.Response(status, request=request)
    cls = openai.RateLimitError if status == 429 else openai.APIStatusError
    return cls("error message with PAN ABCPE1234F", response=response, body=body)


def complete(fake: FakeCompletions, messages=None):
    client = OpenAICompatibleModelClient(
        model_id=MODEL_ID,
        base_url="https://llm.example/v1",
        api_key="secret-key",
        client=FakeOpenAIClient(fake),
    )
    return client.complete(messages or [ChatMessage(role="user", content=PROMPT)], 512)


def _assert_not_leaked(error: Exception, secret: str) -> None:
    assert secret not in str(error)
    assert secret not in repr(error)
    assert error.__cause__ is None
    assert error.__suppress_context__


def test_text_reply_and_usage_without_reasoning() -> None:
    fake = FakeCompletions(_response("hello world", reasoning=None))
    reply = complete(fake)
    assert reply.text == "hello world"
    assert reply.input_tokens == 10
    assert reply.output_tokens == 20


def test_reasoning_field_is_ignored() -> None:
    fake = FakeCompletions(_response("visible answer", reasoning="hidden thoughts"))
    reply = complete(fake)
    assert reply.text == "visible answer"
    assert "hidden thoughts" not in reply.text


_STANDARD_PARAMS = {"model", "messages", "max_completion_tokens", "stream"}


def test_only_standard_chat_completions_parameters_are_sent() -> None:
    fake = FakeCompletions(_response("hello"))
    complete(fake)
    [call] = fake.calls
    assert set(call) == _STANDARD_PARAMS
    assert call["model"] == MODEL_ID
    assert call["stream"] is False
    assert call["max_completion_tokens"] == 512
    assert call["messages"] == [{"role": "user", "content": PROMPT}]
    assert "extra_body" not in call
    assert "max_tokens" not in call
    assert "include_reasoning" not in call
    assert "reasoning_format" not in call


def test_empty_content_with_reasoning_raises_empty_output() -> None:
    fake = FakeCompletions(_response("", reasoning="only thinking here"))
    with pytest.raises(ModelFailedError) as caught:
        complete(fake)
    assert caught.value.reason == "empty_output"
    assert "only thinking here" not in str(caught.value)


def test_api_timeout_maps_to_504() -> None:
    boto = openai.APITimeoutError(_request())
    fake = FakeCompletions(raises=boto)
    with pytest.raises(ModelTimeoutError) as caught:
        complete(fake)
    assert caught.value.status_code == 504
    assert caught.value.reason == "model_timeout"


def test_api_connection_error_maps_to_504() -> None:
    boto = openai.APIConnectionError(request=_request())
    fake = FakeCompletions(raises=boto)
    with pytest.raises(ModelTimeoutError) as caught:
        complete(fake)
    assert caught.value.status_code == 504


def test_rate_limit_maps_to_504_with_code() -> None:
    fake = FakeCompletions(raises=_status_error(429))
    with pytest.raises(ModelTimeoutError) as caught:
        complete(fake)
    assert caught.value.status_code == 504
    assert caught.value.provider_error_code == "429"
    _assert_not_leaked(caught.value, "ABCPE1234F")
    _assert_not_leaked(caught.value, "error message")


@pytest.mark.parametrize("status", [400, 401, 403, 404, 422, 500, 503])
def test_other_status_errors_map_to_502_with_status_code(status: int) -> None:
    fake = FakeCompletions(raises=_status_error(status))
    with pytest.raises(ModelFailedError) as caught:
        complete(fake)
    assert caught.value.status_code == 502
    assert caught.value.provider_error_code == str(status)
    _assert_not_leaked(caught.value, "ABCPE1234F")


def test_unknown_exception_maps_to_502_without_code() -> None:
    fake = FakeCompletions(raises=RuntimeError("PAN ABCPE1234F"))
    with pytest.raises(ModelFailedError) as caught:
        complete(fake)
    assert caught.value.status_code == 502
    assert caught.value.provider_error_code is None
    _assert_not_leaked(caught.value, "ABCPE1234F")


def test_api_key_is_passed_to_client_but_not_echoed_in_calls() -> None:
    fake = FakeCompletions(_response("ok"))
    OpenAICompatibleModelClient(
        model_id=MODEL_ID,
        base_url="https://llm.example/v1",
        api_key="very-secret",
        client=FakeOpenAIClient(fake),
    )
    assert "very-secret" not in str(fake.calls)


def test_whitespace_only_content_raises_empty_output() -> None:
    fake = FakeCompletions(_response(" \n\t"))
    with pytest.raises(ModelFailedError) as caught:
        complete(fake)
    assert caught.value.reason == "empty_output"
