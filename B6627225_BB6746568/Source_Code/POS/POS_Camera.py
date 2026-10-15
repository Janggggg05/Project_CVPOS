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
        self.last_objects = []

    def start_camera(self):
        if self.cap is not None and self.cap.isOpened():
            return
        self.cap = cv2.VideoCapture(1)

        if not self.cap.isOpened():
            self.camera_label.setText("ไม่สามารถเปิดกล้องได้")
            return False

        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        self.is_capturing = False
        self.timer.start(100)

        return True

    def update_frame(self):
        if self.cap is None or not self.cap.isOpened():
            return

        ret, frame = self.cap.read()

        if not ret:
            return

        frame = cv2.flip(frame, 1)

        frame = cv2.flip(frame, 0)

        self.last_frame = frame.copy()

        try:
            annotated_frame, objects = detect_objects(
                frame,
                conf=0.5
            )

            self.last_objects = objects

            self.show_frame(annotated_frame)

        except Exception as e:
            print(f"Model 1 Error: {e}")
            self.show_frame(frame)

    def show_frame(self, frame):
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

        pixmap = pixmap.scaled(
            self.camera_label.size(),
            Qt.KeepAspectRatioByExpanding,
            Qt.SmoothTransformation
        )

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
        if self.last_frame is None:
            return None
        self.timer.stop()
        self.is_capturing = True

        try:
            annotated_frame, objects = detect_objects(
                self.last_frame,
                conf=0.5
            )

            self.last_objects = objects
            self.show_frame(annotated_frame)

        except Exception as e:
            print(f"Model 1 Error: {e}")

            self.show_frame(self.last_frame)

        return self.last_frame.copy()

    def retake(self):
        self.is_capturing = False

        self.timer.start(100)

    def stop_camera(self):
        self.timer.stop()

        if self.cap is not None:
            self.cap.release()
            self.cap = None

        self.camera_label.clear()
        self.camera_label.setText("ภาพจากกล้องเว็บแคม")
