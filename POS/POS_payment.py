import os
from datetime import datetime
from io import BytesIO

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QLabel, QPushButton, QMessageBox
)


# =========================================================
# ตั้งค่าพร้อมเพย์ร้านค้า
# =========================================================
# ใส่เบอร์โทรศัพท์ที่ผูกพร้อมเพย์ไว้ (10 หลัก ขึ้นต้นด้วย 0)
# หรือเลขบัตรประชาชน/เลขผู้เสียภาษี (13 หลัก) ของร้าน
#
# ตัวอย่าง: "0812345678" หรือ "1234567890123"
#
# ตั้งค่าด้วย environment variable PROMPTPAY_ID ก่อนเปิดโปรแกรม เช่น
#   Windows:     set PROMPTPAY_ID=0812345678
#   macOS/Linux: export PROMPTPAY_ID=0812345678
# ไม่เขียนเบอร์จริงไว้ในโค้ด เพราะโค้ดขึ้น GitHub ได้ทุกคนเห็น
PROMPTPAY_ID = os.getenv("PROMPTPAY_ID", "")


def _format_promptpay_target(promptpay_id: str) -> tuple[str, str]:
    """แปลง PROMPTPAY_ID เป็น (tag, value) สำหรับใส่ใน Merchant Account
    Information (tag 29) ตามมาตรฐาน EMV QR ของพร้อมเพย์:

    - เบอร์โทร 10 หลัก ขึ้นต้นด้วย 0 -> tag 01, แปลงเป็นรูปแบบ
      0066XXXXXXXXX (ตัด 0 นำหน้าออก แล้วใส่รหัสประเทศไทย 66 แทน)
    - เลขบัตรประชาชน/เลขผู้เสียภาษี 13 หลัก -> tag 02
    """
    digits = "".join(ch for ch in promptpay_id if ch.isdigit())

    if len(digits) == 10 and digits.startswith("0"):
        return "01", "0066" + digits[1:]

    if len(digits) == 13:
        return "02", digits

    raise ValueError(
        "PROMPTPAY_ID ต้องเป็นเบอร์โทร 10 หลัก (ขึ้นต้นด้วย 0) "
        "หรือเลขบัตรประชาชน/เลขผู้เสียภาษี 13 หลัก"
    )


def _tlv(tag: str, value: str) -> str:
    """สร้างช่องข้อมูลแบบ Tag-Length-Value ตามสเปก EMV QR"""
    return f"{tag}{len(value):02d}{value}"


def _crc16_ccitt(data: str) -> str:
    """คำนวณ CRC-16/CCITT-FALSE (ใช้ปิดท้าย payload ของ EMV QR เสมอ)"""
    crc = 0xFFFF
    for char in data:
        crc ^= ord(char) << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = (crc << 1) ^ 0x1021
            else:
                crc <<= 1
            crc &= 0xFFFF
    return f"{crc:04X}"


def generate_promptpay_payload(promptpay_id: str, amount: float | None = None) -> str:
    """สร้างข้อความ payload สำหรับ QR พร้อมเพย์ (มาตรฐาน EMV QR Code)
    ที่แอปธนาคารทุกเจ้าสแกนจ่ายได้จริง ระบุ amount เพื่อให้ QR ล็อกยอด
    เงินไว้ตายตัว (ลูกค้าแก้จำนวนเงินเองไม่ได้)"""
    tag, target = _format_promptpay_target(promptpay_id)

    merchant_info = _tlv("00", "A000000677010111") + _tlv(tag, target)

    payload = (
        _tlv("00", "01")  # Payload Format Indicator
        + _tlv("01", "12" if amount else "11")  # Point of Initiation Method
        + _tlv("29", merchant_info)  # Merchant Account Info (พร้อมเพย์)
        + _tlv("53", "764")  # Transaction Currency = THB
    )

    if amount:
        payload += _tlv("54", f"{amount:.2f}")  # Transaction Amount

    payload += _tlv("58", "TH")  # Country Code

    payload += "6304"  # CRC tag + length (คำนวณทับด้านล่าง)
    payload += _crc16_ccitt(payload)

    return payload


