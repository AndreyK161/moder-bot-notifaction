from dataclasses import dataclass


@dataclass(frozen=True)
class WallComment:
    text: str
    url: str
    has_attachments: bool


def format_comment(comment: WallComment, community: str) -> list[str]:
    body = comment.text
    if not body:
        body = "[Комментарий с вложением]" if comment.has_attachments else "[Без текста]"
    header = f"Новый комментарий · {community}"

    # Keep each message below Telegram's limit, including emoji and the URL.
    chunk_size = 1700
    return [
        f"{header}\n\n{body[start:start + chunk_size]}\n\n{comment.url}"
        for start in range(0, len(body), chunk_size)
    ]
