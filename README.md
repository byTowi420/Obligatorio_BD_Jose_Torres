# Obligatorio_BD_Jose_Torres
Lanzamiento rapido
$env:FLASK_APP="app.py"
$env:FLASK_ENV="production"
flask run --host=0.0.0.0 --port=5000

dotnet run

bitacora rapida
-Dia 1: Creacion de tablas; Inserts generados por IA
-Dia 2, 3 y 4: Creacion de consultas
-Dia 5: Setup de backend y frontend; Implementacion y test de consultas 1 y 2 desde el front con filtros
-Dia 6: Corrigo formato

/Reservas
/Reservas/ABM
/Reservas/top-turnos #2
/Reservas/rol-tipo #6
/Reservas/Carreras #4
/Reservas/ratio-uso #8
/participantes
/participantes/ABM
/participantes/Top #9
/participantes/Historial-reservas #12
/Salas
/Salas/top #1
/Salas/promedio-participantes #3
/Salas/Edificios #5
/Salas/ABM
/Salas/top-turnos #10 #Turnos más demandados por sala
/Sanciones
/Sanciones/ABM
/Sanciones/rol-tipo #7




• login (correo, contraseña, rango [user, bi, admin]) 

• participante (ci, nombre, apellido, email, eliminada) 

• programa_académico (nombre_programa, id_facultad, tipo [grado, posgrado]) 

• participante_programa_académico (id_alumno_programa, ci_participante, 
nombre_programa, rol [alumno, docente]) 

• facultad (id_facultad, nombre) 

• sala (nombre_sala, edificio, capacidad, tipo_sala [libre, posgrado, docente], eliminada) 

• edificio (nombre_edificio, dirección, departamento) 

• turno (id_turno, hora_inicio, hora_fin) 

• reserva (id_reserva, nombre_sala, edificio, fecha, id_turno, estado [activa, 
cancelada, sin asistencia, finalizada, eliminada]) 

• reserva_participante (ci_participante, id_reserva, rol [anfitrion, participante],fecha_solicitud_reserva, 
asistencia [true, false], eliminada)

• sancion_participante (ci_participante, fecha_inicio, fecha_fin, eliminada) 






Bloque BI

{bi_query_top_salas_reservadas; Queries_salas}
{bi_crear_reserva; Queries_reservas}
{bi_query_turnos_demandados; Queries_turnos}
{bi_query_promedio_participantes_salas; Queries_participantes}
{bi_query_historial_reservas_participante; Queries_reservas}
{bi_query_top_turnos_salas; Queries_turnos}
{bi_query_reservas_carrera_facultad; Queries_reservas}
{bi_query_salas_porcentaje_ocupacion; Queries_salas}
{bi_query_reservas_asistencias_rol_tipo; Queries_reservas}
{bi_query_sanciones_rol_tipo; Queries_sanciones}
{bi_query_reservas_ratio_uso; Queries_reservas}
{bi_query_participantes_top; Queries_participantes}
{bi_query_historial_sanciones_participante; Queries_sanciones}
{bi_query_historial_reservas_participante_total; Queries_reservas}
{bi_query_historial_sanciones_participante_total; Queries_sanciones}


Salas
{query_listar_salas; Queries_salas}
{query_obtener_sala; Queries_salas}
{query_crear_sala; Queries_salas}
{query_actualizar_sala; Queries_salas}
{query_eliminar_sala; Queries_salas}
{query_listar_edificios; Queries_salas}
{query_edificio_existe; Queries_salas}
{query_sala_existe; Queries_salas}
{query_listar_salas_disponibles; Queries_salas}

Reservas
{query_listar_reservas; Queries_reservas}
{query_obtener_reserva; Queries_reservas}
{query_crear_reserva_abm; Queries_reservas}
{query_actualizar_reserva; Queries_reservas}
{query_actualizar_estado_reserva; Queries_reservas}
{query_eliminar_reserva; Queries_reservas}
{query_listar_reservas_participante; Queries_reservas}
{query_listar_reservas_total; Queries_reservas}
{query_obtener_estado_reserva; Queries_reservas}
{query_reservas_por_turno; Queries_reservas}
{query_obtener_reserva_por_slot; Queries_reservas}
{query_reserva_incluye_participante; Queries_reservas}
{query_reserva_tiene_rol; Queries_reservas}
{query_obtener_reserva_participante; Queries_reservas}
{query_finalizar_reservas_vencidas; Queries_reservas}

Turnos
{query_listar_turnos; Queries_turnos}
{query_obtener_turno; Queries_turnos}
{query_turno_existe; Queries_turnos}
{query_listar_turnos_disponibles; Queries_turnos}

Participantes
{query_listar_participantes_reserva; Queries_participantes}
{query_agregar_participante_reserva; Queries_participantes}
{query_eliminar_participante_reserva; Queries_participantes}
{query_actualizar_asistencia; Queries_participantes}
{query_listar_participantes_disponibles; Queries_participantes}
{query_listar_participantes_abm; Queries_participantes}
{query_obtener_participante; Queries_participantes}
{query_crear_participante; Queries_participantes}
{query_actualizar_participante; Queries_participantes}
{query_eliminar_participante; Queries_participantes}
{query_participante_existe; Queries_participantes}
{query_listar_participantes_dropdown; Queries_participantes}
{query_obtener_participantes_reserva; Queries_participantes}
{query_listar_participantes_detallado; Queries_participantes}
{query_participantes_detalle_por_ci; Queries_participantes}
{query_participante_por_correo; Queries_participantes}
{query_login_obtener; Queries_participantes}

Sanciones
{query_listar_sanciones_abm; Queries_sanciones}
{query_obtener_sancion; Queries_sanciones}
{query_crear_sancion; Queries_sanciones}
{query_actualizar_sancion; Queries_sanciones}
{query_eliminar_sancion; Queries_sanciones}
{query_listar_sanciones_abm_total; Queries_sanciones}
{query_participante_sancionado; Queries_sanciones}