class PaymentMixin:
    """
    รวม logic การชำระเงินทั้ง 2 ช่องทาง
    ทุกฟังก์ชันคืนค่า payment record (dict) เมื่อจ่ายสำเร็จ หรือ None ถ้ายกเลิก/ล้มเหลว
    """
    def Cash(self, amount_due: float):
        # 1. ตรวจยอดที่ต้องจ่าย
        if amount_due <= 0:
            QMessageBox.warning(self, "แจ้งเตือน", "ยอดที่ต้องชำระต้องมากกว่า 0 บาท")
            return None

        # 2. แสดงยอดที่ต้องชำระ + ปุ่ม "ตกลง" ปุ่มเดียว (ไม่ต้องพิมพ์จำนวน
        # เงินที่รับมา/ไม่คำนวณเงินทอน พนักงานรับเงินสดแล้วกดตกลงยืนยันได้เลย)
        confirmed = self._show_cash_confirm_popup(amount_due)
        if not confirmed:
            return None  # ลูกค้า/พนักงานกดยกเลิก

        # 3. บันทึกว่า CASH / PAID
        return self._save_payment_record("CASH", amount_due)

    def _show_cash_confirm_popup(self, amount_due: float) -> bool:
        """Popup ยืนยันรับเงินสด แสดงแค่ยอดที่ต้องชำระ + ปุ่ม "ตกลง" เดียว"""
        dialog = QDialog(self)
        dialog.setWindowTitle("รับเงินสด")
        dialog.setMinimumWidth(320)
        layout = QVBoxLayout(dialog)

        label = QLabel(f"ยอดที่ต้องชำระ: {amount_due:.2f} ฿")
        label.setAlignment(Qt.AlignCenter)
        layout.addWidget(label)

        confirm_btn = QPushButton("ตกลง")
        confirm_btn.setStyleSheet(
            "QPushButton { background-color: #2e7d32; color: white; "
            "border-radius: 6px; padding: 10px; font-weight: bold; font-size: 15px; }"
        )
        layout.addWidget(confirm_btn)

        result = {"ok": False}

        def on_confirm():
            result["ok"] = True
            dialog.accept()

        confirm_btn.clicked.connect(on_confirm)

        dialog.exec()
        return result["ok"]

    def PromptPayQR(self, amount_due: float):
        if amount_due <= 0:
            QMessageBox.warning(self, "แจ้งเตือน", "ยอดที่ต้องชำระต้องมากกว่า 0 บาท")
            return None

        # 1. สร้าง QR ตามยอด
        qr_pixmap = self._generate_qr(amount_due)
        if qr_pixmap is None:
            QMessageBox.warning(self, "ผิดพลาด", "สร้าง QR ไม่สำเร็จ")
            return None

        # 2. แสดง QR + 3. รอการชำระ (dialog ค้างไว้จนกว่าจะตรวจสถานะผ่าน/ยกเลิก)
        dialog = self._build_qr_dialog(qr_pixmap, amount_due)

        # 4. ไม่มีระบบตรวจสอบการชำระเงินจริง (ยังไม่ผูกเกตเวย์) ใช้ปุ่มกด
        # ยืนยันเองว่าลูกค้าจ่ายแล้ว หลังตรวจสลิป/แอปธนาคารด้วยตา
        paid = self._wait_for_payment(dialog)
        dialog.close()

        if not paid:
            return None

        # 5. บันทึกว่า QR / PAID
        return self._save_payment_record("QR", amount_due)

    def _generate_qr(self, amount_due: float) -> QPixmap | None:
        """สร้าง QR พร้อมเพย์จริงตามยอดที่ต้องชำระ (มาตรฐาน EMV QR Code)
        ใช้ไลบรารี qrcode เรนเดอร์ payload เป็นรูปภาพ ต้องติดตั้งก่อน:

            pip install "qrcode[pil]"

        ต้องตั้งค่า PROMPTPAY_ID (environment variable) เป็นเบอร์/เลขจริงของร้าน
        ก่อนใช้งาน ไม่งั้น QR จะสแกนได้แต่โอนผิดบัญชี
        """
        try:
            import qrcode
        except ImportError:
            QMessageBox.warning(
                self, "ขาดไลบรารี",
                "ยังไม่ได้ติดตั้งไลบรารี qrcode สำหรับสร้าง QR พร้อมเพย์\n"
                "กรุณารันคำสั่ง: pip install \"qrcode[pil]\""
            )
            return None

        if not PROMPTPAY_ID:
            QMessageBox.warning(
                self, "ยังไม่ได้ตั้งค่าพร้อมเพย์",
                "กรุณาตั้งค่า environment variable PROMPTPAY_ID "
                "เป็นเบอร์โทรหรือเลขประจำตัวที่ผูกพร้อมเพย์ของร้าน "
                "แล้วเปิดโปรแกรมใหม่"
            )
            return None

        try:
            payload = generate_promptpay_payload(PROMPTPAY_ID, amount_due)
        except ValueError as error:
            QMessageBox.warning(self, "ตั้งค่าพร้อมเพย์ไม่ถูกต้อง", str(error))
            return None

        qr_image = qrcode.make(payload, box_size=8, border=2)

        buffer = BytesIO()
        qr_image.save(buffer, format="PNG")

        pixmap = QPixmap()
        if not pixmap.loadFromData(buffer.getvalue()):
            return None

        return pixmap

    def _build_qr_dialog(self, qr_pixmap: QPixmap, amount_due: float) -> QDialog:
        dialog = QDialog(self)
        dialog.setWindowTitle("สแกนจ่ายด้วย QR พร้อมเพย์")
        dialog.setMinimumWidth(340)
        layout = QVBoxLayout(dialog)

        layout.addWidget(QLabel(f"ยอดที่ต้องชำระ: {amount_due:.2f} ฿"))

        qr_label = QLabel()
        qr_label.setPixmap(qr_pixmap)
        qr_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(qr_label)

        status_label = QLabel("กำลังรอการชำระเงิน...")
        status_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(status_label)
        confirm_btn = QPushButton("ยืนยันว่าจ่ายแล้ว")
        confirm_btn.setStyleSheet(
            "QPushButton { background-color: #2e7d32; color: white; "
            "border-radius: 6px; padding: 8px; font-weight: bold; }"
        )
        layout.addWidget(confirm_btn)

        cancel_btn = QPushButton("ยกเลิก")
        layout.addWidget(cancel_btn)

        dialog.confirm_btn = confirm_btn
        dialog.cancel_btn = cancel_btn
        dialog.status_label = status_label

        dialog.show()
        return dialog

    def _wait_for_payment(self, dialog: QDialog) -> bool:
        """
        ไม่มีระบบตรวจสอบสถานะการชำระเงินอัตโนมัติ (ยังไม่ผูกเกตเวย์จริง)
        พนักงานตรวจสลิป/แอปธนาคารด้วยตาแล้วกดปุ่ม "ยืนยันว่าจ่ายแล้ว" เอง
        """
        result = {"paid": False}

        def on_confirm():
            result["paid"] = True
            dialog.accept()

        def on_cancel():
            result["paid"] = False
            dialog.reject()

        dialog.confirm_btn.clicked.connect(on_confirm)
        dialog.cancel_btn.clicked.connect(on_cancel)
        dialog.exec()
        return result["paid"]

    def _save_payment_record(self, method: str, amount: float, extra: dict | None = None) -> dict:
        """
        หมายเหตุ: การขายจริง (sales / sale_items + ตัดสต๊อกหน้าร้าน) ถูก
        บันทึกแยกไว้ที่ POS_Sales.save_sale_to_db() ซึ่งเรียกจาก
        POS_Storefront.payment() หลังจากฟังก์ชันนี้คืนค่าสำเร็จ ฟังก์ชันนี้
        เป็นแค่บันทึก/คืนผลของ "การชำระเงิน" ช่องทางนี้เท่านั้น
        """
        record = {
            "method": method,       # "CASH" หรือ "QR"
            "amount": amount,
            "status": "PAID",
            "timestamp": datetime.now().isoformat(timespec="seconds"),
        }
        if extra:
            record.update(extra)

        print(f"[PAYMENT SAVED] {record}")
        return record