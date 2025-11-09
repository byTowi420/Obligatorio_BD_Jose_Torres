# ABM_Queries.py
from db import fetch_all, fetch_one, execute

# ==================== SALAS ====================

# Listar todas las salas con filtros
def query_listar_salas(nombre_sala=None, edificio=None, tipo_sala=None):
    nombre_sala = nombre_sala if nombre_sala else '%'
    edificio = edificio if edificio else '%'
    tipo_sala = tipo_sala if tipo_sala else '%'

    sql = """
        SELECT s.nombre_sala, s.edificio, s.capacidad, s.tipo_sala
        FROM sala s
        WHERE s.nombre_sala LIKE %s
          AND s.edificio LIKE %s
          AND s.tipo_sala LIKE %s
          AND s.eliminada = 0
        ORDER BY s.edificio, s.nombre_sala
    """
    return fetch_all(sql, (nombre_sala, edificio, tipo_sala))

# Obtener una sala específica
def query_obtener_sala(nombre_sala, edificio):
    sql = """
        SELECT nombre_sala, edificio, capacidad, tipo_sala
        FROM sala
        WHERE nombre_sala = %s AND edificio = %s AND eliminada = 0
    """
    return fetch_one(sql, (nombre_sala, edificio))

# Crear una sala
def query_crear_sala(nombre_sala, edificio, capacidad, tipo_sala):
    sql = """
        INSERT INTO sala (nombre_sala, edificio, capacidad, tipo_sala)
        VALUES (%s, %s, %s, %s)
    """
    return execute(sql, (nombre_sala, edificio, capacidad, tipo_sala))

# Actualizar una sala
def query_actualizar_sala(nombre_sala_old, edificio_old, nombre_sala_new, edificio_new, capacidad, tipo_sala):
    sql = """
        UPDATE sala
        SET nombre_sala = %s, edificio = %s, capacidad = %s, tipo_sala = %s
        WHERE nombre_sala = %s AND edificio = %s AND eliminada = 0
    """
    return execute(sql, (nombre_sala_new, edificio_new, capacidad, tipo_sala, nombre_sala_old, edificio_old))

# Eliminar una sala //La sala no debe tener reservas para ser borrada, es FK de reservas
def query_eliminar_sala(nombre_sala, edificio):
    sql = """
        UPDATE sala
        SET eliminada = 1
        WHERE nombre_sala = %s AND edificio = %s AND eliminada = 0
    """
    return execute(sql, (nombre_sala, edificio))

# Listar edificios disponibles //Se usa en el ABM
def query_listar_edificios():
    sql = """
        SELECT nombre_edificio, direccion, departamento
        FROM edificio
        ORDER BY nombre_edificio
    """
    return fetch_all(sql)

# Verificar si un edificio existe //Se usa en el ABM
def query_edificio_existe(nombre_edificio):
    sql = """
        SELECT COUNT(*) as existe
        FROM edificio
        WHERE nombre_edificio = %s
    """
    result = fetch_one(sql, (nombre_edificio,))
    return result['existe'] > 0 if result else False


# ==================== RESERVAS ====================

# Listar reservas con filtros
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

