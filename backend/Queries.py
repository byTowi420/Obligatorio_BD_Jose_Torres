# queries.py
from db import fetch_all, fetch_one, execute   # Reuso los helpers

# 1 Salas más resevadas
def query_top_salas_reservadas(limit=20, fecha_desde=None, fecha_hasta=None, nombre_sala=None, edificio=None):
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
        select nombre_sala, edificio, count(*) as cantidad from reserva
        where fecha between %s and %s and nombre_sala like %s and edificio like %s
        group by nombre_sala, edificio
        order by  cantidad desc
        limit %s;
    """
    return fetch_all(sql, (fecha_desde, fecha_hasta, nombre_sala, edificio, limit_int))

# 2 Turnos más demandados
def query_turnos_demandados(limit=14, fecha_desde=None, fecha_hasta=None):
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
          AND r.estado <> 'cancelada'
        GROUP BY t.id_turno, t.hora_inicio, t.hora_fin
        ORDER BY cantidad DESC
        LIMIT %s
    """
    return fetch_all(sql, (fecha_desde, fecha_hasta, limit_int))

# 3 Promedio de participantes por sala
def query_promedio_participantes_salas(limit=20, fecha_desde=None, fecha_hasta=None):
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
        GROUP BY id_reserva
        ) cnt ON cnt.id_reserva = r.id_reserva
        where r.fecha between %s and %s
        GROUP BY r.nombre_sala, r.edificio
        ORDER BY promedio_participantes DESC
        LIMIT %s;
    """
    return fetch_all(sql, (fecha_desde, fecha_hasta, limit_int))

# 4 Cantidad de reservas por carrera y facultad
def query_reservas_carrera_facultad(limit=20, fecha_desde=None, fecha_hasta=None, nombre_programa=None, facultad=None):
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
        WHERE r.fecha between %s and %s AND pa.nombre_programa like %s and f.nombre like %s
        GROUP BY pa.nombre_programa, f.nombre
        ORDER BY reservas DESC
        LIMIT %s;
    """
    return fetch_all(sql, (fecha_desde, fecha_hasta, nombre_programa,facultad, limit_int))

# 5 Porcentaje de ocupación de salas por edificio
# (ocupación = personas asignadas / capacidad total de reservas no canceladas)
# personas asignadas = cantidad de participantes en reservas activas y cantidad de asistentes en reservas finalizadas
def query_salas_porcentaje_ocupacion(fecha_desde=None, fecha_hasta=None):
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
            FROM reserva_participante rp join reserva r on rp.id_reserva = r.id_reserva
            where (asistencia=1 and r.estado like 'finalizada') or (r.estado like 'activa')
            GROUP BY rp.id_reserva
        ) cnt ON cnt.id_reserva = re.id_reserva
        WHERE re.fecha between %s and %s and re.estado not like 'cancelada'
        GROUP BY re.edificio
        ORDER BY porcentaje_ocupacion DESC;
    """
    return fetch_all(sql, (fecha_desde, fecha_hasta))

# 6 Reservas y asistencias por rol (docente/alumno) y tipo de programa (grado/posgrado)
def query_reservas_asistencias_rol_tipo(fecha_desde=None, fecha_hasta=None):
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
        GROUP BY ppa.rol, pa.tipo
        ORDER BY reservas DESC;
    """
    return fetch_all(sql, (fecha_desde, fecha_hasta))

