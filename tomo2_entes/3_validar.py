"""Fase 2 · Valida el staging del Tomo 2 y su enlace con la web (V0-V9).

    .venv/bin/python tomo2_entes/3_validar.py            # tabla documento × comprobación en consola
    .venv/bin/python tomo2_entes/3_validar.py --detalle  # además, las discrepancias

Escribe logs/validacion_tomo2.json. Código de salida 1 si falla alguna comprobación bloqueante.

Cada comprobación es una función pura: recibe DataFrames y devuelve otro con una fila por cosa comparada,
las columnas anio, fase, ok (bool) y las que expliquen la discrepancia. V8 solo da avisos.

| V0 | enlace: cada ente extraído tiene id_estable y el conjunto de entes del año = el de viz_capitulos.csv
| V1 | Estado de Gastos: subconcepto → concepto → artículo → capítulo, y capítulos = «Total Programa»
| V2 | Resumen = Estado de Gastos (ente × programa × capítulo)
| V3 | Anexo de transferencias corrientes = cap. 4 (servicio × programa y subconcepto)
| V4 | Anexo de transferencias de capital (año t) = cap. 7 (servicio × programa y subconcepto)
| V5 | totales impresos (Programa/Servicio/Sección/Ente de los anexos, Ente del resumen) y proyecto = Σ subconceptos
| V6 | cuadre externo con viz_capitulos.csv (ente × programa): bloqueante en cap_4 y cap_7
| V7 | claves únicas y ningún subconcepto sin proyecto
| V8 | avisos: proyectos a 0 en el año t, servicios MRR, altas/bajas/cambios de nombre de entes
| V9 | trasvase del Parlamento: Tomo 2 = transferencia CAC → PARL (sección 08, 912L) y sección 01 hasta 2021
"""
import argparse
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

from t2_comun import LOGS, VIZ_DATA, ahora, cargar_staging, log_evento  # noqa: E402
from t2_entes import cargar_config, enlazar  # noqa: E402

BLOQUE = ["anio", "fase", "ente", "servicio", "programa"]
CAPS = ["cap_1", "cap_2", "cap_3", "cap_4", "cap_6", "cap_7", "cap_8", "cap_9"]
NIVEL_PADRE = {5: 3, 3: 2, 2: 1}          # longitud del código hijo → longitud del padre


def _cmp(izq: pd.Series, der: pd.Series, nombres=("extraido", "referencia")) -> pd.DataFrame:
    """Une dos series con el mismo índice (faltantes = 0) y marca ok si son iguales al euro."""
    d = pd.concat([izq.rename(nombres[0]), der.rename(nombres[1])], axis=1).fillna(0)
    d["dif"] = d[nombres[0]] - d[nombres[1]]
    return d.assign(ok=d.dif.abs() < 0.5).reset_index()


# ---------------------------------------------------------------- V0
def v0_enlace(resumen: pd.DataFrame, capitulos: pd.DataFrame) -> pd.DataFrame:
    """Por (año, fase): sin entes sin id_estable y mismo conjunto de entes que viz_capitulos (si hay referencia)."""
    ref = capitulos[(capitulos.dimension == "ente") & (capitulos.vista == "individual")]
    ref_ids = ref.groupby(["anio", "fase"]).id_estable.agg(set)
    filas = []
    for (anio, fase), g in resumen.groupby(["anio", "fase"]):
        sin_id = sorted(g[g.id_estable.isna()].ente.unique())
        ids = set(g.id_estable.dropna())
        esperado = ref_ids.get((anio, fase))
        faltan = sorted(esperado - ids) if esperado is not None else []
        sobran = sorted(ids - esperado) if esperado is not None else []
        filas.append({"anio": anio, "fase": fase, "entes": len(ids), "sin_id": sin_id, "faltan": faltan,
                      "sobran": sobran, "con_referencia": esperado is not None,
                      "ok": not sin_id and not faltan and not sobran})
    return pd.DataFrame(filas)


