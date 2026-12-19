"""Pipeline completo:  python -m mvp            (descarga + limpieza + publicable + sitio)
                    python -m mvp --corte AAAA-MM-DD   (reprocesa un corte ya descargado, sin descargar)

Sale con código 2 si el corte no pasa el control de completitud: en ese caso no se toca
data/publicable/ ni site/, y el sitio anterior queda publicado.
"""
import argparse
import json
import sys

from . import config as C
from .descargar import CompletitudError, descargar
from .procesar import procesar
from .sitio import construir


def main():
    ap = argparse.ArgumentParser(description="¿En qué terminaron los proyectos de mi municipio? (Boyacá)")
    ap.add_argument("--corte", help="usar un corte ya descargado en data/original/<corte> (no descarga)")
    a = ap.parse_args()
    try:
        corte = a.corte or descargar()
    except CompletitudError as e:
        print(f"ERROR de completitud: {e}", file=sys.stderr)
        return 2
    manifest = json.loads((C.ORIGINAL / corte / "manifest.json").read_text(encoding="utf-8"))
    if not manifest.get("completitud_ok"):
        print(f"ERROR: el corte {corte} no pasó el control de completitud; no se publica.", file=sys.stderr)
        return 2
    resumen = procesar(corte)
    sitio = construir()
    print(json.dumps({"corte": corte, "metricas": resumen["metricas"], "sitio": sitio},
                     ensure_ascii=False, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
