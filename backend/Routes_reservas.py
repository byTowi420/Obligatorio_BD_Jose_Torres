# Routes_reservas.py
from datetime import datetime, timedelta, date, time
from decimal import Decimal
from math import ceil
from flask import g, jsonify, request
from mysql.connector import Error as MySQLError

from Queries_participantes import query_agregar_participante_reserva, query_eliminar_participante_reserva, query_obtener_participantes_reserva, query_participantes_detalle_por_ci
from Queries_reservas import (
    bi_crear_reserva,
    bi_query_reservas_asistencias_rol_tipo,
    bi_query_reservas_carrera_facultad,
    bi_query_reservas_ratio_uso,
    query_actualizar_estado_reserva,
    query_actualizar_reserva,
    query_crear_reserva_abm,
    query_eliminar_reserva,
    query_listar_reservas,
    query_listar_reservas_participante,
    query_listar_reservas_total,
    query_obtener_estado_reserva,
    query_obtener_reserva,
    query_obtener_reserva_por_slot,
    query_reserva_incluye_participante,
    query_contar_reservas_activas_en_fecha,
    query_contar_reservas_activas_en_semana,
)
from Queries_salas import query_listar_edificios, query_obtener_sala, query_sala_existe
from Queries_sanciones import query_crear_sancion
from Queries_turnos import query_listar_turnos, query_obtener_turno, query_turno_existe


