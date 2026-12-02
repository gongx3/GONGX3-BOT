"""บอท Discord แจ้งเตือนเมื่อมีคลิปใหม่บนช่อง YouTube"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
from datetime import datetime, timedelta, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands

import fastdns
from config import ChannelConfig, ConfigError, Settings, load_settings
from storage import VideoStore
from youtube import Video, fetch_videos

log = logging.getLogger("notifier")

EMBED_COLOR = discord.Color(0xFF0000)


class SafeDict(dict):
    """format_map ที่ไม่พังถ้าใส่ {ตัวแปร} ที่ไม่มีอยู่จริง"""

    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


class YouTubeNotifier(commands.Bot):
    def __init__(self, settings: Settings) -> None:
        intents = discord.Intents.default()
        super().__init__(command_prefix="!", intents=intents)
        self.settings = settings
        self.store = VideoStore(settings.database_path)
        self.session: aiohttp.ClientSession | None = None
        self._poll_task: asyncio.Task | None = None
        self._poll_lock = asyncio.Lock()
        self._last_poll: datetime | None = None
        self._last_error: str | None = None
        self._register_commands()
        self.tree.on_error = self._on_app_command_error

    # ------------------------------------------------------------------ #
    # lifecycle
    # ------------------------------------------------------------------ #
    async def setup_hook(self) -> None:
        self.session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30))
        if self.settings.enable_poller:
            self._poll_task = asyncio.create_task(self._poll_loop(), name="youtube-poller")
            log.info("เริ่มตรวจหาคลิปใหม่ทุก %d วินาที", self.settings.poll_interval)
        else:
            log.info(
                "โหมด commands-only: ไม่ตรวจคลิปใหม่เอง (แจ้งเตือนมาจาก GitHub Actions) "
                "— slash command ยังใช้ได้ตามปกติ"
            )

    async def close(self) -> None:
        if self._poll_task is not None:
            self._poll_task.cancel()
            try:
                await self._poll_task
            except asyncio.CancelledError:
                pass
            except Exception:
                log.exception("ปิดตัวตรวจสอบแล้วเกิดข้อผิดพลาด")
        if self.session is not None and not self.session.closed:
            await self.session.close()
        self.store.close()
        await super().close()

    async def on_ready(self) -> None:
        assert self.user is not None
        log.info("ล็อกอินสำเร็จ: %s (id=%s)", self.user, self.user.id)

        if self.settings.bot_name:
            for guild in self.guilds:
                try:
                    me = guild.me
                    if me is not None and me.nick != self.settings.bot_name:
                        await me.edit(nick=self.settings.bot_name)
                        log.info(
                            "ตั้งชื่อที่แสดงในเซิร์ฟเวอร์ %s เป็น %s",
                            guild.name,
                            self.settings.bot_name,
                        )
                except discord.Forbidden:
                    log.warning(
                        "เปลี่ยนชื่อในเซิร์ฟเวอร์ %s ไม่ได้ (ขาดสิทธิ์ Change Nickname)",
                        guild.name,
                    )
                except discord.HTTPException:
                    log.exception("เปลี่ยนชื่อในเซิร์ฟเวอร์ %s ไม่สำเร็จ", guild.name)

        try:
            if self.settings.guild_id:
                guild = discord.Object(id=self.settings.guild_id)
                self.tree.copy_global_to(guild=guild)
                synced = await self.tree.sync(guild=guild)
            else:
                synced = await self.tree.sync()
            log.info("ซิงก์ slash command สำเร็จ %d รายการ", len(synced))
        except discord.HTTPException:
            log.exception("ซิงก์ slash command ไม่สำเร็จ (บอทอาจไม่มี scope applications.commands)")

        # ซิงก์ให้เซิร์ฟเวอร์อื่นที่บอทอยู่ด้วย (เช่น เพิ่งเชิญเข้ามาก่อนเปิดฟีเจอร์นี้)
        if self.settings.guild_id:
            for guild in self.guilds:
                if guild.id == self.settings.guild_id:
                    continue
                await self._sync_guild_commands(guild)

    async def on_guild_join(self, guild: discord.Guild) -> None:
        """ซิงก์ slash command ให้เซิร์ฟเวอร์ที่เพิ่งเชิญบอทเข้า

        ถ้าตั้ง GUILD_ID ไว้ discord.py จะซิงก์เฉพาะดิสหลักตอน on_ready
        เซิร์ฟเวอร์อื่นจึงต้องซิงก์เองตรงนี้ ไม่งั้นจะไม่เห็นคำสั่งเลย
        """
        log.info("บอทถูกเชิญเข้าดิสใหม่: %s (id=%s)", guild.name, guild.id)
        await self._sync_guild_commands(guild)

    async def _sync_guild_commands(self, guild: discord.Guild) -> None:
        try:
            self.tree.copy_global_to(guild=guild)
            synced = await self.tree.sync(guild=guild)
            log.info(
                "ซิงก์ slash command ในดิส %s สำเร็จ %d รายการ",
                guild.name,
                len(synced),
            )
        except discord.HTTPException:
            log.exception("ซิงก์ slash command ในดิส %s ไม่สำเร็จ", guild.id)

    # ------------------------------------------------------------------ #
    # polling
    # ------------------------------------------------------------------ #
    async def _poll_loop(self) -> None:
        await self.wait_until_ready()
        while not self.is_closed():
            try:
                await self.poll_once()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("รอบการตรวจสอบล้มเหลว")
            await asyncio.sleep(self.settings.poll_interval)

    async def poll_once(self) -> None:
        """ตรวจทุกช่องหนึ่งรอบ (มี lock กันเรียกซ้อน)"""
        async with self._poll_lock:
            self._last_poll = datetime.now(timezone.utc)
            errors: list[str] = []
            for channel in self.settings.channels:
                try:
                    await self._poll_channel(channel)
                except Exception as exc:
                    log.exception("ตรวจช่อง %s ไม่สำเร็จ", channel.name)
                    errors.append(f"{channel.name}: {exc}")
            self._last_error = "; ".join(errors) or None

    async def _poll_channel(self, channel: ChannelConfig) -> None:
        assert self.session is not None
        videos = await fetch_videos(self.session, channel.youtube_channel_id)
        videos.sort(key=lambda video: video.published_at)  # เก่าสุดก่อน

        first_time = not self.store.baseline_done(channel.youtube_channel_id)
        if first_time and not self.settings.post_existing_on_first_run:
            # รันครั้งแรก: จำคลิปที่มีอยู่แล้วไว้เงียบ ๆ ไม่ยิงย้อนหลังทั้งช่อง
            for video in videos:
                self.store.add_video(video, notified=False)
            self.store.mark_baseline_done(channel.youtube_channel_id)
            log.info(
                "[%s] รันครั้งแรก: จำคลิปเดิม %d คลิปไว้ ไม่แจ้งย้อนหลัง",
                channel.name,
                len(videos),
            )
            return

        target = self.get_channel(channel.discord_channel_id)
        if target is None:
            try:
                target = await self.fetch_channel(channel.discord_channel_id)
            except discord.NotFound:
                log.error(
                    "[%s] ไม่พบห้อง Discord id=%s (ตรวจ discord_channel_id อีกครั้ง)",
                    channel.name,
                    channel.discord_channel_id,
                )
                return
            except discord.Forbidden:
                log.error("[%s] บอทไม่มีสิทธิ์เข้าถึงห้อง id=%s", channel.name, channel.discord_channel_id)
                return

        posted = 0
        for video in videos:
            if self.store.has_video(video.video_id):
                continue

            skip_reason = self._skip_reason(video)
            if skip_reason:
                self.store.add_video(video, notified=False)
                log.info("[%s] ข้ามคลิป %r (%s)", channel.name, video.title, skip_reason)
                continue

            try:
                await self._send_notification(target, channel, video)
            except discord.Forbidden:
                log.error(
                    "[%s] ส่งข้อความไม่ได้: บอทขาดสิทธิ์ Send Messages / Embed Links ในห้อง id=%s",
                    channel.name,
                    channel.discord_channel_id,
                )
                return  # ไม่บันทึก จะได้ลองใหม่รอบหน้า
            except discord.HTTPException:
                log.exception("[%s] ส่งข้อความล้มเหลว จะลองใหม่รอบหน้า", channel.name)
                continue

            self.store.add_video(video, notified=True)
            posted += 1
            log.info("[%s] แจ้งเตือนคลิปใหม่: %s", channel.name, video.title)

        self.store.mark_baseline_done(channel.youtube_channel_id)
        if posted == 0:
            log.debug("[%s] ไม่มีคลิปใหม่", channel.name)

    def _skip_reason(self, video: Video) -> str | None:
        if self.settings.ignore_shorts and video.is_short:
            return "เป็น Shorts"

        haystack = f"{video.title}\n{video.description}".lower()
        for keyword in self.settings.ignore_keywords:
            if keyword in haystack:
                return f"ตรงกับคำที่ตั้งให้ข้าม: {keyword}"

        if self.settings.max_video_age_hours > 0:
            age = datetime.now(timezone.utc) - video.published_at
            if age > timedelta(hours=self.settings.max_video_age_hours):
                return f"เก่ากว่า {self.settings.max_video_age_hours} ชั่วโมง"

        return None

    # ------------------------------------------------------------------ #
    # notification
    # ------------------------------------------------------------------ #
    async def _send_notification(
        self, target: discord.abc.Messageable, channel: ChannelConfig, video: Video
    ) -> None:
        description = video.description.strip()
        if len(description) > 180:
            description = description[:177].rstrip() + "..."

        embed = discord.Embed(
            title="🎬 คลิปใหม่มาแล้ว!",
            url=video.url,
            description=description or None,
            color=EMBED_COLOR,
            timestamp=video.published_at,
        )
        embed.set_author(name=video.author or channel.name, url=video.channel_url)
        embed.set_image(url=f"https://i.ytimg.com/vi/{video.video_id}/hqdefault.jpg")
        embed.add_field(name="ชื่อคลิป", value=video.title[:1024], inline=False)
        embed.add_field(
            name="เผยแพร่เมื่อ",
            value=discord.utils.format_dt(video.published_at, "R"),
            inline=True,
        )
        embed.set_footer(text=f"แจ้งเตือนจาก {channel.name}")

        role_id = channel.notify_role_id or self.settings.notify_role_id
        parts: list[str] = []
        if role_id:
            parts.append(f"<@&{role_id}>")
        if self.settings.message_template:
            parts.append(
                self.settings.message_template.format_map(
                    SafeDict(
                        name=channel.name,
                        channel=video.author or channel.name,
                        title=video.title,
                        url=video.url,
                    )
                )
            )
        content = "\n".join(part for part in parts if part).strip() or None

        await target.send(
            content=content,
            embed=embed,
            allowed_mentions=discord.AllowedMentions(
                roles=True,
                everyone=self.settings.mention_everyone,
                users=False,
            ),
        )

    # ------------------------------------------------------------------ #
    # slash commands
    # ------------------------------------------------------------------ #
    async def _on_app_command_error(
        self, interaction: discord.Interaction, error: app_commands.AppCommandError
    ) -> None:
        original: Exception = (
            error.original if isinstance(error, app_commands.CommandInvokeError) else error
        )
        command_name = getattr(interaction.command, "name", "?")

        if isinstance(original, discord.NotFound) and getattr(original, "code", None) == 10062:
            log.warning(
                "คำสั่ง /%s: interaction หมดอายุเพราะบอทตอบไม่ทัน "
                "(บอทอาจออฟไลน์/เพิ่ง reconnect) — ผู้ใช้จะเห็น 'application did not respond'",
                command_name,
            )
            return

        log.error("คำสั่ง /%s ผิดพลาด: %r", command_name, original, exc_info=original)
        message = f"เกิดข้อผิดพลาด: {original}"[:1900]
        try:
            if interaction.response.is_done():
                await interaction.followup.send(message, ephemeral=True)
            else:
                await interaction.response.send_message(message, ephemeral=True)
        except discord.HTTPException:
            pass

    def _register_commands(self) -> None:
        settings = self.settings

        @self.tree.command(
            name="latest",
            description="ดูคลิปล่าสุดของช่องที่ติดตาม (ไม่แจ้งเตือนในห้อง)",
        )
        async def latest(interaction: discord.Interaction) -> None:
            await interaction.response.defer(ephemeral=True)
            assert self.session is not None
            lines: list[str] = []

            for channel in settings.channels:
                try:
                    videos = await fetch_videos(self.session, channel.youtube_channel_id)
                except Exception as exc:
                    lines.append(f"**{channel.name}** — ดึงข้อมูลไม่ได้: {exc}")
                    continue

                videos.sort(key=lambda video: video.published_at, reverse=True)
                lines.append(f"**{channel.name}**")
                if not videos:
                    lines.append("_ยังไม่พบคลิป_")
                    continue
                for video in videos[:3]:
                    lines.append(
                        f"• [{video.title}]({video.url}) — "
                        f"{discord.utils.format_dt(video.published_at, 'R')}"
                    )

            embed = discord.Embed(
                title="คลิปล่าสุด",
                color=EMBED_COLOR,
                description="\n".join(lines)[:4000] or "_ไม่มีข้อมูล_",
            )
            await interaction.followup.send(embed=embed, ephemeral=True)

        @self.tree.command(
            name="check",
            description="สั่งตรวจหาคลิปใหม่ทันที",
        )
        @app_commands.default_permissions(manage_guild=True)
        async def check(interaction: discord.Interaction) -> None:
            await interaction.response.defer(ephemeral=True)
            await self.poll_once()
            message = "ตรวจเสร็จแล้วครับ ✅"
            if self._last_error:
                message = f"ตรวจเสร็จ แต่มีบางช่องมีปัญหา:\n```{self._last_error[:1500]}```"
            await interaction.followup.send(message, ephemeral=True)

        @self.tree.command(
            name="status",
            description="ดูสถานะการทำงานของบอท",
        )
        async def status(interaction: discord.Interaction) -> None:
            total, notified = self.store.stats()
            last_poll = (
                discord.utils.format_dt(self._last_poll, "R") if self._last_poll else "ยังไม่เคยตรวจ"
            )
            lines = [
                f"ช่องที่ติดตาม: **{len(settings.channels)}**",
                (
                    f"ตรวจทุก: **{settings.poll_interval} วินาที**"
                    if settings.enable_poller
                    else "ตรวจอัตโนมัติ: **ปิด** (โหมด commands-only — ใช้ GitHub Actions แจ้งเตือน)"
                ),
                f"ตรวจล่าสุด: {last_poll}",
                f"คลิปในฐานข้อมูล: **{total}** (แจ้งเตือนแล้ว **{notified}**)",
                f"กันแจ้งซ้ำ: เปิดใช้งาน (SQLite)",
            ]
            if self._last_error:
                lines.append(f"ปัญหาล่าสุด: `{self._last_error[:300]}`")

            embed = discord.Embed(title="สถานะบอท", color=EMBED_COLOR, description="\n".join(lines))
            await interaction.response.send_message(embed=embed, ephemeral=True)

        channel_choices = [
            app_commands.Choice(name=(c.name or f"ช่อง {i + 1}")[:100], value=str(i))
            for i, c in enumerate(settings.channels)
        ]

        @self.tree.command(
            name="test",
            description="ยิงข้อความแจ้งเตือนตัวอย่างลงห้อง (ไม่บันทึกกันแจ้งซ้ำ)",
        )
        @app_commands.default_permissions(manage_guild=True)
        @app_commands.describe(channel="เลือกช่องที่จะทดสอบ (ไม่ใส่ = ช่องแรก)")
        @app_commands.choices(channel=channel_choices)
        async def test(interaction: discord.Interaction, channel: str | None = None) -> None:
            age_ms = (
                datetime.now(timezone.utc) - interaction.created_at
            ).total_seconds() * 1000
            log.info(
                "/test: interaction age %.0f ms, gateway latency %.0f ms",
                age_ms,
                self.latency * 1000,
            )
            await interaction.response.defer(ephemeral=True)
            assert self.session is not None

            index = int(channel) if channel and channel.isdigit() else 0
            if not 0 <= index < len(settings.channels):
                index = 0
            channel_config = settings.channels[index]

            try:
                videos = await fetch_videos(self.session, channel_config.youtube_channel_id)
            except Exception as exc:
                await interaction.followup.send(f"ดึงคลิปไม่ได้: {exc}", ephemeral=True)
                return
            if not videos:
                await interaction.followup.send("ช่องนี้ยังไม่มีคลิปให้ทดสอบ", ephemeral=True)
                return

            latest = max(videos, key=lambda video: video.published_at)
            target = self.get_channel(channel_config.discord_channel_id)
            if target is None:
                try:
                    target = await self.fetch_channel(channel_config.discord_channel_id)
                except discord.HTTPException as exc:
                    await interaction.followup.send(f"เข้าถึงห้องไม่สำเร็จ: {exc}", ephemeral=True)
                    return

            try:
                await self._send_notification(target, channel_config, latest)
            except discord.Forbidden:
                await interaction.followup.send(
                    "ส่งไม่ได้: บอทขาดสิทธิ์ Send Messages / Embed Links", ephemeral=True
                )
                return

            await interaction.followup.send(
                f"ส่งข้อความตัวอย่างไปที่ {target.mention} แล้ว ✅ "
                "(ไม่นับเป็นการแจ้งซ้ำ คลิปยังถูกแจ้งจริงได้ตามปกติ)",
                ephemeral=True,
                allowed_mentions=discord.AllowedMentions.none(),
            )

        @self.tree.command(
            name="help",
            description="คู่มือวิธีใช้บอทและคำสั่งทั้งหมด",
        )
        @app_commands.describe(public="ให้ทุกคนในห้องเห็นคู่มือด้วย (ปกติเห็นแค่คุณ)")
        async def help_command(
            interaction: discord.Interaction, public: bool = False
        ) -> None:
            if public:
                is_admin = isinstance(interaction.user, discord.Member) and (
                    interaction.user.guild_permissions.manage_guild
                )
                if not is_admin:
                    await interaction.response.send_message(
                        "โพสต์คู่มือให้ทุกคนเห็นได้เฉพาะผู้ดูแลเซิร์ฟเวอร์ (Manage Server) ครับ",
                        ephemeral=True,
                    )
                    return

            await interaction.response.defer(ephemeral=not public)

            embed = discord.Embed(
                title="📖 วิธีใช้บอท",
                color=EMBED_COLOR,
                description=(
                    "บอทนี้คอยเช็กช่อง YouTube ให้ แล้ว **โพสต์แจ้งเตือนอัตโนมัติ** "
                    "เมื่อมีคลิปใหม่ — สมาชิกไม่ต้องพิมพ์สั่งอะไรเลย"
                ),
            )
            embed.add_field(
                name="👥 ทุกคนใช้ได้",
                value=(
                    "`/latest` — ดูคลิปล่าสุด 3 คลิปของช่อง (เห็นแค่คุณ)\n"
                    "`/status` — ดูว่าบอททำงานอยู่ไหม ตรวจล่าสุดเมื่อไร\n"
                    "`/help` — เปิดคู่มือนี้"
                ),
                inline=False,
            )
            embed.add_field(
                name="🛡️ ผู้ดูแลเซิร์ฟเวอร์ (Manage Server)",
                value=(
                    "`/check` — สั่งให้ตรวจหาคลิปใหม่ทันที\n"
                    "`/test` — ยิงข้อความแจ้งเตือนตัวอย่างลงห้อง (ไม่นับซ้ำ)\n"
                    "`/help public:True` — โพสต์คู่มือนี้ให้ทุกคนเห็น (ไว้ปักหมุด)"
                ),
                inline=False,
            )
            embed.add_field(
                name="🔔 จะได้รับการแจ้งเตือนยังไง",
                value=(
                    "อยู่ในห้องนี้ก็เห็นข้อความแจ้งเตือนอัตโนมัติเมื่อมีคลิปใหม่ "
                    "(ภายใน ~5 นาทีหลังอัปโหลด)\n"
                    "ถ้าอยากให้บอท ping role ของคุณด้วย ให้แจ้งผู้ดูแลเซิร์ฟเวอร์"
                ),
                inline=False,
            )
            embed.add_field(
                name="❓ พิมพ์ / แล้วไม่เห็นคำสั่ง",
                value="กด `Ctrl+R` ใน Discord เพื่อรีเฟรช แล้วลองใหม่",
                inline=False,
            )
            embed.set_footer(text="แจ้งปัญหา/ขอเพิ่มฟีเจอร์: ติดต่อผู้ดูแลเซิร์ฟเวอร์")

            await interaction.followup.send(
                embed=embed,
                ephemeral=not public,
                allowed_mentions=discord.AllowedMentions.none(),
            )


def _setup_logging() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    level_name = (os.getenv("LOG_LEVEL") or "INFO").strip().upper()
    level = getattr(logging, level_name, logging.INFO)
    fmt = logging.Formatter(
        "%(asctime)s | %(levelname)-7s | %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
    )

    handlers: list[logging.Handler] = []

    log_dir = Path(__file__).resolve().parent / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    file_handler = RotatingFileHandler(
        log_dir / "bot.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8"
    )
    file_handler.setFormatter(fmt)
    handlers.append(file_handler)

    if sys.stderr is not None:
        console = logging.StreamHandler()
        console.setFormatter(fmt)
        handlers.append(console)

    logging.basicConfig(level=level, handlers=handlers)
    logging.getLogger("discord").setLevel(logging.WARNING)


def main() -> None:
    _setup_logging()
    fastdns.install()
    try:
        settings = load_settings()
    except ConfigError as exc:
        log.error("ตั้งค่าไม่ถูกต้อง: %s", exc)
        print(f"\n[!] {exc}\n", file=sys.stderr)
        raise SystemExit(1)

    bot = YouTubeNotifier(settings)
    try:
        bot.run(settings.token, log_handler=None)
    except discord.LoginFailure:
        log.error("โทเคนบอทไม่ถูกต้อง (DISCORD_TOKEN) — กด Reset Token ใหม่ใน Developer Portal")
        raise SystemExit(1)
    except KeyboardInterrupt:
        log.info("ปิดบอทแล้ว")


if __name__ == "__main__":
    main()
