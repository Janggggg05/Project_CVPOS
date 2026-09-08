import sys
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QListWidgetItem,
    QVBoxLayout,
    QHBoxLayout,
    QSizePolicy
)
from PySide6.QtGui import QFont, QIcon
from PySide6.QtCore import Qt ,QSize
from POS_Camera import Camera
from POS_UI import Ui_MainWindow
import os

class MainWindow(QMainWindow, Ui_MainWindow):
    ICON_DIR = os.path.join(os.path.dirname(__file__), "assets", "icon")
    def __init__(self):
        super().__init__()
        self.setupUi(self)
        self.finish_UI()
        
        self.camera_system = Camera(self.camera)
        self.camera_system.start_camera()

    def NameBT(self):
        # --- หน้าแรก ---
        self.logo.setText("ชื่อร้านค้า")
        self.label_1.setText(f"รายการสินค้า (0)")
        self.pushButton.setText("กดยืนยันเพื่อถ่ายภาพสินค้า")
        self.pushButton_2.setText("ถ่ายซ้ำ")
        self.pushButton_3.setText("ยืนยันการซื้อขาย")
        self.pushButton_4.setText("ลบรายการที่เลือก")

        # --- หน้าสอง ---
        self.label_3.setText("ตรวจสอบรายการสินค้า (จำนวนสินค้า)")
        self.label.setText("ข้อมูลการชำระเงิน")
        self.label_2.setText("รวมยอดสั่งซื้อ 0.00 ฿\nประหยัดไป 0.00 ฿")
        self.label_4.setText(
            "รวมการสั่งซื้อ       0.00 ฿\n"
            "ส่วนลด                0.00 ฿\n"
            "ยอดชำระเงินทั้งหมด   0.00 ฿"
        )
        self.label_5.setText("ช่องทางการชำระเงิน")
        self.pushButton_5.setText("ชำระค่าสินค้า")

        # ช่องทางชำระเงิน
        self.listWidget_3.clear()
        self.listWidget_3.setIconSize(QSize(80, 80))
        payment_channels = [
                    ("ชำระด้วยเงินสด", "Cash.png"),
                    ("QR พร้อมเพย์", "PromptPay.png"),
                ]
        for text, icon_file in payment_channels:
                item = QListWidgetItem(text)
                icon_path = os.path.join(self.ICON_DIR, icon_file)
                item.setIcon(QIcon(icon_path))
                item.setTextAlignment(Qt.AlignVCenter) 
                self.listWidget_3.addItem(item)
        
    def BGcolor(self):
        #สีที่ใช้มีเขียวกับเทา
        green_btn = """
            QPushButton {
                background-color: #2e7d32;
                color: white;
                border-radius: 6px;
                padding: 10px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #256428; }
        """
        dark_btn = """
            QPushButton {
                background-color: #424242;
                color: white;
                border-radius: 6px;
                padding: 10px;
            }
            QPushButton:hover { background-color: #303030; }
        """
        
        # หน้าแรก
        self.pushButton.setStyleSheet(green_btn)
        self.pushButton_3.setStyleSheet(green_btn)
        self.pushButton_2.setStyleSheet(dark_btn)
        self.pushButton_4.setStyleSheet(dark_btn)

        # หน้าสอง
        self.pushButton_5.setStyleSheet(green_btn)

        # กล่องกล้อง: พื้นดำ ตัวหนังสือขาว กึ่งกลาง (ใส่ไว้ก่อนยังไม่ต่อกล้อง)
        self.camera.setStyleSheet("background-color: black; color: white;")
        self.camera.setAlignment(Qt.AlignCenter)
        self.camera.setText("ภาพจากกล้องเว็บแคม")

    def ResizeUI(self):
        # หน้าต่างหลักสามารถย่อ/ขยายได้
        self.setMinimumSize(900, 600)

        # =====================================================
        # stackedWidget ให้เต็มพื้นที่ของหน้าต่าง
        # =====================================================
        main_layout = QVBoxLayout(self.centralwidget)
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.addWidget(self.stackedWidget)

        # =====================================================
        # หน้าแรก
        # =====================================================
        self.camera.setMinimumSize(0, 0)
        self.listWidget.setMinimumSize(0, 0)

        self.layoutWidget.setMinimumSize(0, 0)
        self.layoutWidget1.setMinimumSize(0, 0)

        self.layoutWidget.setSizePolicy(
            QSizePolicy.Expanding, QSizePolicy.Expanding
        )
        self.layoutWidget1.setSizePolicy(
            QSizePolicy.Expanding, QSizePolicy.Expanding
        )

        # ให้ชื่อร้านและหัวข้อใช้พื้นที่เท่าที่จำเป็น
        # ส่วนกล้อง/รายการสินค้าเป็นส่วนที่ขยายตามหน้าต่าง
        self.logo.setSizePolicy(
            QSizePolicy.Preferred, QSizePolicy.Fixed
        )
        self.label_1.setSizePolicy(
            QSizePolicy.Preferred, QSizePolicy.Fixed
        )

        self.camera.setSizePolicy(
            QSizePolicy.Expanding, QSizePolicy.Expanding
        )
        self.listWidget.setSizePolicy(
            QSizePolicy.Expanding, QSizePolicy.Expanding
        )

        self.pushButton.setSizePolicy(
            QSizePolicy.Expanding, QSizePolicy.Fixed
        )
        self.pushButton_2.setSizePolicy(
            QSizePolicy.Expanding, QSizePolicy.Fixed
        )
        self.pushButton_3.setSizePolicy(
            QSizePolicy.Expanding, QSizePolicy.Fixed
        )
        self.pushButton_4.setSizePolicy(
            QSizePolicy.Expanding, QSizePolicy.Fixed
        )

        # ลำดับการกินพื้นที่ของ layout เดิมจาก Qt Designer
        self.verticalLayout.setStretch(0, 0)  # logo
        self.verticalLayout.setStretch(1, 1)  # camera
        self.verticalLayout.setStretch(2, 0)  # buttons

        self.verticalLayout_2.setStretch(0, 0)  # รายการสินค้า
        self.verticalLayout_2.setStretch(1, 1)  # list
        self.verticalLayout_2.setStretch(2, 0)  # buttons

        page1_layout = QHBoxLayout(self.page)
        page1_layout.setContentsMargins(20, 20, 20, 20)
        page1_layout.setSpacing(30)
        page1_layout.addWidget(self.layoutWidget, 1)
        page1_layout.addWidget(self.layoutWidget1, 1)

        # =====================================================
        # หน้าสอง
        # =====================================================
        self.layoutWidget2.setMinimumSize(0, 0)
        self.layoutWidget3.setMinimumSize(0, 0)

        self.layoutWidget2.setSizePolicy(
            QSizePolicy.Expanding, QSizePolicy.Expanding
        )
        self.layoutWidget3.setSizePolicy(
            QSizePolicy.Expanding, QSizePolicy.Expanding
        )

        self.label_3.setSizePolicy(
            QSizePolicy.Preferred, QSizePolicy.Fixed
        )
        self.label.setSizePolicy(
            QSizePolicy.Preferred, QSizePolicy.Fixed
        )
        self.label_5.setSizePolicy(
            QSizePolicy.Preferred, QSizePolicy.Fixed
        )
        self.label_4.setSizePolicy(
            QSizePolicy.Preferred, QSizePolicy.Fixed
        )
        self.label_2.setSizePolicy(
            QSizePolicy.Expanding, QSizePolicy.Fixed
        )
        self.pushButton_5.setSizePolicy(
            QSizePolicy.Expanding, QSizePolicy.Fixed
        )

        # หน้าตรวจสอบสินค้า: list ขยายตามพื้นที่
        self.verticalLayout_3.setStretch(0, 0)  # หัวข้อ
        self.verticalLayout_3.setStretch(1, 1)  # รายการสินค้า

        # หน้าชำระเงิน: ช่องทางชำระเงินขยายตามพื้นที่
        self.verticalLayout_5.setStretch(0, 0)  # หัวข้อ
        self.verticalLayout_5.setStretch(1, 0)  # รายละเอียด
        self.verticalLayout_5.setStretch(2, 0)  # หัวข้อช่องทาง
        self.verticalLayout_5.setStretch(3, 1)  # payment list

        self.verticalLayout_9.setStretch(0, 1)
        self.verticalLayout_9.setStretch(1, 0)

        page2_layout = QHBoxLayout(self.page_2)
        page2_layout.setContentsMargins(20, 20, 20, 20)
        page2_layout.setSpacing(30)
        page2_layout.addWidget(self.layoutWidget3, 1)
        page2_layout.addWidget(self.layoutWidget2, 1)

        # =====================================================
        # ปุ่ม
        # =====================================================
        for btn in (
            self.pushButton,
            self.pushButton_2,
            self.pushButton_3,
            self.pushButton_4,
            self.pushButton_5
        ):
            btn.setMinimumHeight(60)

        # =====================================================
        # Font
        # =====================================================
        title_font = QFont()
        title_font.setPointSize(12)
        title_font.setBold(True)

        for label in (
            self.logo,
            self.label_1,
            self.label_3,
            self.label,
            self.label_5
        ):
            label.setFont(title_font)

        button_font = QFont()
        button_font.setPointSize(12)

        for btn in (
            self.pushButton,
            self.pushButton_2,
            self.pushButton_3,
            self.pushButton_4,
            self.pushButton_5
        ):
            btn.setFont(button_font)

        payment_font = QFont()
        payment_font.setPointSize(12)
        self.label_4.setFont(payment_font)

    def finish_UI(self):
        self.NameBT()
        self.BGcolor()
        self.ResizeUI()
        self.stackedWidget.setCurrentIndex(0)  # เปิดมาเจอหน้าแรกก่อนเสมอ


if __name__ == "__main__":
    app = QApplication(sys.argv)
    myobj = MainWindow()
    myobj.show()
    sys.exit(app.exec())