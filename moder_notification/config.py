from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class VkGroup:
    id: int
    name: str
    token: str = field(repr=False)
    read_token: str = field(default="", repr=False)


@dataclass(frozen=True)
class Settings:
    telegram_token: str = field(repr=False)
    chat_ids: tuple[int, ...] = ()
    groups: tuple[VkGroup, ...] = ()
    youtube_key: str = field(default="", repr=False)
    youtube_channels: tuple[str, ...] = ()


def load_config(path: Path, *, chat_ids_only: bool) -> Settings:
    config = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, separator, value = line.partition("=")
        if not separator or not key.strip().isidentifier():
            raise ValueError
        value = value.strip()
        if len(value) >= 2 and value[0] in ("'", '"') and value[-1] == value[0]:
            value = value[1:-1]
        config[key.strip()] = value

    token = config["TELEGRAM_BOT_TOKEN"]
    if not token:
        raise ValueError
    if chat_ids_only:
        return Settings(telegram_token=token)

    chats = [int(chat) for chat in config["TELEGRAM_CHAT_IDS"].split(",")]
    if 0 in chats:
        raise ValueError
    groups = []
    group_ids = set()
    prefix = "VK_GROUP_ID_"
    for key, value in config.items():
        if not key.startswith(prefix):
            continue
        suffix = key[len(prefix):]
        group_id = int(value)
        if not suffix.isdecimal() or group_id <= 0 or group_id in group_ids:
            raise ValueError
        vk_token = config[f"VK_GROUP_TOKEN_{suffix}"]
        name = config.get(f"VK_GROUP_NAME_{suffix}", "")
        if not vk_token or len(name) > 100:
            raise ValueError
        group_ids.add(group_id)
        groups.append(VkGroup(
            id=group_id, name=name, token=vk_token,
            read_token=config.get("VK_READ_TOKEN", ""),
        ))
    if not groups:
        raise ValueError
    youtube_key = config.get("YOUTUBE_API_KEY", "")
    youtube_channels = ()
    if youtube_key:
        handles = config.get("YOUTUBE_CHANNELS", "@stanislavsviridenko,@pravburo")
        youtube_channels = tuple(dict.fromkeys(handle.strip() for handle in handles.split(",")))
        if any(not handle.startswith("@") or len(handle) < 2 for handle in youtube_channels):
            raise ValueError
    return Settings(
        telegram_token=token,
        chat_ids=tuple(dict.fromkeys(chats)),
        groups=tuple(groups),
        youtube_key=youtube_key,
        youtube_channels=youtube_channels,
    )
