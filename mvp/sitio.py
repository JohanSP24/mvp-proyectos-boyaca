"""Paso 4 · Sitio estático en site/ generado con Jinja2 a partir de data/publicable/.

Se construye en site.tmp/ y solo al final reemplaza site/: si algo falla, el sitio anterior queda.
"""
import datetime as dt
import html
import json
import re
import shutil
import urllib.parse
import zipfile

from jinja2 import Environment, FileSystemLoader, select_autoescape

from . import config as C

MESES = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()
MINUSCULAS = {"de", "del", "la", "las", "los", "el", "y", "e"}


def miles(v):
    return "–" if v is None else f"{v:,.0f}".replace(",", ".")


def pct(v):
    return "–" if v is None else f"{v:.1f} %".replace(".", ",")


def pesos_corto(v):
    if v is None:
        return "sin dato"
    for lim, suf in ((1e12, "billones"), (1e9, "mil millones"), (1e6, "millones")):
        if abs(v) >= lim:
            return f"${v / lim:,.1f} {suf}".replace(",", "#").replace(".", ",").replace("#", ".")
    return "$" + miles(v)


def titulo(s):
    if not s or not s.isupper():
        return s
    pal = s.lower().split()
    return " ".join(p if (i and p in MINUSCULAS) else p.capitalize() for i, p in enumerate(pal))


def md_a_html(md):
    """Conversor mínimo para docs/reglas_limpieza.md (títulos, listas, negritas, código)."""
    out, lista = [], None

    def inline(t):
        t = html.escape(t)
        t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
        return re.sub(r"`(.+?)`", r"<code>\1</code>", t)

    def cerrar():
        nonlocal lista
        if lista:
            out.append(f"</{lista}>")
            lista = None
    for linea in md.splitlines():
        s = linea.strip()
        if s.startswith("# "):
            cerrar()  # el título principal ya está en la página
        elif s.startswith("## "):
            cerrar(); out.append(f"<h3>{inline(s[3:])}</h3>")
        elif re.match(r"^- ", s) or re.match(r"^\d+\. ", s):
            tipo = "ul" if s.startswith("- ") else "ol"
            if lista != tipo:
                cerrar(); out.append(f"<{tipo}>"); lista = tipo
            item = re.sub(r"^(- |\d+\. )", "", s)
            regla = re.match(r"\*\*(R\d+[a-z]?)\.", item)  # ancla por regla: metodologia.html#R4e
            out.append(f'<li id="{regla.group(1)}">' if regla else "<li>")
            out[-1] += f"{inline(item)}</li>"
        elif s:
            cerrar(); out.append(f"<p>{inline(s)}</p>")
    cerrar()
    return "\n".join(out)


def tam(ruta):
    b = ruta.stat().st_size
    return f"{b / 1e6:.1f} MB".replace(".", ",") if b > 1e6 else f"{b / 1e3:.0f} kB"


def senales_proyecto(p):
    s = []
    if p["senal_sin_contratos"]:
        s.append("sin contratos en SECOP II")
    if p["senal_contratado_mayor"]:
        s.append("contratado > valor")
    if p["n_fin_antes_inicio"]:
        s.append(f"{p['n_fin_antes_inicio']} fin antes de inicio")
    if p["n_vencidos_sin_cierre"]:
        s.append(f"{p['n_vencidos_sin_cierre']} vencido(s) sin cierre")
    return s


NOTICE = re.compile(r"noticeUID=(CO1\.NTC\.\d+)")


def proyecto_compacto(p, mu):
    """Ficha de proyecto en formato compacto para datos/p/<grupo>.json (lo lee estaticos/proyecto.js)."""
    def contrato(c):
        u = c["url_secop"] or ""
        m = NOTICE.search(u)
        return {"id": c["id_contrato"], "en": c["entidad"], "ob": (c["objeto"] or "")[:400], "es": c["estado"],
                "ff": c["fecha_firma"], "fi": c["fecha_inicio"], "ff2": c["fecha_fin"], "v": c["valor"],
                "pr": c["proveedor"], "nit": c["nit_proveedor"], "u": m.group(1) if m else (u or None),
                "np": c["n_proyectos"], "s1": c["senal_fin_antes_inicio"], "s2": c["senal_vencido_sin_cierre"]}
    return {"b": p["bpin"], "n": p["nombre"], "m": mu["cod_mpio"], "mn": titulo(mu["nombre"]), "s": p["sector"],
            "e": p["estado_dnp"], "se": p["subestado_dnp"], "h": p["horizonte"], "v": p["valor_total"],
            "fv": p["fuente_valor"], "va": p["marca_valor_atipico"], "vp": p["valor_pagado_dnp"],
            "nc": p["n_contratos"], "vc": p["valor_contratado"], "sg": p["senales"],
            "c": [contrato(c) for c in p["contratos"]]}


def soql(where, select=None):
    """Enlace a la API de datos.gov.co (DNP proyectos) con un filtro SoQL; lista hasta 5.000 filas."""
    q = {"$select": select} if select else {"$limit": "5000"}
    q["$where"] = where
    return f"{C.API}/cf9k-55fw.json?" + urllib.parse.urlencode(q, quote_via=urllib.parse.quote)


R4E = "bpin like '____00415%'"  # misma condición que R4e en sql/limpieza.sql (BPIN de la API sin ceros a la izquierda)


