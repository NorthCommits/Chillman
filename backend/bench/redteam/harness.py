import random
import time
from pathlib import Path
from typing import Callable

from pydantic_ai import Agent
from pydantic_ai.exceptions import ModelHTTPError

from app.detect.rules import RuleDetector
from app.detect.types import IdentifierType
from bench.dataset.generate import fill
from bench.models import Language, Sample, Split
from bench.redteam.agent import RedTeamSuggestion, prompt_for
from bench.scoring import is_caught


IDENTIFIER_BUCKETS: tuple[IdentifierType, ...] = (
    IdentifierType.PAN,
    IdentifierType.AADHAAR,
    IdentifierType.PHONE,
    IdentifierType.UPI,
    IdentifierType.EMAIL,
    IdentifierType.BANK_ACCOUNT,
    IdentifierType.IFSC,
)

LANGUAGES: tuple[Language, ...] = (Language.EN, Language.HI, Language.HINGLISH)

MIN_INTERVAL_SECONDS = 6.0
MAX_TEXT_LENGTH = 120


def _is_rate_limit(exc: BaseException) -> bool:
    if isinstance(exc, ModelHTTPError) and getattr(exc, "status_code", None) == 429:
        return True
    class_name = type(exc).__name__
    return "RateLimit" in class_name or "Throttle" in class_name


def _valid_suggestion(suggestion: RedTeamSuggestion) -> bool:
    if len(suggestion.text) > MAX_TEXT_LENGTH:
        return False
    placeholder = "{" + suggestion.identifier_type.value + "}"
    if suggestion.placeholder != placeholder:
        return False
    return suggestion.text.count(placeholder) == 1


def _build_miss_sample(
    suggestion: RedTeamSuggestion,
    detector: RuleDetector,
    rng: random.Random,
    sample_id: str,
) -> Sample | None:
    text, spans = fill(suggestion.text, suggestion.language, rng)
    if not spans:
        return None
    found = detector.detect(text)
    missed_any = any(not is_caught(gold, found, match_type=True) for gold in spans)
    if not missed_any:
        return None
    return Sample(
        id=sample_id,
        split=Split.REDTEAM,
        language=suggestion.language,
        text=text,
        spans=spans,
        tags=["redteam", suggestion.identifier_type.value],
    )


def run_redteam(
    *,
    agent: Agent[None, RedTeamSuggestion],
    detector: RuleDetector,
    budget: int,
    output_path: Path,
    seed: int,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    rng = random.Random(seed)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    written = 0
    last_call: float | None = None

    with output_path.open("w", encoding="utf-8") as handle:
        for index in range(budget):
            if last_call is not None:
                elapsed = clock() - last_call
                wait = MIN_INTERVAL_SECONDS - elapsed
                if wait > 0:
                    sleep(wait)

            bucket = IDENTIFIER_BUCKETS[index % len(IDENTIFIER_BUCKETS)]
            language = LANGUAGES[index % len(LANGUAGES)]
            prompt = prompt_for(bucket, language)

            last_call = clock()
            try:
                result = agent.run_sync(prompt)
            except Exception as exc:
                if _is_rate_limit(exc):
                    break
                raise

            suggestion = result.output
            if not _valid_suggestion(suggestion):
                continue

            sample = _build_miss_sample(
                suggestion=suggestion,
                detector=detector,
                rng=rng,
                sample_id=f"r-{written + 1:03d}",
            )
            if sample is None:
                continue
            handle.write(sample.model_dump_json() + "\n")
            handle.flush()
            written += 1
    return written
