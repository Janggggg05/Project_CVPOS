# -*- coding: utf-8 -*-
"""
POS_Sales.py
============
จัดการ "ตะกร้าสินค้า" ของหน้า POS: ใช้ Model 2 (โมเดลที่เลือกไว้จากหน้า
ตั้งค่า -> models/Model2.pt) จำแนกว่าของที่ถ่ายมาคือสินค้ารหัสอะไร แล้ว
ไปค้นใน SQL เอาชื่อ/ราคา/รูปภาพหลัก (ใช้โชว์หน้าร้าน) มาแสดงเป็นตาราง

ลำดับการทำงานเมื่อกดปุ่ม "กดยืนยันเพื่อถ่ายภาพสินค้า":

1) Camera.capture_image() คืนภาพต้นฉบับล่าสุด + Camera.last_objects คือ
   ผลตรวจจับของ Model 1 (OBB) ในเฟรมนั้น (ดู POS_Camera.py)
2) สำหรับแต่ละ Object ที่ Model 1 เจอ: ครอปด้วยวิธีเดียวกับที่ใช้ตอนเตรียม
   ข้อมูลเทรน Model 2 (Crop_Model2.crop_one -> axis-aligned boundingRect
   จาก polygon ของ OBB) เพื่อให้ภาพที่ป้อนเข้า Model 2 มีลักษณะตรงกับ
   ข้อมูลที่มันเรียนรู้มา
3) ส่งภาพที่ครอปแล้วให้ Model2Classifier.classify() จำแนกว่าเป็นสินค้า
   รหัสอะไร (ชื่อ class ของ Model 2 = รหัสสินค้า เพราะตอนเทรน
   Update_Model2.write_data_yaml() ใช้ชื่อโฟลเดอร์สินค้าเป็นชื่อ class
   ตรง ๆ) ถ้า confidence ต่ำกว่าเกณฑ์ ถือว่าไม่รู้จัก ข้ามไป
4) เอารหัสสินค้าไปค้นในตาราง products (fetch_product_for_cart) ได้ชื่อ,
   ราคา, จำนวนในคลัง และรูปภาพหลัก (products.image_path เก็บเป็น BLOB)
5) เพิ่ม/เพิ่มจำนวนแถวในตะกร้า (SalesCartWidget) พร้อมรูปภาพย่อ + ช่อง
   จำนวนที่แก้ไขเองได้ (สแกนซ้ำสินค้าเดิม = จำนวน +1 อัตโนมัติ)

ใช้งานจาก POS_CreateUI.py:

    from POS_Sales import Model2Classifier, SalesCartWidget

    self.model2_classifier = Model2Classifier()
    self.cart_table = SalesCartWidget(self.model2_classifier)
    self.cart_table.cartChanged.connect(self.on_cart_changed)

    self.pushButton.clicked.connect(self.on_confirm_capture)   # ถ่ายภาพ
    self.pushButton_4.clicked.connect(
        self.cart_table.remove_selected_rows
    )                                                          # ลบรายการ

    def on_confirm_capture(self):
        frame = self.camera_system.capture_image()
        if frame is None:
            return
        self.cart_table.add_from_capture(
            frame, self.camera_system.last_objects
        )
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

from PySide6.QtCore import QLocale, Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QLabel,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
)

from crop_utils import MODEL1_MIN_CONF, crop_one, filter_overlapping


# ทำให้ import Warehouse.connect_db ได้เมื่อรันจากโฟลเดอร์ POS
# (เหมือนกับที่ Update_Model2.py ทำไว้ เพราะทั้งคู่อยู่ในโฟลเดอร์ POS/
# ที่เป็นโฟลเดอร์ย่อยขั้นเดียวใต้ root โปรเจกต์)
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

try:
    from Warehouse.connect_db import get_connection
except ImportError as error:
    raise ImportError(
        f"Import Warehouse.connect_db ไม่สำเร็จ (PROJECT_ROOT={PROJECT_ROOT}) "
        f"ตรวจสอบว่า POS_Sales.py อยู่ในโฟลเดอร์ POS/ ข้าง Warehouse/: {error}"
    ) from error


# =========================================================
# CONFIG
# =========================================================

BASE_DIR = Path(__file__).resolve().parent

# path เดียวกับที่ POS_CreateUI.py เขียนโมเดลที่ "บันทึกและเริ่มใช้งาน" ไว้
MODEL2_PATH = BASE_DIR / "models" / "Model2.pt"

# Model 2 confidence: ถ้าต่ำกว่านี้ถือว่าจำแนกไม่ออก ไม่เพิ่มเข้าตะกร้า
# (กันของที่ไม่ใช่สินค้าจริง เช่น เมาส์/สิ่งของอื่นที่ Model 1 เผลอตรวจจับ)
MODEL2_MIN_CONF = 0.6

# MODEL1_MIN_CONF และเกณฑ์ตัดกล่องซ้อน (NMS) อยู่ใน crop_utils.py
# ใช้ค่าเดียวกับตอนเตรียมข้อมูลเทรน

PLACEHOLDER_TEXT = "ไม่มีรูป"


# =========================================================
# Model 2 : จำแนกรหัสสินค้าจากภาพที่ครอปแล้ว
# =========================================================

class Model2Classifier:
    """
    โหลด Model 2 (models/Model2.pt) แบบ lazy (โหลดตอนใช้งานครั้งแรก
    ไม่ใช่ตอน import) เพราะไฟล์นี้อาจยังไม่มีถ้ายังไม่เคยเทรน/เลือกใช้งาน
    จากหน้าตั้งค่า -- ในกรณีนั้น classify() จะคืน (None, 0.0) แทนที่จะ
    error ทำให้ UI ยังใช้กล้อง/Model 1 ต่อได้ตามปกติ เพียงแต่จำแนกสินค้า
    ไม่ได้จนกว่าจะไปเทรน/เลือกโมเดลในหน้าตั้งค่าก่อน
    """

    def __init__(self, model_path: Path = MODEL2_PATH):
        self.model_path = Path(model_path)
        self._model = None
        self._load_error: str | None = None

    @property
    def is_ready(self) -> bool:
        return self.model_path.exists()

    def _ensure_loaded(self):
        if self._model is not None or self._load_error is not None:
            return

        if not self.model_path.exists():
            self._load_error = (
                f"ยังไม่พบโมเดลที่ใช้งาน: {self.model_path} "
                "กรุณาไปที่หน้าตั้งค่า (⚙) เพื่อเทรน/เลือกเวอร์ชันโมเดลก่อน"
            )
            return

        try:
            # import ในนี้เพื่อไม่ให้ ultralytics โหลดช้าตอน import โมดูลนี้
            # ถ้ายังไม่ถูกใช้งานจริง (เช่นตอนหน้าจอยังไม่มีโมเดล)
            from ultralytics import YOLO

            self._model = YOLO(str(self.model_path))
        except Exception as error:  # noqa: BLE001
            self._load_error = f"โหลด Model 2 ไม่สำเร็จ: {error}"

    def reload(self):
        """เรียกใหม่หลังจากในหน้าตั้งค่ากด 'บันทึกและเริ่มใช้งาน'
        เปลี่ยนไฟล์ models/Model2.pt เป็นเวอร์ชันใหม่"""
        self._model = None
        self._load_error = None

    def classify(self, crop_bgr: np.ndarray) -> tuple[str | None, float]:
        """
        จำแนกภาพที่ครอปแล้ว (BGR, numpy array จาก OpenCV) ว่าเป็นสินค้า
        รหัสอะไร

        คืนค่า (product_id, confidence) หรือ (None, 0.0) ถ้าจำแนกไม่ออก
        / โมเดลยังไม่พร้อมใช้งาน / confidence ต่ำกว่า MODEL2_MIN_CONF
        """
        self._ensure_loaded()

        if self._model is None or crop_bgr is None or crop_bgr.size == 0:
            return None, 0.0

        results = self._model.predict(
            source=crop_bgr,
            verbose=False,
        )

        if not results:
            return None, 0.0

        result = results[0]
        boxes = getattr(result, "boxes", None)

        if boxes is None or len(boxes) == 0:
            return None, 0.0

        confidences = boxes.conf.cpu().numpy()
        best_index = int(np.argmax(confidences))
        best_confidence = float(confidences[best_index])

        if best_confidence < MODEL2_MIN_CONF:
            return None, best_confidence

        class_id = int(boxes.cls[best_index])
        # class name ของ Model 2 = รหัสสินค้า (ดูคำอธิบายหัวไฟล์)
        product_id = str(self._model.names[class_id])

        return product_id, best_confidence


# =========================================================
# SQL: ดึงข้อมูลสินค้าสำหรับแสดงในตะกร้า
# =========================================================

def fetch_product_for_cart(product_id: str) -> dict | None:
    """
    ค้นสินค้าจากตาราง products ด้วยรหัสสินค้า คืนข้อมูลที่ใช้แสดงในตะกร้า:
    ชื่อ, ราคาหลังหักโปรโมชั่น, ราคาเต็ม, จำนวนในคลัง, รูปภาพหลัก (BLOB
    เดียวกับที่หน้าเว็บ Warehouse ใช้โชว์หน้าร้าน -- ดู products.py: image_path)

    โปรโมชั่นตั้งจากหน้า "หน้าร้าน" บนเว็บ (storefront_products) เดิมหน้า
    POS ไม่ได้อ่านค่านี้เลย ตั้งส่วนลดไว้แค่ไหนลูกค้าก็จ่ายราคาเต็ม

    คืนค่า None ถ้าไม่พบสินค้ารหัสนี้ในระบบ หรือเชื่อมต่อ DB ไม่สำเร็จ
    """
    conn = get_connection()
    if conn is None:
        return None

    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT
                p.product_id,
                p.product_name,
                p.price,
                p.stock_quantity,
                p.image_path,
                COALESCE(sp.promotion_type, 'none') AS promotion_type,
                COALESCE(sp.promotion_value, 0) AS promotion_value,
                COALESCE(sp.promotion_active, 0) AS promotion_active
            FROM products p
            LEFT JOIN storefront_products sp
                ON sp.product_id = p.product_id
            WHERE p.product_id = %s
            """,
            (product_id,),
        )
        row = cursor.fetchone()
        cursor.close()

        if row is None:
            return None

        full_price = float(row["price"] or 0)

        return {
            "product_id": str(row["product_id"]),
            "product_name": row["product_name"] or "",
            "price": apply_promotion(
                full_price,
                row["promotion_type"],
                float(row["promotion_value"] or 0),
                bool(row["promotion_active"]),
            ),
            "full_price": full_price,
            "stock_quantity": int(row["stock_quantity"] or 0),
            "main_image": row["image_path"],  # bytes หรือ None
        }

    except Exception as error:  # noqa: BLE001
        print(f"[fetch_product_for_cart] {error}")
        return None

    finally:
        conn.close()


