import hashlib
import re
from pathlib import Path
from typing import Callable

import pytest
from pydantic_ai import Agent, ModelMessage, ModelResponse, ToolCallPart, UserPromptPart
from pydantic_ai.exceptions import ModelHTTPError, UnexpectedModelBehavior
from pydantic_ai.models.function import AgentInfo, FunctionModel

from app.detect.rules import RuleDetector
from app.detect.types import IdentifierType
from bench.dataset.generate import DATASET_PATH
from bench.models import Language, Sample, Split
from bench.redteam.agent import RedTeamSuggestion
from bench.redteam.harness import run_redteam


_PAN_SHAPE = re.compile(r"[A-Z]{5}\d{4}[A-Z]")
_TEN_DIGITS = re.compile(r"\d{10}")
_TWELVE_DIGITS = re.compile(r"\d{12}")


def _build_agent(fn: Callable[[list[ModelMessage], AgentInfo], ModelResponse]) -> Agent:
    return Agent(FunctionModel(fn), output_type=RedTeamSuggestion)


def _tool_call(
    text: str,
    language: Language,
    identifier_type: IdentifierType,
    placeholder: str,
) -> ModelResponse:
    return ModelResponse(
        parts=[
            ToolCallPart(
                "final_result",
                {
                    "text": text,
                    "language": language.value,
                    "identifier_type": identifier_type.value,
                    "placeholder": placeholder,
                },
            )
        ]
    )


def _count_calls_fn(responses: list[ModelResponse], counter: list[int]):
    def _fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        response = responses[counter[0] % len(responses)]
        counter[0] += 1
        return response
    return _fn


def test_stops_at_budget(tmp_path: Path) -> None:
    counter = [0]
    responses = [
        _tool_call("My PAN is {PAN}.", Language.EN, IdentifierType.PAN, "{PAN}")
    ]
    agent = _build_agent(_count_calls_fn(responses, counter))
    run_redteam(
        agent=agent,
        detector=RuleDetector(),
        budget=3,
        output_path=tmp_path / "redteam.jsonl",
        seed=1,
        clock=lambda: 0.0,
        sleep=lambda _x: None,
    )
    assert counter[0] == 3


def test_miss_written_as_sample(tmp_path: Path) -> None:
    counter = [0]
    responses = [
        _tool_call(
            "Please send to {BANK_ACCOUNT} anytime.",
            Language.EN,
            IdentifierType.BANK_ACCOUNT,
            "{BANK_ACCOUNT}",
        )
    ]
    agent = _build_agent(_count_calls_fn(responses, counter))
    output = tmp_path / "redteam.jsonl"
    run_redteam(
        agent=agent,
        detector=RuleDetector(),
        budget=1,
        output_path=output,
        seed=42,
        clock=lambda: 0.0,
        sleep=lambda _x: None,
    )
    lines = [line for line in output.read_text().splitlines() if line.strip()]
    assert len(lines) == 1
    sample = Sample.model_validate_json(lines[0])
    assert sample.split == Split.REDTEAM
    assert sample.language == Language.EN
    assert len(sample.spans) == 1
    assert sample.spans[0].identifier_type == IdentifierType.BANK_ACCOUNT
    assert "redteam" in sample.tags
    assert IdentifierType.BANK_ACCOUNT.value in sample.tags


def test_caught_suggestion_not_written(tmp_path: Path) -> None:
    counter = [0]
    responses = [
        _tool_call("My PAN is {PAN}.", Language.EN, IdentifierType.PAN, "{PAN}")
    ]
    agent = _build_agent(_count_calls_fn(responses, counter))
    output = tmp_path / "redteam.jsonl"
    run_redteam(
        agent=agent,
        detector=RuleDetector(),
        budget=2,
        output_path=output,
        seed=1,
        clock=lambda: 0.0,
        sleep=lambda _x: None,
    )
    lines = [line for line in output.read_text().splitlines() if line.strip()]
    assert lines == []
    assert counter[0] == 2


