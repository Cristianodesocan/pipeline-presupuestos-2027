"""Enlace de los entes del Tomo 2 con su código (SCS, ICV, PC01…) y su id_estable (config/entes_tomo2.yml).

El id_estable de cada año sale de 5_visualizacion/data/viz_treemap.csv (dimension = ente), cuya etiqueta
termina en «(CÓDIGO)». Así el enlace usa exactamente los mismos ids que la web.
"""
import re
import unicodedata

import pandas as pd
import yaml

from t2_comun import CONFIG, VIZ_DATA


def normalizar(nombre: str) -> str:
    """Mayúsculas, sin tildes ni espacios: «Ag.Protección Medio…» == «AG. PROTECCION MEDIO…»."""
    s = unicodedata.normalize("NFKD", nombre or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", "", s).upper()


def cargar_config() -> dict:
    with open(CONFIG / "entes_tomo2.yml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def codigos_por_nombre(cfg: dict | None = None) -> dict[str, str]:
    cfg = cfg or cargar_config()
    out = {}
    for cod, nombres in cfg["entes"].items():
        for n in nombres:
            clave = normalizar(n)
            if clave in out and out[clave] != cod:
                raise ValueError(f"denominación {n!r} asignada a {out[clave]} y {cod}")
            out[clave] = cod
    return out


def ids_estables(treemap: pd.DataFrame | None = None) -> pd.DataFrame:
    """(anio, codigo_ente) → id_estable, etiqueta, tipo_ente (nivel_1), según viz_treemap.csv."""
    t = treemap if treemap is not None else pd.read_csv(VIZ_DATA / "viz_treemap.csv")
    t = t[(t.dimension == "ente") & (t.vista == "individual") & (t.id_estable != "__total__")]
    t = t.assign(codigo_ente=t.etiqueta.str.extract(r"\(([A-Z0-9]+)\)$", expand=False))
    return (t[["anio", "codigo_ente", "id_estable", "etiqueta", "nivel_1"]]
            .drop_duplicates(["anio", "codigo_ente"]).rename(columns={"nivel_1": "tipo_ente"}))


def enlazar(df: pd.DataFrame, ids: pd.DataFrame | None = None, cfg: dict | None = None) -> pd.DataFrame:
    """Añade codigo_ente e id_estable (NaN si el nombre o el año no se encuentran: lo detecta V0)."""
    cfg = cfg or cargar_config()
    mapa = codigos_por_nombre(cfg)
    ids = ids if ids is not None else ids_estables()
    existentes = set(zip(ids.anio, ids.codigo_ente))
    alternativos = cfg.get("codigos_alternativos", {})

    def codigo(anio, nombre):
        cod = mapa.get(normalizar(nombre))
        if cod is not None and (anio, cod) not in existentes:
            cod = next((a for a in alternativos.get(cod, []) if (anio, a) in existentes), cod)
        return cod

    out = df.assign(codigo_ente=[codigo(a, n) for a, n in zip(df.anio, df.ente)])
    return out.merge(ids[["anio", "codigo_ente", "id_estable"]], on=["anio", "codigo_ente"], how="left")
