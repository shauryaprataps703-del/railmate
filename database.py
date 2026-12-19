import os
import mysql.connector
import streamlit as st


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

    kwargs = {
        "host": host,
        "port": port,
        "user": user,
        "password": password,
        "database": database,
        "autocommit": False,
    }

    if "tidbcloud.com" in host or port == 4000:
        kwargs["ssl_disabled"] = False

    return mysql.connector.connect(**kwargs)