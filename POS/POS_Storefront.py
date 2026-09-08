import sys
from PySide6.QtWidgets import QApplication, QMessageBox
from POS_CreateUI import MainWindow
from POS_payment import PaymentMixin

class StoreWindow(MainWindow, PaymentMixin):
    def __init__(self):
        super().__init__()
        self.setup_connections()

    def setup_connections(self):
        self.pushButton.clicked.connect(self.confirm_photo)
        self.pushButton_2.clicked.connect(self.retake_photo)
        self.pushButton_3.clicked.connect(self.confirm_sale)
        self.pushButton_4.clicked.connect(self.delete_product)
        self.pushButton_5.clicked.connect(self.payment)

    def confirm_photo(self):
        frame = self.camera_system.capture_image()

        if frame is not None:
            print("ถ่ายภาพสินค้าเรียบร้อย")

    def retake_photo(self):
        self.camera_system.retake()
        print("กลับมาแสดงภาพจากกล้อง")
    
    def closeEvent(self, event):
        self.camera_system.stop_camera()
        event.accept()

    def confirm_sale(self):
        self.stackedWidget.setCurrentIndex(1)

    def delete_product(self):
        print("ลบรายการสินค้า")

    def payment(self):
        # TODO: ยังไม่มี get_total_due() จริง (รอทำระบบตะกร้า)
        total = 100.0

        selected_item = self.listWidget_3.currentItem()
        if selected_item is None:
            QMessageBox.warning(self, "แจ้งเตือน", "กรุณาเลือกช่องทางการชำระเงินก่อน")
            return

        channel = selected_item.text()
        if channel == "ชำระด้วยเงินสด":
            record = self.Cash(total)
        else:  
            record = self.PromptPayQR(total)

        if record:
            print(f"ชำระเงินสำเร็จ: {record}")
            self.stackedWidget.setCurrentIndex(0)  


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = StoreWindow()
    window.showMaximized()
    sys.exit(app.exec())