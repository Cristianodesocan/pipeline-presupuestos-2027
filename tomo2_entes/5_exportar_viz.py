"""Fase 4 · Exporta las transferencias de los entes (Tomo 2) para la web.

    .venv/bin/python tomo2_entes/5_exportar_viz.py              # escribe en 5_visualizacion/data/
    .venv/bin/python tomo2_entes/5_exportar_viz.py --comprobar  # solo comprueba e informa, no escribe

Entrada: 1_extraccion/staging/stg_tomo2/clasificado_transferencias.parquet (4_clasificar.py).
Serie: la misma que la web (ley 2015-2026 y proyecto 2027; los proyectos de años con ley no se exportan).

Salidas (5_visualizacion/data/):
- viz_transferencias_entes.csv            año × ente × programa × servicio × capítulo × tipo de entidad × naturaleza
- viz_transferencias_entes_proyectos.csv  un registro por proyecto y subconcepto
- viz_entes_notas.csv                     notas por ente (trasvase del Parlamento), de config/entes_tomo2.yml
- viz_entes_programas.csv                 nombre de cada programa de cada ente y año (resumen del Tomo 2)
- viz_entes_programas_serie.csv           evolución de los programas de cada ente (gráfico 6), con su trazabilidad

GUARDA: se niega a escribir si la suma por (año, fase, id_estable, programa, capítulo) no coincide al euro
con cap_4 / cap_7 de viz_capitulos.csv (dimension = ente, vista = programa), en los dos sentidos.
Informe de control: consola y logs/exportacion_tomo2.json.
"""
import argparse
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

from t2_comun import LOGS, STAGING, VIZ_DATA, ahora, cargar_staging, log_evento, serie  # noqa: E402
from t2_entes import cargar_config, enlazar, ids_estables  # noqa: E402

ENTRADA = STAGING / "clasificado_transferencias.parquet"
COLS_AGREGADO = ["anio", "fase", "id_estable", "programa", "servicio", "servicio_den", "capitulo", "sector_orden",
                 "sector", "tipo_entidad_id", "tipo_entidad", "naturaleza", "importe"]
COLS_PROYECTOS = ["anio", "id_estable", "programa", "servicio", "capitulo", "proyecto_cod", "proyecto_den",
                  "subconcepto", "subconcepto_den", "tipo_entidad_id", "naturaleza", "municipio", "isla", "importe"]
COLS_NOTAS = ["id_estable", "desde", "hasta", "tipo", "nota"]
COLS_PROGRAMAS = ["anio", "id_estable", "programa", "programa_den"]
COLS_SERIE = ["anio", "id_ente", "id_serie", "programa", "programa_den", "etiqueta", "importe", "fuente", "enlace",
              "nota_enlace", "salida", "primer_anio", "ultimo_anio", "anios", "renombrado", "fondos_ue"]
CAPS_1_8 = ["cap_1", "cap_2", "cap_3", "cap_4", "cap_6", "cap_7", "cap_8"]

# Lugares con la misma grafía que los Tomos 7 y 8 (viz_transferencias_proyectos.csv), para que la web los trate igual
ISLAS = {"VARIAS ISLAS": "Varias islas", "PROV.LAS PALMAS": "Provincia de Las Palmas",
         "PROV.SANTA CRUZ DE TENERIFE": "Provincia de Santa Cruz de Tenerife", "EL HIERRO": "El Hierro",
         "LA GOMERA": "La Gomera", "LA PALMA": "La Palma", "LA GRACIOSA": "La Graciosa", "GRAN CANARIA": "Gran Canaria",
         "TENERIFE": "Tenerife", "LANZAROTE": "Lanzarote", "FUERTEVENTURA": "Fuerteventura", "EXTERIOR": "Exterior"}
MUNICIPIOS = {"VARIOS MUNICIPIOS": "Varios municipios", "SIN ESPECIFICAR": "Sin especificar"}


def normalizar_lugar(valor, tabla: dict):
    """Grafía de los Tomos 7 y 8; lo que no está en la tabla (municipios con nombre propio) se deja igual."""
    if not isinstance(valor, str):
        return valor
    return tabla.get(valor.strip().upper(), valor.strip())
