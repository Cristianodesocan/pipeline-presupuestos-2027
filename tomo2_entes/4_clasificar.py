"""Fase 3 · Clasifica cada subconcepto de los anexos de transferencias por tipo de entidad receptora y naturaleza.

    .venv/bin/python tomo2_entes/4_clasificar.py

Entrada: staging de transf_corr (cap. 4) y transf_cap (cap. 7), enlazado con id_estable (t2_entes.enlazar).
Reglas: config/clasificacion_subconceptos.yml (concepto → tipo; naturaleza por año, descripción y último dígito).

Salidas:
- 1_extraccion/staging/stg_tomo2/clasificado_transferencias.parquet   (todas las filas, clasificadas)
- tomo2_entes/revision_clasificacion.md                                (para la revisión humana)
- logs/clasificacion_tomo2.json

Bloquea (código de salida 1) si hay un concepto sin tipo, una naturaleza sin resolver, un subconcepto
que no es del capítulo de su anexo o filas sin id_estable.
Avisa si un proyecto que también está en los Tomos 7 y 8 (viz_transferencias_proyectos.csv) tiene otro tipo.
"""
import json
import sys
from pathlib import Path

import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

from t2_comun import CONFIG, LOGS, MODULO, STAGING, VIZ_DATA, ahora, cargar_staging, log_evento  # noqa: E402
from t2_entes import enlazar  # noqa: E402

SALIDA = STAGING / "clasificado_transferencias.parquet"
REVISION = MODULO / "revision_clasificacion.md"


def cargar_reglas() -> dict:
    with open(CONFIG / "clasificacion_subconceptos.yml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def naturaleza(anio: int, subconcepto: str, descripcion: str, reglas: dict) -> str | None:
    n = reglas["naturaleza"]
    if anio < n["desde"]:
        return n["antes"]
    for prefijo, valor in n["por_descripcion"].items():
        if (descripcion or "").strip().startswith(prefijo):
            return valor
    return n["por_ultimo_digito"].get(subconcepto[-1:])


def clasificar(anexos: pd.DataFrame, reglas: dict) -> pd.DataFrame:
    """Añade concepto, tipo_entidad_id, tipo_entidad, sector, sector_orden y naturaleza."""
    tipos = reglas["tipos"]
    out = anexos.assign(concepto=anexos.subconcepto.str[:3])
    out["tipo_entidad_id"] = out.concepto.map(reglas["conceptos"])
    for campo in ("tipo", "sector", "sector_orden"):
        out[{"tipo": "tipo_entidad"}.get(campo, campo)] = out.tipo_entidad_id.map(
            lambda t: tipos.get(t, {}).get(campo) if isinstance(t, str) else None)
    out["naturaleza"] = [naturaleza(a, s, d, reglas)
                         for a, s, d in zip(out.anio, out.subconcepto, out.subconcepto_den)]
    return out


def problemas_bloqueantes(c: pd.DataFrame, reglas: dict) -> list[str]:
    p = []
    sin_tipo = c[c.tipo_entidad_id.isna()].groupby(["concepto", "subconcepto_den"]).importe.sum()
    for (conc, den), imp in sin_tipo.items():
        p.append(f"concepto {conc} sin tipo ({den!r}, {imp:,.0f} €): añádelo a conceptos en el YAML")
    desconocidos = set(c.tipo_entidad_id.dropna()) - set(reglas["tipos"])
    p += [f"tipo {t} usado en conceptos pero no definido en tipos" for t in sorted(desconocidos)]
    for _, f in c[c.naturaleza.isna()].drop_duplicates(["anio", "subconcepto"]).iterrows():
        p.append(f"{f.anio} subconcepto {f.subconcepto} ({f.subconcepto_den!r}): naturaleza sin resolver")
    mal_cap = c[c.subconcepto.str[0] != c.capitulo.astype(str)]
    p += [f"{f.anio} subconcepto {f.subconcepto} en el anexo del cap. {f.capitulo}"
          for _, f in mal_cap.drop_duplicates(["anio", "subconcepto", "capitulo"]).iterrows()]
    for _, f in c[c.id_estable.isna()].drop_duplicates(["anio", "ente"]).iterrows():
        p.append(f"{f.anio} {f.ente}: sin id_estable")
    return p


def _clave_nombre(s: str) -> str:
    """Denominación normalizada para cruzar proyectos entre órganos gestores (cada uno numera los suyos)."""
    import re
    import unicodedata
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).upper()
    return re.sub(r"[^A-Z0-9]+", " ", s).strip()


