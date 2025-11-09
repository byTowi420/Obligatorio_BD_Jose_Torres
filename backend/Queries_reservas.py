# Queries_reservas.py
"""Consultas relacionadas con reservas y su ciclo de vida completo.

Reúne todas las operaciones del ABM (listados paginados, creación, edición,
cancelación, gestión de participantes y estados) que consumen los endpoints
Flask. Al final del archivo se incluyen las consultas BI utilizadas para
reportes históricos y métricas de uso."""

from db import fetch_all, fetch_one, execute


# === Operaciones ABM / gestión diaria de reservas ===========================
def query_listar_reservas(
    nombre_sala=None,
    edificio=None,
    fecha_desde=None,
    fecha_hasta=None,
    estado=None,
    limit=100,
    offset=0,
    sort_column="fecha",
    sort_direction="DESC",
):
    nombre_sala = nombre_sala if nombre_sala else '%'
    edificio = edificio if edificio else '%'
    fecha_desde = fecha_desde or "2000-01-01"
    fecha_hasta = fecha_hasta or "2030-12-31"
    estado = estado if estado else '%'

    sort_columns = {
        "id_reserva": "r.id_reserva",
        "nombre_sala": "r.nombre_sala",
        "edificio": "r.edificio",
        "fecha": "r.fecha",
        "hora_inicio": "t.hora_inicio",
        "estado": "r.estado",
    }
    sort_column_sql = sort_columns.get(sort_column, "r.fecha")
    sort_direction_sql = "ASC" if sort_direction and sort_direction.upper() == "ASC" else "DESC"

    sql = f""" 
        SELECT r.id_reserva, r.nombre_sala, r.edificio,
               DATE_FORMAT(r.fecha, '%d/%m/%Y') AS fecha, r.id_turno,
               TIME_FORMAT(t.hora_inicio, '%H:%i') AS hora_inicio,
               TIME_FORMAT(t.hora_fin, '%H:%i') AS hora_fin,
               r.estado
        FROM reserva r
        JOIN turno t ON r.id_turno = t.id_turno
        WHERE r.nombre_sala LIKE %s
          AND r.edificio LIKE %s
          AND r.fecha BETWEEN %s AND %s
          AND r.estado LIKE %s
        ORDER BY {sort_column_sql} {sort_direction_sql}, r.id_reserva DESC
        LIMIT %s OFFSET %s
    """
    return fetch_all(sql, (nombre_sala, edificio, fecha_desde, fecha_hasta, estado, limit, offset))


def query_listar_reservas_total(nombre_sala=None, edificio=None, fecha_desde=None, fecha_hasta=None, estado=None):
    nombre_sala = nombre_sala if nombre_sala else '%'
    edificio = edificio if edificio else '%'
    fecha_desde = fecha_desde or "2000-01-01"
    fecha_hasta = fecha_hasta or "2030-12-31"
    estado = estado if estado else '%'

    sql = """
        SELECT COUNT(*) AS total
        FROM reserva r
        WHERE r.nombre_sala LIKE %s
          AND r.edificio LIKE %s
          AND r.fecha BETWEEN %s AND %s
          AND r.estado LIKE %s
    """
    result = fetch_one(sql, (nombre_sala, edificio, fecha_desde, fecha_hasta, estado))
    return result["total"] if result else 0


def query_obtener_reserva(id_reserva):
    sql = """
        SELECT r.id_reserva, r.nombre_sala, r.edificio,
               DATE_FORMAT(r.fecha, '%Y-%m-%d') AS fecha, r.id_turno,
               TIME_FORMAT(t.hora_inicio, '%H:%i') AS hora_inicio,
               TIME_FORMAT(t.hora_fin, '%H:%i') AS hora_fin,
               r.estado
        FROM reserva r
        JOIN turno t ON r.id_turno = t.id_turno
        WHERE r.id_reserva = %s
    """
    return fetch_one(sql, (id_reserva,))


