# Routes_turnos.py
from datetime import datetime, timedelta, date, time
from decimal import Decimal
from math import ceil
from flask import g, jsonify, request

from Queries_turnos import bi_query_top_turnos_salas, bi_query_turnos_demandados, query_listar_turnos, query_listar_turnos_disponibles


def register_turnos_routes(app, helpers):
    # 2 Turnos más demandados
    @app.get("/Reservas/top-turnos")
    def get_turnos_demandados():
        def parse_date(value):
            if not value:
                return None
            try:
                return datetime.strptime(value, "%Y-%m-%d").date()
            except ValueError:
                return None

        limit_param = request.args.get("limit", default=14, type=int)
        limit = max(1, limit_param if limit_param is not None else 14)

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

        data = bi_query_turnos_demandados(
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


    # 10 Turnos mas demandados por sala
    @app.get("/Salas/top-turnos")               # Ruta GET /salas/top-reservas
    def get_top_turnos_salas():
        def parse_date(value):
            if not value:
                return None
            try:
                return datetime.strptime(value, "%Y-%m-%d").date()
            except ValueError:
                return None
        def to_like(value: str | None):
            # Si viene vacío o None -> '%'
            if not value or not value.strip():
                return '%'
            # %texto% para que haga contains (no exacto)
            return f"%{value.strip()}%"

        top_param = request.args.get("top", default=1, type=int)
        top = max(1, top_param if top_param is not None else 1)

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

        data = bi_query_top_turnos_salas(
            top=top,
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


    # Listar turnos disponibles
    @app.get("/Turnos/listar")
    def get_listar_turnos():
        try:
            data = query_listar_turnos()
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


    # Listar turnos disponibles para una sala y fecha específica
    @app.get("/Turnos/disponibles")
    def get_turnos_disponibles():
        nombre_sala = request.args.get("nombre_sala")
        edificio = request.args.get("edificio")
        fecha = request.args.get("fecha")
        id_reserva_excluir = request.args.get("id_reserva_excluir", type=int)

        if not nombre_sala or not edificio or not fecha:
            return {
                "ok": False,
                "error": "Faltan parámetros requeridos: nombre_sala, edificio, fecha",
                "data": [],
                "meta": None
            }, 400

        try:
            data = query_listar_turnos_disponibles(nombre_sala, edificio, fecha, id_reserva_excluir)
            # Convertir reservado a booleano explícitamente
            for turno in data:
                turno['reservado'] = bool(turno['reservado'])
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
