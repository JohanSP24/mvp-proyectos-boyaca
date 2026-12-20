-- Capa publicable: municipio -> proyectos -> contratos ligados + señales para revisar.
-- Parte de las tablas limpias (proyectos, contratos, bpin_procesos, divipola).
-- Las señales son neutras: indican algo que conviene revisar, no una irregularidad.

-- Enlace contrato <-> proyecto: contratos.proceso_de_compra = bpin_procesos.id_portafolio, BPIN = proyectos.bpin
CREATE OR REPLACE TABLE enlaces AS
SELECT DISTINCT p.bpin, c.id_contrato
FROM contratos c
JOIN bpin_procesos b ON b.id_portafolio = c.proceso_de_compra
JOIN proyectos p ON p.bpin = b.bpin;

-- Un proceso puede declarar varios BPIN: el valor del contrato no se puede repartir entre ellos.
CREATE OR REPLACE TABLE contratos_multiproyecto AS
SELECT id_contrato, count(*) AS n_proyectos FROM enlaces GROUP BY 1;

CREATE OR REPLACE TABLE pub_contratos AS
SELECT e.bpin, c.id_contrato, c.referencia, c.entidad, c.nit_entidad, c.ciudad_original AS ciudad_entidad,
       c.objeto, c.tipo_contrato, c.modalidad, c.estado, c.fecha_firma, c.fecha_inicio, c.fecha_fin,
       c.valor, c.marca_valor_atipico, c.valor_pagado, c.proveedor, c.nit_proveedor, c.url_secop,
       m.n_proyectos,
       c.marca_fecha_imposible,
       c.marca_fin_antes_inicio   AS senal_fin_antes_inicio,
       c.marca_vencido_sin_cierre AS senal_vencido_sin_cierre
FROM enlaces e
JOIN contratos c USING (id_contrato)
JOIN contratos_multiproyecto m USING (id_contrato);

CREATE OR REPLACE TABLE pub_proyectos AS
WITH agg AS (
    SELECT bpin,
           count(*)                                   AS n_contratos,
           sum(valor)                                 AS valor_contratado,
           -- para comparar con el valor del proyecto solo se suman contratos ligados a un único proyecto
           sum(valor) FILTER (WHERE n_proyectos = 1)  AS valor_contratado_exclusivo,
           count(*) FILTER (WHERE n_proyectos > 1)    AS n_contratos_compartidos,
           count(*) FILTER (WHERE senal_fin_antes_inicio)   AS n_fin_antes_inicio,
           count(*) FILTER (WHERE senal_vencido_sin_cierre) AS n_vencidos_sin_cierre
    FROM pub_contratos GROUP BY 1
)
SELECT p.bpin, p.nombre, p.sector, p.estado_dnp, p.subestado_dnp, p.horizonte, p.tipo_proyecto, p.fuente_valor,
       p.cod_mpio, p.valor_total, p.marca_valor_atipico, p.valor_obligado, p.valor_pagado AS valor_pagado_dnp,
       coalesce(a.n_contratos, 0)            AS n_contratos,
       coalesce(a.valor_contratado, 0)       AS valor_contratado,
       coalesce(a.n_contratos_compartidos, 0) AS n_contratos_compartidos,
       -- Señal 1: proyecto en ejecución o terminado según DNP y sin ningún contrato ligado en SECOP II
       (p.estado_dnp IN ('En Ejecución', 'Terminado') AND a.bpin IS NULL) AS senal_sin_contratos,
       -- Señal 2: la suma contratada (contratos exclusivos del proyecto) supera el valor total del proyecto
       coalesce(a.valor_contratado_exclusivo > p.valor_total, false)  AS senal_contratado_mayor,
       coalesce(a.n_fin_antes_inicio, 0)     AS n_fin_antes_inicio,
       coalesce(a.n_vencidos_sin_cierre, 0)  AS n_vencidos_sin_cierre
FROM proyectos p
LEFT JOIN agg a USING (bpin)
WHERE p.bpin IS NOT NULL AND p.cod_mpio IS NOT NULL;

-- Contratos firmados por entidades con sede en el municipio que no se ligan a ningún proyecto de Boyacá
CREATE OR REPLACE TABLE pub_sin_bpin AS
SELECT coalesce(cod_mpio_entidad, 'sin_municipio') AS cod_mpio,
       count(*) AS n_contratos, sum(valor) AS valor
FROM contratos c
WHERE NOT EXISTS (SELECT 1 FROM enlaces e WHERE e.id_contrato = c.id_contrato)
GROUP BY 1;

