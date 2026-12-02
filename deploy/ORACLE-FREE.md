# เอา GONGX3 BOT ขึ้น Oracle Cloud Always Free (ฟรีถาวร)

คู่มือนี้พาไปทีละขั้นตั้งแต่สมัครจนบอทออนไลน์ 24 ชั่วโมง
บอทนี้ **ไม่ต้องเปิดพอร์ตขาเข้า** (เชื่อมออกหาที่ Discord/YouTube อย่างเดียว)
จึงไม่ต้องแก้ Security List หรือ firewall เพิ่ม

> ใช้เวลา ~20–30 นาที (ขึ้นกับความเร็วในการสมัคร)

---

## 1) สมัคร Oracle Cloud Free Tier

1. เปิด <https://www.oracle.com/cloud/free/>
2. สมัครด้วยอีเมล ยืนยันอีเมล
3. ใส่บัตรเครดิต/เดบิตเพื่อยืนยันตัวตน (Oracle จะตัดทดสอบเล็กน้อยแล้วคืน ไม่ใช่ค่าบริการ)
4. **Home region** — เลือกแล้วเปลี่ยนภายหลังไม่ได้ (สำคัญที่สุดในหน้านี้)

   | อันดับ | Region | เหตุผล |
   |---|---|---|
   | 1 (แนะนำ) | **Singapore** (`ap-singapore-1`) | ใกล้ไทยที่สุด ~30–60 ms, มี 3 availability domain, A1 มีโอกาสได้มากกว่า |
   | 2 | **Kulai / Malaysia** (`ap-kulai-1`) | ใกล้ไทยพอ ๆ กัน คนใช้ยังน้อย |
   | 3 | **Osaka** (`ap-osaka-1`) | ใกล้ไทยระดับหนึ่ง แต่มี AD เดียว A1 หายาก |
   | ❌ เลี่ยง | **Tokyo / Seoul** | หน้าสมัคร Oracle ขึ้นเตือนเองว่า A1  demand สูงมาก แทบไม่ได้เครื่อง |

   > ไม่มี region ในประเทศไทยสำหรับ Free Tier (AIS Thailand เป็น sovereign region คนละแบบ)
   > **ถ้า A1 ขึ้น "Out of host capacity" ไม่ต้องกังวล** — เลือก **VM.Standard.E2.1.Micro (AMD)**
   > ซึ่งมี capacity ปกติ และบอทตัวนี้ใช้แรมไม่ถึง 100 MB จึงเหลือเฟือ
5. รออีเมลยืนยันว่า account พร้อมใช้งาน

> อย่าอัปเกรดเป็น Pay As You Go ถ้าไม่ต้องการจ่ายเงิน — ใช้สิทธิ์ Always Free อย่างเดียวพอ

---

## 2) สร้างเครื่อง (VM)

1. เข้า Console → เมนู ☰ → **Compute → Instances → Create instance**
2. ตั้งชื่อ เช่น `gongx3-bot`
3. **Image and shape**
   - Image: **Ubuntu 24.04** (Canonical)
   - Shape: **Ampere A1** (ARM) ถ้ามีให้เลือก และต้องขึ้นว่า *Always Free eligible*
     - ใช้ 1 OCPU / 6 GB ก็เหลือเฟือ
     - ถ้า A1 ไม่ว่าง ให้เลือก **VM.Standard.E2.1.Micro** (AMD, Always Free)
4. **Add SSH keys** → เลือก **Generate a key pair** → ดาวน์โหลด private key เก็บไว้
5. กด **Create** แล้วรอสถานะเป็น **Running**
6. จด **Public IP address** ไว้

> ถ้าเจอ "Out of host capacity" ให้เปลี่ยน Availability Domain หรือลองใหม่ภายหลัง

---

## 3) เชื่อมต่อ SSH จาก Windows

เปิด PowerShell แล้วรัน (แทนที่ path กับ IP):

```powershell
icacls "C:\Users\kongp\Downloads\ssh-key-2026-12-02.key" /inheritance:r /grant:r "$env:USERNAME:R"
ssh -i "C:\Users\kongp\Downloads\ssh-key-2026-12-02.key" ubuntu@140.xxx.xxx.xxx
```

บรรทัด `icacls` จำเป็นครั้งเดียว เพื่อให้ Windows อนุญาตให้ใช้ไฟล์ key
(ถ้าไม่ทำจะขึ้น `UNPROTECTED PRIVATE KEY FILE`)

---

## 4) อัปโหลดโปรเจกต์

บน Windows ให้แพ็กไฟล์เป็น `.tar.gz` (ตัด `.venv` กับ `logs` ออก):

```powershell
cd "E:\GONGX3 BOT"
tar -czf "$env:TEMP\gongx3-bot.tar.gz" --exclude=.venv --exclude=logs --exclude=__pycache__ --exclude=run-*.log .
scp -i "C:\Users\kongp\Downloads\ssh-key-2026-12-02.key" "$env:TEMP\gongx3-bot.tar.gz" ubuntu@140.xxx.xxx.xxx:~/
```

บนเซิร์ฟเวอร์ (ใน SSH):

