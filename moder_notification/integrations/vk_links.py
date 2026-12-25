import json
import logging
import time
from pathlib import Path

from .http import ApiError, request_json

LOG = logging.getLogger(__name__)


class VkLinks:
    def __init__(self, read_token: str = ""):
        self._read_token = read_token
        self._known = json.loads(
            Path(__file__).with_name("vk_clip_links.json").read_text(encoding="utf-8")
        )
        self._cache = {}
        self._retry_after = 0.0

    def comment_url(self, owner: int, post: int, wall_url: str) -> str:
        post_key = f"{owner}_{post}"
        if post_key in self._known:
            return self._known[post_key]
        cached = self._cache.get(post_key)
        if cached and cached[0] > time.monotonic():
            return cached[1] or wall_url
        if not self._read_token or time.monotonic() < self._retry_after:
            return wall_url
        try:
            payload = request_json(
                "https://api.vk.com/method/wall.getById",
                form={"posts": post_key, "access_token": self._read_token, "v": "5.199"},
            )
            if "error" in payload:
                raise ApiError(
                    "VK отклонил чтение записи", payload["error"].get("error_code"),
                )
            response = payload["response"]
            posts = response["items"] if isinstance(response, dict) else response
            clip_url = self._clip_url(posts, owner, post)
            if len(self._cache) >= 1024:
                self._cache.pop(next(iter(self._cache)))
            self._cache[post_key] = (time.monotonic() + 3600, clip_url)
            return clip_url or wall_url
        except (ApiError, KeyError, TypeError, ValueError, AttributeError) as error:
            code = error.code if isinstance(error, ApiError) else "ответ API"
            LOG.warning("Не удалось определить клип для %s (%s)", post_key, code)
            self._retry_after = time.monotonic() + 60
            return wall_url

    @staticmethod
    def _clip_url(posts, owner: int, post_id: int):
        for post in posts:
            if post.get("owner_id") != owner or post.get("id") != post_id:
                continue
            for attachment in post.get("attachments", []):
                kind = attachment.get("type")
                media = attachment.get(kind, {})
                if kind == "clip" or (kind == "video" and media.get("type") == "short_video"):
                    media_owner = int(media["owner_id"])
                    media_id = int(media["id"])
                    return f"https://vk.ru/clip{media_owner}_{media_id}?c=1"
        return None
