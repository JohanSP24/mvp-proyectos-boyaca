-- Limpieza: data/original/<corte>/*.jsonl.gz  ->  tablas limpias (se exportan a data/limpia/*.parquet)
-- Cada regla está numerada (R1..R12, con subreglas como R4e) y explicada en docs/reglas_limpieza.md.
-- Variables reemplazadas por Python: {{ORIG}} carpeta del corte, {{CORTE}} fecha de corte (AAAA-MM-DD).

-- R1. Lectura: todo se lee como texto, sin inferir tipos; se recortan espacios y los vacíos /
--     "No Definido" pasan a NULL en columnas llave.
CREATE OR REPLACE MACRO txt(x) AS nullif(nullif(nullif(trim(x), ''), 'No Definido'), 'No definido');

-- R2. BPIN: solo dígitos, sin ceros a la izquierda; válido si tiene 9 o más dígitos.
CREATE OR REPLACE MACRO norm_bpin(x) AS CASE
    WHEN length(ltrim(regexp_replace(coalesce(x, ''), '[^0-9]', '', 'g'), '0')) >= 9
    THEN ltrim(regexp_replace(x, '[^0-9]', '', 'g'), '0') END;

-- R3. NIT: solo dígitos, sin ceros a la izquierda; si tiene 10 dígitos y empieza por 8 o 9
--     se asume dígito de verificación pegado y se quita.
CREATE OR REPLACE MACRO norm_nit(x) AS CASE
    WHEN length(ltrim(regexp_replace(coalesce(x, ''), '[^0-9]', '', 'g'), '0')) = 10
         AND left(ltrim(regexp_replace(x, '[^0-9]', '', 'g'), '0'), 1) IN ('8', '9')
    THEN left(ltrim(regexp_replace(x, '[^0-9]', '', 'g'), '0'), 9)
    ELSE nullif(ltrim(regexp_replace(coalesce(x, ''), '[^0-9]', '', 'g'), '0'), '') END;

-- R4. Nombres de municipio: mayúsculas, sin tildes ni diéresis, sin signos, espacios simples.
CREATE OR REPLACE MACRO norm_nombre(x) AS
    trim(regexp_replace(regexp_replace(upper(strip_accents(coalesce(x, ''))), '[^A-Z0-9 ]', ' ', 'g'), '\s+', ' ', 'g'));

-- R5. Fechas: se toma AAAA-MM-DD; un año antes de 2000 o después de 2060 se considera imposible -> NULL y marca.
CREATE OR REPLACE MACRO fecha_ok(x) AS CASE
    WHEN try_cast(left(x, 10) AS DATE) BETWEEN DATE '2000-01-01' AND DATE '2060-12-31'
    THEN try_cast(left(x, 10) AS DATE) END;
CREATE OR REPLACE MACRO fecha_imposible(x) AS (txt(x) IS NOT NULL AND fecha_ok(x) IS NULL);

-- R7. Montos: a número; <= 0 o > 1 billón (1e12 COP) se marcan como atípicos y quedan fuera de totales.
CREATE OR REPLACE MACRO monto(x) AS try_cast(x AS DOUBLE);
CREATE OR REPLACE MACRO monto_atipico(x) AS (monto(x) IS NULL OR monto(x) <= 0 OR monto(x) > 1e12);

-- ---------------------------------------------------------------- DIVIPOLA (referencia)
CREATE OR REPLACE TABLE divipola AS
SELECT txt(cod_mpio) AS cod_mpio, txt(nom_mpio) AS nom_mpio, norm_nombre(nom_mpio) AS nombre_norm
FROM read_json('{{ORIG}}/divipola.jsonl.gz', format = 'newline_delimited',
               columns = {cod_dpto: 'VARCHAR', dpto: 'VARCHAR', cod_mpio: 'VARCHAR', nom_mpio: 'VARCHAR', tipo_municipio: 'VARCHAR'})
WHERE cod_dpto = '15';

-- R4 (cont.). Equivalencias de nombres que SECOP escribe distinto a DIVIPOLA (se agregan aquí cuando aparezcan).
CREATE OR REPLACE TABLE equivalencias_municipio AS
SELECT * FROM (VALUES
    ('GUICAN', '15332'),              -- SECOP "Güicán" = DIVIPOLA "Güicán de la Sierra"
    ('VILLA DE LEIVA', '15407')       -- variante ortográfica de "Villa de Leyva"
) t(nombre_norm, cod_mpio);

CREATE OR REPLACE TABLE municipios_nombre AS
SELECT nombre_norm, cod_mpio FROM divipola
UNION SELECT nombre_norm, cod_mpio FROM equivalencias_municipio;

-- ---------------------------------------------------------------- DNP proyectos
CREATE OR REPLACE TABLE proyectos AS
WITH r AS (
    SELECT * FROM read_json('{{ORIG}}/proyectos.jsonl.gz', format = 'newline_delimited', columns = {
        bpin: 'VARCHAR', nombreproyecto: 'VARCHAR', estadoproyecto: 'VARCHAR', subestadoproyecto: 'VARCHAR',
        horizonte: 'VARCHAR', sector: 'VARCHAR', entidadresponsable: 'VARCHAR', codigoentidadresponsable: 'VARCHAR',
        tipoproyecto: 'VARCHAR', valortotalproyecto: 'VARCHAR', valorvigenteproyecto: 'VARCHAR',
        valorobligacionproyecto: 'VARCHAR', valorpagoproyecto: 'VARCHAR'})
)
SELECT
    norm_bpin(bpin)                          AS bpin,
    txt(bpin)                                AS bpin_original,
    norm_bpin(bpin) IS NULL                  AS marca_bpin_invalido,          -- R2
    trim(regexp_replace(nombreproyecto, '\s+', ' ', 'g')) AS nombre,
    txt(estadoproyecto)                      AS estado_dnp,
    txt(subestadoproyecto)                   AS subestado_dnp,
    txt(horizonte)                           AS horizonte,
    txt(sector)                              AS sector,
    txt(tipoproyecto)                        AS tipo_proyecto,
    txt(codigoentidadresponsable)            AS cod_entidad,
    -- R4b. Municipio del proyecto = código DANE de la entidad responsable; '15' = Gobernación de Boyacá
    -- R4e. BPIN con '00415' justo después del año (posiciones 5 a 9) -> Gobernación ('15000'), con prioridad sobre R4b
    CASE WHEN substr(norm_bpin(bpin), 5, 5) = '00415' THEN '15000'
         WHEN txt(codigoentidadresponsable) = '15' THEN '15000'
         WHEN txt(codigoentidadresponsable) IN (SELECT cod_mpio FROM divipola) THEN txt(codigoentidadresponsable) END AS cod_mpio,
    -- Municipio según la entidad responsable solo (R4b, sin R4e): es el que cuenta datos.gov.co por codigoentidadresponsable
    CASE WHEN txt(codigoentidadresponsable) = '15' THEN '15000'
         WHEN txt(codigoentidadresponsable) IN (SELECT cod_mpio FROM divipola) THEN txt(codigoentidadresponsable) END AS cod_mpio_entidad,
    -- R7b. Valor del proyecto: valor total; si no es válido (p. ej. 0 en proyectos «Viable»), el valor vigente
    CASE WHEN NOT monto_atipico(valortotalproyecto) THEN monto(valortotalproyecto)
         WHEN NOT monto_atipico(valorvigenteproyecto) THEN monto(valorvigenteproyecto) END AS valor_total,
    CASE WHEN NOT monto_atipico(valortotalproyecto) THEN 'valor total'
         WHEN NOT monto_atipico(valorvigenteproyecto) THEN 'valor vigente' END AS fuente_valor,
    (monto_atipico(valortotalproyecto) AND monto_atipico(valorvigenteproyecto)) AS marca_valor_atipico,  -- R7
    monto(valorvigenteproyecto)              AS valor_vigente,
    monto(valorobligacionproyecto)           AS valor_obligado,
    monto(valorpagoproyecto)                 AS valor_pagado
FROM r;

-- ---------------------------------------------------------------- SECOP II contratos
CREATE OR REPLACE TABLE contratos AS
WITH r AS (
    SELECT *, row_number() OVER () AS fila FROM read_json('{{ORIG}}/contratos.jsonl.gz', format = 'newline_delimited', columns = {
        id_contrato: 'VARCHAR', proceso_de_compra: 'VARCHAR', referencia_del_contrato: 'VARCHAR', nombre_entidad: 'VARCHAR',
        nit_entidad: 'VARCHAR', departamento: 'VARCHAR', ciudad: 'VARCHAR', estado_contrato: 'VARCHAR',
        tipo_de_contrato: 'VARCHAR', modalidad_de_contratacion: 'VARCHAR', objeto_del_contrato: 'VARCHAR',
        fecha_de_firma: 'VARCHAR', fecha_de_inicio_del_contrato: 'VARCHAR', fecha_de_fin_del_contrato: 'VARCHAR',
        tipodocproveedor: 'VARCHAR', documento_proveedor: 'VARCHAR', proveedor_adjudicado: 'VARCHAR',
        valor_del_contrato: 'VARCHAR', valor_pagado: 'VARCHAR', urlproceso: 'JSON'})
),
-- R9. Duplicados: un contrato por id_contrato (se conserva la primera fila descargada).
u AS (SELECT * FROM r QUALIFY row_number() OVER (PARTITION BY id_contrato ORDER BY fila) = 1),
b AS (
    SELECT u.*,
        fecha_ok(fecha_de_inicio_del_contrato) AS f_ini,
        fecha_ok(fecha_de_fin_del_contrato)    AS f_fin,
        -- R8. Estado normalizado: minúsculas, sin tildes
        lower(strip_accents(trim(estado_contrato))) AS estado_norm,
        -- R10. Datos personales: solo se identifica al proveedor si su documento es NIT (persona jurídica)
        coalesce(tipodocproveedor, '') ILIKE 'NIT' AS proveedor_es_juridica
    FROM u
)
SELECT
    txt(id_contrato)                         AS id_contrato,
    txt(proceso_de_compra)                   AS proceso_de_compra,
    txt(referencia_del_contrato)             AS referencia,
    txt(nombre_entidad)                      AS entidad,
    norm_nit(nit_entidad)                    AS nit_entidad,                   -- R3
    txt(ciudad)                              AS ciudad_original,
    -- R4c. Municipio de la entidad contratante: Gobernación (NIT 891800498) -> '15000'; resto por nombre de ciudad
    -- R4d. Si la ciudad no viene, se usa el municipio más frecuente de la misma entidad (NIT) en sus otros contratos
    CASE WHEN norm_nit(nit_entidad) = '891800498' THEN '15000'
         ELSE coalesce(mn.cod_mpio, en.cod_mpio) END AS cod_mpio_entidad,
    mn.cod_mpio IS NULL AND en.cod_mpio IS NOT NULL AS marca_municipio_por_entidad,
    txt(estado_contrato)                     AS estado,
    estado_norm,
    txt(tipo_de_contrato)                    AS tipo_contrato,
    txt(modalidad_de_contratacion)           AS modalidad,
    -- R10b. Números de cédula escritos dentro del objeto del contrato se reemplazan por [documento oculto]
    regexp_replace(trim(regexp_replace(objeto_del_contrato, '\s+', ' ', 'g')),
        '((C\.?\s?C\.?|c[eé]dula( de ciudadan[ií]a)?)\s*(N[o°º]?\.?\s*)?)[0-9][0-9.]{5,}', '\1[documento oculto]', 'gi') AS objeto,
    fecha_ok(fecha_de_firma)                 AS fecha_firma,
    f_ini                                    AS fecha_inicio,
    f_fin                                    AS fecha_fin,
    (fecha_imposible(fecha_de_firma) OR fecha_imposible(fecha_de_inicio_del_contrato)
        OR fecha_imposible(fecha_de_fin_del_contrato)) AS marca_fecha_imposible,  -- R5
    coalesce(f_fin < f_ini, false)           AS marca_fin_antes_inicio,         -- R6
    -- R11. Vencido: la fecha de fin ya pasó (a la fecha de corte) y el estado no es terminado/cerrado/liquidado
    coalesce(f_fin < DATE '{{CORTE}}' AND estado_norm NOT IN ('terminado', 'cerrado', 'liquidado'), false) AS marca_vencido_sin_cierre,
    CASE WHEN monto_atipico(valor_del_contrato) THEN NULL ELSE monto(valor_del_contrato) END AS valor,
    monto_atipico(valor_del_contrato)        AS marca_valor_atipico,           -- R7
    monto(valor_pagado)                      AS valor_pagado,
    proveedor_es_juridica,
    CASE WHEN proveedor_es_juridica THEN trim(proveedor_adjudicado)
         WHEN tipodocproveedor ILIKE '%dula%' OR tipodocproveedor ILIKE '%tarjeta%' OR tipodocproveedor ILIKE '%registro civil%'
              OR tipodocproveedor ILIKE '%permiso%' THEN 'Persona natural'
         ELSE 'Proveedor sin NIT (nombre oculto)' END AS proveedor,
    CASE WHEN proveedor_es_juridica THEN norm_nit(documento_proveedor) END AS nit_proveedor,
    -- R12. Enlace al proceso en SECOP: se extrae la URL del campo urlproceso cuando viene
    CASE WHEN regexp_matches(json_extract_string(urlproceso, '$.url'), '^https://[a-z.]*secop\.gov\.co/[^''"<> ]*$')
         THEN json_extract_string(urlproceso, '$.url') END AS url_secop
FROM b
LEFT JOIN municipios_nombre mn ON mn.nombre_norm = norm_nombre(b.ciudad)
LEFT JOIN (
    SELECT norm_nit(r.nit_entidad) AS nit, mode(m.cod_mpio) AS cod_mpio
    FROM read_json('{{ORIG}}/contratos.jsonl.gz', format = 'newline_delimited',
                   columns = {nit_entidad: 'VARCHAR', ciudad: 'VARCHAR'}) r
    JOIN municipios_nombre m ON m.nombre_norm = norm_nombre(r.ciudad)
    GROUP BY 1
) en ON en.nit = norm_nit(b.nit_entidad);

-- ---------------------------------------------------------------- SECOP II BPIN por proceso
CREATE OR REPLACE TABLE bpin_procesos AS
SELECT DISTINCT norm_bpin(codigo_bpin) AS bpin, txt(id_portafolio) AS id_portafolio
FROM read_json('{{ORIG}}/bpin_procesos.jsonl.gz', format = 'newline_delimited', columns = {
    codigo_bpin: 'VARCHAR', anno_bpin: 'VARCHAR', id_proceso: 'VARCHAR', id_contracto: 'VARCHAR',
    id_portafolio: 'VARCHAR', validacion_bpin: 'VARCHAR'})
WHERE norm_bpin(codigo_bpin) IS NOT NULL AND txt(id_portafolio) IS NOT NULL;
