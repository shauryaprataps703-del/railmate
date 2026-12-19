import os
import streamlit as st

try:
    import pymysql
    _DRIVER = "pymysql"
except ImportError:
    import mysql.connector
    _DRIVER = "connector"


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
    host = _cfg("host", "127.0.0.1")
    port = int(_cfg("port", "3306"))
    user = _cfg("user", "root")
    password = _cfg("password", "")
    database = _cfg("database", "railmate_db")
    use_ssl = "tidbcloud.com" in host or port == 4000

    if _DRIVER == "pymysql":
        kwargs = {
            "host": host,
            "port": port,
            "user": user,
            "password": password,
            "database": database,
            "autocommit": False,
            "connect_timeout": 10,
        }
        if use_ssl:
            kwargs["ssl"] = {"ssl": {}}
        return pymysql.connect(**kwargs)

    kwargs = {
        "host": host,
        "port": port,
        "user": user,
        "password": password,
        "database": database,
        "autocommit": False,
        "connection_timeout": 10,
    }
    if use_ssl:
        kwargs["ssl_disabled"] = False
    return mysql.connector.connect(**kwargs)


def test_connection():
    conn = None
    try:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT 1")
        cursor.fetchone()
        cursor.close()
        return True, "Connected"
    except Exception as exc:
        return False, str(exc)
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
