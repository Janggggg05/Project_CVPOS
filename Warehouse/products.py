"""
โมดูลกลางสำหรับอ่าน/เขียนข้อมูลสินค้าใน MySQL

ตารางหลัก:
- warehouse.products
- warehouse.product_images
- warehouse.storefront_products

products = ข้อมูลสินค้าและจำนวนสินค้าในคลัง
storefront_products = รายการที่ถูกนำมาใช้งานหน้าร้าน + จำนวนวางขายหน้าร้าน

หมายเหตุ:
- จำนวนวางขายหน้าร้านจะไม่ถูกแก้จากหน้า "คลังสินค้า"
- หน้า "หน้าร้าน" เป็นผู้จัดการ display_quantity
"""

import streamlit as st
import pandas as pd
from mysql.connector import Error
from connect_db import get_connection


PRODUCT_COLUMNS = [
    "รหัสสินค้า",
    "รูปภาพ",
    "ชื่อสินค้า",
    "จำนวนในคลัง",
    "จำนวนวางขายหน้าร้าน",
    "ขายออกไปแล้ว",
    "ราคาขาย",
    "ยอดขายจริง",
]

PLACEHOLDER_IMAGE = "https://via.placeholder.com/80x80.png?text=No+Image"


def _empty_products_df() -> pd.DataFrame:
    return pd.DataFrame(columns=PRODUCT_COLUMNS)