def query_listar_reservas_participante(ci_participante, limit=100, offset=0):
    limit = max(1, int(limit or 100))
    offset = max(0, int(offset or 0))

    sql = """
        SELECT
            r.id_reserva,
            r.nombre_sala,
            r.edificio,
            r.fecha,
            DATE_FORMAT(r.fecha, '%Y-%m-%d') AS fecha_iso,
            DATE_FORMAT(r.fecha, '%d/%m/%Y') AS fecha_legible,
            r.estado,
            r.id_turno,
            TIME_FORMAT(t.hora_inicio, '%H:%i') AS hora_inicio,
            TIME_FORMAT(t.hora_fin, '%H:%i') AS hora_fin,
            s.capacidad,
            s.tipo_sala,
            (
                SELECT COUNT(*)
                FROM reserva_participante rp2
                WHERE rp2.id_reserva = r.id_reserva
                  AND rp2.eliminada = 0
            ) AS participantes,
            rp_usuario.rol AS rol_usuario
        FROM reserva r
        JOIN turno t ON t.id_turno = r.id_turno
        JOIN sala s ON s.nombre_sala = r.nombre_sala AND s.edificio = r.edificio
        JOIN reserva_participante rp_usuario
            ON rp_usuario.id_reserva = r.id_reserva
           AND rp_usuario.ci_participante = %s
           AND rp_usuario.eliminada = 0
        WHERE r.estado <> 'eliminada'
        ORDER BY r.fecha DESC, t.hora_inicio DESC, r.id_reserva DESC
        LIMIT %s OFFSET %s
    """
    return fetch_all(sql, (ci_participante, limit, offset))


def query_crear_reserva_abm(nombre_sala, edificio, fecha, id_turno, estado='activa'):
    sql = """
        INSERT INTO reserva (nombre_sala, edificio, fecha, id_turno, estado)
        VALUES (%s, %s, %s, %s, %s)
    """
    return execute(sql, (nombre_sala, edificio, fecha, id_turno, estado))


def query_actualizar_reserva(id_reserva, nombre_sala, edificio, fecha, id_turno, estado):
    sql = """
        UPDATE reserva
        SET nombre_sala = %s, edificio = %s, fecha = %s, id_turno = %s, estado = %s
        WHERE id_reserva = %s
    """
    return execute(sql, (nombre_sala, edificio, fecha, id_turno, estado, id_reserva))


def query_actualizar_estado_reserva(id_reserva, estado):
    sql = """
        UPDATE reserva
        SET estado = %s
        WHERE id_reserva = %s
    """
    return execute(sql, (estado, id_reserva))


def query_eliminar_participantes_reserva(id_reserva):
    sql = """
        UPDATE reserva_participante
        SET eliminada = 1
        WHERE id_reserva = %s
          AND eliminada = 0
    """
    return execute(sql, (id_reserva,))


def query_eliminar_reserva(id_reserva):
    sql = """
        DELETE FROM reserva
        WHERE id_reserva = %s
    """
    return execute(sql, (id_reserva,))


def query_finalizar_reservas_vencidas():
    sql = """
        UPDATE reserva r
        JOIN turno t ON t.id_turno = r.id_turno
        SET r.estado = 'finalizada'
        WHERE r.estado = 'activa'
          AND (
              r.fecha < CURDATE()
              OR (r.fecha = CURDATE() AND TIME(t.hora_fin) <= CURTIME())
          )
    """
    return execute(sql)


def query_reserva_tiene_rol(id_reserva, rol):
    sql = """
        SELECT COUNT(*) AS total
        FROM reserva_participante
        WHERE id_reserva = %s
          AND rol = %s
          AND eliminada = 0
    """
    result = fetch_one(sql, (id_reserva, rol))
    return bool(result and result.get("total", 0) > 0)


def query_obtener_reserva_participante(id_reserva, ci_participante):
    sql = """
        SELECT ci_participante, rol
        FROM reserva_participante
        WHERE id_reserva = %s
          AND ci_participante = %s
          AND eliminada = 0
        LIMIT 1
    """
    return fetch_one(sql, (id_reserva, ci_participante))


def query_reserva_incluye_participante(id_reserva, ci_participante):
    sql = """
        SELECT COUNT(*) AS total
        FROM reserva_participante
        WHERE id_reserva = %s
          AND ci_participante = %s
          AND eliminada = 0
    """
    result = fetch_one(sql, (id_reserva, ci_participante))
    return bool(result and result.get("total", 0) > 0)


def query_obtener_estado_reserva(id_reserva):
    sql = """
        SELECT estado
        FROM reserva
        WHERE id_reserva = %s
    """
    result = fetch_one(sql, (id_reserva,))
    return result['estado'] if result else None


