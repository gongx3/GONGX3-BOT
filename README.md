# บอท Discord แจ้งเตือนคลิปใหม่จาก YouTube

บอทจะคอยเช็กช่อง YouTube ที่กำหนด แล้วโพสต์ข้อความแจ้งคนในห้อง Discord
เมื่อมีคลิปใหม่ พร้อม **ระบบกันแจ้งซ้ำ** ที่จำ `video_id` ไว้ในฐานข้อมูล SQLite
ทำให้คลิปหนึ่งถูกแจ้งเตือนแค่ครั้งเดียว แม้บอทจะรีสตาร์ทกี่ครั้งก็ตาม

```
YouTube RSS ──► ตรวจทุก 5 นาที ──► เทียบ video_id กับ SQLite
                                        │
                              คลิปใหม่? ─┴─► โพสต์ embed ลง Discord ──► บันทึกว่าแจ้งแล้ว
                                   │
                                คลิปเก่า ──► ข้าม
```

## สิ่งที่ต้องมี

- Python 3.11 ขึ้นไป (เครื่องนี้มี 3.13 แล้ว)
- บอท Discord 1 ตัว
- ช่อง YouTube ที่ต้องการติดตาม (ไม่ต้องมี API key)

---

## ขั้นตอนที่ 1: สร้างบอท Discord

1. เปิด <https://discord.com/developers/applications> แล้วกด **New Application** ตั้งชื่อบอท
2. ไปที่เมนู **Bot** → กด **Reset Token** → คัดลอกโทเคนเก็บไว้ (หน้านี้เห็นครั้งเดียว)
3. ไม่ต้องเปิด Privileged Intents ใด ๆ (บอทนี้ไม่ต้องอ่านข้อความ)
4. ไปที่ **OAuth2 → URL Generator**
   - Scopes: ติ๊ก `bot` และ `applications.commands`
   - Bot Permissions: `View Channels`, `Send Messages`, `Embed Links`, `Change Nickname`
     (ถ้าอยากให้ ping role/@everyone เพิ่ม `Mention Everyone`)
   - คัดลอก URL ที่ได้ เปิดในเบราว์เซอร์ แล้วเลือกเซิร์ฟเวอร์เพื่อเชิญบอท
5. เปิด **Discord → User Settings → Advanced → Developer Mode** (เปิด)
6. คลิกขวาที่ห้องที่จะให้บอทแจ้งเตือน → **Copy Channel ID**

> อย่าแชร์โทเคนบอทให้ใคร และอย่า commit ไฟล์ `.env` ขึ้น Git

## ขั้นตอนที่ 2: หา YouTube Channel ID

ช่อง YouTube มี ID สองแบบ บอทนี้ต้องใช้แบบ `UC...` (24 ตัวอักษร)

```powershell
python resolve_channel.py "@ชื่อช่อง"
# หรือ
python resolve_channel.py https://www.youtube.com/@ชื่อช่อง
```

> ใน PowerShell ต้องใส่เครื่องหมายคำพูดครอบ `@ชื่อช่อง` ไม่งั้น PowerShell จะตีความ `@` ผิด

ตัวอย่างผลลัพธ์:

```
YouTube channel ID: UC_x5XG1OV2P6uZZ5FSM9Ttw
```

ถ้าหาไม่ได้ ให้เปิดหน้าช่อง → About → Share → Copy channel URL
ซึ่งจะอยู่ในรูป `https://www.youtube.com/channel/UC...`

## ขั้นตอนที่ 3: ตั้งค่า

คัดลอกไฟล์ตัวอย่าง:

```powershell
copy .env.example .env
```

แก้ `.env` ใส่อย่างน้อย:

```env
DISCORD_TOKEN=โทเคนบอทที่คัดลอกมา
```

แก้ `channels.json` ใส่ช่องที่จะติดตาม (เพิ่มได้หลายช่อง):

```json
{
  "channels": [
    {
      "name": "ช่องหลักของผม",
      "youtube_channel_id": "UC_x5XG1OV2P6uZZ5FSM9Ttw",
      "discord_channel_id": 123456789012345678,
      "notify_role_id": null
    }
  ]
}
```