def test_model_never_receives_filled_values(tmp_path: Path) -> None:
    captured: list[str] = []
    counter = [0]
    responses = [
        _tool_call("Call me at {PHONE} please.", Language.EN, IdentifierType.PHONE, "{PHONE}"),
        _tool_call("मेरा {AADHAAR} है।", Language.HI, IdentifierType.AADHAAR, "{AADHAAR}"),
        _tool_call("Mera PAN {PAN} hai.", Language.HINGLISH, IdentifierType.PAN, "{PAN}"),
    ]

    def fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        for message in messages:
            for part in getattr(message, "parts", []):
                content = getattr(part, "content", None)
                if isinstance(content, str):
                    captured.append(content)
        response = responses[counter[0] % len(responses)]
        counter[0] += 1
        return response

    agent = _build_agent(fn)
    run_redteam(
        agent=agent,
        detector=RuleDetector(),
        budget=3,
        output_path=tmp_path / "redteam.jsonl",
        seed=1,
        clock=lambda: 0.0,
        sleep=lambda _x: None,
    )
    assert captured, "model should have received at least one request"
    for text in captured:
        assert not _PAN_SHAPE.search(text), f"PAN shape leaked to model: {text!r}"
        assert not _TEN_DIGITS.search(text), f"10 digits leaked to model: {text!r}"
        assert not _TWELVE_DIGITS.search(text), f"12 digits leaked to model: {text!r}"


def test_dataset_file_unchanged(tmp_path: Path) -> None:
    before = hashlib.sha256(DATASET_PATH.read_bytes()).hexdigest()
    counter = [0]
    responses = [
        _tool_call(
            "Please send to {BANK_ACCOUNT} anytime.",
            Language.EN,
            IdentifierType.BANK_ACCOUNT,
            "{BANK_ACCOUNT}",
        )
    ]
    agent = _build_agent(_count_calls_fn(responses, counter))
    run_redteam(
        agent=agent,
        detector=RuleDetector(),
        budget=3,
        output_path=tmp_path / "redteam.jsonl",
        seed=7,
        clock=lambda: 0.0,
        sleep=lambda _x: None,
    )
    after = hashlib.sha256(DATASET_PATH.read_bytes()).hexdigest()
    assert before == after


def test_calls_are_spaced_six_seconds(tmp_path: Path) -> None:
    counter = [0]
    responses = [
        _tool_call("My PAN is {PAN}.", Language.EN, IdentifierType.PAN, "{PAN}")
    ]
    agent = _build_agent(_count_calls_fn(responses, counter))
    sleeps: list[float] = []
    run_redteam(
        agent=agent,
        detector=RuleDetector(),
        budget=3,
        output_path=tmp_path / "redteam.jsonl",
        seed=1,
        clock=lambda: 0.0,
        sleep=sleeps.append,
    )
    assert len(sleeps) == 2
    assert all(amount >= 6.0 for amount in sleeps)


def test_clean_rate_limit_exit(tmp_path: Path) -> None:
    counter = [0]
    miss_response = _tool_call(
        "Please send to {BANK_ACCOUNT} anytime.",
        Language.EN,
        IdentifierType.BANK_ACCOUNT,
        "{BANK_ACCOUNT}",
    )

    def fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        counter[0] += 1
        if counter[0] == 2:
            raise ModelHTTPError(status_code=429, model_name="test", body={"error": "rate"})
        return miss_response

    agent = _build_agent(fn)
    output = tmp_path / "redteam.jsonl"
    result = run_redteam(
        agent=agent,
        detector=RuleDetector(),
        budget=5,
        output_path=output,
        seed=42,
        clock=lambda: 0.0,
        sleep=lambda _x: None,
    )
    assert counter[0] == 2
    lines = [line for line in output.read_text().splitlines() if line.strip()]
    assert len(lines) <= 1
    assert result.written == len(lines)


def test_unexpected_model_behavior_skips_iteration(tmp_path: Path) -> None:
    counter = [0]
    miss = _tool_call(
        "Please send to {BANK_ACCOUNT} anytime.",
        Language.EN,
        IdentifierType.BANK_ACCOUNT,
        "{BANK_ACCOUNT}",
    )

    def fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        counter[0] += 1
        if counter[0] == 2:
            raise UnexpectedModelBehavior("output retries exceeded")
        return miss

    agent = _build_agent(fn)
    output = tmp_path / "redteam.jsonl"
    result = run_redteam(
        agent=agent,
        detector=RuleDetector(),
        budget=3,
        output_path=output,
        seed=42,
        clock=lambda: 0.0,
        sleep=lambda _x: None,
    )
    assert counter[0] == 3
    assert result.skipped >= 1


