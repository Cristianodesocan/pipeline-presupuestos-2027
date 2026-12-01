"""Fase 1b · Extrae del Tomo 2 el Resumen de gastos, el Estado de Gastos y los anexos de transferencias.

    .venv/bin/python tomo2_entes/2_extraer.py                         # todos los Tomos 2 vigentes del manifest
    .venv/bin/python tomo2_entes/2_extraer.py --anio 2018 --anio 2027
    .venv/bin/python tomo2_entes/2_extraer.py --pdf ruta.pdf --anio 2027 --fase proyecto   # un PDF suelto
    .venv/bin/python tomo2_entes/2_extraer.py --forzar                # ignora la caché por documento

Escribe, por documento, 1_extraccion/staging/stg_tomo2/<doc_id>_<tabla>.parquet con
tabla ∈ {resumen, estado_gastos, transf_corr, transf_cap, totales} y un informe
logs/extraccion_tomo2.json (páginas por tipo, filas, avisos). No valida cuadres: eso es 3_validar.py.

Caché por documento: si su staging ya existe y se extrajo con el mismo código (huella de 2_extraer.py y
t2_parseo.py), el documento se omite. --forzar la ignora. Así el maestro no repite los ≈ 45 s por PDF.
"""
import hashlib
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

import pandas as pd
import pdfplumber

sys.path.insert(0, str(Path(__file__).resolve().parent))

from t2_comun import LOGS, RAIZ, STAGING, TOMO, VERSION_EXTRACTOR, ahora, doc_id, documentos, log_evento, manifest  # noqa: E402
from t2_parseo import (leer_cabecera, limites_anexo, lineas, parsear_anexo, parsear_estado_gastos,  # noqa: E402
                       parsear_resumen)

CLAVE = ["anio", "fase", "ente", "seccion", "seccion_den", "servicio", "servicio_den", "programa", "programa_den"]
TABLAS = ("resumen", "estado_gastos", "transf_corr", "transf_cap", "totales")


def huella_codigo() -> str:
    """Huella del código que extrae: si cambia el parser, hay que volver a extraer."""
    h = hashlib.sha256(VERSION_EXTRACTOR.encode())
    for f in ("2_extraer.py", "t2_parseo.py"):
        h.update((Path(__file__).resolve().parent / f).read_bytes())
    return h.hexdigest()[:16]


def en_cache(did: str, informes: dict, huella: str) -> bool:
    return (informes.get(did, {}).get("huella_codigo") == huella
            and all((STAGING / f"{did}_{t}.parquet").exists() for t in TABLAS))


def reglas_verticales(pagina) -> list[float]:
    return sorted({round(e["x0"], 1) for e in pagina.edges
                   if e["orientation"] == "v" and e["bottom"] - e["top"] > 8})


def extraer_pdf(ruta: Path, anio: int, fase: str) -> tuple[dict[str, pd.DataFrame], dict]:
    tablas: dict[str, list[dict]] = {k: [] for k in ("resumen", "estado_gastos", "transf_corr", "transf_cap", "totales")}
    informe = {"paginas": Counter(), "avisos": []}
    abierto: dict[tuple, dict | None] = {}          # proyecto abierto por (tipo, servicio, programa)
    with pdfplumber.open(ruta) as pdf:
        for n, pagina in enumerate(pdf.pages, start=1):
            palabras = pagina.extract_words(extra_attrs=["fontname"])
            if not palabras:
                continue
            ls = lineas(palabras)
            cab = leer_cabecera(ls)
            if cab.tipo is None:
                continue
            informe["paginas"][cab.tipo] += 1
            y_pie = pagina.height - 32
            base = {"anio": anio, "fase": fase, "ente": cab.ente, "seccion": cab.seccion,
                    "seccion_den": cab.seccion_den, "servicio": cab.servicio, "servicio_den": cab.servicio_den,
                    "programa": cab.programa, "programa_den": cab.programa_den, "pagina": n}
            try:
                if cab.tipo == "resumen":
                    filas, totales, avisos = parsear_resumen(ls, cab, y_pie)
                    base.update(programa=None, programa_den=None)
                elif cab.tipo == "estado_gastos":
                    filas, totales, avisos = parsear_estado_gastos(ls, cab, y_pie)
                else:
                    cab_tabla = [l for l in ls if cab.y_tabla - 1 <= l[0]["top"] <= cab.y_tabla + 14]
                    lim = limites_anexo(cab_tabla, reglas_verticales(pagina), cab.tipo)
                    clave = (cab.tipo, cab.ente, cab.servicio, cab.programa)
                    filas, totales, avisos, abierto[clave] = parsear_anexo(ls, cab, lim, y_pie, abierto.get(clave))
            except Exception as e:
                informe["avisos"].append({"pagina": n, "tipo": cab.tipo, "aviso": f"ERROR {type(e).__name__}: {e}"})
                continue
            for i, f in enumerate(filas):
                f.pop("top", None)
                tablas[cab.tipo].append({**base, "orden": i, **f})
            for t in totales:
                tablas["totales"].append({**base, "tabla": cab.tipo, **t})
            informe["avisos"] += [{"pagina": n, "tipo": cab.tipo, "aviso": a} for a in avisos]
    dfs = {k: pd.DataFrame(v) for k, v in tablas.items()}
    informe["paginas"] = dict(informe["paginas"])
    informe["filas"] = {k: len(v) for k, v in dfs.items()}
    return dfs, informe


