"""Paso 1 · Descarga completa y paginada de las fuentes a data/original/<corte>/.

- Guarda el crudo tal como lo devuelve la API (JSON por líneas, gzip) + manifest.json.
- Control de completitud: para cada fuente compara filas descargadas con count(*) de la API.
  Si alguna difiere más de la tolerancia (0,5 %) o falta una fuente, termina con error
  y el corte NO se publica.
"""
import datetime as dt
import gzip
import json
import sys
import time
from urllib.parse import urlencode

import requests

from . import config as C

SES = requests.Session()
SES.headers["User-Agent"] = "mvp-proyectos-municipio/1.0 (datos abiertos; uso cívico)"
LLAMADAS = [0]


class CompletitudError(RuntimeError):
    pass


def api(ds_id, params, intentos=4):
    """GET con pausa fija y reintentos con espera creciente. No evade límites."""
    url = f"{C.API}/{ds_id}.json"
    err = ""
    for t in range(intentos):
        time.sleep(C.PAUSA_S)
        LLAMADAS[0] += 1
        try:
            r = SES.get(url, params=params, timeout=300)
            if r.status_code == 200:
                return r.json()
            err = f"HTTP {r.status_code}: {r.text[:300]}"
            if r.status_code in (400, 403, 404):
                break
        except requests.RequestException as e:
            err = str(e)[:300]
        espera = 10 * (t + 1)
        print(f"    reintento {t + 1} en {espera}s: {err}", flush=True)
        time.sleep(espera)
    raise RuntimeError(f"{ds_id}: {err}")


def contar(ds_id, where):
    return int(api(ds_id, {"$select": "count(*) as n", "$where": where})[0]["n"])


def paginar(ds_id, select, where, fh):
    n = 0
    while True:
        p = {"$select": select, "$where": where, "$order": ":id", "$limit": C.PAGINA, "$offset": n}
        filas = api(ds_id, p)
        for f in filas:
            fh.write(json.dumps(f, ensure_ascii=False) + "\n")
        n += len(filas)
        print(f"    {ds_id}: {n:,} filas", flush=True)
        if len(filas) < C.PAGINA:
            return n


def fuente_paginada(clave, carpeta):
    f = C.FUENTES[clave]
    esperado = contar(f["id"], f["where"])
    with gzip.open(carpeta / f"{clave}.jsonl.gz", "wt", encoding="utf-8") as fh:
        n = paginar(f["id"], f["select"], f["where"], fh)
    consulta = f"{C.API}/{f['id']}.json?" + urlencode(
        {"$select": f["select"], "$where": f["where"], "$order": ":id", "$limit": C.PAGINA})
    return dict(filas_descargadas=n, count_api=esperado, url_consulta=consulta + " (paginada con $offset)")


def fuente_bpin(carpeta):
    """d9na-abhe no tiene departamento: se consulta por lotes de BPIN de los proyectos de Boyacá."""
    f = C.FUENTES["bpin_procesos"]
    bpins = set()
    with gzip.open(carpeta / "proyectos.jsonl.gz", "rt", encoding="utf-8") as fh:
        for linea in fh:
            b = (json.loads(linea).get("bpin") or "").strip()
            if b and "'" not in b:
                bpins.add(b)
    bpins = sorted(bpins)
    total_desc = total_api = 0
    lotes = range(0, len(bpins), C.LOTE_BPIN)
    with gzip.open(carpeta / "bpin_procesos.jsonl.gz", "wt", encoding="utf-8") as fh:
        for k, i in enumerate(lotes):
            parte = bpins[i:i + C.LOTE_BPIN]
            where = "codigo_bpin in (" + ",".join(f"'{b}'" for b in parte) + ")"
            total_api += contar(f["id"], where)
            total_desc += paginar_silencioso(f["id"], f["select"], where, fh)
            if k % 20 == 0 or k == len(lotes) - 1:
                print(f"    d9na lote {k + 1}/{len(lotes)}: {total_desc:,} filas (API {total_api:,})", flush=True)
    consulta = f"{C.API}/{f['id']}.json?" + urlencode({"$select": f["select"], "$where": "codigo_bpin in (...)"})
    return dict(filas_descargadas=total_desc, count_api=total_api, lotes=len(lotes), bpin_consultados=len(bpins),
                url_consulta=consulta + f" (lotes de {C.LOTE_BPIN} BPIN de proyectos de Boyacá; count(*) por lote)")


def paginar_silencioso(ds_id, select, where, fh):
    n = 0
    while True:
        filas = api(ds_id, {"$select": select, "$where": where, "$order": ":id", "$limit": 50000, "$offset": n})
        for f in filas:
            fh.write(json.dumps(f, ensure_ascii=False) + "\n")
        n += len(filas)
        if len(filas) < 50000:
            return n


def descargar(corte=None):
    corte = corte or dt.date.today().isoformat()
    carpeta = C.ORIGINAL / corte
    carpeta.mkdir(parents=True, exist_ok=True)
    manifest = {"corte": corte, "departamento": C.DEPARTAMENTO, "inicio": dt.datetime.now().isoformat(timespec="seconds"),
                "pausa_entre_llamadas_s": C.PAUSA_S, "tolerancia": C.TOLERANCIA, "fuentes": {}}
    mpath = carpeta / "manifest.json"

    def guardar():
        manifest["llamadas_api"] = LLAMADAS[0]
        mpath.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    orden = ["divipola", "proyectos", "contratos", "bpin_procesos"]
    errores = []
    for clave in orden:
        f = C.FUENTES[clave]
        print(f"== {clave} ({f['id']})", flush=True)
        t0 = dt.datetime.now()
        try:
            res = fuente_bpin(carpeta) if clave == "bpin_procesos" else fuente_paginada(clave, carpeta)
        except Exception as e:  # una fuente que falta invalida el corte
            res = {"error": str(e)[:500], "filas_descargadas": None, "count_api": None}
        res.update(dataset=f["id"], titulo=f["titulo"], portal=C.url_portal(clave),
                   fecha_hora=t0.isoformat(timespec="seconds"), archivo=f"{clave}.jsonl.gz")
        n, m = res["filas_descargadas"], res["count_api"]
        if n is None or m is None:
            res["completo"] = False
            errores.append(f"{clave}: falta la fuente ({res.get('error')})")
        else:
            dif = abs(n - m) / m if m else (0 if n == 0 else 1)
            res["diferencia_pct"] = round(100 * dif, 3)
            res["completo"] = dif <= C.TOLERANCIA and m > 0
            if not res["completo"]:
                errores.append(f"{clave}: descargadas {n:,} vs count(*) {m:,} ({100 * dif:.2f} %)")
        manifest["fuentes"][clave] = res
        guardar()
        print(f"   -> {n} filas / API {m} / completo={res['completo']}", flush=True)
        if clave == "proyectos" and not res["completo"]:
            break  # sin proyectos no se puede consultar d9na
    for clave in orden:
        if clave not in manifest["fuentes"]:
            errores.append(f"{clave}: no se descargó")
    manifest["fin"] = dt.datetime.now().isoformat(timespec="seconds")
    manifest["completitud_ok"] = not errores
    manifest["errores"] = errores
    guardar()
    if errores:
        raise CompletitudError("Corte incompleto, no se publica:\n  " + "\n  ".join(errores))
    return corte


if __name__ == "__main__":
    try:
        print("Corte:", descargar(sys.argv[1] if len(sys.argv) > 1 else None))
    except CompletitudError as e:
        print(e, file=sys.stderr)
        sys.exit(2)