CREATE OR REPLACE TABLE pub_municipios AS
WITH m AS (
    SELECT cod_mpio, nom_mpio AS nombre FROM divipola
    UNION ALL SELECT '15000', 'Gobernación de Boyacá (departamento)'
),
p AS (
    SELECT cod_mpio,
           count(*) AS n_proyectos,
           sum(valor_total) AS valor_proyectos,
           count(*) FILTER (WHERE estado_dnp = 'En Ejecución') AS n_en_ejecucion,
           count(*) FILTER (WHERE estado_dnp = 'Terminado')    AS n_terminados,
           count(*) FILTER (WHERE n_contratos > 0)             AS n_proyectos_con_contratos,
           count(*) FILTER (WHERE senal_sin_contratos)         AS senal_sin_contratos,
           count(*) FILTER (WHERE senal_contratado_mayor)      AS senal_contratado_mayor
    FROM pub_proyectos GROUP BY 1
),
c AS (
    SELECT pp.cod_mpio,
           count(DISTINCT pc.id_contrato) AS n_contratos_ligados,
           count(DISTINCT pc.id_contrato) FILTER (WHERE pc.senal_fin_antes_inicio)   AS senal_fin_antes_inicio,
           count(DISTINCT pc.id_contrato) FILTER (WHERE pc.senal_vencido_sin_cierre) AS senal_vencido_sin_cierre
    FROM pub_contratos pc JOIN pub_proyectos pp USING (bpin) GROUP BY 1
),
f AS (  -- conteo que da datos.gov.co (por entidad responsable) y en qué se diferencia del publicado
    SELECT cod_mpio_entidad AS cod_mpio,
           count(*) AS n_proyectos_fuente,
           count(*) FILTER (WHERE bpin IS NOT NULL AND cod_mpio IS DISTINCT FROM cod_mpio_entidad) AS n_r4e_salen,
           count(*) FILTER (WHERE bpin IS NULL OR cod_mpio IS NULL) AS n_excluidos
    FROM proyectos WHERE cod_mpio_entidad IS NOT NULL GROUP BY 1
),
e AS (  -- proyectos que R4e trae de otra entidad responsable
    SELECT cod_mpio, count(*) AS n_r4e_entran
    FROM proyectos WHERE bpin IS NOT NULL AND cod_mpio IS NOT NULL AND cod_mpio IS DISTINCT FROM cod_mpio_entidad
    GROUP BY 1
),
v AS (  -- valor contratado ligado sin contar dos veces un contrato
    SELECT cod_mpio, sum(valor) AS valor_contratos_ligados FROM (
        SELECT DISTINCT pp.cod_mpio, pc.id_contrato, pc.valor
        FROM pub_contratos pc JOIN pub_proyectos pp USING (bpin)) GROUP BY 1
)
SELECT m.cod_mpio, m.nombre,
       coalesce(p.n_proyectos, 0) AS n_proyectos, p.valor_proyectos,
       coalesce(p.n_en_ejecucion, 0) AS n_en_ejecucion, coalesce(p.n_terminados, 0) AS n_terminados,
       coalesce(p.n_proyectos_con_contratos, 0) AS n_proyectos_con_contratos,
       coalesce(c.n_contratos_ligados, 0) AS n_contratos_ligados, coalesce(v.valor_contratos_ligados, 0) AS valor_contratos_ligados,
       coalesce(s.n_contratos, 0) AS n_contratos_sin_bpin, coalesce(s.valor, 0) AS valor_contratos_sin_bpin,
       coalesce(p.senal_sin_contratos, 0) AS senal_sin_contratos,
       coalesce(p.senal_contratado_mayor, 0) AS senal_contratado_mayor,
       coalesce(c.senal_fin_antes_inicio, 0) AS senal_fin_antes_inicio,
       coalesce(c.senal_vencido_sin_cierre, 0) AS senal_vencido_sin_cierre,
       coalesce(f.n_proyectos_fuente, 0) AS n_proyectos_fuente,
       coalesce(e.n_r4e_entran, 0) AS n_r4e_entran,
       coalesce(f.n_r4e_salen, 0) AS n_r4e_salen,
       coalesce(f.n_excluidos, 0) AS n_excluidos
FROM m
LEFT JOIN p USING (cod_mpio) LEFT JOIN c USING (cod_mpio) LEFT JOIN v USING (cod_mpio)
LEFT JOIN pub_sin_bpin s USING (cod_mpio)
LEFT JOIN f USING (cod_mpio) LEFT JOIN e USING (cod_mpio)
ORDER BY m.cod_mpio = '15000' DESC, m.nombre;
