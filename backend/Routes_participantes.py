# Routes_participantes.py
from datetime import datetime, timedelta, date, time
from decimal import Decimal
from math import ceil
from flask import g, jsonify, request
from mysql.connector import Error as MySQLError

from Queries_participantes import bi_query_participantes_top, query_actualizar_asistencia, query_actualizar_participante, query_agregar_participante_reserva, query_crear_participante, query_eliminar_participante, query_eliminar_participante_reserva, query_listar_participantes_abm, query_listar_participantes_detallado, query_listar_participantes_disponibles, query_listar_participantes_dropdown, query_listar_participantes_reserva, query_obtener_participante, query_obtener_participantes_reserva, query_participantes_detalle_por_ci, query_reactivar_participante
from Queries_reservas import (
    bi_query_historial_reservas_participante,
    bi_query_historial_reservas_participante_total,
    query_obtener_reserva,
    query_reserva_incluye_participante,
    query_reserva_tiene_rol,
    query_contar_reservas_activas_en_fecha,
    query_contar_reservas_activas_en_semana,
)
from Queries_salas import query_obtener_sala
from Queries_sanciones import query_participante_sancionado


def register_participantes_routes(app, helpers):
    _forbidden = helpers.forbidden
    _get_current_participant = helpers.get_current_participant
    _normalize_participant_record = helpers.normalize_participant_record
    _normalize_sala_tipo = helpers.normalize_sala_tipo
    _participant_can_use_sala = helpers.participant_can_use_sala
    _participant_is_exempt = helpers.participant_is_exempt_from_limits
    _reservation_has_started = helpers.reservation_has_started
    _reservation_participant_role = helpers.reservation_participant_role

    def _format_db_error(exc: Exception, fallback: str) -> str:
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
                return False, f"{_participant_display_name(detalle, ci_norm)} ya tiene 2 reservas activas en salas libres para la fecha seleccionada."
            reservas_semana = query_contar_reservas_activas_en_semana(ci_norm, fecha_iso)
            if reservas_semana >= 3:
                return False, f"{_participant_display_name(detalle, ci_norm)} ya tiene 3 reservas activas en salas libres esa semana."
        return True, None

    @app.get("/home/participantes")
    def home_participantes():
        participant = _get_current_participant()
        if not participant:
            return {
                "ok": False,
                "error": "No se encontr\u00f3 el participante asociado al usuario.",
                "data": None,
                "meta": None
            }, 404
        busqueda = request.args.get("q")
        data = query_listar_participantes_detallado(busqueda.strip().lower() if busqueda and busqueda.strip() else None)
        normalizados = []
        for fila in data:
            entry = _normalize_participant_record(fila) or {}
            normalizados.append(entry)
        return {
            "ok": True,
            "data": {
                "participantes": normalizados,
                "user_ci": participant.get("ci")
            },
            "error": None,
            "meta": {"count": len(normalizados)}
        }, 200


    @app.get("/home/reservas/<int:id_reserva>/participantes")
    def home_participantes_reserva(id_reserva: int):
        if not _get_current_participant():
            return {
                "ok": False,
                "error": "No se encontr\u00f3 el participante asociado al usuario.",
                "data": [],
                "meta": None
            }, 404
        data = query_listar_participantes_reserva(id_reserva)
        normalizados = []
        for fila in data:
            entry = dict(fila)
            entry["asistencia"] = bool(entry.get("asistencia"))
            entry["sancionado"] = bool(entry.get("sancionado"))
            entry["tipo_sala_admite"] = _normalize_sala_tipo(entry.get("tipo_sala_admite"))
            normalizados.append(entry)
        return {
            "ok": True,
            "data": normalizados,
            "error": None,
            "meta": {"count": len(normalizados)}
        }, 200


    @app.get("/home/reservas/<int:id_reserva>/participantes-disponibles")
    def home_reserva_participantes_disponibles(id_reserva: int):
        participant = _get_current_participant()
        user_ci = participant.get("ci") if participant else None
        if not participant or not user_ci:
            return {
                "ok": False,
                "error": "No se encontr\u00f3 el participante asociado al usuario.",
                "data": [],
                "meta": None
            }, 404
        if not query_reserva_incluye_participante(id_reserva, user_ci):
            return _forbidden("No forma parte de esta reserva.")
        if _reservation_participant_role(id_reserva, user_ci) != "anfitrion":
            return _forbidden("Solo el anfitri\u00f3n puede gestionar la reserva.")

        busqueda_raw = request.args.get("q")
        busqueda = busqueda_raw.strip() if busqueda_raw and busqueda_raw.strip() else None
        data = query_listar_participantes_disponibles(id_reserva, busqueda)
        normalizados = []
        for fila in data:
            entry = _normalize_participant_record(fila) or {}
            normalizados.append(entry)
        return {
            "ok": True,
            "data": normalizados,
            "error": None,
            "meta": {"count": len(normalizados)}
        }, 200


    @app.post("/home/reservas/<int:id_reserva>/participantes")
    def home_agregar_participantes_reserva(id_reserva: int):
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
            return _forbidden("Solo el anfitri\u00f3n puede gestionar la reserva.")

        reserva = query_obtener_reserva(id_reserva)
        if not reserva:
            return {
                "ok": False,
                "error": "La reserva indicada no existe.",
                "data": None,
                "meta": None
            }, 404
        if _reservation_has_started(reserva.get("fecha"), reserva.get("hora_inicio")):
            return _forbidden("No se pueden modificar reservas que ya comenzaron.")

        body = request.get_json(force=True) or {}
        candidatos_payload = body.get("participantes")
        if not isinstance(candidatos_payload, list) or not candidatos_payload:
            return {
                "ok": False,
                "error": "Debe indicar al menos un participante.",
                "data": None,
                "meta": None
            }, 400

        candidatos = []
        for raw_ci in candidatos_payload:
            if raw_ci is None:
                continue
            ci = str(raw_ci).strip()
            if ci:
                candidatos.append(ci)
        if not candidatos:
            return {
                "ok": False,
                "error": "No se proporcionaron participantes v\u00e1lidos.",
                "data": None,
                "meta": None
            }, 400

        existentes_rows = query_obtener_participantes_reserva(id_reserva)
        existentes = {row.get("ci_participante") for row in existentes_rows if row.get("ci_participante")}
        nuevos = []
        for ci in candidatos:
            if ci not in existentes and ci not in nuevos:
                nuevos.append(ci)
        if not nuevos:
            return {
                "ok": False,
                "error": "Todos los participantes indicados ya estaban registrados en la reserva.",
                "data": None,
                "meta": None
            }, 400

        sala = query_obtener_sala(reserva.get("nombre_sala"), reserva.get("edificio"))
        if not sala:
            return {
                "ok": False,
                "error": "No se pudo obtener la sala asociada a la reserva.",
                "data": None,
                "meta": None
            }, 404

        capacidad_raw = sala.get("capacidad")
        capacidad = int(capacidad_raw) if capacidad_raw is not None else None
        if capacidad is not None and len(existentes) + len(nuevos) > capacidad:
            return {
                "ok": False,
                "error": "La selecci\u00f3n supera la capacidad de la sala.",
                "data": None,
                "meta": None
            }, 400

        participantes_detalle = query_participantes_detalle_por_ci(nuevos)
        detalle_map = {fila["ci"]: _normalize_participant_record(fila) for fila in participantes_detalle}
        if len(detalle_map) != len(nuevos):
            return {
                "ok": False,
                "error": "Alguno de los participantes seleccionados no existe.",
                "data": None,
                "meta": None
            }, 400

        nuevos_detalle_map = {ci: detalle_map.get(ci) for ci in nuevos if ci in detalle_map}
        limites_ok, limite_error = _enforce_participant_limits(nuevos_detalle_map, sala.get("tipo_sala"), reserva.get("fecha"))
        if not limites_ok:
            return {
                "ok": False,
                "error": limite_error,
                "data": None,
                "meta": None
            }, 400

        for ci in nuevos:
            detalle = detalle_map.get(ci)
            if not detalle:
                return {
                    "ok": False,
                    "error": f"No se encontr\u00f3 la informaci\u00f3n del participante {ci}.",
                    "data": None,
                    "meta": None
                }, 400
            if detalle.get("sancionado"):
                return {
                    "ok": False,
                    "error": f"El participante {ci} est\u00e1 suspendido.",
                    "data": None,
                    "meta": None
                }, 400
            puede_usar, restriccion = _participant_can_use_sala(detalle, sala.get("tipo_sala"))
            if not puede_usar:
                return {
                    "ok": False,
                    "error": f"El participante {ci} no cumple los requisitos de la sala.",
                    "data": None,
                    "meta": None
                }, 400

        agregados: list[str] = []
        try:
            for ci in nuevos:
                query_agregar_participante_reserva(id_reserva, ci, "participante")
                agregados.append(ci)
        except Exception as exc:
            for ci in agregados:
                try:
                    query_eliminar_participante_reserva(id_reserva, ci)
                except Exception:
                    pass
            return {
                "ok": False,
                "error": _format_db_error(exc, "No se pudo agregar a los participantes."),
                "data": None,
                "meta": None
            }, 409

        total_participantes = len(existentes) + len(agregados)
        return {
            "ok": True,
            "data": {
                "id_reserva": id_reserva,
                "agregados": agregados,
                "total_participantes": total_participantes
            },
            "error": None,
            "meta": None
        }, 201


    @app.delete("/home/reservas/<int:id_reserva>/participantes/<ci_participante>")
    def home_eliminar_participante_reserva(id_reserva: int, ci_participante: str):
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
            return _forbidden("Solo el anfitri\u00f3n puede gestionar la reserva.")

        objetivo_ci = str(ci_participante or "").strip()
        if not objetivo_ci:
            return {
                "ok": False,
                "error": "Debe indicar un participante v\u00e1lido.",
                "data": None,
                "meta": None
            }, 400
        if objetivo_ci == user_ci:
            return {
                "ok": False,
                "error": "El anfitri\u00f3n no puede quitarse a s\u00ed mismo. Debe cancelar la reserva.",
                "data": None,
                "meta": None
            }, 400

        objetivo_rol = _reservation_participant_role(id_reserva, objetivo_ci)
        if not objetivo_rol:
            return {
                "ok": False,
                "error": "El participante indicado no forma parte de la reserva.",
                "data": None,
                "meta": None
            }, 404
        if objetivo_rol == "anfitrion":
            return _forbidden("No se puede quitar al anfitri\u00f3n de la reserva.")

        reserva = query_obtener_reserva(id_reserva)
        if not reserva:
            return {
                "ok": False,
                "error": "La reserva indicada no existe.",
                "data": None,
                "meta": None
            }, 404
        if _reservation_has_started(reserva.get("fecha"), reserva.get("hora_inicio")):
            return _forbidden("No se pueden modificar reservas que ya comenzaron.")

        try:
            filas = query_eliminar_participante_reserva(id_reserva, objetivo_ci)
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
                "error": "No se pudo quitar al participante indicado.",
                "data": None,
                "meta": None
            }, 404

        return {
            "ok": True,
            "data": {
                "id_reserva": id_reserva,
                "participante_eliminado": objetivo_ci
            },
            "error": None,
            "meta": None
        }, 200


    # Listar participantes de una reserva
    @app.get("/Reservas/ABM/<int:id_reserva>/participantes")
    def get_participantes_reserva(id_reserva):
        try:
            data = query_listar_participantes_reserva(id_reserva)
            # Convertir asistencia a booleano explÃ­citamente
            for participante in data:
                participante['asistencia'] = bool(participante['asistencia'])
            return {
                "ok": True,
                "data": data,
                "error": None,
                "meta": {"count": len(data)}
            }, 200
        except Exception as e:
            return {
                "ok": False,
                "error": str(e),
                "data": [],
                "meta": None
            }, 500


    # Listar participantes disponibles (no en la reserva)
    @app.get("/Reservas/ABM/<int:id_reserva>/participantes-disponibles")
    def get_participantes_disponibles(id_reserva):
        try:
            data = query_listar_participantes_disponibles(id_reserva)
            # Convertir sancionado a booleano explÃ­citamente
            for participante in data:
                participante['sancionado'] = bool(participante['sancionado'])
            return {
                "ok": True,
                "data": data,
                "error": None,
                "meta": {"count": len(data)}
            }, 200
        except Exception as e:
            return {
                "ok": False,
                "error": str(e),
                "data": [],
                "meta": None
            }, 500


    # Agregar participante a reserva
    @app.post("/Reservas/ABM/<int:id_reserva>/participantes")
    def post_agregar_participante(id_reserva):
        body = request.get_json(force=True)
        required = ["ci_participante"]

        if not all(k in body for k in required):
            return {
                "ok": False,
                "error": "Falta el campo ci_participante",
                "data": None,
                "meta": None
            }, 400

        ci_participante = str(body.get("ci_participante", "")).strip()
        if not ci_participante:
            return {
                "ok": False,
                "error": "El ci_participante no puede estar vacio.",
                "data": None,
                "meta": None
            }, 400
        rol_value = body.get("rol") or "participante"
        rol = str(rol_value).strip().lower()
        if rol not in ("anfitrion", "participante"):
            return {
                "ok": False,
                "error": "El rol solo puede ser 'anfitrion' o 'participante'.",
                "data": None,
                "meta": None
            }, 400

        try:
            reserva = query_obtener_reserva(id_reserva)
            if not reserva:
                return {
                    "ok": False,
                    "error": "La reserva indicada no existe.",
                    "data": None,
                    "meta": None
                }, 404

            # Validar que el participante no esté sancionado
            if query_participante_sancionado(ci_participante):
                return {
                    "ok": False,
                    "error": "El participante está sancionado y no puede ser agregado a la reserva",
                    "data": None,
                    "meta": None
                }, 400

            if rol == "anfitrion" and query_reserva_tiene_rol(id_reserva, "anfitrion"):
                return {
                    "ok": False,
                    "error": "La reserva ya cuenta con un anfitrion.",
                    "data": None,
                    "meta": None
                }, 409

            detalle_rows = query_participantes_detalle_por_ci([ci_participante])
            if not detalle_rows:
                return {
                    "ok": False,
                    "error": "No se encontró el participante en el sistema.",
                    "data": None,
                    "meta": None
                }, 404
            detalle = _normalize_participant_record(detalle_rows[0]) or {}
            sala_tipo = reserva.get("tipo_sala")
            if not sala_tipo:
                sala = query_obtener_sala(reserva.get("nombre_sala"), reserva.get("edificio"))
                sala_tipo = (sala or {}).get("tipo_sala")
            limites_ok, limite_error = _enforce_participant_limits({ci_participante: detalle}, sala_tipo, reserva.get("fecha"))
            if not limites_ok:
                return {
                    "ok": False,
                    "error": limite_error,
                    "data": None,
                    "meta": None
                }, 400

            filas = query_agregar_participante_reserva(id_reserva, ci_participante, rol)
            return {
                "ok": True,
                "data": {"filas_afectadas": filas, "rol": rol},
                "error": None,
                "meta": None
            }, 201
        except Exception as e:
            return {
                "ok": False,
                "error": _format_db_error(e, "No se pudo agregar al participante."),
                "data": None,
                "meta": None
            }, 409


    # Eliminar participante de reserva
    @app.delete("/Reservas/ABM/<int:id_reserva>/participantes/<ci_participante>")
    def delete_participante_reserva(id_reserva, ci_participante):
        try:
            filas = query_eliminar_participante_reserva(id_reserva, ci_participante)
            if filas > 0:
                return {
                    "ok": True,
                    "data": {"filas_afectadas": filas},
                    "error": None,
                    "meta": None
                }, 200
            else:
                return {
                    "ok": False,
                    "error": "Participante no encontrado en la reserva",
                    "data": None,
                    "meta": None
                }, 404
        except Exception as e:
            return {
                "ok": False,
                "error": str(e),
                "data": None,
                "meta": None
            }, 409


    # Actualizar asistencia de participante
    @app.put("/Reservas/ABM/<int:id_reserva>/participantes/<ci_participante>/asistencia")
    def put_actualizar_asistencia(id_reserva, ci_participante):
        body = request.get_json(force=True)
        required = ["asistencia"]

        if not all(k in body for k in required):
            return {
                "ok": False,
                "error": "Falta el campo asistencia",
                "data": None,
                "meta": None
            }, 400

        try:
            filas = query_actualizar_asistencia(id_reserva, ci_participante, bool(body["asistencia"]))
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


    # Listar participantes con filtros
    @app.get("/Participantes/ABM/listar")
    def get_listar_participantes_abm():
        def to_like(value: str | None):
            if not value or not value.strip():
                return '%'
            return f"%{value.strip()}%"

        nombre = request.args.get("nombre")
        apellido = request.args.get("apellido")
        solo_eliminadas = (request.args.get("solo_eliminadas") or "").strip().lower() in {"1", "true", "yes", "si", "on"}

        # Aplicar LIKE pattern
        nombre = to_like(nombre)
        apellido = to_like(apellido)

        try:
            rows = query_listar_participantes_abm(nombre, apellido, solo_eliminadas=solo_eliminadas)
            return {
                "ok": True,
                "data": rows,
                "error": None,
                "meta": {"count": len(rows)}
            }, 200
        except Exception as e:
            return {
                "ok": False,
                "error": str(e),
                "data": None,
                "meta": None
            }, 500


    # Obtener un participante por CI
    @app.get("/Participantes/ABM/<ci>")
    def get_participante(ci):
        try:
            row = query_obtener_participante(ci)
            if not row:
                return {
                    "ok": False,
                    "error": "Participante no encontrado",
                    "data": None,
                    "meta": None
                }, 404
            return {
                "ok": True,
                "data": row,
                "error": None,
                "meta": None
            }, 200
        except Exception as e:
            return {
                "ok": False,
                "error": str(e),
                "data": None,
                "meta": None
            }, 500


    # Crear un participante
    @app.post("/Participantes/ABM")
    def post_participante():
        body = request.get_json(force=True)
        required = ["ci", "nombre", "apellido", "email"]
        if not all(k in body for k in required):
            return {
                "ok": False,
                "error": "Faltan campos requeridos: ci, nombre, apellido, email",
                "data": None,
                "meta": None
            }, 400

        ci = body["ci"]
        nombre = body["nombre"]
        apellido = body["apellido"]
        email = body["email"]

        # Validaciones
        if not ci or not nombre or not apellido or not email:
            return {
                "ok": False,
                "error": "CI, nombre, apellido y email no pueden estar vacÃ­os",
                "data": None,
                "meta": None
            }, 400

        try:
            query_crear_participante(ci, nombre, apellido, email)
            return {
                "ok": True,
                "data": {"ci": ci},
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


    # Actualizar un participante
    @app.put("/Participantes/ABM")
    def put_participante():
        body = request.get_json(force=True)
        required = ["ci", "nombre", "apellido", "email"]
        if not all(k in body for k in required):
            return {
                "ok": False,
                "error": "Faltan campos requeridos: ci, nombre, apellido, email",
                "data": None,
                "meta": None
            }, 400

        ci = body["ci"]
        nombre = body["nombre"]
        apellido = body["apellido"]
        email = body["email"]

        # Validaciones
        if not ci or not nombre or not apellido or not email:
            return {
                "ok": False,
                "error": "CI, nombre, apellido y email no pueden estar vacÃ­os",
                "data": None,
                "meta": None
            }, 400

        try:
            query_actualizar_participante(ci, nombre, apellido, email)
            return {
                "ok": True,
                "data": {"ci": ci},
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


    # Eliminar un participante
    @app.delete("/Participantes/ABM/<ci>")
    def delete_participante(ci):
        try:
            query_eliminar_participante(ci)
            return {
                "ok": True,
                "data": {"ci": ci},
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


    @app.post("/Participantes/ABM/<ci>/reactivar")
    def post_reactivar_participante(ci):
        try:
            filas = query_reactivar_participante(ci)
            if filas > 0:
                return {
                    "ok": True,
                    "data": {"ci": ci},
                    "error": None,
                    "meta": None
                }, 200
            return {
                "ok": False,
                "error": "Participante no encontrado o ya activo",
                "data": None,
                "meta": None
            }, 404
        except Exception as e:
            return {
                "ok": False,
                "error": _format_db_error(e, "No se pudo agregar al participante."),
                "data": None,
                "meta": None
            }, 409


    # 9 Top participantes con mÃ¡s reservas efectivas
    @app.get("/participantes/Top")
    def get_participantes_top():
        def parse_date(value):
            if not value:
                return None
            try:
                return datetime.strptime(value, "%Y-%m-%d").date()
            except ValueError:
                return None

        limit_param = request.args.get("limit", default=10, type=int)
        limit = max(1, limit_param if limit_param is not None else 10)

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

        data = bi_query_participantes_top(
            limit=limit,
            fecha_desde=fecha_desde.isoformat() if fecha_desde else None,
            fecha_hasta=fecha_hasta.isoformat() if fecha_hasta else None
        )
        return {
            "ok": True,
            "data": data,
            "error": None,
            "meta": {"count": len(data)}
        }, 200


    # 12 Historial de reservas por participante
    @app.get("/participantes/historial-reservas")
    def get_historial_participante():
        def parse_date(value):
            if not value:
                return None
            try:
                return datetime.strptime(value, "%Y-%m-%d").date()
            except ValueError:
                return None
        def to_like(value: str | None):
            # Si viene vacÃ­o o None -> '%'
            if not value or not value.strip():
                return '%'
            # %texto% para que haga contains (no exacto)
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

        fecha_desde_raw = request.args.get("desde")
        fecha_hasta_raw = request.args.get("hasta")

        fecha_desde = parse_date(fecha_desde_raw)
        fecha_hasta = parse_date(fecha_hasta_raw)

        ci_like = to_like(request.args.get("ci"))
        nombre_like = to_like(request.args.get("nombre"))
        apellido_like = to_like(request.args.get("apellido"))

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

        total = bi_query_historial_reservas_participante_total(
            ci=ci_like,
            nombre=nombre_like,
            apellido=apellido_like,
            fecha_desde=fecha_desde.isoformat() if fecha_desde else None,
            fecha_hasta=fecha_hasta.isoformat() if fecha_hasta else None
        )
        total_pages = max(1, ceil(total / limit)) if total else 1
        if page > total_pages:
            page = total_pages

        offset = (page - 1) * limit
        data = bi_query_historial_reservas_participante(
            limit=limit,
            ci=ci_like,
            nombre=nombre_like,
            apellido=apellido_like,
            fecha_desde=fecha_desde.isoformat() if fecha_desde else None,
            fecha_hasta=fecha_hasta.isoformat() if fecha_hasta else None,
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


    # Listar participantes (para dropdown)
    @app.get("/Participantes/listar")
    def get_listar_participantes_dropdown():
        try:
            rows = query_listar_participantes_dropdown()
            return {
                "ok": True,
                "data": rows,
                "error": None,
                "meta": {"count": len(rows)}
            }, 200
        except Exception as e:
            return {
                "ok": False,
                "error": str(e),
                "data": None,
                "meta": None
            }, 500

