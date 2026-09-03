import streamlit as st
import mysql.connector
from mysql.connector import Error


DB_CONFIG = {
    "host": st.secrets["DB_HOST"],
    "port": int(st.secrets["DB_PORT"]),
    "user": st.secrets["DB_USERNAME"],
    "password": st.secrets["DB_PASSWORD"],
    "database": st.secrets["DB_DATABASE"],
    "ssl_verify_cert": True,
    "ssl_verify_identity": True,
}


def get_connection():
    try:
        connection = mysql.connector.connect(**DB_CONFIG)

        if connection.is_connected():
            return connection

    except Error as e:
        print(f"Database connection error: {e}")

    return None
