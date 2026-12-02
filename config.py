"""โหลดและตรวจสอบค่าตั้งต้นจาก .env และ channels.json"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

# YouTube channel ID ขึ้นต้นด้วย UC ตามด้วยอักขระ 22 ตัว
CHANNEL_ID_RE = re.compile(r"^UC[0-9A-Za-z_-]{22}$")


class ConfigError(RuntimeError):
    """ค่า config ไม่ถูกต้อง อ่านแล้วแก้ตามข้อความได้เลย"""


@dataclass(frozen=True)
class ChannelConfig:
    name: str
    youtube_channel_id: str
    discord_channel_id: int
    notify_role_id: int | None = None


@dataclass(frozen=True)
class Settings:
    token: str
    bot_name: str
    channels: tuple[ChannelConfig, ...]
    poll_interval: int
    enable_poller: bool
    database_path: Path
    post_existing_on_first_run: bool
    max_video_age_hours: int
    ignore_shorts: bool
    ignore_keywords: tuple[str, ...]
    guild_id: int | None
    notify_role_id: int | None
    mention_everyone: bool
    message_template: str


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in {"1", "true", "yes", "y", "on"}


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw.strip())
    except ValueError as exc:
        raise ConfigError(f"{name} ต้องเป็นตัวเลข แต่ได้ค่า {raw!r}") from exc


def _parse_optional_int(value, field: str) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"{field} ต้องเป็นตัวเลขหรือ null แต่ได้ค่า {value!r}") from exc


def _load_channel_list() -> list[dict]:
    path = BASE_DIR / "channels.json"
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError as exc:
            raise ConfigError(
                f"channels.json อ่านไม่ได้ (JSON ผิดรูปที่บรรทัด {exc.lineno} คอลัมน์ {exc.colno})"
            ) from exc
        if isinstance(data, dict):
            channels = data.get("channels", [])
        else:
            channels = data
        if not isinstance(channels, list):
            raise ConfigError("channels.json ต้องมีค่า \"channels\" เป็น list")
        return channels

    # ถ้าไม่มีไฟล์ ใช้ค่าจาก .env แบบช่องเดียว
    youtube_id = (os.getenv("YOUTUBE_CHANNEL_ID") or "").strip()
    discord_id = (os.getenv("DISCORD_CHANNEL_ID") or "").strip()
    if youtube_id and discord_id:
        return [{"youtube_channel_id": youtube_id, "discord_channel_id": discord_id}]
    return []


def _build_channels(raw_channels: list[dict]) -> tuple[ChannelConfig, ...]:
    channels: list[ChannelConfig] = []
    for index, raw in enumerate(raw_channels, start=1):
        if not isinstance(raw, dict):
            raise ConfigError(f"ช่องที่ {index} ใน channels.json ต้องเป็น object")

        label = f"ช่องที่ {index}"
        youtube_id = str(raw.get("youtube_channel_id") or "").strip()
        if not youtube_id:
            raise ConfigError(
                f"{label}: ยังไม่ได้ใส่ youtube_channel_id "
                "(หาได้ด้วยคำสั่ง: python resolve_channel.py @ชื่อช่อง)"
            )
        if not CHANNEL_ID_RE.match(youtube_id):
            raise ConfigError(
                f"{label}: youtube_channel_id {youtube_id!r} ไม่ถูกต้อง "
                "ต้องขึ้นต้นด้วย UC และยาว 24 ตัวอักษร"
            )

        discord_raw = raw.get("discord_channel_id")
        try:
            discord_id = int(discord_raw)
        except (TypeError, ValueError) as exc:
            raise ConfigError(
                f"{label}: discord_channel_id ต้องเป็นตัวเลข (Channel ID) แต่ได้ค่า {discord_raw!r}"
            ) from exc
        if discord_id <= 0:
            raise ConfigError(f"{label}: ยังไม่ได้ใส่ discord_channel_id")

        name = str(raw.get("name") or "").strip() or youtube_id
        role_id = _parse_optional_int(raw.get("notify_role_id"), f"{label}: notify_role_id")
        channels.append(
            ChannelConfig(
                name=name,
                youtube_channel_id=youtube_id,
                discord_channel_id=discord_id,
                notify_role_id=role_id,
            )
        )
    return tuple(channels)


def load_settings() -> Settings:
    token = (os.getenv("DISCORD_TOKEN") or "").strip()
    if not token:
        raise ConfigError(
            "ยังไม่ได้ใส่ DISCORD_TOKEN ในไฟล์ .env "
            "(คัดลอก .env.example เป็น .env แล้วใส่โทเคนบอท)"
        )

    channels = _build_channels(_load_channel_list())
    if not channels:
        raise ConfigError(
            "ยังไม่มีช่องให้ติดตาม กรุณาแก้ไฟล์ channels.json "
            "หรือใส่ YOUTUBE_CHANNEL_ID และ DISCORD_CHANNEL_ID ใน .env"
        )

    poll_interval = _env_int("POLL_INTERVAL", 300)
    if poll_interval < 60:
        raise ConfigError("POLL_INTERVAL ต้องไม่น้อยกว่า 60 วินาที (แนะนำ 300)")

    max_age = _env_int("MAX_VIDEO_AGE_HOURS", 0)
    if max_age < 0:
        raise ConfigError("MAX_VIDEO_AGE_HOURS ต้องเป็น 0 หรือมากกว่า")

    database_raw = (os.getenv("DATABASE_PATH") or "data/notifier.db").strip()
    database_path = Path(database_raw)
    if not database_path.is_absolute():
        database_path = BASE_DIR / database_path

    keywords = tuple(
        keyword.strip().lower()
        for keyword in (os.getenv("IGNORE_KEYWORDS") or "").split(",")
        if keyword.strip()
    )

    return Settings(
        token=token,
        bot_name=(os.getenv("BOT_NAME") or "").strip(),
        channels=channels,
        poll_interval=poll_interval,
        enable_poller=_env_bool("ENABLE_POLLER", True),
        database_path=database_path,
        post_existing_on_first_run=_env_bool("POST_EXISTING_ON_FIRST_RUN", False),
        max_video_age_hours=max_age,
        ignore_shorts=_env_bool("IGNORE_SHORTS", False),
        ignore_keywords=keywords,
        guild_id=_env_int("GUILD_ID", 0) or None,
        notify_role_id=_env_int("NOTIFY_ROLE_ID", 0) or None,
        mention_everyone=_env_bool("MENTION_EVERYONE", False),
        message_template=(os.getenv("MESSAGE_TEMPLATE") or "").strip(),
    )
