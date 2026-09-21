import sys

from PySide6.QtWidgets import QApplication, QMessageBox

from POS_CreateUI import MainWindow
from POS_payment import PaymentMixin
from POS_Sales import save_sale_to_db


class StoreWindow(MainWindow, PaymentMixin):
    def __init__(self):
        super().__init__()
        self.setup_connections()

    def setup_connections(self):
        # หมายเหตุ: ปุ่ม pushButton (ถ่ายภาพ), pushButton_2 (ถ่ายซ้ำ)
        # และ pushButton_4 (ลบรายการที่เลือก) ถูกเชื่อมไว้แล้วใน
        # MainWindow.setup_sales_cart() (POS_CreateUI.py) ซึ่งเชื่อมกับ
        # ตะกร้าสินค้า (SalesCartWidget) จริง ๆ ที่นี่จึงเชื่อมเฉพาะปุ่ม
        # ที่เป็นของหน้าร้าน (ยืนยันการซื้อขาย / ชำระเงิน) เท่านั้น
        # เพื่อไม่ให้เชื่อมซ้ำซ้อนกับของเดิม
        self.pushButton_3.clicked.connect(self.confirm_sale)
        self.pushButton_5.clicked.connect(self.payment)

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

        self.label_2.setText(
            f"รวมยอดสั่งซื้อ {total:,.2f} ฿"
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

        selected_item = self.listWidget_3.currentItem()
        if selected_item is None:
            QMessageBox.warning(self, "แจ้งเตือน", "กรุณาเลือกช่องทางการชำระเงินก่อน")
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
            QMessageBox.critical(
                self,
                "บันทึกการขายไม่สำเร็จ",
                f"รับชำระเงินแล้ว แต่บันทึกรายการขายลงระบบไม่สำเร็จ:\n{error}\n\n"
                "กรุณาแจ้งผู้ดูแลระบบ (รายการในตะกร้ายังไม่ถูกล้าง "
                "สามารถกดชำระเงินซ้ำเพื่อลองบันทึกใหม่ได้)",
            )
            return

        print(f"บันทึกการขายสำเร็จ: sale_id={sale_id}")

        self.cart_table.clear_cart()
        self.sales_summary_table.setRowCount(0)

        self.stackedWidget.setCurrentIndex(0)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = StoreWindow()
    window.showMaximized()
    sys.exit(app.exec())