- `discord_channel_id` = ตัวเลข Channel ID จากขั้นตอนที่ 1
- `notify_role_id` = ถ้าอยาก ping role เฉพาะช่องนี้ ใส่ role ID (ไม่ใส่ = `null`)
- `name` = ชื่อที่ใช้แสดงใน log และ footer ของ embed

## ขั้นตอนที่ 4: ติดตั้งและรัน

ดับเบิลคลิก `run.bat` ได้เลย (สร้าง venv + ติดตั้งของให้อัตโนมัติครั้งแรก)

หรือทำเองทีละคำสั่ง:

```powershell
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python bot.py
```

ถ้าตั้งค่าถูก จะเห็น log ประมาณนี้:

```
12:00:00 | INFO    | เริ่มตรวจหาคลิปใหม่ทุก 300 วินาที
12:00:01 | INFO    | ล็อกอินสำเร็จ: MyBot#1234 (id=...)
12:00:01 | INFO    | ซิงก์ slash command สำเร็จ 3 รายการ
12:00:02 | INFO    | [ช่องหลักของผม] รันครั้งแรก: จำคลิปเดิม 15 คลิปไว้ ไม่แจ้งย้อนหลัง
```

## ขั้นตอนที่ 5: ทดสอบ

ในห้องที่ตั้งไว้ พิมพ์:

| คำสั่ง | ใช้ทำอะไร |
|---|---|
| `/help` | เปิดคู่มือวิธีใช้ (ใส่ `public:True` เพื่อโพสต์ให้ทุกคนเห็น ไว้ปักหมุด) |
| `/status` | ดูว่าบอททำงานอยู่ไหม ตรวจล่าสุดเมื่อไร |
| `/check` | สั่งตรวจหาคลิปใหม่เดี๋ยวนี้ (ต้องมีสิทธิ์ Manage Server) |
| `/test` | ยิงข้อความแจ้งเตือนตัวอย่างลงห้อง (ไม่นับซ้ำ) |
| `/latest` | ดูคลิปล่าสุด 3 คลิปของแต่ละช่อง (แบบส่วนตัว ไม่โพสต์ในห้อง) |

ถ้าอยากเห็นหน้าตาข้อความแจ้งเตือนทันที โดยไม่ต้องรออัปโหลดจริง
ให้ตั้ง `POST_EXISTING_ON_FIRST_RUN=true` แล้วลบ `data/notifier.db` ทิ้ง
บอทจะโพสต์คลิปล่าสุดที่มีอยู่ลงห้อง (ทดสอบเสร็จอย่าลืมกลับเป็น `false`)

---

## ระบบกันแจ้งซ้ำทำงานยังไง

1. ทุกครั้งที่เจอคลิป บอทเอา `video_id` (เช่น `dQw4w9WgXcQ`) ไปถามฐานข้อมูลก่อน
2. ถ้ามีอยู่แล้ว → ข้ามทันที
3. ถ้ายังไม่มี → โพสต์ แล้วค่อยบันทึก `video_id` ลงตาราง `videos`
4. `video_id` เป็น `PRIMARY KEY` จึงบันทึกซ้ำไม่ได้แม้เกิดเหตุการณ์ผิดปกติ
5. ถ้าโพสต์ไม่สำเร็จ (บอทไม่มีสิทธิ์/เน็ตหลุด) จะ **ไม่บันทึก** แล้วลองใหม่รอบถัดไป
6. **รันครั้งแรก** บอทจะจำคลิป 15 รายการที่มีอยู่แล้วไว้เงียบ ๆ ไม่ยิงย้อนหลังทั้งช่อง
   (เปลี่ยนได้ด้วย `POST_EXISTING_ON_FIRST_RUN=true`)

ข้อมูลเก็บที่ `data/notifier.db` — **อย่าลบไฟล์นี้** ถ้าไม่ต้องการให้เริ่มนับใหม่
(ลบแล้วคลิปที่เคยแจ้งจะถูกแจ้งซ้ำได้)

