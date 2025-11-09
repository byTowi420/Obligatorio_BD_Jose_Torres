# app.py
from flask import Flask, jsonify, request, g    # Flask para rutas y JSON
from datetime import datetime, timedelta, date, time
from decimal import Decimal
from math import ceil
from uuid import uuid4
from threading import Event, Thread
import base64
import hashlib
import hmac
import os
from Queries import (
    query_top_salas_reservadas, crear_reserva, query_turnos_demandados,
    query_promedio_participantes_salas, query_historial_reservas_participante,
    query_top_turnos_salas, query_reservas_carrera_facultad,
    query_salas_porcentaje_ocupacion, query_reservas_asistencias_rol_tipo,
    query_sanciones_rol_tipo, query_reservas_ratio_uso, query_participantes_top,
    query_historial_sanciones_participante, query_historial_reservas_participante_total,
    query_historial_sanciones_participante_total
)
from ABM_Queries import (
    query_listar_salas, query_obtener_sala, query_crear_sala,
    query_actualizar_sala, query_eliminar_sala, query_listar_edificios,
    query_edificio_existe,
    query_listar_reservas, query_obtener_reserva, query_crear_reserva_abm,
    query_actualizar_reserva, query_actualizar_estado_reserva, query_eliminar_reserva, query_listar_turnos,
    query_obtener_turno, query_sala_existe, query_turno_existe, query_listar_participantes_reserva,
    query_agregar_participante_reserva, query_eliminar_participante_reserva,
    query_actualizar_asistencia, query_listar_participantes_disponibles,
    query_listar_salas_disponibles, query_listar_reservas_participante,
    query_listar_participantes_abm, query_obtener_participante, query_crear_participante,
    query_actualizar_participante, query_eliminar_participante, query_login_obtener,
    query_listar_sanciones_abm, query_obtener_sancion, query_crear_sancion,
    query_actualizar_sancion, query_eliminar_sancion, query_participante_existe,
    query_listar_participantes_dropdown, query_participante_sancionado,
    query_obtener_participantes_reserva, query_obtener_estado_reserva,
    query_listar_turnos_disponibles, query_listar_reservas_total,
    query_listar_sanciones_abm_total, query_participante_por_correo,
    query_reservas_por_turno, query_obtener_reserva_por_slot,
    query_listar_participantes_detallado, query_participantes_detalle_por_ci,
    query_reserva_incluye_participante, query_reserva_tiene_rol,
    query_obtener_reserva_participante, query_finalizar_reservas_vencidas
)

# ↑ Importo las funciones que hablan con la BD

app = Flask(__name__)                         # Creo la app web

FINALIZAR_RESERVAS_STOP_EVENT = Event()
FINALIZAR_RESERVAS_THREAD: Thread | None = None
FINALIZAR_RESERVAS_STARTED = False


def _load_token_ttl() -> timedelta:
    """
    Resolve token lifetime from environment variables.
    Prefers seconds, then hours, then days. Defaults to ~10 years.
    """
    def _parse_positive(value: str) -> float | None:
        try:
            parsed = float(value)
            return parsed if parsed > 0 else None
        except (TypeError, ValueError):
            return None

    for env_var, multiplier in (
        ("TOKEN_TTL_SECONDS", 1),
        ("TOKEN_TTL_MINUTES", 60),
        ("TOKEN_TTL_HOURS", 3600),
        ("TOKEN_TTL_DAYS", 86400),
    ):
        raw = os.environ.get(env_var)
        if raw:
            parsed = _parse_positive(raw)
            if parsed is not None:
                seconds = int(parsed * multiplier)
                if seconds > 0:
                    return timedelta(seconds=seconds)

    # Default: effectively "no expiry unless server restarts" (~10 years)
    return timedelta(days=3650)


TOKEN_TTL = _load_token_ttl()


def _setup_background_jobs():
    global FINALIZAR_RESERVAS_STARTED
    if FINALIZAR_RESERVAS_STARTED:
        return
    finalize_expired_reservations()
    _ensure_finalizer_thread()
    FINALIZAR_RESERVAS_STARTED = True


@app.before_request
def _ensure_background_jobs():
    _setup_background_jobs()

