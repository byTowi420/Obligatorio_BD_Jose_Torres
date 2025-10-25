SET FOREIGN_KEY_CHECKS = 0;

DROP TABLE IF EXISTS
  `reserva_participante`,
  `sancion_participante`,
  `reserva`,
  `turno`,
  `sala`,
  `participante_programa_academico`,
  `programa_academico`,
  `participante`,
  `facultad`,
  `edificio`,
  `login`;

SET FOREIGN_KEY_CHECKS = 1;

CREATE TABLE login(
    correo varchar(80) NOT NULL ,
    contrasenia varchar(255) not null ,
    rango enum('admin','bi','user') NOT NULL DEFAULT 'user',
    PRIMARY KEY (correo)
)ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE participante(
    ci varchar(8) not null,
    nombre varchar(30) not null ,
    apellido varchar(30) not null ,
    email varchar(80) unique not null ,
    primary key (ci),
    foreign key (email) references login (correo)
)ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

create table facultad(
    id_facultad int auto_increment not null ,
    nombre varchar(80) unique not null ,
    primary key (id_facultad)
)ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

create table edificio(
    nombre_edificio varchar(80) not null ,
    direccion varchar(80) not null ,
    departamento varchar(80) not null ,
    primary key (nombre_edificio)
)ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE programa_academico(
    nombre_programa varchar(80) not null ,
    id_facultad int not null ,
    tipo varchar(8) check ( tipo in ('grado', 'posgrado' )) not null ,
    primary key (nombre_programa),
    foreign key (id_facultad) references facultad(id_facultad)
)ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE participante_programa_academico(
    id_participante_programa int auto_increment not null ,
    ci_participante varchar(8) not null ,
    nombre_programa varchar(80) not null ,
    rol varchar(8) check ( rol in('alumno', 'docente') ) not null ,
    primary key (id_participante_programa),
    foreign key (ci_participante) references participante(ci),
    foreign key (nombre_programa) references programa_academico(nombre_programa),
    unique (ci_participante, nombre_programa, rol)
)ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

create table sala(
    nombre_sala varchar(80) not null ,
    edificio varchar(80) not null ,
    capacidad int check ( capacidad > 0 ) not null ,
    tipo_sala varchar(8) check (tipo_sala in('libre', 'posgrado','docente') ) not null ,
    primary key (nombre_sala, edificio),
    foreign key (edificio) references edificio(nombre_edificio)
)ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

create table turno(
    id_turno int auto_increment not null ,
    hora_inicio time not null ,
    hora_fin time not null ,
    primary key (id_turno),
    CHECK (hora_inicio >= '08:00:00' AND hora_fin <= '23:00:00'),
    CHECK (TIME_TO_SEC(TIMEDIFF(hora_fin, hora_inicio)) = 3600)
)ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

create table reserva(
    id_reserva int auto_increment not null ,
    nombre_sala varchar(80) not null ,
    edificio varchar(80) not null ,
    fecha date not null ,
    id_turno int not null ,
    estado varchar(15) check (estado in ('activa','cancelada', 'sin asistencia', 'finalizada' )),
    primary key (id_reserva),
    foreign key (nombre_sala, edificio) references sala(nombre_sala, edificio),
    foreign key (id_turno) references  turno(id_turno),
    unique (nombre_sala, edificio, fecha, id_turno)
)ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

create table reserva_participante (
    ci_participante varchar(8) not null ,
    id_reserva int not null ,
    asistencia bool not null default false,
    fecha_solicitud_reserva datetime not null default current_timestamp,
    primary key (ci_participante, id_reserva),
    foreign key (ci_participante) references participante(ci),
    foreign key (id_reserva) references  reserva(id_reserva)
)ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

create table sancion_participante(
    ci_participante varchar(8) not null ,
    fecha_inicio date not null,
    fecha_fin date not null ,
    primary key (ci_participante, fecha_inicio, fecha_fin),
    foreign key (ci_participante) references participante(ci)
)ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;