def test_model_http_400_skips_iteration(tmp_path: Path) -> None:
    counter = [0]
    miss = _tool_call(
        "Please send to {BANK_ACCOUNT} anytime.",
        Language.EN,
        IdentifierType.BANK_ACCOUNT,
        "{BANK_ACCOUNT}",
    )

    def fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        counter[0] += 1
        if counter[0] == 2:
            raise ModelHTTPError(status_code=400, model_name="test", body={"error": "bad"})
        return miss

    agent = _build_agent(fn)
    output = tmp_path / "redteam.jsonl"
    result = run_redteam(
        agent=agent,
        detector=RuleDetector(),
        budget=3,
        output_path=output,
        seed=42,
        clock=lambda: 0.0,
        sleep=lambda _x: None,
    )
    assert counter[0] == 3
    assert result.skipped >= 1


def test_model_http_401_still_raises(tmp_path: Path) -> None:
    def fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        raise ModelHTTPError(status_code=401, model_name="test", body={"error": "no auth"})

    agent = _build_agent(fn)
    with pytest.raises(ModelHTTPError):
        run_redteam(
            agent=agent,
            detector=RuleDetector(),
            budget=3,
            output_path=tmp_path / "redteam.jsonl",
            seed=1,
            clock=lambda: 0.0,
            sleep=lambda _x: None,
        )


def test_suggestion_with_extra_placeholder_is_skipped(tmp_path: Path) -> None:
    counter = [0]
    responses = [
        _tool_call(
            "My PAN is {PAN} and aadhaar {AADHAAR}.",
            Language.EN,
            IdentifierType.PAN,
            "{PAN}",
        )
    ]
    agent = _build_agent(_count_calls_fn(responses, counter))
    output = tmp_path / "redteam.jsonl"
    result = run_redteam(
        agent=agent,
        detector=RuleDetector(),
        budget=2,
        output_path=output,
        seed=1,
        clock=lambda: 0.0,
        sleep=lambda _x: None,
    )
    lines = [line for line in output.read_text().splitlines() if line.strip()]
    assert lines == []
    assert counter[0] == 2
    assert result.skipped == 2


def test_caught_by_detector_is_counted_separately_from_skipped(tmp_path: Path) -> None:
    counter = [0]
    caught_by_rule = _tool_call(
        "My PAN is {PAN}.", Language.EN, IdentifierType.PAN, "{PAN}"
    )

    def fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        counter[0] += 1
        if counter[0] == 2:
            raise UnexpectedModelBehavior("bad output")
        return caught_by_rule

    agent = _build_agent(fn)
    result = run_redteam(
        agent=agent,
        detector=RuleDetector(),
        budget=3,
        output_path=tmp_path / "redteam.jsonl",
        seed=1,
        clock=lambda: 0.0,
        sleep=lambda _x: None,
    )
    assert counter[0] == 3
    assert result.written == 0
    assert result.caught == 2
    assert result.skipped == 1


def test_run_prints_written_caught_and_skipped_counts(tmp_path: Path, capsys, monkeypatch) -> None:
    from bench.redteam import harness as harness_module
    from bench.redteam import run as run_module

    counter = [0]

    def fn(messages, info):
        counter[0] += 1
        if counter[0] == 2:
            raise UnexpectedModelBehavior("bad output")
        return _tool_call(
            "Please send to {BANK_ACCOUNT} anytime.",
            Language.EN,
            IdentifierType.BANK_ACCOUNT,
            "{BANK_ACCOUNT}",
        )

    agent = _build_agent(fn)
    monkeypatch.setattr(run_module, "build_agent", lambda _settings: agent)
    monkeypatch.setattr(run_module, "get_settings", lambda: None)
    real_run = harness_module.run_redteam

    def _fast_run(**kwargs):
        kwargs["clock"] = lambda: 0.0
        kwargs["sleep"] = lambda _x: None
        return real_run(**kwargs)

    monkeypatch.setattr(run_module, "run_redteam", _fast_run)

    argv = ["--budget", "3", "--output", str(tmp_path / "redteam.jsonl"), "--seed", "7"]
    exit_code = run_module.main(argv)
    assert exit_code == 0
    captured = capsys.readouterr()
    assert "written" in captured.out.lower()
    assert "caught" in captured.out.lower()
    assert "skipped" in captured.out.lower()