def apply_promotion(
    price: float,
    promotion_type: str,
    promotion_value: float,
    promotion_active: bool,
) -> float:
    """ราคาหลังหักโปรโมชั่น สูตรเดียวกับหน้า "หน้าร้าน" บนเว็บ (store.py)"""
    if not promotion_active:
        return price

    kind = str(promotion_type or "none").lower()

    if kind == "percent":
        price = price * (1 - min(max(promotion_value, 0.0), 100.0) / 100)
    elif kind == "amount":
        price = price - max(promotion_value, 0.0)

    return round(max(price, 0.0), 2)


def check_storefront_stock(cart_items: list[dict]) -> str | None:
    """เช็กว่าหน้าร้านมีของพอขายทุกรายการ ก่อนเริ่มรับเงิน คืนข้อความ error
    ถ้าไม่พอ หรือ None ถ้าพร้อมขาย

    เดิมเช็กสต๊อกตอนบันทึกการขาย ซึ่งเกิดหลังลูกค้าจ่ายเงินไปแล้ว ถ้าของ
    ไม่พอ เงินถูกรับไปแต่การขายไม่ถูกบันทึก"""
    if not cart_items:
        return "ตะกร้าว่าง ไม่มีรายการให้ชำระ"

    conn = get_connection()
    if conn is None:
        return "เชื่อมต่อฐานข้อมูลไม่สำเร็จ"

    try:
        cursor = conn.cursor()
        problems = []

        for item in cart_items:
            cursor.execute(
                """
                SELECT display_quantity
                FROM storefront_products
                WHERE product_id = %s
                """,
                (item["product_id"],),
            )
            row = cursor.fetchone()
            available = int(row[0]) if row else 0

            if available < int(item["quantity"]):
                problems.append(
                    f"{item['product_id']}: หน้าร้านมี {available} ชิ้น "
                    f"แต่ในตะกร้ามี {item['quantity']} ชิ้น"
                )

        cursor.close()
        return "\n".join(problems) or None

    except Exception as error:  # noqa: BLE001
        return f"ตรวจสอบสต๊อกไม่สำเร็จ: {error}"

    finally:
        conn.close()


