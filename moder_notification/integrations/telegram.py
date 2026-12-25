import logging
import threading
import time

from .http import ApiError, request_json

LOG = logging.getLogger(__name__)


class TelegramBot:
    def __init__(self, token: str):
        self._token = token
        self._retry_after = {}
        self._chat_locks = {}

    def can_send(self, chat_id: int) -> bool:
        return time.monotonic() >= self._retry_after.get(chat_id, 0)

    def get_identity(self):
        return self._call("getMe")

    def chat_ids(self) -> dict[int, str]:
        updates = self._call("getUpdates", timeout=20, allowed_updates='["message"]')
        chats = {}
        for update in updates:
            message = update.get("message", {})
            parts = message.get("text", "").split()
            if parts and parts[0].split("@", 1)[0] in {"/start", "/id"}:
                chat = message["chat"]
                chats[chat["id"]] = chat.get("title") or chat.get("first_name", "")
        return chats

    def send_message(self, chat_id: int, text: str) -> bool:
        lock = self._chat_locks.setdefault(chat_id, threading.Lock())
        with lock:
            if not self.can_send(chat_id):
                return False
            return self._send_message(chat_id, text)

    def _send_message(self, chat_id: int, text: str) -> bool:
        for attempt in range(4):
            try:
                self._call(
                    "sendMessage",
                    chat_id=chat_id,
                    text=text,
                    link_preview_options='{"is_disabled":true}',
                )
                return True
            except ApiError as error:
                temporary = error.code is None or error.code == 429 or error.code >= 500
                if not temporary or attempt == 3:
                    pause = max(60 if temporary else 300, error.retry_after)
                    self._retry_after[chat_id] = time.monotonic() + pause
                    description = " ".join(
                        str(error.description).replace(self._token, "[redacted]").split()
                    )[:200]
                    LOG.error(
                        "Уведомление для чата %s не доставлено (%s, %s). Повтор через %s с",
                        chat_id, error, description or "без описания", pause,
                    )
                    return False
                time.sleep(max(2 ** attempt, error.retry_after))
        return False

    def _call(self, method: str, **form):
        payload = request_json(f"https://api.telegram.org/bot{self._token}/{method}", form=form)
        if not payload.get("ok"):
            status = payload.get("error_code")
            retry_after = payload.get("parameters", {}).get("retry_after", 0)
            raise ApiError(
                f"Telegram API, код {status}", status, retry_after, payload.get("description", ""),
            )
        return payload["result"]
