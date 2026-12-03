import time
from collections.abc import Iterator
from datetime import datetime
from urllib.parse import urlencode

from .http import ApiError, request_json


class YouTubeClient:
    def __init__(self, key: str, request_interval: float):
        self._key = key
        self._request_interval = request_interval
        self._next_request = 0.0

    def _get(self, resource: str, **params):
        time.sleep(max(0, self._next_request - time.monotonic()))
        self._next_request = time.monotonic() + self._request_interval
        query = urlencode(params)
        payload = request_json(
            f"https://www.googleapis.com/youtube/v3/{resource}?{query}",
            headers={"X-Goog-Api-Key": self._key},
        )
        if "error" in payload:
            raise ApiError("YouTube API отклонил запрос", payload["error"].get("code"))
        return payload

    def channel(self, handle: str) -> tuple[str, str]:
        payload = self._get("channels", part="snippet", forHandle=handle)
        items = payload["items"]
        if not items:
            raise ApiError(f"YouTube-канал {handle} не найден", 404)
        return items[0]["id"], items[0]["snippet"]["title"]

    def _pages(self, resource: str, **params) -> Iterator[dict]:
        page_token = ""
        while True:
            payload = self._get(
                resource, part="snippet", maxResults=100,
                textFormat="plainText", pageToken=page_token, **params,
            )
            yield from payload["items"]
            page_token = payload.get("nextPageToken", "")
            if not page_token:
                return

    def comments(self, channel_id: str, since: float) -> Iterator[dict]:
        threads = self._pages(
            "commentThreads", allThreadsRelatedToChannelId=channel_id, order="time",
        )
        for thread in threads:
            snippet = thread["snippet"]
            top = snippet["topLevelComment"]
            video_id = snippet["videoId"]
            if self._published(top) >= since:
                yield self._notification(top, video_id, is_reply=False)
            if not snippet["totalReplyCount"]:
                continue
            try:
                for reply in self._pages("comments", parentId=top["id"]):
                    if self._published(reply) >= since:
                        yield self._notification(reply, video_id, is_reply=True)
            except ApiError as error:
                # A thread can disappear between listing it and requesting replies.
                if error.code != 404:
                    raise

    @staticmethod
    def _published(comment: dict) -> float:
        return datetime.fromisoformat(
            comment["snippet"]["publishedAt"].replace("Z", "+00:00")
        ).timestamp()

    @staticmethod
    def _notification(comment: dict, video_id: str, *, is_reply: bool) -> dict:
        snippet = comment["snippet"]
        query = urlencode({"v": video_id, "lc": comment["id"]})
        return {
            "id": comment["id"],
            "text": snippet["textDisplay"],
            "author": snippet["authorDisplayName"],
            "url": f"https://www.youtube.com/watch?{query}",
            "is_reply": is_reply,
        }
