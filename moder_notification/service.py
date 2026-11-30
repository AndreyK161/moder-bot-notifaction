import threading

from .config import VkGroup
from .integrations.telegram import TelegramBot
from .integrations.vk import VkLongPoll
from .notifications import format_comment


def watch_group(group: VkGroup, telegram: TelegramBot, chat_ids: tuple[int, ...]) -> None:
    community = group.name or f"VK {group.id}"
    for comment in VkLongPoll(group).comments():
        messages = format_comment(comment, community)
        for chat_id in chat_ids:
            for message in messages:
                if not telegram.send_message(chat_id, message):
                    break


def run_notifications(
    groups: tuple[VkGroup, ...], telegram: TelegramBot, chat_ids: tuple[int, ...]
) -> None:
    for group in groups:
        worker = threading.Thread(
            target=watch_group,
            args=(group, telegram, chat_ids),
            daemon=True,
            name=f"vk-{group.id}",
        )
        worker.start()
    threading.Event().wait()
