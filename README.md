# Obligatorio_BD_Jose_Torres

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
asistencia [true, false]) 

• sancion_participante (ci_participante, fecha_inicio, fecha_fin, eliminada) 