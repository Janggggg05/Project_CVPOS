from datetime import datetime
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QLabel, QLineEdit, QPushButton, QMessageBox
)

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

        # 2-3. แสดงคำแนะนำ + ให้ลูกค้าใส่เงินในกล่อง
        received, ok = self._ask_cash_received(amount_due)
        if not ok:
            return None  # ลูกค้า/พนักงานกดยกเลิก

        if received < amount_due:
            QMessageBox.warning(
                self, "เงินไม่พอ",
                f"ยอดที่ใส่มา ({received:.2f} ฿) น้อยกว่ายอดที่ต้องชำระ ({amount_due:.2f} ฿)"
            )
            return None

        change = received - amount_due

        # 4. กดยืนยัน -> เด้ง popup แสดงวิธีใช้งาน/สรุปเงินทอน + ปุ่มยืนยัน
        confirmed = self._show_cash_confirm_popup(amount_due, received, change)
        if not confirmed:
            return None

        # 5. บันทึกว่า CASH / PAID
        return self._save_payment_record("CASH", amount_due, extra={
            "received": received,
            "change": change,
        })

    def _ask_cash_received(self, amount_due: float):
        """กล่องกรอกจำนวนเงินที่ลูกค้าใส่ พร้อมคำแนะนำด้านบน"""
        dialog = QDialog(self)
        dialog.setWindowTitle("รับเงินสด")
        dialog.setMinimumWidth(320)
        layout = QVBoxLayout(dialog)

        hint = QLabel(
            f"ยอดที่ต้องชำระ: {amount_due:.2f} ฿\n"
            "กรุณาใส่จำนวนเงินที่ลูกค้าจ่ายมา แล้วกดตกลง"
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)

        amount_input = QLineEdit()
        amount_input.setPlaceholderText("เช่น 500")
        layout.addWidget(amount_input)

        confirm_btn = QPushButton("ตกลง")
        confirm_btn.setStyleSheet(
            "QPushButton { background-color: #2e7d32; color: white; "
            "border-radius: 6px; padding: 8px; font-weight: bold; }"
        )
        layout.addWidget(confirm_btn)

        result = {"ok": False, "value": 0.0}

        def on_confirm():
            try:
                value = float(amount_input.text())
                if value < 0:
                    raise ValueError
                result["value"] = value
                result["ok"] = True
                dialog.accept()
            except ValueError:
                QMessageBox.warning(dialog, "ผิดพลาด", "กรุณาใส่ตัวเลขที่ถูกต้อง")

        confirm_btn.clicked.connect(on_confirm)
        amount_input.returnPressed.connect(on_confirm)  # กด Enter แล้วยืนยันได้เลย

        dialog.exec()
        return result["value"], result["ok"]

    def _show_cash_confirm_popup(self, amount_due: float, received: float, change: float) -> bool:
        """Popup สรุป + วิธีใช้งาน + ปุ่มยืนยันสุดท้าย"""
        msg = QMessageBox(self)
        msg.setWindowTitle("ยืนยันการรับเงิน")
        msg.setIcon(QMessageBox.Information)
        msg.setText(
            f"ยอดที่ต้องชำระ:  {amount_due:.2f} ฿\n"
            f"รับเงินมา:         {received:.2f} ฿\n"
            f"เงินทอน:           {change:.2f} ฿\n\n"
            "วิธีใช้งาน: นับเงินทอนให้ลูกค้าก่อน แล้วกด \"ยืนยัน\" "
            "เพื่อบันทึกรายการนี้เป็นชำระด้วยเงินสด"
        )
        msg.setStandardButtons(QMessageBox.Ok | QMessageBox.Cancel)
        msg.button(QMessageBox.Ok).setText("ยืนยัน")
        msg.button(QMessageBox.Cancel).setText("ยกเลิก")
        msg.setDefaultButton(QMessageBox.Ok)
        return msg.exec() == QMessageBox.Ok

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

        # 4. ตรวจสถานะ (ตอนนี้ mock ด้วยปุ่มกดยืนยันเอง)
        paid = self._wait_for_payment(dialog)
        dialog.close()

        if not paid:
            return None

        # 5. บันทึกว่า QR / PAID
        return self._save_payment_record("QR", amount_due)

    def _generate_qr(self, amount_due: float) -> QPixmap:
        """
        TODO (รอ backend): แทนที่ด้วยการสร้าง QR พร้อมเพย์จริง เช่น
            - ใช้ library เช่น promptpay-qrcode ผูกกับเลขบัญชี/พร้อมเพย์ ID
              ของร้าน (เจ้าของร้านจะกรอกไว้ฝั่งหลังบ้าน)
            - แปลงข้อมูลเป็น QR payload -> render เป็นภาพ -> คืนเป็น QPixmap

        ตอนนี้: คืน placeholder สีขาวเปล่าไปก่อน เพื่อให้ flow ทั้งหมดรันได้
        """
        placeholder = QPixmap(280, 280)
        placeholder.fill(Qt.white)
        return placeholder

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
        ตอนนี้: รอพนักงาน/ลูกค้ากดปุ่มยืนยันเอง (mock)

        TODO (รอ backend): เปลี่ยนมาเช็คสถานะจริงแทน เช่น
            - ตั้ง QTimer ยิง request ไปที่ backend ทุก 2-3 วินาที (polling)
            - หรือรับ webhook จากเกตเวย์แล้วอัปเดต dialog.status_label
              เป็น "ชำระเงินสำเร็จ" อัตโนมัติ โดยไม่ต้องมีปุ่มกดเอง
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
        TODO (รอ backend): แทนที่ print ด้านล่างด้วยการ INSERT ลงฐานข้อมูลจริง
        (ตาราง payments: method, amount, status, timestamp, ...)
        """
        record = {
            "method": method,       # "CASH" หรือ "QR"
            "amount": amount,
            "status": "PAID",
            "timestamp": datetime.now().isoformat(timespec="seconds"),
        }
        if extra:
            record.update(extra)

        print(f"[PAYMENT SAVED] {record}")  # placeholder แทนการเขียนลง DB จริง
        return record