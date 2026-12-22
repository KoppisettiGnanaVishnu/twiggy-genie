"""One error type for every rule that says no."""


class TwiggyError(Exception):
    """`code` is for programs and AI agents. `message` is for people."""

    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
