from __future__ import annotations

import sys
from pathlib import Path

import cv2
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

from Crop_Model2 import crop_one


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


BASE_DIR = Path(__file__).resolve().parent

MODEL2_PATH = BASE_DIR / "models" / "Model2.pt"

MODEL1_MIN_CONF = 0.5

MODEL2_MIN_CONF = 0.6

NMS_IOU_THRESHOLD = 0.5

PLACEHOLDER_TEXT = "ไม่มีรูป"


class Model2Classifier:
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
            from ultralytics import YOLO

            self._model = YOLO(str(self.model_path))
        except Exception as error:
            self._load_error = f"โหลด Model 2 ไม่สำเร็จ: {error}"

    def reload(self):
        self._model = None
        self._load_error = None

    def classify(self, crop_bgr: np.ndarray) -> tuple[str | None, float]:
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
        product_id = str(self._model.names[class_id])

        return product_id, best_confidence


def fetch_product_for_cart(product_id: str) -> dict | None:
    conn = get_connection()
    if conn is None:
        return None

    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT
                product_id,
                product_name,
                price,
                stock_quantity,
                image_path
            FROM products
            WHERE product_id = %s
            """,
            (product_id,),
        )
        row = cursor.fetchone()
        cursor.close()

        if row is None:
            return None

        return {
            "product_id": str(row["product_id"]),
            "product_name": row["product_name"] or "",
            "price": float(row["price"] or 0),
            "stock_quantity": int(row["stock_quantity"] or 0),
            "main_image": row["image_path"],
        }

    except Exception as error:
        print(f"[fetch_product_for_cart] {error}")
        return None

    finally:
        conn.close()


def _ensure_sales_tables(conn) -> None:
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

    except Exception as error:
        conn.rollback()
        return None, str(error)

    finally:
        conn.close()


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
    cartChanged = Signal()

    def __init__(self, classifier: Model2Classifier, parent=None):
        super().__init__(0, len(COLUMN_HEADERS), parent)

        self.classifier = classifier

        self._row_product_ids: list[str] = []

        self.setHorizontalHeaderLabels(COLUMN_HEADERS)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.verticalHeader().setVisible(False)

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


    def add_from_capture(self, frame_bgr: np.ndarray, objects: list[dict]) -> int:
        if frame_bgr is None or not objects:
            return 0

        candidates = [
            obj for obj in objects
            if obj.get("confidence", 0.0) >= MODEL1_MIN_CONF
            and obj.get("polygon") and len(obj["polygon"]) == 4
        ]

        kept = self._filter_overlapping(candidates)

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

    @classmethod
    def _filter_overlapping(cls, objects: list[dict]) -> list[dict]:
        ordered = sorted(
            objects, key=lambda o: o.get("confidence", 0.0), reverse=True
        )

        kept: list[dict] = []
        kept_boxes: list[tuple[float, float, float, float]] = []

        for obj in ordered:
            box = cls._polygon_bbox(obj["polygon"])

            if any(
                cls._bbox_iou(box, kept_box) > NMS_IOU_THRESHOLD
                for kept_box in kept_boxes
            ):
                continue

            kept.append(obj)
            kept_boxes.append(box)

        return kept

    @staticmethod
    def _polygon_bbox(
        polygon: list[tuple[float, float]],
    ) -> tuple[float, float, float, float]:
        xs = [float(p[0]) for p in polygon]
        ys = [float(p[1]) for p in polygon]
        return (min(xs), min(ys), max(xs), max(ys))

    @staticmethod
    def _bbox_iou(
        box_a: tuple[float, float, float, float],
        box_b: tuple[float, float, float, float],
    ) -> float:
        ax1, ay1, ax2, ay2 = box_a
        bx1, by1, bx2, by2 = box_b

        inter_w = max(0.0, min(ax2, bx2) - max(ax1, bx1))
        inter_h = max(0.0, min(ay2, by2) - max(ay1, by1))
        inter_area = inter_w * inter_h

        if inter_area <= 0:
            return 0.0

        area_a = max(0.0, ax2 - ax1) * max(0.0, ay2 - ay1)
        area_b = max(0.0, bx2 - bx1) * max(0.0, by2 - by1)
        union = area_a + area_b - inter_area

        return inter_area / union if union > 0 else 0.0

    @staticmethod
    def _crop_object(
        frame_bgr: np.ndarray,
        polygon: list[tuple[int, int]],
    ) -> np.ndarray | None:
        points = np.array(polygon, dtype=np.float32)
        return crop_one(frame_bgr, points)


    def add_product(self, product: dict, qty: int = 1) -> None:
        product_id = product["product_id"]

        if product_id in self._row_product_ids:
            row = self._row_product_ids.index(product_id)
            spin_box: QSpinBox = self.cellWidget(row, COLUMN_QTY)
            spin_box.setValue(spin_box.value() + qty)
            return

        row = self.rowCount()
        self.insertRow(row)
        self._row_product_ids.insert(row, product_id)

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

        self.setItem(row, COLUMN_CODE, QTableWidgetItem(product_id))
        self.setItem(
            row, COLUMN_NAME, QTableWidgetItem(product["product_name"])
        )

        price_item = QTableWidgetItem(f"{product['price']:.2f}")
        price_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.setItem(row, COLUMN_PRICE, price_item)

        spin_box = QSpinBox()
        spin_box.setLocale(QLocale(QLocale.English, QLocale.UnitedStates))
        spin_box.setRange(1, 9999)
        spin_box.setValue(qty)
        spin_box.valueChanged.connect(
            lambda _value, row=row: self._on_quantity_changed(row)
        )
        self.setCellWidget(row, COLUMN_QTY, spin_box)

        self.setItem(row, COLUMN_SUBTOTAL, QTableWidgetItem(""))
        self._update_subtotal(row)

        self.cartChanged.emit()

    def _on_quantity_changed(self, row: int) -> None:
        self._update_subtotal(row)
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
        return self._row_price(row) * self._row_quantity(row)

    def _update_subtotal(self, row: int) -> None:
        subtotal = self._row_subtotal(row)

        subtotal_item = self.item(row, COLUMN_SUBTOTAL)
        if subtotal_item is None:
            subtotal_item = QTableWidgetItem()
            subtotal_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.setItem(row, COLUMN_SUBTOTAL, subtotal_item)

        subtotal_item.setText(f"{subtotal:.2f}")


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

        self.cartChanged.emit()

    def clear_cart(self) -> None:
        self.setRowCount(0)
        self._row_product_ids.clear()
        self.cartChanged.emit()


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

    def cart_items(self) -> list[dict]:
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
        lines = []
        for row, product_id in enumerate(self._row_product_ids):
            name_item = self.item(row, COLUMN_NAME)

            name = name_item.text() if name_item else product_id
            qty = self._row_quantity(row)
            subtotal = self._row_subtotal(row)

            lines.append(f"{product_id}  {name}  x{qty}  =  {subtotal:.2f} ฿")
        return lines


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
        self.setRowCount(0)

        for row in range(cart_table.rowCount()):
            new_row = self.rowCount()
            self.insertRow(new_row)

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

            qty_item = QTableWidgetItem(str(cart_table._row_quantity(row)))
            qty_item.setTextAlignment(Qt.AlignCenter)
            self.setItem(new_row, SUMMARY_COLUMN_QTY, qty_item)

            subtotal_item = QTableWidgetItem(
                f"{cart_table._row_subtotal(row):.2f}"
            )
            subtotal_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.setItem(new_row, SUMMARY_COLUMN_SUBTOTAL, subtotal_item)
