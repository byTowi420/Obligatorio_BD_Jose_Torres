# Queries_participantes.py
"""Consultas relacionadas con participantes, tanto dentro de reservas como en el
ABM dedicado. Incluye utilidades para validar existencia, obtener catálogos
para formularios y exponer la información que consumen los reportes BI."""

from db import fetch_all, fetch_one, execute, ROLE_AUTH


# === Participantes dentro de una reserva ====================================
def query_listar_participantes_reserva(id_reserva):
    sql = """
        SELECT rp.ci_participante AS ci,
               p.nombre,
               p.apellido,
               p.email,
               CAST(rp.asistencia AS UNSIGNED) AS asistencia,
               rp.rol,
               DATE_FORMAT(rp.fecha_solicitud_reserva, '%Y-%m-%dT%H:%i:%S') AS fecha_solicitud_reserva,
                CASE
                    WHEN EXISTS (
                        SELECT 1
                        FROM sancion_participante sp
                        WHERE sp.ci_participante = p.ci
                          AND sp.eliminada = 0
                          AND CURDATE() BETWEEN sp.fecha_inicio AND sp.fecha_fin
                    ) THEN 1
                    ELSE 0
                END AS sancionado,
               CASE
                   WHEN compat.es_docente = 1 THEN 'docente'
                   WHEN compat.es_posgrado = 1 THEN 'posgrado'
                   ELSE 'libre'
               END AS tipo_sala_admite
        FROM reserva_participante rp
        JOIN participante p ON rp.ci_participante = p.ci
        LEFT JOIN (
            SELECT
                ppa.ci_participante,
                MAX(CASE WHEN ppa.rol = 'docente' THEN 1 ELSE 0 END) AS es_docente,
                MAX(CASE WHEN pa.tipo = 'posgrado' THEN 1 ELSE 0 END) AS es_posgrado
            FROM participante_programa_academico ppa
            JOIN programa_academico pa ON pa.nombre_programa = ppa.nombre_programa
            GROUP BY ppa.ci_participante
        ) AS compat ON compat.ci_participante = p.ci
        WHERE rp.id_reserva = %s
          AND rp.eliminada = 0
          AND p.eliminada = 0
        ORDER BY p.apellido, p.nombre
    """
    return fetch_all(sql, (id_reserva,))


def query_agregar_participante_reserva(id_reserva, ci_participante, rol="participante"):
    sql = """
        INSERT INTO reserva_participante (ci_participante, id_reserva, rol, asistencia)
        VALUES (%s, %s, %s, FALSE)
        ON DUPLICATE KEY UPDATE
            eliminada = 0,
            rol = VALUES(rol),
            asistencia = FALSE,
            fecha_solicitud_reserva = CURRENT_TIMESTAMP
    """
    return execute(sql, (ci_participante, id_reserva, rol))


def query_eliminar_participante_reserva(id_reserva, ci_participante):
    sql = """
        UPDATE reserva_participante
        SET eliminada = 1
        WHERE id_reserva = %s
          AND ci_participante = %s
          AND eliminada = 0
    """
    return execute(sql, (id_reserva, ci_participante))


def query_actualizar_asistencia(id_reserva, ci_participante, asistencia):
    sql = """
        UPDATE reserva_participante
        SET asistencia = %s
        WHERE id_reserva = %s
          AND ci_participante = %s
          AND eliminada = 0
    """
    return execute(sql, (asistencia, id_reserva, ci_participante))