```bash
sudo mkdir -p /opt/yt-notifier
sudo tar -xzf ~/gongx3-bot.tar.gz -C /opt/yt-notifier
sudo chown -R ubuntu:ubuntu /opt/yt-notifier
cd /opt/yt-notifier
ls
```

ควรเห็น `bot.py`, `deploy/`, `.env`, `data/` ฯลฯ

---

## 5) ติดตั้งและเปิดบอท

```bash
cd /opt/yt-notifier
sudo bash deploy/install.sh
```

สคริปต์จะทำให้:

- ติดตั้ง Python ที่จำเป็น
- สร้างผู้ใช้ระบบ `ytbot` (ไม่รันเป็น root)
- สร้าง `.venv` + ติดตั้งไลบรารี
- ลง systemd service ชื่อ `yt-notifier` ให้เริ่มเองและ restart เองเมื่อ crash

ถ้าไฟล์ `.env` ที่อัปมามี token อยู่แล้ว บอทจะเริ่มทำงานทันที

ถ้ายังไม่มี token:

```bash
sudo -u ytbot nano /opt/yt-notifier/.env     # ใส่ DISCORD_TOKEN=
sudo systemctl restart yt-notifier
```

---

## 6) ตรวจสอบว่าออนไลน์

```bash
systemctl status yt-notifier --no-pager
journalctl -u yt-notifier -n 50 --no-pager
```

ต้องเห็นประมาณนี้:

```
ล็อกอินสำเร็จ: ... 
ซิงก์ slash command สำเร็จ 5 รายการ
```

และใน Discord พิมพ์ `/status` ควรตอบทันที

---

## 7) ปิดบอทที่เครื่องบ้าน (สำคัญ)

ถ้าเปิด Scheduled Task ที่บ้านไว้ด้วย จะกลายเป็น 2 บอทและแจ้งซ้ำ:

```powershell
Disable-ScheduledTask -TaskName "GONGX3 BOT"
```

---

## 8) ทดสอบขั้นสุดท้าย

1. เปิด Discord บนมือถือ พิมพ์ `/status`
2. **ปิดคอมที่บ้านทั้งเครื่อง**
3. พิมพ์ `/status` อีกครั้ง → ถ้ายังตอบ = บอทอยู่บน Oracle แล้วจริง

---

## 9) ตั้งเวลาให้ตรงไทย (อ่าน log ง่ายขึ้น)

```bash
sudo timedatectl set-timezone Asia/Bangkok
```

---

## คำสั่งที่ใช้บ่อยบนเซิร์ฟเวอร์

```bash
sudo systemctl status yt-notifier     # สถานะ
sudo systemctl restart yt-notifier    # หลังแก้ .env / อัปเดตโค้ด
sudo systemctl stop yt-notifier       # หยุดชั่วคราว
journalctl -u yt-notifier -f          # ดู log สด
sudo tail -f /opt/yt-notifier/logs/bot.log
```

## อัปเดตโค้ดในอนาคต

อัปจากเครื่อง Windows ใหม่แล้ว:

```bash
sudo systemctl restart yt-notifier
```

หรืออัปเฉพาะไฟล์ที่แก้:

```powershell
scp -i "...key" bot.py ubuntu@IP:/tmp/
```

```bash
sudo cp /tmp/bot.py /opt/yt-notifier/bot.py
sudo chown ytbot:ytbot /opt/yt-notifier/bot.py
sudo systemctl restart yt-notifier
```

---

## หมายเหตุเฉพาะ Oracle Free Tier

- **อย่าลบ instance ทิ้งถ้าไม่จำเป็น** — บางภูมิภาคมี quota จำกัด ถ้าสร้างใหม่บ่อยอาจไม่มี capacity
- Oracle อาจเรียกคืนเครื่องที่ไม่มี traffic นาน ๆ — บอทเรามี outbound ทุก 5 นาที จึงถือว่า active
- Always Free จำกัดจำนวน vCPU/RAM ต่อบัญชี (Ampere A1 รวม 4 OCPU/24 GB, AMD micro 2 เครื่อง)
- ไม่ต้องเปิดพอร์ตใด ๆ เพิ่ม เพราะบอทไม่รับ connection ขาเข้า
- สำรอง `data/notifier.db` เป็นระยะ:

  ```bash
  sudo cp /opt/yt-notifier/data/notifier.db ~/notifier-backup-$(date +%F).db
  ```

---

## แก้ปัญหาที่พบบ่อย

| อาการ | วิธีแก้ |
|---|---|
| `UNPROTECTED PRIVATE KEY FILE` | รัน `icacls` ตามขั้นตอนที่ 3 |
| `Permission denied (publickey)` | ใช้ user `ubuntu` และ key ไฟล์ที่ดาวน์โหลดตอนสร้าง instance |
| `Out of host capacity` | เปลี่ยน Availability Domain หรือเลือก shape AMD Micro |
| `python3: command not found` | `sudo apt update && sudo apt install -y python3 python3-venv` |
| service ไม่ขึ้น | `journalctl -u yt-notifier -n 100 --no-pager` เพื่อดู error |
| `/status` ไม่ตอบ | ตรวจ `systemctl status yt-notifier` และ token ใน `.env` |
| เวลาใน log ไม่ตรง | `sudo timedatectl set-timezone Asia/Bangkok` |
