"""Piezas comunes del módulo Tomo 2: rutas, catálogo y lectura de páginas.

Reutiliza `1_extraccion/_comun` (manifest, red, rutas, números es-ES) para que el Tomo 2 viva
en el mismo registro de descargas (logs/manifest.jsonl) que el Tomo 3.
"""
import sys
from pathlib import Path

import yaml

MODULO = Path(__file__).resolve().parent
RAIZ = MODULO.parent
sys.path.insert(0, str(RAIZ / "1_extraccion"))

from _comun import manifest  # noqa: E402,F401
from _comun.numeros_es import a_numero  # noqa: E402,F401
from _comun.rutas import CONFIG, LOGS, RAW, ahora, doc_id, log_evento  # noqa: E402,F401

TOMO = 2
STAGING = RAIZ / "1_extraccion" / "staging" / "stg_tomo2"
VERSION_EXTRACTOR = "t2-1.0.0"


def cargar_fuentes() -> dict:
    with open(CONFIG / "fuentes_tomo2.yml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def url_documento(doc: dict, fuentes: dict) -> str:
    return doc.get("url") or fuentes["base_url"] + doc["ruta"]


def documentos(anios: list[int] | None = None, fase: str | None = None) -> list[dict]:
    """Entradas del catálogo filtradas por año y fase."""
    return [d for d in cargar_fuentes()["documentos"]
            if (not anios or d["anio"] in anios) and (fase is None or d["fase"] == fase)]
