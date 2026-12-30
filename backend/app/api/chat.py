import time

from fastapi import APIRouter, Depends

from app.api.dependencies import authenticate, build_chat_context, get_pipeline
from app.api.schemas import (
    ChatChoice,
    ChatChoiceMessage,
    ChatCompletionResponse,
    ChatRequest,
    ChilmanMeta,
    ChatUsage,
    RequestContext,
)
from app.apps.keys import KeyRecord
from app.core.pipeline import ChatPipeline
from app.core.settings import Settings, get_settings

router = APIRouter()


@router.post("/v1/chat/completions", response_model=ChatCompletionResponse)
def chat_completions(
    body: ChatRequest,
    context: RequestContext = Depends(build_chat_context),
    key: KeyRecord = Depends(authenticate),
    pipeline: ChatPipeline = Depends(get_pipeline),
    settings: Settings = Depends(get_settings),
) -> ChatCompletionResponse:
    result = pipeline.run(context, key, body)
    return ChatCompletionResponse(
        id=context.request_id,
        created=int(time.time()),
        model=body.model or settings.chilman_model_id,
        choices=[ChatChoice(message=ChatChoiceMessage(content=result.text))],
        usage=ChatUsage(
            prompt_tokens=result.input_tokens,
            completion_tokens=result.output_tokens,
            total_tokens=result.input_tokens + result.output_tokens,
        ),
        chilman=ChilmanMeta(
            masked_counts=result.masked_counts,
            unknown_tokens=result.unknown_tokens,
        ),
    )