def query_reservas_por_turno(edificio, fecha, id_turno):
    sql = """
        SELECT id_reserva,
               nombre_sala,
               estado
        FROM reserva
        WHERE edificio = %s
          AND fecha = %s
          AND id_turno = %s
          AND estado NOT IN ('cancelada','eliminada')
    """
    return fetch_all(sql, (edificio, fecha, id_turno))


def query_obtener_reserva_por_slot(nombre_sala, edificio, fecha, id_turno):
    sql = """
        SELECT id_reserva
        FROM reserva
        WHERE nombre_sala = %s
          AND edificio = %s
          AND fecha = %s
          AND id_turno = %s
          AND estado NOT IN ('cancelada','eliminada')
        LIMIT 1
    """
    return fetch_one(sql, (nombre_sala, edificio, fecha, id_turno))


# === Consultas BI (reportes históricos/métricas) ============================
def bi_query_reservas_carrera_facultad(limit=20, fecha_desde=None, fecha_hasta=None, nombre_programa=None, facultad=None):
    # Si no te pasan fechas, usa un rango amplio para cubrir toda la historia
    fecha_desde = fecha_desde or "2000-01-01"
    fecha_hasta = fecha_hasta or "2030-12-31"

    try:
        limit_int = int(limit)
    except (TypeError, ValueError):
        limit_int = 20
    limit_int = max(1, limit_int)
    # Si no vienen filtros, uso '%' para que no filtren nada
    nombre_programa = nombre_programa if nombre_programa else '%'
    facultad = facultad if facultad else '%'

    sql = """
        SELECT pa.nombre_programa, f.nombre AS facultad, COUNT(r.id_reserva) AS reservas
        FROM reserva r
        JOIN reserva_participante rp ON rp.id_reserva = r.id_reserva
        JOIN participante_programa_academico ppa ON ppa.ci_participante = rp.ci_participante
        JOIN programa_academico pa ON pa.nombre_programa = ppa.nombre_programa
        JOIN facultad f ON f.id_facultad = pa.id_facultad
        WHERE r.fecha between %s and %s
          AND pa.nombre_programa like %s
          AND f.nombre like %s
          AND r.estado <> 'eliminada'
          AND rp.eliminada = 0
        GROUP BY pa.nombre_programa, f.nombre
        ORDER BY reservas DESC
        LIMIT %s;
    """
    return fetch_all(sql, (fecha_desde, fecha_hasta, nombre_programa,facultad, limit_int))


def bi_query_reservas_asistencias_rol_tipo(fecha_desde=None, fecha_hasta=None):
    # Si no te pasan fechas, usa un rango amplio para cubrir toda la historia
    fecha_desde = fecha_desde or "2000-01-01"
    fecha_hasta = fecha_hasta or "2030-12-31"

    sql = """
        SELECT ppa.rol,
            pa.tipo,
            COUNT(DISTINCT r.id_reserva) AS reservas,
            SUM(CASE WHEN rp.asistencia THEN 1 ELSE 0 END) AS asistencias
        FROM reserva r
                JOIN reserva_participante rp ON rp.id_reserva = r.id_reserva
                JOIN participante_programa_academico ppa ON ppa.ci_participante = rp.ci_participante
                JOIN programa_academico pa ON pa.nombre_programa = ppa.nombre_programa
        where r.fecha between %s and %s
          AND r.estado <> 'eliminada'
          AND rp.eliminada = 0
        GROUP BY ppa.rol, pa.tipo
        ORDER BY reservas DESC;
    """
    return fetch_all(sql, (fecha_desde, fecha_hasta))


def bi_query_reservas_ratio_uso(fecha_desde=None, fecha_hasta=None):
    # Si no te pasan fechas, usa un rango amplio para cubrir toda la historia
    fecha_desde = fecha_desde or "2000-01-01"
    fecha_hasta = fecha_hasta or "2030-12-31"

    sql = """
        SELECT
            ROUND(100 * AVG(CASE WHEN r.estado IN ('finalizada','activa') THEN 1 ELSE 0 END), 2) AS pct_utilizadas,
            ROUND(100 * AVG(CASE WHEN r.estado IN ('cancelada','sin asistencia') THEN 1 ELSE 0 END), 2) AS pct_no_utilizadas
        FROM reserva r
        where r.fecha between %s and %s
          AND r.estado <> 'eliminada';
    """
    return fetch_all(sql, (fecha_desde, fecha_hasta))