# Obtener una reserva específica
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
            ) AS participantes,
            rp_usuario.rol AS rol_usuario
        FROM reserva r
        JOIN turno t ON t.id_turno = r.id_turno
        JOIN sala s ON s.nombre_sala = r.nombre_sala AND s.edificio = r.edificio
        JOIN reserva_participante rp_usuario
            ON rp_usuario.id_reserva = r.id_reserva
           AND rp_usuario.ci_participante = %s
        WHERE r.estado <> 'eliminada'
        ORDER BY r.fecha DESC, t.hora_inicio DESC, r.id_reserva DESC
        LIMIT %s OFFSET %s
    """
    return fetch_all(sql, (ci_participante, limit, offset))

# Crear una reserva
def query_crear_reserva_abm(nombre_sala, edificio, fecha, id_turno, estado='activa'):
    sql = """
        INSERT INTO reserva (nombre_sala, edificio, fecha, id_turno, estado)
        VALUES (%s, %s, %s, %s, %s)
    """
    return execute(sql, (nombre_sala, edificio, fecha, id_turno, estado))

# Actualizar una reserva
def query_actualizar_reserva(id_reserva, nombre_sala, edificio, fecha, id_turno, estado):
    sql = """
        UPDATE reserva
        SET nombre_sala = %s, edificio = %s, fecha = %s, id_turno = %s, estado = %s
        WHERE id_reserva = %s
    """
    return execute(sql, (nombre_sala, edificio, fecha, id_turno, estado, id_reserva))

# Actualizar únicamente el estado de una reserva
def query_actualizar_estado_reserva(id_reserva, estado):
    sql = """
        UPDATE reserva
        SET estado = %s
        WHERE id_reserva = %s
    """
    return execute(sql, (estado, id_reserva))

# Eliminar todos los participantes de una reserva
def query_eliminar_participantes_reserva(id_reserva):
    sql = """
        DELETE FROM reserva_participante
        WHERE id_reserva = %s
    """
    return execute(sql, (id_reserva,))

# Eliminar una reserva
def query_eliminar_reserva(id_reserva):
    sql = """
        DELETE FROM reserva
        WHERE id_reserva = %s
    """
    return execute(sql, (id_reserva,))

# Finalizar reservas activas cuyo turno ya terminó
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

# Listar turnos disponibles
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

# Verificar si sala existe
def query_sala_existe(nombre_sala, edificio):
    sql = """
        SELECT COUNT(*) as existe
        FROM sala
        WHERE nombre_sala = %s AND edificio = %s AND eliminada = 0
    """
    result = fetch_one(sql, (nombre_sala, edificio))
    return result['existe'] > 0 if result else False

# Verificar si turno existe
def query_turno_existe(id_turno):
    sql = """
        SELECT COUNT(*) as existe
        FROM turno
        WHERE id_turno = %s
    """
    result = fetch_one(sql, (id_turno,))
    return result['existe'] > 0 if result else False

# Listar participantes de una reserva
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
          AND p.eliminada = 0
        ORDER BY p.apellido, p.nombre
    """
    return fetch_all(sql, (id_reserva,))

# Agregar participante a reserva
def query_agregar_participante_reserva(id_reserva, ci_participante, rol="participante"):
    sql = """
        INSERT INTO reserva_participante (ci_participante, id_reserva, rol, asistencia)
        VALUES (%s, %s, %s, FALSE)
    """
    return execute(sql, (ci_participante, id_reserva, rol))

# Eliminar participante de reserva
def query_eliminar_participante_reserva(id_reserva, ci_participante):
    sql = """
        DELETE FROM reserva_participante
        WHERE id_reserva = %s AND ci_participante = %s
    """
    return execute(sql, (id_reserva, ci_participante))

def query_reserva_tiene_rol(id_reserva, rol):
    sql = """
        SELECT COUNT(*) AS total
        FROM reserva_participante
        WHERE id_reserva = %s AND rol = %s
    """
    result = fetch_one(sql, (id_reserva, rol))
    return bool(result and result.get("total", 0) > 0)

def query_obtener_reserva_participante(id_reserva, ci_participante):
    sql = """
        SELECT ci_participante, rol
        FROM reserva_participante
        WHERE id_reserva = %s AND ci_participante = %s
        LIMIT 1
    """
    return fetch_one(sql, (id_reserva, ci_participante))

def query_reserva_incluye_participante(id_reserva, ci_participante):
    sql = """
        SELECT COUNT(*) AS total
        FROM reserva_participante
        WHERE id_reserva = %s AND ci_participante = %s
    """
    result = fetch_one(sql, (id_reserva, ci_participante))
    return bool(result and result.get("total", 0) > 0)

# Actualizar asistencia de participante
def query_actualizar_asistencia(id_reserva, ci_participante, asistencia):
    sql = """
        UPDATE reserva_participante
        SET asistencia = %s
        WHERE id_reserva = %s AND ci_participante = %s
    """
    return execute(sql, (asistencia, id_reserva, ci_participante))