def query_listar_participantes_disponibles(id_reserva, busqueda=None):
    filtro_busqueda = None
    if busqueda and busqueda.strip():
        filtro_busqueda = f"%{busqueda.strip()}%"

    sql = """
        SELECT p.ci,
               p.nombre,
               p.apellido,
               p.email,
                CASE
                    WHEN EXISTS (
                        SELECT 1
                        FROM sancion_participante sp
                        WHERE sp.ci_participante = p.ci
                          AND sp.eliminada = 0
                          AND CURDATE() BETWEEN sp.fecha_inicio AND sp.fecha_fin
                    ) THEN 1
                    ELSE 0
                END AS sancionado,
               CASE
                   WHEN compat.es_docente = 1 THEN 'docente'
                   WHEN compat.es_posgrado = 1 THEN 'posgrado'
                   ELSE 'libre'
               END AS tipo_sala_admite
        FROM participante p
        LEFT JOIN (
            SELECT
                ppa.ci_participante,
                MAX(CASE WHEN ppa.rol = 'docente' THEN 1 ELSE 0 END) AS es_docente,
                MAX(CASE WHEN pa.tipo = 'posgrado' THEN 1 ELSE 0 END) AS es_posgrado
            FROM participante_programa_academico ppa
            JOIN programa_academico pa ON pa.nombre_programa = ppa.nombre_programa
            GROUP BY ppa.ci_participante
        ) AS compat ON compat.ci_participante = p.ci
        WHERE p.eliminada = 0
          AND p.ci NOT IN (
            SELECT rp.ci_participante
            FROM reserva_participante rp
            WHERE rp.id_reserva = %s
              AND rp.eliminada = 0
        )
        {busqueda_condicion}
        ORDER BY p.nombre, p.apellido
    """
    busqueda_condicion = ""
    params = [id_reserva]
    if filtro_busqueda:
        busqueda_condicion = " AND (p.ci LIKE %s OR p.nombre LIKE %s OR p.apellido LIKE %s OR p.email LIKE %s)"
        params.extend([filtro_busqueda, filtro_busqueda, filtro_busqueda, filtro_busqueda])
    sql = sql.format(busqueda_condicion=busqueda_condicion)
    return fetch_all(sql, tuple(params))



# === ABM de participantes (catálogo y CRUD) =================================
def query_listar_participantes_abm(nombre=None, apellido=None, solo_eliminadas=False):
    nombre = nombre if nombre else '%'
    apellido = apellido if apellido else '%'
    eliminada_flag = 1 if solo_eliminadas else 0

    sql = """
        SELECT p.ci, p.nombre, p.apellido, p.email
        FROM participante p
        WHERE p.nombre LIKE %s
          AND p.apellido LIKE %s
          AND p.eliminada = %s
        ORDER BY p.apellido, p.nombre
    """
    return fetch_all(sql, (nombre, apellido, eliminada_flag))


def query_obtener_participante(ci):
    sql = """
        SELECT ci, nombre, apellido, email
        FROM participante
        WHERE ci = %s AND eliminada = 0
    """
    return fetch_one(sql, (ci,))


def query_crear_participante(ci, nombre, apellido, email):
    sql = """
        INSERT INTO participante (ci, nombre, apellido, email)
        VALUES (%s, %s, %s, %s)
    """
    return execute(sql, (ci, nombre, apellido, email))


def query_actualizar_participante(ci, nombre, apellido, email):
    sql = """
        UPDATE participante
        SET nombre = %s, apellido = %s, email = %s
        WHERE ci = %s AND eliminada = 0
    """
    return execute(sql, (nombre, apellido, email, ci))


def query_eliminar_participante(ci):
    sql = """
        UPDATE participante
        SET eliminada = 1
        WHERE ci = %s AND eliminada = 0
    """
    return execute(sql, (ci,))


def query_reactivar_participante(ci):
    sql = """
        UPDATE participante
        SET eliminada = 0
        WHERE ci = %s AND eliminada = 1
    """
    return execute(sql, (ci,))



# === Utilidades para autenticación/catálogos adicionales ====================
def query_login_obtener(correo):
    sql = "SELECT correo, contrasenia, rango FROM login WHERE correo = %s"
    return fetch_one(sql, (correo,), role=ROLE_AUTH)