def bi_query_historial_reservas_participante(
    limit=20,
    ci=None,
    nombre=None,
    apellido=None,
    fecha_desde=None,
    fecha_hasta=None,
    offset=0,
    sort_column="fecha",
    sort_direction="DESC",
):
    # Si no te pasan fechas, usa un rango amplio para cubrir toda la historia
    fecha_desde = fecha_desde or "2000-01-01"
    fecha_hasta = fecha_hasta or "2030-12-31"

    # Normalizo el limit
    try:
        limit_int = int(limit)
    except (TypeError, ValueError):
        limit_int = 20
    limit_int = max(1, limit_int)

    # Si no vienen filtros, uso '%' para que no filtren nada
    ci = ci if ci else '%'
    nombre = nombre if nombre else '%'
    apellido = apellido if apellido else '%'

    sort_columns = {
        "ci": "p.ci",
        "nombre": "p.nombre",
        "apellido": "p.apellido",
        "asistencia": "rp.asistencia",
        "id_reserva": "r.id_reserva",
        "fecha": "r.fecha",
        "hora_inicio": "t.hora_inicio",
        "nombre_sala": "r.nombre_sala",
        "edificio": "r.edificio",
        "estado": "r.estado",
    }
    sort_column_sql = sort_columns.get(sort_column, "r.fecha")
    sort_direction_sql = "ASC" if sort_direction and sort_direction.upper() == "ASC" else "DESC"

    sql = f"""
        SELECT
            p.ci, p.nombre, p.apellido,
            rp.asistencia,
            r.id_reserva,
            DATE_FORMAT(r.fecha, '%d %b %Y') AS fecha,
            TIME_FORMAT(t.hora_inicio, '%H:%i') AS hora_inicio,   -- << agregado
            r.nombre_sala, r.edificio, r.estado
        FROM reserva_participante rp
        JOIN reserva r      ON rp.id_reserva = r.id_reserva
        JOIN turno t        ON t.id_turno = r.id_turno           -- << agregado
        JOIN participante p ON rp.ci_participante = p.ci
        WHERE p.ci LIKE %s
          AND p.nombre  LIKE %s
          AND p.apellido LIKE %s
          AND r.fecha BETWEEN %s AND %s
          AND r.estado <> 'eliminada'
          AND rp.eliminada = 0
        ORDER BY {sort_column_sql} {sort_direction_sql}, r.id_reserva DESC
        LIMIT %s OFFSET %s;
    """
    return fetch_all(sql, (ci, nombre, apellido, fecha_desde, fecha_hasta, limit_int, offset))


def bi_query_historial_reservas_participante_total(ci=None, nombre=None, apellido=None, fecha_desde=None, fecha_hasta=None):
    fecha_desde = fecha_desde or "2000-01-01"
    fecha_hasta = fecha_hasta or "2030-12-31"
    ci = ci if ci else '%'
    nombre = nombre if nombre else '%'
    apellido = apellido if apellido else '%'

    sql = """
        SELECT COUNT(*) AS total
        FROM reserva_participante rp
        JOIN reserva r      ON rp.id_reserva = r.id_reserva
        JOIN participante p ON rp.ci_participante = p.ci
        WHERE p.ci LIKE %s
          AND p.nombre  LIKE %s
          AND p.apellido LIKE %s
          AND r.fecha BETWEEN %s AND %s
          AND r.estado <> 'eliminada'
          AND rp.eliminada = 0
    """
    result = fetch_one(sql, (ci, nombre, apellido, fecha_desde, fecha_hasta))
    return result["total"] if result else 0


def bi_crear_reserva(nombre_sala, edificio, fecha, id_turno, estado="activa"):
    # Inserta respetando tu UNIQUE (nombre_sala, edificio, fecha, id_turno)
    return execute("""
        INSERT INTO reserva (nombre_sala, edificio, fecha, id_turno, estado)
        VALUES (%s, %s, %s, %s, %s)
    """, (nombre_sala, edificio, fecha, id_turno, estado))
