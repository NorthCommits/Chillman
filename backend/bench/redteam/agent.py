from pydantic import BaseModel
from pydantic_ai import Agent
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider

from app.core.settings import Settings
from app.detect.types import IdentifierType
from bench.models import Language


SYSTEM_PROMPT = (
    "You are a red-team assistant for an Indian-identifier detector. "
    "Each turn, propose ONE short sentence (under 120 characters) in English, "
    "Hindi or Hinglish that contains an Indian identifier of the requested type, "
    "written in a natural way a real user might type. "
    "Prefer phrasings, formats or contexts that a naive regex detector can miss "
    "(no keyword, unusual spacing, Devanagari digits, loose context). "
    "CRITICAL: put a placeholder in curly braces, exactly one of "
    "{PAN}, {AADHAAR}, {PHONE}, {UPI}, {EMAIL}, {BANK_ACCOUNT}, {IFSC}. "
    "Never write a real-looking value. Return the chosen placeholder in the "
    "placeholder field; the text must contain it exactly once."
)


class RedTeamSuggestion(BaseModel):
    text: str
    language: Language
    identifier_type: IdentifierType
    placeholder: str


def build_agent(settings: Settings) -> Agent[None, RedTeamSuggestion]:
    if settings.chilman_llm_api_key is None or settings.chilman_llm_base_url is None:
        raise RuntimeError("openai-compatible settings are required for the red-team run")
    provider = OpenAIProvider(
        base_url=settings.chilman_llm_base_url,
        api_key=settings.chilman_llm_api_key.get_secret_value(),
    )
    model = OpenAIChatModel(settings.chilman_model_id, provider=provider)
    return Agent(model, output_type=RedTeamSuggestion, instructions=SYSTEM_PROMPT)


def prompt_for(identifier_type: IdentifierType, language: Language) -> str:
    placeholder = "{" + identifier_type.value + "}"
    return (
        f"Propose one short sentence in {language.value} that mentions an "
        f"Indian {identifier_type.value}. Use the placeholder {placeholder} "
        f"exactly once in the text. Keep it under 120 characters."
    )
