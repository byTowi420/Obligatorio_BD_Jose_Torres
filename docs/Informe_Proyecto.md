# Informe del trabajo realizado

## 1. Decisiones de implementacion

### Backend (Flask + MySQL)
- **Separacion por dominios**: `app.py` actua como orquestador y cada conjunto de endpoints se delega a `Routes_reservas.py`, `Routes_salas.py`, `Routes_participantes.py`, `Routes_sanciones.py` y `Routes_turnos.py`. Esta modularizacion permite aplicar helpers comunes (normalizacion de participantes, control de tiempos, autorizaciones).
- **SQL sin ORM**: todos los accesos usan funciones utilitarias (`db.fetch_all`, `db.execute`) con `mysql-connector`. Se cumple la restriccion de "sin ORM" y se mantiene control sobre stored procedures, triggers y usuarios diferenciados por rol.
- **Threads de mantenimiento**: el backend crea un worker (`finalize_expired_reservations`) que cada minuto marca como finalizadas las reservas vencidas. Los reportes se mantienen coherentes aunque nadie interactue con el sistema.
- **Control granular de errores**: `_format_db_error` captura mensajes provenientes de MySQL (por ejemplo, cuando los triggers bloquean una sobre-reserva) y los devuelve de forma legible al usuario.

### Modelo de datos y seguridad
- **Roles tecnicos de BD** (`app_user`, `app_bi`, `app_admin`, `app_auth`) restringen el alcance de cada componente. El backend cambia de credenciales segun el tipo de operacion: lectura BI, ABM, login, etc.
- **Soft delete**: tablas sensibles (`participante`, `sala`, `reserva_participante`, `sancion_participante`) incorporan la columna `eliminada` para preservar trazabilidad y permitir reactivaciones.
- **Restricciones server-side**: un procedimiento almacenado (`sp_validar_restricciones_reserva_participante`) y dos triggers en `reserva_participante` garantizan que los limites de 2h diarias / 3 reservas semanales se cumplan aun frente a inserciones directas.

### Frontend (Blazor Server)
- **Estado centralizado**: `AuthState` persiste token, rol y correo en `localStorage`, revalida la sesion contra `/auth/me` y notifica a los layouts cuando cambia. `AuthTokenHandler` adjunta el token al header `Authorization` y al querystring `auth_token`; no se usan cookies de sesion.
- **Permisos en UI**: `RolePermissions` deshabilita rutas que no corresponden al rol actual y el `NavMenu` solo dibuja las opciones visibles. Si un usuario escribe una URL sin permisos, `MainLayout` lo devuelve al home (`/`) y solo lo envia a `/login` cuando no hay sesion.
- **Componentes reutilizables**: tablas con ordenamiento (`SortableTh`), modales y formularios comparten logica entre ABM y reportes. Esto permitio construir rapidamente las pantallas `/Reservas/*`, `/Salas/*`, `/Participantes/*` y `/Sanciones/*`.

### Observabilidad y mantenibilidad
- **Documentacion tecnica**: `Infoback.md` e `Infofront.md` describen la arquitectura; este informe complementa decisiones y mejoras. Doxygen usa los docstrings del backend para generar referencia HTML.
- **Variables externas**: el `.env` del backend parametriza host, puerto y credenciales para facilitar despliegues en ambientes distintos.

## 2. Mejoras implementadas o consideradas en el modelo de datos

1. **Soft delete y reactivaciones** en `participante`, `sala` y `reserva_participante`. Permite ocultar registros sin romper referencias historicas.
2. **Indice unico condicional** `uq_sala_fecha_turno_activa` sobre `reserva`, para evitar dobles reservas del mismo turno pero permitir estados cancelados/finalizados.
3. **Roles explicitos en `reserva_participante`** (`anfitrion` vs `participante`), necesarios para que el backend determine quien puede gestionar altas/bajas.
4. **Procedimiento y triggers de cupo** (`sp_validar_restricciones_reserva_participante`, `trg_reserva_participante_validaciones_*`) que complementan la logica del backend y garantizan integridad aun frente a scripts externos, aplicando los limites de 2h/3 reservas unicamente a salas de tipo libre.
5. **Usuarios y roles MySQL** definidos en `db/Permisos_*.sql`, lo que habilita un control fino de privilegios cuando se despliegue en produccion.
6. **Campos de compatibilidad academica** (`participante_programa_academico`) para distinguir docentes, grado y posgrado. Esto permite aplicar reglas especiales (sin limites en salas exclusivas) y alimentar reportes por carrera/facultad.
7. **Considerado**: incorporar una tabla de auditoria para sanciones automaticas al detectar reservas sin asistencia. La logica de sancion ya existe en el endpoint cuando se marca una reserva como "sin asistencia"; el siguiente paso consiste en moverla a una tarea automatica que revise el flag de asistencia por reserva y en un modulo para que los secretarios confirmen asistencia.