## ตั้งค่าเพิ่มเติมใน `.env`

| ตัวแปร | ค่าเริ่มต้น | ความหมาย |
|---|---|---|
| `BOT_NAME` | ว่าง | ชื่อที่แสดงของบอทในเซิร์ฟเวอร์ (บอทจะเปลี่ยน nickname ให้เอง) |
| `POLL_INTERVAL` | `300` | ตรวจทุกกี่วินาที (ขั้นต่ำ 60) |
| `POST_EXISTING_ON_FIRST_RUN` | `false` | แจ้งคลิปเก่าตอนรันครั้งแรกหรือไม่ |
| `MAX_VIDEO_AGE_HOURS` | `0` | ไม่แจ้งคลิปที่เก่ากว่านี้ (0 = ไม่จำกัด) กันสแปมหลังบอทดับนาน |
| `IGNORE_SHORTS` | `false` | ข้ามคลิป Shorts |
| `IGNORE_KEYWORDS` | ว่าง | คำที่เจอในชื่อ/คำอธิบายแล้วข้าม เช่น `live,พรีวิว` |
| `NOTIFY_ROLE_ID` | ว่าง | role ที่จะ ping ทุกครั้ง (ใช้ร่วมกับรายช่องได้) |
| `MESSAGE_TEMPLATE` | ว่าง | ข้อความนำหน้า embed ใช้ `{name}` `{channel}` `{title}` `{url}` |
| `GUILD_ID` | ว่าง | ใส่เพื่อให้ slash command ขึ้นทันทีในเซิร์ฟเวอร์นั้น |
| `DATABASE_PATH` | `data/notifier.db` | ที่เก็บฐานข้อมูลกันซ้ำ |

## เปลี่ยนชื่อบอทเป็น GONGX3 BOT

- **ชื่อที่แสดงในเซิร์ฟเวอร์** — ตั้ง `BOT_NAME=GONGX3 BOT` ใน `.env`
  บอทจะเปลี่ยน nickname ของตัวเองให้อัตโนมัติทุกครั้งที่ออนไลน์
  (ต้องให้สิทธิ์ `Change Nickname` ตอนเชิญบอท)
- **ชื่อ global (username)** — เปลี่ยนที่ <https://discord.com/developers/applications>
  → เลือกแอป → **Bot** → **Username** (ระบบไม่อนุญาตเว้นวรรค แนะนำ `gongx3bot` หรือ `gongx3_bot`)
- **ชื่อแอปใน Developer Portal** — **General Information → Name** ใส่ `GONGX3 BOT` ได้เลย

## ให้บอทออนไลน์ตลอด 24 ชั่วโมง

บอทจะแจ้งเตือนเฉพาะตอนโปรเซสยังรันอยู่ ถ้าไม่อยากเปิดคอมทิ้งไว้ 24 ชม.
ให้ย้ายไปเซิร์ฟเวอร์ — ดูคู่มือละเอียดที่ [`deploy/README-DEPLOY.md`](deploy/README-DEPLOY.md)

- **GitHub Actions (ฟรี ไม่ใช้บัตร)**: ดู [`deploy/GITHUB-ACTIONS.md`](deploy/GITHUB-ACTIONS.md)
  — แจ้งเตือนอย่างเดียว ไม่มี slash command และช้าได้ 5–20 นาที
- **VPS Ubuntu** (แนะนำถ้าอยากได้ครบ): `sudo bash deploy/install.sh` แล้วจัดการด้วย `systemctl`
- **Oracle Cloud Always Free (ฟรีถาวร)**: ดู [`deploy/ORACLE-FREE.md`](deploy/ORACLE-FREE.md)
- **Docker**: `docker compose up -d --build`
- **Windows เครื่องตัวเอง**: มี 2 Scheduled Task
  - `GONGX3 BOT` — บอทเต็มรูปแบบ (แจ้งเตือนเอง) **ปิดไว้** เมื่อใช้ GitHub Actions
  - `GONGX3 BOT (commands)` — โหมด commands-only เปิดตอนล็อกอิน ตอบ slash command อย่างเดียว (ไม่แจ้งซ้ำ)

