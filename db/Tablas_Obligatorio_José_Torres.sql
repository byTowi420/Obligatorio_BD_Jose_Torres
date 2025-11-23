-- ============================================
-- RESET + DDL NUEVO ESQUEMA (MySQL 8+)
-- ============================================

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

-- =========================
-- LOGIN
-- =========================
CREATE TABLE login(
                      correo        VARCHAR(80)  NOT NULL,
                      contrasenia   VARCHAR(255) NOT NULL,
                      rango         ENUM('user','bi','admin') NOT NULL DEFAULT 'user',
                      PRIMARY KEY (correo)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- =========================
-- FACULTAD
-- =========================
CREATE TABLE facultad(
                         id_facultad INT AUTO_INCREMENT NOT NULL,
                         nombre      VARCHAR(80) UNIQUE NOT NULL,
                         PRIMARY KEY (id_facultad)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- =========================
-- EDIFICIO
-- =========================
CREATE TABLE edificio(
                         nombre_edificio VARCHAR(80) NOT NULL,
                         direccion       VARCHAR(80) NOT NULL,
                         departamento    VARCHAR(80) NOT NULL,
                         PRIMARY KEY (nombre_edificio)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- =========================
-- PROGRAMA_ACADEMICO
-- =========================
CREATE TABLE programa_academico(
                                   nombre_programa VARCHAR(80) NOT NULL,
                                   id_facultad     INT NOT NULL,
                                   tipo            VARCHAR(8) NOT NULL,
                                   CHECK (tipo IN ('grado','posgrado')),
                                   PRIMARY KEY (nombre_programa),
                                   CONSTRAINT fk_prog_facultad
                                       FOREIGN KEY (id_facultad) REFERENCES facultad(id_facultad)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- =========================
-- PARTICIPANTE
-- =========================
CREATE TABLE participante(
                             ci        VARCHAR(8)  NOT NULL,
                             nombre    VARCHAR(30) NOT NULL,
                             apellido  VARCHAR(30) NOT NULL,
                             email     VARCHAR(80) NOT NULL UNIQUE,
                             eliminada BOOLEAN     NOT NULL DEFAULT FALSE,
                             PRIMARY KEY (ci),
                             CONSTRAINT fk_participante_login
                                 FOREIGN KEY (email) REFERENCES login(correo)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- ==========================================
-- PARTICIPANTE_PROGRAMA_ACADEMICO
-- ==========================================
CREATE TABLE participante_programa_academico(
                                                id_alumno_programa INT AUTO_INCREMENT NOT NULL,
                                                ci_participante    VARCHAR(8)  NOT NULL,
                                                nombre_programa    VARCHAR(80) NOT NULL,
                                                rol                VARCHAR(8)  NOT NULL,
                                                CHECK (rol IN ('alumno','docente')),
                                                PRIMARY KEY (id_alumno_programa),
                                                CONSTRAINT fk_ppa_participante
                                                    FOREIGN KEY (ci_participante) REFERENCES participante(ci),
                                                CONSTRAINT fk_ppa_programa
                                                    FOREIGN KEY (nombre_programa) REFERENCES programa_academico(nombre_programa),
                                                UNIQUE KEY uq_participante_programa_rol (ci_participante, nombre_programa, rol)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- =========================
-- SALA
-- =========================
CREATE TABLE sala(
                     nombre_sala VARCHAR(80) NOT NULL,
                     edificio    VARCHAR(80) NOT NULL,
                     capacidad   INT         NOT NULL,
                     tipo_sala   VARCHAR(8)  NOT NULL,
                     eliminada   BOOLEAN     NOT NULL DEFAULT FALSE,
                     CHECK (capacidad > 0),
                     CHECK (tipo_sala IN ('libre','posgrado','docente')),
                     PRIMARY KEY (nombre_sala, edificio),
                     CONSTRAINT fk_sala_edificio
                         FOREIGN KEY (edificio) REFERENCES edificio(nombre_edificio)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- =========================
-- TURNO
-- =========================
CREATE TABLE turno(
                      id_turno   INT  AUTO_INCREMENT NOT NULL,
                      hora_inicio TIME NOT NULL,
                      hora_fin    TIME NOT NULL,
                      PRIMARY KEY (id_turno),
                      CHECK (hora_inicio >= '08:00:00' AND hora_fin <= '23:00:00'),
                      CHECK (TIME_TO_SEC(TIMEDIFF(hora_fin, hora_inicio)) = 3600)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- =========================
-- RESERVA
-- =========================
CREATE TABLE reserva (
                         id_reserva   INT AUTO_INCREMENT NOT NULL,
                         nombre_sala  VARCHAR(80) NOT NULL,
                         edificio     VARCHAR(80) NOT NULL,
                         fecha        DATE        NOT NULL,
                         id_turno     INT         NOT NULL,
                         estado       VARCHAR(15) NOT NULL,
                         CHECK (estado IN ('activa','cancelada','sin asistencia','finalizada','eliminada')),
                         PRIMARY KEY (id_reserva),
                         CONSTRAINT fk_reserva_sala
                             FOREIGN KEY (nombre_sala, edificio) REFERENCES sala(nombre_sala, edificio),
                         CONSTRAINT fk_reserva_turno
                             FOREIGN KEY (id_turno) REFERENCES turno(id_turno)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Índice único condicional: solo restringe cuando estado = 'activa'
CREATE UNIQUE INDEX uq_sala_fecha_turno_activa
    ON reserva (
                nombre_sala,
                edificio,
                fecha,
                id_turno,
        (CASE WHEN estado = 'activa' THEN 1 ELSE NULL END)
        );

-- =========================
-- RESERVA_PARTICIPANTE
-- =========================
CREATE TABLE reserva_participante(
                                     ci_participante       VARCHAR(8)  NOT NULL,
                                     id_reserva            INT         NOT NULL,
                                     rol                   VARCHAR(12) NOT NULL,
                                     fecha_solicitud_reserva DATETIME  NOT NULL DEFAULT CURRENT_TIMESTAMP,
                                     asistencia            BOOLEAN     NOT NULL DEFAULT FALSE,
                                     eliminada       BOOLEAN    NOT NULL DEFAULT FALSE,
                                     CHECK (rol IN ('anfitrion','participante')),
                                     PRIMARY KEY (ci_participante, id_reserva),
                                     CONSTRAINT fk_rp_participante
                                         FOREIGN KEY (ci_participante) REFERENCES participante(ci),
                                     CONSTRAINT fk_rp_reserva
                                         FOREIGN KEY (id_reserva) REFERENCES reserva(id_reserva)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- =========================
-- SANCION_PARTICIPANTE
-- =========================
CREATE TABLE sancion_participante(
                                     ci_participante VARCHAR(8) NOT NULL,
                                     fecha_inicio    DATE       NOT NULL,
                                     fecha_fin       DATE       NOT NULL,
                                     eliminada       BOOLEAN    NOT NULL DEFAULT FALSE,
                                     PRIMARY KEY (ci_participante, fecha_inicio, fecha_fin),
                                     CONSTRAINT fk_sancion_participante
                                         FOREIGN KEY (ci_participante) REFERENCES participante(ci)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- =========================
-- RESTRICCIONES DE RESERVAS
-- =========================
DELIMITER $$

DROP PROCEDURE IF EXISTS sp_validar_restricciones_reserva_participante $$
CREATE PROCEDURE sp_validar_restricciones_reserva_participante(
    IN p_ci_participante VARCHAR(8),
    IN p_id_reserva INT
)
proc_body:BEGIN
    DECLARE v_estado VARCHAR(15);
    DECLARE v_fecha DATE;
    DECLARE v_tipo_sala VARCHAR(8);
    DECLARE v_reservas_dia INT DEFAULT 0;
    DECLARE v_reservas_semana INT DEFAULT 0;

    SELECT r.estado, r.fecha, s.tipo_sala
      INTO v_estado, v_fecha, v_tipo_sala
    FROM reserva r
    JOIN sala s ON s.nombre_sala = r.nombre_sala
               AND s.edificio = r.edificio
    WHERE r.id_reserva = p_id_reserva
    LIMIT 1;

    IF v_estado IS NULL THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'La reserva seleccionada no existe.';
    END IF;

    IF v_estado <> 'activa' THEN
        LEAVE proc_body;
    END IF;

    IF v_tipo_sala <> 'libre' THEN
        LEAVE proc_body;
    END IF;

    SELECT COUNT(*)
      INTO v_reservas_dia
    FROM reserva_participante rp
    JOIN reserva r_dia ON r_dia.id_reserva = rp.id_reserva
    JOIN sala s_dia ON s_dia.nombre_sala = r_dia.nombre_sala
                   AND s_dia.edificio = r_dia.edificio
    WHERE rp.ci_participante = p_ci_participante
      AND rp.eliminada = 0
      AND r_dia.estado = 'activa'
      AND r_dia.fecha = v_fecha
      AND s_dia.tipo_sala = 'libre';

    IF v_reservas_dia >= 2 THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'No podes tener mas de 2 horas activas el mismo dia.';
    END IF;

    SELECT COUNT(*)
      INTO v_reservas_semana
    FROM reserva_participante rp
    JOIN reserva r_sem ON r_sem.id_reserva = rp.id_reserva
    JOIN sala s_sem ON s_sem.nombre_sala = r_sem.nombre_sala
                   AND s_sem.edificio = r_sem.edificio
    WHERE rp.ci_participante = p_ci_participante
      AND rp.eliminada = 0
      AND r_sem.estado = 'activa'
      AND s_sem.tipo_sala = 'libre'
      AND YEARWEEK(r_sem.fecha, 1) = YEARWEEK(v_fecha, 1);

    IF v_reservas_semana >= 3 THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'No podes tener mas de 3 reservas activas en la misma semana.';
    END IF;
END $$

DROP TRIGGER IF EXISTS trg_reserva_participante_validaciones_bi $$
CREATE TRIGGER trg_reserva_participante_validaciones_bi
BEFORE INSERT ON reserva_participante
FOR EACH ROW
BEGIN
    IF NEW.eliminada = 0 THEN
        CALL sp_validar_restricciones_reserva_participante(NEW.ci_participante, NEW.id_reserva);
    END IF;
END $$

DROP TRIGGER IF EXISTS trg_reserva_participante_validaciones_bu $$
CREATE TRIGGER trg_reserva_participante_validaciones_bu
BEFORE UPDATE ON reserva_participante
FOR EACH ROW
BEGIN
    IF NEW.eliminada = 0 AND OLD.eliminada = 1 THEN
        CALL sp_validar_restricciones_reserva_participante(NEW.ci_participante, NEW.id_reserva);
    END IF;
END $$

DELIMITER ;