# ---------------------------------------------------------------- V1
def v1_jerarquia(eg: pd.DataFrame, totales: pd.DataFrame) -> pd.DataFrame:
    eg = eg.assign(largo=eg.codigo.str.len())
    partes = []
    for hijo, padre in NIVEL_PADRE.items():
        h = eg[eg.largo == hijo].assign(padre=lambda d: d.codigo.str[:padre])
        suma = h.groupby(BLOQUE + ["padre"]).importe.sum()
        p = eg[eg.largo == padre].set_index(BLOQUE + ["codigo"]).importe
        p.index = p.index.set_names(BLOQUE + ["padre"])
        c = _cmp(suma, p, ("suma_hijos", "importe_padre"))
        # padres sin hijos (no deberían existir) aparecen con suma_hijos = 0 y fallan
        partes.append(c.assign(comprobacion=f"nivel {hijo}→{padre}"))
    caps = eg[eg.largo == 1].groupby(BLOQUE).importe.sum()
    tot = totales[(totales.tabla == "estado_gastos") & (totales.nivel_total == "Programa")]
    tot = tot.groupby(BLOQUE).importe.sum()
    partes.append(_cmp(caps, tot, ("suma_hijos", "importe_padre")).assign(comprobacion="capítulos→Total Programa"))
    return pd.concat(partes, ignore_index=True)


# ---------------------------------------------------------------- V2
def capitulos_eg(eg: pd.DataFrame, por: list[str]) -> pd.DataFrame:
    c = eg[eg.codigo.str.len() == 1]
    return c.assign(cap="cap_" + c.codigo).pivot_table(index=por, columns="cap", values="importe",
                                                        aggfunc="sum", fill_value=0)


def v2_resumen(resumen: pd.DataFrame, eg: pd.DataFrame) -> pd.DataFrame:
    por = ["anio", "fase", "ente", "programa"]
    r = resumen.set_index(por)[[c for c in CAPS if c in resumen]].stack()
    e = capitulos_eg(eg, por).reindex(columns=CAPS, fill_value=0).stack()
    r.index = r.index.set_names(por + ["cap"])
    e.index = e.index.set_names(por + ["cap"])
    return _cmp(r, e, ("resumen", "estado_gastos"))


# ---------------------------------------------------------------- V3 / V4
def v_anexo(anexo: pd.DataFrame, eg: pd.DataFrame, cap: str) -> pd.DataFrame:
    """Anexo = capítulo `cap` del Estado de Gastos, por bloque y por subconcepto."""
    a_blq = anexo.groupby(BLOQUE).importe.sum()
    e_blq = eg[eg.codigo == cap].groupby(BLOQUE).importe.sum()
    blq = _cmp(a_blq, e_blq, ("anexo", "estado_gastos")).assign(nivel="servicio×programa", subconcepto=None)
    a_sub = anexo.groupby(BLOQUE + ["subconcepto"]).importe.sum()
    s = eg[(eg.codigo.str.len() == 5) & eg.codigo.str.startswith(cap)].rename(columns={"codigo": "subconcepto"})
    e_sub = s.groupby(BLOQUE + ["subconcepto"]).importe.sum()
    sub = _cmp(a_sub, e_sub, ("anexo", "estado_gastos")).assign(nivel="subconcepto")
    return pd.concat([blq, sub], ignore_index=True)


# ---------------------------------------------------------------- V5
NIVELES_TOTAL = {"Programa": BLOQUE, "Servicio": ["anio", "fase", "ente", "servicio"],
                 "Sección": ["anio", "fase", "ente", "seccion"], "Ente": ["anio", "fase", "ente"]}


