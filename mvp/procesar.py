"""Pasos 2 y 3 · Limpieza (SQL en DuckDB) y capa publicable.

data/original/<corte>/  ->  data/limpia/*.parquet  ->  data/publicable/ (CSV y JSON)
"""
import csv
import datetime as dt
import json
import shutil

import duckdb

from . import config as C


def _sql(nombre, carpeta, fecha_corte):
    s = (C.SQL / nombre).read_text(encoding="utf-8")
    return s.replace("{{ORIG}}", (C.ORIGINAL / carpeta).as_posix()).replace("{{CORTE}}", fecha_corte)


def _json(v):
    if isinstance(v, (dt.date, dt.datetime)):
        return v.isoformat()
    if isinstance(v, float):
        return round(v, 2)
    return v


def _filas(con, q, params=None):
    cur = con.execute(q, params or [])
    cols = [d[0] for d in cur.description]
    return [{k: _json(v) for k, v in zip(cols, r)} for r in cur.fetchall()]


def _csv(ruta, filas, cols=None):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    cols = cols or (list(filas[0].keys()) if filas else [])
    with open(ruta, "w", newline="", encoding="utf-8-sig") as fh:  # utf-8-sig: abre bien en Excel
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(filas)


# columnas del CSV plano proyecto + contrato (descargas)
COLS_PLANO = ["cod_mpio", "municipio", "bpin", "proyecto", "sector", "estado_dnp", "valor_proyecto",
              "senal_sin_contratos", "senal_contratado_mayor", "id_contrato", "referencia", "entidad", "objeto",
              "estado_contrato", "fecha_firma", "fecha_inicio", "fecha_fin", "valor_contrato", "proveedor",
              "nit_proveedor", "contrato_en_varios_proyectos", "senal_fin_antes_inicio", "senal_vencido_sin_cierre",
              "url_secop"]


