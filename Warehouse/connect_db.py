import os
import mysql.connector
from mysql.connector import Error
from dotenv import load_dotenv


# โหลดค่าจาก .env
load_dotenv()


DB_CONFIG = {
    "host": os.getenv("DB_HOST"),
    "user": os.getenv("DB_USER"),
    "password": os.getenv("DB_PASSWORD"),
    "database": os.getenv("DB_NAME")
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