def _ensure_storefront_table(conn) -> None:
    """
    สร้างตาราง storefront_products ถ้ายังไม่มี

    ตารางนี้ใช้เก็บเฉพาะสินค้าที่ถูกเพิ่มเข้าหน้าร้าน
    และจำนวนที่กำลังวางขายหน้าร้าน

    หมายเหตุ: ฟังก์ชันนี้ตั้งใจให้ถูกเรียกผ่าน
    _ensure_storefront_table_ready() เท่านั้น (แคชไว้ รันครั้งเดียว
    ต่อ process) ห้ามเรียกตรงๆ ในฟังก์ชันอ่านข้อมูลที่ถูกเรียกบ่อย
    เพราะ query ตรวจ INFORMATION_SCHEMA ข้างในมีค่าใช้จ่ายที่ไม่จำเป็น
    ถ้าตารางถูกสร้าง/อัปเดตครบแล้ว
    """
    cursor = conn.cursor()

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS storefront_products (
            product_id VARCHAR(50) PRIMARY KEY,
            display_quantity INT NOT NULL DEFAULT 0,

            promotion_type VARCHAR(20) NOT NULL DEFAULT 'none',
            promotion_value DECIMAL(10,2) NOT NULL DEFAULT 0,
            promotion_active TINYINT(1) NOT NULL DEFAULT 0,

            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    # ---------------------------------------------------------
    # เพิ่ม column ให้ตารางเดิมที่สร้างไว้แล้ว
    # ป้องกันกรณี storefront_products มีอยู่ก่อนหน้านี้
    # ---------------------------------------------------------

    cursor.execute(
        """
        SELECT COLUMN_NAME
        FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_SCHEMA = DATABASE()
          AND TABLE_NAME = 'storefront_products'
        """
    )

    existing_columns = {
        row[0]
        for row in cursor.fetchall()
    }

    if "promotion_type" not in existing_columns:
        cursor.execute(
            """
            ALTER TABLE storefront_products
            ADD COLUMN promotion_type VARCHAR(20)
            NOT NULL DEFAULT 'none'
            """
        )

    if "promotion_value" not in existing_columns:
        cursor.execute(
            """
            ALTER TABLE storefront_products
            ADD COLUMN promotion_value DECIMAL(10,2)
            NOT NULL DEFAULT 0
            """
        )

    if "promotion_active" not in existing_columns:
        cursor.execute(
            """
            ALTER TABLE storefront_products
            ADD COLUMN promotion_active TINYINT(1)
            NOT NULL DEFAULT 0
            """
        )

        # ย้ายข้อมูลเดิมที่เคยมี display_quantity > 0
        # จาก products เข้า storefront_products ครั้งแรก
        cursor.execute(
            """
            INSERT INTO storefront_products (product_id, display_quantity)
            SELECT p.product_id, p.display_quantity
            FROM products p
            LEFT JOIN storefront_products sp
                ON sp.product_id = p.product_id
            WHERE sp.product_id IS NULL
              AND COALESCE(p.display_quantity, 0) > 0
            """
        )

    # หมายเหตุ: ย้าย cursor.close() มาไว้นอก if-block เดิมโค้ดปิด cursor
    # เฉพาะกรณีที่เพิ่ง ALTER TABLE promotion_active เท่านั้น ถ้าตาราง
    # มี column ครบอยู่แล้วจะไม่ปิด cursor เลย (cursor leak) แก้ให้ปิด
    # เสมอไม่ว่าจะเข้าเงื่อนไขไหน
    cursor.close()


@st.cache_resource
def _ensure_storefront_table_ready() -> bool:
    """
    รัน _ensure_storefront_table ครั้งเดียวต่อ process

    เดิมฟังก์ชันนี้ถูกเรียกซ้ำในทุกฟังก์ชันอ่าน/เขียนข้อมูล
    (load_products_from_db, load_storefront_product_ids,
    get_storefront_product_db, add_storefront_products_db)
    ทำให้ทุกครั้งที่มีการอ่านข้อมูลต้อง query INFORMATION_SCHEMA
    เพิ่มอีกอย่างน้อย 1 round-trip ไป DB โดยไม่จำเป็น เพราะหลัง
    deploy ครั้งแรก โครงสร้างตารางก็จะครบอยู่แล้วตลอดไป

    @st.cache_resource ทำให้ฟังก์ชันนี้รันจริงแค่ครั้งเดียวต่อ
    process แล้ว cache ผลไว้ เรียกซ้ำกี่ครั้งก็คืนค่าเดิมทันที
    ไม่ยิง query ซ้ำ
    """
    conn = get_connection()

    if conn is None:
        # ไม่ cache ผล False ไว้ ให้ลองใหม่ในครั้งถัดไปที่เชื่อมต่อได้
        # (คืนค่าปกติ แต่ไม่ได้ป้องกัน retry เพราะ cache_resource
        # จะจำผลนี้ไว้เช่นกัน — ถ้าพบว่า DB ล่มตอน start แล้ว
        # ฟังก์ชันนี้ค้างเป็น False ตลอด ให้ clear cache ด้วย
        # _ensure_storefront_table_ready.clear() แล้วเรียกใหม่)
        return False

    try:
        _ensure_storefront_table(conn)
        conn.commit()
        return True

    except Error as e:
        print(f"[_ensure_storefront_table_ready] {e}")
        conn.rollback()
        return False

    finally:
        conn.close()


def load_products_from_db() -> pd.DataFrame:
    """
    ดึงสินค้าทั้งหมดจาก warehouse.products

    จำนวนวางขายหน้าร้าน:
        อ่านจาก storefront_products

    ขายออกไปแล้ว:
        คำนวณจาก SUM(sale_items.quantity) ต่อสินค้า

    ยอดขายจริง:
        คำนวณจาก SUM(sale_items.subtotal) ต่อสินค้า (ราคา ณ เวลาที่ขายจริง
        ไม่ใช่ ราคาขาย ปัจจุบัน x จำนวนที่ขาย เพื่อให้ตรงกับยอดขายใน
        หน้ารายงานยอดขาย แม้ว่าราคาสินค้าจะเคยถูกเปลี่ยนไปแล้วก็ตาม)
    """
    _ensure_storefront_table_ready()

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
                COALESCE(sp.display_quantity, 0) AS display_quantity,
                p.image_path,
                COALESCE(SUM(si.quantity), 0) AS sold_qty,
                COALESCE(SUM(si.subtotal), 0) AS sold_amount
            FROM products p
            LEFT JOIN storefront_products sp
                ON sp.product_id = p.product_id
            LEFT JOIN sale_items si
                ON si.product_id = p.product_id
            GROUP BY
                p.product_id,
                p.product_name,
                p.price,
                p.stock_quantity,
                sp.display_quantity,
                p.image_path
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
        "รูปภาพ": raw["image_path"].apply(
            lambda v: v if v is not None else PLACEHOLDER_IMAGE
        ),
        "ชื่อสินค้า": raw["product_name"],
        "จำนวนในคลัง": raw["stock_quantity"].fillna(0).astype(int),
        "จำนวนวางขายหน้าร้าน": raw["display_quantity"].fillna(0).astype(int),
        "ขายออกไปแล้ว": raw["sold_qty"].fillna(0).astype(int),
        "ราคาขาย": raw["price"].fillna(0).astype(float),
        "ยอดขายจริง": raw["sold_amount"].fillna(0).astype(float),
    })