# Listar participantes disponibles (no en la reserva, incluye sancionados)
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

# Listar salas disponibles (para dropdown)
def query_listar_salas_disponibles():
    sql = """
        SELECT nombre_sala, edificio, capacidad, tipo_sala
        FROM sala
        WHERE eliminada = 0
        ORDER BY edificio, nombre_sala
    """
    return fetch_all(sql)

# ==================== PARTICIPANTES ====================

# Listar todos los participantes con filtros
def query_listar_participantes_abm(nombre=None, apellido=None):
    nombre = nombre if nombre else '%'
    apellido = apellido if apellido else '%'

    sql = """
        SELECT p.ci, p.nombre, p.apellido, p.email
        FROM participante p
        WHERE p.nombre LIKE %s
          AND p.apellido LIKE %s
          AND p.eliminada = 0
        ORDER BY p.apellido, p.nombre
    """
    return fetch_all(sql, (nombre, apellido))

# Obtener un participante específico
def query_obtener_participante(ci):
    sql = """
        SELECT ci, nombre, apellido, email
        FROM participante
        WHERE ci = %s AND eliminada = 0
    """
    return fetch_one(sql, (ci,))

# Crear un participante
def query_crear_participante(ci, nombre, apellido, email):
    sql = """
        INSERT INTO participante (ci, nombre, apellido, email)
        VALUES (%s, %s, %s, %s)
    """
    return execute(sql, (ci, nombre, apellido, email))

# Actualizar un participante
def query_actualizar_participante(ci, nombre, apellido, email):
    sql = """
        UPDATE participante
        SET nombre = %s, apellido = %s, email = %s
        WHERE ci = %s AND eliminada = 0
    """
    return execute(sql, (nombre, apellido, email, ci))

# Eliminar un participante
def query_eliminar_participante(ci):
    sql = """
        UPDATE participante
        SET eliminada = 1
        WHERE ci = %s AND eliminada = 0
    """
    return execute(sql, (ci,))

# Auth helpers
def query_login_obtener(correo):
    sql = "SELECT correo, contrasenia, rango FROM login WHERE correo = %s"
    return fetch_one(sql, (correo,))


# ==================== SANCIONES ====================

# Listar todas las sanciones con filtros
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

# Obtener una sanción específica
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

# Crear una sanción
def query_crear_sancion(ci_participante, fecha_inicio, fecha_fin):
    sql = """
        INSERT INTO sancion_participante (ci_participante, fecha_inicio, fecha_fin)
        VALUES (%s, %s, %s)
    """
    return execute(sql, (ci_participante, fecha_inicio, fecha_fin))

# Actualizar una sanción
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

# Eliminar una sanción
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

# Verificar si participante existe
def query_participante_existe(ci):
    sql = "SELECT COUNT(*) as count FROM participante WHERE ci = %s AND eliminada = 0"
    result = fetch_one(sql, (ci,))
    return result and result.get('count', 0) > 0

# Verificar si participante est\u00e1 sancionado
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

# Obtener participantes de una reserva
def query_obtener_participantes_reserva(id_reserva):
    sql = """
        SELECT ci_participante
        FROM reserva_participante
        WHERE id_reserva = %s
    """
    return fetch_all(sql, (id_reserva,))

# Obtener estado anterior de una reserva
def query_obtener_estado_reserva(id_reserva):
    sql = """
        SELECT estado
        FROM reserva
        WHERE id_reserva = %s
    """
    result = fetch_one(sql, (id_reserva,))
    return result['estado'] if result else None

# Listar participantes para dropdown
def query_listar_participantes_dropdown():
    sql = """
        SELECT ci, nombre, apellido
        FROM participante
        WHERE eliminada = 0
        ORDER BY apellido, nombre
    """
    return fetch_all(sql)

# Listar todos los turnos con disponibilidad para una sala y fecha específica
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

