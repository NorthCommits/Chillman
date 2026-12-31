from typing import Any

import openai
from openai import OpenAI

from app.core.errors import ModelFailedError, ModelTimeoutError
from app.llm.client import ChatMessage, ModelClient, ModelReply

TIMEOUT_SECONDS = 25.0


class OpenAICompatibleModelClient:
    def __init__(
        self,
        model_id: str,
        base_url: str,
        api_key: str,
        client: Any | None = None,
        timeout: float = TIMEOUT_SECONDS,
    ) -> None:
        self._model_id = model_id
        self._client = client or OpenAI(
            api_key=api_key,
            base_url=base_url,
            max_retries=0,
            timeout=timeout,
        )

    def complete(self, messages: list[ChatMessage], max_output_tokens: int) -> ModelReply:
        payload = [{"role": message.role, "content": message.content} for message in messages]
        try:
            response = self._client.chat.completions.create(
                model=self._model_id,
                messages=payload,
                max_tokens=max_output_tokens,
                stream=False,
                extra_body={"include_reasoning": False, "reasoning_format": "hidden"},
            )
        except (openai.APITimeoutError, openai.APIConnectionError) as error:
            code = _extract_code(error)
            raise ModelTimeoutError(
                status_code=504, reason="model_timeout", provider_error_code=code
            ) from None
        except openai.RateLimitError:
            raise ModelTimeoutError(
                status_code=504, reason="model_timeout", provider_error_code="429"
            ) from None
        except openai.APIStatusError as error:
            raise ModelFailedError(
                status_code=502, reason="model_error", provider_error_code=str(error.status_code)
            ) from None
        except Exception:
            raise ModelFailedError(
                status_code=502, reason="model_error", provider_error_code=None
            ) from None

        choices = getattr(response, "choices", None) or []
        text = ""
        if choices:
            message = choices[0].message
            content = getattr(message, "content", None) or ""
            text = content
        if not text.strip():
            raise ModelFailedError(status_code=502, reason="empty_output")

        usage = getattr(response, "usage", None)
        input_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
        output_tokens = int(getattr(usage, "completion_tokens", 0) or 0)
        return ModelReply(text=text, input_tokens=input_tokens, output_tokens=output_tokens)


def _extract_code(error: Exception) -> str | None:
    code = getattr(error, "code", None)
    if code is None:
        return None
    return str(code)


__all__ = ["ModelClient", "OpenAICompatibleModelClient"]