TOKEN_SECRET = os.environ.get("TOKEN_SECRET", "dev-secret-key").encode("utf-8")
_PUBLIC_PATHS = {"/auth/login", "/auth/logout"}
ROLE_ADMIN = "admin"
ROLE_BI = "bi"
ROLE_USER = "user"
_ALLOWED_ROLES = {ROLE_ADMIN, ROLE_BI, ROLE_USER}
_REPORT_PREFIXES = (
    "/salas/top",
    "/salas/promedio-participantes",
    "/reservas/top-turnos",
    "/reservas/carreras",
    "/salas/edificios",
    "/reservas/rol-tipo",
    "/sanciones/rol-tipo",
    "/reservas/ratio-uso",
    "/participantes/top",
    "/participantes/historial-reservas",
    "/salas/top-turnos",
    "/sanciones/historial",
)
_ALWAYS_ALLOWED_AUTH_PATHS = {"/auth/me"}

SESSION_TTL = timedelta(days=3650)
_SESSION_STORE: dict[str, dict[str, datetime | str]] = {}


def _normalize_role(role: str | None) -> str:
    if not role:
        return ROLE_USER
    normalized = str(role).strip().lower()
    return normalized if normalized in _ALLOWED_ROLES else ROLE_USER


def _cleanup_sessions():
    now = datetime.utcnow()
    expired = [sid for sid, entry in _SESSION_STORE.items() if entry["expires"] < now]
    for sid in expired:
        _SESSION_STORE.pop(sid, None)


def _create_session(email: str, role: str) -> str:
    _cleanup_sessions()
    session_id = uuid4().hex
    _SESSION_STORE[session_id] = {
        "email": email,
        "role": _normalize_role(role),
        "expires": datetime.utcnow() + SESSION_TTL
    }
    return session_id


def _get_session_user(session_id: str | None) -> tuple[str | None, str | None]:
    if not session_id:
        return None, None
    entry = _SESSION_STORE.get(session_id)
    if not entry:
        return None, None
    if entry["expires"] < datetime.utcnow():
        _SESSION_STORE.pop(session_id, None)
        return None, None
    entry["expires"] = datetime.utcnow() + SESSION_TTL
    email = entry.get("email")
    if not email:
        return None, None
    return str(email), _normalize_role(entry.get("role"))


def _invalidate_session(session_id: str | None):
    if not session_id:
        return
    _SESSION_STORE.pop(session_id, None)


def _normalize_sala_tipo(value: str | None) -> str:
    if not value:
        return "libre"
    return str(value).strip().lower()


def _normalize_participant_record(record: dict[str, object] | None) -> dict[str, object] | None:
    if not record:
        return None
    normalized = dict(record)
    normalized["sancionado"] = _coerce_bool(record.get("sancionado"))
    normalized["tipo_sala_admite"] = _normalize_sala_tipo(record.get("tipo_sala_admite"))
    if "asistencia" in normalized:
        normalized["asistencia"] = _coerce_bool(normalized.get("asistencia"))
    if "rol" in normalized:
        normalized["rol"] = _normalize_reservation_role(normalized.get("rol"))
    normalized.pop("es_docente", None)
    normalized.pop("es_posgrado", None)
    return normalized


def _normalize_reservation_role(role: str | None) -> str:
    if not role:
        return "participante"
    normalized = str(role).strip().lower()
    return normalized if normalized in {"anfitrion", "participante"} else "participante"


def _coerce_date(value) -> date | None:
    if isinstance(value, date):
        return value
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, str):
        for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
            try:
                return datetime.strptime(value, fmt).date()
            except ValueError:
                continue
    return None


def _coerce_time(value) -> time | None:
    if isinstance(value, time):
        return value
    if isinstance(value, str):
        for fmt in ("%H:%M", "%H:%M:%S"):
            try:
                return datetime.strptime(value, fmt).time()
            except ValueError:
                continue
    return None


def _reservation_window(fecha_value, hora_inicio_value, hora_fin_value):
    fecha = _coerce_date(fecha_value)
    inicio = _coerce_time(hora_inicio_value)
    fin = _coerce_time(hora_fin_value) or inicio
    if not fecha or not inicio:
        return None, None
    start_dt = datetime.combine(fecha, inicio)
    end_dt = datetime.combine(fecha, fin) if fin else start_dt
    if end_dt < start_dt:
        end_dt = start_dt
    return start_dt, end_dt


def _reservation_has_started(fecha_value, hora_inicio_value) -> bool:
    start_dt, _ = _reservation_window(fecha_value, hora_inicio_value, hora_inicio_value)
    return bool(start_dt and datetime.now() >= start_dt)


def _reservation_has_finished(fecha_value, hora_inicio_value, hora_fin_value) -> bool:
    _, end_dt = _reservation_window(fecha_value, hora_inicio_value, hora_fin_value)
    return bool(end_dt and datetime.now() >= end_dt)


