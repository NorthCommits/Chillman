class ChilmanError(Exception):
    def __init__(self, status_code: int, reason: str) -> None:
        super().__init__(status_code, reason)
        self.status_code = status_code
        self.reason = reason


class ModelFailedError(ChilmanError):
    pass


class ModelTimeoutError(ChilmanError):
    pass
