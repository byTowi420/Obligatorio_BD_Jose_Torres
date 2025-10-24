-- Quitar la FK de participante.email → login.correo (sin saber el nombre)
SET @fk := (
    SELECT CONSTRAINT_NAME
    FROM information_schema.KEY_COLUMN_USAGE
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'participante'
      AND COLUMN_NAME = 'email'
      AND REFERENCED_TABLE_NAME = 'login'
      AND REFERENCED_COLUMN_NAME = 'correo'
    LIMIT 1
);
SET @sql := IF(@fk IS NULL, 'SELECT 1', CONCAT('ALTER TABLE participante DROP FOREIGN KEY `', @fk, '`'));
PREPARE s FROM @sql; EXECUTE s; DEALLOCATE PREPARE s;

-- Dejar login vacía
SET FOREIGN_KEY_CHECKS = 0;
TRUNCATE TABLE login;
SET FOREIGN_KEY_CHECKS = 1;