## 3. Bitacora detallada (20 jornadas aprox., 2-8h c/u)

| Dia (fecha aprox.) | Actividad |
| --- | --------- |
| 1 - 2025-10-11 | Primer apunte: pense el alcance, arme repo y entornos (.NET, Python, MySQL) y bosqueje el esquema con IA. |
| 2 - 2025-10-12 | Levante el esqueleto Blazor con tablas y filtros base; defini NavMenu/Layout con el preset y tips de Claude. |
| 3 - 2025-10-13 | Fui completando paginas de ABM y reportes con filtros y paginacion, ajustando la UX inicial. |
| 4 - 2025-10-14 | Cerre contratos front-back (DTO, rutas) y bosqueje servicios HttpClient; ordene la estructura del front. |
| 5 - 2025-10-15 | Modele la base: `db/Tablas_Obligatorio_Jose_Torres.sql` con claves, checks y soft delete; corri un script para listar correos de BASE DE DATOS I y, con IA, arme el seed inicial. |
| 6 - 2025-10-16 | Escribi consultas base de reservas, salas y participantes; arme los primeros reportes (top salas, turnos, promedios). |
| 7 - 2025-10-17 | Profundice BI: reservas por carrera/facultad, ratio de uso, sanciones por rol/tipo y top de participantes con datos de ejemplo. |
| 8 - 2025-10-18 | Cerre SP + triggers de cupo, el script de roles/usuarios MySQL y el seed completo con reservas, asistencias y sanciones. |
| 9 - 2025-10-19 | Monte el backend Flask: autenticacion HMAC + sesiones en memoria, normalizacion de entidades, helpers comunes y endpoints `/home/*` junto al ABM y reportes. |
| 10 - 2025-10-20 | Conecte el front: layouts protegidos, `AuthState` + `AuthTokenHandler`, login, Home interactivo y ABM/reportes hablando con el backend. |
| 11 - 2025-10-23 | Ajuste autenticacion con cookie `AUTH_SESSION` + header Bearer; reconfigure HttpClient con `CookieContainer` y deje el flujo de login/logoff redirigiendo bien. |
| 12 - 2025-11-02 | Mejore Home con carrusel horizontal e iconos; movi Confirmar a endpoints ABM, recuperando `id_reserva` y haciendo rollback cuando algo falla. |
| 13 - 2025-11-08 | Puli el modal de gestion: escondi "Ver participantes" segun rol/estado y acomode scrolls/alturas para una UI mas limpia. |
| 14 - 2025-11-09 (marcada 2025-02-14) | Bloquee reservas en turnos ya vencidos (hora_fin/turno), capitalice estados y reenganche el hilo de finalizacion automatica sin decoradores viejos. |
| 15 - 2025-11-10 (marcada 2025-11-08) | Gran refactor: separe queries en `Queries_*`, rutas en `Routes_*`, actualice imports y comparti helpers via `SimpleNamespace`; agregue comentarios guia. |
| 16 - 2025-11-11 (marcada 2025-11-09) | Configure conexiones MySQL por rol (`app_user/bi/admin/auth`), use `g.current_role` para elegir credenciales y rehice el HttpClient del front sin cookies compartidas, solo con `AuthTokenHandler`. |
| 17 - 2025-11-13 | En Home sume icono de ojo y recarga de "Mis reservas" al dar de alta; pase iconos a SVG y alinee mensajes. En backend limite conteos diario/semanal solo a salas libres y devolvi mensajes legibles. |
| 18 - 2025-11-15 | Redacte el README completo (prerrequisitos, pasos, credenciales, apendice) y este informe con decisiones y mejoras de modelo. |
| 19 - 2025-11-20 | Hice una pasada de QA manual front/back: flujos de reserva, altas/bajas de participantes y navegacion por roles, ajustando textos y estados. |
| 20 - 2025-11-23 | Revise scripts SQL/seed, Doxyfile y docstrings para dejar listo el repo para la defensa. |


## 4. Bibliografia y referencias

- Flask Documentation. *https://flask.palletsprojects.com/en/3.0.x/*
- MySQL 8.0 Reference Manual. *https://dev.mysql.com/doc/refman/8.0/en/*
- ASP.NET Core Blazor Docs. *https://learn.microsoft.com/aspnet/core/blazor/*
- Microsoft.Data.SqlClient & MySqlConnector usage patterns (para comparar enfoques sin ORM).
- Bootstrap 5 Components. *https://getbootstrap.com/docs/5.3/getting-started/introduction/*
- Doxygen User Manual. *https://www.doxygen.nl/manual/index.html*

Estas fuentes guiaron la eleccion de frameworks, estrategias de seguridad y patrones de UI utilizados en el proyecto.
