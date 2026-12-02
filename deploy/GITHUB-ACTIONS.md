# ให้บอทออนไลน์ 24 ชั่วโมงด้วย GitHub Actions (ฟรี ไม่ต้องใช้บัตร)

วิธีนี้ไม่ต้องมีเซิร์ฟเวอร์และไม่ต้องเปิดคอมทิ้งไว้
GitHub จะรันสคริปต์ `gh_notify.py` ให้ทุก ~5 นาที แล้วโพสต์ลง Discord ผ่าน webhook

```
GitHub Actions (cron ทุก 5 นาที)
        │  อ่าน RSS YouTube
        │  เทียบกับ state/seen.json (กันแจ้งซ้ำ)
        ▼
Discord webhook  →  ห้องแจ้งเตือน
```

**ได้อะไร:** แจ้งคลิปใหม่ 24 ชม. แม้ปิดคอม/ไม่อยู่บ้าน
**เสียอะไร:** ไม่มี slash command (`/status`, `/test`, `/latest` ใช้ไม่ได้) และอาจช้า 5–20 นาที

---

## 1) สร้าง Webhook ใน Discord (2 นาที)

1. คลิกขวาที่ห้องแจ้งเตือน → **Edit Channel**
2. แท็บ **Integrations** → **Webhooks** → **New Webhook**
3. ตั้งชื่อ เช่น `GONGX3 BOT`
4. กด **Copy Webhook URL** แล้วเก็บไว้

> URL นี้เป็นความลับ (ใครมีก็โพสต์เข้าห้องได้) — ห้ามแปะในแชท/ภาพหน้าจอ
> ถ้าหลุด ให้กลับมา **Delete Webhook** แล้วสร้างใหม่

---

## 2) สร้าง Repository บน GitHub

1. ไปที่ <https://github.com/new>
2. **Repository name**: `gongx3-bot`
3. เลือก **Public** ⚠️ สำคัญ (Private ฟรีแค่ 2,000 นาที/เดือน — ไม่พอสำหรับรันทุก 5 นาที)
4. **อย่าติ๊ก** Add README / .gitignore / license
5. **Create repository**

> โค้ดเป็น public แต่ **ไม่มีความลับอยู่ในโค้ด** — token/webhook เก็บใน Secrets ของ repo

---

## 3) อัปโหลดโค้ดขึ้น GitHub

### ทาง A: GitHub Desktop (ง่ายสุด ไม่ต้องใช้ token)

1. ดาวน์โหลด <https://desktop.github.com/> แล้วติดตั้ง
2. **File → Add local repository** → เลือก `E:\GONGX3 BOT`
3. กด **Publish repository**
4. **เอาติ๊ก "Keep this code private" ออก** → **Publish repository**

### ทาง B: ใช้คำสั่ง git

สร้าง token ก่อน: GitHub → **Settings → Developer settings → Personal access tokens → Tokens (classic) → Generate new token** → เลือก scope `repo` → คัดลอก token

```powershell
cd "E:\GONGX3 BOT"
git remote add origin https://github.com/ชื่อผู้ใช้/gongx3-bot.git
git push -u origin main
```

- Username: ชื่อผู้ใช้ GitHub
- Password: **วาง token** (ไม่ใช่รหัสผ่าน)

> ถ้าเคยตั้ง remote ไปแล้วแล้วอยากแก้: `git remote set-url origin https://github.com/ชื่อผู้ใช้/gongx3-bot.git`

---

## 4) ใส่ Webhook เป็น Secret

1. ไปที่ repo → **Settings** → **Secrets and variables** → **Actions**
2. **New repository secret**
   - Name: `DISCORD_WEBHOOK_URL`
   - Secret: วาง URL จากข้อ 1
3. **(ทางเลือก)** แท็บ **Variables** → ใส่ค่าตั้งเพิ่มได้

   | Variable | ค่า | ความหมาย |
   |---|---|---|
   | `IGNORE_SHORTS` | `true` | ไม่แจ้ง Shorts |
   | `IGNORE_KEYWORDS` | `ทดสอบ,test` | ข้ามคลิปที่ชื่อมีคำนี้ |
   | `MAX_VIDEO_AGE_HOURS` | `48` | ไม่แจ้งคลิปเก่ากว่านี้ |
   | `NOTIFY_ROLE_ID` | `123456789` | ping role ทุกครั้ง |
   | `MESSAGE_TEMPLATE` | `คลิปใหม่จาก {channel}!` | ข้อความนำหน้า |

---

## 5) ทดสอบ

1. ไปที่แท็บ **Actions** ของ repo
2. ถ้ามีแบนเนอร์ให้กด **I understand my workflows, go ahead and enable them** → กด
3. เลือก workflow **YouTube notifier** → **Run workflow**
   - โหมด `test` → **Run workflow** (ส่งคลิปใหม่สุด 1 คลิปเป็นตัวอย่าง)
4. รอ ~30 วินาที → ควรมีข้อความใน Discord

