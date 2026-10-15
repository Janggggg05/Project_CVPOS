from datetime import datetime
from io import BytesIO

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QLabel, QPushButton, QMessageBox
)

PROMPTPAY_ID = "0983694792"


def _format_promptpay_target(promptpay_id: str) -> tuple[str, str]:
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
    return f"{tag}{len(value):02d}{value}"


def _crc16_ccitt(data: str) -> str:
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
    tag, target = _format_promptpay_target(promptpay_id)

    merchant_info = _tlv("00", "A000000677010111") + _tlv(tag, target)

    payload = (
        _tlv("00", "01")
        + _tlv("01", "12" if amount else "11")
        + _tlv("29", merchant_info)
        + _tlv("53", "764")
    )

    if amount:
        payload += _tlv("54", f"{amount:.2f}")

    payload += _tlv("58", "TH")

    payload += "6304"
    payload += _crc16_ccitt(payload)

    return payload


class PaymentMixin:
    def Cash(self, amount_due: float):
        if amount_due <= 0:
            QMessageBox.warning(self, "แจ้งเตือน", "ยอดที่ต้องชำระต้องมากกว่า 0 บาท")
            return None

        confirmed = self._show_cash_confirm_popup(amount_due)
        if not confirmed:
            return None

        return self._save_payment_record("CASH", amount_due)

    def _show_cash_confirm_popup(self, amount_due: float) -> bool:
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

        qr_pixmap = self._generate_qr(amount_due)
        if qr_pixmap is None:
            QMessageBox.warning(self, "ผิดพลาด", "สร้าง QR ไม่สำเร็จ")
            return None

        dialog = self._build_qr_dialog(qr_pixmap, amount_due)

        paid = self._wait_for_payment(dialog)
        dialog.close()

        if not paid:
            return None

        return self._save_payment_record("QR", amount_due)

    def _generate_qr(self, amount_due: float) -> QPixmap | None:
        try:
            import qrcode
        except ImportError:
            QMessageBox.warning(
                self, "ขาดไลบรารี",
                "ยังไม่ได้ติดตั้งไลบรารี qrcode สำหรับสร้าง QR พร้อมเพย์\n"
                "กรุณารันคำสั่ง: pip install \"qrcode[pil]\""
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
        record = {
            "method": method,
            "amount": amount,
            "status": "PAID",
            "timestamp": datetime.now().isoformat(timespec="seconds"),
        }
        if extra:
            record.update(extra)

        print(f"[PAYMENT SAVED] {record}")
        return record