def v5_totales(tc: pd.DataFrame, tk: pd.DataFrame, resumen: pd.DataFrame, totales: pd.DataFrame) -> pd.DataFrame:
    partes = []
    for tabla, df, cols in (("transf_corr", tc, ["importe"]), ("transf_cap", tk, ["importe", "importe_anterior"])):
        t = totales[totales.tabla == tabla]
        for nivel, clave in NIVELES_TOTAL.items():
            tn = t[t.nivel_total == nivel]
            if tn.empty:
                continue
            for col in cols:
                impreso = tn.groupby(clave)[col].sum()
                suma = df.groupby(clave)[col].sum().reindex(impreso.index)   # solo donde el PDF imprime total
                partes.append(_cmp(suma, impreso, ("suma", "impreso"))
                              .assign(comprobacion=f"{tabla} Total {nivel} ({col})", bloqueante=col == "importe"))
        # importe de cada proyecto = suma de sus subconceptos
        k = BLOQUE + ["proyecto_cod"]
        for col, pcol in (("importe", "proyecto_importe"),) + ((("importe_anterior", "proyecto_importe_anterior"),)
                                                            if tabla == "transf_cap" else ()):
            partes.append(_cmp(df.groupby(k)[col].sum(), df.groupby(k)[pcol].first(), ("suma", "impreso"))
                          .assign(comprobacion=f"{tabla} proyecto = Σ subconceptos ({col})", bloqueante=col == "importe"))
    tr = totales[(totales.tabla == "resumen") & (totales.nivel_total == "Ente")]
    cols = [c for c in CAPS + ["total"] if c in tr]
    impreso = tr.groupby(["anio", "fase", "ente"])[cols].sum().stack()
    suma = resumen.groupby(["anio", "fase", "ente"])[cols].sum().stack()
    partes.append(_cmp(suma, impreso, ("suma", "impreso")).assign(comprobacion="resumen Total Ente", bloqueante=True))
    return pd.concat(partes, ignore_index=True)


# ---------------------------------------------------------------- V6
def v6_externo(resumen: pd.DataFrame, capitulos: pd.DataFrame) -> pd.DataFrame:
    ref = capitulos[(capitulos.dimension == "ente") & (capitulos.vista == "programa")]
    por = ["anio", "fase", "id_estable", "programa"]
    # solo los (año, fase) que están en los dos lados: 2015 no tiene Tomo 2 y los proyectos 2023-2026 no
    # tienen referencia en la web (lo avisa V8)
    comunes = set(map(tuple, ref[["anio", "fase"]].drop_duplicates().values)) & \
        set(map(tuple, resumen[["anio", "fase"]].drop_duplicates().values))
    r = resumen[[(a, f) in comunes for a, f in zip(resumen.anio, resumen.fase)]]
    ref = ref[[(a, f) in comunes for a, f in zip(ref.anio, ref.fase)]]
    izq = r.groupby(por)[CAPS].sum().stack()
    der = ref.groupby(por)[CAPS].sum().stack()
    izq.index = izq.index.set_names(por + ["cap"])
    der.index = der.index.set_names(por + ["cap"])
    c = _cmp(izq, der, ("tomo2", "viz_capitulos"))
    return c.assign(bloqueante=c.cap.isin(["cap_4", "cap_7"]))


# ---------------------------------------------------------------- V7
def v7_claves(eg: pd.DataFrame, tc: pd.DataFrame, tk: pd.DataFrame) -> pd.DataFrame:
    filas = []
    for nombre, df, clave in (("estado_gastos", eg, BLOQUE + ["codigo"]),
                              ("transf_corr", tc, BLOQUE + ["proyecto_cod", "subconcepto"]),
                              ("transf_cap", tk, BLOQUE + ["proyecto_cod", "subconcepto"])):
        for (anio, fase), g in df.groupby(["anio", "fase"]):
            dup = int(g.duplicated(clave).sum())
            sin_proy = int(g.proyecto_cod.isna().sum()) if "proyecto_cod" in g else 0
            filas.append({"anio": anio, "fase": fase, "tabla": nombre, "duplicados": dup,
                          "sin_proyecto": sin_proy, "ok": dup == 0 and sin_proy == 0})
    return pd.DataFrame(filas)


