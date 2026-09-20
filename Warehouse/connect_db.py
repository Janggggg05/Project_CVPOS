import streamlit as st
import mysql.connector
from mysql.connector import pooling, Error


DB_CONFIG = {
    "host": st.secrets["DB_HOST"],
    "port": int(st.secrets["DB_PORT"]),
    "user": st.secrets["DB_USERNAME"],
    "password": st.secrets["DB_PASSWORD"],
    "database": st.secrets["DB_DATABASE"],

    # ใช้ SSL สำหรับการเชื่อมต่อ แต่ปิดการตรวจสอบ Certificate/Hostname
    # เพื่อทดสอบปัญหา SSL บนเครื่อง Local
    "ssl_verify_cert": False,
    "ssl_verify_identity": False,
}


# จำนวน connection สูงสุดที่ pool จะเปิดค้างไว้พร้อมใช้งาน
POOL_SIZE = 5


@st.cache_resource
def _get_pool() -> pooling.MySQLConnectionPool:
    """สร้าง connection pool ครั้งเดียวต่อ process"""
    return pooling.MySQLConnectionPool(
        pool_name="warehouse_pool",
        pool_size=POOL_SIZE,
        **DB_CONFIG,
    )


def get_connection():
    """คืน connection จาก pool หรือคืน None หากเชื่อมต่อไม่สำเร็จ"""
    try:
        return _get_pool().get_connection()
    except Error as error:
        print(f"Database connection error: {error}")
        return None
