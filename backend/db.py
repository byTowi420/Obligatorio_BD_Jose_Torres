# db.py
import os                           # Para leer variables del sistema/.env
import mysql.connector              # Driver de MySQL
from dotenv import load_dotenv      # Para cargar el .env

load_dotenv()                       # Lee el archivo .env y exporta variables

# Armo la configuración desde el entorno (.env)
CONFIG = {
    "host": os.getenv("MYSQL_HOST", "127.0.0.1"),   # Host de MySQL
    "port": int(os.getenv("MYSQL_PORT", "3306")),   # Puerto
    "user": os.getenv("MYSQL_USER", "root"),        # Usuario
    "password": os.getenv("MYSQL_PASSWORD", ""),    # Pass
    "database": os.getenv("MYSQL_DATABASE", ""),    # Esquema
}

def get_conn():
    """Devuelve una conexión nueva a MySQL."""
    return mysql.connector.connect(**CONFIG)        # Abre conexión con esos datos

def fetch_all(sql, params=None):
    """Corre un SELECT y devuelve todas las filas como lista de dicts."""
    conn = get_conn()                               # Abre conexión
    try:
        cur = conn.cursor(dictionary=True)          # Cursor que mapea columnas→clave
        cur.execute(sql, params or ())              # Ejecuta con parámetros (evita SQL injection)
        return cur.fetchall()                       # Trae todas las filas
    finally:
        conn.close()                                # Cierra conexión SIEMPRE

def fetch_one(sql, params=None):
    """Corre un SELECT y devuelve una sola fila (o None)."""
    conn = get_conn()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(sql, params or ())
        return cur.fetchone()
    finally:
        conn.close()

def execute(sql, params=None):
    """INSERT/UPDATE/DELETE. Devuelve filas afectadas."""
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(sql, params or ())
        conn.commit()                               # Persiste cambios
        return cur.rowcount                         # Cantidad de filas afectadas
    finally:
        conn.close()
