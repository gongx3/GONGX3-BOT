"""หา YouTube channel ID จากชื่อช่อง / URL

วิธีใช้:
    python resolve_channel.py "@MrBeast"
    python resolve_channel.py https://www.youtube.com/@MrBeast
    python resolve_channel.py https://www.youtube.com/channel/UCxxxxxxxxxxxxxxxxxxxxxx

หมายเหตุ: ใน PowerShell ต้องใส่เครื่องหมายคำพูดครอบ @ชื่อช่อง
"""

from __future__ import annotations

import re
import sys
import urllib.error
import urllib.request

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
CHANNEL_ID_RE = re.compile(r"UC[0-9A-Za-z_-]{22}")


def _to_url(value: str) -> str:
    value = value.strip()
    if value.startswith("http://") or value.startswith("https://"):
        return value
    if value.startswith("@"):
        return f"https://www.youtube.com/{value}"
    return f"https://www.youtube.com/@{value}"


def resolve(value: str) -> str:
    direct = CHANNEL_ID_RE.fullmatch(value.strip())
    if direct:
        return direct.group(0)

    url = _to_url(value)
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept-Language": "en-US,en;q=0.9",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            html = response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"เปิดหน้า {url} ไม่ได้ (HTTP {exc.code})") from exc
    except urllib.error.URLError as exc:
        raise SystemExit(f"เชื่อมต่ออินเทอร์เน็ตไม่ได้: {exc.reason}") from exc

    for pattern in (
        r'"channelId":"(UC[0-9A-Za-z_-]{22})"',
        r'"externalId":"(UC[0-9A-Za-z_-]{22})"',
        r'channel_id=(UC[0-9A-Za-z_-]{22})',
    ):
        match = re.search(pattern, html)
        if match:
            return match.group(1)

    raise SystemExit(
        "หา channel ID ไม่เจอ ลองเปิดหน้าช่องในเบราว์เซอร์แล้วคัดลอก URL "
        "แบบ https://www.youtube.com/channel/UC... มาใส่แทน"
    )


def main() -> None:
    if len(sys.argv) < 2:
        print(__doc__)
        raise SystemExit(1)

    channel_id = resolve(sys.argv[1])
    print(f"\nYouTube channel ID: {channel_id}")
    print(f"RSS feed          : https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}")
    print("\nนำค่า ID ไปใส่ใน channels.json ที่ช่อง youtube_channel_id")


if __name__ == "__main__":
    main()
