"""ตรวจคลิปใหม่จาก YouTube แล้วแจ้ง Discord แบบไม่ต้องมีเซิร์ฟเวอร์

ออกแบบมาสำหรับรันบน GitHub Actions ตาม cron (ทุก ~5 นาที)
ตัวสคริปต์จะจำว่าคลิปไหนแจ้งไปแล้วในไฟล์ state/seen.json
ซึ่ง workflow จะ commit กลับเข้า repo ให้เอง

ตัวเลือกที่รองรับ (อ่านจาก environment variable):
    DISCORD_WEBHOOK_URL     URL ของ webhook ในห้อง Discord (แนะนำ ง่ายและปลอดภัย)
    DISCORD_WEBHOOK_URLS    webhook เพิ่มเติม คั่นด้วย comma (ส่งหลายห้อง/หลายเซิร์ฟเวอร์)
    DISCORD_TOKEN           โทเคนบอท (ใช้แทน webhook ได้) + discord_channel_id ใน channels.json
    IGNORE_SHORTS           true = ข้าม Shorts
    IGNORE_KEYWORDS         คำที่เจอในชื่อ/คำอธิบายแล้วข้าม คั่นด้วย comma
    MAX_VIDEO_AGE_HOURS     ไม่แจ้งคลิปที่เก่ากว่านี้ (0 = ไม่จำกัด)
    NOTIFY_ROLE_ID          role ที่จะ ping ทุกครั้ง
    MESSAGE_TEMPLATE        ข้อความนำหน้า embed รองรับ {name} {channel} {title} {url}

วิธีรันมือ:
    python gh_notify.py             # ตรวจและแจ้งคลิปใหม่ (โหมดปกติ)
    python gh_notify.py --test      # ส่งคลิปใหม่สุด 1 คลิปเป็นตัวอย่าง (ไม่แตะ state)
    python gh_notify.py --dry-run   # ดูว่าจะแจ้งอะไร แต่ไม่ส่งและไม่บันทึก
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import aiohttp

from youtube import Video, YouTubeError, fetch_videos

ROOT = Path(__file__).resolve().parent
STATE_PATH = ROOT / "state" / "seen.json"
CHANNELS_PATH = ROOT / "channels.json"

EMBED_COLOR = 0xE01B24
# เก็บ id ต่อช่องไว้เท่านี้พอ (RSS ให้มาแค่ 15 คลิปล่าสุดอยู่แล้ว)
MAX_IDS_PER_CHANNEL = 200


# ---------------------------------------------------------------------- #
# helper
# ---------------------------------------------------------------------- #
def log(message: str) -> None:
    print(message, flush=True)


def env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in {"1", "true", "yes", "y", "on"}


def env_int(name: str, default: int) -> int:
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        log(f"!! {name} ต้องเป็นตัวเลข แต่ได้ค่า {raw!r} — ใช้ค่าเริ่มต้น {default} แทน")
        return default


class SafeDict(dict):
    """format_map แล้วไม่พังถ้า template มี {placeholder} ที่เราไม่ได้ให้"""

    def __missing__(self, key):  # noqa: D105
        return "{" + key + "}"


# ---------------------------------------------------------------------- #
# config / state
# ---------------------------------------------------------------------- #
def load_channels() -> list[dict]:
    if not CHANNELS_PATH.exists():
        raise SystemExit(f"ไม่พบไฟล์ {CHANNELS_PATH}")

    data = json.loads(CHANNELS_PATH.read_text(encoding="utf-8-sig"))
    channels = data.get("channels", []) if isinstance(data, dict) else data
    if not isinstance(channels, list) or not channels:
        raise SystemExit("channels.json ต้องมีรายการช่องอย่างน้อย 1 ช่อง")

    result = []
    for index, raw in enumerate(channels, start=1):
        youtube_id = str(raw.get("youtube_channel_id") or "").strip()
        if not youtube_id:
            raise SystemExit(f"ช่องที่ {index}: ยังไม่ได้ใส่ youtube_channel_id")
        result.append(
            {
                "name": str(raw.get("name") or "").strip() or youtube_id,
                "youtube_channel_id": youtube_id,
                "discord_channel_id": str(raw.get("discord_channel_id") or "").strip(),
                "notify_role_id": str(raw.get("notify_role_id") or "").strip() or None,
            }
        )
    return result


def load_state() -> dict:
    if not STATE_PATH.exists():
        return {"version": 1, "channels": {}}
    try:
        state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        log("!! state/seen.json อ่านไม่ได้ — เริ่มนับใหม่ (จะไม่แจ้งย้อนหลัง)")
        return {"version": 1, "channels": {}}
    state.setdefault("version", 1)
    state.setdefault("channels", {})
    return state


def save_state(state: dict) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(
        json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def channel_state(state: dict, youtube_id: str) -> dict:
    entry = state["channels"].get(youtube_id)
    if entry is None:
        entry = {"baseline": False, "ids": []}
        state["channels"][youtube_id] = entry
    entry.setdefault("ids", [])
    entry.setdefault("baseline", False)
    return entry


# ---------------------------------------------------------------------- #
# filter
# ---------------------------------------------------------------------- #
def skip_reason(video: Video, ignore_shorts: bool, keywords: tuple[str, ...], max_age_hours: int) -> str | None:
    if ignore_shorts and video.is_short:
        return "เป็น Shorts"

    haystack = f"{video.title}\n{video.description}".lower()
    for keyword in keywords:
        if keyword and keyword in haystack:
            return f"ตรงกับคำที่ตั้งให้ข้าม: {keyword}"

    if max_age_hours > 0:
        age = datetime.now(timezone.utc) - video.published_at
        if age > timedelta(hours=max_age_hours):
            return f"เก่ากว่า {max_age_hours} ชั่วโมง"

    return None


# ---------------------------------------------------------------------- #
# Discord
# ---------------------------------------------------------------------- #
def build_payload(
    video: Video,
    channel_name: str,
    role_id: str | None,
    template: str,
    mention_everyone: bool,
) -> dict:
    description = video.description.strip()
    if len(description) > 180:
        description = description[:177].rstrip() + "..."

    embed: dict = {
        "title": "🎬 คลิปใหม่มาแล้ว!",
        "url": video.url,
        "color": EMBED_COLOR,
        "timestamp": video.published_at.astimezone(timezone.utc).isoformat(),
        "author": {"name": video.author or channel_name, "url": video.channel_url},
        "image": {"url": f"https://i.ytimg.com/vi/{video.video_id}/hqdefault.jpg"},
        "fields": [
            {"name": "ชื่อคลิป", "value": video.title[:1024], "inline": False},
            {
                "name": "เผยแพร่เมื่อ",
                "value": f"<t:{int(video.published_at.timestamp())}:R>",
                "inline": True,
            },
        ],
        "footer": {"text": f"แจ้งเตือนจาก {channel_name}"},
    }
    if description:
        embed["description"] = description

    parts: list[str] = []
    if role_id:
        parts.append(f"<@&{role_id}>")
    if template:
        parts.append(
            template.format_map(
                SafeDict(
                    name=channel_name,
                    channel=video.author or channel_name,
                    title=video.title,
                    url=video.url,
                )
            )
        )

    payload: dict = {"embeds": [embed]}
    content = "\n".join(part for part in parts if part).strip()
    if content:
        payload["content"] = content

    allowed: dict = {"parse": ["roles"]}
    if mention_everyone:
        allowed["parse"].append("everyone")
    payload["allowed_mentions"] = allowed
    return payload


def webhook_urls() -> list[str]:
    """รวม webhook ทั้งหมด: DISCORD_WEBHOOK_URL + DISCORD_WEBHOOK_URLS (คั่นด้วย comma/ขึ้นบรรทัดใหม่)"""
    candidates: list[str] = [os.getenv("DISCORD_WEBHOOK_URL") or ""]
    candidates += (os.getenv("DISCORD_WEBHOOK_URLS") or "").replace("\n", ",").split(",")

    urls: list[str] = []
    for candidate in candidates:
        url = candidate.strip()
        if url and url not in urls:
            urls.append(url)
    return urls


async def send_payload(
    session: aiohttp.ClientSession, channel: dict, payload: dict
) -> None:
    urls = webhook_urls()
    if urls:
        errors: list[str] = []
        for url in urls:
            separator = "&" if "?" in url else "?"
            try:
                async with session.post(f"{url}{separator}wait=true", json=payload) as response:
                    if response.status >= 300:
                        body = await response.text()
                        errors.append(f"{response.status}: {body[:200]}")
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{type(exc).__name__}: {exc}")
        if errors:
            raise RuntimeError(
                f"ส่ง webhook {len(errors)}/{len(urls)} ที่ไม่สำเร็จ: " + " | ".join(errors)
            )
        return

    token = (os.getenv("DISCORD_TOKEN") or "").strip()
    channel_id = channel["discord_channel_id"]
    if not token:
        raise SystemExit(
            "ยังไม่ได้ตั้ง DISCORD_WEBHOOK_URL / DISCORD_WEBHOOK_URLS หรือ DISCORD_TOKEN "
            "(ดูวิธีตั้งใน deploy/GITHUB-ACTIONS.md)"
        )
    if not channel_id.isdigit():
        raise SystemExit(
            f"ช่อง {channel['name']}: discord_channel_id ไม่ถูกต้อง ({channel_id!r})"
        )

    url = f"https://discord.com/api/v10/channels/{channel_id}/messages"
    headers = {"Authorization": f"Bot {token}"}
    async with session.post(url, json=payload, headers=headers) as response:
        if response.status >= 300:
            body = await response.text()
            raise RuntimeError(f"Discord ตอบกลับ {response.status}: {body[:600]}")


# ---------------------------------------------------------------------- #
# main
# ---------------------------------------------------------------------- #
async def process_channel(
    session: aiohttp.ClientSession,
    channel: dict,
    state: dict,
    *,
    dry_run: bool,
    test_mode: bool,
) -> bool:
    """คืน True ถ้า state เปลี่ยน"""

    youtube_id = channel["youtube_channel_id"]
    videos = await fetch_videos(session, youtube_id)
    if not videos:
        log(f"[{channel['name']}] feed ว่าง — ข้ามรอบนี้")
        return False

    videos.sort(key=lambda video: video.published_at)  # เก่าสุดก่อน
    entry = channel_state(state, youtube_id)
    seen = set(entry["ids"])

    ignore_shorts = env_bool("IGNORE_SHORTS", False)
    keywords = tuple(
        keyword.strip().lower()
        for keyword in (os.getenv("IGNORE_KEYWORDS") or "").split(",")
        if keyword.strip()
    )
    max_age = env_int("MAX_VIDEO_AGE_HOURS", 0)
    template = (os.getenv("MESSAGE_TEMPLATE") or "").strip()
    role_id = channel["notify_role_id"] or (os.getenv("NOTIFY_ROLE_ID") or "").strip() or None
    mention_everyone = env_bool("MENTION_EVERYONE", False)

    if test_mode:
        video = videos[-1]
        payload = build_payload(video, channel["name"], role_id, template, mention_everyone)
        log(f"[{channel['name']}] โหมดทดสอบ: ส่งคลิป {video.title!r}")
        if dry_run:
            log(json.dumps(payload, ensure_ascii=False, indent=2))
            return False
        await send_payload(session, channel, payload)
        return False

    first_time = not entry["baseline"]
    if first_time and not env_bool("POST_EXISTING_ON_FIRST_RUN", False):
        entry["ids"] = [video.video_id for video in videos][-MAX_IDS_PER_CHANNEL:]
        entry["baseline"] = True
        log(
            f"[{channel['name']}] รันครั้งแรก: จำคลิปเดิม {len(videos)} คลิปไว้ "
            "ไม่แจ้งย้อนหลัง"
        )
        return True

    posted = 0
    changed = False
    for video in videos:
        if video.video_id in seen:
            continue

        reason = skip_reason(video, ignore_shorts, keywords, max_age)
        if reason:
            log(f"[{channel['name']}] ข้ามคลิป {video.title!r} ({reason})")
            seen.add(video.video_id)
            entry["ids"].append(video.video_id)
            changed = True
            continue

        payload = build_payload(video, channel["name"], role_id, template, mention_everyone)
        if dry_run:
            log(f"[{channel['name']}] (dry-run) จะแจ้ง: {video.title!r} -> {video.url}")
            changed = True
            continue

        try:
            await send_payload(session, channel, payload)
        except Exception as exc:  # noqa: BLE001 - ต้องไม่บันทึกถ้าส่งไม่สำเร็จ
            log(f"!! [{channel['name']}] ส่งไม่สำเร็จ: {exc}")
            raise

        seen.add(video.video_id)
        entry["ids"].append(video.video_id)
        posted += 1
        changed = True
        log(f"[{channel['name']}] แจ้งเตือนคลิปใหม่: {video.title!r}")

    entry["baseline"] = True
    if len(entry["ids"]) > MAX_IDS_PER_CHANNEL:
        entry["ids"] = entry["ids"][-MAX_IDS_PER_CHANNEL:]

    if posted == 0:
        log(f"[{channel['name']}] ไม่มีคลิปใหม่")

    return changed


async def run(args: argparse.Namespace) -> int:
    channels = load_channels()
    state = load_state()

    targets = webhook_urls()
    if targets:
        log(f"เป้าหมายแจ้งเตือน: webhook {len(targets)} ห้อง")

    timeout = aiohttp.ClientTimeout(total=45)
    headers = {"User-Agent": "GONGX3-BOT-Notifier/1.2 (+https://github.com)"}

    failures = 0
    state_changed = False
    async with aiohttp.ClientSession(timeout=timeout, headers=headers) as session:
        for channel in channels:
            try:
                changed = await process_channel(
                    session, channel, state, dry_run=args.dry_run, test_mode=args.test
                )
                state_changed = state_changed or changed
            except YouTubeError as exc:
                failures += 1
                log(f"!! [{channel['name']}] ดึง RSS ไม่สำเร็จ: {exc}")
            except Exception as exc:  # noqa: BLE001
                failures += 1
                log(f"!! [{channel['name']}] ผิดพลาด: {exc}")

    if state_changed and not args.dry_run and not args.test:
        save_state(state)
        log("บันทึก state/seen.json แล้ว")

    return 1 if failures else 0


def main() -> None:
    parser = argparse.ArgumentParser(description="YouTube -> Discord notifier สำหรับ GitHub Actions")
    parser.add_argument("--test", action="store_true", help="ส่งคลิปใหม่สุด 1 คลิปเป็นตัวอย่าง")
    parser.add_argument("--dry-run", action="store_true", help="ไม่ส่งและไม่บันทึก state")
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001 - ไม่สำคัญ
            pass

    sys.exit(asyncio.run(run(args)))


if __name__ == "__main__":
    main()
