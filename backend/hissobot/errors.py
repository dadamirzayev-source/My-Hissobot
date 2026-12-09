class DomainError(Exception):
    """Ошибка бизнес-правила. Текст показывается пользователю (на русском)."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class NotFound(DomainError):
    def __init__(self, message: str = "Не найдено"):
        super().__init__(message, 404)


class Forbidden(DomainError):
    def __init__(self, message: str = "Нет доступа"):
        super().__init__(message, 403)
