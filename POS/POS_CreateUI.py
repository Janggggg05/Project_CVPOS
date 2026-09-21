import sys
import shutil
import re
from pathlib import Path
from PySide6.QtWidgets import (
    QPushButton, QDialog, QLabel, QFileDialog, QLineEdit, QProgressBar, QTextEdit,
    QApplication,
    QMainWindow,
    QListWidgetItem,
    QListWidget,
    QVBoxLayout,
    QHBoxLayout,
    QSizePolicy
)
from PySide6.QtGui import QFont, QIcon
from PySide6.QtCore import Qt, QSize, QProcess
from POS_Camera import Camera
from POS_UI import Ui_MainWindow
from POS_Sales import Model2Classifier, SalesCartWidget, SalesSummaryWidget
import os

class MainWindow(QMainWindow, Ui_MainWindow):
    ICON_DIR = os.path.join(os.path.dirname(__file__), "assets", "icon")
    def __init__(self):
        super().__init__()
        self.setupUi(self)
        self.finish_UI()

        self.camera_system = Camera(self.camera)
        self.camera_system.start_camera()
        self.settings_button = QPushButton("⚙ ตั้งค่า / อัปเดต Dataset")
        self.settings_button.setMinimumHeight(45)
        self.settings_button.clicked.connect(self.open_settings)
        self.statusbar.addPermanentWidget(self.settings_button)

        self.setup_sales_cart()

    def setup_sales_cart(self):
        """
        แทนที่ listWidget เดิม (รายการสินค้าฝั่งซ้าย หน้าแรก) ด้วยตาราง
        ตะกร้าสินค้าจาก POS_Sales.py ที่มีรูปภาพหลักสินค้า + ช่องจำนวน
        แก้เองได้ และแทนที่ listWidget_2 เดิม (หน้าตรวจสอบรายการสินค้า
        ก่อนชำระเงิน) ด้วยตารางสรุปแบบมีรูปภาพเหมือนกันแต่แก้ไขไม่ได้
        (SalesSummaryWidget) โดยเสียบเข้าตำแหน่งเดิมใน layout ทั้งคู่
        เพื่อไม่ต้องแก้ POS_UI.py (ไฟล์ที่ auto-generate จาก Qt Designer)

        Model2Classifier โหลดโมเดลแบบ lazy เอง ถ้ายังไม่เคยเทรน/เลือก
        โมเดลจากหน้าตั้งค่า (⚙) การกดถ่ายภาพจะไม่ crash แค่จำแนกสินค้า
        ไม่ได้จนกว่าจะไปตั้งค่าให้เรียบร้อยก่อน
        """
        self.model2_classifier = Model2Classifier()

        self.cart_table = SalesCartWidget(self.model2_classifier)
        self.cart_table.cartChanged.connect(self.on_cart_changed)

        layout = self.listWidget.parentWidget().layout()
        index = layout.indexOf(self.listWidget)
        self.listWidget.hide()
        layout.insertWidget(index, self.cart_table)

        # หน้าตรวจสอบรายการสินค้า (page_2) — ตารางสรุปแบบมีรูปแต่แก้ไม่ได้
        self.sales_summary_table = SalesSummaryWidget()

        layout2 = self.listWidget_2.parentWidget().layout()
        index2 = layout2.indexOf(self.listWidget_2)
        self.listWidget_2.hide()
        layout2.insertWidget(index2, self.sales_summary_table)

        self.pushButton.clicked.connect(self.on_confirm_capture)
        self.pushButton_2.clicked.connect(self.camera_system.retake)
        self.pushButton_4.clicked.connect(self.cart_table.remove_selected_rows)

    def on_confirm_capture(self):
        """ปุ่ม 'กดยืนยันเพื่อถ่ายภาพสินค้า': ค้างภาพ + ให้ Model 1 หา
        Object ในเฟรม แล้วส่งแต่ละ Object ให้ Model 2 จำแนกรหัสสินค้า
        ก่อนเพิ่มเข้าตะกร้า"""
        frame = self.camera_system.capture_image()

        if frame is None:
            return

        added = self.cart_table.add_from_capture(
            frame, self.camera_system.last_objects
        )

        if added == 0 and not self.model2_classifier.is_ready:
            self.statusbar.showMessage(
                "ยังไม่พบโมเดลที่ใช้งาน (Model 2) "
                "กรุณาไปที่หน้าตั้งค่า (⚙) เพื่อเทรน/เลือกเวอร์ชันโมเดลก่อน",
                5000,
            )
        elif added == 0:
            self.statusbar.showMessage(
                "จำแนกสินค้าในภาพไม่ได้ ลองถ่ายใหม่อีกครั้ง", 5000
            )

    def on_cart_changed(self):
        self.label_1.setText(f"รายการสินค้า ({self.cart_table.rowCount()})")

    def open_settings(self):
        """หน้าจัดการข้อมูลสินค้า, Crop, Train และเลือกเวอร์ชันโมเดล"""
        dialog = QDialog(self)
        dialog.setWindowTitle("ตั้งค่า Model 2")
        dialog.resize(820, 650)
        layout = QVBoxLayout(dialog)
        # ค่าเริ่มต้นคือโฟลเดอร์ POS/ นี้เอง (ที่ Update_Model2.py,
        # Crop_Model2.py, Train_Model2.py ทั้งหมดถูกย้ายมาอยู่ด้วยกัน)
        # แทนที่จะเป็น path ส่วนตัวของเครื่องใดเครื่องหนึ่ง เพื่อให้ย้าย
        # โปรเจกต์ไปเครื่องอื่นแล้วยังใช้ได้ทันทีโดยไม่ต้องแก้ path เอง
        model2_dir = str(Path(__file__).resolve().parent)
        info = QLabel(
            "1) ดึงข้อมูลจากคลังสินค้า → 2) ครอปด้วย Model 1 → "
            "3) Train Local → 4) เลือกเวอร์ชันแล้วบันทึกใช้งาน"
        )
        layout.addWidget(info)
        path_row = QHBoxLayout()
        path_edit = QLineEdit(model2_dir)
        choose_btn = QPushButton("เลือกแฟ้ม")
        path_row.addWidget(path_edit, 1)
        path_row.addWidget(choose_btn)
        layout.addLayout(path_row)
        product_list = QListWidget()
        product_list.setMinimumHeight(100)
        layout.addWidget(QLabel("สินค้าที่มีข้อมูลอัปเดตเข้ามา"))
        layout.addWidget(product_list)
        status = QTextEdit(); status.setReadOnly(True); layout.addWidget(status, 1)
        progress_label = QLabel("สถานะ: ยังไม่ได้เริ่ม")
        progress = QProgressBar(); progress.setRange(0, 100); progress.setValue(0)
        layout.addWidget(progress_label); layout.addWidget(progress)
        version_list = QListWidget(); layout.addWidget(QLabel("เวอร์ชันโมเดลที่มี")); layout.addWidget(version_list)
        buttons = QHBoxLayout()
        sync_btn = QPushButton("ดึงข้อมูลจากคลังสินค้า")
        crop_btn = QPushButton("ครอปภาพ"); crop_btn.setEnabled(False)
        train_btn = QPushButton("เริ่มเทรน"); train_btn.setEnabled(False)
        save_btn = QPushButton("บันทึกและเริ่มใช้งาน"); save_btn.setEnabled(False)
        close_btn = QPushButton("ปิด")
        for btn in (sync_btn, crop_btn, train_btn, save_btn, close_btn): buttons.addWidget(btn)
        layout.addLayout(buttons)
        process = QProcess(dialog); process.setProcessChannelMode(QProcess.MergedChannels)
        phase = {'name': '', 'ok': False}
        def append_output():
            text = bytes(process.readAllStandardOutput()).decode('utf-8', errors='replace')
            if text:
                status.append(text.rstrip())
                for match in re.finditer(r'\[PROGRESS\]\s+(\d+)\/(\d+)', text):
                    current, total = int(match.group(1)), int(match.group(2))
                    if total:
                        progress.setValue(min(100, int(current * 100 / total)))
                        progress_label.setText(f'สถานะ: {current}/{total}')
                for line in text.splitlines():
                    if line.startswith('[PRODUCT]'):
                        product_list.addItem(line.replace('[PRODUCT]', '').strip())
        def finished(code, _status):
            append_output(); progress.setValue(100 if code == 0 else progress.value())
            progress_label.setText('สถานะ: เสร็จสิ้น ✅' if code == 0 else f'สถานะ: ล้มเหลว (code={code})')
            sync_btn.setEnabled(True); crop_btn.setEnabled(code == 0 and phase['name'] == 'sync')
            train_btn.setEnabled(code == 0 and phase['name'] == 'crop')
            if code == 0 and phase['name'] == 'train':
                refresh_versions()
        def refresh_versions():
            version_list.clear()
            save_btn.setEnabled(False)
            runs = Path(path_edit.text().strip()) / 'tranmodel' / 'runs'
            for weight in sorted(runs.rglob('weights/best.pt')):
                version_list.addItem(str(weight))
        def on_version_selected():
            # เปิดปุ่ม "บันทึกและเริ่มใช้งาน" ตามว่ามีการเลือกเวอร์ชันใน
            # ลิสต์อยู่หรือไม่ ไม่ใช่ตามว่าเพิ่งเทรนเสร็จในรอบนี้หรือยัง
            # (เดิมปุ่มจะเปิดเฉพาะตอนเทรนเสร็จในหน้าต่างเดียวกันเท่านั้น
            # ทำให้เลือกเวอร์ชันเก่าที่มีอยู่แล้ว หรือเปิดหน้าต่างใหม่มา
            # แล้วกดบันทึกไม่ได้เลย)
            save_btn.setEnabled(version_list.currentItem() is not None)
        version_list.itemSelectionChanged.connect(on_version_selected)
        def start(script, args, name):
            if process.state() != QProcess.NotRunning: return
            phase['name'] = name; phase['ok'] = False; progress.setValue(0)
            sync_btn.setEnabled(False); crop_btn.setEnabled(False); train_btn.setEnabled(False)
            status.append(f'เริ่ม {name}...')
            process.start(sys.executable, [str(Path(__file__).with_name(script)), *args])
        def choose_folder():
            selected = QFileDialog.getExistingDirectory(dialog, 'เลือกโฟลเดอร์ Model2', path_edit.text())
            if selected: path_edit.setText(selected)
        def sync():
            product_list.clear()
            # --sync-only: ให้ Update_Model2.py ดึงรูปใหม่จาก SQL อย่างเดียว
            # ไม่ครอป/สร้าง dataset/train ต่อในตัว เพราะขั้นตอนครอปและเทรน
            # แยกเป็นปุ่มของตัวเองที่เรียก Crop_Model2.py / Train_Model2.py
            start('Update_Model2.py', ['--output-dir', path_edit.text().strip(), '--sync-only'], 'sync')
        def crop(): start('Crop_Model2.py', ['--model-dir', path_edit.text().strip()], 'crop')
        def train(): start('Train_Model2.py', ['--model-dir', path_edit.text().strip()], 'train')
        def save():
            item = version_list.currentItem()
            if not item: status.append('กรุณาเลือกเวอร์ชันโมเดลก่อน'); return
            selected = Path(item.text()); active = Path(path_edit.text().strip()) / 'models' / 'Model2.pt'
            active.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(selected, active)
            (active.parent / 'active_version.txt').write_text(str(selected), encoding='utf-8')
            status.append(f'บันทึกโมเดลที่ใช้งาน: {active} ✅')
            # โหลด Model 2 ใหม่ทันที ไม่ต้องปิดโปรแกรมแล้วเปิดใหม่ถึงจะใช้
            # เวอร์ชันล่าสุดที่เพิ่งบันทึกได้
            self.model2_classifier.reload()
        choose_btn.clicked.connect(choose_folder); sync_btn.clicked.connect(sync); crop_btn.clicked.connect(crop)
        train_btn.clicked.connect(train); save_btn.clicked.connect(save); close_btn.clicked.connect(dialog.close)
        process.readyReadStandardOutput.connect(append_output)
        process.finished.connect(finished)
        refresh_versions(); dialog.exec()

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