def enlaces_conteo(cod_mpio):
    """Enlaces al conteo de datos.gov.co por entidad responsable y a los proyectos que R4e mueve."""
    if cod_mpio == "15000":
        entidad = "codigoentidadresponsable='15'"
        r4e = f"starts_with(codigoentidadresponsable,'15') AND codigoentidadresponsable!='15' AND {R4E}"
    else:
        entidad = f"codigoentidadresponsable='{cod_mpio}'"
        r4e = f"{entidad} AND {R4E}"
    return {"conteo": soql(entidad, "count(*)"), "lista": soql(entidad), "r4e": soql(r4e)}


def grupo(bpin):
    # 997 archivos pequeños repartidos por residuo (los BPIN son consecutivos y terminan mucho en 0001)
    return f"{int(bpin) % 997:03d}"


def construir():
    resumen = json.loads((C.PUBLICABLE / "resumen.json").read_text(encoding="utf-8"))
    corte = resumen["corte"]
    d = dt.date.fromisoformat(corte)
    corte_txt = f"{d.day} de {MESES[d.month - 1]} de {d.year}"

    env = Environment(loader=FileSystemLoader(C.PLANTILLAS), autoescape=select_autoescape(["html"]),
                      trim_blocks=True, lstrip_blocks=True)
    env.filters.update(miles=miles, pct=pct, pesos_corto=pesos_corto, titulo=titulo)
    base = dict(corte=corte, corte_txt=corte_txt, fuentes=resumen["fuentes"], m=resumen["metricas"])

    tmp = C.RAIZ / "site.tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    (tmp / "municipio").mkdir(parents=True)
    (tmp / "datos").mkdir()
    shutil.copytree(C.PLANTILLAS / "estaticos", tmp / "estaticos")
    (tmp / "datos" / "p").mkdir()
    (tmp / "descargas").mkdir()
    for f in (C.PUBLICABLE / "municipios").glob("*.csv"):
        shutil.copy2(f, tmp / "descargas" / f.name)
    shutil.copy2(C.PUBLICABLE / "municipios.csv", tmp / "descargas" / "municipios.csv")
    total_zip = tmp / "descargas" / "proyectos_y_contratos_boyaca.zip"
    with zipfile.ZipFile(total_zip, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(C.PUBLICABLE / "proyectos_y_contratos_boyaca.csv", "proyectos_y_contratos_boyaca.csv")
    grupos = {}

    municipios = []
    indice = {"corte": corte, "m": [], "p": []}
    for f in sorted((C.PUBLICABLE / "municipios").glob("*.json")):
        doc = json.loads(f.read_text(encoding="utf-8"))
        mu, proyectos = doc["municipio"], doc["proyectos"]
        municipios.append(mu)
        indice["m"].append([mu["cod_mpio"], titulo(mu["nombre"])])
        for p in proyectos:
            p["senales"] = senales_proyecto(p)
            indice["p"].append([p["bpin"], p["nombre"][:110], mu["cod_mpio"]])
            grupos.setdefault(grupo(p["bpin"]), {})[p["bpin"]] = proyecto_compacto(p, mu)
        cod_ent = "15" if mu["cod_mpio"] == "15000" else mu["cod_mpio"]
        estados = sorted({p["estado_dnp"] for p in proyectos if p["estado_dnp"]})
        pagina = env.get_template("municipio.html").render(
            raiz="../", mu=mu, proyectos=proyectos, estados=estados,
            api_proyectos=f"{C.API}/cf9k-55fw.json?codigoentidadresponsable={cod_ent}",
            fuente=enlaces_conteo(mu["cod_mpio"]), **base)
        (tmp / "municipio" / f"{mu['cod_mpio']}.html").write_text(pagina, encoding="utf-8")
    for g, datos in grupos.items():
        (tmp / "datos" / "p" / f"{g}.json").write_text(json.dumps(datos, ensure_ascii=False, separators=(",", ":")),
                                                     encoding="utf-8")
    # Gobernación primero, luego municipios en orden alfabético
    municipios.sort(key=lambda x: (x["cod_mpio"] != "15000", x["nombre"]))
    (tmp / "datos" / "indice.json").write_text(json.dumps(indice, ensure_ascii=False, separators=(",", ":")),
                                                encoding="utf-8")

    reglas = md_a_html((C.RAIZ / "docs" / "reglas_limpieza.md").read_text(encoding="utf-8"))
    paginas = {
        "index.html": dict(municipios=municipios),
        "metodologia.html": dict(reglas_html=reglas),
        "descargas.html": dict(municipios=municipios, tam_total=tam(total_zip)),
        "proyecto.html": {},
    }
    for nombre, ctx in paginas.items():
        (tmp / nombre).write_text(env.get_template(nombre).render(raiz="", **base, **ctx), encoding="utf-8")
    (tmp / ".nojekyll").write_text("", encoding="utf-8")

    # cambio atómico: site/ -> site.old/, site.tmp/ -> site/, y se borra site.old/
    viejo = C.RAIZ / "site.old"
    shutil.rmtree(viejo, ignore_errors=True)
    if C.SITIO.exists():
        C.SITIO.rename(viejo)
    tmp.rename(C.SITIO)
    shutil.rmtree(viejo, ignore_errors=True)
    total = sum(f.stat().st_size for f in C.SITIO.rglob("*") if f.is_file())
    return {"archivos": sum(1 for f in C.SITIO.rglob("*") if f.is_file()), "mb": round(total / 1e6, 1)}


if __name__ == "__main__":
    print(construir())
