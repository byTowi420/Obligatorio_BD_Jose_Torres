"""@file app.py
@brief Punto neuralgico del backend Flask y orquestador del dominio de reservas.

Configura la aplicacion, inicializa threads de mantenimiento, encapsula las
herramientas de autenticacion/token, normaliza entidades del dominio e
inyecta todas las rutas (reservas, salas, sanciones, participantes y turnos).
Cada helper y endpoint expuesto por Flask depende de este archivo, de modo que
Doxygen usa los docstrings siguientes como referencia tecnica.
"""
from flask import Flask, jsonify, request, g    # Flask para rutas y JSON
from datetime import datetime, timedelta, date, time
from decimal import Decimal
from uuid import uuid4
from threading import Event, Thread
import base64
import hashlib
import hmac
import os
from types import SimpleNamespace

from Queries_participantes import query_login_obtener, query_participante_por_correo
from Queries_reservas import query_finalizar_reservas_vencidas, query_obtener_reserva_participante

from Routes_participantes import register_participantes_routes
from Routes_reservas import register_reservas_routes
from Routes_salas import register_salas_routes
from Routes_sanciones import register_sanciones_routes
from Routes_turnos import register_turnos_routes

# ↑ Importo las funciones que hablan con la BD

app = Flask(__name__)                         # Creo la app web

FINALIZAR_RESERVAS_STOP_EVENT = Event()
FINALIZAR_RESERVAS_THREAD: Thread | None = None
FINALIZAR_RESERVAS_STARTED = False