CLAVE = ["anio", "fase", "id_estable", "programa", "capitulo"]


def agregar(c: pd.DataFrame) -> pd.DataFrame:
    k = COLS_AGREGADO[:-1]
    a = c.groupby(k, dropna=False).importe.sum().reset_index()
    return a.sort_values(k).reset_index(drop=True)[COLS_AGREGADO]


def proyectos(c: pd.DataFrame) -> pd.DataFrame:
    c = c.assign(municipio=c.municipio.map(lambda v: normalizar_lugar(v, MUNICIPIOS)),
                 isla=c.isla.map(lambda v: normalizar_lugar(v, ISLAS)))
    k = COLS_PROYECTOS[:-1]
    p = c.groupby(k, dropna=False).importe.sum().reset_index()
    return p.sort_values(["anio", "id_estable", "programa", "servicio", "capitulo", "proyecto_cod", "subconcepto"]
                         ).reset_index(drop=True)[COLS_PROYECTOS]


def programas(resumen: pd.DataFrame) -> pd.DataFrame:
    """Nombre de cada programa de cada ente y año (tabla de programas del gráfico 3)."""
    r = resumen.dropna(subset=["id_estable"])
    return (r[COLS_PROGRAMAS].drop_duplicates(["anio", "id_estable", "programa"])
            .sort_values(["anio", "id_estable", "programa"]).reset_index(drop=True))


def _nombre_limpio(n) -> str:
    import re
    return re.sub(r"[\s.]+$", "", str(n or "")).strip()


