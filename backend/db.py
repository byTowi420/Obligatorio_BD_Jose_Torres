"""@file db.py
@brief Utilidades de acceso a datos que centralizan las conexiones MySQL por rol.

El backend separa los usuarios de BD segun el rol logico (user/bi/admin/auth) y este modulo
encapsula esa configuracion para que el resto del codigo no tenga que preocuparse por leer
`.env` ni por abrir/cerrar conexiones. Los docstrings siguen el formato de Doxygen para
alimentar la documentacion tecnica.
"""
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
    """
    @brief Calcula la configuracion de conexion para un rol especifico.
    @param role_key Nombre base del rol (user/bi/admin/auth).
    @param default_user Usuario por defecto a usar si no existe variable de entorno.
    @param default_password Contrasena por defecto cuando no hay variable definida.
    @return dict con host, puerto, base, usuario y contrasena ya resueltos.
    """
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
    """
    @brief Determina que rol usar para una consulta a la BD.
    @param explicit_role Rol solicitado explicitamente por la funcion llamadora.
    @return Rol valido dentro de `_ROLE_CONFIGS` (`user` por defecto).
    """
    if explicit_role and explicit_role in _ROLE_CONFIGS:
        return explicit_role
    current = getattr(g, "current_role", None)
    if current in _ROLE_CONFIGS:
        return current
    return ROLE_USER


def get_conn(role: str | None = None):
    """
    @brief Abre una conexion nueva a MySQL usando las credenciales del rol indicado.
    @param role Rol deseado (user/bi/admin/auth). Si es `None` se usa el rol del
                request actual (`g.current_role`) o `user` como fallback.
    @return mysql.connector.connection listo para ejecutar consultas.
    """
    resolved_role = _resolve_role(role)
    config = _ROLE_CONFIGS.get(resolved_role, _ROLE_CONFIGS[ROLE_USER])
    return mysql.connector.connect(**config)


def fetch_all(sql, params=None, *, role: str | None = None):
    """
    @brief Ejecuta un SELECT y devuelve todas las filas.
    @param sql Sentencia parametrizada a ejecutar.
    @param params Parametros opcionales asociados al SQL.
    @param role Rol con el que se abrira la conexion.
    @return list[dict] con los resultados mapeados por nombre de columna.
    """
    conn = get_conn(role=role)
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(sql, params or ())
        return cur.fetchall()
    finally:
        conn.close()


def fetch_one(sql, params=None, *, role: str | None = None):
    """
    @brief Ejecuta un SELECT y devuelve solo una fila.
    @param sql Sentencia parametrizada a ejecutar.
    @param params Parametros opcionales del SQL.
    @param role Rol con el que se abrira la conexion.
    @return dict | None con la primera fila encontrada o `None` si no hay datos.
    """
    conn = get_conn(role=role)
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(sql, params or ())
        return cur.fetchone()
    finally:
        conn.close()


def execute(sql, params=None, *, role: str | None = None):
    """
    @brief Ejecuta una sentencia de escritura (INSERT/UPDATE/DELETE).
    @param sql Instruccion parametrizada.
    @param params Parametros opcionales.
    @param role Rol que define las credenciales usadas.
    @return int con la cantidad de filas afectadas segun `cursor.rowcount`.
    """
    conn = get_conn(role=role)
    try:
        cur = conn.cursor()
        cur.execute(sql, params or ())
        conn.commit()
        return cur.rowcount
    finally:
        conn.close()