def _coerce_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    if isinstance(value, Decimal):
        return value != 0
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"1", "true", "t", "yes", "y", "si", "sí"}:
            return True
        if lowered in {"0", "false", "f", "no", "n"}:
            return False
    return bool(value)


def _reservation_participant_role(id_reserva: int, ci_participante: str | None) -> str | None:
    if not ci_participante:
        return None
    entry = query_obtener_reserva_participante(id_reserva, ci_participante)
    if not entry:
        return None
    return _normalize_reservation_role(entry.get("rol"))


def _reservation_allows_changes(fecha_value, hora_inicio_value) -> bool:
    start_dt, _ = _reservation_window(fecha_value, hora_inicio_value, hora_inicio_value)
    return bool(start_dt and datetime.now() < start_dt)


def _get_current_participant() -> dict[str, object] | None:
    if getattr(g, "_current_participant_loaded", False):
        return getattr(g, "_current_participant", None)
    email = getattr(g, "current_user", None)
    if not email:
        g._current_participant = None
        g._current_participant_loaded = True
        return None
    participant = query_participante_por_correo(email)
    normalized = _normalize_participant_record(participant)
    g._current_participant = normalized
    g._current_participant_loaded = True
    return normalized


def _participant_can_use_sala(participant: dict[str, object] | None, sala_tipo: str) -> tuple[bool, str | None]:
    if not participant:
        return False, "sin_participante"
    if participant.get("sancionado"):
        return False, "suspendido"
    sala_tipo_norm = _normalize_sala_tipo(sala_tipo)
    tipo_participante = _normalize_sala_tipo(participant.get("tipo_sala_admite"))
    if sala_tipo_norm == "docente":
        if tipo_participante == "docente":
            return True, None
        return False, "requiere_docente"
    if sala_tipo_norm == "posgrado":
        if tipo_participante in ("posgrado", "docente"):
            return True, None
        return False, "requiere_posgrado"
    return True, None


def _generate_token(email: str, role: str) -> str:
    expires_at = datetime.utcnow() + TOKEN_TTL
    exp_ts = int(expires_at.timestamp())
    normalized_role = _normalize_role(role)
    payload = f"{email}|{normalized_role}|{exp_ts}"
    signature = hmac.new(TOKEN_SECRET, payload.encode("utf-8"), hashlib.sha256).hexdigest()
    token_raw = f"{payload}|{signature}"
    return base64.urlsafe_b64encode(token_raw.encode("utf-8")).decode("utf-8")


def _parse_token(token: str) -> tuple[str | None, str | None, datetime | None]:
    try:
        decoded = base64.urlsafe_b64decode(token.encode("utf-8")).decode("utf-8")
        parts = decoded.split("|")
        if len(parts) != 4:
            return None, None, None
        email, role, exp_str, signature = parts
        payload = f"{email}|{role}|{exp_str}"
        expected_sig = hmac.new(TOKEN_SECRET, payload.encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected_sig):
            return None, None, None
        expires_at = datetime.fromtimestamp(int(exp_str))
        if datetime.utcnow() > expires_at:
            return None, None, None
        return email, _normalize_role(role), expires_at
    except Exception:
        return None, None, None


def finalize_expired_reservations() -> int:
    """
    Marca como finalizadas las reservas activas cuyo turno ya finalizó.
    """
    try:
        afectados = query_finalizar_reservas_vencidas()
        if afectados:
            app.logger.info("Reservas finalizadas automáticamente: %s", afectados)
        return afectados or 0
    except Exception as exc:
        app.logger.error("Error al finalizar reservas vencidas: %s", exc)
        return 0


def _finalize_reservations_worker():
    while not FINALIZAR_RESERVAS_STOP_EVENT.wait(60):
        with app.app_context():
            finalize_expired_reservations()


def _ensure_finalizer_thread():
    global FINALIZAR_RESERVAS_THREAD
    if FINALIZAR_RESERVAS_THREAD is None or not FINALIZAR_RESERVAS_THREAD.is_alive():
        FINALIZAR_RESERVAS_THREAD = Thread(
            target=_finalize_reservations_worker,
            name="FinalizarReservasWorker",
            daemon=True,
        )
        FINALIZAR_RESERVAS_THREAD.start()


def _normalize_path(path: str) -> str:
    if not path:
        return "/"
    if len(path) > 1 and path.endswith("/"):
        path = path[:-1]
    return path.lower()


def _extract_token() -> str | None:
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        return auth_header[7:].strip()
    return None


def _unauthorized(message: str):
    return {
        "ok": False,
        "error": message,
        "data": None,
        "meta": None
    }, 401