# 7 Cantidad de sanciones para profesores y alumnos (grado/posgrado)
def query_sanciones_rol_tipo(fecha_desde=None, fecha_hasta=None):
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
        WHERE 
            s.fecha_inicio <= %(hasta)s
            AND s.fecha_fin >= %(desde)s
        GROUP BY ppa.rol, pa.tipo
        ORDER BY sanciones DESC;
    """
    return fetch_all(sql, {"desde": fecha_desde, "hasta": fecha_hasta})

# 8 % de reservas utilizadas vs canceladas/no asistidas
def query_reservas_ratio_uso(fecha_desde=None, fecha_hasta=None):
    # Si no te pasan fechas, usa un rango amplio para cubrir toda la historia
    fecha_desde = fecha_desde or "2000-01-01"
    fecha_hasta = fecha_hasta or "2030-12-31"

    sql = """
        SELECT
            ROUND(100 * AVG(CASE WHEN r.estado IN ('finalizada','activa') THEN 1 ELSE 0 END), 2) AS pct_utilizadas,
            ROUND(100 * AVG(CASE WHEN r.estado IN ('cancelada','sin asistencia') THEN 1 ELSE 0 END), 2) AS pct_no_utilizadas
        FROM reserva r
        where r.fecha between %s and %s;
    """
    return fetch_all(sql, (fecha_desde, fecha_hasta))

# 9 Top n participantes con más reservas efectivas (asistieron)
def query_participantes_top(limit=10, fecha_desde=None, fecha_hasta=None):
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
        WHERE rp.asistencia = TRUE and r.fecha between %s and %s
        GROUP BY rp.ci_participante, p.nombre, p.apellido
        ORDER BY reservas_con_asistencia DESC
        LIMIT %s;
    """
    return fetch_all(sql, (fecha_desde, fecha_hasta, limit_int))

# 10 Turnos mas demandados por sala
def query_top_turnos_salas(top=1, fecha_desde=None, fecha_hasta=None, nombre_sala=None, edificio=None):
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
        WHERE r.fecha BETWEEN %s AND %s AND r.edificio LIKE %s AND r.nombre_sala LIKE %s
        GROUP BY r.nombre_sala, r.edificio, t.hora_inicio
        )
        SELECT nombre_sala, edificio, hora_inicio, reservas
        FROM demandas
        WHERE rn between 1 and %s
        ORDER BY edificio, nombre_sala, reservas DESC;
    """
    return fetch_all(sql, (fecha_desde, fecha_hasta, edificio, nombre_sala, top_int))

# 11 Historial de sanciones por participante
def query_historial_sanciones_participante(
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
        ORDER BY {sort_column_sql} {sort_direction_sql}, sp.fecha_fin DESC, sp.fecha_inicio DESC
        LIMIT %s OFFSET %s;
    """
    return fetch_all(sql, (fecha_desde, fecha_hasta, ci, nombre, apellido, top_int, offset))


def query_historial_sanciones_participante_total(fecha_desde=None, fecha_hasta=None, ci=None, nombre=None, apellido=None):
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
    """
    result = fetch_one(sql, (fecha_desde, fecha_hasta, ci, nombre, apellido))
    return result["total"] if result else 0

# 12 Historial de reservas por participante
def query_historial_reservas_participante(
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
        ORDER BY {sort_column_sql} {sort_direction_sql}, r.id_reserva DESC
        LIMIT %s OFFSET %s;
    """
    return fetch_all(sql, (ci, nombre, apellido, fecha_desde, fecha_hasta, limit_int, offset))


