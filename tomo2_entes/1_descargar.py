"""Fase 1a · Descarga los Tomos 2 del catálogo (config/fuentes_tomo2.yml) y los anota en logs/manifest.jsonl.

    .venv/bin/python tomo2_entes/1_descargar.py                    # todo el catálogo
    .venv/bin/python tomo2_entes/1_descargar.py --anio 2018 --anio 2027
    .venv/bin/python tomo2_entes/1_descargar.py --forzar           # ignora ETag / Last-Modified

Igual que 1_extraccion/descargar_tomos.py (descarga condicional, versiones inmutables
raw/<anio>/<fase>/tomo2_<sha8>.pdf, aviso si la web republica), pero con la validación propia
del Tomo 2: firma %PDF, tamaño, portada (año, fase, tomo 2) y presencia de las páginas que se extraen.
Código de salida 1 si algún documento se rechaza o no se puede descargar.
"""
import argparse
import sys
import tempfile
from pathlib import Path

import pdfplumber

sys.path.insert(0, str(Path(__file__).resolve().parent))

from t2_comun import RAIZ, RAW, TOMO, ahora, documentos, cargar_fuentes, log_evento, manifest, url_documento  # noqa: E402
from _comun.portada import leer_portada  # noqa: E402
from _comun.red import TIMEOUT, pausar, sesion  # noqa: E402

TAMANO_MINIMO = 1_000_000
TITULO_OBLIGATORIO = "ESTRUCTURA ECONÓMICA DE GASTOS"


def validar_pdf_t2(ruta: Path, anio: int, fase: str) -> tuple[list[str], dict]:
    """(errores, detalle). Sin errores = documento aceptable."""
    errores, detalle = [], {}
    with open(ruta, "rb") as f:
        if not f.read(5).startswith(b"%PDF-"):
            return ["firma: no empieza por %PDF-"], detalle
    detalle["bytes"] = ruta.stat().st_size
    if detalle["bytes"] < TAMANO_MINIMO:
        errores.append(f"tamaño: {detalle['bytes']} bytes < {TAMANO_MINIMO}")
    try:
        with pdfplumber.open(ruta) as pdf:
            detalle["n_paginas"] = len(pdf.pages)
            portada = leer_portada(pdf)
            detalle.update(portada_fase=portada["fase"], portada_anio=portada["anio"],
                           portada_tomo=portada["tomo"], portada_texto=portada["texto"])
            # una página de Estado de Gastos hacia el primer 10 % del documento (tras el índice)
            muestra = range(5, min(len(pdf.pages), 80))
            detalle["hay_estado_gastos"] = any(TITULO_OBLIGATORIO in (pdf.pages[i].extract_text() or "")
                                               for i in muestra)
    except Exception as e:
        return errores + [f"lectura: {type(e).__name__}: {e}"], detalle
    if portada["fase"] != fase:
        errores.append(f"portada: fase {portada['fase']!r} ≠ catálogo {fase!r}")
    if portada["anio"] != anio:
        errores.append(f"portada: año {portada['anio']} ≠ catálogo {anio}")
    if portada["tomo"] != TOMO:
        errores.append(f"portada: tomo {portada['tomo']} ≠ {TOMO}")
    if not detalle["hay_estado_gastos"]:
        errores.append(f"contenido: no aparece «{TITULO_OBLIGATORIO}» en las primeras 80 páginas")
    return errores, detalle