# =========================================================
# SQL: บันทึกการขายจริง (sales / sale_items) + ตัดสต๊อกหน้าร้าน
# =========================================================

def _ensure_sales_tables(conn) -> None:
    """สร้างตาราง sales / sale_items ถ้ายังไม่มี (เผื่อยังไม่เคยสร้างไว้
    ใน MySQL) และเพิ่มคอลัมน์ payment_method ให้ sales ถ้ายังไม่มี
    (รูปแบบเดียวกับ products._ensure_storefront_table)"""
    cursor = conn.cursor()

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS sales (
            sale_id INT AUTO_INCREMENT PRIMARY KEY,
            sale_date DATETIME NOT NULL,
            total_amount DECIMAL(10,2) NOT NULL DEFAULT 0
        )
        """
    )

    # หมายเหตุ: ตั้งใจไม่ใส่ FOREIGN KEY (sale_id) REFERENCES sales(sale_id)
    # เพราะถ้าตาราง sales มีอยู่ก่อนแล้วโดยที่ชนิดคอลัมน์ sale_id ไม่ตรงกับ
    # ที่นิยามไว้ที่นี่ทุกประการ (เช่น BIGINT/UNSIGNED ต่างกัน) MySQL จะ
    # ปฏิเสธการสร้างตาราง (errno 3780) ทันที ความสัมพันธ์ sale_id ระหว่าง
    # สองตารางนี้จัดการฝั่งแอปพลิเคชันอยู่แล้ว (ใส่ sale_id เดียวกันเสมอ
    # ตอน insert) จึงไม่จำเป็นต้องพึ่ง FK constraint ของ DB
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS sale_items (
            sale_item_id INT AUTO_INCREMENT PRIMARY KEY,
            sale_id INT NOT NULL,
            product_id VARCHAR(50) NOT NULL,
            quantity INT NOT NULL,
            subtotal DECIMAL(10,2) NOT NULL DEFAULT 0
        )
        """
    )

    cursor.execute(
        """
        SELECT COLUMN_NAME
        FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_SCHEMA = DATABASE()
          AND TABLE_NAME = 'sales'
        """
    )
    existing_columns = {row[0] for row in cursor.fetchall()}

    if "payment_method" not in existing_columns:
        cursor.execute(
            """
            ALTER TABLE sales
            ADD COLUMN payment_method VARCHAR(20) NOT NULL DEFAULT 'CASH'
            """
        )

    cursor.close()


