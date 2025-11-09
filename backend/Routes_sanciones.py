# Routes_sanciones.py
from datetime import datetime, timedelta, date, time
from decimal import Decimal
from math import ceil
from flask import g, jsonify, request

from Queries_participantes import query_participante_existe
from Queries_sanciones import bi_query_historial_sanciones_participante, bi_query_historial_sanciones_participante_total, bi_query_sanciones_rol_tipo, query_actualizar_sancion, query_crear_sancion, query_eliminar_sancion, query_listar_sanciones_abm, query_listar_sanciones_abm_total, query_obtener_sancion


def register_sanciones_routes(app, helpers):
    # 7 Cantidad de sanciones por rol y tipo de programa
    @app.get("/Sanciones/rol-tipo")
    def get_sanciones_rol_tipo():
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

        data = bi_query_sanciones_rol_tipo(
            fecha_desde=fecha_desde.isoformat() if fecha_desde else None,
            fecha_hasta=fecha_hasta.isoformat() if fecha_hasta else None
        )
        return {
            "ok": True,
            "data": data,
            "error": None,
            "meta": {"count": len(data)}
        }, 200


    # 11 Historial de sanciones por participante
    @app.get("/Sanciones/Historial")
    def get_historial_sanciones():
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

        limit_param = request.args.get("limit", type=int)
        top_param = request.args.get("top", default=50, type=int)
        effective_limit = limit_param if limit_param is not None else top_param
        limit = max(1, effective_limit if effective_limit is not None else 50)

        page_param = request.args.get("page", default=1, type=int)
        page = page_param if page_param and page_param > 0 else 1

        sort_by = (request.args.get("sort_by") or "fecha_fin").lower()
        sort_dir = (request.args.get("sort_dir") or "desc").lower()
        allowed_sort = {"ci", "nombre", "apellido", "fecha_inicio", "fecha_fin"}
        if sort_by not in allowed_sort:
            sort_by = "fecha_fin"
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

        total = bi_query_historial_sanciones_participante_total(
            fecha_desde=fecha_desde.isoformat() if fecha_desde else None,
            fecha_hasta=fecha_hasta.isoformat() if fecha_hasta else None,
            ci=ci_like,
            nombre=nombre_like,
            apellido=apellido_like
        )
        total_pages = max(1, ceil(total / limit)) if total else 1
        if page > total_pages:
            page = total_pages

        offset = (page - 1) * limit
        data = bi_query_historial_sanciones_participante(
            top=limit,
            fecha_desde=fecha_desde.isoformat() if fecha_desde else None,
            fecha_hasta=fecha_hasta.isoformat() if fecha_hasta else None,
            ci=ci_like,
            nombre=nombre_like,
            apellido=apellido_like,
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


    # Listar sanciones con filtros
    @app.get("/Sanciones/ABM/listar")
    def get_listar_sanciones_abm():
        def to_like(value: str | None):
            if not value or not value.strip():
                return '%'
            return f"%{value.strip()}%"

        ci_participante_raw = request.args.get("ci_participante")
        nombre_raw = request.args.get("nombre")
        apellido_raw = request.args.get("apellido")
        fecha_desde = request.args.get("desde")
        fecha_hasta = request.args.get("hasta")

        limit_param = request.args.get("limit", default=50, type=int)
        limit = max(1, limit_param if limit_param is not None else 50)

        page_param = request.args.get("page", default=1, type=int)
        page = page_param if page_param and page_param > 0 else 1

        sort_by = (request.args.get("sort_by") or "fecha_inicio").lower()
        sort_dir = (request.args.get("sort_dir") or "desc").lower()
        allowed_sort = {"ci_participante", "nombre", "apellido", "fecha_inicio", "fecha_fin"}
        if sort_by not in allowed_sort:
            sort_by = "fecha_inicio"
        if sort_dir not in ("asc", "desc"):
            sort_dir = "desc"

        ci_like = to_like(ci_participante_raw)
        nombre_like = to_like(nombre_raw)
        apellido_like = to_like(apellido_raw)

        try:
            total = query_listar_sanciones_abm_total(ci_like, nombre_like, apellido_like, fecha_desde, fecha_hasta)
            total_pages = max(1, ceil(total / limit)) if total else 1
            if page > total_pages:
                page = total_pages

            offset = (page - 1) * limit
            rows = query_listar_sanciones_abm(
                ci_like,
                nombre_like,
                apellido_like,
                fecha_desde,
                fecha_hasta,
                limit=limit,
                offset=offset,
                sort_column=sort_by,
                sort_direction=sort_dir
            )
            return {
                "ok": True,
                "data": rows,
                "error": None,
                "meta": {
                    "count": len(rows),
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
                "data": None,
                "meta": None
            }, 500


    # Obtener una sanción por PK compuesta
    @app.get("/Sanciones/ABM/<ci>/<fecha_inicio>/<fecha_fin>")
    def get_sancion(ci, fecha_inicio, fecha_fin):
        try:
            row = query_obtener_sancion(ci, fecha_inicio, fecha_fin)
            if not row:
                return {
                    "ok": False,
                    "error": "Sanción no encontrada",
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


    # Crear una sanción
    @app.post("/Sanciones/ABM")
    def post_sancion():
        body = request.get_json(force=True)
        required = ["ci_participante", "fecha_inicio", "fecha_fin"]
        if not all(k in body for k in required):
            return {
                "ok": False,
                "error": "Faltan campos requeridos: ci_participante, fecha_inicio, fecha_fin",
                "data": None,
                "meta": None
            }, 400

        ci_participante = body["ci_participante"]
        fecha_inicio = body["fecha_inicio"]
        fecha_fin = body["fecha_fin"]

        # Validaciones
        if not ci_participante or not fecha_inicio or not fecha_fin:
            return {
                "ok": False,
                "error": "CI participante, fecha inicio y fecha fin no pueden estar vacíos",
                "data": None,
                "meta": None
            }, 400

        # Validar que el participante exista
        if not query_participante_existe(ci_participante):
            return {
                "ok": False,
                "error": f"El participante con CI {ci_participante} no existe",
                "data": None,
                "meta": None
            }, 400

        # Validar que fecha_fin >= fecha_inicio
        try:
            fecha_inicio_dt = datetime.strptime(fecha_inicio, "%Y-%m-%d")
            fecha_fin_dt = datetime.strptime(fecha_fin, "%Y-%m-%d")
            if fecha_fin_dt < fecha_inicio_dt:
                return {
                    "ok": False,
                    "error": "La fecha fin debe ser mayor o igual a la fecha inicio",
                    "data": None,
                    "meta": None
                }, 400
        except ValueError:
            return {
                "ok": False,
                "error": "Formato de fecha inválido. Use YYYY-MM-DD",
                "data": None,
                "meta": None
            }, 400

        try:
            query_crear_sancion(ci_participante, fecha_inicio, fecha_fin)
            return {
                "ok": True,
                "data": {"ci_participante": ci_participante, "fecha_inicio": fecha_inicio, "fecha_fin": fecha_fin},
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


    # Actualizar una sanción
    @app.put("/Sanciones/ABM")
    def put_sancion():
        body = request.get_json(force=True)
        required = ["ci_old", "fecha_inicio_old", "fecha_fin_old", "ci_new", "fecha_inicio_new", "fecha_fin_new"]
        if not all(k in body for k in required):
            return {
                "ok": False,
                "error": "Faltan campos requeridos",
                "data": None,
                "meta": None
            }, 400

        ci_old = body["ci_old"]
        fecha_inicio_old = body["fecha_inicio_old"]
        fecha_fin_old = body["fecha_fin_old"]
        ci_new = body["ci_new"]
        fecha_inicio_new = body["fecha_inicio_new"]
        fecha_fin_new = body["fecha_fin_new"]

        # Validaciones
        if not ci_new or not fecha_inicio_new or not fecha_fin_new:
            return {
                "ok": False,
                "error": "CI participante, fecha inicio y fecha fin no pueden estar vacíos",
                "data": None,
                "meta": None
            }, 400

        # Validar que el participante exista
        if not query_participante_existe(ci_new):
            return {
                "ok": False,
                "error": f"El participante con CI {ci_new} no existe",
                "data": None,
                "meta": None
            }, 400

        # Validar que fecha_fin >= fecha_inicio
        try:
            fecha_inicio_dt = datetime.strptime(fecha_inicio_new, "%Y-%m-%d")
            fecha_fin_dt = datetime.strptime(fecha_fin_new, "%Y-%m-%d")
            if fecha_fin_dt < fecha_inicio_dt:
                return {
                    "ok": False,
                    "error": "La fecha fin debe ser mayor o igual a la fecha inicio",
                    "data": None,
                    "meta": None
                }, 400
        except ValueError:
            return {
                "ok": False,
                "error": "Formato de fecha inválido. Use YYYY-MM-DD",
                "data": None,
                "meta": None
            }, 400

        try:
            query_actualizar_sancion(ci_old, fecha_inicio_old, fecha_fin_old, ci_new, fecha_inicio_new, fecha_fin_new)
            return {
                "ok": True,
                "data": {"ci_participante": ci_new, "fecha_inicio": fecha_inicio_new, "fecha_fin": fecha_fin_new},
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


    # Eliminar una sanción
    @app.delete("/Sanciones/ABM/<ci>/<fecha_inicio>/<fecha_fin>")
    def delete_sancion(ci, fecha_inicio, fecha_fin):
        try:
            filas = query_eliminar_sancion(ci, fecha_inicio, fecha_fin)
            if filas > 0:
                return {
                    "ok": True,
                    "data": {"ci_participante": ci, "fecha_inicio": fecha_inicio, "fecha_fin": fecha_fin},
                    "error": None,
                    "meta": None
                }, 200
            return {
                "ok": False,
                "data": None,
                "error": "Sanci\u00f3n no encontrada",
                "meta": None
            }, 404
        except Exception as e:
            return {
                "ok": False,
                "error": str(e),
                "data": None,
                "meta": None
            }, 409
