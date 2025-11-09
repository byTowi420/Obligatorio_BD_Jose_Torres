app.py Overview

backend/app.py (lines 1-402) arranca configurando Flask, dependencias generales y los registros de rutas. Se define el SimpleNamespace route_helpers con accesos a helpers internos y se invocan register_*_routes para cargar los endpoints desde los nuevos módulos por dominio (reservas, salas, participantes, sanciones y turnos).
backend/app.py (lines 99-170) (_load_token_ttl, constantes y setup) resuelve TTL dinámico para tokens/sesiones y deja listo el hilo que finaliza reservas vencidas.
backend/app.py (lines 178-213) mantiene un store en memoria de sesiones (cookies AUTH_SESSION) y operaciones para crearlas, extenderlas e invalidarlas.
backend/app.py (lines 218-366) es la zona de helpers de dominio: normalización de participantes/salas, coerciones de fechas/booleanos, cálculo de ventanas de reserva, validaciones de rol/asistencia y helpers para tokens (_generate_token, _parse_token).
backend/app.py (lines 389-409) controla el job en background que marca reservas vencidas usando query_finalizar_reservas_vencidas.
backend/app.py (lines 420-476) contiene utilidades de autorización (_normalize_path, _extract_token, _unauthorized, _forbidden, _enforce_role_permissions).
backend/app.py (lines 431-470) define los before_request que ejecutan la lógica de background y auth antes de cada request.
backend/app.py (lines 471-534) expone las rutas locales restantes: /auth/login, /auth/me, /auth/logout (todo lo demás se mueve a los módulos Routes_*).
backend/app.py (lines 598-1341) (que antes alojaba los endpoints) ya no existe aquí; en su lugar las funciones viven en los archivos backend/Routes_*.py, pero siguen utilizando estos helpers gracias al route_helpers.
Cómo se arma el flujo

app = Flask(__name__) inicializa la aplicación.
_setup_background_jobs se ejecuta antes de cada request para asegurar que el thread que finaliza reservas esté activo.
route_helpers empaqueta funciones privadas (acceso al participante actual, validaciones, normalizaciones, etc.). Cada archivo Routes_* recibe ese paquete y registra sus endpoints (register_reservas_routes, etc.), evitando duplicar lógica.
Autenticación: require_auth (en el @app.before_request de backend/app.py (lines 431-470)) primero intenta validar la cookie de sesión; si falla, verifica tokens HMAC (_parse_token). Dependiendo del rol aplica _enforce_role_permissions, permitiendo que BI acceda únicamente a reportes y /home, y que usuarios normales se restrinjan a /home.
Los endpoints /auth/* generan tokens y sesiones; los demás endpoints viven en los módulos específicos pero siguen usando los queries y helpers importados aquí.
En resumen, app.py ahora es el “núcleo” que prepara infraestructura (config, seguridad, helpers) y delega el resto de los endpoints a los módulos especializados, manteniendo una separación clara entre capas.