def guardar(dfs: dict[str, pd.DataFrame], did: str, sha: str) -> None:
    STAGING.mkdir(parents=True, exist_ok=True)
    for tabla, df in dfs.items():
        df = df.assign(doc_id=did, sha256=sha, version_extractor=VERSION_EXTRACTOR)
        df.to_parquet(STAGING / f"{did}_{tabla}.parquet", index=False)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--anio", type=int, action="append")
    ap.add_argument("--fase", choices=["proyecto", "ley"])
    ap.add_argument("--pdf", type=Path, help="PDF suelto (requiere un único --anio y --fase)")
    ap.add_argument("--forzar", action="store_true", help="vuelve a extraer aunque el staging esté al día")
    args = ap.parse_args()

    trabajos = []
    if args.pdf:
        if not (args.anio and len(args.anio) == 1 and args.fase):
            ap.error("--pdf requiere un único --anio y --fase")
        trabajos.append((args.pdf, args.anio[0], args.fase, manifest.sha256_fichero(args.pdf)))
    else:
        for d in documentos(args.anio, args.fase):
            v = manifest.vigente(d["anio"], d["fase"], TOMO)
            if not v:
                print(f"{d['anio']} {d['fase']}: sin PDF descargado (ejecuta 1_descargar.py)")
                continue
            trabajos.append((RAIZ / v["fichero"], d["anio"], d["fase"], v["sha256"]))

    ruta_inf = LOGS / "extraccion_tomo2.json"
    informes = json.loads(ruta_inf.read_text()) if ruta_inf.exists() else {}
    huella = huella_codigo()
    omitidos = 0
    for ruta, anio, fase, sha in trabajos:
        did = doc_id(anio, fase, TOMO, sha)
        if not args.forzar and en_cache(did, informes, huella):
            omitidos += 1
            continue
        dfs, inf = extraer_pdf(ruta, anio, fase)
        guardar(dfs, did, sha)
        informes[did] = {"extraido_en": ahora(), "huella_codigo": huella, **inf}
        errores = sum(a["aviso"].startswith("ERROR") for a in inf["avisos"])
        print(f"{did}: páginas {inf['paginas']} · filas {inf['filas']} · avisos {len(inf['avisos'])} (errores {errores})")
    if omitidos:
        print(f"{omitidos} documentos sin cambios (staging al día; --forzar para repetirlos)")
    LOGS.mkdir(parents=True, exist_ok=True)
    ruta_inf.write_text(json.dumps(informes, ensure_ascii=False, indent=1))
    log_evento("extraer_tomo2", documentos=len(trabajos), omitidos=omitidos)
    errores = sum(a["aviso"].startswith("ERROR") for d in informes.values() for a in d.get("avisos", []))
    if errores:
        print(f"ERROR: {errores} páginas no se pudieron leer (ver logs/extraccion_tomo2.json)")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