def save_sale_to_db(
    cart_items: list[dict],
    total_amount: float,
    payment_method: str = "CASH",
) -> tuple[int | None, str | None]:
    """บันทึกการขายจริงลง SQL: เพิ่ม 1 แถวใน sales แล้วเพิ่มรายการสินค้า
    ทั้งหมดใน sale_items ต่อ พร้อมตัดจำนวนสินค้าที่วางขายหน้าร้าน
    (storefront_products.display_quantity) ตามจำนวนที่ขายจริง

    ทำทั้งหมดเป็น transaction เดียว: ถ้าสินค้ารายการไหนเหลือหน้าร้าน
    ไม่พอ จะ rollback ทุกอย่างและคืน error โดยไม่บันทึกอะไรเลย

    cart_items: ผลจาก SalesCartWidget.cart_items() แต่ละแถวต้องมีอย่างน้อย
    {"product_id": str, "quantity": int, "subtotal": float}

    คืนค่า (sale_id, None) ถ้าสำเร็จ หรือ (None, ข้อความ error) ถ้าไม่สำเร็จ
    """
    if not cart_items:
        return None, "ตะกร้าว่าง ไม่มีรายการให้บันทึก"

    conn = get_connection()
    if conn is None:
        return None, "เชื่อมต่อฐานข้อมูลไม่สำเร็จ"

    try:
        _ensure_sales_tables(conn)

        cursor = conn.cursor()

        cursor.execute(
            """
            INSERT INTO sales (sale_date, total_amount, payment_method)
            VALUES (NOW(), %s, %s)
            """,
            (total_amount, payment_method),
        )
        sale_id = cursor.lastrowid

        for item in cart_items:
            product_id = item["product_id"]
            quantity = int(item["quantity"])
            subtotal = float(item.get("subtotal", 0.0))

            # ล็อกแถวหน้าร้านของสินค้านี้ก่อนตัดจำนวน กัน race condition
            # ถ้ามีการขายพร้อมกันหลายเครื่อง/หลายแคชเชียร์
            cursor.execute(
                """
                SELECT display_quantity
                FROM storefront_products
                WHERE product_id = %s
                FOR UPDATE
                """,
                (product_id,),
            )
            row = cursor.fetchone()
            current_display = int(row[0]) if row else 0

            if current_display < quantity:
                raise ValueError(
                    f"สินค้า {product_id} เหลือหน้าร้านไม่พอ "
                    f"(มี {current_display} ชิ้น แต่ขาย {quantity} ชิ้น)"
                )

            cursor.execute(
                """
                INSERT INTO sale_items (sale_id, product_id, quantity, subtotal)
                VALUES (%s, %s, %s, %s)
                """,
                (sale_id, product_id, quantity, subtotal),
            )

            cursor.execute(
                """
                UPDATE storefront_products
                SET display_quantity = display_quantity - %s
                WHERE product_id = %s
                """,
                (quantity, product_id),
            )

        conn.commit()
        cursor.close()
        return sale_id, None

    except Exception as error:  # noqa: BLE001
        conn.rollback()
        return None, str(error)

    finally:
        conn.close()


