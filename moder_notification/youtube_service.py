import logging
import sqlite3
import threading
import time
from pathlib import Path

from .config import Settings
from .integrations.http import ApiError
from .integrations.telegram import TelegramBot
from .integrations.youtube import YouTubeClient
from .youtube_state import YouTubeState

LOG = logging.getLogger(__name__)
STATE_PATH = Path("data/youtube.sqlite3")


def format_youtube(comment: dict, channel: str) -> list[str]:
    kind = "Новый ответ" if comment["is_reply"] else "Новый комментарий"
    header = f"{kind} · YouTube · {channel[:100]}"
    author = comment["author"][:100]
    body = comment["text"] or "[Без текста]"
    return [
        f"{header}\n\nАвтор: {author}\n\n{body[start:start + 1500]}\n\n{comment['url']}"
        for start in range(0, len(body), 1500)
    ]


def watch_channel(handle: str, settings: Settings):
    state = YouTubeState(STATE_PATH)
    since = state.start_channel(handle)
    # Share an 8,000-unit daily request budget across configured channels.
    request_interval = 86400 * len(settings.youtube_channels) / 8000
    client = YouTubeClient(settings.youtube_key, request_interval)
    channel = None
    delay = 30
    try:
        while True:
            try:
                if channel is None:
                    channel = client.channel(handle)
                    LOG.info("Подключён YouTube %s", handle)
                channel_id, title = channel
                count = 0
                for comment in client.comments(channel_id, since):
                    state.enqueue(
                        channel_id, comment["id"], settings.chat_ids,
                        format_youtube(comment, title),
                    )
                    count += 1
                LOG.info("YouTube %s: обход завершён, подходящих комментариев %s", handle, count)
                delay = 30
                time.sleep(120)
            except (ApiError, KeyError, TypeError, ValueError, sqlite3.Error) as error:
                reason = str(error) if isinstance(error, ApiError) else type(error).__name__
                if isinstance(error, ApiError) and error.code == 403:
                    delay = 3600
                LOG.warning("YouTube %s: %s. Повтор через %s с", handle, reason, delay)
                time.sleep(delay)
                delay = min(delay * 2, 3600)
    finally:
        state.close()


def deliver_youtube(telegram: TelegramBot, chat_ids: tuple[int, ...]):
    state = YouTubeState(STATE_PATH)
    try:
        while True:
            try:
                available_chats = tuple(chat for chat in chat_ids if telegram.can_send(chat))
                for delivery_id, chat_id, message in state.pending(available_chats):
                    if telegram.send_message(chat_id, message):
                        state.mark_sent(delivery_id)
            except (ApiError, sqlite3.Error) as error:
                LOG.error("Ошибка доставки YouTube: %s", type(error).__name__)
            time.sleep(10)
    finally:
        state.close()


def start_youtube(settings: Settings, telegram: TelegramBot):
    state = YouTubeState(STATE_PATH)
    try:
        for handle in settings.youtube_channels:
            state.start_channel(handle)
    finally:
        state.close()
    threading.Thread(
        target=deliver_youtube, args=(telegram, settings.chat_ids),
        name="youtube-delivery", daemon=True,
    ).start()
    for handle in settings.youtube_channels:
        threading.Thread(
            target=watch_channel, args=(handle, settings), name=f"youtube-{handle}", daemon=True,
        ).start()
