import os

import cv2

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QImage, QPixmap

from POS_Model1 import detect_objects


class Camera:
    def __init__(self, camera_label):
        self.camera_label = camera_label

        self.cap = None
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_frame)

        self.last_frame = None
        self.is_capturing = False

        # เก็บผลการตรวจจับล่าสุด
        self.last_objects = []

    def start_camera(self):
        if self.cap is not None and self.cap.isOpened():
            return True

        # เลือกกล้องได้ด้วย environment variable POS_CAMERA_INDEX
        # (ค่าเริ่มต้น 1 = กล้อง USB ตัวที่สองของเครื่อง POS) ถ้าเปิดไม่ได้
        # จะลองกล้องตัวแรก (0) ให้ เครื่องที่มีกล้องตัวเดียวจะได้ไม่ขึ้นจอดำ
        preferred = int(os.getenv("POS_CAMERA_INDEX", "1"))

        for index in dict.fromkeys((preferred, 0)):
            self.cap = cv2.VideoCapture(index)
            if self.cap.isOpened():
                break
            self.cap.release()

        if not self.cap.isOpened():
            self.cap = None
            self.camera_label.setText("ไม่สามารถเปิดกล้องได้")
            return False

        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

        self.is_capturing = False

        # Model 1 ไม่จำเป็นต้องรัน 30 FPS
        # 100 ms = ประมาณ 10 FPS
        self.timer.start(100)

        return True

    def update_frame(self):
        if self.cap is None or not self.cap.isOpened():
            return

        ret, frame = self.cap.read()

        if not ret:
            return

        # กลับภาพซ้าย-ขวา
        frame = cv2.flip(frame, 1)

        # กลับภาพบน-ล่าง
        frame = cv2.flip(frame, 0)

        # เก็บภาพต้นฉบับล่าสุด
        self.last_frame = frame.copy()

        # ==================================================
        # Model 1 ตรวจจับ Object แบบ Real-time
        # ==================================================

        try:
            annotated_frame, objects = detect_objects(
                frame,
                conf=0.5
            )

            # เก็บผลล่าสุด
            self.last_objects = objects

            # แสดงภาพที่มี Bounding Box
            self.show_frame(annotated_frame)

        except Exception as e:
            print(f"Model 1 Error: {e}")

            # ถ้า Model มีปัญหา กล้องยังแสดงภาพได้
            self.show_frame(frame)

    def show_frame(self, frame):
        """แสดงภาพให้เต็มพื้นที่ QLabel"""

        frame_rgb = cv2.cvtColor(
            frame,
            cv2.COLOR_BGR2RGB
        )

        height, width, channel = frame_rgb.shape
        bytes_per_line = channel * width

        image = QImage(
            frame_rgb.data,
            width,
            height,
            bytes_per_line,
            QImage.Format_RGB888
        )

        pixmap = QPixmap.fromImage(image)

        # ขยายให้เต็มช่องกล้อง
        pixmap = pixmap.scaled(
            self.camera_label.size(),
            Qt.KeepAspectRatioByExpanding,
            Qt.SmoothTransformation
        )

        # ตัดส่วนที่เกินออกตรงกลาง
        x = (
            pixmap.width()
            - self.camera_label.width()
        ) // 2

        y = (
            pixmap.height()
            - self.camera_label.height()
        ) // 2

        pixmap = pixmap.copy(
            x,
            y,
            self.camera_label.width(),
            self.camera_label.height()
        )

        self.camera_label.setPixmap(pixmap)

    def capture_image(self):
        """หยุดภาพสดและค้างภาพล่าสุด"""

        if self.last_frame is None:
            return None

        # หยุดกล้อง
        self.timer.stop()
        self.is_capturing = True

        # ตรวจจับภาพสุดท้ายอีกครั้ง
        try:
            annotated_frame, objects = detect_objects(
                self.last_frame,
                conf=0.5
            )

            self.last_objects = objects

            print("ถ่ายภาพสินค้าเรียบร้อย")
            print(
                f"ตรวจพบ Object จำนวน {len(objects)} ชิ้น"
            )

            # แสดงภาพที่มี Bounding Box
            self.show_frame(annotated_frame)

        except Exception as e:
            print(f"Model 1 Error: {e}")

            self.show_frame(self.last_frame)

        # คืนภาพต้นฉบับ
        # สำหรับนำไปใช้กับ Model 2 ต่อ
        return self.last_frame.copy()

    def retake(self):
        """กลับไปแสดงภาพสด"""

        self.is_capturing = False

        if self.cap is None:
            self.start_camera()
        else:
            self.timer.start(100)

    def stop_camera(self):
        """ปิดกล้อง"""

        self.timer.stop()

        if self.cap is not None:
            self.cap.release()
            self.cap = None

        self.camera_label.clear()
        self.camera_label.setText("ภาพจากกล้องเว็บแคม")