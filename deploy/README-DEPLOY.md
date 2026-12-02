# เอา GONGX3 BOT ขึ้นเซิร์ฟเวอร์ให้ออนไลน์ 24 ชั่วโมง

คู่มือนี้สำหรับย้ายบอทจากเครื่องที่บ้านไปอยู่บนเซิร์ฟเวอร์/อุปกรณ์ที่เปิดตลอด
เพื่อให้แจ้งเตือนได้แม้คุณไม่ได้อยู่บ้านและปิดคอม

## เลือกที่โฮสต์

| ทางเลือก | ค่าใช้จ่าย | ข้อดี | ข้อควรรู้ |
|---|---|---|---|
| **Oracle Cloud Always Free** | ฟรี | ARM 4 CPU / RAM 24GB ฟรีถาวร | สมัครยากนิดหนึ่ง ต้องมีบัตรเครดิตยืนยัน (ไม่ตัดเงิน) |
| **VPS เล็ก** (Hetzner, DigitalOcean, Vultr, RackNerd) | ~$4–6/เดือน (≈฿150–220) | ตั้งง่าย เสถียร มี IP นิ่ง | จ่ายรายเดือน/รายปี |
| **Raspberry Pi ที่บ้าน** | ครั้งเดียว ~฿1,500–2,500 | เปิดตลอด 24 ชม. กินไฟน้อย | ยังต้องพึ่งไฟ/เน็ตบ้าน |
| **Railway / Fly.io** | ~$2–5/เดือน | deploy จาก Git ง่าย | ต้อง mount volume ไม่งั้น DB หาย |
| Render Free | ฟรี | — | **ไม่แนะนำ**: sleep เมื่อไม่มีคนใช้ บอทจะหลุด |

> บอทตัวนี้กิน RAM ไม่ถึง 100 MB ใช้ VPS สเปกต่ำสุดก็พอ

---

## สิ่งที่ต้องอัปโหลด

**ต้องมี**

```
bot.py  config.py  youtube.py  storage.py  fastdns.py
requirements.txt  channels.json  .env
```

**ไม่ต้องอัปโหลด** (สร้างใหม่บนเซิร์ฟเวอร์)

```
.venv/   __pycache__/   logs/
```

**ควรอัปโหลดเพิ่ม** ถ้าอยากให้จำคลิปที่เคยแจ้งแล้ว

```
data/notifier.db
```

> ถ้าไม่อัป `notifier.db` บอทจะเริ่มนับใหม่ (จำคลิป 15 รายการล่าสุดไว้เงียบ ๆ)
> ไม่มีการยิงย้อนหลังอยู่แล้ว จึงไม่สแปม

จาก Windows (PowerShell) ตัวอย่างคำสั่ง:

```powershell
scp bot.py config.py youtube.py storage.py fastdns.py requirements.txt channels.json ubuntu@IP:/tmp/yt/
scp .env ubuntu@IP:/tmp/yt/
scp data/notifier.db ubuntu@IP:/tmp/yt/data/
```

---

## วิธี A: VPS Ubuntu + systemd (แนะนำ)

1. สร้าง VPS Ubuntu 24.04 แล้ว SSH เข้าไป

   ```bash
   ssh ubuntu@IP
   ```

2. ติดตั้งแพ็กเกจพื้นฐาน

   ```bash
   sudo apt update
   sudo apt install -y python3-venv
   ```

3. สร้างโฟลเดอร์และคัดลอกไฟล์

   ```bash
   sudo mkdir -p /opt/yt-notifier
   sudo chown $USER /opt/yt-notifier
   # คัดลอกไฟล์เข้า /opt/yt-notifier (scp / git / rsync)
   ```

4. รันสคริปต์ติดตั้ง (สร้าง venv, ผู้ใช้ `ytbot`, systemd service ให้อัตโนมัติ)

   ```bash
   cd /opt/yt-notifier
   sudo bash deploy/install.sh
   ```

5. ใส่โทเคน (ถ้ายังไม่มี)

   ```bash
   sudo -u ytbot nano /opt/yt-notifier/.env
   sudo systemctl restart yt-notifier
   ```

