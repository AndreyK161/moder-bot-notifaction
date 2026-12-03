import argparse
import logging
from pathlib import Path

from .config import load_config
from .integrations.http import ApiError
from .integrations.telegram import TelegramBot
from .service import run_notifications
from .youtube_service import start_youtube

LOG = logging.getLogger(__name__)


def main() -> int:
    parser = argparse.ArgumentParser(description="Уведомления о комментариях ВКонтакте в Telegram")
    parser.add_argument("--config", type=Path, default=Path(".env"))
    parser.add_argument("--chat-ids", action="store_true", help="показать ID чатов для настройки")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        settings = load_config(args.config, chat_ids_only=args.chat_ids)
    except (OSError, KeyError, TypeError, ValueError):
        parser.error(f"Проверьте настройки в {args.config}. Пример находится в .env.example.")

    telegram = TelegramBot(settings.telegram_token)
    try:
        if args.chat_ids:
            chats = telegram.chat_ids()
            for chat_id, name in chats.items():
                print(f"{chat_id}  {name}")
            if not chats:
                print("Чаты не найдены. Отправьте /start в личном чате или /id@имя_бота в группе.")
        else:
            telegram.get_identity()
            if settings.youtube_key:
                start_youtube(settings, telegram)
            run_notifications(settings.groups, telegram, settings.chat_ids)
    except ApiError as error:
        LOG.error("Проверьте подключение к Telegram (%s)", error)
        return 1
    except KeyboardInterrupt:
        pass
    return 0
