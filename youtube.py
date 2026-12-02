"""ดึงรายการคลิปใหม่จาก YouTube ผ่าน RSS feed (ไม่ต้องใช้ API key)"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timezone

import aiohttp

RSS_URL = "https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"

NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
    "media": "http://search.yahoo.com/mrss/",
}


class YouTubeError(RuntimeError):
    """ดึง feed ไม่สำเร็จ"""


@dataclass(frozen=True)
class Video:
    video_id: str
    channel_id: str
    title: str
    url: str
    published_at: datetime
    author: str
    description: str
    is_short: bool

    @property
    def channel_url(self) -> str:
        return f"https://www.youtube.com/channel/{self.channel_id}"


def _text(element: ET.Element | None) -> str:
    if element is None or element.text is None:
        return ""
    return element.text.strip()


def _parse_datetime(raw: str) -> datetime:
    if raw:
        try:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    return datetime.now(timezone.utc)


def parse_feed(xml_text: str, channel_id: str) -> list[Video]:
    """แปลง XML ของ RSS เป็น list[Video] (เรียงตามที่ feed ให้มา = ใหม่สุดก่อน)"""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise YouTubeError(f"อ่าน XML จาก YouTube ไม่ได้: {exc}") from exc

    channel_title = _text(root.find("atom:title", NS))
    videos: list[Video] = []

    for entry in root.findall("atom:entry", NS):
        video_id = _text(entry.find("yt:videoId", NS))
        if not video_id:
            continue

        title = _text(entry.find("atom:title", NS)) or "(ไม่มีชื่อคลิป)"
        published = _parse_datetime(_text(entry.find("atom:published", NS)))
        author = _text(entry.find("atom:author/atom:name", NS)) or channel_title or channel_id
        description = _text(entry.find("media:group/media:description", NS))

        link_element = entry.find("atom:link[@rel='alternate']", NS)
        url = ""
        if link_element is not None:
            url = (link_element.get("href") or "").strip()
        if not url:
            url = f"https://www.youtube.com/watch?v={video_id}"

        videos.append(
            Video(
                video_id=video_id,
                channel_id=channel_id,
                title=title,
                url=url,
                published_at=published,
                author=author,
                description=description,
                is_short="/shorts/" in url or "#shorts" in title.lower(),
            )
        )

    return videos


async def fetch_videos(session: aiohttp.ClientSession, channel_id: str) -> list[Video]:
    """ดึงคลิปล่าสุดของช่อง (RSS ให้สูงสุด ~15 รายการล่าสุด)"""
    url = RSS_URL.format(channel_id=channel_id)
    try:
        async with session.get(url) as response:
            if response.status == 404:
                raise YouTubeError(
                    f"ไม่พบช่อง YouTube id={channel_id} (ID อาจผิดหรือช่องถูกลบ)"
                )
            if response.status != 200:
                raise YouTubeError(f"YouTube ตอบกลับ HTTP {response.status}")
            body = await response.text()
    except aiohttp.ClientError as exc:
        raise YouTubeError(f"เชื่อมต่อ YouTube ไม่ได้: {exc}") from exc

    return parse_feed(body, channel_id)