# ---------------------------------------------------------------- V8 (avisos)
def v8_avisos(resumen: pd.DataFrame, tk: pd.DataFrame, eg: pd.DataFrame,
              capitulos: pd.DataFrame | None = None, v5: pd.DataFrame | None = None) -> list[dict]:
    av = []
    if capitulos is not None:
        ref = set(map(tuple, capitulos[capitulos.dimension == "ente"][["anio", "fase"]].drop_duplicates().values))
        hay = set(map(tuple, resumen[["anio", "fase"]].drop_duplicates().values))
        for anio, fase in sorted(ref - hay):
            av.append({"anio": anio, "fase": fase, "aviso": "sin Tomo 2",
                       "detalle": "la web tiene entes de este año, pero no hay Tomo 2 (no se encontró el PDF)"})
        for anio, fase in sorted(hay - ref):
            av.append({"anio": anio, "fase": fase, "aviso": "sin referencia en la web",
                       "detalle": "proyecto de ley sin viz_capitulos: solo comprobaciones internas (V1-V5, V7)"})
    if v5 is not None:
        t1 = v5[(~v5.ok) & (~v5.bloqueante) & v5.comprobacion.str.contains("proyecto = ")]
        for _, f in t1.iterrows():
            av.append({"anio": f.anio, "fase": f.fase, "aviso": "columna t-1 del anexo de capital no suma (en el PDF)",
                       "detalle": f"{f.ente} · {f.programa} · proyecto {f.proyecto_cod}: impreso {f.impreso:,.0f} €, "
                                  "subconceptos 0 € (subconcepto recodificado; no afecta al año t, que es el que se usa)"})
    for _, f in tk[tk.importe == 0].iterrows():
        av.append({"anio": f.anio, "fase": f.fase, "aviso": "proyecto a 0 en el año t (anexo de capital)",
                   "detalle": f"{f.ente} · {f.programa} · {f.proyecto_cod} {f.proyecto_den}"})
    mrr = eg[(eg.servicio_den.fillna("").str.contains("RECUPERACI", case=False)
              | eg.programa_den.fillna("").str.contains(r"\bMRR\b")) & (eg.codigo.str.len() == 1)]
    for (anio, fase), g in mrr.groupby(["anio", "fase"]):
        bloques = g.groupby(["codigo_ente", "servicio", "programa"]).importe.sum()
        av.append({"anio": anio, "fase": fase, "aviso": "servicios o programas MRR (se exportan como el resto)",
                   "detalle": f"{len(bloques)} servicio×programa en {g.codigo_ente.nunique()} entes · "
                              f"{g.importe.sum() / 1e6:,.1f} M€ · " + "; ".join(
                                  f"{e} {s}/{p}" for (e, s, p) in bloques.index[:6])
                              + (" …" if len(bloques) > 6 else "")})
    ley = resumen[resumen.fase == "ley"].groupby("anio").codigo_ente.agg(set).sort_index()
    previo = None
    for anio, cods in ley.items():
        if previo is not None:
            for c in sorted(cods - previo):
                av.append({"anio": anio, "fase": "ley", "aviso": "alta de ente", "detalle": c})
            for c in sorted(previo - cods):
                av.append({"anio": anio, "fase": "ley", "aviso": "baja de ente", "detalle": c})
        previo = cods
    nombres = resumen.groupby("codigo_ente").ente.agg(lambda s: sorted(set(s)))
    for cod, ns in nombres.items():
        if len(ns) > 1:
            av.append({"anio": None, "fase": None, "aviso": "cambio de denominación", "detalle": f"{cod}: {' → '.join(ns)}"})
    return av


# ---------------------------------------------------------------- V9
def v9_trasvase(resumen: pd.DataFrame, capitulos: pd.DataFrame, transferencias: pd.DataFrame,
                cfg: dict) -> pd.DataFrame:
    filas = []
    for cod, t in cfg.get("trasvases", {}).items():
        fin = t["financiacion"]
        tr = transferencias[(transferencias.seccion == fin["seccion"]) & (transferencias.programa == fin["programa"])
                            & (transferencias.tipo_entidad_id == fin["tipo_entidad_id"])]
        financiado = tr.groupby(["anio", "fase"]).importe.sum()
        antes = capitulos[(capitulos.dimension == "programa") & (capitulos.seccion == t["antes"]["seccion"])
                          & capitulos.programa.isin(t["antes"]["programas"])]
        antes_anios = set(antes.anio)
        for (anio, fase), g in resumen.groupby(["anio", "fase"]):
            ente = g[g.codigo_ente == cod]
            if anio >= t["desde"]:
                total = ente.total.sum()
                ref = financiado.get((anio, fase))
                filas.append({"anio": anio, "fase": fase, "ente": cod, "comprobacion": "Tomo 2 = transferencia CAC",
                              "tomo2": total, "transferencia_cac": ref,
                              "ok": bool(len(ente)) and (ref is None or abs(total - ref) < 0.5),
                              "con_referencia": ref is not None})
            else:
                filas.append({"anio": anio, "fase": fase, "ente": cod, "comprobacion": "antes: sección, no ente",
                              "tomo2": ente.total.sum(), "transferencia_cac": None,
                              "ok": ente.empty and anio in antes_anios, "con_referencia": True})
    return pd.DataFrame(filas)