ถ้าผ่านแล้ว ให้รันอีกครั้งด้วยโหมด `check` — รอบนี้จะ **จำคลิปเดิม 15 คลิปไว้เงียบ ๆ** (ไม่สแปมย้อนหลัง)
และจะ commit ไฟล์ `state/seen.json` กลับเข้า repo ให้เอง

จากนั้นไม่ต้องทำอะไรอีก GitHub จะรันทุก 5 นาทีตลอด 24 ชม.

---

## 6) ปิดบอทตัวเดิมที่เครื่องบ้าน (สำคัญ)

ถ้าเปิดทั้งสองที่จะแจ้งซ้ำ:

```powershell
Disable-ScheduledTask -TaskName "GONGX3 BOT"
```

เปิดกลับมาทีหลังได้ด้วย `Enable-ScheduledTask -TaskName "GONGX3 BOT"`

---

## ส่งแจ้งเตือนไปหลายห้อง / หลายเซิร์ฟเวอร์

1. สร้าง webhook ในห้องของเซิร์ฟเวอร์ที่ 2 (คลิกขวาห้อง → Edit Channel → Integrations → Webhooks → New Webhook → Copy URL)
2. repo → **Settings** → **Secrets and variables** → **Actions** → **New repository secret**
   - Name: `DISCORD_WEBHOOK_URLS`
   - Secret: วาง URL ของ webhook ที่ 2
3. ถ้าอยากส่งมากกว่า 2 ห้อง ให้ใส่หลาย URL ใน secret เดียวกัน คั่นด้วย comma

```text
https://discord.com/api/webhooks/111/aaa,https://discord.com/api/webhooks/222/bbb
```

- `DISCORD_WEBHOOK_URL` = ห้องหลัก (เดิม) ยังใช้ได้ตามปกติ
- `DISCORD_WEBHOOK_URLS` = ห้องเพิ่มเติม (ใส่กี่ห้องก็ได้)
- ทดสอบได้ด้วย Actions → Run workflow → mode `test` (จะยิงเข้าทุกห้อง)

> หมายเหตุ: ถ้าตั้ง `NOTIFY_ROLE_ID` ไว้ ต้องเป็น role ID ที่มีอยู่จริงในแต่ละเซิร์ฟเวอร์ ไม่งั้นจะแสดงเป็นข้อความธรรมดา

---

## ทดสอบบนเครื่องตัวเองก่อนก็ได้

```powershell
cd "E:\GONGX3 BOT"
$env:DISCORD_WEBHOOK_URL = "https://discord.com/api/webhooks/...."
.venv\Scripts\python.exe gh_notify.py --test     # ส่งคลิปใหม่สุด
.venv\Scripts\python.exe gh_notify.py --dry-run  # ดูว่าจะทำอะไร ไม่ส่งจริง
```

---

## ข้อจำกัดที่ต้องรู้

| เรื่อง | รายละเอียด |
|---|---|
| ความเร็ว | cron ของ GitHub ไม่ตรงเวลา อาจช้า **5–20 นาที** (ปกติ ~5–10) |
| Slash command | ใช้ไม่ได้ (ไม่มี gateway) — แจ้งเตือนเท่านั้น |
| Repo ต้อง public | private ฟรี 2,000 นาที/เดือน แต่รันทุก 5 นาทีใช้ ~290 นาที/วัน |
| GitHub ปิด workflow ถ้า repo เฉื่อย 60 วัน | workflow `Keepalive` commit เดือนละครั้งกันให้แล้ว |
| GitHub ล่ม/ปิดปรับปรุง | แจ้งช้าไปจนกว่าจะกลับมา (ตามสถานะ githubstatus.com) |

---

## อยากได้ทั้ง 24 ชม. และ slash command

ต้องใช้เซิร์ฟเวอร์จริง (VPS ~150–250 บาท/เดือน) — ดู [`README-DEPLOY.md`](README-DEPLOY.md) หรือ Oracle [`ORACLE-FREE.md`](ORACLE-FREE.md)
เมื่อย้ายขึ้น VPS แล้ว ให้ลบ workflow หรือปิด Actions ใน repo เพื่อกันแจ้งซ้ำ

---

## แก้ปัญหาที่พบบ่อย

| อาการ | สาเหตุ / วิธีแก้ |
|---|---|
| Actions ไม่รันตามเวลา | repo ต้อง **Public** และ workflow ต้องอยู่บน branch `main` |
| Run แล้วขึ้น `DISCORD_WEBHOOK_URL` ว่าง | ยังไม่ได้ใส่ secret หรือใส่ผิดชื่อ |
| Discord ขึ้น `401 Unauthorized` | webhook ถูกลบ/รีเซ็ต → สร้างใหม่แล้วอัปเดต secret |
| แจ้งคลิปเดิมซ้ำ | ไฟล์ `state/seen.json` หาย → commit/ห้ามลบ |
| ไม่แจ้งอะไรเลยทั้งที่มีคลิปใหม่ | ดู log ใน Actions → ขั้น "ตรวจคลิปใหม่" ว่าเจอคลิปหรือไม่ |
| ขึ้น `git push` failed | repo → Settings → Actions → General → Workflow permissions → เลือก **Read and write permissions** |