def descargar(doc: dict, url: str, s, forzar: bool) -> str:
    anio, fase = doc["anio"], doc["fase"]
    previo = manifest.vigente(anio, fase, TOMO)
    cabeceras = {}
    if previo and not forzar:
        if previo.get("etag"):
            cabeceras["If-None-Match"] = previo["etag"]
        if previo.get("last_modified"):
            cabeceras["If-Modified-Since"] = previo["last_modified"]
    base = {"anio": anio, "fase": fase, "tomo": TOMO, "url": url, "descargado_en": ahora()}

    pausar()
    try:
        r = s.get(url, headers=cabeceras, timeout=TIMEOUT, stream=True)
    except Exception as e:
        manifest.anotar({**base, "evento": "error_red", "motivo": f"{type(e).__name__}: {e}"})
        return "error"
    if r.status_code == 304:
        log_evento("descarga_t2", **base, evento="sin_cambios_304")
        return "sin_cambios"
    tipo = r.headers.get("Content-Type", "")
    if r.status_code != 200 or "pdf" not in tipo.lower():
        manifest.anotar({**base, "evento": "rechazado", "http_status": r.status_code,
                         "motivo": f"HTTP {r.status_code}, Content-Type {tipo!r}"})
        return "rechazado"

    destino_dir = RAW / str(anio) / fase
    destino_dir.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.NamedTemporaryFile(dir=destino_dir, suffix=".part", delete=False) as tmp:
            for bloque in r.iter_content(1 << 16):
                tmp.write(bloque)
    except Exception as e:  # corte a mitad de la transferencia
        Path(tmp.name).unlink(missing_ok=True)
        manifest.anotar({**base, "evento": "error_red", "motivo": f"{type(e).__name__}: {e}"})
        return "error"
    tmp_path = Path(tmp.name)
    sha = manifest.sha256_fichero(tmp_path)
    registro = {**base, "http_status": 200, "etag": r.headers.get("ETag"),
                "last_modified": r.headers.get("Last-Modified"), "sha256": sha,
                "coincide_catalogo": (sha == doc.get("sha256")) if doc.get("sha256") else None}

    if previo and previo["sha256"] == sha:
        tmp_path.unlink()
        log_evento("descarga_t2", **base, evento="sin_cambios_sha")
        return "sin_cambios"

    errores, detalle = validar_pdf_t2(tmp_path, anio, fase)
    if errores:
        tmp_path.unlink()
        manifest.anotar({**registro, **detalle, "evento": "rechazado", "motivo": errores})
        print(f"   rechazado: {errores}")
        return "rechazado"

    final = destino_dir / f"tomo{TOMO}_{sha[:8]}.pdf"
    tmp_path.replace(final)
    evento = "republicado" if previo else "nuevo"
    manifest.anotar({**registro, **detalle, "evento": evento, "fichero": str(final.relative_to(RAIZ))})
    return evento


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--anio", type=int, action="append")
    ap.add_argument("--fase", choices=["proyecto", "ley"])
    ap.add_argument("--forzar", action="store_true")
    args = ap.parse_args()

    fuentes = cargar_fuentes()
    docs = documentos(args.anio, args.fase)
    if not docs:
        print("Ningún documento del catálogo coincide con el filtro.")
        return 1
    s = sesion()
    resumen: dict[str, list[str]] = {}
    for d in docs:
        res = "error"
        for _ in range(3):  # el túnel de salida corta conexiones de vez en cuando
            res = descargar(d, url_documento(d, fuentes), s, args.forzar)
            if res != "error":
                break
        resumen.setdefault(res, []).append(f"{d['anio']}_{d['fase']}")
        print(f"{d['anio']} {d['fase']:9s} {res}")
    for res, lista in resumen.items():
        print(f"  {res}: {len(lista)}")
    for d in docs:
        v = manifest.vigente(d["anio"], d["fase"], TOMO)
        if v and d.get("sha256") and v["sha256"] != d["sha256"]:
            print(f"AVISO: {d['anio']} {d['fase']}: la versión vigente ({v['sha256'][:8]}) "
                  f"no es la del catálogo ({d['sha256'][:8]}).")
    log_evento("descargar_tomo2", resumen={k: len(v) for k, v in resumen.items()})
    return 1 if {"rechazado", "error"} & set(resumen) else 0


if __name__ == "__main__":
    sys.exit(main())
