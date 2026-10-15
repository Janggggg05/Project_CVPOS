import streamlit as st
import mysql.connector
from mysql.connector import pooling, Error


DB_CONFIG = {
    "host": st.secrets["DB_HOST"],
    "port": int(st.secrets["DB_PORT"]),
    "user": st.secrets["DB_USERNAME"],
    "password": st.secrets["DB_PASSWORD"],
    "database": st.secrets["DB_DATABASE"],

    "ssl_verify_cert": False,
    "ssl_verify_identity": False,
}


POOL_SIZE = 5


@st.cache_resource
def _get_pool() -> pooling.MySQLConnectionPool:
    return pooling.MySQLConnectionPool(
        pool_name="warehouse_pool",
        pool_size=POOL_SIZE,
        **DB_CONFIG,
    )


def get_connection():
    try:
        return _get_pool().get_connection()
    except Error as error:
        print(f"Database connection error: {error}")
        return None
