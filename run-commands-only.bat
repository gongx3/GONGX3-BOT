@echo off
chcp 65001 >nul
cd /d "%~dp0"

rem โหมด commands-only: เปิดบอทไว้ตอบ slash command เท่านั้น
rem ไม่ตรวจคลิปใหม่เอง เพื่อไม่ให้แจ้งซ้ำกับ GitHub Actions ที่ทำงาน 24 ชม. อยู่แล้ว
set ENABLE_POLLER=false

if not exist ".venv\Scripts\python.exe" (
    echo กําลังสร้าง virtual environment ครั้งแรก...
    py -m venv .venv
    .venv\Scripts\python.exe -m pip install --upgrade pip
    .venv\Scripts\python.exe -m pip install -r requirements.txt
)

echo.
echo ============================================
echo  โหมด commands-only (ไม่แจ้งเตือนคลิปใหม่)
echo  ใช้ /test /status /latest /help ได้
echo  ปิดหน้าต่างนี้ = บอทออฟไลน์
echo ============================================
echo.

.venv\Scripts\python.exe bot.py
pause