# =========================================================
# ตะกร้าสินค้า (ตาราง)
# =========================================================

COLUMN_IMAGE = 0
COLUMN_CODE = 1
COLUMN_NAME = 2
COLUMN_PRICE = 3
COLUMN_QTY = 4
COLUMN_SUBTOTAL = 5

COLUMN_HEADERS = [
    "รูปภาพ",
    "รหัสสินค้า",
    "ชื่อสินค้า",
    "ราคา/ชิ้น",
    "จำนวน",
    "ราคารวม",
]


class SalesCartWidget(QTableWidget):
    """
    ตารางตะกร้าสินค้า ใช้แทนที่ listWidget เดิมในหน้าแรกของ POS (ดูวิธี
    เสียบเข้า layout เดิมในหัวไฟล์) แต่ละแถว = สินค้า 1 รายการ มีช่อง
    จำนวน (QSpinBox) ที่แก้เองได้ และคำนวณราคารวมอัตโนมัติ

    ส่ง signal cartChanged ทุกครั้งที่ตะกร้าเปลี่ยน (เพิ่ม/ลบ/แก้จำนวน)
    ให้ฝั่ง MainWindow เอาไปอัปเดตหัวข้อ "รายการสินค้า (N)" หรือยอดรวม
    หน้าชำระเงินได้
    """

    cartChanged = Signal()

    def __init__(self, classifier: Model2Classifier, parent=None):
        super().__init__(0, len(COLUMN_HEADERS), parent)

        self.classifier = classifier

        # row index -> product_id (เก็บคู่กันไว้หาแถวซ้ำตอนสแกนซ้ำสินค้าเดิม)
        self._row_product_ids: list[str] = []
        # row index -> ราคาเต็มก่อนหักโปรโมชั่น (ใช้คำนวณยอดที่ลูกค้าประหยัด)
        self._row_full_prices: list[float] = []

        self.setHorizontalHeaderLabels(COLUMN_HEADERS)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.verticalHeader().setVisible(False)

        # ---------- ขนาดคอลัมน์ ----------
        # เฉพาะ "ชื่อสินค้า" ที่ยืด (Stretch) กินพื้นที่ที่เหลือ
        # คอลัมน์อื่นตั้งความกว้างตายตัวเอง เพราะ ResizeToContents ทำให้
        # ช่องราคา/จำนวน/ราคารวมแคบเกินไปจนตัวเลขและปุ่ม spin box ถูกตัด
        header = self.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Fixed)
        header.setSectionResizeMode(
            COLUMN_NAME, QHeaderView.Stretch
        )

        self.setColumnWidth(COLUMN_IMAGE, 70)
        self.setColumnWidth(COLUMN_CODE, 110)
        self.setColumnWidth(COLUMN_PRICE, 90)
        self.setColumnWidth(COLUMN_QTY, 110)
        self.setColumnWidth(COLUMN_SUBTOTAL, 100)

    # -----------------------------------------------------
    # เพิ่มสินค้าเข้าตะกร้าจากภาพที่ถ่ายมา
    # -----------------------------------------------------

    def add_from_capture(self, frame_bgr: np.ndarray, objects: list[dict]) -> int:
        """
        รับภาพต้นฉบับ (Camera.capture_image()) + รายการ Object ที่ Model 1
        ตรวจพบ (Camera.last_objects) กรอง Object ที่ตำแหน่งซ้อนทับกันมาก
        ออกก่อน (กันนับของชิ้นเดียวกันซ้ำ ดู crop_utils.NMS_IOU_THRESHOLD) แล้วครอป
        แต่ละ Object ที่เหลือส่งให้ Model 2 จำแนก จากนั้นเพิ่ม/เพิ่มจำนวน
        ในตะกร้าเฉพาะรายการที่จำแนกได้ชัดเจนและค้นเจอในฐานข้อมูล

        คืนค่าจำนวนรายการที่ถูกเพิ่ม/อัปเดตสำเร็จ
        """
        if frame_bgr is None or not objects:
            return 0

        candidates = [
            obj for obj in objects
            if obj.get("confidence", 0.0) >= MODEL1_MIN_CONF
            and obj.get("polygon") and len(obj["polygon"]) == 4
        ]

        keep = filter_overlapping(
            [obj["polygon"] for obj in candidates],
            [obj.get("confidence", 0.0) for obj in candidates],
        )
        kept = [candidates[i] for i in keep]

        added = 0

        for obj in kept:
            crop = self._crop_object(frame_bgr, obj["polygon"])
            if crop is None or crop.size == 0:
                continue

            product_id, model2_conf = self.classifier.classify(crop)
            if product_id is None:
                continue

            product = fetch_product_for_cart(product_id)
            if product is None:
                print(
                    f"[POS_Sales] Model 2 จำแนกได้รหัส '{product_id}' "
                    f"(conf={model2_conf:.2f}) แต่ไม่พบสินค้านี้ในฐานข้อมูล"
                )
                continue

            self.add_product(product)
            added += 1

        return added

    @staticmethod
    def _crop_object(
        frame_bgr: np.ndarray,
        polygon: list[tuple[int, int]],
    ) -> np.ndarray | None:
        """ครอปด้วยวิธีเดียวกับ Crop_Model2.crop_one() ที่ใช้ตอนเตรียม
        ข้อมูลเทรน (axis-aligned boundingRect จาก polygon ของ OBB) เพื่อ
        ให้ภาพที่ป้อนเข้า Model 2 ตอนใช้งานจริงมีลักษณะตรงกับตอนเทรน"""
        points = np.array(polygon, dtype=np.float32)
        return crop_one(frame_bgr, points)

    # -----------------------------------------------------
    # เพิ่ม/อัปเดตแถวในตะกร้า
    # -----------------------------------------------------

    def add_product(self, product: dict, qty: int = 1) -> None:
        """เพิ่มสินค้าเข้าตะกร้า ถ้ามีอยู่แล้วจะเพิ่มจำนวนแทนการสร้างแถวใหม่"""
        product_id = product["product_id"]

        if product_id in self._row_product_ids:
            row = self._row_product_ids.index(product_id)
            spin_box: QSpinBox = self.cellWidget(row, COLUMN_QTY)
            spin_box.setValue(spin_box.value() + qty)
            return

        row = self.rowCount()
        self.insertRow(row)
        self._row_product_ids.insert(row, product_id)
        self._row_full_prices.insert(
            row, float(product.get("full_price", product["price"]))
        )

        # ---------- รูปภาพหลัก ----------
        image_label = QLabel()
        image_label.setAlignment(Qt.AlignCenter)

        pixmap = QPixmap()
        if product.get("main_image"):
            pixmap.loadFromData(product["main_image"])

        if not pixmap.isNull():
            image_label.setPixmap(
                pixmap.scaled(
                    60, 60,
                    Qt.KeepAspectRatio,
                    Qt.SmoothTransformation,
                )
            )
        else:
            image_label.setText(PLACEHOLDER_TEXT)

        self.setCellWidget(row, COLUMN_IMAGE, image_label)
        self.setRowHeight(row, 64)

        # ---------- รหัสสินค้า / ชื่อสินค้า / ราคา ----------
        self.setItem(row, COLUMN_CODE, QTableWidgetItem(product_id))
        self.setItem(
            row, COLUMN_NAME, QTableWidgetItem(product["product_name"])
        )

        price_item = QTableWidgetItem(f"{product['price']:.2f}")
        price_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.setItem(row, COLUMN_PRICE, price_item)

        # ---------- จำนวน (แก้เองได้) ----------
        spin_box = QSpinBox()
        # เครื่อง Windows ที่ตั้ง locale เป็นไทยจะทำให้ QSpinBox แสดงเลข
        # เป็นเลขไทย (๐-๙) โดยอัตโนมัติ บังคับ locale เป็นอังกฤษเฉพาะ
        # ช่องนี้ให้แสดงเป็นเลขอารบิกเหมือนคอลัมน์ตัวเลขอื่น ๆ ในตาราง
        spin_box.setLocale(QLocale(QLocale.English, QLocale.UnitedStates))
        spin_box.setRange(1, 9999)
        spin_box.setValue(qty)
        # หาแถวจากตัว spin box ตอนค่าเปลี่ยน ไม่จำเลขแถวไว้ตอนสร้าง
        # เดิมจำเลขแถวไว้ พอลบแถวข้างบนออก แถวที่เหลือเลื่อนขึ้น แต่ spin box
        # ยังส่งเลขแถวเดิม ราคารวมเลยไปอัปเดตผิดแถว
        spin_box.valueChanged.connect(
            lambda _value, box=spin_box: self._on_quantity_changed_for(box)
        )
        self.setCellWidget(row, COLUMN_QTY, spin_box)

        # ---------- ราคารวม ----------
        self.setItem(row, COLUMN_SUBTOTAL, QTableWidgetItem(""))
        self._update_subtotal(row)

        self.cartChanged.emit()

    def _on_quantity_changed_for(self, spin_box: QSpinBox) -> None:
        for row in range(self.rowCount()):
            if self.cellWidget(row, COLUMN_QTY) is spin_box:
                self._update_subtotal(row)
                break
        self.cartChanged.emit()

    def _row_price(self, row: int) -> float:
        price_item = self.item(row, COLUMN_PRICE)
        if price_item is None:
            return 0.0
        try:
            return float(price_item.text())
        except ValueError:
            return 0.0

    def _row_quantity(self, row: int) -> int:
        spin_box: QSpinBox = self.cellWidget(row, COLUMN_QTY)
        return spin_box.value() if spin_box is not None else 0

    def _row_subtotal(self, row: int) -> float:
        """คำนวณราคารวมของแถวสดจาก ราคา/ชิ้น x จำนวน เสมอ (ไม่อ่านจาก
        ข้อความที่ cache ไว้ในตาราง) เพื่อไม่ให้ยอดรวม/ตะกร้าเพี้ยนถ้ามี
        จุดไหนลืมเรียก _update_subtotal หลังจำนวนเปลี่ยน"""
        return self._row_price(row) * self._row_quantity(row)

    def _update_subtotal(self, row: int) -> None:
        subtotal = self._row_subtotal(row)

        subtotal_item = self.item(row, COLUMN_SUBTOTAL)
        if subtotal_item is None:
            subtotal_item = QTableWidgetItem()
            subtotal_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.setItem(row, COLUMN_SUBTOTAL, subtotal_item)

        subtotal_item.setText(f"{subtotal:.2f}")

    # -----------------------------------------------------
    # ลบ / ล้างตะกร้า
    # -----------------------------------------------------

    def remove_selected_rows(self) -> None:
        rows = sorted(
            {index.row() for index in self.selectedIndexes()},
            reverse=True,
        )

        if not rows:
            return

        for row in rows:
            self.removeRow(row)
            del self._row_product_ids[row]
            del self._row_full_prices[row]

        self.cartChanged.emit()

    def clear_cart(self) -> None:
        self.setRowCount(0)
        self._row_product_ids.clear()
        self._row_full_prices.clear()
        self.cartChanged.emit()

    # -----------------------------------------------------
    # ยอดรวม
    # -----------------------------------------------------

    def total_items(self) -> int:
        total = 0
        for row in range(self.rowCount()):
            spin_box: QSpinBox = self.cellWidget(row, COLUMN_QTY)
            if spin_box is not None:
                total += spin_box.value()
        return total

    def total_amount(self) -> float:
        return sum(
            self._row_subtotal(row) for row in range(self.rowCount())
        )

    def total_savings(self) -> float:
        """ยอดที่ลูกค้าประหยัดจากโปรโมชั่น = (ราคาเต็ม - ราคาขาย) x จำนวน"""
        return sum(
            max(0.0, full - self._row_price(row)) * self._row_quantity(row)
            for row, full in enumerate(self._row_full_prices)
        )

    def cart_items(self) -> list[dict]:
        """คืนรายการในตะกร้าแบบ [{product_id, quantity, unit_price,
        subtotal}, ...] สำหรับส่งต่อให้ save_sale_to_db() บันทึกการขาย
        จริงลง SQL (subtotal คำนวณสดจาก ราคา/ชิ้น x จำนวน เสมอ)"""
        items = []
        for row, product_id in enumerate(self._row_product_ids):
            quantity = self._row_quantity(row)
            unit_price = self._row_price(row)

            items.append({
                "product_id": product_id,
                "quantity": quantity,
                "unit_price": unit_price,
                "subtotal": unit_price * quantity,
            })
        return items

    def summary_lines(self) -> list[str]:
        """คืนรายการข้อความสรุปตะกร้า สำหรับแสดงในหน้าตรวจสอบรายการ
        (listWidget_2) ก่อนชำระเงิน เช่น 'P001  น้ำดื่ม  x3  =  30.00 ฿'
        (คำนวณราคารวมสดจาก ราคา/ชิ้น x จำนวน เสมอ)"""
        lines = []
        for row, product_id in enumerate(self._row_product_ids):
            name_item = self.item(row, COLUMN_NAME)

            name = name_item.text() if name_item else product_id
            qty = self._row_quantity(row)
            subtotal = self._row_subtotal(row)

            lines.append(f"{product_id}  {name}  x{qty}  =  {subtotal:.2f} ฿")
        return lines


