
import os
import streamlit as st
import pymysql


def _cfg(key: str, default: str = "") -> str:
    try:
        if "mysql" in st.secrets and key in st.secrets["mysql"]:
            return str(st.secrets["mysql"][key])
    except Exception:
        pass

    env_map = {
        "host": "RAILMATE_DB_HOST",
        "port": "RAILMATE_DB_PORT",
        "user": "RAILMATE_DB_USER",
        "password": "RAILMATE_DB_PASSWORD",
        "database": "RAILMATE_DB_NAME",
    }

    return os.environ.get(env_map.get(key, ""), default)


def get_connection():
    host = _cfg("host")
    port = int(_cfg("port", "4000"))
    user = _cfg("user")
    password = _cfg("password")
    database = _cfg("database", "railmate_db")

    if not all([host, user, password, database]):
        raise ValueError(
            "Database settings are incomplete. "
            "Check your Streamlit secrets."
        )

    return pymysql.connect(
        host=host,
        port=port,
        user=user,
        password=password,
        database=database,
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=False,
        connect_timeout=15,
        ssl={"ssl": {}},
    )


def test_connection():
    conn = None

    try:
        conn = get_connection()

        with conn.cursor() as cursor:
            cursor.execute("SELECT 1 AS result")
            result = cursor.fetchone()

        if result and result["result"] == 1:
            return True, "TiDB Cloud connected successfully!"

        return False, "Database connection test failed."

    except Exception as exc:
        return False, str(exc)

    finally:
        if conn is not None:
            conn.close()
