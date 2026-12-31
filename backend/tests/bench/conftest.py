import pytest
from botocore.endpoint import Endpoint


@pytest.fixture(autouse=True)
def _block_real_aws(monkeypatch: pytest.MonkeyPatch) -> None:
    def _blocked(self, *_args, **_kwargs):
        raise RuntimeError(
            "real AWS request blocked in tests; use botocore Stubber or inject a fake client"
        )

    monkeypatch.setattr(Endpoint, "make_request", _blocked)