# === TTL y configuración inicial ============================================
# Se calcula cuánto duran los tokens/sesiones y se disparan los procesos que
# dejan al servidor “caliente” (job de reservas vencidas + thread asociado).
def _load_token_ttl() -> timedelta:
    """
    @brief Calcula la duracion de los tokens leyendo la familia de variables TOKEN_TTL_*.
    @return timedelta Ventana de validez que se reutiliza al crear tokens y sesiones.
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
    """
    @brief Arranca el job de finalizacion de reservas si aun no corrio en este proceso.
    @details Llama una vez a finalize_expired_reservations y asegura que el thread daemon quede en ejecucion.
    """
    global FINALIZAR_RESERVAS_STARTED
    if FINALIZAR_RESERVAS_STARTED:
        return
    finalize_expired_reservations()
    _ensure_finalizer_thread()
    FINALIZAR_RESERVAS_STARTED = True


@app.before_request
def _ensure_background_jobs():
    """
    @brief Hook before_request que garantiza que los workers diferidos sigan activos.
    @return None El control vuelve inmediatamente cuando el worker ya estaba vivo.
    """
    # Cada request garantiza que el job de “finalizar reservas” siga activo.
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


# === Sesiones en memoria =====================================================
# Guarda quién está autenticado (cookie AUTH_SESSION) y renueva expiraciones.
def _normalize_role(role: str | None) -> str:
    """
    @brief Normaliza el rol recibido y lo restringe al conjunto permitido (user/bi/admin).
    @param role Cadena proveniente del token o de la BD.
    @return str Rol sanitizado; default user cuando no coincide.
    """
    if not role:
        return ROLE_USER
    normalized = str(role).strip().lower()
    return normalized if normalized in _ALLOWED_ROLES else ROLE_USER


def _cleanup_sessions():
    """
    @brief Recorre el cache en memoria y elimina las sesiones cuyo TTL expiro.
    @details Evita fugas de memoria al limpiar _SESSION_STORE en cada acceso.
    """
    now = datetime.utcnow()
    expired = [sid for sid, entry in _SESSION_STORE.items() if entry["expires"] < now]
    for sid in expired:
        _SESSION_STORE.pop(sid, None)


def _create_session(email: str, role: str) -> str:
    """
    @brief Registra una nueva sesion efimera asociada al email autenticado.
    @param email Correo que identifica al usuario.
    @param role Rol normalizado que se mantiene en memoria.
    @return str Identificador aleatorio que luego se devuelve como cookie AUTH_SESSION.
    """
    _cleanup_sessions()
    session_id = uuid4().hex
    _SESSION_STORE[session_id] = {
        "email": email,
        "role": _normalize_role(role),
        "expires": datetime.utcnow() + SESSION_TTL
    }
    return session_id


def _get_session_user(session_id: str | None) -> tuple[str | None, str | None]:
    """
    @brief Recupera la sesion del cache y renueva su expiracion cuando sigue vigente.
    @param session_id Identificador de sesion proveniente de la cookie.
    @return tuple[str | None, str | None] Email y rol activo o None cuando la sesion no existe.
    """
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
    """
    @brief Elimina del cache la sesion apuntada por el identificador suministrado.
    @param session_id Puede ser None sin provocar efectos secundarios.
    """
    if not session_id:
        return
    _SESSION_STORE.pop(session_id, None)


# === Helpers de dominio y normalización =====================================
# Todo lo relacionado a reservas/participantes pasa primero por aquí:
#   * coerción de fechas/horarios/booleanos
#   * reglas para saber si un participante puede usar una sala
#   * detección de reservas vencidas o en curso
#   * generación/parsing de tokens HMAC
def _normalize_sala_tipo(value: str | None) -> str:
    """
    @brief Homogeneiza los tipos de sala (docente/posgrado/libre) y remueve espacios.
    @param value Valor original proveniente de la BD o del request.
    @return str Tipo normalizado en minusculas.
    """
    if not value:
        return "libre"
    return str(value).strip().lower()


def _normalize_participant_record(record: dict[str, object] | None) -> dict[str, object] | None:
    """
    @brief Clona el registro de participante y normaliza campos booleanos y de rol.
    @param record Dict obtenido desde la capa de queries.
    @return dict[str, object] Registro limpio listo para exponer por JSON.
    """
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
    """
    @brief Restringe el rol dentro de una reserva a anfitrion o participante.
    @param role Cadena recibida desde la BD.
    @return str Rol aceptado por las reglas del dominio.
    """
    if not role:
        return "participante"
    normalized = str(role).strip().lower()
    return normalized if normalized in {"anfitrion", "participante"} else "participante"


def _coerce_date(value) -> date | None:
    """
    @brief Convierte distintos tipos (date, datetime, str) en un objeto date.
    @param value Entrada flexible (string ISO, datetime, etc.).
    @return date | None Valor parseado o None si no fue posible.
    """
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
    """
    @brief Convierte horarios declarados como str/time en objetos time.
    @param value Hora en texto o tipo nativo.
    @return time | None Hora normalizada cuando se pudo interpretar.
    """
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
    """
    @brief Calcula el rango datetime completo de una reserva combinando fecha y horarios.
    @param fecha_value Fecha en cualquiera de los formatos aceptados.
    @param hora_inicio_value Hora declarada para el inicio.
    @param hora_fin_value Hora declarada para el fin (se usa el inicio como fallback).
    @return tuple[datetime | None, datetime | None] Tupla (inicio, fin) normalizada.
    """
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
    """
    @brief Indica si la ventana de la reserva ya comenzo segun la hora del servidor.
    @param fecha_value Fecha programada.
    @param hora_inicio_value Hora de inicio del turno.
    @return bool True cuando ya no se permite iniciar acciones previas.
    """
    start_dt, _ = _reservation_window(fecha_value, hora_inicio_value, hora_inicio_value)
    return bool(start_dt and datetime.now() >= start_dt)


def _reservation_has_finished(fecha_value, hora_inicio_value, hora_fin_value) -> bool:
    """
    @brief Indica si la reserva ya finalizo considerando fecha y hora de fin.
    @param fecha_value Fecha programada.
    @param hora_inicio_value Hora inicial utilizada para el calculo auxiliar.
    @param hora_fin_value Hora final declarada en el turno.
    @return bool True cuando la reserva ya no puede modificarse porque termino.
    """
    _, end_dt = _reservation_window(fecha_value, hora_inicio_value, hora_fin_value)
    return bool(end_dt and datetime.now() >= end_dt)


def _coerce_bool(value) -> bool:
    """
    @brief Interpreta distintos tipos (enteros, Decimal, str) como banderas booleanas del dominio.
    @param value Valor flexible a evaluar.
    @return bool Resultado booleano normalizado.
    """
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
    """
    @brief Busca el rol que tiene un CI dentro de una reserva especifica.
    @param id_reserva Identificador de la reserva.
    @param ci_participante Cedula del participante.
    @return str | None Rol normalizado o None si no participa.
    """
    if not ci_participante:
        return None
    entry = query_obtener_reserva_participante(id_reserva, ci_participante)
    if not entry:
        return None
    return _normalize_reservation_role(entry.get("rol"))


def _reservation_allows_changes(fecha_value, hora_inicio_value) -> bool:
    """
    @brief Determina si todavia se pueden aplicar cambios a una reserva futura.
    @param fecha_value Fecha declarada.
    @param hora_inicio_value Hora de inicio asociada al turno.
    @return bool False cuando ya paso la hora de inicio.
    """
    start_dt, _ = _reservation_window(fecha_value, hora_inicio_value, hora_inicio_value)
    return bool(start_dt and datetime.now() < start_dt)


def _get_current_participant() -> dict[str, object] | None:
    """
    @brief Obtiene y cachea en g el participante asociado al usuario autenticado.
    @return dict[str, object] | None Registro normalizado del participante o None.
    """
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
    """
    @brief Evalua si el participante cumple los requisitos del tipo de sala solicitado.
    @param participant Registro normalizado del participante.
    @param sala_tipo Tipo de sala que se intenta usar.
    @return tuple[bool, str | None] True/False y el motivo de bloqueo cuando aplica.
    """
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


def _participant_is_exempt_from_limits(participant: dict[str, object] | None, sala_tipo: str | None) -> bool:
    """
    @brief Determina si el participante queda exceptuado de los limites diarios/semanales
           segun el tipo de sala que solicita.
    @param participant Registro normalizado del participante.
    @param sala_tipo Tipo de sala que se intenta reservar.
    @return bool True cuando no aplican las restricciones.
    """
    if not participant or not sala_tipo:
        return False
    sala_tipo_norm = _normalize_sala_tipo(sala_tipo)
    tipo_participante = _normalize_sala_tipo(participant.get("tipo_sala_admite"))
    if sala_tipo_norm == "docente" and tipo_participante == "docente":
        return True
    if sala_tipo_norm == "posgrado" and tipo_participante in {"posgrado", "docente"}:
        return True
    return False


def _generate_token(email: str, role: str) -> str:
    """
    @brief Firma un token HMAC con email, rol y expiracion para transporte en headers/cookies.
    @param email Usuario autenticado.
    @param role Rol normalizado asociado al token.
    @return str Token codificado en base64 url-safe.
    """
    expires_at = datetime.utcnow() + TOKEN_TTL
    exp_ts = int(expires_at.timestamp())
    normalized_role = _normalize_role(role)
    payload = f"{email}|{normalized_role}|{exp_ts}"
    signature = hmac.new(TOKEN_SECRET, payload.encode("utf-8"), hashlib.sha256).hexdigest()
    token_raw = f"{payload}|{signature}"
    return base64.urlsafe_b64encode(token_raw.encode("utf-8")).decode("utf-8")


def _parse_token(token: str) -> tuple[str | None, str | None, datetime | None]:
    """
    @brief Decodifica el token firmado, valida la firma y verifica su vencimiento.
    @param token Cadena codificada recibida por header/cookie.
    @return tuple[str | None, str | None, datetime | None] Email, rol y expiracion cuando es valido.
    """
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


# === Worker en background ===================================================
# Hilo que marca como “finalizadas” las reservas vencidas, aun si nadie llama.
def finalize_expired_reservations() -> int:
    """
    @brief Marca como finalizadas las reservas activas cuyo turno ya vencio.
    @return int Cantidad de filas afectadas (0 si no hubo cambios).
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
    """
    @brief Thread daemon que ejecuta finalize_expired_reservations cada minuto mientras la app siga viva.
    """
    while not FINALIZAR_RESERVAS_STOP_EVENT.wait(60):
        with app.app_context():
            finalize_expired_reservations()


