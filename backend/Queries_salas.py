# Queries_salas.py
"""Consultas relacionadas con salas, edificios y su disponibilidad.

Incluye todas las operaciones usadas por el ABM (listar/crear/actualizar/
eliminar) y helpers que validan existencia de salas o devuelven catálogos.
Al final se incorporan las consultas de BI que alimentan reportes de uso."""

from db import fetch_all, fetch_one, execute


# === Operaciones ABM de Salas y Edificios ===================================
def query_listar_salas(nombre_sala=None, edificio=None, tipo_sala=None, solo_eliminadas=False):
    nombre_sala = nombre_sala if nombre_sala else '%'
    edificio = edificio if edificio else '%'
    tipo_sala = tipo_sala if tipo_sala else '%'
    eliminada_flag = 1 if solo_eliminadas else 0

    sql = """
        SELECT s.nombre_sala, s.edificio, s.capacidad, s.tipo_sala
        FROM sala s
        WHERE s.nombre_sala LIKE %s
          AND s.edificio LIKE %s
          AND s.tipo_sala LIKE %s
          AND s.eliminada = %s
        ORDER BY s.edificio, s.nombre_sala
    """
    return fetch_all(sql, (nombre_sala, edificio, tipo_sala, eliminada_flag))


def query_obtener_sala(nombre_sala, edificio):
    sql = """
        SELECT nombre_sala, edificio, capacidad, tipo_sala
        FROM sala
        WHERE nombre_sala = %s AND edificio = %s AND eliminada = 0
    """
    return fetch_one(sql, (nombre_sala, edificio))


def query_crear_sala(nombre_sala, edificio, capacidad, tipo_sala):
    sql = """
        INSERT INTO sala (nombre_sala, edificio, capacidad, tipo_sala)
        VALUES (%s, %s, %s, %s)
    """
    return execute(sql, (nombre_sala, edificio, capacidad, tipo_sala))


def query_actualizar_sala(nombre_sala_old, edificio_old, nombre_sala_new, edificio_new, capacidad, tipo_sala):
    sql = """
        UPDATE sala
        SET nombre_sala = %s, edificio = %s, capacidad = %s, tipo_sala = %s
        WHERE nombre_sala = %s AND edificio = %s AND eliminada = 0
    """
    return execute(sql, (nombre_sala_new, edificio_new, capacidad, tipo_sala, nombre_sala_old, edificio_old))


def query_eliminar_sala(nombre_sala, edificio):
    sql = """
        UPDATE sala
        SET eliminada = 1
        WHERE nombre_sala = %s AND edificio = %s AND eliminada = 0
    """
    return execute(sql, (nombre_sala, edificio))


def query_reactivar_sala(nombre_sala, edificio):
    sql = """
        UPDATE sala
        SET eliminada = 0
        WHERE nombre_sala = %s AND edificio = %s AND eliminada = 1
    """
    return execute(sql, (nombre_sala, edificio))


def query_listar_edificios():
    sql = """
        SELECT nombre_edificio, direccion, departamento
        FROM edificio
        ORDER BY nombre_edificio
    """
    return fetch_all(sql)


def query_edificio_existe(nombre_edificio):
    sql = """
        SELECT COUNT(*) as existe
        FROM edificio
        WHERE nombre_edificio = %s
    """
    result = fetch_one(sql, (nombre_edificio,))
    return result['existe'] > 0 if result else False


def query_sala_existe(nombre_sala, edificio):
    sql = """
        SELECT COUNT(*) as existe
        FROM sala
        WHERE nombre_sala = %s AND edificio = %s AND eliminada = 0
    """
    result = fetch_one(sql, (nombre_sala, edificio))
    return result['existe'] > 0 if result else False


def query_listar_salas_disponibles():
    sql = """
        SELECT nombre_sala, edificio, capacidad, tipo_sala
        FROM sala
        WHERE eliminada = 0
        ORDER BY edificio, nombre_sala
    """
    return fetch_all(sql)


# === Consultas BI (reportes de ocupación/uso) ===============================
def bi_query_top_salas_reservadas(limit=20, fecha_desde=None, fecha_hasta=None, nombre_sala=None, edificio=None):
    # Si no te pasan fechas, usa un rango amplio para cubrir toda la historia
    fecha_desde = fecha_desde or "2000-01-01"
    fecha_hasta = fecha_hasta or "2030-12-31"

    try:
        limit_int = int(limit)
    except (TypeError, ValueError):
        limit_int = 20
    limit_int = max(1, limit_int)

    # Si no vienen filtros, uso '%' para que no filtren nada
    nombre_sala = nombre_sala if nombre_sala else '%'
    edificio = edificio if edificio else '%'

    sql = """
        SELECT nombre_sala, edificio, COUNT(*) AS cantidad
        FROM reserva
        WHERE fecha BETWEEN %s AND %s
          AND nombre_sala LIKE %s
          AND edificio LIKE %s
          AND estado <> 'eliminada'
        group by nombre_sala, edificio
        order by  cantidad desc
        limit %s;
    """
    return fetch_all(sql, (fecha_desde, fecha_hasta, nombre_sala, edificio, limit_int))


def bi_query_salas_porcentaje_ocupacion(fecha_desde=None, fecha_hasta=None):
    # Si no te pasan fechas, usa un rango amplio para cubrir toda la historia
    fecha_desde = fecha_desde or "2000-01-01"
    fecha_hasta = fecha_hasta or "2030-12-31"

    sql = """
        SELECT re.edificio,
            ROUND(100 * SUM(cnt.cant) / SUM(s.capacidad), 2) AS porcentaje_ocupacion
        FROM reserva re
                JOIN sala s ON s.nombre_sala = re.nombre_sala AND s.edificio = re.edificio
                LEFT JOIN (
            SELECT rp.id_reserva, COUNT(*) AS cant
            FROM reserva_participante rp
            JOIN reserva r ON rp.id_reserva = r.id_reserva
            WHERE rp.eliminada = 0
              AND ((rp.asistencia = 1 AND r.estado LIKE 'finalizada') OR (r.estado LIKE 'activa'))
            GROUP BY rp.id_reserva
        ) cnt ON cnt.id_reserva = re.id_reserva
        WHERE re.fecha between %s and %s
          AND re.estado NOT IN ('cancelada','eliminada')
        GROUP BY re.edificio
        ORDER BY porcentaje_ocupacion DESC;
    """
    return fetch_all(sql, (fecha_desde, fecha_hasta))