def cruce_tomos_7_8(c: pd.DataFrame) -> pd.DataFrame:
    """Proyectos con la misma denominación en los Tomos 7 y 8: ¿mismo tipo de entidad?

    Los códigos de proyecto no se comparten (cada órgano gestor numera los suyos), así que se cruza por
    la denominación normalizada (mayúsculas, sin tildes ni signos)."""
    ruta = VIZ_DATA / "viz_transferencias_proyectos.csv"
    if not ruta.exists():
        return pd.DataFrame()
    p = pd.read_csv(ruta, dtype={"proyecto_cod": str, "seccion": str})
    p["clave"] = p.proyecto_den.map(_clave_nombre)
    ref = p.groupby("clave").tipo_entidad_id.agg(lambda s: ",".join(sorted(set(s))))
    nuestro = (c.assign(clave=c.proyecto_den.map(_clave_nombre))
               .groupby("clave").agg(proyecto_den=("proyecto_den", "first"),
                                     entes=("codigo_ente", lambda s: ",".join(sorted(set(s.dropna())))),
                                     tipo_entidad_id=("tipo_entidad_id", lambda s: ",".join(sorted(set(s)))),
                                     importe=("importe", "sum")).reset_index())
    nuestro["tomos_7_8"] = nuestro.clave.map(ref)
    comunes = nuestro[nuestro.tomos_7_8.notna()].drop(columns="clave")
    return comunes.assign(coincide=comunes.tipo_entidad_id == comunes.tomos_7_8)


def serie(c: pd.DataFrame) -> pd.DataFrame:
    """Una versión por año, como la web: la ley y, en 2027, el proyecto."""
    ultima = c.groupby("anio").fase.agg(lambda s: "ley" if "ley" in set(s) else "proyecto")
    return c[c.fase == c.anio.map(ultima)]