# ---------------------------------------------------------------- orquestación
def cargar_referencias() -> tuple[pd.DataFrame, pd.DataFrame]:
    tipos = {"seccion": str, "programa": str}
    cap = pd.read_csv(VIZ_DATA / "viz_capitulos.csv", dtype=tipos)
    trf = pd.read_csv(VIZ_DATA / "viz_transferencias.csv", dtype=tipos)
    return cap, trf


def validar() -> tuple[dict[str, pd.DataFrame], list[dict]]:
    cfg = cargar_config()
    st = {t: cargar_staging(t) for t in ("resumen", "estado_gastos", "transf_corr", "transf_cap", "totales")}
    resumen = enlazar(st["resumen"])
    eg, tc, tk, tot = st["estado_gastos"], st["transf_corr"], st["transf_cap"], st["totales"]
    capitulos, transferencias = cargar_referencias()
    resultados = {
        "V0": v0_enlace(resumen, capitulos),
        "V1": v1_jerarquia(eg, tot),
        "V2": v2_resumen(resumen, eg),
        "V3": v_anexo(tc, eg, "4"),
        "V4": v_anexo(tk, eg, "7"),
        "V5": v5_totales(tc, tk, resumen, tot),
        "V6": v6_externo(resumen, capitulos),
        "V7": v7_claves(eg, tc, tk),
        "V9": v9_trasvase(resumen, capitulos, transferencias, cfg),
    }
    return resultados, v8_avisos(resumen, tk, enlazar(eg), capitulos, resultados["V5"])


def fallos_bloqueantes(nombre: str, df: pd.DataFrame) -> pd.DataFrame:
    f = df[~df.ok]
    return f[f.bloqueante] if "bloqueante" in f else f


def tabla_resumen(resultados: dict[str, pd.DataFrame]) -> pd.DataFrame:
    filas = {}
    for v, df in resultados.items():
        for (anio, fase), g in df.groupby(["anio", "fase"]):
            gb = g[g.bloqueante] if "bloqueante" in g else g
            filas.setdefault((anio, fase), {})[v] = f"{int(gb.ok.sum())}/{len(gb)}"
    return pd.DataFrame.from_dict(filas, orient="index").sort_index().fillna("—")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--detalle", action="store_true")
    args = ap.parse_args()

    resultados, avisos = validar()
    tabla = tabla_resumen(resultados)
    print(tabla.to_string())
    hay_fallo = False
    informe = {"validado_en": ahora(), "comprobaciones": {}, "avisos": avisos}
    for v, df in resultados.items():
        malos = fallos_bloqueantes(v, df)
        hay_fallo |= not malos.empty
        info = df[~df.ok] if "bloqueante" in df else pd.DataFrame()
        info = info[~info.bloqueante] if not info.empty else info
        informe["comprobaciones"][v] = {
            "estado": "ok" if malos.empty else "fallo", "comparaciones": len(df), "fallos": len(malos),
            "discrepancias": json.loads(malos.head(200).to_json(orient="records", force_ascii=False)),
            "informativas": json.loads(info.head(200).to_json(orient="records", force_ascii=False)),
        }
        if args.detalle or not malos.empty:
            if not malos.empty:
                print(f"\n{v}: {len(malos)} discrepancias bloqueantes")
                print(malos.head(30).to_string(index=False))
        if not info.empty:
            print(f"\n{v}: {len(info)} diferencias informativas (no bloquean)")
            print(info.head(30).to_string(index=False))
    print(f"\nV8 · {len(avisos)} avisos:")
    for a in avisos:
        print(f"  {a['anio'] or '':>4} {a['fase'] or '':8} {a['aviso']}: {a['detalle']}")
    LOGS.mkdir(parents=True, exist_ok=True)
    (LOGS / "validacion_tomo2.json").write_text(json.dumps(informe, ensure_ascii=False, indent=1, default=str))
    log_evento("validar_tomo2", estado="fallo" if hay_fallo else "ok")
    print("\nRESULTADO:", "FALLO (hay discrepancias bloqueantes)" if hay_fallo else "OK (todas las bloqueantes cuadran)")
    return 1 if hay_fallo else 0


if __name__ == "__main__":
    sys.exit(main())