# =========================================================
# ตารางสรุปรายการสินค้า (หน้า "ตรวจสอบรายการสินค้า" ก่อนชำระเงิน)
# =========================================================

SUMMARY_COLUMN_IMAGE = 0
SUMMARY_COLUMN_CODE = 1
SUMMARY_COLUMN_NAME = 2
SUMMARY_COLUMN_QTY = 3
SUMMARY_COLUMN_SUBTOTAL = 4

SUMMARY_COLUMN_HEADERS = [
    "รูปภาพ",
    "รหัสสินค้า",
    "ชื่อสินค้า",
    "จำนวน",
    "ราคารวม",
]


class SalesSummaryWidget(QTableWidget):
    """ตารางสรุปรายการสินค้า สำหรับหน้า "ตรวจสอบรายการสินค้า" ก่อนชำระเงิน
    หน้าตาเหมือนตะกร้าสินค้า (SalesCartWidget) มีรูปภาพสินค้าด้วย แต่เป็น
    แบบอ่านอย่างเดียว (แก้ไข/ลบไม่ได้) ใช้แทนที่ listWidget_2 เดิม

    ใช้งาน: เรียก load_from_cart(cart_table) ทุกครั้งก่อนเข้าหน้านี้ (ตอน
    กด "ยืนยันการซื้อขาย") เพื่อก็อปรายการ + รูปภาพจากตะกร้าจริงมาแสดง
    โดยไม่ต้อง query รูปจาก SQL ซ้ำ
    """

    def __init__(self, parent=None):
        super().__init__(0, len(SUMMARY_COLUMN_HEADERS), parent)

        self.setHorizontalHeaderLabels(SUMMARY_COLUMN_HEADERS)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setSelectionMode(QAbstractItemView.NoSelection)
        self.verticalHeader().setVisible(False)

        header = self.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Fixed)
        header.setSectionResizeMode(
            SUMMARY_COLUMN_NAME, QHeaderView.Stretch
        )

        self.setColumnWidth(SUMMARY_COLUMN_IMAGE, 70)
        self.setColumnWidth(SUMMARY_COLUMN_CODE, 110)
        self.setColumnWidth(SUMMARY_COLUMN_QTY, 80)
        self.setColumnWidth(SUMMARY_COLUMN_SUBTOTAL, 100)

    def load_from_cart(self, cart_table: SalesCartWidget) -> None:
        """ล้างของเดิมแล้วก็อปทุกแถวจากตะกร้าสินค้าจริง (รูปภาพ/รหัส/ชื่อ/
        จำนวน/ราคารวม) มาแสดงแบบอ่านอย่างเดียว"""
        self.setRowCount(0)

        for row in range(cart_table.rowCount()):
            new_row = self.rowCount()
            self.insertRow(new_row)

            # ---------- รูปภาพ (ก็อป pixmap เดิมจากตะกร้า ไม่ query DB ซ้ำ) ----------
            image_label = QLabel()
            image_label.setAlignment(Qt.AlignCenter)

            source_widget = cart_table.cellWidget(row, COLUMN_IMAGE)
            pixmap = (
                source_widget.pixmap()
                if isinstance(source_widget, QLabel)
                else None
            )

            if pixmap is not None and not pixmap.isNull():
                image_label.setPixmap(pixmap)
            else:
                image_label.setText(PLACEHOLDER_TEXT)

            self.setCellWidget(new_row, SUMMARY_COLUMN_IMAGE, image_label)
            self.setRowHeight(new_row, 64)

            # ---------- รหัส / ชื่อ ----------
            code_item = cart_table.item(row, COLUMN_CODE)
            name_item = cart_table.item(row, COLUMN_NAME)

            self.setItem(
                new_row,
                SUMMARY_COLUMN_CODE,
                QTableWidgetItem(code_item.text() if code_item else ""),
            )
            self.setItem(
                new_row,
                SUMMARY_COLUMN_NAME,
                QTableWidgetItem(name_item.text() if name_item else ""),
            )

            # ---------- จำนวน / ราคารวม (คำนวณสดจากตะกร้าจริง) ----------
            qty_item = QTableWidgetItem(str(cart_table._row_quantity(row)))
            qty_item.setTextAlignment(Qt.AlignCenter)
            self.setItem(new_row, SUMMARY_COLUMN_QTY, qty_item)

            subtotal_item = QTableWidgetItem(
                f"{cart_table._row_subtotal(row):.2f}"
            )
            subtotal_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.setItem(new_row, SUMMARY_COLUMN_SUBTOTAL, subtotal_item)