# ---------------------------------------------------------------- informe de revisión
def _md(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    filas = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    filas += ["| " + " | ".join("" if pd.isna(v) else str(v) for v in r) + " |" for r in df.itertuples(index=False)]
    return "\n".join(filas)


def meur(x: float) -> str:
    return f"{x / 1e6:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def informe(c: pd.DataFrame, reglas: dict, cruce: pd.DataFrame, problemas: list[str]) -> str:
    s = serie(c)
    anios = f"{s.anio.min()}-{s.anio.max()}"
    tot = s.importe.sum()
    l = [f"# Revisión de la clasificación de subconceptos (Tomo 2, {anios})", "",
         f"Generado por `tomo2_entes/4_clasificar.py` el {ahora()[:10]}. Reglas: `config/clasificacion_subconceptos.yml`.",
         f"Importes de la serie que usa la web (ley; 2027 proyecto): **{meur(tot)} M€** en "
         f"{s.proyecto_cod.nunique()} proyectos.", ""]
    if problemas:
        l += ["## ⚠ Problemas bloqueantes", ""] + [f"- {p}" for p in problemas] + [""]

    l += ["## 1. Concepto → tipo de entidad", "",
          "Todos los subconceptos de un concepto van al mismo tipo. **Revisa sobre todo la columna «Tipo».**", ""]
    g = s.groupby(["capitulo", "concepto", "tipo_entidad_id", "tipo_entidad"]).agg(
        subconceptos=("subconcepto", lambda x: ", ".join(sorted(set(x)))),
        proyectos=("proyecto_cod", "nunique"), importe=("importe", "sum")).reset_index()
    g["% del total"] = (100 * g.importe / tot).round(2)
    g["importe"] = g.importe.map(meur)
    l += [_md(g.rename(columns={"capitulo": "Cap.", "concepto": "Concepto", "tipo_entidad_id": "Tipo",
                                "tipo_entidad": "Tipo de entidad", "importe": "M€"})), ""]

    l += ["## 2. Subconceptos y naturaleza", "",
          f"Hasta {reglas['naturaleza']['desde'] - 1}, «{reglas['naturaleza']['antes']}»: la clasificación económica "
          "no separa subvención y transferencia. Desde 2019 se toma de la descripción y, si no basta, del último dígito.", ""]
    g = s.groupby(["subconcepto", "naturaleza"]).agg(
        descripcion=("subconcepto_den", lambda x: " / ".join(sorted(set(x)))),
        anios=("anio", lambda x: f"{x.min()}-{x.max()}"), proyectos=("proyecto_cod", "nunique"),
        importe=("importe", "sum")).reset_index()
    g["importe"] = g.importe.map(meur)
    l += [_md(g.rename(columns={"subconcepto": "Subconcepto", "naturaleza": "Naturaleza", "descripcion": "Descripción",
                                "anios": "Años", "proyectos": "Proyectos", "importe": "M€"})), ""]

    l += ["## 3. Casos que conviene mirar", ""]
    acac = s[s.tipo_entidad_id == "ACAC"]
    if not acac.empty:
        l += ["### 3.1 Concepto 410 → tipo nuevo «ACAC · Administración de la CAC»", "",
              "Los Tomos 7 y 8 no tienen este tipo, porque la CAC no se transfiere a sí misma. Son devoluciones o "
              "aportaciones del ente a la Administración de la CAC. Alternativa: agruparlo con «Otras entidades públicas de la CAC».", ""]
        a = acac.groupby(["anio", "codigo_ente", "programa", "proyecto_cod", "proyecto_den"]).importe.sum().reset_index()
        l += [_md(a), ""]
    fund = s[s.concepto.isin(["482"])]
    if not fund.empty:
        l += ["### 3.2 Concepto 482 «A fundaciones» → FUND (no públicas de la CAC)", "",
              "Las fundaciones públicas de la CAC tienen su propio concepto (448/748 → FPCAC). Comprueba que ningún "
              "beneficiario de esta lista sea una fundación pública canaria (Funcatra, Fundación Canaria de Juventud IDEO, "
              "Academia Canaria de la Lengua, Instituto de Investigación Sanitaria…).", ""]
        f = fund.groupby(["proyecto_den"]).agg(anios=("anio", lambda x: f"{x.min()}-{x.max()}"),
                                               entes=("codigo_ente", lambda x: ", ".join(sorted(set(x)))),
                                               importe=("importe", "sum")).reset_index().sort_values("importe", ascending=False)
        f["importe"] = f.importe.map(meur)
        l += [_md(f.rename(columns={"proyecto_den": "Proyecto", "importe": "M€"})), ""]
    l += ["### 3.3 Los 5 proyectos de mayor importe de cada tipo (serie completa)", ""]
    for tid, g in s.groupby("tipo_entidad_id"):
        top = g.groupby(["proyecto_den"]).agg(entes=("codigo_ente", lambda x: ", ".join(sorted(set(x)))),
                                              importe=("importe", "sum")).nlargest(5, "importe").reset_index()
        l += [f"**{tid} · {reglas['tipos'][tid]['tipo']}**: " + "; ".join(
            f"{r.proyecto_den} ({r.entes}, {meur(r.importe)} M€)" for r in top.itertuples()), ""]

    l += ["## 4. Cruce con los Tomos 7 y 8", ""]
    if cruce.empty:
        l += ["No hay `viz_transferencias_proyectos.csv` o no hay proyectos comunes.", ""]
    else:
        l += ["Los códigos de proyecto no se comparten (cada órgano gestor numera los suyos): se cruza por la "
              "denominación normalizada.", "",
              f"{len(cruce)} denominaciones de proyectos de los entes también aparecen en los Tomos 7 y 8: "
              f"**{int(cruce.coincide.sum())} con el mismo tipo** y {int((~cruce.coincide).sum())} con otro.", ""]
        v = cruce.sort_values(["coincide", "importe"], ascending=[True, False]).copy()
        v["importe"] = v.importe.map(meur)
        l += [_md(v[["proyecto_den", "entes", "tipo_entidad_id", "tomos_7_8", "coincide", "importe"]]
                  .rename(columns={"proyecto_den": "Proyecto", "tipo_entidad_id": "Tomo 2",
                                   "tomos_7_8": "Tomos 7 y 8", "importe": "M€ (Tomo 2)"})), ""]

    l += ["## 5. Distribución por ente y tipo (M€, serie completa)", ""]
    d = s.pivot_table(index="codigo_ente", columns="tipo_entidad_id", values="importe", aggfunc="sum", fill_value=0)
    orden = sorted(d.columns, key=lambda t: (reglas["tipos"][t]["sector_orden"], t))
    d = d[orden]
    d["Total"] = d.sum(axis=1)
    d = d.sort_values("Total", ascending=False).map(lambda v: meur(v) if v else "")
    l += [_md(d.reset_index().rename(columns={"codigo_ente": "Ente"})), ""]
    ult = s[s.anio == s.anio.max()]
    l += [f"### {s.anio.max()} ({ult.fase.iloc[0]}): % de lo transferido por cada ente, por tipo", ""]
    p = ult.pivot_table(index="codigo_ente", columns="tipo_entidad_id", values="importe", aggfunc="sum", fill_value=0)
    p = (100 * p.div(p.sum(axis=1), axis=0)).round(1)
    p = p[[t for t in orden if t in p]].map(lambda v: f"{v:.1f}" if v else "")
    l += [_md(p.reset_index().rename(columns={"codigo_ente": "Ente"})), ""]
    return "\n".join(l)


def main() -> int:
    reglas = cargar_reglas()
    anexos = pd.concat([cargar_staging("transf_corr").assign(capitulo=4),
                        cargar_staging("transf_cap").assign(capitulo=7)], ignore_index=True)
    c = clasificar(enlazar(anexos), reglas)
    problemas = problemas_bloqueantes(c, reglas)
    cruce = cruce_tomos_7_8(c)
    REVISION.write_text(informe(c, reglas, cruce, problemas), encoding="utf-8")
    if not problemas:
        c.to_parquet(SALIDA, index=False)

    s = serie(c)
    resumen = s.groupby(["tipo_entidad_id"]).importe.sum().sort_values(ascending=False)
    print(f"Filas clasificadas: {len(c)} ({c.anio.min()}-{c.anio.max()}, {c.doc_id.nunique()} documentos)")
    print("Serie (ley; 2027 proyecto), M€ por tipo:")
    for t, v in resumen.items():
        print(f"  {t:8s} {v / 1e6:12,.2f}")
    print(s.groupby(["anio", "naturaleza"]).size().unstack(fill_value=0).to_string())
    if not cruce.empty:
        print(f"Cruce con Tomos 7 y 8: {int(cruce.coincide.sum())}/{len(cruce)} proyectos con el mismo tipo")
    print(f"Revisión: {REVISION.relative_to(MODULO.parent)}")
    LOGS.mkdir(parents=True, exist_ok=True)
    (LOGS / "clasificacion_tomo2.json").write_text(json.dumps({
        "clasificado_en": ahora(), "filas": len(c), "problemas": problemas,
        "cruce": {"comunes": len(cruce), "coinciden": int(cruce.coincide.sum()) if not cruce.empty else 0},
    }, ensure_ascii=False, indent=1))
    log_evento("clasificar_tomo2", problemas=len(problemas))
    if problemas:
        print("\nBLOQUEADO:")
        for p in problemas:
            print("  -", p)
        return 1
    print("\nRESULTADO: OK (todo clasificado)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