def _forbidden(message: str):
    return {
        "ok": False,
        "error": message,
        "data": None,
        "meta": None
    }, 403


def _enforce_role_permissions(path: str, method: str, role: str | None):
    normalized_path = _normalize_path(path)
    normalized_role = _normalize_role(role)

    if normalized_path in _ALWAYS_ALLOWED_AUTH_PATHS:
        return None

    if normalized_role == ROLE_ADMIN:
        return None

    if normalized_role == ROLE_BI:
        for prefix in _REPORT_PREFIXES:
            if normalized_path.startswith(prefix):
                return None
        if normalized_path.startswith("/home"):
            return None
        return _forbidden("No tiene permisos para acceder a este recurso.")

    if normalized_role == ROLE_USER:
        if normalized_path in ("/", "/home") or normalized_path.startswith("/home/"):
            return None
        return _forbidden("No tiene permisos para acceder a este recurso.")

    return _forbidden("No tiene permisos para acceder a este recurso.")


@app.before_request
def require_auth():
    if request.method == "OPTIONS":
        return

    path = _normalize_path(request.path)
    if path in _PUBLIC_PATHS or path.startswith("/static"):
        return

    session_id = request.cookies.get("AUTH_SESSION")
    session_email, session_role = _get_session_user(session_id)
    if session_email:
        g.current_user = session_email
        g.current_role = session_role
        auth_error = _enforce_role_permissions(path, request.method, session_role)
        if auth_error:
            return auth_error
        return

    token = _extract_token()
    if not token:
        token = request.cookies.get("AUTH_TOKEN")
    if not token:
        token = request.args.get("auth_token") or request.args.get("token")
    if not token:
        print(f"[AUTH] Missing token for {request.method} {request.path}")
        return _unauthorized("No autorizado.")

    email, role, expires_at = _parse_token(token)
    if not email or not role or not expires_at:
        print(f"[AUTH] Invalid token for {request.method} {request.path}")
        return _unauthorized("No autorizado.")

    g.current_user = email
    g.current_role = role
    auth_error = _enforce_role_permissions(path, request.method, role)
    if auth_error:
        return auth_error


@app.post("/auth/login")
def auth_login():
    body = request.get_json(force=True)
    correo = (body or {}).get("correo")
    contrasenia = (body or {}).get("contrasenia")

    if not correo or not contrasenia:
        return {
            "ok": False,
            "error": "Correo y contrase\u00f1a son requeridos.",
            "data": None,
            "meta": None
        }, 400

    row = query_login_obtener(correo)
    if not row or row.get("contrasenia") != contrasenia:
        return _unauthorized("Credenciales inv\u00e1lidas.")

    role = _normalize_role(row.get("rango"))
    token = _generate_token(correo, role)
    resp_body = {
        "ok": True,
        "error": None,
        "data": {"token": token, "email": correo, "role": role},
        "meta": None
    }
    response = jsonify(resp_body)
    response.set_cookie(
        "AUTH_TOKEN",
        token,
        httponly=True,
        samesite="Lax",
        secure=request.is_secure,
        path="/",
        max_age=int(TOKEN_TTL.total_seconds())
    )
    session_id = _create_session(correo, role)
    response.set_cookie(
        "AUTH_SESSION",
        session_id,
        httponly=True,
        samesite="Lax",
        secure=request.is_secure,
        path="/",
        max_age=int(SESSION_TTL.total_seconds())
    )
    return response, 200


@app.get("/auth/me")
def auth_me():
    email = getattr(g, "current_user", None)
    if not email:
        return _unauthorized("No autorizado.")
    role = _normalize_role(getattr(g, "current_role", None))
    return {
        "ok": True,
        "error": None,
        "data": {"email": email, "role": role},
        "meta": None
    }, 200


