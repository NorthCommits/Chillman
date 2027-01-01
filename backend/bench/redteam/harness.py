import random
import re
import time
from pathlib import Path
from typing import Callable, NamedTuple

from pydantic_ai import Agent
from pydantic_ai.exceptions import ModelHTTPError, UnexpectedModelBehavior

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

_PLACEHOLDER_RE = re.compile(r"\{([A-Z_]+)(?::[a-z0-9]+)?\}")


class RedTeamRunResult(NamedTuple):
    written: int
    caught: int
    skipped: int


def _is_rate_limit(exc: BaseException) -> bool:
    if isinstance(exc, ModelHTTPError) and getattr(exc, "status_code", None) == 429:
        return True
    class_name = type(exc).__name__
    return "RateLimit" in class_name or "Throttle" in class_name


def _is_skippable(exc: BaseException) -> bool:
    if isinstance(exc, UnexpectedModelBehavior):
        return True
    if isinstance(exc, ModelHTTPError) and getattr(exc, "status_code", None) == 400:
        return True
    return False


def _valid_suggestion(suggestion: RedTeamSuggestion) -> bool:
    if len(suggestion.text) > MAX_TEXT_LENGTH:
        return False
    placeholder = "{" + suggestion.identifier_type.value + "}"
    if suggestion.placeholder != placeholder:
        return False
    if suggestion.text.count(placeholder) != 1:
        return False
    for match in _PLACEHOLDER_RE.finditer(suggestion.text):
        if match.group(1) != suggestion.identifier_type.value:
            return False
    return True


class _BuildOutcome(NamedTuple):
    sample: Sample | None
    caught: bool


def _build_miss_sample(
    suggestion: RedTeamSuggestion,
    detector: RuleDetector,
    rng: random.Random,
    sample_id: str,
) -> _BuildOutcome:
    text, spans = fill(suggestion.text, suggestion.language, rng)
    if not spans:
        return _BuildOutcome(None, False)
    found = detector.detect(text)
    missed_any = any(not is_caught(gold, found, match_type=True) for gold in spans)
    if not missed_any:
        return _BuildOutcome(None, True)
    return _BuildOutcome(
        Sample(
            id=sample_id,
            split=Split.REDTEAM,
            language=suggestion.language,
            text=text,
            spans=spans,
            tags=["redteam", suggestion.identifier_type.value],
        ),
        False,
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
) -> RedTeamRunResult:
    rng = random.Random(seed)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    written = 0
    caught = 0
    skipped = 0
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
                if _is_skippable(exc):
                    skipped += 1
                    continue
                raise

            suggestion = result.output
            if not _valid_suggestion(suggestion):
                skipped += 1
                continue

            outcome = _build_miss_sample(
                suggestion=suggestion,
                detector=detector,
                rng=rng,
                sample_id=f"r-{written + 1:03d}",
            )
            if outcome.sample is None:
                if outcome.caught:
                    caught += 1
                else:
                    skipped += 1
                continue
            handle.write(outcome.sample.model_dump_json() + "\n")
            handle.flush()
            written += 1
    return RedTeamRunResult(written=written, caught=caught, skipped=skipped)
