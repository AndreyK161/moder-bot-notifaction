import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


class ApiError(Exception):
    def __init__(self, message, code=None, retry_after=0, description=""):
        super().__init__(message)
        self.code = code
        self.retry_after = retry_after
        self.description = description


def request_json(url, *, form=None, headers=None):
    data = urlencode(form).encode() if form is not None else None
    try:
        with urlopen(Request(url, data=data, headers=headers or {}), timeout=35) as response:
            return json.load(response)
    except HTTPError as error:
        with error:
            status = error.code
            try:
                payload = json.load(error)
            except (ValueError, OSError):
                payload = {}
        parameters = payload.get("parameters", {}) if isinstance(payload, dict) else {}
        retry_after = parameters.get("retry_after", 0)
        description = payload.get("description", "") if isinstance(payload, dict) else ""
        raise ApiError(f"HTTP {status}", status, retry_after, description) from None
    except (URLError, OSError, ValueError):
        raise ApiError("сетевая ошибка или некорректный ответ API") from None