def procesar(corte):
    manifest = json.loads((C.ORIGINAL / corte / "manifest.json").read_text(encoding="utf-8"))
    if not manifest.get("completitud_ok"):
        raise RuntimeError(f"El corte {corte} no pasó el control de completitud; no se procesa.")

    con = duckdb.connect()
    carpeta, corte = corte, manifest["corte"]  # carpeta del corte y su fecha (AAAA-MM-DD)
    con.execute(_sql("limpieza.sql", carpeta, corte))
    con.execute(_sql("publicable.sql", carpeta, corte))

    # --- capa limpia
    shutil.rmtree(C.LIMPIA, ignore_errors=True)
    C.LIMPIA.mkdir(parents=True)
    for t in ["divipola", "proyectos", "contratos", "bpin_procesos", "enlaces"]:
        con.execute(f"COPY {t} TO '{(C.LIMPIA / (t + '.parquet')).as_posix()}' (FORMAT parquet)")

    # --- capa publicable
    shutil.rmtree(C.PUBLICABLE, ignore_errors=True)
    (C.PUBLICABLE / "municipios").mkdir(parents=True)
    municipios = _filas(con, "SELECT * FROM pub_municipios")
    proyectos = _filas(con, "SELECT * FROM pub_proyectos ORDER BY cod_mpio, valor_total DESC NULLS LAST, bpin")
    contratos = _filas(con, "SELECT * FROM pub_contratos ORDER BY bpin, fecha_firma DESC NULLS LAST, id_contrato")
    _csv(C.PUBLICABLE / "municipios.csv", municipios)
    _csv(C.PUBLICABLE / "proyectos.csv", proyectos)
    _csv(C.PUBLICABLE / "contratos_ligados.csv", contratos)

    por_bpin = {}
    for c in contratos:
        por_bpin.setdefault(c["bpin"], []).append(c)
    nombre_mpio = {m["cod_mpio"]: m["nombre"] for m in municipios}
    por_mpio = {}
    for p in proyectos:
        p["contratos"] = por_bpin.get(p["bpin"], [])
        por_mpio.setdefault(p["cod_mpio"], []).append(p)

    plano_total = []
    for m in municipios:
        cod = m["cod_mpio"]
        lista = por_mpio.get(cod, [])
        doc = {"corte": corte, "municipio": m, "proyectos": lista}
        (C.PUBLICABLE / "municipios" / f"{cod}.json").write_text(
            json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        plano = []
        for p in lista:
            base = dict(cod_mpio=cod, municipio=m["nombre"], bpin=p["bpin"], proyecto=p["nombre"], sector=p["sector"],
                        estado_dnp=p["estado_dnp"], valor_proyecto=p["valor_total"],
                        senal_sin_contratos=p["senal_sin_contratos"], senal_contratado_mayor=p["senal_contratado_mayor"])
            if not p["contratos"]:
                plano.append(base)
            for c in p["contratos"]:
                plano.append(dict(base, id_contrato=c["id_contrato"], referencia=c["referencia"], entidad=c["entidad"],
                                  objeto=c["objeto"], estado_contrato=c["estado"], fecha_firma=c["fecha_firma"],
                                  fecha_inicio=c["fecha_inicio"], fecha_fin=c["fecha_fin"], valor_contrato=c["valor"],
                                  proveedor=c["proveedor"], nit_proveedor=c["nit_proveedor"],
                                  contrato_en_varios_proyectos=c["n_proyectos"] > 1,
                                  senal_fin_antes_inicio=c["senal_fin_antes_inicio"],
                                  senal_vencido_sin_cierre=c["senal_vencido_sin_cierre"], url_secop=c["url_secop"]))
        _csv(C.PUBLICABLE / "municipios" / f"{cod}.csv", plano, COLS_PLANO)
        plano_total += plano
    _csv(C.PUBLICABLE / "proyectos_y_contratos_boyaca.csv", plano_total, COLS_PLANO)

    # --- resumen / métricas de cruce (para Metodología y el reporte)
    r = con.execute("""
        SELECT (SELECT count(*) FROM contratos) AS contratos_boyaca,
               (SELECT count(DISTINCT id_contrato) FROM enlaces) AS contratos_ligados,
               (SELECT sum(valor) FROM contratos) AS valor_contratos,
               (SELECT sum(valor) FROM contratos WHERE id_contrato IN (SELECT id_contrato FROM enlaces)) AS valor_ligado,
               (SELECT count(*) FROM contratos WHERE cod_mpio_entidad IS NULL) AS contratos_sin_municipio,
               (SELECT count(*) FROM contratos WHERE marca_municipio_por_entidad) AS contratos_municipio_por_entidad,
               (SELECT count(*) FROM contratos WHERE marca_valor_atipico) AS contratos_valor_atipico,
               (SELECT count(*) FROM contratos WHERE marca_fecha_imposible) AS contratos_fecha_imposible,
               (SELECT count(*) FROM proyectos) AS proyectos_dnp,
               (SELECT count(*) FROM proyectos WHERE marca_bpin_invalido) AS proyectos_bpin_invalido,
               (SELECT count(*) FROM proyectos WHERE marca_valor_atipico) AS proyectos_valor_atipico,
               (SELECT count(*) FROM pub_proyectos) AS proyectos_publicados,
               (SELECT count(*) FROM pub_proyectos WHERE n_contratos > 0) AS proyectos_con_contratos,
               (SELECT count(DISTINCT id_contrato) FROM pub_contratos) AS contratos_publicados,
               (SELECT count(*) FROM contratos_multiproyecto WHERE n_proyectos > 1) AS contratos_en_varios_proyectos,
               (SELECT count(*) FROM pub_proyectos WHERE senal_sin_contratos) AS senal_sin_contratos,
               (SELECT count(*) FROM pub_proyectos WHERE senal_contratado_mayor) AS senal_contratado_mayor,
               (SELECT count(DISTINCT id_contrato) FROM pub_contratos WHERE senal_fin_antes_inicio) AS senal_fin_antes_inicio,
               (SELECT count(DISTINCT id_contrato) FROM pub_contratos WHERE senal_vencido_sin_cierre) AS senal_vencido_sin_cierre,
               (SELECT count(*) FROM bpin_procesos) AS pares_bpin_proceso,
               (SELECT list(DISTINCT ciudad_original) FROM contratos WHERE cod_mpio_entidad IS NULL) AS ciudades_sin_codigo
    """).fetchone()
    cols = [d[0] for d in con.description]
    res = dict(zip(cols, r))
    res["pct_contratos_ligados"] = round(100 * res["contratos_ligados"] / res["contratos_boyaca"], 2)
    res["pct_valor_ligado"] = round(100 * res["valor_ligado"] / res["valor_contratos"], 2)
    res["municipios_publicados"] = sum(1 for m in municipios if m["cod_mpio"] != "15000")
    res["valor_contratos"] = round(res["valor_contratos"], 0)
    res["valor_ligado"] = round(res["valor_ligado"], 0)
    resumen = {"corte": corte, "carpeta": carpeta, "generado": dt.datetime.now().isoformat(timespec="seconds"),
               "fuentes": {k: {x: v.get(x) for x in ("dataset", "titulo", "portal", "filas_descargadas", "count_api",
                                                       "diferencia_pct", "completo", "fecha_hora")}
                           for k, v in manifest["fuentes"].items()},
               "metricas": res}
    (C.PUBLICABLE / "resumen.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=2, default=str),
                                               encoding="utf-8")
    return resumen


if __name__ == "__main__":
    import sys
    print(json.dumps(procesar(sys.argv[1])["metricas"], ensure_ascii=False, indent=2, default=str))
