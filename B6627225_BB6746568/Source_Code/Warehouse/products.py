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

    cursor.close()


@st.cache_resource
def _ensure_storefront_table_ready() -> bool:
    conn = get_connection()

    if conn is None:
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
    new_gallery_images = new_gallery_images or []

    if stock_add is not None:
        add_mode = True
        stock = int(stock_add or 0)
    else:
        add_mode = False
        stock = int(stock or 0)

    if stock < 0:
        return False, "จำนวนสินค้าที่เพิ่มต้องไม่ติดลบ"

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

        else:
            new_stock = (
                stock_quantity
                + abs(difference)
            )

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


        difference = (
            new_quantity
            - current_display
        )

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

        else:
            new_stock = (
                current_stock
                + abs(difference)
            )


        if promotion_type == "amount":
            if promotion_value > price:
                conn.rollback()
                cursor.close()

                return (
                    False,
                    "ส่วนลดต้องไม่มากกว่าราคาสินค้า"
                )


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
            conn.rollback()
            cursor.close()

            return False, "ไม่พบสินค้านี้ในระบบ"

        stock_quantity = int(
            row[0] or 0
        )

        display_quantity = int(
            row[1] or 0
        )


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
