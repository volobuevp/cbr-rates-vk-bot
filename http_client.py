"""HTTP-слой: таймаут, проверка статуса, повторы, свои исключения.

Ни один модуль проекта не ходит в сеть напрямую через requests —
только через этот клиент. Тогда поведение при сбоях одинаковое везде.
"""

import json
import time

import requests


class HttpError(RuntimeError):
    """Базовая ошибка транспорта."""


class HttpTimeoutError(HttpError):
    pass


class HttpNotFoundError(HttpError):
    pass


class HttpStatusError(HttpError):
    def __init__(self, url: str, status: int) -> None:
        super().__init__(f"Сервер ответил {status} на запрос {url}")
        self.url = url
        self.status = status


class HttpPayloadError(HttpError):
    pass


class HttpClient:
    """GET с таймаутом и ретраями: 1 с, 2 с, 4 с между попытками."""

    RETRY_STATUSES = {429, 500, 502, 503, 504}

    def __init__(
        self,
        timeout: float = 10.0,
        retries: int = 3,
        backoff: tuple[float, ...] = (1, 2, 4),
        session: requests.Session | None = None,
    ) -> None:
        self.timeout = timeout
        self.retries = retries
        self.backoff = backoff
        self._session = session or requests.Session()
        self._session.headers.update({"User-Agent": "cbr-rates-bot/1.0"})

    def get_text(self, url: str, params: dict | None = None) -> str:
        last_error: Exception | None = None

        for attempt in range(self.retries):
            try:
                response = self._session.get(url, params=params, timeout=self.timeout)
            except requests.Timeout as exc:
                last_error = HttpTimeoutError(f"Превышен таймаут запроса: {url}")
                last_error.__cause__ = exc
            except requests.RequestException as exc:
                last_error = HttpError(f"Сетевая ошибка при запросе {url}: {exc}")
            else:
                if response.status_code == 404:
                    raise HttpNotFoundError(f"Нет данных: {url}")
                if response.status_code in self.RETRY_STATUSES:
                    last_error = HttpStatusError(url, response.status_code)
                elif response.status_code >= 400:
                    raise HttpStatusError(url, response.status_code)
                else:
                    response.encoding = response.encoding or "utf-8"
                    return response.text

            if attempt < self.retries - 1:
                time.sleep(self.backoff[min(attempt, len(self.backoff) - 1)])

        raise last_error or HttpError(f"Запрос не удался: {url}")

    def get_json(self, url: str, params: dict | None = None) -> dict:
        text = self.get_text(url, params=params)
        try:
            data = json.loads(text)
        except ValueError as exc:
            raise HttpPayloadError(f"Ответ не является JSON: {url}") from exc
        if not isinstance(data, dict):
            raise HttpPayloadError(f"Ожидался объект JSON, пришло: {type(data).__name__}")
        return data
