# db.py
import os                           # Para leer variables del sistema/.env
import mysql.connector              # Driver de MySQL
from dotenv import load_dotenv      # Para cargar el .env
from flask import g

load_dotenv()                       # Lee el archivo .env y exporta variables

ROLE_USER = "user"
ROLE_BI = "bi"
ROLE_ADMIN = "admin"
ROLE_AUTH = "auth"

_BASE_CONFIG = {
    "host": os.getenv("MYSQL_HOST", "127.0.0.1"),
    "port": int(os.getenv("MYSQL_PORT", "3306")),
    "database": os.getenv("MYSQL_DATABASE", ""),
}

def _build_role_config(role_key: str, default_user: str, default_password: str) -> dict:
    upper_key = role_key.upper()
    return {
        **_BASE_CONFIG,
        "user": os.getenv(f"MYSQL_{upper_key}_USER", default_user),
        "password": os.getenv(f"MYSQL_{upper_key}_PASSWORD", default_password)
    }

_ROLE_CONFIGS = {
    ROLE_USER: _build_role_config(ROLE_USER, "app_user", "userpass15"),
    ROLE_BI: _build_role_config(ROLE_BI, "app_bi", "bipass69"),
    ROLE_ADMIN: _build_role_config(ROLE_ADMIN, "app_admin", "adminpass87"),
    ROLE_AUTH: _build_role_config(ROLE_AUTH, "app_auth", "authpass42"),
}

def _resolve_role(explicit_role: str | None = None) -> str:
    if explicit_role and explicit_role in _ROLE_CONFIGS:
        return explicit_role
    current = getattr(g, "current_role", None)
    if current in _ROLE_CONFIGS:
        return current
    return ROLE_USER

def get_conn(role: str | None = None):
    """Devuelve una conexión nueva a MySQL usando el rol indicado (o el del usuario autenticado)."""
    resolved_role = _resolve_role(role)
    config = _ROLE_CONFIGS.get(resolved_role, _ROLE_CONFIGS[ROLE_USER])
    return mysql.connector.connect(**config)

def fetch_all(sql, params=None, *, role: str | None = None):
    """Corre un SELECT y devuelve todas las filas como lista de dicts."""
    conn = get_conn(role=role)
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(sql, params or ())
        return cur.fetchall()
    finally:
        conn.close()

def fetch_one(sql, params=None, *, role: str | None = None):
    """Corre un SELECT y devuelve una sola fila (o None)."""
    conn = get_conn(role=role)
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(sql, params or ())
        return cur.fetchone()
    finally:
        conn.close()

def execute(sql, params=None, *, role: str | None = None):
    """INSERT/UPDATE/DELETE. Devuelve filas afectadas."""
    conn = get_conn(role=role)
    try:
        cur = conn.cursor()
        cur.execute(sql, params or ())
        conn.commit()
        return cur.rowcount
    finally:
        conn.close()
