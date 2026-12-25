import logging
import time
from collections.abc import Iterator
from urllib.parse import urlencode, urlsplit

from ..config import VkGroup
from ..notifications import WallComment
from .http import ApiError, request_json
from .vk_links import VkLinks

API_URL = "https://api.vk.com/method"
API_VERSION = "5.199"
LOG = logging.getLogger(__name__)


class VkLongPoll:
    def __init__(self, group: VkGroup):
        self.group = group
        self._links = VkLinks(group.read_token)

    def comments(self) -> Iterator[WallComment]:
        server = None
        cursor = None
        delay = 1
        while True:
            try:
                if server is None:
                    server = self._get_server()
                    if cursor is None:
                        cursor = server["ts"]
                    LOG.info("Подключён VK Long Poll, сообщество %s", self.group.id)
                batch = self._poll(server, cursor)
                failure = batch.get("failed")
                if failure == 1:
                    LOG.warning(
                        "Курсор VK устарел, часть событий могла быть пропущена (%s)",
                        self.group.id,
                    )
                    cursor = batch["ts"]
                elif failure == 2:
                    server = None
                elif failure == 3:
                    LOG.warning("VK сбросил историю Long Poll, сообщество %s", self.group.id)
                    server = cursor = None
                elif failure is not None:
                    raise ApiError(f"Long Poll, код {failure}")
                else:
                    next_cursor = batch["ts"]
                    yield from self._parse_comments(batch["updates"])
                    cursor = next_cursor
                delay = 1
            except (ApiError, AttributeError, KeyError, TypeError, ValueError) as error:
                reason = str(error) if isinstance(error, ApiError) else "некорректный ответ VK"
                LOG.warning(
                    "Сообщество %s, %s. Повтор через %s с", self.group.id, reason, delay
                )
                time.sleep(delay)
                delay = min(delay * 2, 60)

    def _get_server(self):
        payload = request_json(
            f"{API_URL}/groups.getLongPollServer",
            form={
                "group_id": self.group.id,
                "access_token": self.group.token,
                "v": API_VERSION,
            },
        )
        if "error" in payload:
            raise ApiError(f"VK API, код {payload['error'].get('error_code')}")
        server = payload["response"]
        if urlsplit(server["server"]).scheme != "https":
            raise ApiError("VK вернул адрес Long Poll без HTTPS")
        return server

    @staticmethod
    def _poll(server, cursor):
        url = server["server"]
        params = urlencode({"act": "a_check", "key": server["key"], "ts": cursor, "wait": 25})
        separator = "&" if urlsplit(url).query else "?"
        return request_json(f"{url}{separator}{params}")

    def _parse_comments(self, updates) -> Iterator[WallComment]:
        for event in updates:
            try:
                if event.get("type") != "wall_reply_new":
                    continue
                if event.get("group_id", self.group.id) != self.group.id:
                    continue
                comment = event["object"]
                params = {"reply": int(comment["id"])}
                parents = comment.get("parents_stack")
                if parents:
                    params["thread"] = int(parents[0])
                owner = int(comment.get("owner_id", -self.group.id))
                post = int(comment["post_id"])
                url = f"https://vk.com/wall{owner}_{post}?{urlencode(params)}"
                url = self._links.comment_url(owner, post, url)
                body = comment.get("text", "").strip()
            except (AttributeError, KeyError, TypeError, ValueError):
                LOG.warning("Некорректное событие от VK, сообщество %s", self.group.id)
                continue
            yield WallComment(text=body, url=url, has_attachments=bool(comment.get("attachments")))
