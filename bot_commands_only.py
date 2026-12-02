"""ตัวช่วยรันบอทในโหมด commands-only (ใช้กับ Scheduled Task)

เปิดบอทไว้ตอบ slash command เท่านั้น ไม่ตรวจคลิปใหม่เอง
เพื่อไม่ให้แจ้งเตือนซ้ำกับ GitHub Actions ที่ทำงาน 24 ชั่วโมงอยู่แล้ว

ใช้งาน: pythonw.exe bot_commands_only.py
(ใช้ pythonw เพื่อไม่ให้มีหน้าต่าง console ค้างอยู่)
"""

import os

os.environ["ENABLE_POLLER"] = "false"

from bot import main  # noqa: E402 - ต้องตั้ง env ก่อน import

if __name__ == "__main__":
    main()