def load_storefront_product_ids() -> set[str]:
    """คืน set ของรหัสสินค้าที่ถูกเพิ่มเข้าหน้าร้านแล้ว"""
    _ensure_storefront_table_ready()

    conn = get_connection()
    if conn is None:
        return set()

    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT product_id FROM storefront_products"
        )
        result = {str(row[0]) for row in cursor.fetchall()}
        cursor.close()
        return result

    except Error as e:
        print(f"[load_storefront_product_ids] {e}")
        return set()

    finally:
        conn.close()


def add_storefront_products_db(product_ids: list[str]):
    """
    เพิ่มสินค้าที่เลือกเข้า storefront_products

    สินค้าใหม่จะเริ่มด้วยจำนวนวางขายหน้าร้าน = 0
    ฟังก์ชันนี้ยังไม่หักจำนวนในคลัง
    เพราะการกำหนดจำนวนที่จะนำไปวางขายจะทำในขั้นตอนถัดไป
    """
    if not product_ids:
        return False, "ไม่ได้เลือกสินค้า"

    _ensure_storefront_table_ready()

    conn = get_connection()
    if conn is None:
        return False, "เชื่อมต่อฐานข้อมูลไม่สำเร็จ"

    try:
        cursor = conn.cursor()

        for product_id in product_ids:
            cursor.execute(
                """
                SELECT stock_quantity
                FROM products
                WHERE product_id = %s
                """,
                (product_id,),
            )
            row = cursor.fetchone()

            if row is None:
                raise ValueError(
                    f"ไม่พบสินค้า {product_id} ในคลัง"
                )

            stock_quantity = int(row[0] or 0)

            if stock_quantity <= 0:
                raise ValueError(
                    f"สินค้า {product_id} ไม่มีสินค้าในคลัง"
                )

            cursor.execute(
                """
                INSERT INTO storefront_products
                    (product_id, display_quantity)
                VALUES (%s, 0)
                """,
                (product_id,),
            )

        conn.commit()
        cursor.close()
        return True, None

    except Error as e:
        conn.rollback()
        return False, str(e)

    except ValueError as e:
        conn.rollback()
        return False, str(e)

    finally:
        conn.close()


