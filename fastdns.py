"""เร่ง DNS ให้เฉพาะโปรเซสของบอท โดยถาม 1.1.1.1 โดยตรง

สาเหตุ: DNS ของเราเตอร์บางเครื่องตอบช้ามาก (10+ วินาที) ทำให้ตอน Discord
ส่ง slash command มา บอทต้องเปิด connection ใหม่ + resolve DNS ใหม่
แล้วตอบไม่ทันภายใน 3 วินาที (Discord ขึ้น "application did not respond")

โมดูลนี้จะแคช IP ของ host ที่บอทใช้ และถาม DNS สาธารณะแทนระบบ
ถ้าถามไม่ได้จะ fallback ไปใช้ DNS เดิมของเครื่อง
"""

from __future__ import annotations

import logging
import socket
import threading
import time

import dns.resolver

log = logging.getLogger("fastdns")

HOSTS = {
    "discord.com",
    "gateway.discord.gg",
    "cdn.discordapp.com",
    "media.discordapp.net",
    "www.youtube.com",
    "youtube.com",
    "i.ytimg.com",
    "i9.ytimg.com",
}

TTL_SECONDS = 300.0

_cache: dict[str, tuple[float, list[str]]] = {}
_lock = threading.Lock()
_original_getaddrinfo = socket.getaddrinfo
_installed = False

_resolver = dns.resolver.Resolver(configure=False)
_resolver.nameservers = ["1.1.1.1", "1.0.0.1"]
_resolver.timeout = 2.0
_resolver.lifetime = 3.0


def _lookup(host: str) -> list[str]:
    started = time.perf_counter()
    try:
        answer = _resolver.resolve(host, "A")
        ips = [record.address for record in answer]
    except Exception as exc:  # noqa: BLE001 - ต้อง fallback ได้ทุกกรณี
        log.warning("resolve %s ผ่าน 1.1.1.1 ไม่ได้: %s", host, exc)
        return []

    elapsed_ms = (time.perf_counter() - started) * 1000
    log.info("DNS %s -> %s (%.0f ms)", host, ", ".join(ips), elapsed_ms)
    return ips


def _cached_ips(host: str) -> list[str]:
    now = time.monotonic()
    with _lock:
        entry = _cache.get(host)
        if entry is not None and entry[0] > now:
            return entry[1]

    ips = _lookup(host)
    if ips:
        with _lock:
            _cache[host] = (now + TTL_SECONDS, ips)
        return ips

    with _lock:  # ใช้ค่าเก่าถ้ามี แม้จะหมดอายุ
        entry = _cache.get(host)
        if entry is not None:
            return entry[1]
    return []


def _patched_getaddrinfo(
    host: str | bytes | None,
    port,
    family: int = 0,
    type: int = 0,  # noqa: A002 - ชื่อพารามิเตอร์ต้องตรงกับ socket
    proto: int = 0,
    flags: int = 0,
):
    name = host.decode() if isinstance(host, bytes) else host
    if name in HOSTS and family in (0, socket.AF_INET):
        ips = _cached_ips(name)
        if ips:
            socktypes = [socket.SOCK_STREAM, socket.SOCK_DGRAM] if type == 0 else [type]
            results = []
            for ip in ips:
                for socktype in socktypes:
                    protocol = proto or (
                        socket.IPPROTO_TCP
                        if socktype == socket.SOCK_STREAM
                        else socket.IPPROTO_UDP
                    )
                    results.append((socket.AF_INET, socktype, protocol, "", (ip, port)))
            return results

    return _original_getaddrinfo(host, port, family, type, proto, flags)


def install() -> None:
    global _installed
    if _installed:
        return
    socket.getaddrinfo = _patched_getaddrinfo
    _installed = True
    log.info("เปิดใช้ DNS เร่งด่วน (1.1.1.1) สำหรับ %d host", len(HOSTS))
