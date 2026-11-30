import logging
import time

from .http import ApiError, request_json

LOG = logging.getLogger(__name__)


class TelegramBot:
    def __init__(self, token: str):
        self._token = token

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
                    LOG.error("Уведомление для чата %s не доставлено (%s)", chat_id, error)
                    return False
                time.sleep(max(2 ** attempt, error.retry_after))
        return False

    def _call(self, method: str, **form):
        payload = request_json(f"https://api.telegram.org/bot{self._token}/{method}", form=form)
        if not payload.get("ok"):
            status = payload.get("error_code")
            retry_after = payload.get("parameters", {}).get("retry_after", 0)
            raise ApiError(f"Telegram API, код {status}", status, retry_after)
        return payload["result"]
