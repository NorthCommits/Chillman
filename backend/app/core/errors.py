class ChilmanError(Exception):
    def __init__(
        self,
        status_code: int,
        reason: str,
        provider_error_code: str | None = None,
    ) -> None:
        super().__init__(status_code, reason)
        self.status_code = status_code
        self.reason = reason
        self.provider_error_code = provider_error_code


class ModelFailedError(ChilmanError):
    pass


class ModelTimeoutError(ChilmanError):
    pass