def _ensure_finalizer_thread():
    """
    @brief Crea el thread de finalizacion cuando aun no existe o cuando murio inesperadamente.
    """
    global FINALIZAR_RESERVAS_THREAD
    if FINALIZAR_RESERVAS_THREAD is None or not FINALIZAR_RESERVAS_THREAD.is_alive():
        FINALIZAR_RESERVAS_THREAD = Thread(
            target=_finalize_reservations_worker,
            name="FinalizarReservasWorker",
            daemon=True,
        )
        FINALIZAR_RESERVAS_THREAD.start()


def _normalize_path(path: str) -> str:
    """
    @brief Limpia las rutas utilizadas por el middleware (minusculas y sin slash final redundante).
    @param path Ruta de Flask.
    @return str Ruta normalizada.
    """
    if not path:
        return "/"
    if len(path) > 1 and path.endswith("/"):
        path = path[:-1]
    return path.lower()


def _extract_token() -> str | None:
    """
    @brief Lee el header Authorization y devuelve el token Bearer sin el prefijo.
    @return str | None Token crudo o None si no estaba presente.
    """
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        return auth_header[7:].strip()
    return None


def _unauthorized(message: str):
    """
    @brief Construye una respuesta JSON uniforme para errores 401.
    @param message Mensaje legible para UI.
    @return tuple[dict[str, object], int] Payload serializable y status.
    """
    return {
        "ok": False,
        "error": message,
        "data": None,
        "meta": None
    }, 401


