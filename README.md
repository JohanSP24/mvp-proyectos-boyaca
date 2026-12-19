# ¿En qué terminaron los proyectos de mi municipio? · piloto Boyacá

Sitio estático que muestra, para cada municipio de Boyacá (y la Gobernación), sus proyectos de inversión registrados en el DNP y los contratos de SECOP II ligados a cada proyecto por el código BPIN, con «señales para revisar» neutras. Todo sale de datos abiertos de [datos.gov.co](https://www.datos.gov.co).

## Fuentes

| Uso | Conjunto | Filtro |
|---|---|---|
| Proyectos de inversión | DNP `cf9k-55fw` | entidad responsable con código DANE que empieza por 15 (Gobernación y municipios) |
| Contratos | SECOP II `jbjy-vk9h` | `departamento = 'Boyacá'` (todas las vigencias) |
| BPIN por proceso (puente) | SECOP II `d9na-abhe` | `codigo_bpin` de los proyectos descargados, por lotes de 200 |
| Referencia de municipios | DIVIPOLA `gdxc-w37w` | departamento 15 |

Cruce: `jbjy.proceso_de_compra = d9na.id_portafolio` y `d9na.codigo_bpin = cf9k.bpin` (BPIN como texto).

## Cómo correrlo en local

Requiere Python 3.11 o superior.

```powershell
python -m venv .venv
.venv\Scripts\activate          # en Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
python -m mvp                   # descarga, limpia, arma la capa publicable y genera site/
```

La descarga completa tarda unos 10–15 minutos (pausa de 1 s entre llamadas a la API). Para regenerar sin volver a descargar, usa un corte ya guardado:

```powershell
python -m mvp --corte 2026-12-18
```

Para ver el sitio:

```powershell
python -m http.server 8000 --directory site
```

y abre http://localhost:8000 (el buscador y la ficha de proyecto leen JSON, así que no funcionan abriendo el archivo directamente con doble clic).

Cada paso también se puede correr por separado: `python -m mvp.descargar`, `python -m mvp.procesar <corte>`, `python -m mvp.sitio`.

## Estructura

```
mvp/                    código Python
  config.py             fuentes, filtros, pausa, tolerancia
  descargar.py          paso 1: descarga paginada + manifest + control de completitud
  procesar.py           pasos 2 y 3: limpieza (SQL) y capa publicable
  sitio.py              paso 4: sitio estático con Jinja2
sql/
  limpieza.sql          reglas R1–R12
  publicable.sql        enlaces proyecto–contrato y señales
plantillas/             HTML (Jinja2), CSS y JS del sitio
docs/reglas_limpieza.md reglas numeradas (también se muestran en «Metodología»)
data/original/<corte>/  crudo intacto (.jsonl.gz) + manifest.json      (no se versiona)
data/limpia/            parquet                                        (no se versiona)
data/publicable/        CSV y JSON por municipio + resumen.json        (no se versiona)
site/                   sitio generado                                 (no se versiona)
.github/workflows/actualizar.yml
```

### Control de completitud

`manifest.json` registra, por fuente, la URL de la consulta, la fecha y hora, las filas descargadas y el `count(*)` que informa la API. Si en alguna fuente la diferencia supera el 0,5 % (margen por la actualización diaria) o una fuente falta, `python -m mvp` termina con código 2, **no** toca `data/publicable/` ni `site/`, y el corte no se publica.

El sitio se arma en `site.tmp/` y solo al final reemplaza `site/`, así que un fallo a mitad de camino tampoco deja un sitio a medias.

## Cómo publicar (GitHub Pages)

1. Sube este repositorio a GitHub.
2. En *Settings → Pages*, en *Source* elige **GitHub Actions**.
3. El flujo `.github/workflows/actualizar.yml` corre el día 3 de cada mes y también a mano (*Actions → Actualizar datos y publicar sitio → Run workflow*). Descarga, procesa, genera `site/` y lo despliega con `actions/deploy-pages`.
4. Si el control de completitud falla, el job falla antes de desplegar y Pages sigue mostrando la versión anterior.

**Qué se versiona:** solo código, plantillas y documentación. No se commitean datos (`data/` y `site/` están en `.gitignore`): el sitio se reconstruye completo en cada corrida de Actions, los CSV publicables viajan dentro del sitio (página «Descargas») y el `manifest.json` y el `resumen.json` de cada corrida quedan como artefacto de la ejecución durante 90 días. Así el repositorio no crece con cada actualización y no se guardan datos crudos con documentos de personas naturales.

## Datos personales

No se publican cédulas, teléfonos, cuentas ni direcciones; esas columnas ni siquiera se piden a la API, salvo el documento del contratista, que se usa solo para saber si es NIT. Los contratistas persona natural aparecen como «Persona natural». Ver regla R10 en `docs/reglas_limpieza.md`.

## Señales para revisar

Son neutras: «proyecto en ejecución o terminado sin contratos en SECOP II», «lo contratado supera el valor del proyecto», «contrato con fin antes de inicio» y «contrato vencido sin estado terminado o cerrado». Una señal no es una acusación.
