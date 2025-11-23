# Queries_turnos.py
"""Consultas relacionadas con turnos horarios.

Provee las operaciones necesarias para listarlos, validar su existencia y
obtener disponibilidad por sala/fecha. Además incluye las consultas BI que
alimentan reportes de demanda de turnos."""

from db import fetch_all, fetch_one, execute

# === Operaciones base sobre turnos ==========================================
def query_listar_turnos():
    sql = """
        SELECT id_turno,
               TIME_FORMAT(hora_inicio, '%H:%i') AS hora_inicio,
               TIME_FORMAT(hora_fin, '%H:%i') AS hora_fin
        FROM turno
        ORDER BY hora_inicio
    """
    return fetch_all(sql)


def query_obtener_turno(id_turno):
    sql = """
        SELECT id_turno,
               TIME_FORMAT(hora_inicio, '%H:%i') AS hora_inicio,
               TIME_FORMAT(hora_fin, '%H:%i') AS hora_fin
        FROM turno
        WHERE id_turno = %s
        LIMIT 1
    """
    return fetch_one(sql, (id_turno,))


def query_turno_existe(id_turno):
    sql = """
        SELECT COUNT(*) as existe
        FROM turno
        WHERE id_turno = %s
    """
    result = fetch_one(sql, (id_turno,))
    return result['existe'] > 0 if result else False


def query_listar_turnos_disponibles(nombre_sala, edificio, fecha, id_reserva_excluir=None):
    if id_reserva_excluir:
        sql = """
            SELECT t.id_turno,
                   TIME_FORMAT(t.hora_inicio, '%H:%i') AS hora_inicio,
                   TIME_FORMAT(t.hora_fin, '%H:%i') AS hora_fin,
                   CASE
                       WHEN EXISTS (
                           SELECT 1
                           FROM reserva r
                           WHERE r.id_turno = t.id_turno
                             AND r.nombre_sala = %s
                             AND r.edificio = %s
                             AND r.fecha = %s
                             AND r.id_reserva != %s
                             AND r.estado IN ('activa', 'finalizada')
                       ) THEN 1
                       ELSE 0
                   END AS reservado
            FROM turno t
            ORDER BY t.hora_inicio
        """
        return fetch_all(sql, (nombre_sala, edificio, fecha, id_reserva_excluir))
    else:
        sql = """
            SELECT t.id_turno,
                   TIME_FORMAT(t.hora_inicio, '%H:%i') AS hora_inicio,
                   TIME_FORMAT(t.hora_fin, '%H:%i') AS hora_fin,
                   CASE
                       WHEN EXISTS (
                           SELECT 1
                           FROM reserva r
                           WHERE r.id_turno = t.id_turno
                             AND r.nombre_sala = %s
                             AND r.edificio = %s
                             AND r.fecha = %s
                             AND r.estado IN ('activa', 'finalizada')
                       ) THEN 1
                       ELSE 0
                   END AS reservado
            FROM turno t
            ORDER BY t.hora_inicio
        """
        return fetch_all(sql, (nombre_sala, edificio, fecha))


# === Consultas BI (popularidad y ranking de turnos) ==========================
def bi_query_turnos_demandados(limit=14, fecha_desde=None, fecha_hasta=None):
    # Si no te pasan fechas, usa un rango amplio para cubrir toda la historia
    fecha_desde = fecha_desde or "2000-01-01"
    fecha_hasta = fecha_hasta or "2030-12-31"

    try:
        limit_int = int(limit)
    except (TypeError, ValueError):
        limit_int = 14
    limit_int = max(1, limit_int)

    sql = """
        SELECT
            t.id_turno,
            TIME_FORMAT(t.hora_inicio, '%H:%i') AS hora_inicio,
            TIME_FORMAT(t.hora_fin, '%H:%i')   AS hora_fin,
            COUNT(*) AS cantidad
        FROM reserva r
        JOIN turno t ON t.id_turno = r.id_turno
        WHERE r.fecha BETWEEN %s AND %s
          AND r.estado NOT IN ('cancelada','eliminada')
        GROUP BY t.id_turno, t.hora_inicio, t.hora_fin
        ORDER BY cantidad DESC
        LIMIT %s
    """
    return fetch_all(sql, (fecha_desde, fecha_hasta, limit_int))


def bi_query_top_turnos_salas(top=1, fecha_desde=None, fecha_hasta=None, nombre_sala=None, edificio=None):
    fecha_desde = fecha_desde or "2000-01-01"
    fecha_hasta = fecha_hasta or "2030-12-31"
    # Normalizo el limit
    try:
        top_int = int(top)
    except (TypeError, ValueError):
        top_int = 1
    top_int = max(1, top_int)

    # Si no vienen filtros, uso '%' para que no filtren nada
    nombre_sala = nombre_sala if nombre_sala else '%'
    edificio = edificio if edificio else '%'

    sql = """
        WITH demandas AS (
        SELECT
            r.nombre_sala,
            r.edificio,
            TIME_FORMAT(t.hora_inicio, '%H:%i') AS hora_inicio,
            COUNT(*) AS reservas,
            ROW_NUMBER() OVER (
            PARTITION BY r.nombre_sala, r.edificio
            ORDER BY COUNT(*) DESC
            ) AS rn
        FROM reserva r
        JOIN turno t ON t.id_turno = r.id_turno
        WHERE r.fecha BETWEEN %s AND %s
          AND r.edificio LIKE %s
          AND r.nombre_sala LIKE %s
          AND r.estado <> 'eliminada'
        GROUP BY r.nombre_sala, r.edificio, t.hora_inicio
        )
        SELECT nombre_sala, edificio, hora_inicio, reservas
        FROM demandas
        WHERE rn between 1 and %s
        ORDER BY edificio, nombre_sala, reservas DESC;
    """
    return fetch_all(sql, (fecha_desde, fecha_hasta, edificio, nombre_sala, top_int))