def query_participante_existe(ci):
    sql = "SELECT COUNT(*) as count FROM participante WHERE ci = %s AND eliminada = 0"
    result = fetch_one(sql, (ci,))
    return result and result.get('count', 0) > 0


def query_obtener_participantes_reserva(id_reserva):
    sql = """
        SELECT ci_participante
        FROM reserva_participante
        WHERE id_reserva = %s
          AND eliminada = 0
    """
    return fetch_all(sql, (id_reserva,))


def query_listar_participantes_dropdown():
    sql = """
        SELECT ci, nombre, apellido
        FROM participante
        WHERE eliminada = 0
        ORDER BY apellido, nombre
    """
    return fetch_all(sql)


def query_participante_por_correo(correo):
    sql = """
        SELECT p.ci,
               p.nombre,
               p.apellido,
               p.email,
                CASE
                    WHEN EXISTS (
                        SELECT 1
                        FROM sancion_participante sp
                        WHERE sp.ci_participante = p.ci
                          AND sp.eliminada = 0
                          AND CURDATE() BETWEEN sp.fecha_inicio AND sp.fecha_fin
                    ) THEN 1
                    ELSE 0
                END AS sancionado,
               CASE
                   WHEN compat.es_docente = 1 THEN 'docente'
                   WHEN compat.es_posgrado = 1 THEN 'posgrado'
                   ELSE 'libre'
               END AS tipo_sala_admite
        FROM participante p
        LEFT JOIN (
            SELECT
                ppa.ci_participante,
                MAX(CASE WHEN ppa.rol = 'docente' THEN 1 ELSE 0 END) AS es_docente,
                MAX(CASE WHEN pa.tipo = 'posgrado' THEN 1 ELSE 0 END) AS es_posgrado
            FROM participante_programa_academico ppa
            JOIN programa_academico pa ON pa.nombre_programa = ppa.nombre_programa
            GROUP BY ppa.ci_participante
        ) AS compat ON compat.ci_participante = p.ci
        WHERE p.email = %s AND p.eliminada = 0
    """
    return fetch_one(sql, (correo,))


def query_listar_participantes_detallado(busqueda=None):
    base_sql = """
        SELECT p.ci,
               p.nombre,
               p.apellido,
               p.email,
               CASE
                   WHEN EXISTS (
                       SELECT 1
                       FROM sancion_participante sp
                       WHERE sp.ci_participante = p.ci
                          AND sp.eliminada = 0
                          AND CURDATE() BETWEEN sp.fecha_inicio AND sp.fecha_fin
                   ) THEN 1
                   ELSE 0
               END AS sancionado,
               CASE
                   WHEN compat.es_docente = 1 THEN 'docente'
                   WHEN compat.es_posgrado = 1 THEN 'posgrado'
                   ELSE 'libre'
               END AS tipo_sala_admite
        FROM participante p
        LEFT JOIN (
            SELECT
                ppa.ci_participante,
                MAX(CASE WHEN ppa.rol = 'docente' THEN 1 ELSE 0 END) AS es_docente,
                MAX(CASE WHEN pa.tipo = 'posgrado' THEN 1 ELSE 0 END) AS es_posgrado
            FROM participante_programa_academico ppa
            JOIN programa_academico pa ON pa.nombre_programa = ppa.nombre_programa
            GROUP BY ppa.ci_participante
        ) AS compat ON compat.ci_participante = p.ci
        WHERE p.eliminada = 0
    """
    params = ()
    if busqueda:
        pattern = f"%{busqueda.lower()}%"
        base_sql += """
          AND (
               LOWER(p.nombre) LIKE %s
            OR LOWER(p.apellido) LIKE %s
            OR LOWER(p.ci) LIKE %s
            OR LOWER(p.email) LIKE %s
          )
        """
        params = (pattern, pattern, pattern, pattern)
    base_sql += """
        ORDER BY p.apellido, p.nombre
    """
    return fetch_all(base_sql, params)


