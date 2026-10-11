from http import HTTPStatus


class DomainError(Exception):
    def __init__(self, code: str, message: str, status: int = HTTPStatus.CONFLICT):
        self.code = code
        self.message = message
        self.status = status
        super().__init__(message)