@app.post("/auth/logout")
def auth_logout():
    resp_body = {
        "ok": True,
        "error": None,
        "data": None,
        "meta": None
    }
    response = jsonify(resp_body)
    response.set_cookie("AUTH_TOKEN", "", expires=0, max_age=0, path="/", samesite="Lax", httponly=True, secure=request.is_secure)
    response.set_cookie("AUTH_SESSION", "", expires=0, max_age=0, path="/", samesite="Lax", httponly=True, secure=request.is_secure)
    _invalidate_session(request.cookies.get("AUTH_SESSION"))
    return response, 200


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

    salas = query_listar_salas(None, edificio, None)
    reservas = query_reservas_por_turno(edificio, fecha.isoformat(), id_turno)
    reservas_map = {res["nombre_sala"]: res for res in reservas}

    resultado = []
    for sala in salas:
        reserva = reservas_map.get(sala["nombre_sala"])
        puede_reservar, motivo_restriccion = _participant_can_use_sala(participant, sala.get("tipo_sala"))
        resultado.append({
            "nombre_sala": sala.get("nombre_sala"),
            "edificio": sala.get("edificio"),
            "capacidad": sala.get("capacidad"),
            "tipo_sala": sala.get("tipo_sala"),
            "reservada": bool(reserva),
            "id_reserva": reserva.get("id_reserva") if reserva else None,
            "estado_reserva": reserva.get("estado") if reserva else None,
            "user_puede_reservar": puede_reservar,
            "motivo_restriccion": motivo_restriccion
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
            "error": str(exc),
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
            "error": str(exc),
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
            "error": str(exc),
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

    data = query_top_salas_reservadas(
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

    data = query_turnos_demandados(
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

    data = query_promedio_participantes_salas(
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

    data = query_reservas_carrera_facultad(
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

    data = query_salas_porcentaje_ocupacion(
        fecha_desde=fecha_desde.isoformat() if fecha_desde else None,
        fecha_hasta=fecha_hasta.isoformat() if fecha_hasta else None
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

    data = query_reservas_asistencias_rol_tipo(
        fecha_desde=fecha_desde.isoformat() if fecha_desde else None,
        fecha_hasta=fecha_hasta.isoformat() if fecha_hasta else None
    )
    return {
        "ok": True,
        "data": data,
        "error": None,
        "meta": {"count": len(data)}
    }, 200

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

    data = query_sanciones_rol_tipo(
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

    data = query_reservas_ratio_uso(
        fecha_desde=fecha_desde.isoformat() if fecha_desde else None,
        fecha_hasta=fecha_hasta.isoformat() if fecha_hasta else None
    )
    return {
        "ok": True,
        "data": data,
        "error": None,
        "meta": {"count": len(data)}
    }, 200

# 9 Top participantes con más reservas efectivas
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

    data = query_participantes_top(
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

    data = query_top_turnos_salas(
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
        # Si viene vacío o None -> '%'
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

    total = query_historial_reservas_participante_total(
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
    data = query_historial_reservas_participante(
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

    total = query_historial_sanciones_participante_total(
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
    data = query_historial_sanciones_participante(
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


# ==================== ABM SALAS ====================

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

    try:
        data = query_listar_salas(
            nombre_sala=nombre_sala_like,
            edificio=edificio_like,
            tipo_sala=tipo_sala_like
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


# ==================== ABM RESERVAS ====================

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

# Listar participantes de una reserva
@app.get("/Reservas/ABM/<int:id_reserva>/participantes")
def get_participantes_reserva(id_reserva):
    try:
        data = query_listar_participantes_reserva(id_reserva)
        # Convertir asistencia a booleano explícitamente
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
        # Convertir sancionado a booleano explícitamente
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
            "error": str(e),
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

# ==================== ABM PARTICIPANTES ====================

# Listar participantes con filtros
@app.get("/Participantes/ABM/listar")
def get_listar_participantes_abm():
    def to_like(value: str | None):
        if not value or not value.strip():
            return '%'
        return f"%{value.strip()}%"

    nombre = request.args.get("nombre")
    apellido = request.args.get("apellido")

    # Aplicar LIKE pattern
    nombre = to_like(nombre)
    apellido = to_like(apellido)

    try:
        rows = query_listar_participantes_abm(nombre, apellido)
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
            "error": "CI, nombre, apellido y email no pueden estar vacíos",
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
            "error": "CI, nombre, apellido y email no pueden estar vacíos",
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

# ==================== ABM SANCIONES ====================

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


#El ABM para despues
@app.post("/reservas")                        # Ruta POST /reservas
def post_reserva():
    body = request.get_json(force=True)       # Leo JSON del body
    required = ["nombre_sala","edificio","fecha","id_turno"]  # Campos mínimos
    if not all(k in body for k in required):  # Valido que vengan
        return jsonify({"error":"Faltan campos"}), 400
    try:
        filas = crear_reserva(                # Inserto la reserva
            body["nombre_sala"],
            body["edificio"],
            body["fecha"],                    # "YYYY-MM-DD"
            int(body["id_turno"]),
            body.get("estado","activa")       # por defecto "activa"
        )
        return jsonify({"ok": True, "filas_afectadas": filas}), 201
    except Exception as e:                    # Si algo sale mal (ej. UNIQUE)
        return jsonify({"ok": False, "error": str(e)}), 409

if __name__ == "__main__":                    # Si corro "python app.py"
    app.run(debug=True)                       # Levanta servidor en :5000
