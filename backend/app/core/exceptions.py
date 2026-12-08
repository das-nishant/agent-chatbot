class AgentError(Exception):
    """Base exception for agent errors."""

    def __init__(self, message: str = "Agent execution failed", status_code: int = 500) -> None:
        self.message = message
        self.status_code = status_code
        super().__init__(message)
