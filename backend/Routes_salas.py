# Routes_salas.py
from datetime import datetime, timedelta, date, time
from decimal import Decimal
from math import ceil
from flask import g, jsonify, request

from Queries_participantes import bi_query_promedio_participantes_salas
from Queries_reservas import query_reservas_por_turno
from Queries_salas import bi_query_salas_porcentaje_ocupacion, bi_query_top_salas_reservadas, query_actualizar_sala, query_crear_sala, query_edificio_existe, query_eliminar_sala, query_listar_edificios, query_listar_salas, query_listar_salas_disponibles, query_obtener_sala, query_reactivar_sala
from Queries_turnos import query_obtener_turno


def register_salas_routes(app, helpers):
    _get_current_participant = helpers.get_current_participant
    _participant_can_use_sala = helpers.participant_can_use_sala
    _reservation_has_finished = helpers.reservation_has_finished

    @app.get("/home/salas")
    def home_salas():
        participant = _get_current_participant()
        if not participant:
            return {
                "ok": False,
                "error": "No se encontr\u00f3 el participante asociado al usuario.",
                "data": None,
                "meta": None
            }, 404

        edificio = request.args.get("edificio")
        fecha_raw = request.args.get("fecha")
        id_turno = request.args.get("id_turno", type=int)

        if not edificio or not fecha_raw or not id_turno:
            return {
                "ok": False,
                "error": "Debe indicar edificio, fecha e id_turno.",
                "data": None,
                "meta": None
            }, 400

        try:
            fecha = datetime.strptime(fecha_raw, "%Y-%m-%d").date()
        except ValueError:
            return {
                "ok": False,
                "error": "La fecha debe tener formato YYYY-MM-DD.",
                "data": None,
                "meta": None
            }, 400

        turno = query_obtener_turno(id_turno)
        if not turno:
            return {
                "ok": False,
                "error": "El turno indicado no existe.",
                "data": None,
                "meta": None
            }, 400

        turno_finalizado = _reservation_has_finished(
            fecha,
            turno.get("hora_inicio"),
            turno.get("hora_fin")
        )

        salas = query_listar_salas(None, edificio, None)
        reservas = query_reservas_por_turno(edificio, fecha.isoformat(), id_turno)
        reservas_map = {res["nombre_sala"]: res for res in reservas}

        resultado = []
        for sala in salas:
            reserva = reservas_map.get(sala["nombre_sala"])
            puede_reservar, motivo_restriccion = _participant_can_use_sala(participant, sala.get("tipo_sala"))
            user_puede_reservar = puede_reservar and not turno_finalizado
            motivo_final = "turno_finalizado" if turno_finalizado else motivo_restriccion
            resultado.append({
                "nombre_sala": sala.get("nombre_sala"),
                "edificio": sala.get("edificio"),
                "capacidad": sala.get("capacidad"),
                "tipo_sala": sala.get("tipo_sala"),
                "reservada": bool(reserva),
                "id_reserva": reserva.get("id_reserva") if reserva else None,
                "estado_reserva": reserva.get("estado") if reserva else None,
                "user_puede_reservar": user_puede_reservar,
                "motivo_restriccion": motivo_final
            })

        return {
            "ok": True,
            "data": {
                "salas": resultado,
                "user": participant
            },
            "error": None,
            "meta": {"count": len(resultado)}
        }, 200


    # 1 Salas más resevadas
    @app.get("/Salas/top")               # Ruta GET /salas/top-reservas
    def get_top_salas_reservadas():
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

        limit_param = request.args.get("limit", default=50, type=int)
        limit = max(1, limit_param if limit_param is not None else 50)

        page_param = request.args.get("page", default=1, type=int)
        page = page_param if page_param and page_param > 0 else 1

        sort_by = (request.args.get("sort_by") or "fecha").lower()
        sort_dir = (request.args.get("sort_dir") or "desc").lower()
        allowed_sort = {
            "ci", "nombre", "apellido", "asistencia", "id_reserva",
            "fecha", "hora_inicio", "nombre_sala", "edificio", "estado"
        }
        if sort_by not in allowed_sort:
            sort_by = "fecha"
        if sort_dir not in ("asc", "desc"):
            sort_dir = "desc"

        fecha_desde_raw = request.args.get("desde")  # ej: 2025-08-01
        fecha_hasta_raw = request.args.get("hasta")  # ej: 2025-08-31

        fecha_desde = parse_date(fecha_desde_raw)
        fecha_hasta = parse_date(fecha_hasta_raw)

        nombre_sala_like = to_like(request.args.get("nombre_sala"))
        edificio_like = to_like(request.args.get("edificio"))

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

        data = bi_query_top_salas_reservadas(
            limit=limit,
            fecha_desde=fecha_desde.isoformat() if fecha_desde else None,
            fecha_hasta=fecha_hasta.isoformat() if fecha_hasta else None,
            nombre_sala=nombre_sala_like,
            edificio=edificio_like
        )
        return {
            "ok": True,
            "data": data,
            "error": None,
            "meta": {"count": len(data)}
        }, 200


    # 3 Promedio de participantes por sala
    @app.get("/salas/promedio-participantes")               # Ruta GET /salas/top-reservas
    def get_promedio_participantes_sala():
        def parse_date(value):
            if not value:
                return None
            try:
                return datetime.strptime(value, "%Y-%m-%d").date()
            except ValueError:
                return None

        limit_param = request.args.get("limit", default=50, type=int)
        limit = max(1, limit_param if limit_param is not None else 50)

        page_param = request.args.get("page", default=1, type=int)
        page = page_param if page_param and page_param > 0 else 1

        sort_by = (request.args.get("sort_by") or "fecha").lower()
        sort_dir = (request.args.get("sort_dir") or "desc").lower()
        allowed_sort = {
            "ci", "nombre", "apellido", "asistencia",
            "id_reserva", "fecha", "hora_inicio",
            "nombre_sala", "edificio", "estado"
        }
        if sort_by not in allowed_sort:
            sort_by = "fecha"
        if sort_dir not in ("asc", "desc"):
            sort_dir = "desc"

        fecha_desde_raw = request.args.get("desde")  # ej: 2025-08-01
        fecha_hasta_raw = request.args.get("hasta")  # ej: 2025-08-31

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

        data = bi_query_promedio_participantes_salas(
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


    # 5 Porcentaje de ocupación de salas por edificio
    @app.get("/Salas/Edificios")
    def get_salas_porcentaje_ocupacion():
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

        data = bi_query_salas_porcentaje_ocupacion(
            fecha_desde=fecha_desde.isoformat() if fecha_desde else None,
            fecha_hasta=fecha_hasta.isoformat() if fecha_hasta else None
        )
        return {
            "ok": True,
            "data": data,
            "error": None,
            "meta": {"count": len(data)}
        }, 200


    # Listar salas con filtros
    @app.get("/Salas/ABM/listar")
    def get_listar_salas():
        def to_like(value: str | None):
            if not value or not value.strip():
                return '%'
            return f"%{value.strip()}%"

        nombre_sala_like = to_like(request.args.get("nombre_sala"))
        edificio_like = to_like(request.args.get("edificio"))
        tipo_sala_like = to_like(request.args.get("tipo_sala"))
        solo_eliminadas = (request.args.get("solo_eliminadas") or "").strip().lower() in {"1", "true", "yes", "si", "on"}

        try:
            data = query_listar_salas(
                nombre_sala=nombre_sala_like,
                edificio=edificio_like,
                tipo_sala=tipo_sala_like,
                solo_eliminadas=solo_eliminadas
            )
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


    # Listar edificios disponibles
    @app.get("/Edificios/listar")
    def get_listar_edificios():
        try:
            data = query_listar_edificios()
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


    # Obtener una sala específica
    @app.get("/Salas/ABM/<nombre_sala>/<edificio>")
    def get_obtener_sala(nombre_sala, edificio):
        try:
            data = query_obtener_sala(nombre_sala, edificio)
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
                    "error": "Sala no encontrada",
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


    # Crear sala
    @app.post("/Salas/ABM")
    def post_crear_sala():
        body = request.get_json(force=True)
        required = ["nombre_sala", "edificio", "capacidad", "tipo_sala"]

        if not all(k in body for k in required):
            return {
                "ok": False,
                "error": "Faltan campos requeridos",
                "data": None,
                "meta": None
            }, 400

        try:
            # Validar edificio existe
            if not query_edificio_existe(body["edificio"]):
                return {
                    "ok": False,
                    "error": "El edificio especificado no existe",
                    "data": None,
                    "meta": None
                }, 400

            # Validar capacidad
            capacidad = int(body["capacidad"])
            if capacidad <= 0:
                return {
                    "ok": False,
                    "error": "La capacidad debe ser mayor a 0",
                    "data": None,
                    "meta": None
                }, 400

            # Validar tipo_sala
            if body["tipo_sala"] not in ['libre', 'posgrado', 'docente']:
                return {
                    "ok": False,
                    "error": "Tipo de sala inválido. Debe ser: libre, posgrado o docente",
                    "data": None,
                    "meta": None
                }, 400

            filas = query_crear_sala(
                body["nombre_sala"],
                body["edificio"],
                capacidad,
                body["tipo_sala"]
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


    # Actualizar sala
    @app.put("/Salas/ABM")
    def put_actualizar_sala():
        body = request.get_json(force=True)
        required = ["nombre_sala_old", "edificio_old", "nombre_sala_new", "edificio_new", "capacidad", "tipo_sala"]

        if not all(k in body for k in required):
            return {
                "ok": False,
                "error": "Faltan campos requeridos",
                "data": None,
                "meta": None
            }, 400

        try:
            # Validar edificio nuevo existe
            if not query_edificio_existe(body["edificio_new"]):
                return {
                    "ok": False,
                    "error": "El edificio especificado no existe",
                    "data": None,
                    "meta": None
                }, 400

            # Validar capacidad
            capacidad = int(body["capacidad"])
            if capacidad <= 0:
                return {
                    "ok": False,
                    "error": "La capacidad debe ser mayor a 0",
                    "data": None,
                    "meta": None
                }, 400

            # Validar tipo_sala
            if body["tipo_sala"] not in ['libre', 'posgrado', 'docente']:
                return {
                    "ok": False,
                    "error": "Tipo de sala inválido. Debe ser: libre, posgrado o docente",
                    "data": None,
                    "meta": None
                }, 400

            filas = query_actualizar_sala(
                body["nombre_sala_old"],
                body["edificio_old"],
                body["nombre_sala_new"],
                body["edificio_new"],
                capacidad,
                body["tipo_sala"]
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


    # Eliminar sala
    @app.delete("/Salas/ABM/<nombre_sala>/<edificio>")
    def delete_eliminar_sala(nombre_sala, edificio):
        try:
            filas = query_eliminar_sala(nombre_sala, edificio)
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
                    "error": "Sala no encontrada",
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


    @app.post("/Salas/ABM/<nombre_sala>/<edificio>/reactivar")
    def post_reactivar_sala(nombre_sala, edificio):
        try:
            filas = query_reactivar_sala(nombre_sala, edificio)
            if filas > 0:
                return {
                    "ok": True,
                    "data": {"filas_afectadas": filas},
                    "error": None,
                    "meta": None
                }, 200
            return {
                "ok": False,
                "error": "Sala no encontrada o ya activa",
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


    # Listar salas disponibles
    @app.get("/Salas/listar")
    def get_listar_salas_disponibles():
        try:
            data = query_listar_salas_disponibles()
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
