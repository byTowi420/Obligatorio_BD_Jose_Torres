# Informe del trabajo realizado

## 1. Decisiones de implementación

### Backend (Flask + MySQL)
- **Separación por dominios**: `app.py` actúa como orquestador y cada conjunto de endpoints se delega a `Routes_reservas.py`, `Routes_salas.py`, `Routes_participantes.py`, `Routes_sanciones.py` y `Routes_turnos.py`. Esta modularización permite aplicar helpers comunes (normalización de participantes, control de tiempos, autorizaciones).
- **SQL sin ORM**: todos los accesos usan funciones utilitarias (`db.fetch_all`, `db.execute`) con `mysql-connector`. Cumplimos la restricción de “sin ORM” y conservamos el control sobre stored procedures, triggers y usuarios diferenciados por rol.
- **Threads de mantenimiento**: el backend crea un worker (`finalize_expired_reservations`) que cada minuto marca como finalizadas las reservas vencidas. De esa forma los reportes se mantienen coherentes aunque nadie interactúe con el sistema.
- **Control granular de errores**: `_format_db_error` captura mensajes provenientes de MySQL (por ejemplo, cuando los triggers bloquean una sobre-reserva) y los devuelve de forma legible al usuario.

### Modelo de datos y seguridad
- **Roles técnicos de BD** (`app_user`, `app_bi`, `app_admin`, `app_auth`) restringen el alcance de cada componente. El backend cambia de credenciales según el tipo de operación: lectura BI, ABM, login, etc.
- **Soft delete**: tablas sensibles (`participante`, `sala`, `reserva_participante`, `sancion_participante`) incorporan la columna `eliminada` para preservar trazabilidad y permitir reactivaciones.
- **Restricciones server-side**: un procedimiento almacenado (`sp_validar_restricciones_reserva_participante`) y dos triggers en `reserva_participante` garantizan que los límites de 2h diarias / 3 reservas semanales se cumplan aunque se intente insertar registros de forma directa.

### Frontend (Blazor Server)
- **Estado centralizado**: `AuthState` persiste token, rol y correo en `localStorage`, replica el token en cookie `AUTH_TOKEN` y notifica a los layouts ante cambios para mantener la sesión sincronizada con el backend.
- **Permisos en UI**: `RolePermissions` deshabilita rutas que no corresponden al rol actual y el `NavMenu` solo dibuja las opciones visibles. Si un usuario escribe una URL a la que no tiene acceso, `MainLayout` lo redirige a `/login`.
- **Componentes reutilizables**: tablas con ordenamiento (`SortableTh`), modales y formularios comparten lógica entre ABM y reportes. Esto permitió construir rápidamente las pantallas `/Reservas/*`, `/Salas/*`, `/Participantes/*` y `/Sanciones/*`.

### Observabilidad y mantenibilidad
- **Documentación técnica**: `Infoback.md` e `Infofront.md` describen la arquitectura, mientras que este informe complementa las decisiones y mejoras. Doxygen usa los docstrings del backend para generar referencia HTML.
- **Variables externas**: el `.env` del backend parametriza host, puerto y credenciales para facilitar despliegues en ambientes distintos.

## 2. Mejoras implementadas o consideradas en el modelo de datos

1. **Soft delete y reactivaciones** en `participante`, `sala` y `reserva_participante`. Permite ocultar registros sin romper referencias históricas.
2. **Índice único condicional** `uq_sala_fecha_turno_activa` sobre `reserva`, para evitar dobles reservas del mismo turno pero permitir estados cancelados/finalizados.
3. **Roles explícitos en `reserva_participante`** (`anfitrión` vs `participante`), necesarios para que el backend determine quién puede gestionar altas/bajas.
4. **Procedimiento y triggers de cupo** (`sp_validar_restricciones_reserva_participante`, `trg_reserva_participante_validaciones_*`) que complementan la lógica del backend y garantizan integridad aun frente a scripts externos.
5. **Usuarios y roles MySQL** definidos en `db/Permisos_*.sql`, lo que habilita un control fino de privilegios cuando se despliegue en producción.
6. **Campos de compatibilidad académica** (`participante_programa_academico`) para distinguir docentes, grado y posgrado. Esto permite aplicar reglas especiales (sin límites en salas exclusivas) y alimentar reportes por carrera/facultad.
7. **Considerado**: incorporar una tabla de auditoría para sanciones automáticas al detectar reservas sin asistencia. La lógica de sanción ya existe en el endpoint cuando se marca una reserva como “sin asistencia”; el siguiente paso consiste en moverla a una tarea automática que revise el flag de asistencia por reserva. Para lo cual deberia de implementarse un modulo para que los secretario de las salas confirmen la asistencia de los participantes

## 3. Bitácora detallada

| Día | Actividad |
| --- | --------- |
| 1 | Modelado conceptual y físico, escritura de `db/Tablas_Obligatorio_José_Torres.sql`, definición de claves foráneas, checks y columnas `eliminada`. Inicio del archivo de seeds con ayuda de IA para acelerar la carga base. |
| 2 | Desarrollo de consultas base para reservas, salas y participantes. Se implementan los primeros reportes (top de salas, turnos más demandados, promedio de participantes). |
| 3 | Profundización en BI: métricas por carrera/facultad, ratio de uso (reservas efectivas vs canceladas), sanciones por rol/tipo y top de participantes. Validación cruzada contra los datos de ejemplo. |
| 4 | Creación del stored procedure de restricciones y triggers asociados. Generación del script de permisos MySQL con roles `user/bi/admin/auth` y pruebas de conexión con distintos usuarios. Compleción del seed definitivo con reservas, asistencias y sanciones. |
| 5 | Montaje del backend Flask: helpers de autenticación (tokens + sesiones), normalización de entidades, reorganización de rutas en módulos y pruebas con Postman. Se agregan los endpoints `/home/*`, ABM completos y reportes BI. |
| 6 | Construcción del frontend Blazor Server: layouts, navegación protegida, `AuthState`, formularios de login, Home interactivo y los ABM/reportes equivalentes. Se agregan helpers visuales (ordenamiento de tablas, mensajes de error) y se conecta todo con el backend. |
| 7 | Documentación y pulido: redacción de este informe, actualización del README con el instructivo completo e incorporación de ejemplos de credenciales. |

## 4. Bibliografía y referencias

- Flask Documentation. *https://flask.palletsprojects.com/en/3.0.x/*
- MySQL 8.0 Reference Manual. *https://dev.mysql.com/doc/refman/8.0/en/*
- ASP.NET Core Blazor Docs. *https://learn.microsoft.com/aspnet/core/blazor/*
- Microsoft.Data.SqlClient & MySqlConnector usage patterns (para comparar enfoques sin ORM).
- Bootstrap 5 Components. *https://getbootstrap.com/docs/5.3/getting-started/introduction/*
- Doxygen User Manual. *https://www.doxygen.nl/manual/index.html*

Estas fuentes guiaron la elección de frameworks, estrategias de seguridad y patrones de UI utilizados en el proyecto.
