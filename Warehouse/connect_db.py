import streamlit as st
import mysql.connector
from mysql.connector import Error


DB_CONFIG = {
    "host": st.secrets["DB_HOST"],
    "user": st.secrets["DB_USER"],
    "password": st.secrets["DB_PASSWORD"],
    "database": st.secrets["DB_NAME"],
}


def get_connection():
    """
    เชื่อมต่อ MySQL Database
    """

    try:
        connection = mysql.connector.connect(
            **DB_CONFIG
        )

        if connection.is_connected():
            return connection

    except Error as e:
        print(f"Database connection error: {e}")

    return None
