import streamlit as st
import mysql.connector
from mysql.connector import pooling, Error

DB_CONFIG = {
    "host": st.secrets["DB_HOST"],
    "port": int(st.secrets["DB_PORT"]),
    "user": st.secrets["DB_USERNAME"],
    "password": st.secrets["DB_PASSWORD"],
    "database": st.secrets["DB_DATABASE"],
    "ssl_verify_cert": True,
    "ssl_verify_identity": True,
}

# จำนวน connection สูงสุดที่ pool จะเปิดค้างไว้พร้อมใช้งาน
# ปรับได้ตามโหลดจริง แต่ 5 เพียงพอสำหรับแอปขนาดนี้
POOL_SIZE = 5


@st.cache_resource
def _get_pool() -> pooling.MySQLConnectionPool:
    """
    สร้าง connection pool ครั้งเดียวต่อ process (แคชด้วย st.cache_resource)

    เดิม get_connection() เปิด-ปิด connection ใหม่ทุกครั้งที่ถูกเรียก
    ซึ่งแต่ละครั้งต้องทำ SSL handshake ใหม่หมด (เพราะเปิด
    ssl_verify_cert/ssl_verify_identity) ทำให้ทุกการอ่าน/เขียนข้อมูล
    มี latency สูงโดยไม่จำเป็น การใช้ pool ทำให้ connection ถูกเปิดไว้
    ล่วงหน้าและนำกลับมาใช้ซ้ำ ลด overhead ตรงนี้ไปเกือบทั้งหมด
    """
    return pooling.MySQLConnectionPool(
        pool_name="warehouse_pool",
        pool_size=POOL_SIZE,
        **DB_CONFIG,
    )


def get_connection():
    """
    คืน connection จาก pool

    หมายเหตุ: interface เหมือนเดิมทุกประการ (คืน connection object
    ที่เรียก .cursor(), .commit(), .rollback(), .close() ได้ตามปกติ)
    โค้ดที่เรียกใช้ get_connection() อยู่แล้วไม่ต้องแก้อะไรเพิ่ม —
    การเรียก .close() จะเป็นการคืน connection กลับเข้า pool
    ไม่ใช่การปิดจริงๆ (pooled connection ทำงานแบบนี้โดยธรรมชาติ)
    """
    try:
        return _get_pool().get_connection()
    except Error as e:
        print(f"Database connection error: {e}")
        return None
