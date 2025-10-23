
-- Salas más reservadas
select s.*, count(*) as cantidad_resrevas from sala s
join reserva r on s.nombre_sala = r.nombre_sala and s.edificio = r.edificio
where r.fecha between '2025-08-01' and '2025-08-31'
group by s.edificio, s.nombre_sala
order by cantidad_resrevas desc ;

-- Turnos más demandados
select t.*, count(*) as cantidad from turno t
join reserva r on t.id_turno = r.id_turno
where r.fecha between '2025-08-01' and '2025-08-31'
group by r.id_turno
order by cantidad desc;

-- Promedio de participantes por sala
SELECT r.nombre_sala, r.edificio, AVG(cnt.cant) AS promedio_participantes
FROM reserva r
         JOIN (
    SELECT id_reserva, COUNT(*) AS cant
    FROM reserva_participante
    GROUP BY id_reserva
) cnt ON cnt.id_reserva = r.id_reserva
GROUP BY r.nombre_sala, r.edificio
ORDER BY promedio_participantes DESC;