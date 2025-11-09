# Queries_sanciones.py
"""Consultas relacionadas con sanciones aplicadas a participantes.

Agrupa el ABM completo (listado con filtros, altas/bajas y validaciones) y la
información auxiliar para verificar si alguien está sancionado. Al final se
incluyen las consultas BI que soportan reportes de sanciones históricas."""

from db import fetch_all, fetch_one, execute

# === ABM de sanciones =======================================================
def query_listar_sanciones_abm(
    ci_participante=None,
    nombre=None,
    apellido=None,
    fecha_desde=None,
    fecha_hasta=None,
    limit=50,
    offset=0,
    sort_column="fecha_inicio",
    sort_direction="DESC",
):
    ci_participante = ci_participante if ci_participante else '%'
    nombre = nombre if nombre else '%'
    apellido = apellido if apellido else '%'
    fecha_desde = fecha_desde or "2000-01-01"
    fecha_hasta = fecha_hasta or "2030-12-31"

    sort_columns = {
        "ci_participante": "sp.ci_participante",
        "nombre": "p.nombre",
        "apellido": "p.apellido",
        "fecha_inicio": "sp.fecha_inicio",
        "fecha_fin": "sp.fecha_fin",
    }
    sort_column_sql = sort_columns.get(sort_column, "sp.fecha_inicio")
    sort_direction_sql = "ASC" if sort_direction and sort_direction.upper() == "ASC" else "DESC"

    sql = f"""
        SELECT sp.ci_participante,
               p.nombre,
               p.apellido,
               DATE_FORMAT(sp.fecha_inicio, '%Y-%m-%d') AS fecha_inicio,
               DATE_FORMAT(sp.fecha_fin, '%Y-%m-%d') AS fecha_fin
        FROM sancion_participante sp
        JOIN participante p ON sp.ci_participante = p.ci
        WHERE sp.ci_participante LIKE %s
          AND p.nombre LIKE %s
          AND p.apellido LIKE %s
          AND sp.fecha_inicio <= %s
          AND sp.fecha_fin >= %s
          AND sp.eliminada = 0
          AND p.eliminada = 0
        ORDER BY {sort_column_sql} {sort_direction_sql}, sp.fecha_inicio DESC, sp.fecha_fin DESC
        LIMIT %s OFFSET %s
    """
    return fetch_all(sql, (ci_participante, nombre, apellido, fecha_hasta, fecha_desde, limit, offset))


def query_listar_sanciones_abm_total(ci_participante=None, nombre=None, apellido=None, fecha_desde=None, fecha_hasta=None):
    ci_participante = ci_participante if ci_participante else '%'
    nombre = nombre if nombre else '%'
    apellido = apellido if apellido else '%'
    fecha_desde = fecha_desde or "2000-01-01"
    fecha_hasta = fecha_hasta or "2030-12-31"

    sql = """
        SELECT COUNT(*) AS total
        FROM sancion_participante sp
        JOIN participante p ON sp.ci_participante = p.ci
        WHERE sp.ci_participante LIKE %s
          AND p.nombre LIKE %s
          AND p.apellido LIKE %s
          AND sp.fecha_inicio <= %s
          AND sp.fecha_fin >= %s
          AND sp.eliminada = 0
          AND p.eliminada = 0
    """
    result = fetch_one(sql, (ci_participante, nombre, apellido, fecha_hasta, fecha_desde))
    return result["total"] if result else 0


def query_obtener_sancion(ci_participante, fecha_inicio, fecha_fin):
    sql = """
        SELECT sp.ci_participante, p.nombre, p.apellido,
               sp.fecha_inicio, sp.fecha_fin
        FROM sancion_participante sp
        JOIN participante p ON sp.ci_participante = p.ci
        WHERE sp.ci_participante = %s
          AND sp.fecha_inicio = %s
          AND sp.fecha_fin = %s
          AND sp.eliminada = 0
          AND p.eliminada = 0
    """
    return fetch_one(sql, (ci_participante, fecha_inicio, fecha_fin))


def query_crear_sancion(ci_participante, fecha_inicio, fecha_fin):
    sql = """
        INSERT INTO sancion_participante (ci_participante, fecha_inicio, fecha_fin)
        VALUES (%s, %s, %s)
    """
    return execute(sql, (ci_participante, fecha_inicio, fecha_fin))


def query_actualizar_sancion(ci_old, fecha_inicio_old, fecha_fin_old, ci_new, fecha_inicio_new, fecha_fin_new):
    sql = """
        UPDATE sancion_participante
        SET ci_participante = %s, fecha_inicio = %s, fecha_fin = %s
        WHERE ci_participante = %s
          AND fecha_inicio = %s
          AND fecha_fin = %s
          AND eliminada = 0
    """
    return execute(sql, (ci_new, fecha_inicio_new, fecha_fin_new, ci_old, fecha_inicio_old, fecha_fin_old))


