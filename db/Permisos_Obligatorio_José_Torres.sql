-- Eliminar usuarios técnicos
DROP USER IF EXISTS 'app_auth'@'%';
DROP USER IF EXISTS 'app_admin'@'%';
DROP USER IF EXISTS 'app_bi'@'%';
DROP USER IF EXISTS 'app_user'@'%';

-- Eliminar roles (se lleva todos los GRANT asociados)
DROP ROLE IF EXISTS `admin`;
DROP ROLE IF EXISTS `bi`;
DROP ROLE IF EXISTS `user`;

FLUSH PRIVILEGES;

-- ===== Roles base =====
CREATE ROLE IF NOT EXISTS `user`, `bi`, `admin`;

-- Permisos rol user (sin acceso a login)
GRANT SELECT ON obligatorio_sql_jose_torres.participante                     TO `user`;
GRANT SELECT ON obligatorio_sql_jose_torres.participante_programa_academico  TO `user`;
GRANT SELECT ON obligatorio_sql_jose_torres.programa_academico               TO `user`;
GRANT SELECT ON obligatorio_sql_jose_torres.sala                             TO `user`;
GRANT SELECT ON obligatorio_sql_jose_torres.edificio                         TO `user`;
GRANT SELECT ON obligatorio_sql_jose_torres.turno                            TO `user`;
GRANT SELECT, INSERT, UPDATE ON obligatorio_sql_jose_torres.reserva               TO `user`;
GRANT SELECT, INSERT, UPDATE ON obligatorio_sql_jose_torres.reserva_participante  TO `user`;
GRANT SELECT ON obligatorio_sql_jose_torres.sancion_participante             TO `user`;

-- Permisos rol bi: hereda user + SELECT explícito (sin login)
GRANT `user` TO `bi`;
GRANT SELECT ON obligatorio_sql_jose_torres.participante                     TO `bi`;
GRANT SELECT ON obligatorio_sql_jose_torres.participante_programa_academico  TO `bi`;
GRANT SELECT ON obligatorio_sql_jose_torres.programa_academico               TO `bi`;
GRANT SELECT ON obligatorio_sql_jose_torres.sala                             TO `bi`;
GRANT SELECT ON obligatorio_sql_jose_torres.edificio                         TO `bi`;
GRANT SELECT ON obligatorio_sql_jose_torres.turno                            TO `bi`;
GRANT SELECT ON obligatorio_sql_jose_torres.reserva                          TO `bi`;
GRANT SELECT ON obligatorio_sql_jose_torres.reserva_participante             TO `bi`;
GRANT SELECT ON obligatorio_sql_jose_torres.sancion_participante             TO `bi`;
GRANT SELECT ON obligatorio_sql_jose_torres.participante_programa_academico  TO `bi`; -- (si necesitás repetir, deja sólo lo imprescindible)

-- Permisos rol admin: hereda bi y suma privilegios de ABM
GRANT `bi` TO `admin`;
GRANT INSERT, UPDATE ON obligatorio_sql_jose_torres.sala                        TO `admin`;
GRANT INSERT, UPDATE ON obligatorio_sql_jose_torres.turno                       TO `admin`;
GRANT INSERT, UPDATE ON obligatorio_sql_jose_torres.participante                TO `admin`;
GRANT INSERT, UPDATE ON obligatorio_sql_jose_torres.participante_programa_academico TO `admin`;
GRANT INSERT, UPDATE ON obligatorio_sql_jose_torres.programa_academico          TO `admin`;
GRANT INSERT, UPDATE ON obligatorio_sql_jose_torres.sancion_participante        TO `admin`;

-- ===== Usuarios técnicos =====
CREATE USER IF NOT EXISTS 'app_user'@'%'  IDENTIFIED BY 'userpass15';
CREATE USER IF NOT EXISTS 'app_bi'@'%'    IDENTIFIED BY 'bipass69';
CREATE USER IF NOT EXISTS 'app_admin'@'%' IDENTIFIED BY 'adminpass87';

GRANT `user` TO 'app_user'@'%';
SET DEFAULT ROLE `user` TO 'app_user'@'%';

GRANT `bi` TO 'app_bi'@'%';
SET DEFAULT ROLE `bi` TO 'app_bi'@'%';

GRANT `admin` TO 'app_admin'@'%';
SET DEFAULT ROLE `admin` TO 'app_admin'@'%';

-- Usuario exclusivo para autenticación (único con SELECT en login)
CREATE USER IF NOT EXISTS 'app_auth'@'%' IDENTIFIED BY 'authpass42';
GRANT SELECT ON obligatorio_sql_jose_torres.login TO 'app_auth'@'%';

FLUSH PRIVILEGES;

SHOW GRANTS FOR 'app_user'@'%';
SHOW GRANTS FOR 'app_bi'@'%';
SHOW GRANTS FOR 'app_admin'@'%';
SHOW GRANTS FOR 'app_auth'@'%';