"""
โมดูลกลางสำหรับอ่าน/เขียนข้อมูลสินค้าใน MySQL (warehouse.products + product_images)
ใช้ร่วมกันโดย app.py (โหลดข้อมูลตอนเปิดแอป) และ home.py (เพิ่ม/แก้ไข/ลบ)
"""

import pandas as pd
from mysql.connector import Error
from connect_db import get_connection

PRODUCT_COLUMNS = [
    "รหัสสินค้า", "รูปภาพ", "ชื่อสินค้า",
    "จำนวนในคลัง", "จำนวนวางขายหน้าร้าน", "ขายออกไปแล้ว", "ราคาขาย",
]

PLACEHOLDER_IMAGE = "https://via.placeholder.com/80x80.png?text=No+Image"


def _empty_products_df() -> pd.DataFrame:
    return pd.DataFrame(columns=PRODUCT_COLUMNS)


def load_products_from_db() -> pd.DataFrame:
    """
    ดึงสินค้าทั้งหมดจาก warehouse.products
    พร้อมคำนวณ "ขายออกไปแล้ว" จาก SUM(sale_items.quantity) ต่อสินค้า
    """
    conn = get_connection()
    if conn is None:
        return _empty_products_df()

    rows = []
    try:
        query = """
            SELECT
                p.product_id,
                p.product_name,
                p.price,
                p.stock_quantity,
                p.display_quantity,
                p.image_path,
                COALESCE(SUM(si.quantity), 0) AS sold_qty
            FROM products p
            LEFT JOIN sale_items si ON si.product_id = p.product_id
            GROUP BY
                p.product_id, p.product_name, p.price,
                p.stock_quantity, p.display_quantity, p.image_path
        """
        cursor = conn.cursor(dictionary=True)
        cursor.execute(query)
        rows = cursor.fetchall()
        cursor.close()
    except Error as e:
        print(f"[load_products_from_db] {e}")
    finally:
        conn.close()

    if not rows:
        return _empty_products_df()

    raw = pd.DataFrame(rows)

    return pd.DataFrame({
        "รหัสสินค้า": raw["product_id"].astype(str),
        "รูปภาพ": raw["image_path"].apply(lambda v: v if v is not None else PLACEHOLDER_IMAGE),
        "ชื่อสินค้า": raw["product_name"],
        "จำนวนในคลัง": raw["stock_quantity"].astype(int),
        "จำนวนวางขายหน้าร้าน": raw["display_quantity"].fillna(0).astype(int),
        "ขายออกไปแล้ว": raw["sold_qty"].astype(int),
        "ราคาขาย": raw["price"].astype(float),
    })


def fetch_gallery_images(product_id: str) -> list[bytes]:
    """คืนลิสต์รูปภาพ (bytes) ทั้งหมดของสินค้าชิ้นนี้ เรียงตาม sort_order"""
    conn = get_connection()
    if conn is None:
        return []

    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT image_data FROM product_images "
            "WHERE product_id = %s ORDER BY sort_order, image_id",
            (product_id,),
        )
        result = [r[0] for r in cursor.fetchall()]
        cursor.close()
        return result
    except Error as e:
        print(f"[fetch_gallery_images] {e}")
        return []
    finally:
        conn.close()


def insert_product_db(
    code: str, name: str, price: float, stock: int, display_qty: int,
    main_image: bytes | None, gallery_images: list[bytes],
):
    """เพิ่มสินค้าใหม่ + รูปภาพทั้งหมดลง DB คืนค่า (success: bool, error_message: str | None)"""
    conn = get_connection()
    if conn is None:
        return False, "เชื่อมต่อฐานข้อมูลไม่สำเร็จ"

    try:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO products "
            "(product_id, product_name, price, stock_quantity, display_quantity, image_path) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (code, name, price, stock, display_qty, main_image),
        )
        for idx, img in enumerate(gallery_images):
            cursor.execute(
                "INSERT INTO product_images (product_id, image_data, sort_order) "
                "VALUES (%s, %s, %s)",
                (code, img, idx),
            )
        conn.commit()
        cursor.close()
        return True, None
    except Error as e:
        conn.rollback()
        return False, str(e)
    finally:
        conn.close()


def update_product_db(
    code: str, new_code: str, name: str, price: float, stock: int, display_qty: int,
    main_image: bytes | None, new_gallery_images: list[bytes],
):
    """
    แก้ไขข้อมูลสินค้า + เพิ่มรูปภาพใหม่ (ถ้ามี) ลง product_images
    main_image = None หมายถึง "ไม่เปลี่ยนรูปหลัก"
    คืนค่า (success: bool, error_message: str | None)
    """
    conn = get_connection()
    if conn is None:
        return False, "เชื่อมต่อฐานข้อมูลไม่สำเร็จ"

    try:
        cursor = conn.cursor()

        if main_image is not None:
            cursor.execute(
                "UPDATE products SET product_id=%s, product_name=%s, price=%s, "
                "stock_quantity=%s, display_quantity=%s, image_path=%s "
                "WHERE product_id=%s",
                (new_code, name, price, stock, display_qty, main_image, code),
            )
        else:
            cursor.execute(
                "UPDATE products SET product_id=%s, product_name=%s, price=%s, "
                "stock_quantity=%s, display_quantity=%s "
                "WHERE product_id=%s",
                (new_code, name, price, stock, display_qty, code),
            )

        for img in new_gallery_images:
            cursor.execute(
                "INSERT INTO product_images (product_id, image_data, sort_order) "
                "SELECT %s, %s, COALESCE(MAX(sort_order), -1) + 1 "
                "FROM product_images WHERE product_id = %s",
                (new_code, img, new_code),
            )

        conn.commit()
        cursor.close()
        return True, None
    except Error as e:
        conn.rollback()
        return False, str(e)
    finally:
        conn.close()


def delete_product_db(code: str):
    """ลบสินค้า (รูปภาพใน product_images ถูกลบตามอัตโนมัติจาก ON DELETE CASCADE)"""
    conn = get_connection()
    if conn is None:
        return False, "เชื่อมต่อฐานข้อมูลไม่สำเร็จ"

    try:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM products WHERE product_id = %s", (code,))
        conn.commit()
        cursor.close()
        return True, None
    except Error as e:
        conn.rollback()
        return False, str(e)
    finally:
        conn.close()