def query_historial_reservas_participante_total(ci=None, nombre=None, apellido=None, fecha_desde=None, fecha_hasta=None):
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
    """
    result = fetch_one(sql, (ci, nombre, apellido, fecha_desde, fecha_hasta))
    return result["total"] if result else 0








# SOLO QUERIES
'''



-- 5 Porcentaje de ocupación de salas por edificio
-- (ocupación = personas asignadas / capacidad total de reservas no canceladas)
-- personas asignadas = cantidad de participantes en reservas activas y cantidad de asistentes en reservas finalizadas

SELECT re.edificio,
       ROUND(100 * SUM(cnt.cant) / SUM(s.capacidad), 2) AS porcentaje_ocupacion
FROM reserva re
         JOIN sala s ON s.nombre_sala = re.nombre_sala AND s.edificio = re.edificio
         LEFT JOIN (
    SELECT rp.id_reserva, COUNT(*) AS cant
    FROM reserva_participante rp join reserva r on rp.id_reserva = r.id_reserva
    where (asistencia=1 and r.estado like 'finalizada') or (r.estado like 'activa')
    GROUP BY rp.id_reserva
) cnt ON cnt.id_reserva = re.id_reserva
WHERE re.fecha between '' and '' and re.estado not like 'cancelada'
GROUP BY re.edificio
ORDER BY porcentaje_ocupacion DESC;


-- 6 Reservas y asistencias por rol (docente/alumno) y tipo de programa (grado/posgrado)
SELECT ppa.rol,
       pa.tipo,
       COUNT(DISTINCT r.id_reserva) AS reservas,
       SUM(CASE WHEN rp.asistencia THEN 1 ELSE 0 END) AS asistencias
FROM reserva r
         JOIN reserva_participante rp ON rp.id_reserva = r.id_reserva
         JOIN participante_programa_academico ppa ON ppa.ci_participante = rp.ci_participante
         JOIN programa_academico pa ON pa.nombre_programa = ppa.nombre_programa
where r.fecha between '2025-08-01' and '2025-08-31'
GROUP BY ppa.rol, pa.tipo
ORDER BY reservas DESC;

-- 7 Cantidad de sanciones para profesores y alumnos (grado/posgrado)
SELECT ppa.rol, pa.tipo, COUNT(*) AS sanciones
FROM sancion_participante s
         JOIN participante_programa_academico ppa ON ppa.ci_participante = s.ci_participante
         JOIN programa_academico pa ON pa.nombre_programa = ppa.nombre_programa
GROUP BY ppa.rol, pa.tipo
ORDER BY sanciones DESC;

-- 8 % de reservas utilizadas vs canceladas/no asistidas
SELECT
    ROUND(100 * AVG(CASE WHEN r.estado IN ('finalizada','activa') THEN 1 ELSE 0 END), 2) AS pct_utilizadas,
    ROUND(100 * AVG(CASE WHEN r.estado IN ('cancelada','sin asistencia') THEN 1 ELSE 0 END), 2) AS pct_no_utilizadas
FROM reserva r
where r.fecha between '2025-08-01' and '2025-08-31';


-- 9 Top 10 participantes con más reservas efectivas (con alguna asistencia)
SELECT rp.ci_participante, p.nombre, p.apellido, COUNT(*) AS reservas_con_asistencia
FROM reserva_participante rp
         JOIN participante p ON p.ci = rp.ci_participante
         JOIN reserva r ON r.id_reserva = rp.id_reserva
WHERE rp.asistencia = TRUE and r.fecha between '' and ''
GROUP BY rp.ci_participante, p.nombre, p.apellido
ORDER BY reservas_con_asistencia DESC
LIMIT 10

-- 10 Tasa de cancelación por edificio
SELECT r.edificio,
       ROUND(100 * AVG(CASE WHEN r.estado = 'cancelada' THEN 1 ELSE 0 END), 2) AS tasa_cancelacion_pct
FROM reserva r
GROUP BY r.edificio
ORDER BY tasa_cancelacion_pct DESC;

-- 11 Salas con mayor tasa de “sin asistencia”
SELECT r.nombre_sala, r.edificio,
       ROUND(100 * AVG(CASE WHEN r.estado = 'sin asistencia' THEN 1 ELSE 0 END), 2) AS tasa_no_show_pct
FROM reserva r
GROUP BY r.nombre_sala, r.edificio
ORDER BY tasa_no_show_pct DESC
LIMIT 10;

-- 12 Historial de reservas por participante
SELECT p.ci, p.nombre, p.apellido, rp.asistencia, r.id_reserva, r.fecha, r.nombre_sala, r.edificio, r.estado  from reserva_participante rp
join reserva r on rp.id_reserva = r.id_reserva
join participante p on rp.ci_participante = p.ci
where p.nombre like '%%' AND p.apellido like '%torres%'
'''













# dejamos para mas adelante los inserts, capaz deberiamos separar consultas/ABM
def crear_reserva(nombre_sala, edificio, fecha, id_turno, estado="activa"):
    # Inserta respetando tu UNIQUE (nombre_sala, edificio, fecha, id_turno)
    return execute("""
        INSERT INTO reserva (nombre_sala, edificio, fecha, id_turno, estado)
        VALUES (%s, %s, %s, %s, %s)
    """, (nombre_sala, edificio, fecha, id_turno, estado))
