# Obligatorio_BD_Jose_Torres

Sistema completo para la gestión de reservas de salas de estudio de la UCU. Consta de:

- **Backend** Flask (Python) que expone los ABM de reservas, salas, participantes, sanciones y reportes BI usando consultas SQL puras sobre MySQL.
- **Frontend** Blazor Server (.NET 8) que consume el backend mediante un `HttpClient` con manejo de cookies/token y aplica reglas de navegación por rol.
- **Base de datos** MySQL 8 con scripts de creación (`db/Tablas_*.sql`), datos maestros (`db/seed_*.sql`) y configuración de roles/permisos (`db/Permisos_*.sql`).

El objetivo de este README es funcionar como instructivo completo para levantar la solución de punta a punta y servir de referencia para la defensa.

---

## Requisitos previos

1. **MySQL 8.0+** con acceso administrativo para crear bases de datos, usuarios y ejecutar scripts.
2. **Python 3.11+** (se probó con 3.13) y `pip`.
3. **.NET 8 SDK** para compilar y ejecutar el frontend Blazor Server.
4. **PowerShell** o una terminal equivalente para ejecutar los comandos indicados.

> Todos los comandos del instructivo suponen que se corre desde la raíz del repositorio `backupObligatorio`. Ajusta las rutas si trabajás en otro SO.

---

## 1. Preparar la base de datos desde DATAGRIP

1. Script mySQL - Crear la base de datos vacía:
   ```
   CREATE DATABASE IF NOT EXISTS obligatorio_sql_jose_torres CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
   ```
2. Ejecutar el script de tablas (crea DDL, SP y triggers de validación de cupos):
   ```
   ./db/Tablas_Obligatorio_José_Torres.sql
   ```
3. Crear roles de seguridad y usuarios técnicos (`app_user`, `app_bi`, `app_admin`, `app_auth`):
   ```
   ./db/Permisos_Obligatorio_José_Torres.sql
   ```
4. Insertar los datos maestros y de prueba (turnos, salas, facultades, programas, participantes, reservas, sanciones, logins):
   ```
   ./db/seed_sistema_reservas_completed.sql
   ```
---

## 2a. Configurar y ejecutar el backend (Flask)

1. Posicionarse en la carpeta `backend`:
   ```powershell
   cd backend
   ```
2. Revisar el archivo `.env`. Por defecto apunta al host local y utiliza el usuario `root`. Ajustá `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD` y `MYSQL_DATABASE` si tu instancia es distinta o si querés usar los usuarios técnicos creados por el script de permisos.
3. Instalar dependencias:
   ```powershell
   pip install -r requirements.txt
   ```
4. Exportar variables mínimas para Flask (en PowerShell):
   ```powershell
   $env:FLASK_APP = "app.py"
   $env:FLASK_ENV = "production"
   ```
5. Levantar el servidor:
   ```powershell
   flask run --host=0.0.0.0 --port=5000
   ```
   El backend inicia tareas de mantenimiento (marcar reservas vencidas, normalizar sesiones) y expone todas las rutas REST en `http://localhost:5000/`.

---

## 2b. Ejecutar con Docker Compose (MySQL + backend)

1. Desde la raiz del repo:
   ```powershell
   docker-compose up --build
   ```
   - Levanta MySQL 8 con los scripts de `db/` (tablas, permisos y seed) y el backend Flask en `http://localhost:5000`.
   - Las variables clave ya estan en `docker-compose.yml`; el backend apunta a `MYSQL_HOST=mysql` con credenciales de root por defecto.
2. Para detener los contenedores:
   ```powershell
   docker-compose down
   ```
3. El frontend se sigue ejecutando por consola:
   ```powershell
   cd front
   dotnet run
   ```

---

## 3. Configurar y ejecutar el frontend (Blazor Server)

1. En otra terminal, ir a `front`:
   ```powershell
   cd front
   ```
2. Revisar `appsettings.Development.json`. El valor `Backend:BaseUrl` debe apuntar al backend que levantaste (por defecto `http://localhost:5000`). Si lo cambiaste de puerto/host, actualizalo aquí.
3. Ejecutar la aplicación:
   ```powershell
   dotnet run
   ```
   Blazor se publica en `https://localhost:5143`

---

## 4. Usuarios de prueba (seed)

Puedes autenticarte con cualquiera de los siguientes correos/contraseñas (rol entre paréntesis):

- `admin@ucu.edu.uy / admin` (**admin**) – acceso total a ABM + reportes.
- `bi@ucu.edu.uy / bi` (**bi**) – acceso a `/Home` y a todos los reportes BI.
- `jose.torres@correo.ucu.edu.uy / jose.torres` (**user**) – flujo regular de reservas desde `/Home`.

También hay docentes y posgrados en los datos maestros; revisá `db/seed_sistema_reservas_completed.sql` si necesitás otro perfil específico.

---

## 5. Flujo funcional rápido

