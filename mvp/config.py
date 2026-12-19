"""Configuración única del pipeline: fuentes, filtros y umbrales."""
import pathlib

RAIZ = pathlib.Path(__file__).resolve().parent.parent
DATOS = RAIZ / "data"
ORIGINAL = DATOS / "original"
LIMPIA = DATOS / "limpia"
PUBLICABLE = DATOS / "publicable"
SQL = RAIZ / "sql"
PLANTILLAS = RAIZ / "plantillas"
SITIO = RAIZ / "site"

API = "https://www.datos.gov.co/resource"
PORTAL = "https://www.datos.gov.co/d"
PAUSA_S = 1.0           # pausa entre llamadas a la API (sin evadir límites)
PAGINA = 20000          # filas por página en descargas paginadas
LOTE_BPIN = 200         # BPIN por consulta al buscar procesos en d9na-abhe
TOLERANCIA = 0.005      # 0,5 %: diferencia admitida entre filas descargadas y count(*) de la API

DEPARTAMENTO = "Boyacá"
COD_DPTO = "15"

# Fuentes (máximo 3 + DIVIPOLA como referencia)
FUENTES = {
    "divipola": {
        "id": "gdxc-w37w",
        "titulo": "DIVIPOLA – códigos de municipios (DANE)",
        "select": "cod_dpto,dpto,cod_mpio,nom_mpio,tipo_municipio",
        "where": "cod_dpto='15'",
    },
    "proyectos": {
        "id": "cf9k-55fw",
        "titulo": "DNP – proyectos de inversión (MapaInversiones)",
        "select": ("bpin,nombreproyecto,estadoproyecto,subestadoproyecto,horizonte,sector,entidadresponsable,"
                   "codigoentidadresponsable,tipoproyecto,valortotalproyecto,valorvigenteproyecto,"
                   "valorobligacionproyecto,valorpagoproyecto"),
        # entidad responsable (ejecutora) con código DANE que empieza por 15: Gobernación (15) y municipios (15xxx)
        "where": "starts_with(codigoentidadresponsable,'15')",
    },
    "contratos": {
        "id": "jbjy-vk9h",
        "titulo": "SECOP II – contratos electrónicos",
        "select": ("id_contrato,proceso_de_compra,referencia_del_contrato,nombre_entidad,nit_entidad,departamento,ciudad,"
                   "estado_contrato,tipo_de_contrato,modalidad_de_contratacion,objeto_del_contrato,fecha_de_firma,"
                   "fecha_de_inicio_del_contrato,fecha_de_fin_del_contrato,tipodocproveedor,documento_proveedor,"
                   "proveedor_adjudicado,valor_del_contrato,valor_pagado,urlproceso"),
        "where": "departamento='Boyacá'",
    },
    "bpin_procesos": {
        "id": "d9na-abhe",
        "titulo": "SECOP II – BPIN por proceso",
        "select": "codigo_bpin,anno_bpin,id_proceso,id_contracto,id_portafolio,validacion_bpin",
        # se consulta por lotes: codigo_bpin in (BPIN de los proyectos de Boyacá descargados)
        "where": "codigo_bpin in (<lote de BPIN de proyectos de Boyacá>)",
    },
}


def url_portal(clave):
    return f"{PORTAL}/{FUENTES[clave]['id']}"


def url_api(clave):
    return f"{API}/{FUENTES[clave]['id']}.json"
