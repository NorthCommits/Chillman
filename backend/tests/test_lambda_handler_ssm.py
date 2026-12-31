from pathlib import Path


class FakeSSM:
    def __init__(self) -> None:
        self.calls: list[dict] = []
        self._values = {
            "/chilman/hash_secret": "hash-value-from-ssm",
            "/chilman/llm_api_key": "llm-key-from-ssm",
        }

    def get_parameter(self, Name: str, WithDecryption: bool):
        self.calls.append({"Name": Name, "WithDecryption": WithDecryption})
        return {"Parameter": {"Value": self._values[Name]}}


def _load_module_functions():
    # Import just the two helper functions without running module-level load or FastAPI import.
    source = Path(__file__).resolve().parents[1] / "app" / "lambda_handler.py"
    code = source.read_text()
    # Keep only the function definitions, strip module-level side effects.
    definitions, _, _ = code.partition("\n_load_secrets_from_ssm()\n")
    namespace: dict = {}
    exec(compile(definitions, str(source), "exec"), namespace)
    return namespace["_load_parameter"], namespace["_load_secrets_from_ssm"]


def test_loads_hash_secret_only_when_llm_parameter_absent(monkeypatch) -> None:
    fake = FakeSSM()
    monkeypatch.setattr("boto3.client", lambda name, region_name=None: fake)
    monkeypatch.setenv("CHILMAN_HASH_SECRET_PARAMETER", "/chilman/hash_secret")
    monkeypatch.delenv("CHILMAN_LLM_API_KEY_PARAMETER", raising=False)
    monkeypatch.delenv("CHILMAN_HASH_SECRET", raising=False)
    monkeypatch.delenv("CHILMAN_LLM_API_KEY", raising=False)

    _, loader = _load_module_functions()
    loader()
    assert [call["Name"] for call in fake.calls] == ["/chilman/hash_secret"]
    import os
    assert os.environ["CHILMAN_HASH_SECRET"] == "hash-value-from-ssm"
    assert "CHILMAN_LLM_API_KEY" not in os.environ


def test_loads_both_hash_secret_and_llm_api_key_when_both_parameters_set(monkeypatch) -> None:
    fake = FakeSSM()
    monkeypatch.setattr("boto3.client", lambda name, region_name=None: fake)
    monkeypatch.setenv("CHILMAN_HASH_SECRET_PARAMETER", "/chilman/hash_secret")
    monkeypatch.setenv("CHILMAN_LLM_API_KEY_PARAMETER", "/chilman/llm_api_key")
    monkeypatch.delenv("CHILMAN_HASH_SECRET", raising=False)
    monkeypatch.delenv("CHILMAN_LLM_API_KEY", raising=False)

    _, loader = _load_module_functions()
    loader()
    names = [call["Name"] for call in fake.calls]
    assert names == ["/chilman/hash_secret", "/chilman/llm_api_key"]
    for call in fake.calls:
        assert call["WithDecryption"] is True
    import os
    assert os.environ["CHILMAN_HASH_SECRET"] == "hash-value-from-ssm"
    assert os.environ["CHILMAN_LLM_API_KEY"] == "llm-key-from-ssm"


def test_both_loads_are_skipped_without_parameter_env_vars(monkeypatch) -> None:
    fake = FakeSSM()
    monkeypatch.setattr("boto3.client", lambda name, region_name=None: fake)
    monkeypatch.delenv("CHILMAN_HASH_SECRET_PARAMETER", raising=False)
    monkeypatch.delenv("CHILMAN_LLM_API_KEY_PARAMETER", raising=False)

    _, loader = _load_module_functions()
    loader()
    assert fake.calls == []