def fetch_gallery_images(product_id: str) -> list[bytes]:
    """คืนลิสต์รูปภาพทั้งหมดของสินค้า เรียงตาม sort_order"""
    conn = get_connection()
    if conn is None:
        return []

    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT image_data
            FROM product_images
            WHERE product_id = %s
            ORDER BY sort_order, image_id
            """,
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
    code: str,
    name: str,
    price: float,
    stock: int,
    display_qty: int,
    main_image: bytes | None,
    gallery_images: list[bytes],
):
    """
    เพิ่มสินค้าใหม่ + รูปภาพทั้งหมดลง DB

    display_qty รับไว้เพื่อไม่ให้กระทบโค้ดเดิม
    แต่สินค้าใหม่จะเริ่มหน้าร้านที่ 0 เสมอ
    """
    conn = get_connection()
    if conn is None:
        return False, "เชื่อมต่อฐานข้อมูลไม่สำเร็จ"

    try:
        cursor = conn.cursor()

        cursor.execute(
            """
            INSERT INTO products
                (
                    product_id,
                    product_name,
                    price,
                    stock_quantity,
                    display_quantity,
                    image_path
                )
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                code,
                name,
                price,
                stock,
                0,
                main_image,
            ),
        )

        for idx, img in enumerate(gallery_images):
            cursor.execute(
                """
                INSERT INTO product_images
                    (product_id, image_data, sort_order)
                VALUES (%s, %s, %s)
                """,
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
    code: str,
    new_code: str,
    name: str,
    price: float,
    stock: int = 0,
    display_qty: int = 0,
    main_image: bytes | None = None,
    new_gallery_images: list[bytes] | None = None,
    stock_add: int | None = None,
):
    """
    แก้ไขข้อมูลสินค้า + เพิ่มรูปภาพใหม่

    display_qty รับไว้เพื่อ compatibility กับโค้ดหน้าเดิม
    แต่จะไม่ถูกแก้จากหน้านี้เด็ดขาด

    stock_add คือจำนวนสินค้าที่รับเพิ่มเข้าคลัง
    ถ้าระบุ stock_add จะ "บวกเพิ่ม" จากจำนวนในคลังเดิมใน DB
    (stock_quantity = stock_quantity + stock_add)

    ถ้าไม่ระบุ stock_add จะใช้ stock เป็นจำนวนในคลังใหม่ตรง ๆ
    (พฤติกรรมเดิม สำหรับโค้ดที่ยังเรียกแบบเก่า)

    จำนวนวางขายหน้าร้านถูกเก็บใน storefront_products
    และต้องจัดการจากหน้าร้านเท่านั้น
    """
    new_gallery_images = new_gallery_images or []

    if stock_add is not None:
        add_mode = True
        stock = int(stock_add or 0)
    else:
        add_mode = False
        stock = int(stock or 0)

    if stock < 0:
        return False, "จำนวนสินค้าที่เพิ่มต้องไม่ติดลบ"

    # ใช้ค่าคงที่ในโค้ดเท่านั้น (ไม่มีข้อมูลจากผู้ใช้) จึงปลอดภัยจาก SQL injection
    # add_mode -> บวกเพิ่มจากค่าเดิมใน DB (ไม่มี race condition)
    stock_expr = "stock_quantity + %s" if add_mode else "%s"

    conn = get_connection()
    if conn is None:
        return False, "เชื่อมต่อฐานข้อมูลไม่สำเร็จ"

    try:
        cursor = conn.cursor()

        if main_image is not None:
            cursor.execute(
                f"""
                UPDATE products
                SET
                    product_id = %s,
                    product_name = %s,
                    price = %s,
                    stock_quantity = {stock_expr},
                    image_path = %s
                WHERE product_id = %s
                """,
                (
                    new_code,
                    name,
                    price,
                    stock,
                    main_image,
                    code,
                ),
            )
        else:
            cursor.execute(
                f"""
                UPDATE products
                SET
                    product_id = %s,
                    product_name = %s,
                    price = %s,
                    stock_quantity = {stock_expr}
                WHERE product_id = %s
                """,
                (
                    new_code,
                    name,
                    price,
                    stock,
                    code,
                ),
            )

        # ถ้าเปลี่ยนรหัสสินค้า ต้องเปลี่ยน product_id ในทุกตารางที่อ้างอิง
        # รหัสสินค้าเดิมตามไปด้วย ไม่งั้นข้อมูลจะค้างอยู่กับรหัสเก่า
        # (เคยพลาดจุดนี้: อัปเดต storefront_products แต่ลืม product_images
        # ทำให้รูปภาพแกลเลอรีเดิมกลายเป็นรูปกำพร้า หาไม่เจอจากรหัสใหม่)
        if new_code != code:
            cursor.execute(
                """
                UPDATE storefront_products
                SET product_id = %s
                WHERE product_id = %s
                """,
                (new_code, code),
            )

            cursor.execute(
                """
                UPDATE product_images
                SET product_id = %s
                WHERE product_id = %s
                """,
                (new_code, code),
            )

        for img in new_gallery_images:
            cursor.execute(
                """
                INSERT INTO product_images
                    (product_id, image_data, sort_order)
                SELECT
                    %s,
                    %s,
                    COALESCE(MAX(sort_order), -1) + 1
                FROM product_images
                WHERE product_id = %s
                """,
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
    """
    ลบสินค้า

    ลบรายการหน้าร้าน + รูปภาพแกลเลอรีของสินค้านี้ก่อน แล้วจึงลบสินค้า
    (ลบ product_images ด้วยเสมอ ไม่งั้นรูปเก่าจะค้างในตารางและอาจ
    โผล่กลับมาแบบผิดที่ผิดทางถ้ามีการสร้างสินค้าใหม่โดยใช้รหัสเดิมซ้ำ)
    """
    conn = get_connection()
    if conn is None:
        return False, "เชื่อมต่อฐานข้อมูลไม่สำเร็จ"

    try:
        cursor = conn.cursor()

        cursor.execute(
            """
            DELETE FROM storefront_products
            WHERE product_id = %s
            """,
            (code,),
        )

        cursor.execute(
            """
            DELETE FROM product_images
            WHERE product_id = %s
            """,
            (code,),
        )

        cursor.execute(
            "DELETE FROM products WHERE product_id = %s",
            (code,),
        )

        conn.commit()
        cursor.close()
        return True, None

    except Error as e:
        conn.rollback()
        return False, str(e)

    finally:
        conn.close()


def update_storefront_quantity_db(
    product_id: str,
    new_quantity: int,
):
    """
    เปลี่ยนจำนวนสินค้าที่วางขายหน้าร้าน
    และปรับจำนวนในคลังตามส่วนต่าง

    เช่น
    คลัง 20 / หน้าร้าน 5
    เปลี่ยนเป็นหน้าร้าน 8
    -> คลัง 17 / หน้าร้าน 8

    เปลี่ยนกลับเป็นหน้าร้าน 3
    -> คลัง 22 / หน้าร้าน 3
    """

    if new_quantity < 0:
        return False, "จำนวนหน้าร้านต้องไม่ติดลบ"

    conn = get_connection()

    if conn is None:
        return False, "เชื่อมต่อฐานข้อมูลไม่สำเร็จ"

    try:
        cursor = conn.cursor()

        cursor.execute(
            """
            SELECT
                p.stock_quantity,
                COALESCE(
                    sp.display_quantity,
                    0
                ) AS display_quantity
            FROM products p
            LEFT JOIN storefront_products sp
                ON sp.product_id = p.product_id
            WHERE p.product_id = %s
            FOR UPDATE
            """,
            (product_id,),
        )

        row = cursor.fetchone()

        if row is None:
            return False, "ไม่พบสินค้านี้ในระบบ"

        stock_quantity = int(row[0] or 0)
        current_quantity = int(row[1] or 0)

        difference = new_quantity - current_quantity

        # เพิ่มของไปหน้าร้าน
        if difference > 0:

            if difference > stock_quantity:
                return (
                    False,
                    f"สินค้าในคลังไม่พอ "
                    f"(มีเหลือ {stock_quantity} ชิ้น)"
                )

            new_stock = (
                stock_quantity - difference
            )

        # เอาของกลับเข้าคลัง
        else:

            new_stock = (
                stock_quantity
                + abs(difference)
            )

        # ต้องมีรายการหน้าร้านก่อน
        cursor.execute(
            """
            INSERT INTO storefront_products
                (
                    product_id,
                    display_quantity
                )
            VALUES (%s, %s)
            ON DUPLICATE KEY UPDATE
                display_quantity = VALUES(display_quantity)
            """,
            (
                product_id,
                new_quantity,
            ),
        )

        cursor.execute(
            """
            UPDATE products
            SET stock_quantity = %s
            WHERE product_id = %s
            """,
            (
                new_stock,
                product_id,
            ),
        )

        conn.commit()

        cursor.close()

        return True, None

    except Error as e:

        conn.rollback()

        return False, str(e)

    finally:

        conn.close()


def get_storefront_product_db(product_id: str):
    """
    ดึงข้อมูลสินค้า + จำนวนหน้าร้าน + โปรโมชั่น
    สำหรับ Popup แก้ไขหน้าร้าน
    """
    _ensure_storefront_table_ready()

    conn = get_connection()

    if conn is None:
        return None, "เชื่อมต่อฐานข้อมูลไม่สำเร็จ"

    try:
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            """
            SELECT
                p.product_id,
                p.product_name,
                p.price,
                p.stock_quantity,

                COALESCE(
                    sp.display_quantity,
                    0
                ) AS display_quantity,

                COALESCE(
                    sp.promotion_type,
                    'none'
                ) AS promotion_type,

                COALESCE(
                    sp.promotion_value,
                    0
                ) AS promotion_value,

                COALESCE(
                    sp.promotion_active,
                    0
                ) AS promotion_active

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
            return None, "ไม่พบสินค้านี้ในระบบ"

        return row, None

    except Error as e:

        return None, str(e)

    finally:

        conn.close()


def update_storefront_product_db(
    product_id: str,
    new_quantity: int,
    promotion_type: str,
    promotion_value: float,
    promotion_active: bool,
):
    """
    แก้ไขจำนวนสินค้าหน้าร้าน + โปรโมชั่น

    การเปลี่ยนจำนวนหน้าร้านจะปรับ stock_quantity
    ตามส่วนต่างของจำนวนเดิมกับจำนวนใหม่
    """

    if new_quantity < 0:
        return False, "จำนวนหน้าร้านต้องไม่ติดลบ"

    promotion_type = str(
        promotion_type or "none"
    ).lower()

    promotion_value = float(
        promotion_value or 0
    )

    if promotion_type == "percent":

        if promotion_value < 0 or promotion_value > 100:
            return (
                False,
                "ส่วนลดเปอร์เซ็นต์ต้องอยู่ระหว่าง 0-100%"
            )

    elif promotion_type == "amount":

        if promotion_value < 0:
            return (
                False,
                "จำนวนเงินส่วนลดต้องไม่ติดลบ"
            )

    else:

        promotion_type = "none"
        promotion_value = 0

    conn = get_connection()

    if conn is None:
        return False, "เชื่อมต่อฐานข้อมูลไม่สำเร็จ"

    try:

        cursor = conn.cursor()

        # -------------------------------------------------
        # Lock ข้อมูลก่อนแก้
        # -------------------------------------------------

        cursor.execute(
            """
            SELECT
                p.stock_quantity,

                COALESCE(
                    sp.display_quantity,
                    0
                ) AS display_quantity,

                p.price

            FROM products p

            LEFT JOIN storefront_products sp
                ON sp.product_id = p.product_id

            WHERE p.product_id = %s

            FOR UPDATE
            """,
            (product_id,),
        )

        row = cursor.fetchone()

        if row is None:
            conn.rollback()
            cursor.close()

            return False, "ไม่พบสินค้านี้ในระบบ"

        current_stock = int(
            row[0] or 0
        )

        current_display = int(
            row[1] or 0
        )

        price = float(
            row[2] or 0
        )

        # -------------------------------------------------
        # คำนวณส่วนต่าง
        # -------------------------------------------------

        difference = (
            new_quantity
            - current_display
        )

        # เอาของจากคลังไปวางหน้าร้าน
        if difference > 0:

            if difference > current_stock:

                conn.rollback()
                cursor.close()

                return (
                    False,
                    f"สินค้าในคลังไม่พอ "
                    f"(มีเหลือ {current_stock} ชิ้น)"
                )

            new_stock = (
                current_stock
                - difference
            )

        # เอาของจากหน้าร้านกลับเข้าคลัง
        else:

            new_stock = (
                current_stock
                + abs(difference)
            )

        # -------------------------------------------------
        # ตรวจสอบส่วนลด
        # -------------------------------------------------

        if promotion_type == "amount":

            if promotion_value > price:

                conn.rollback()
                cursor.close()

                return (
                    False,
                    "ส่วนลดต้องไม่มากกว่าราคาสินค้า"
                )

        # -------------------------------------------------
        # บันทึก storefront
        # -------------------------------------------------

        cursor.execute(
            """
            INSERT INTO storefront_products
            (
                product_id,
                display_quantity,
                promotion_type,
                promotion_value,
                promotion_active
            )

            VALUES (%s, %s, %s, %s, %s)

            ON DUPLICATE KEY UPDATE

                display_quantity =
                    VALUES(display_quantity),

                promotion_type =
                    VALUES(promotion_type),

                promotion_value =
                    VALUES(promotion_value),

                promotion_active =
                    VALUES(promotion_active)
            """,
            (
                product_id,
                new_quantity,
                promotion_type,
                promotion_value,
                1 if promotion_active else 0,
            ),
        )

        # -------------------------------------------------
        # ปรับจำนวนในคลัง
        # -------------------------------------------------

        cursor.execute(
            """
            UPDATE products
            SET stock_quantity = %s
            WHERE product_id = %s
            """,
            (
                new_stock,
                product_id,
            ),
        )

        conn.commit()

        cursor.close()

        return True, None

    except Error as e:

        conn.rollback()

        return False, str(e)

    finally:

        conn.close()


def remove_storefront_product_db(
    product_id: str
):
    """
    เอาสินค้าออกจากหน้าร้าน

    จำนวนสินค้าที่อยู่บนหน้าร้าน
    จะถูกนำกลับเข้าคลัง

    ไม่ได้ลบสินค้าออกจาก products
    """

    conn = get_connection()

    if conn is None:
        return False, "เชื่อมต่อฐานข้อมูลไม่สำเร็จ"

    try:

        cursor = conn.cursor()

        # -------------------------------------------------
        # อ่านจำนวนหน้าร้านและ stock ปัจจุบัน
        # -------------------------------------------------

        cursor.execute(
            """
            SELECT
                p.stock_quantity,
                COALESCE(
                    sp.display_quantity,
                    0
                ) AS display_quantity

            FROM products p

            LEFT JOIN storefront_products sp
                ON sp.product_id = p.product_id

            WHERE p.product_id = %s

            FOR UPDATE
            """,
            (product_id,),
        )

        row = cursor.fetchone()

        if row is None:
            conn.rollback()
            cursor.close()

            return False, "ไม่พบสินค้านี้ในระบบ"

        stock_quantity = int(
            row[0] or 0
        )

        display_quantity = int(
            row[1] or 0
        )

        # -------------------------------------------------
        # คืนของจากหน้าร้านกลับเข้าคลัง
        # -------------------------------------------------

        new_stock = (
            stock_quantity
            + display_quantity
        )

        cursor.execute(
            """
            UPDATE products
            SET stock_quantity = %s
            WHERE product_id = %s
            """,
            (
                new_stock,
                product_id,
            ),
        )

        # -------------------------------------------------
        # ลบออกจากหน้าร้าน
        # -------------------------------------------------

        cursor.execute(
            """
            DELETE FROM storefront_products
            WHERE product_id = %s
            """,
            (product_id,),
        )

        conn.commit()

        cursor.close()

        return True, None

    except Error as e:

        conn.rollback()

        return False, str(e)

    finally:

        conn.close()