def query_eliminar_sancion(ci_participante, fecha_inicio, fecha_fin):
    sql = """
        UPDATE sancion_participante
        SET eliminada = 1
        WHERE ci_participante = %s
          AND fecha_inicio = %s
          AND fecha_fin = %s
          AND eliminada = 0
    """
    return execute(sql, (ci_participante, fecha_inicio, fecha_fin))


def query_participante_sancionado(ci):
    sql = """
        SELECT COUNT(*) as count
        FROM sancion_participante
        WHERE ci_participante = %s
          AND eliminada = 0
          AND CURDATE() BETWEEN fecha_inicio AND fecha_fin
    """
    result = fetch_one(sql, (ci,))
    return result and result.get('count', 0) > 0


# === Consultas BI (tableros y métricas de sanciones) ========================
def bi_query_sanciones_rol_tipo(fecha_desde=None, fecha_hasta=None):
    # Si no te pasan fechas, usa un rango amplio para cubrir toda la historia
    fecha_desde = fecha_desde or "2000-01-01"
    fecha_hasta = fecha_hasta or "2030-12-31"

    sql = """
        SELECT 
            ppa.rol,
            pa.tipo,
            COUNT(*) AS sanciones
        FROM sancion_participante s
        JOIN participante_programa_academico ppa 
            ON ppa.ci_participante = s.ci_participante
        JOIN programa_academico pa 
            ON pa.nombre_programa = ppa.nombre_programa
        JOIN participante p
            ON p.ci = s.ci_participante
        WHERE 
            s.fecha_inicio <= %(hasta)s
            AND s.fecha_fin >= %(desde)s
            AND s.eliminada = 0
            AND p.eliminada = 0
        GROUP BY ppa.rol, pa.tipo
        ORDER BY sanciones DESC;
    """
    return fetch_all(sql, {"desde": fecha_desde, "hasta": fecha_hasta})


def bi_query_historial_sanciones_participante(
    top=1,
    fecha_desde=None,
    fecha_hasta=None,
    ci=None,
    nombre=None,
    apellido=None,
    offset=0,
    sort_column="fecha_fin",
    sort_direction="DESC",
):
    fecha_desde = fecha_desde or "2000-01-01"
    fecha_hasta = fecha_hasta or "2030-12-31"
    # Normalizo el limit
    try:
        top_int = int(top)
    except (TypeError, ValueError):
        top_int = 1
    top_int = max(1, top_int)

    # Si no vienen filtros, uso '%' para que no filtren nada
    ci = ci if ci else '%'
    nombre = nombre if nombre else '%'
    apellido = apellido if apellido else '%'

    sort_columns = {
        "ci": "p.ci",
        "nombre": "p.nombre",
        "apellido": "p.apellido",
        "fecha_inicio": "sp.fecha_inicio",
        "fecha_fin": "sp.fecha_fin",
    }
    sort_column_sql = sort_columns.get(sort_column, "sp.fecha_fin")
    sort_direction_sql = "ASC" if sort_direction and sort_direction.upper() == "ASC" else "DESC"

    sql = f"""
        SELECT p.ci, p.nombre, p.apellido, DATE_FORMAT(sp.fecha_inicio, '%d %b %Y') AS fecha_inicio, DATE_FORMAT(sp.fecha_fin, '%d %b %Y') AS fecha_fin from participante p
        join sancion_participante sp on p.ci = sp.ci_participante
        WHERE sp.fecha_inicio BETWEEN %s AND %s
          AND p.ci LIKE %s
          AND p.nombre LIKE %s
          AND p.apellido LIKE %s
          AND sp.eliminada = 0
          AND p.eliminada = 0
        ORDER BY {sort_column_sql} {sort_direction_sql}, sp.fecha_fin DESC, sp.fecha_inicio DESC
        LIMIT %s OFFSET %s;
    """
    return fetch_all(sql, (fecha_desde, fecha_hasta, ci, nombre, apellido, top_int, offset))


def bi_query_historial_sanciones_participante_total(fecha_desde=None, fecha_hasta=None, ci=None, nombre=None, apellido=None):
    fecha_desde = fecha_desde or "2000-01-01"
    fecha_hasta = fecha_hasta or "2030-12-31"
    ci = ci if ci else '%'
    nombre = nombre if nombre else '%'
    apellido = apellido if apellido else '%'

    sql = """
        SELECT COUNT(*) AS total
        FROM sancion_participante sp
        JOIN participante p ON p.ci = sp.ci_participante
        WHERE sp.fecha_inicio BETWEEN %s AND %s
          AND p.ci LIKE %s
          AND p.nombre LIKE %s
          AND p.apellido LIKE %s
          AND sp.eliminada = 0
          AND p.eliminada = 0
    """
    result = fetch_one(sql, (fecha_desde, fecha_hasta, ci, nombre, apellido))
    return result["total"] if result else 0