def query_participantes_detalle_por_ci(ci_list):
    if not ci_list:
        return []
    placeholders = ", ".join(["%s"] * len(ci_list))
    sql = f"""
        SELECT p.ci,
               p.nombre,
               p.apellido,
               p.email,
               CASE
                   WHEN EXISTS (
                       SELECT 1
                       FROM sancion_participante sp
                       WHERE sp.ci_participante = p.ci
                          AND sp.eliminada = 0
                          AND CURDATE() BETWEEN sp.fecha_inicio AND sp.fecha_fin
                   ) THEN 1
                   ELSE 0
               END AS sancionado,
               CASE
                   WHEN compat.es_docente = 1 THEN 'docente'
                   WHEN compat.es_posgrado = 1 THEN 'posgrado'
                   ELSE 'libre'
               END AS tipo_sala_admite
        FROM participante p
        LEFT JOIN (
            SELECT
                ppa.ci_participante,
                MAX(CASE WHEN ppa.rol = 'docente' THEN 1 ELSE 0 END) AS es_docente,
                MAX(CASE WHEN pa.tipo = 'posgrado' THEN 1 ELSE 0 END) AS es_posgrado
            FROM participante_programa_academico ppa
            JOIN programa_academico pa ON pa.nombre_programa = ppa.nombre_programa
            GROUP BY ppa.ci_participante
        ) AS compat ON compat.ci_participante = p.ci
        WHERE p.eliminada = 0
          AND p.ci IN ({placeholders})
    """
    return fetch_all(sql, tuple(ci_list))


# === Consultas BI (ranking y métricas por participante) =====================
def bi_query_promedio_participantes_salas(limit=20, fecha_desde=None, fecha_hasta=None):
    # Si no te pasan fechas, usa un rango amplio para cubrir toda la historia
    fecha_desde = fecha_desde or "2000-01-01"
    fecha_hasta = fecha_hasta or "2030-12-31"

    try:
        limit_int = int(limit)
    except (TypeError, ValueError):
        limit_int = 20
    limit_int = max(1, limit_int)

    sql = """
        SELECT r.nombre_sala, r.edificio, AVG(cnt.cant) AS promedio_participantes
        FROM reserva r
            JOIN (
        SELECT id_reserva, COUNT(*) AS cant
        FROM reserva_participante
        WHERE eliminada = 0
        GROUP BY id_reserva
        ) cnt ON cnt.id_reserva = r.id_reserva
        where r.fecha between %s and %s
          AND r.estado <> 'eliminada'
        GROUP BY r.nombre_sala, r.edificio
        ORDER BY promedio_participantes DESC
        LIMIT %s;
    """
    return fetch_all(sql, (fecha_desde, fecha_hasta, limit_int))


def bi_query_participantes_top(limit=10, fecha_desde=None, fecha_hasta=None):
    # Si no te pasan fechas, usa un rango amplio para cubrir toda la historia
    fecha_desde = fecha_desde or "2000-01-01"
    fecha_hasta = fecha_hasta or "2030-12-31"

    try:
        limit_int = int(limit)
    except (TypeError, ValueError):
        limit_int = 10
    limit_int = max(1, limit_int)

    sql = """
        SELECT rp.ci_participante, p.nombre, p.apellido, COUNT(*) AS reservas_con_asistencia
        FROM reserva_participante rp
                JOIN participante p ON p.ci = rp.ci_participante
                JOIN reserva r ON r.id_reserva = rp.id_reserva
        WHERE rp.asistencia = TRUE
          AND rp.eliminada = 0
          AND r.estado <> 'eliminada'
          AND r.fecha between %s and %s
        GROUP BY rp.ci_participante, p.nombre, p.apellido
        ORDER BY reservas_con_asistencia DESC
        LIMIT %s;
    """
    return fetch_all(sql, (fecha_desde, fecha_hasta, limit_int))
