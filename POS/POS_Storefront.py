import sys

from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton

from POS_CreateUI import MainWindow
from POS_payment import PaymentMixin
from POS_Sales import check_storefront_stock, save_sale_to_db


class StoreWindow(MainWindow, PaymentMixin):
    def __init__(self):
        super().__init__()
        # การชำระเงินที่รับเงินแล้วแต่ยังบันทึกการขายไม่สำเร็จ
        # (ใช้ตอนกดลองใหม่ จะได้ไม่เรียกเก็บเงินลูกค้าซ้ำ)
        self._pending_payment = None
        self.setup_back_button()
        self.setup_connections()

    def setup_back_button(self):
        """ปุ่มกลับไปแก้ตะกร้าในหน้าชำระเงิน เดิมเข้าหน้านี้แล้วกลับไม่ได้
        นอกจากจ่ายเงินให้จบ"""
        self.back_button = QPushButton("← กลับไปแก้ไขรายการ")
        self.back_button.setMinimumHeight(60)
        self.back_button.setFont(self.pushButton_5.font())
        self.back_button.setStyleSheet(self.pushButton_2.styleSheet())

        layout = self.pushButton_5.parentWidget().layout()
        layout.insertWidget(layout.indexOf(self.pushButton_5), self.back_button)

    def setup_connections(self):
        # หมายเหตุ: ปุ่ม pushButton (ถ่ายภาพ), pushButton_2 (ถ่ายซ้ำ)
        # และ pushButton_4 (ลบรายการที่เลือก) ถูกเชื่อมไว้แล้วใน
        # MainWindow.setup_sales_cart() (POS_CreateUI.py) ซึ่งเชื่อมกับ
        # ตะกร้าสินค้า (SalesCartWidget) จริง ๆ ที่นี่จึงเชื่อมเฉพาะปุ่ม
        # ที่เป็นของหน้าร้าน (ยืนยันการซื้อขาย / ชำระเงิน) เท่านั้น
        # เพื่อไม่ให้เชื่อมซ้ำซ้อนกับของเดิม
        self.pushButton_3.clicked.connect(self.confirm_sale)
        self.pushButton_5.clicked.connect(self.payment)
        self.back_button.clicked.connect(self.back_to_cart)

    def back_to_cart(self):
        if self._pending_payment is not None:
            QMessageBox.warning(
                self,
                "แจ้งเตือน",
                "รับเงินรายการนี้แล้วแต่ยังบันทึกการขายไม่สำเร็จ "
                "กรุณากดชำระค่าสินค้าอีกครั้งเพื่อบันทึกให้เสร็จก่อน",
            )
            return
        self.stackedWidget.setCurrentIndex(0)

    def closeEvent(self, event):
        self.camera_system.stop_camera()
        event.accept()

    # -----------------------------------------------------
    # ยืนยันการซื้อขาย -> ไปหน้าตรวจสอบรายการสินค้า (page_2)
    # -----------------------------------------------------

    def confirm_sale(self):
        if self.cart_table.rowCount() == 0:
            QMessageBox.warning(
                self,
                "แจ้งเตือน",
                "กรุณาสแกนสินค้าอย่างน้อย 1 ชิ้นก่อนยืนยันการซื้อขาย",
            )
            return

        # เติมรายการสินค้าในตะกร้า (พร้อมรูปภาพ) ลงในหน้าตรวจสอบรายการ
        self.sales_summary_table.load_from_cart(self.cart_table)

        total = self.cart_table.total_amount()
        total_items = self.cart_table.total_items()
        savings = self.cart_table.total_savings()

        self.label_2.setText(
            f"รวมยอดสั่งซื้อ {total:,.2f} ฿\nประหยัดไป {savings:,.2f} ฿"
        )
        self.label_4.setText(
            f"จำนวนสินค้า {total_items} ชิ้น  |  ยอดรวมสุทธิ {total:,.2f} ฿"
        )

        self.stackedWidget.setCurrentIndex(1)

    # -----------------------------------------------------
    # ชำระเงิน
    # -----------------------------------------------------

    def payment(self):
        total = self.cart_table.total_amount()

        if total <= 0:
            QMessageBox.warning(self, "แจ้งเตือน", "ไม่มีรายการสินค้าให้ชำระเงิน")
            return

        if self._pending_payment is not None:
            # รับเงินไปแล้วรอบก่อน แต่บันทึกไม่สำเร็จ ลองบันทึกใหม่อย่างเดียว
            record = self._pending_payment
        else:
            selected_item = self.listWidget_3.currentItem()
            if selected_item is None:
                QMessageBox.warning(self, "แจ้งเตือน", "กรุณาเลือกช่องทางการชำระเงินก่อน")
                return

            # เช็กของหน้าร้านก่อนรับเงิน ไม่ใช่หลังรับเงิน
            stock_error = check_storefront_stock(self.cart_table.cart_items())
            if stock_error:
                QMessageBox.warning(
                    self,
                    "สินค้าหน้าร้านไม่พอ",
                    f"ยังไม่ได้รับเงิน กรุณาแก้ไขตะกร้าก่อน:\n{stock_error}",
                )
                return

            channel = selected_item.text()

            if channel == "ชำระด้วยเงินสด":
                record = self.Cash(total)
            else:
                record = self.PromptPayQR(total)

            if not record:
                return

        print(f"ชำระเงินสำเร็จ: {record}")

        # บันทึกการขายจริงลง SQL (sales / sale_items) + ตัดจำนวนสินค้า
        # หน้าร้านตามรายการในตะกร้า (ดู POS_Sales.save_sale_to_db)
        sale_id, error = save_sale_to_db(
            self.cart_table.cart_items(),
            total,
            payment_method=record.get("method", "CASH"),
        )

        if error:
            self._pending_payment = record
            QMessageBox.critical(
                self,
                "บันทึกการขายไม่สำเร็จ",
                f"รับชำระเงินแล้ว แต่บันทึกรายการขายลงระบบไม่สำเร็จ:\n{error}\n\n"
                "กด \"ชำระค่าสินค้า\" อีกครั้งเพื่อลองบันทึกใหม่ "
                "(ระบบจะไม่เรียกเก็บเงินซ้ำ)",
            )
            return

        self._pending_payment = None

        print(f"บันทึกการขายสำเร็จ: sale_id={sale_id}")

        self.cart_table.clear_cart()
        self.sales_summary_table.setRowCount(0)

        self.stackedWidget.setCurrentIndex(0)

        # กลับมาแสดงภาพสดสำหรับลูกค้าคนถัดไป (หลังถ่ายภาพ กล้องจะค้างภาพไว้)
        self.camera_system.retake()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = StoreWindow()
    window.showMaximized()
    sys.exit(app.exec())