6. ตรวจสอบ

   ```bash
   systemctl status yt-notifier
   journalctl -u yt-notifier -f
   ```

   เห็น `ล็อกอินสำเร็จ` และ `ซิงก์ slash command สำเร็จ` = ใช้ได้

### คำสั่งที่ใช้บ่อย

```bash
sudo systemctl restart yt-notifier   # หลังแก้ .env / อัปเดตโค้ด
sudo systemctl stop yt-notifier      # หยุด
sudo systemctl status yt-notifier    # ดูสถานะ
journalctl -u yt-notifier -n 100     # ดู log 100 บรรทัดล่าสุด
```

---

## วิธี B: Docker

1. ติดตั้ง Docker + Compose บนเซิร์ฟเวอร์
2. คัดลอกไฟล์ทั้งโปรเจกต์ (ยกเว้น `.venv/`, `data/`, `logs/`)
3. สร้างโฟลเดอร์และรัน

   ```bash
   mkdir -p data logs
   docker compose up -d --build
   docker compose logs -f
   ```

- `docker-compose.yml` mount `data/` และ `logs/` ไว้แล้ว ข้อมูลกันแจ้งซ้ำจึงอยู่รอด
- อัปเดตโค้ด: คัดลอกไฟล์ใหม่แล้ว `docker compose up -d --build`

---

## ปิดบอทที่เครื่องเดิม (สำคัญ)

ถ้ายังเปิด Scheduled Task `GONGX3 BOT` ไว้ จะกลายเป็น 2 บอทและแจ้งซ้ำได้

```powershell
Disable-ScheduledTask -TaskName "GONGX3 BOT"
```

(จะเปิดกลับมาทีหลังด้วย `Enable-ScheduledTask` ก็ได้)

---

## ตรวจว่าย้ายสำเร็จจริง

1. ใน Discord พิมพ์ `/status` → ควรเห็น "ตรวจล่าสุด" เป็นเวลาปัจจุบัน
2. ปิดคอมที่บ้าน แล้วลอง `/status` อีกครั้ง → ยังตอบ = บอทอยู่บนเซิร์ฟเวอร์แล้ว
3. ดู log บนเซิร์ฟเวอร์ว่ามีบรรทัดตรวจคลิปทุก 5 นาที

---

## สำรองข้อมูล

สำรอง 2 อย่างนี้เป็นประจำ (เช่น สัปดาห์ละครั้ง)

- `data/notifier.db` — ประวัติคลิปที่แจ้งแล้ว
- `.env` — โทเคนและค่าตั้ง (เก็บให้ปลอดภัย อย่าแชร์)

```bash
sudo cp /opt/yt-notifier/data/notifier.db ~/notifier-backup-$(date +%F).db
```

---

## ความปลอดภัย

- เปิด firewall แค่พอร์ต SSH (22) ไม่ต้องเปิดพอร์ตอื่น
- บอทไม่ต้องใช้พอร์ตขาเข้าเลย (เชื่อมออกอย่างเดียว)
- `.env` ตั้งสิทธิ์ `600` และเป็นของ user `ytbot`
- ห้าม commit `.env` ขึ้น Git
- ถ้าโทเคนเคยหลุด ให้ Reset Token แล้วอัปเดต `.env` ทั้งเครื่องบ้านและเซิร์ฟเวอร์

---

## เรื่องไลฟ์สด (อ่านก่อน)

บอทปัจจุบันแจ้งจาก **RSS** ซึ่ง:

- ไม่แจ้งไลฟ์ที่กำลังสดอยู่ (RSS จะเห็นก็ต่อเมื่อคลิปถูกเผยแพร่เป็นวิดีโอแล้ว)
- พรีเมียร์มักขึ้นหลังเริ่ม/จบไลฟ์

ถ้าต้องการให้แฟนคลับรู้ทันทีตอนกดไลฟ์ ต้องเพิ่ม **ตัวเช็กสถานะไลฟ์**
(เช็กหน้า `/live` ของช่องทุก ~2 นาที แล้วแจ้งเมื่อพบว่ากำลังไลฟ์)
แจ้งได้เลยถ้าต้องการให้เพิ่มฟีเจอร์นี้
