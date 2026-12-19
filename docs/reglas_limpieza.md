# Reglas de limpieza

Todas las reglas se aplican en SQL (DuckDB) en `sql/limpieza.sql`; las señales, en `sql/publicable.sql`. El número de cada regla aparece como comentario en el SQL.

## Lectura

- **R1. Todo como texto.** Las fuentes se leen sin inferir tipos. Se recortan espacios; los textos vacíos y «No Definido» pasan a nulo en las columnas llave.

## Llaves

- **R2. BPIN.** Se dejan solo los dígitos y se quitan los ceros a la izquierda. Un BPIN es válido si tiene 9 o más dígitos; si no, queda nulo y el proyecto se marca (`marca_bpin_invalido`) y no se publica. Se compara siempre como texto: así no se pierden dígitos en los BPIN de 13, 14 y 15 cifras.
- **R3. NIT.** Solo dígitos, sin ceros a la izquierda. Si tiene 10 dígitos y empieza por 8 o 9 se asume que trae pegado el dígito de verificación y se quita.
- **R4. Municipio.** Nombre en mayúsculas, sin tildes ni diéresis, sin signos y con espacios simples, comparado con DIVIPOLA (DANE, departamento 15). Equivalencias explícitas en la tabla `equivalencias_municipio`; por ejemplo, SECOP escribe «Güicán» y DIVIPOLA «Güicán de la Sierra» (15332). «No Definido» queda sin municipio.
  - **R4b.** El municipio de un proyecto es el código DANE de su entidad responsable en el DNP. El código `15` (Gobernación de Boyacá) se publica como «Gobernación de Boyacá (departamento)» con el código interno `15000`.
  - **R4e.** Si el BPIN de un proyecto trae `00415` justo después del año (posiciones 5 a 9, p. ej. `2024004150001`), el proyecto se asigna a la Gobernación (`15000`), sin importar su entidad responsable. Tiene prioridad sobre R4b. Regla pedida por Johan el 19-dic-2026.
  - **R4c.** El municipio de un contrato es el de la entidad que lo firma (columna `ciudad` de SECOP). Los contratos de la Gobernación (NIT 891800498) van a `15000` y no a Tunja.
  - **R4d.** Si el contrato no trae ciudad («No Definido»), se usa el municipio más frecuente de la misma entidad (mismo NIT) en sus demás contratos (`marca_municipio_por_entidad`).

## Fechas

- **R5. Fechas imposibles.** Se toma la parte AAAA-MM-DD. Si el año es anterior a 2000 o posterior a 2060, la fecha queda nula y el contrato se marca (`marca_fecha_imposible`).
- **R6. Fin antes de inicio.** Si la fecha de fin es anterior a la de inicio, el contrato se marca (`marca_fin_antes_inicio`). Las fechas se conservan como vienen.

## Montos

- **R7. Montos atípicos.** Los valores se convierten a número. Un valor menor o igual a cero, mayor a 1 billón de pesos (10¹²) o ilegible se marca (`marca_valor_atipico`) y queda fuera de todos los totales y comparaciones.
  - **R7b. Valor del proyecto.** Se usa el valor total del DNP; si no es válido (muchos proyectos «Viable» o «Formulación» lo reportan en 0), se usa el valor vigente (`fuente_valor`). Solo si ambos fallan el proyecto queda sin valor y marcado.

## Estados y duplicados

- **R8. Estado del contrato.** Se compara en minúsculas y sin tildes. Se consideran cerrados: «terminado», «cerrado» y «liquidado».
- **R9. Duplicados.** Un contrato por `id_contrato` (se conserva la primera fila descargada). Los pares BPIN–proceso se dejan únicos.

## Datos personales

- **R10. Contratistas.** Solo se muestran nombre y NIT del contratista cuando su documento es NIT (persona jurídica). Si es cédula, tarjeta de identidad, cédula de extranjería, permiso de protección o registro civil, aparece como «Persona natural» y su documento no se guarda en las capas limpia ni publicable. Otros tipos aparecen como «Proveedor sin NIT (nombre oculto)».
  - **R10b.** Si el objeto del contrato trae un número de cédula escrito («C.C. No. …», «cédula de ciudadanía …»), el número se reemplaza por «[documento oculto]».
  - No se descargan teléfonos, correos, direcciones, cuentas bancarias ni datos de ordenadores del gasto o supervisores: esas columnas no se piden a la API.

## Vencimiento y enlaces

- **R11. Vencido sin cierre.** Un contrato está vencido si su fecha de fin es anterior a la fecha de corte y su estado no es terminado, cerrado ni liquidado (ver R8).
- **R12. Enlace a SECOP.** Cuando la fuente trae `urlproceso`, se extrae la URL del proceso en SECOP II para enlazarla; solo se aceptan direcciones https de secop.gov.co.

## Cruce proyecto ↔ contrato

`SECOP II contratos.proceso_de_compra` = `BPIN por proceso.id_portafolio` (ambos `CO1.BDOS.*`), y `BPIN por proceso.codigo_bpin` = `DNP.bpin` (normalizados con R2). Un proceso puede declarar varios BPIN; en ese caso el contrato aparece en cada proyecto y se marca como «compartido». Los contratos compartidos no se suman para la señal «lo contratado supera el valor del proyecto», porque su valor no se puede repartir.

## Señales para revisar

Son neutras: indican un dato que conviene verificar, no una irregularidad.

1. **Proyecto sin contratos en SECOP II:** el DNP lo reporta «En Ejecución» o «Terminado» y no tiene ningún contrato ligado. Puede deberse a contratos en SECOP I, a convenios, a ejecución directa o a que el proceso no registró el BPIN.
2. **Lo contratado supera el valor del proyecto:** la suma de los contratos ligados solo a ese proyecto es mayor que su valor total en el DNP.
3. **Contrato con fin antes de inicio:** regla R6.
4. **Contrato vencido sin estado terminado o cerrado:** regla R11.

Además, cada municipio muestra los contratos firmados por entidades con sede en él que no se ligan a ningún proyecto de Boyacá (conteo y valor).