1. Ingresar en el frontend y autenticarse.
2. Desde **Home**:
   - Seleccionar edificio, turno y fecha.
   - Crear una reserva (máximo 2 horas activas por día y 3 por semana en salas libres; los triggers y los helpers del backend hacen cumplir esas reglas).
   - Agregar participantes (el anfitrión controla la reserva).
   - Revisar reservas y opciones en Mis Reservas
3. Desde los módulos de **ABM** (solo admin):
   - `/Reservas/ABM`: CRUD completo de reservas, actualización de estados y asistentes.
   - `/Salas/ABM`: creación/edición de salas + soft delete/reactivación.
   - `/Participantes/ABM`: alta/baja/reactivación de usuarios.
   - `/Sanciones/ABM`: aplicar o levantar sanciones manualmente.
4. Reportes BI disponibles:
   - `/Reservas/Top-turnos`, `/Reservas/Carreras`, `/Reservas/Rol-Tipo`, `/Reservas/Ratio-Uso`.
   - `/Salas/Top`, `/Salas/Promedio-Participantes`, `/Salas/Edificios`, `/Salas/Top-Turnos`.
   - `/Participantes/Top`, `/Participantes/Historial-Reservas`.
   - `/Sanciones/Rol-Tipo`, `/Sanciones/Historial`.

---

## 6. Bitácora ampliada

| Día | Actividades principales |
| --- | ----------------------- |
| 1   | Modelado lógico/físico, escritura de `db/Tablas_*.sql`, generación inicial de inserts maestros con IA. |
| 2-3 | Desarrollo de consultas para reportes BI y validaciones (controles de cupo, SP `sp_validar_restricciones_reserva_participante`, triggers). |
| 4   | Consolidación del seed completo (`db/seed_sistema_reservas_completed.sql`) y pruebas de integridad referencial. |
| 5   | Setup del backend Flask + reorganización en módulos `Routes_*`, implementación de endpoints y pruebas de consultas BI #1 y #2 desde el frontend. |
| 6   | Montaje del frontend Blazor Server (layouts, AuthState, servicios), conexión con backend, ajuste de filtros/tablas y pulido de estilos/formato. |

> El detalle narrado de decisiones, mejoras de modelo, bitácora extendida y bibliografía se documenta en `docs/Informe_Proyecto.md`.

---

## 7. Apéndice: modelo y catálogo de consultas

### Tablas principales

- `login (correo, contraseña, rango [user, bi, admin])`
- `participante (ci, nombre, apellido, email, eliminada)`
- `programa_academico (nombre_programa, id_facultad, tipo [grado, posgrado])`
- `participante_programa_academico (id_alumno_programa, ci_participante, nombre_programa, rol [alumno, docente])`
- `facultad (id_facultad, nombre)`
- `sala (nombre_sala, edificio, capacidad, tipo_sala [libre, posgrado, docente], eliminada)`
- `edificio (nombre_edificio, dirección, departamento)`
- `turno (id_turno, hora_inicio, hora_fin)`
- `reserva (id_reserva, nombre_sala, edificio, fecha, id_turno, estado [activa, cancelada, sin asistencia, finalizada, eliminada])`
- `reserva_participante (ci_participante, id_reserva, rol [anfitrión, participante], fecha_solicitud_reserva, asistencia, eliminada)`
- `sancion_participante (ci_participante, fecha_inicio, fecha_fin, eliminada)`

### Catálogo resumido de queries/BI
#### Para reportes **bi_*** ####

Para **ABM** y otros servicios **query_***
- **Reservas**: `query_listar_reservas`, `query_obtener_reserva`, `query_crear_reserva_abm`, `query_actualizar_estado_reserva`, `query_eliminar_reserva`, `query_reservas_por_turno`, `query_finalizar_reservas_vencidas`, `bi_query_reservas_carrera_facultad`, `bi_query_reservas_asistencias_rol_tipo`, `bi_query_reservas_ratio_uso`, `bi_query_top_turnos_salas`.
- **Salas**: `query_listar_salas`, `query_obtener_sala`, `query_crear_sala`, `query_actualizar_sala`, `query_eliminar_sala`, `query_listar_edificios`, `query_listar_salas_disponibles`, `bi_query_top_salas_reservadas`, `bi_query_salas_porcentaje_ocupacion`, `bi_query_promedio_participantes_salas`.
- **Participantes**: `query_listar_participantes_reserva`, `query_agregar_participante_reserva`, `query_actualizar_asistencia`, `query_participante_por_correo`, `query_login_obtener`, `bi_query_participantes_top`, `bi_query_historial_reservas_participante`.
- **Sanciones**: `query_crear_sancion`, `query_actualizar_sancion`, `query_participante_sancionado`, `bi_query_sanciones_rol_tipo`, `bi_query_historial_sanciones_participante`.
- **Turnos**: `query_listar_turnos`, `query_listar_turnos_disponibles`, `bi_query_turnos_demandados`.

Este apéndice sirve como índice técnico rápido; la descripción completa de cada módulo está disponible en los archivos `Infoback.md` e `Infofront.md`.