def register_reservas_routes(app, helpers):
    _forbidden = helpers.forbidden
    _get_current_participant = helpers.get_current_participant
    _normalize_participant_record = helpers.normalize_participant_record
    _normalize_sala_tipo = helpers.normalize_sala_tipo
    _normalize_reservation_role = helpers.normalize_reservation_role
    _participant_can_use_sala = helpers.participant_can_use_sala
    _participant_is_exempt = helpers.participant_is_exempt_from_limits
    _reservation_allows_changes = helpers.reservation_allows_changes
    _reservation_has_finished = helpers.reservation_has_finished
    _reservation_has_started = helpers.reservation_has_started
    _reservation_participant_role = helpers.reservation_participant_role

    def _format_db_error(exc: Exception, fallback: str) -> str:
        """
        Produce un mensaje de error legible cuando MySQL arroja una excepcion
        (por ejemplo, desde un trigger o constraint).
        """
        if isinstance(exc, MySQLError):
            message = (exc.msg or "").strip()
            if message:
                return message
        message = str(exc).strip()
        if ": " in message:
            message = message.split(": ", 1)[1].strip()
        return message or fallback

    def _participant_display_name(detalle: dict[str, object] | None, ci: str) -> str:
        nombre = str((detalle or {}).get("nombre") or "").strip()
        apellido = str((detalle or {}).get("apellido") or "").strip()
        parts = [part for part in (nombre, apellido) if part]
        if parts:
            return " ".join(parts)
        return f"El participante {ci}"

    def _enforce_participant_limits(part_map: dict[str, dict[str, object]], sala_tipo: str | None, fecha_value) -> tuple[bool, str | None]:
        if not part_map:
            return True, None
        sala_tipo_norm = _normalize_sala_tipo(sala_tipo)
        if sala_tipo_norm != "libre":
            return True, None
        if isinstance(fecha_value, (datetime, date)):
            fecha_iso = fecha_value.strftime("%Y-%m-%d")
        else:
            fecha_iso = str(fecha_value or "").strip()
        if not fecha_iso:
            return True, None
        for ci, detalle in part_map.items():
            ci_norm = str(ci or "").strip()
            if not ci_norm:
                continue
            if _participant_is_exempt(detalle, sala_tipo):
                continue
            reservas_dia = query_contar_reservas_activas_en_fecha(ci_norm, fecha_iso)
            if reservas_dia >= 2:
                return False, f"{_participant_display_name(detalle, ci_norm)} ya tiene 2 reservas activas para esa fecha."
            reservas_semana = query_contar_reservas_activas_en_semana(ci_norm, fecha_iso)
            if reservas_semana >= 3:
                return False, f"{_participant_display_name(detalle, ci_norm)} ya tiene 3 reservas activas en esa semana."
        return True, None

    @app.get("/home/init")
    def home_init():
        participant = _get_current_participant()
        if not participant:
            return {
                "ok": False,
                "error": "No se encontr\u00f3 el participante asociado al usuario.",
                "data": None,
                "meta": None
            }, 404
        edificios = query_listar_edificios()
        turnos = query_listar_turnos()
        payload = {
            "user": participant,
            "edificios": edificios,
            "turnos": turnos
        }
        return {
            "ok": True,
            "data": payload,
            "error": None,
            "meta": {
                "edificios": len(edificios),
                "turnos": len(turnos)
            }
        }, 200


    @app.post("/home/reservas")
    def home_crear_reserva():
        participant = _get_current_participant()
        if not participant:
            return {
                "ok": False,
                "error": "No se encontr\u00f3 el participante asociado al usuario.",
                "data": None,
                "meta": None
            }, 404
        if participant.get("sancionado"):
            return _forbidden("No puede crear reservas mientras est\u00e1 suspendido.")

        body = request.get_json(force=True) or {}
        nombre_sala = (body or {}).get("nombre_sala")
        edificio = (body or {}).get("edificio")
        fecha_raw = (body or {}).get("fecha")
        id_turno = (body or {}).get("id_turno")
        participantes_payload = body.get("participantes") or []

        if not nombre_sala or not edificio or not fecha_raw or id_turno is None:
            return {
                "ok": False,
                "error": "Debe indicar sala, edificio, fecha e id_turno.",
                "data": None,
                "meta": None
            }, 400

        try:
            fecha = datetime.strptime(str(fecha_raw), "%Y-%m-%d").date()
        except ValueError:
            return {
                "ok": False,
                "error": "La fecha debe tener formato YYYY-MM-DD.",
                "data": None,
                "meta": None
            }, 400

        try:
            id_turno_int = int(id_turno)
        except (TypeError, ValueError):
            return {
                "ok": False,
                "error": "El turno debe ser un entero.",
                "data": None,
                "meta": None
            }, 400

        sala = query_obtener_sala(nombre_sala, edificio)
        if not sala:
            return {
                "ok": False,
                "error": "La sala indicada no existe para el edificio seleccionado.",
                "data": None,
                "meta": None
            }, 400

        turno = query_obtener_turno(id_turno_int)
        if not turno:
            return {
                "ok": False,
                "error": "El turno indicado no existe.",
                "data": None,
                "meta": None
            }, 400

        if _reservation_has_finished(fecha, turno.get("hora_inicio"), turno.get("hora_fin")):
            return {
                "ok": False,
                "error": "No se pueden generar reservas para turnos que ya finalizaron.",
                "data": None,
                "meta": None
            }, 400

        puede_reservar, motivo = _participant_can_use_sala(participant, sala.get("tipo_sala"))
        if not puede_reservar:
            return _forbidden("No cumple los requisitos para reservar esta sala.")

        participantes_ordenados: list[str] = []
        user_ci = participant.get("ci")
        if user_ci:
            participantes_ordenados.append(str(user_ci))
        if isinstance(participantes_payload, list):
            for raw_ci in participantes_payload:
                if raw_ci is None:
                    continue
                ci = str(raw_ci).strip()
                if ci and ci not in participantes_ordenados:
                    participantes_ordenados.append(ci)
        participantes_ordenados = [ci for ci in participantes_ordenados if ci]

        if not participantes_ordenados:
            return {
                "ok": False,
                "error": "No se proporcionaron participantes v\u00e1lidos.",
                "data": None,
                "meta": None
            }, 400

        if sala.get("capacidad") and len(participantes_ordenados) > int(sala["capacidad"]):
            return {
                "ok": False,
                "error": "Se supera la capacidad de la sala.",
                "data": None,
                "meta": None
            }, 400

        participantes_detalle = query_participantes_detalle_por_ci(participantes_ordenados)
        participantes_map = {fila["ci"]: _normalize_participant_record(fila) for fila in participantes_detalle}
        if len(participantes_map) != len(participantes_ordenados):
            return {
                "ok": False,
                "error": "Alguno de los participantes seleccionados no existe.",
                "data": None,
                "meta": None
            }, 400

        for detalle in participantes_map.values():
            if detalle.get("sancionado"):
                return {
                    "ok": False,
                    "error": "Uno de los participantes est\u00e1 suspendido.",
                    "data": None,
                    "meta": None
                }, 400
            es_valido, restriccion = _participant_can_use_sala(detalle, sala.get("tipo_sala"))
            if not es_valido:
                return {
                    "ok": False,
                    "error": "Uno de los participantes no cumple los requisitos de la sala.",
                    "data": None,
                    "meta": None
                }, 400

        limites_ok, limite_error = _enforce_participant_limits(participantes_map, sala.get("tipo_sala"), fecha)
        if not limites_ok:
            return {
                "ok": False,
                "error": limite_error,
                "data": None,
                "meta": None
            }, 400

        existente = query_obtener_reserva_por_slot(nombre_sala, edificio, fecha.isoformat(), id_turno_int)
        if existente:
            return {
                "ok": False,
                "error": "La sala ya est\u00e1 reservada para ese turno.",
                "data": None,
                "meta": None
            }, 409

        try:
            query_crear_reserva_abm(nombre_sala, edificio, fecha.isoformat(), id_turno_int, "activa")
        except Exception as exc:
            return {
                "ok": False,
                "error": _format_db_error(exc, "No se pudo crear la reserva."),
                "data": None,
                "meta": None
            }, 409

        reserva_row = query_obtener_reserva_por_slot(nombre_sala, edificio, fecha.isoformat(), id_turno_int)
        if not reserva_row or not reserva_row.get("id_reserva"):
            return {
                "ok": False,
                "error": "No se pudo confirmar la reserva creada.",
                "data": None,
                "meta": None
            }, 500

        id_reserva = int(reserva_row["id_reserva"])
        host_ci = user_ci if user_ci else (participantes_ordenados[0] if participantes_ordenados else None)
        try:
            for ci in participantes_ordenados:
                rol = "anfitrion" if host_ci and ci == host_ci else "participante"
                query_agregar_participante_reserva(id_reserva, ci, rol)
        except Exception as exc:
            query_eliminar_reserva(id_reserva)
            return {
                "ok": False,
                "error": _format_db_error(exc, "No se pudo agregar a los participantes de la reserva."),
                "data": None,
                "meta": None
            }, 409

        return {
            "ok": True,
            "data": {
                "id_reserva": id_reserva,
                "participantes": participantes_ordenados
            },
            "error": None,
            "meta": None
        }, 201


    @app.get("/home/mis-reservas")
    def home_mis_reservas():
        participant = _get_current_participant()
        user_ci = participant.get("ci") if participant else None
        if not participant or not user_ci:
            return {
                "ok": False,
                "error": "No se encontr\u00f3 el participante asociado al usuario.",
                "data": {"reservas": []},
                "meta": None
            }, 404

        limit_param = request.args.get("limit", default=100, type=int)
        offset_param = request.args.get("offset", default=0, type=int)
        limit = max(1, min(limit_param if limit_param else 100, 200))
        offset = max(0, offset_param if offset_param else 0)

        data = query_listar_reservas_participante(user_ci, limit=limit, offset=offset)
        reservas = []
        for fila in data:
            if (fila.get("estado") or "").strip().lower() == "eliminada":
                continue
            fecha_val = fila.get("fecha")
            fecha_iso = fila.get("fecha_iso")
            if not fecha_iso and isinstance(fecha_val, date):
                fecha_iso = fecha_val.isoformat()
            capacidad_raw = fila.get("capacidad")
            capacidad = int(capacidad_raw) if capacidad_raw is not None else None
            participantes = int(fila.get("participantes") or 0)
            es_pasada = _reservation_has_finished(fecha_val, fila.get("hora_inicio"), fila.get("hora_fin"))
            puede_modificar = _reservation_allows_changes(fila.get("fecha"), fila.get("hora_inicio"))
            reservas.append({
                "id_reserva": fila.get("id_reserva"),
                "nombre_sala": fila.get("nombre_sala"),
                "edificio": fila.get("edificio"),
                "fecha": fecha_iso,
                "fecha_legible": fila.get("fecha_legible"),
                "hora_inicio": fila.get("hora_inicio"),
                "hora_fin": fila.get("hora_fin"),
                "estado": fila.get("estado"),
                "capacidad": capacidad,
                "tipo_sala": fila.get("tipo_sala"),
                "participantes": participantes,
                "es_pasada": es_pasada,
                "puede_modificar": puede_modificar,
                "rol_usuario": _normalize_reservation_role(fila.get("rol_usuario"))
            })

        return {
            "ok": True,
            "data": {"reservas": reservas},
            "error": None,
            "meta": {"count": len(reservas), "limit": limit, "offset": offset}
        }, 200


    @app.delete("/home/reservas/<int:id_reserva>/baja")
    def home_baja_reserva(id_reserva: int):
        participant = _get_current_participant()
        user_ci = participant.get("ci") if participant else None
        if not participant or not user_ci:
            return {
                "ok": False,
                "error": "No se encontr\u00f3 el participante asociado al usuario.",
                "data": None,
                "meta": None
            }, 404
        if not query_reserva_incluye_participante(id_reserva, user_ci):
            return _forbidden("No forma parte de esta reserva.")
        if _reservation_participant_role(id_reserva, user_ci) == "anfitrion":
            return _forbidden("El anfitri\u00f3n debe cancelar la reserva en lugar de darse de baja.")

        reserva = query_obtener_reserva(id_reserva)
        if not reserva:
            return {
                "ok": False,
                "error": "La reserva indicada no existe.",
                "data": None,
                "meta": None
            }, 404
        if _reservation_has_started(reserva.get("fecha"), reserva.get("hora_inicio")):
            return _forbidden("No se puede cancelar una reserva que ya comenz\u00f3.")

        try:
            filas = query_eliminar_participante_reserva(id_reserva, user_ci)
        except Exception as exc:
            return {
                "ok": False,
                "error": str(exc),
                "data": None,
                "meta": None
            }, 409

        if filas == 0:
            return {
                "ok": False,
                "error": "No se encontr\u00f3 tu participaci\u00f3n en la reserva.",
                "data": None,
                "meta": None
            }, 404

        restantes = query_obtener_participantes_reserva(id_reserva)
        reserva_cancelada = False
        if not restantes:
            try:
                query_actualizar_estado_reserva(id_reserva, "cancelada")
                reserva_cancelada = True
            except Exception:
                reserva_cancelada = False

        return {
            "ok": True,
            "data": {
                "id_reserva": id_reserva,
                "participante_eliminado": user_ci,
                "reserva_cancelada": reserva_cancelada
            },
            "error": None,
            "meta": None
        }, 200


    @app.post("/home/reservas/<int:id_reserva>/cancelar")
    def home_cancelar_reserva(id_reserva: int):
        participant = _get_current_participant()
        user_ci = participant.get("ci") if participant else None
        if not participant or not user_ci:
            return {
                "ok": False,
                "error": "No se encontr\u00f3 el participante asociado al usuario.",
                "data": None,
                "meta": None
            }, 404
        if not query_reserva_incluye_participante(id_reserva, user_ci):
            return _forbidden("No forma parte de esta reserva.")
        if _reservation_participant_role(id_reserva, user_ci) != "anfitrion":
            return _forbidden("Solo el anfitri\u00f3n puede cancelar la reserva.")

        reserva = query_obtener_reserva(id_reserva)
        if not reserva:
            return {
                "ok": False,
                "error": "La reserva indicada no existe.",
                "data": None,
                "meta": None
            }, 404
        if _reservation_has_started(reserva.get("fecha"), reserva.get("hora_inicio")):
            return _forbidden("No se puede cancelar una reserva que ya comenz\u00f3.")

        estado_actual = (reserva.get("estado") or "").strip().lower()
        if estado_actual == "eliminada":
            return {
                "ok": False,
                "error": "La reserva ya fue eliminada.",
                "data": None,
                "meta": None
            }, 409
        if estado_actual == "cancelada":
            return {
                "ok": True,
                "data": {"id_reserva": id_reserva, "estado": "cancelada"},
                "error": None,
                "meta": None
            }, 200

        try:
            query_actualizar_estado_reserva(id_reserva, "cancelada")
        except Exception as exc:
            return {
                "ok": False,
                "error": str(exc),
                "data": None,
                "meta": None
            }, 409

        return {
            "ok": True,
            "data": {"id_reserva": id_reserva, "estado": "cancelada"},
            "error": None,
            "meta": None
        }, 200


    # 4 Cantidad de reservas por carrera y facultad
    @app.get("/Reservas/Carreras")
    def get_reservas_carrera_facultad():
        def parse_date(value):
            if not value:
                return None
            try:
                return datetime.strptime(value, "%Y-%m-%d").date()
            except ValueError:
                return None
        def to_like(value: str | None):
            if not value or not value.strip():
                return '%'
            return f"%{value.strip()}%"

        limit_param = request.args.get("limit", default=20, type=int)
        limit = max(1, limit_param if limit_param is not None else 20)

        page_param = request.args.get("page", default=1, type=int)
        page = page_param if page_param and page_param > 0 else 1

        sort_by = (request.args.get("sort_by") or "fecha").lower()
        sort_dir = (request.args.get("sort_dir") or "desc").lower()
        allowed_sort = {
            "ci",
            "nombre",
            "apellido",
            "asistencia",
            "id_reserva",
            "fecha",
            "hora_inicio",
            "nombre_sala",
            "edificio",
            "estado",
        }
        if sort_by not in allowed_sort:
            sort_by = "fecha"
        if sort_dir not in ("asc", "desc"):
            sort_dir = "desc"

        page_param = request.args.get("page", default=1, type=int)
        page = page_param if page_param and page_param > 0 else 1

        sort_by = (request.args.get("sort_by") or "fecha").lower()
        sort_dir = (request.args.get("sort_dir") or "desc").lower()
        allowed_sort = {
            "ci",
            "nombre",
            "apellido",
            "asistencia",
            "id_reserva",
            "fecha",
            "hora_inicio",
            "nombre_sala",
            "edificio",
            "estado",
        }
        if sort_by not in allowed_sort:
            sort_by = "fecha"
        if sort_dir not in ("asc", "desc"):
            sort_dir = "desc"

        page_param = request.args.get("page", default=1, type=int)
        page = page_param if page_param and page_param > 0 else 1

        sort_by = (request.args.get("sort_by") or "fecha").lower()
        sort_dir = (request.args.get("sort_dir") or "desc").lower()
        allowed_sort = {
            "ci",
            "nombre",
            "apellido",
            "asistencia",
            "id_reserva",
            "fecha",
            "hora_inicio",
            "nombre_sala",
            "edificio",
            "estado",
        }
        if sort_by not in allowed_sort:
            sort_by = "fecha"
        if sort_dir not in ("asc", "desc"):
            sort_dir = "desc"

        fecha_desde_raw = request.args.get("desde")
        fecha_hasta_raw = request.args.get("hasta")

        fecha_desde = parse_date(fecha_desde_raw)
        fecha_hasta = parse_date(fecha_hasta_raw)

        nombre_programa_like = to_like(request.args.get("nombre_programa"))
        facultad_like = to_like(request.args.get("facultad"))

        if (fecha_desde_raw and not fecha_desde) or (fecha_hasta_raw and not fecha_hasta):
            return {
                "ok": False,
                "error": "Fechas invalidas.",
                "data": [],
                "meta": None
            }, 400

        if fecha_desde and fecha_hasta and fecha_desde > fecha_hasta:
            return {
                "ok": False,
                "error": "La fecha 'desde' no puede ser mayor que 'hasta'.",
                "data": [],
                "meta": None
            }, 400

        data = bi_query_reservas_carrera_facultad(
            limit=limit,
            fecha_desde=fecha_desde.isoformat() if fecha_desde else None,
            fecha_hasta=fecha_hasta.isoformat() if fecha_hasta else None,
            nombre_programa=nombre_programa_like,
            facultad=facultad_like
        )
        return {
            "ok": True,
            "data": data,
            "error": None,
            "meta": {"count": len(data)}
        }, 200


    # 6 Reservas y asistencias por rol y tipo de programa
    @app.get("/Reservas/rol-tipo")
    def get_reservas_asistencias_rol_tipo():
        def parse_date(value):
            if not value:
                return None
            try:
                return datetime.strptime(value, "%Y-%m-%d").date()
            except ValueError:
                return None

        fecha_desde_raw = request.args.get("desde")
        fecha_hasta_raw = request.args.get("hasta")

        fecha_desde = parse_date(fecha_desde_raw)
        fecha_hasta = parse_date(fecha_hasta_raw)

        if (fecha_desde_raw and not fecha_desde) or (fecha_hasta_raw and not fecha_hasta):
            return {
                "ok": False,
                "error": "Fechas invalidas.",
                "data": [],
                "meta": None
            }, 400

        if fecha_desde and fecha_hasta and fecha_desde > fecha_hasta:
            return {
                "ok": False,
                "error": "La fecha 'desde' no puede ser mayor que 'hasta'.",
                "data": [],
                "meta": None
            }, 400

        data = bi_query_reservas_asistencias_rol_tipo(
            fecha_desde=fecha_desde.isoformat() if fecha_desde else None,
            fecha_hasta=fecha_hasta.isoformat() if fecha_hasta else None
        )
        return {
            "ok": True,
            "data": data,
            "error": None,
            "meta": {"count": len(data)}
        }, 200


    # 8 Porcentaje de reservas utilizadas vs canceladas/no asistidas
    @app.get("/Reservas/ratio-uso")
    def get_reservas_ratio_uso():
        def parse_date(value):
            if not value:
                return None
            try:
                return datetime.strptime(value, "%Y-%m-%d").date()
            except ValueError:
                return None

        fecha_desde_raw = request.args.get("desde")
        fecha_hasta_raw = request.args.get("hasta")

        fecha_desde = parse_date(fecha_desde_raw)
        fecha_hasta = parse_date(fecha_hasta_raw)

        if (fecha_desde_raw and not fecha_desde) or (fecha_hasta_raw and not fecha_hasta):
            return {
                "ok": False,
                "error": "Fechas invalidas.",
                "data": [],
                "meta": None
            }, 400

        if fecha_desde and fecha_hasta and fecha_desde > fecha_hasta:
            return {
                "ok": False,
                "error": "La fecha 'desde' no puede ser mayor que 'hasta'.",
                "data": [],
                "meta": None
            }, 400

        data = bi_query_reservas_ratio_uso(
            fecha_desde=fecha_desde.isoformat() if fecha_desde else None,
            fecha_hasta=fecha_hasta.isoformat() if fecha_hasta else None
        )
        return {
            "ok": True,
            "data": data,
            "error": None,
            "meta": {"count": len(data)}
        }, 200


    # Listar reservas con filtros
    @app.get("/Reservas/ABM/listar")
    def get_listar_reservas():
        def parse_date(value):
            if not value:
                return None
            try:
                return datetime.strptime(value, "%Y-%m-%d").date()
            except ValueError:
                return None
        def to_like(value: str | None):
            if not value or not value.strip():
                return '%'
            return f"%{value.strip()}%"

        nombre_sala_like = to_like(request.args.get("nombre_sala"))
        edificio_like = to_like(request.args.get("edificio"))
        estado_like = to_like(request.args.get("estado"))

        fecha_desde_raw = request.args.get("desde")
        fecha_hasta_raw = request.args.get("hasta")

        limit_param = request.args.get("limit", default=50, type=int)
        limit = max(1, limit_param if limit_param is not None else 50)

        page_param = request.args.get("page", default=1, type=int)
        page = page_param if page_param and page_param > 0 else 1

        sort_by = (request.args.get("sort_by") or "fecha").lower()
        sort_dir = (request.args.get("sort_dir") or "desc").lower()
        allowed_sort = {"id_reserva", "nombre_sala", "edificio", "fecha", "hora_inicio", "estado"}
        if sort_by not in allowed_sort:
            sort_by = "fecha"
        if sort_dir not in ("asc", "desc"):
            sort_dir = "desc"

        fecha_desde = parse_date(fecha_desde_raw)
        fecha_hasta = parse_date(fecha_hasta_raw)

        try:
            total = query_listar_reservas_total(
                nombre_sala=nombre_sala_like,
                edificio=edificio_like,
                fecha_desde=fecha_desde.isoformat() if fecha_desde else None,
                fecha_hasta=fecha_hasta.isoformat() if fecha_hasta else None,
                estado=estado_like
            )
            total_pages = max(1, ceil(total / limit)) if total else 1
            if page > total_pages:
                page = total_pages

            offset = (page - 1) * limit
            data = query_listar_reservas(
                nombre_sala=nombre_sala_like,
                edificio=edificio_like,
                fecha_desde=fecha_desde.isoformat() if fecha_desde else None,
                fecha_hasta=fecha_hasta.isoformat() if fecha_hasta else None,
                estado=estado_like,
                limit=limit,
                offset=offset,
                sort_column=sort_by,
                sort_direction=sort_dir
            )
            return {
                "ok": True,
                "data": data,
                "error": None,
                "meta": {
                    "count": len(data),
                    "total": total,
                    "page": page,
                    "page_size": limit,
                    "pages": total_pages,
                    "sort_by": sort_by,
                    "sort_dir": sort_dir,
                }
            }, 200
        except Exception as e:
            return {
                "ok": False,
                "error": str(e),
                "data": [],
                "meta": None
            }, 500


    # Obtener una reserva específica
    @app.get("/Reservas/ABM/<int:id_reserva>")
    def get_obtener_reserva(id_reserva):
        try:
            data = query_obtener_reserva(id_reserva)
            if data:
                return {
                    "ok": True,
                    "data": data,
                    "error": None,
                    "meta": None
                }, 200
            else:
                return {
                    "ok": False,
                    "error": "Reserva no encontrada",
                    "data": None,
                    "meta": None
                }, 404
        except Exception as e:
            return {
                "ok": False,
                "error": str(e),
                "data": None,
                "meta": None
            }, 500


    # Crear reserva
    @app.post("/Reservas/ABM")
    def post_crear_reserva():
        body = request.get_json(force=True)
        required = ["nombre_sala", "edificio", "fecha", "id_turno", "estado"]

        if not all(k in body for k in required):
            return {
                "ok": False,
                "error": "Faltan campos requeridos",
                "data": None,
                "meta": None
            }, 400

        try:
            # Validar sala existe
            if not query_sala_existe(body["nombre_sala"], body["edificio"]):
                return {
                    "ok": False,
                    "error": "La sala especificada no existe",
                    "data": None,
                    "meta": None
                }, 400

            # Validar turno existe
            if not query_turno_existe(body["id_turno"]):
                return {
                    "ok": False,
                    "error": "El turno especificado no existe",
                    "data": None,
                    "meta": None
                }, 400

            # Validar estado
            if body["estado"] not in ['activa', 'cancelada', 'sin asistencia', 'finalizada']:
                return {
                    "ok": False,
                    "error": "Estado inválido. Debe ser: activa, cancelada, sin asistencia o finalizada",
                    "data": None,
                    "meta": None
                }, 400

            # Validar fecha
            try:
                datetime.strptime(body["fecha"], "%Y-%m-%d")
            except ValueError:
                return {
                    "ok": False,
                    "error": "Fecha inválida. Formato esperado: YYYY-MM-DD",
                    "data": None,
                    "meta": None
                }, 400

            filas = query_crear_reserva_abm(
                body["nombre_sala"],
                body["edificio"],
                body["fecha"],
                int(body["id_turno"]),
                body["estado"]
            )
            return {
                "ok": True,
                "data": {"filas_afectadas": filas},
                "error": None,
                "meta": None
            }, 201
        except Exception as e:
            return {
                "ok": False,
                "error": str(e),
                "data": None,
                "meta": None
            }, 409


    # Actualizar reserva
    @app.put("/Reservas/ABM")
    def put_actualizar_reserva():
        body = request.get_json(force=True)
        required = ["id_reserva", "nombre_sala", "edificio", "fecha", "id_turno", "estado"]

        if not all(k in body for k in required):
            return {
                "ok": False,
                "error": "Faltan campos requeridos",
                "data": None,
                "meta": None
            }, 400

        try:
            # Validar sala existe
            if not query_sala_existe(body["nombre_sala"], body["edificio"]):
                return {
                    "ok": False,
                    "error": "La sala especificada no existe",
                    "data": None,
                    "meta": None
                }, 400

            # Validar turno existe
            if not query_turno_existe(body["id_turno"]):
                return {
                    "ok": False,
                    "error": "El turno especificado no existe",
                    "data": None,
                    "meta": None
                }, 400

            # Validar estado
            if body["estado"] not in ['activa', 'cancelada', 'sin asistencia', 'finalizada']:
                return {
                    "ok": False,
                    "error": "Estado inválido. Debe ser: activa, cancelada, sin asistencia o finalizada",
                    "data": None,
                    "meta": None
                }, 400

            # Validar fecha
            try:
                datetime.strptime(body["fecha"], "%Y-%m-%d")
            except ValueError:
                return {
                    "ok": False,
                    "error": "Fecha inválida. Formato esperado: YYYY-MM-DD",
                    "data": None,
                    "meta": None
                }, 400

            # Verificar si se cambia a "sin asistencia" y sancionar participantes
            id_reserva = int(body["id_reserva"])
            estado_anterior = query_obtener_estado_reserva(id_reserva)

            if body["estado"] == "sin asistencia" and estado_anterior != "sin asistencia":
                # Obtener todos los participantes de la reserva
                participantes = query_obtener_participantes_reserva(id_reserva)

                # Calcular fecha inicio y fin de sanción (2 meses)
                from datetime import timedelta
                fecha_inicio = datetime.now().date()
                fecha_fin = fecha_inicio + timedelta(days=60)

                # Crear sanción para cada participante
                for part in participantes:
                    try:
                        query_crear_sancion(
                            part['ci_participante'],
                            fecha_inicio.isoformat(),
                            fecha_fin.isoformat()
                        )
                    except:
                        pass  # Ignorar si ya existe sanción

            filas = query_actualizar_reserva(
                id_reserva,
                body["nombre_sala"],
                body["edificio"],
                body["fecha"],
                int(body["id_turno"]),
                body["estado"]
            )
            return {
                "ok": True,
                "data": {"filas_afectadas": filas},
                "error": None,
                "meta": None
            }, 200
        except Exception as e:
            return {
                "ok": False,
                "error": str(e),
                "data": None,
                "meta": None
            }, 409


    # Eliminar reserva (cambia estado a eliminada)
    @app.delete("/Reservas/ABM/<int:id_reserva>")
    def delete_eliminar_reserva(id_reserva):
        try:
            reserva = query_obtener_reserva(id_reserva)
            if not reserva:
                return {
                    "ok": False,
                    "error": "Reserva no encontrada",
                    "data": None,
                    "meta": None
                }, 404

            if (reserva.get("estado") or "").strip().lower() == "eliminada":
                return {
                    "ok": True,
                    "data": {"filas_afectadas": 0, "estado": "eliminada"},
                    "error": None,
                    "meta": None
                }, 200

            filas = query_actualizar_estado_reserva(id_reserva, "eliminada")
            if filas > 0:
                return {
                    "ok": True,
                    "data": {"filas_afectadas": filas, "estado": "eliminada"},
                    "error": None,
                    "meta": None
                }, 200

            return {
                "ok": False,
                "error": "No se pudo eliminar la reserva",
                "data": None,
                "meta": None
            }, 409
        except Exception as e:
            return {
                "ok": False,
                "error": str(e),
                "data": None,
                "meta": None
            }, 409


    #El ABM para despues
    @app.post("/reservas")                        # Ruta POST /reservas
    def post_reserva():
        body = request.get_json(force=True)       # Leo JSON del body
        required = ["nombre_sala","edificio","fecha","id_turno"]  # Campos mínimos
        if not all(k in body for k in required):  # Valido que vengan
            return jsonify({"error":"Faltan campos"}), 400
        try:
            filas = bi_crear_reserva(                # Inserto la reserva
                body["nombre_sala"],
                body["edificio"],
                body["fecha"],                    # "YYYY-MM-DD"
                int(body["id_turno"]),
                body.get("estado","activa")       # por defecto "activa"
            )
            return jsonify({"ok": True, "filas_afectadas": filas}), 201
        except Exception as e:                    # Si algo sale mal (ej. UNIQUE)
            return jsonify({"ok": False, "error": str(e)}), 409