ไฟล์ที่เตรียมไว้ให้: `deploy/yt-notifier.service`, `deploy/install.sh`,
`Dockerfile`, `docker-compose.yml`, `deploy/README-DEPLOY.md`

> สำคัญ: อย่ารันสองที่พร้อมกัน (บ้าน + เซิร์ฟเวอร์) เพราะจะแจ้งเตือนซ้ำ

### ใช้ GitHub Actions แจ้งเตือน + slash command พร้อมกัน

ถ้าย้ายการแจ้งเตือนไป GitHub Actions แล้ว แต่ยังอยากกด `/test`, `/status`, `/latest`
ได้เมื่อเปิดคอม ให้รันบอทในโหมด **commands-only** (ตอบคำสั่งอย่างเดียว ไม่แจ้งเตือนซ้ำ):

```
ดับเบิลคลิก run-commands-only.bat
```

หรือตั้งค่าเองใน `.env`:

```env
ENABLE_POLLER=false
```

- `ENABLE_POLLER=false` → บอทไม่ตรวจคลิปใหม่เอง (ไม่แจ้งซ้ำกับ GitHub Actions)
- slash command ทุกตัวยังใช้ได้ตามปกติ
- ปิดหน้าต่าง/ปิดคอม = บอทออฟไลน์ คำสั่งจะขึ้น "application did not respond"
- ถ้าย้ายไป VPS ในอนาคต ให้ลบค่านี้ออกหรือตั้งเป็น `true` เพื่อให้บอทแจ้งเตือนเอง

## แก้ปัญหา

| อาการ | สาเหตุ / วิธีแก้ |
|---|---|
| `โทเคนบอทไม่ถูกต้อง` | `DISCORD_TOKEN` ผิดหรือถูก reset → คัดลอกใหม่ |
| บอทออนไลน์แต่ไม่ส่งข้อความ | บอทไม่มีสิทธิ์ `Send Messages` + `Embed Links` ในห้องนั้น หรือ Channel ID ผิด |
| `/check` ขึ้นว่ามีปัญหา | อ่านข้อความ error ที่บอทตอบกลับ (ช่อง YouTube ID ผิด / เน็ตหลุด) |
| คลิปใหม่ไม่แจ้ง | RSS ของ YouTube ล่าช้าได้ 1–5 นาที ลอง `/check` ; ถ้าเพิ่งตั้งค่าครั้งแรกคลิปเดิมจะถูกข้ามตามดีไซน์ |
| แจ้งคลิปเดิมซ้ำ | ไฟล์ `data/notifier.db` หาย (เช่น deploy ใหม่โดยไม่มี volume) |
| แจ้งย้อนหลังรัว ๆ | ตั้ง `MAX_VIDEO_AGE_HOURS=48` เพื่อจำกัดเฉพาะคลิปใหม่ |
| `/test` ขึ้น "application did not respond" | บอทออฟไลน์ หรือ DNS ช้า (แก้ด้วย `fastdns.py` แล้ว) — ดู log ที่ `logs/bot.log` |

## หมายเหตุเรื่อง RSS

- ไม่ต้องใช้ YouTube Data API key และไม่ติด quota
- RSS ให้คลิปล่าสุดประมาณ 15 รายการ ถ้าช่องอัปโหลดเกิน 15 คลิปในช่วงเวลาระหว่างตรวจ
  (เช่นตั้ง `POLL_INTERVAL` ใหญ่มาก) คลิปที่เกินอาจถูกข้าม → แนะนำ 300 วินาที
- ถ้าต้องการข้อมูลละเอียดกว่า (ยอดวิว, ไลฟ์สด, คลิปเก่ากว่า 15) ค่อยเปลี่ยนไปใช้
  YouTube Data API v3 ในไฟล์ `youtube.py` โดยไม่ต้องแก้ส่วนอื่น