def _forbidden(message: str):
    """
    @brief Construye una respuesta JSON uniforme para errores 403.
    @param message Mensaje de error a exponer.
    @return tuple[dict[str, object], int] Payload serializable y status.
    """
    return {
        "ok": False,
        "error": message,
        "data": None,
        "meta": None
    }, 403


# === Registro de rutas y helpers compartidos ================================
# Se empaqueta la “caja de herramientas” privada y se inyecta en los módulos
# Routes_* para que cada dominio (reservas, salas, etc.) reutilice exactamente
# la misma lógica.
route_helpers = SimpleNamespace(
    get_current_participant=_get_current_participant,
    participant_can_use_sala=_participant_can_use_sala,
    participant_is_exempt_from_limits=_participant_is_exempt_from_limits,
    reservation_participant_role=_reservation_participant_role,
    reservation_has_started=_reservation_has_started,
    reservation_has_finished=_reservation_has_finished,
    reservation_allows_changes=_reservation_allows_changes,
    normalize_participant_record=_normalize_participant_record,
    normalize_sala_tipo=_normalize_sala_tipo,
    normalize_reservation_role=_normalize_reservation_role,
    forbidden=_forbidden,
)

register_reservas_routes(app, route_helpers)
register_salas_routes(app, route_helpers)
register_participantes_routes(app, route_helpers)
register_sanciones_routes(app, route_helpers)
register_turnos_routes(app, route_helpers)


# === Autorización y middleware ==============================================
# Filtros previos a cada request: normalizan paths, validan tokens/cookies,
# aplican reglas por rol y restringen el alcance de cada tipo de usuario.
def _enforce_role_permissions(path: str, method: str, role: str | None):
    """
    @brief Aplica las reglas de autorizacion por rol antes de ejecutar la ruta.
    @param path Ruta normalizada solicitada.
    @param method Verbo HTTP asociado a la request.
    @param role Rol del usuario autenticado.
    @return tuple[dict[str, object], int] | None Respuesta de error cuando se bloquea el acceso.
    """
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
    """
    @brief Middleware before_request que valida tokens/cookies y popula g.current_user/g.current_role.
    @return tuple[dict[str, object], int] | None Respuesta de error si la autenticacion falla.
    """
    if request.method == "OPTIONS":
        return

    path = _normalize_path(request.path)
    if path in _PUBLIC_PATHS or path.startswith("/static"):
        return

    token = _extract_token()
    if not token:
        token = request.cookies.get("AUTH_TOKEN")
    if not token:
        token = request.args.get("auth_token") or request.args.get("token")
    if not token:
        print(f"[AUTH] Missing credentials for {request.method} {request.path}")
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


# === Endpoints de autenticación =============================================
# Únicas rutas que permanecen en app.py; el resto vive en Routes_* y usa estos
# helpers para mantener coherencia.
@app.post("/auth/login")
def auth_login():
    """
    @brief Endpoint POST /auth/login que valida credenciales y emite el token + cookie.
    @return tuple[Response, int] Respuesta JSON con token o error segun corresponda.
    """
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
    return response, 200


@app.get("/auth/me")
def auth_me():
    """
    @brief Endpoint GET /auth/me que devuelve email y rol vigente usando el contexto de la request.
    @return tuple[dict[str, object], int] Respuesta 200 o 401.
    """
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
    """
    @brief Endpoint POST /auth/logout que invalida la cookie AUTH_TOKEN en el navegador.
    @return tuple[Response, int] Payload estandar indicando que la sesion fue cerrada.
    """
    resp_body = {
        "ok": True,
        "error": None,
        "data": None,
        "meta": None
    }
    response = jsonify(resp_body)
    response.set_cookie("AUTH_TOKEN", "", expires=0, max_age=0, path="/", samesite="Lax", httponly=True, secure=request.is_secure)
    return response, 200


if __name__ == "__main__":                    # Si corro "python app.py"
    app.run(debug=True)                       # Levanta servidor en :5000