def serie_programas(capitulos: pd.DataFrame, nombres: pd.DataFrame, ids: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """Evolución de los programas de cada ente del gráfico 5 (gráfico 6). Importe = caps. 1-8 (euros corrientes).

    Cada serie es un programa dentro de un ente («id_ente|programa»). Si el programa viene de otro organismo
    (enlaces_programas) o de una sección de la CAC (trasvases), los años anteriores se toman de allí y se etiquetan
    (fuente, enlace, nota_enlace): así la serie es trazable. En el origen, «salida» dice adónde pasa."""
    ep = capitulos[(capitulos.dimension == "ente") & (capitulos.vista == "programa")].copy()
    ep["importe"] = ep[CAPS_1_8].fillna(0).sum(axis=1)
    cod_de_id = dict(zip(ids.id_estable, ids.codigo_ente))
    id_de_cod = ids.groupby("codigo_ente").id_estable.agg(lambda s: sorted(set(s))[-1]).to_dict()
    nombre_ente = ids.drop_duplicates("codigo_ente", keep="last").set_index("codigo_ente").etiqueta.to_dict()
    den = nombres.set_index(["anio", "id_estable", "programa"]).programa_den.to_dict()
    filas = [{"anio": r.anio, "id_ente": r.id_estable, "programa": r.programa, "importe": r.importe, "fuente": "ente",
              "programa_den": den.get((r.anio, r.id_estable, r.programa), "")} for r in ep.itertuples()]
    enlaces = {}                                                  # (id_ente, programa) → (tipo, nota)
    salidas = {}                                                  # (id_ente, programa) → texto
    for e in cfg.get("enlaces_programas", []):
        id_de, id_a = id_de_cod.get(e["de"]), id_de_cod.get(e["a"])
        if not (id_de and id_a):
            raise ValueError(f"enlace de programa con ente desconocido: {e}")
        org = ep[(ep.id_estable == id_de) & (ep.programa == e["programa"]) & (ep.anio < e["desde"])]
        filas += [{"anio": r.anio, "id_ente": id_a, "programa": e["programa"], "importe": r.importe,
                   "fuente": e.get("nombre_de") or nombre_ente.get(e["de"], e["de"]),
                   "programa_den": den.get((r.anio, id_de, r.programa), "")} for r in org.itertuples()]
        enlaces[(id_a, e["programa"])] = (e["tipo"], e["nota"])
        salidas[(id_de, e["programa"])] = f"Pasa al {e.get('nombre_a') or nombre_ente.get(e['a'], e['a'])} en {e['desde']}"
    for cod, tr in cfg.get("trasvases", {}).items():           # Parlamento: sección 01 de la CAC hasta 2021
        id_a = id_de_cod.get(cod)
        prog = capitulos[(capitulos.dimension == "programa") & (capitulos.seccion == tr["antes"]["seccion"])
                         & capitulos.programa.isin(tr["antes"]["programas"]) & (capitulos.anio < tr["desde"])].copy()
        prog["importe"] = prog[CAPS_1_8].fillna(0).sum(axis=1)
        for (anio, programa), imp in prog.groupby(["anio", "programa"]).importe.sum().items():
            filas.append({"anio": anio, "id_ente": id_a, "programa": programa, "importe": imp,
                          "fuente": f"Sección {tr['antes']['seccion']} de la CAC", "programa_den": ""})
        for programa in tr["antes"]["programas"]:
            enlaces[(id_a, programa)] = ("trasvase", " ".join(tr["nota"].split()))
    s = pd.DataFrame(filas)
    s["id_serie"] = s.id_ente + "|" + s.programa
    # nombre: el del propio año; si no lo hay (sección 01), el más antiguo conocido de la serie
    s = s.sort_values(["id_serie", "anio"])
    conocido = s[s.programa_den != ""].groupby("id_serie").programa_den
    s["programa_den"] = s.programa_den.where(s.programa_den != "", s.id_serie.map(conocido.first()))
    s["etiqueta"] = s.id_serie.map(conocido.last())
    g = s.groupby("id_serie")
    s["primer_anio"], s["ultimo_anio"], s["anios"] = g.anio.transform("min"), g.anio.transform("max"), g.anio.transform("nunique")
    s["renombrado"] = g.programa_den.transform(lambda x: x.map(_nombre_limpio).nunique() > 1)
    s["fondos_ue"] = s.etiqueta.str.contains(r"\b(?:MRR|REACT)", regex=True, na=False)
    s["enlace"] = [enlaces.get((i, p), ("", ""))[0] for i, p in zip(s.id_ente, s.programa)]
    s["nota_enlace"] = [enlaces.get((i, p), ("", ""))[1] for i, p in zip(s.id_ente, s.programa)]
    s["salida"] = [salidas.get((i, p), "") for i, p in zip(s.id_ente, s.programa)]
    return s.sort_values(["id_ente", "programa", "anio"]).reset_index(drop=True)[COLS_SERIE]


def cuadre_serie(serie: pd.DataFrame, capitulos: pd.DataFrame) -> pd.DataFrame:
    """Las filas propias del ente (fuente = ente) deben sumar, al euro, sus caps. 1-8 de viz_capitulos.csv."""
    ep = capitulos[(capitulos.dimension == "ente") & (capitulos.vista == "programa")]
    ref = ep.assign(importe=ep[CAPS_1_8].fillna(0).sum(axis=1)).groupby(["anio", "id_estable"]).importe.sum()
    ref.index = ref.index.set_names(["anio", "id_ente"])
    propio = serie[serie.fuente == "ente"].groupby(["anio", "id_ente"]).importe.sum()
    d = pd.concat([propio.rename("serie"), ref.rename("viz_capitulos")], axis=1).fillna(0)
    d["dif"] = d.serie - d.viz_capitulos
    return d.assign(ok=d.dif.abs() < 0.5).reset_index()


def notas(cfg: dict, ids: pd.DataFrame) -> pd.DataFrame:
    filas = []
    for cod, t in cfg.get("trasvases", {}).items():
        for id_est in sorted(ids[ids.codigo_ente == cod].id_estable.unique()):
            filas.append({"id_estable": id_est, "desde": t["desde"], "hasta": None, "tipo": "trasvase",
                          "nota": " ".join(t["nota"].split())})
    return pd.DataFrame(filas, columns=COLS_NOTAS)


def cuadre(agregado: pd.DataFrame, capitulos: pd.DataFrame) -> pd.DataFrame:
    """Compara con cap_4 / cap_7 de viz_capitulos.csv en los dos sentidos. Devuelve todas las comparaciones."""
    ref = capitulos[(capitulos.dimension == "ente") & (capitulos.vista == "programa")]
    ref = ref.melt(id_vars=["anio", "fase", "id_estable", "programa"], value_vars=["cap_4", "cap_7"],
                   var_name="capitulo", value_name="viz_capitulos")
    ref["capitulo"] = ref.capitulo.str[-1].astype(int)
    ref = ref.groupby(CLAVE).viz_capitulos.sum()
    exp = agregado.groupby(CLAVE).importe.sum().rename("exportado")
    d = pd.concat([exp, ref], axis=1).fillna(0)
    d = d[(d.exportado != 0) | (d.viz_capitulos != 0)]          # pares sin transferencias en ningún lado
    d["dif"] = d.exportado - d.viz_capitulos
    return d.assign(ok=d.dif.abs() < 0.5).reset_index()


def informe(c: pd.DataFrame, capitulos: pd.DataFrame, eg: pd.DataFrame) -> dict:
    """Por ente y año: caps. 4 y 7, % sobre el total del ente y los 5 tipos receptores principales."""
    ind = capitulos[(capitulos.dimension == "ente") & (capitulos.vista == "individual")]
    caps = [k for k in ind.columns if k.startswith("cap_")]
    total = ind.assign(total=ind[caps].sum(axis=1)).set_index(["anio", "id_estable"]).total
    filas = []
    for (anio, id_est), g in c.groupby(["anio", "id_estable"]):
        tot = total.get((anio, id_est), float("nan"))
        c4, c7 = g[g.capitulo == 4].importe.sum(), g[g.capitulo == 7].importe.sum()
        top = g.groupby("tipo_entidad_id").importe.sum().nlargest(5)
        filas.append({"anio": anio, "id_estable": id_est, "total_ente": tot, "cap_4": c4, "cap_7": c7,
                      "pct_cap_4": round(100 * c4 / tot, 1), "pct_cap_7": round(100 * c7 / tot, 1),
                      "top_tipos": "; ".join(f"{t} {100 * v / (c4 + c7):.0f}%" for t, v in top.items())})
    por_ente = pd.DataFrame(filas)
    # por servicio en el último año: total del servicio del Estado de Gastos y lo que transfiere
    ult = c.anio.max()
    e = eg[(eg.anio == ult) & (eg.codigo.str.len() == 1)]
    tot_serv = e.groupby(["id_estable", "servicio", "servicio_den"]).importe.sum().rename("total_servicio")
    cu = c[c.anio == ult]
    t4 = cu[cu.capitulo == 4].groupby(["id_estable", "servicio", "servicio_den"]).importe.sum().rename("cap_4")
    t7 = cu[cu.capitulo == 7].groupby(["id_estable", "servicio", "servicio_den"]).importe.sum().rename("cap_7")
    serv = pd.concat([tot_serv, t4, t7], axis=1).fillna(0).reset_index()
    serv = serv[(serv.cap_4 + serv.cap_7) > 0]
    serv["pct_cap_4"] = (100 * serv.cap_4 / serv.total_servicio).round(1)
    serv["pct_cap_7"] = (100 * serv.cap_7 / serv.total_servicio).round(1)
    return {"por_ente": por_ente, "por_servicio": serv.sort_values(["id_estable", "servicio"])}


def escribir(df: pd.DataFrame, nombre: str) -> Path:
    ruta = VIZ_DATA / nombre
    tmp = ruta.with_suffix(".csv.tmp")
    df.to_csv(tmp, index=False)
    tmp.replace(ruta)
    return ruta


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--comprobar", action="store_true", help="no escribe: solo comprueba e informa")
    args = ap.parse_args()
    if not ENTRADA.exists():
        print(f"Falta {ENTRADA.name}: ejecuta tomo2_entes/4_clasificar.py")
        return 1

    c = serie(pd.read_parquet(ENTRADA))
    capitulos = pd.read_csv(VIZ_DATA / "viz_capitulos.csv", dtype={"seccion": str, "programa": str})
    agregado, proys = agregar(c), proyectos(c)
    comp = cuadre(agregado, capitulos)
    malos = comp[~comp.ok]
    nombres_prog = programas(enlazar(serie(cargar_staging("resumen"))))
    serie_prog = serie_programas(capitulos, nombres_prog, ids_estables(), cargar_config())
    comp_serie = cuadre_serie(serie_prog, capitulos)
    print(f"Serie de programas (gráfico 6): {serie_prog.id_serie.nunique()} programas, {len(serie_prog)} filas; "
          f"cuadre con viz_capitulos.csv {int(comp_serie.ok.sum())}/{len(comp_serie)}")
    if not comp_serie.ok.all():
        malos = pd.concat([malos, comp_serie[~comp_serie.ok]], ignore_index=True)

    eg = enlazar(serie(cargar_staging("estado_gastos")))
    inf = informe(c, capitulos, eg)
    pe = inf["por_ente"]
    print(f"Serie {c.anio.min()}-{c.anio.max()}: {len(agregado)} filas agregadas, {len(proys)} proyecto×subconcepto, "
          f"{c.importe.sum() / 1e6:,.1f} M€")
    print(f"Cuadre con viz_capitulos.csv (año × ente × programa × capítulo): {int(comp.ok.sum())}/{len(comp)}")
    tabla = pe.pivot_table(index="id_estable", columns="anio", values="pct_cap_4", aggfunc="sum")
    print("\n% del gasto del ente en transferencias corrientes (cap. 4):")
    print(tabla.round(1).fillna("").to_string())
    tabla = pe.pivot_table(index="id_estable", columns="anio", values="pct_cap_7", aggfunc="sum")
    print("\n% del gasto del ente en transferencias de capital (cap. 7):")
    print(tabla.round(1).fillna("").to_string())
    ult = pe[pe.anio == pe.anio.max()].copy()
    for k in ("total_ente", "cap_4", "cap_7"):
        ult[k] = (ult[k] / 1e6).round(2)
    print(f"\n{pe.anio.max()} por ente (M€):")
    print(ult.drop(columns="anio").sort_values("total_ente", ascending=False).to_string(index=False))
    sv = inf["por_servicio"].copy()
    for k in ("total_servicio", "cap_4", "cap_7"):
        sv[k] = (sv[k] / 1e6).round(2)
    print(f"\n{pe.anio.max()} por servicio (M€), solo los que transfieren:")
    print(sv.to_string(index=False))

    LOGS.mkdir(parents=True, exist_ok=True)
    (LOGS / "exportacion_tomo2.json").write_text(json.dumps({
        "exportado_en": ahora(), "comprobar": args.comprobar, "filas_agregado": len(agregado),
        "filas_proyectos": len(proys), "cuadre": {"comparaciones": len(comp), "ok": int(comp.ok.sum())},
        "discrepancias": json.loads(malos.head(200).to_json(orient="records")),
        "por_ente": json.loads(pe.to_json(orient="records", force_ascii=False)),
    }, ensure_ascii=False, indent=1))

    if not malos.empty:
        print(f"\nNO SE ESCRIBE NADA: {len(malos)} pares no cuadran con viz_capitulos.csv")
        print(malos.head(30).to_string(index=False))
        log_evento("exportar_tomo2", estado="descuadre", fallos=len(malos))
        return 1
    if args.comprobar:
        print("\nComprobación OK (no se ha escrito nada: --comprobar).")
        return 0
    rutas = [escribir(agregado, "viz_transferencias_entes.csv"),
             escribir(proys, "viz_transferencias_entes_proyectos.csv"),
             escribir(notas(cargar_config(), ids_estables()), "viz_entes_notas.csv"),
             escribir(nombres_prog, "viz_entes_programas.csv"),
             escribir(serie_prog, "viz_entes_programas_serie.csv")]
    for r in rutas:
        print(f"escrito {r.relative_to(VIZ_DATA.parent.parent)} ({r.stat().st_size / 1024:,.0f} KB)")
    log_evento("exportar_tomo2", estado="ok", filas=len(agregado))
    return 0


if __name__ == "__main__":
    sys.exit(main())
