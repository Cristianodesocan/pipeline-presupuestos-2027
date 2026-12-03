"""Tests del módulo Tomo 2 (tomo2_entes/).

- Unitarios del parseo con palabras sintéticas (no necesitan PDF).
- Cifras doradas leídas a mano en los Tomos 2 de 2018 (ley) y 2027 (proyecto): se omiten si el
  PDF no está descargado (.venv/bin/python tomo2_entes/1_descargar.py).
"""
import sys
from pathlib import Path

import pdfplumber
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tomo2_entes"))

from t2_comun import RAIZ, TOMO, manifest  # noqa: E402
from t2_parseo import (Cabecera, leer_cabecera, lineas, parsear_anexo, parsear_estado_gastos,  # noqa: E402
                       parsear_resumen, texto, tipo_pagina)

R, B = "Helvetica", "Helvetica-Bold"


def w(t, x0, top, fuente=R, ancho=None):
    return {"text": t, "x0": x0, "x1": x0 + (ancho or 5 * len(t)), "top": top, "fontname": fuente}


# ---------------------------------------------------------------- unitarios
def test_lineas_tolera_desfase_vertical():
    ls = lineas([w("2", 64, 207, B), w("GASTOS", 167, 206), w("514.950", 507, 207, B), w("22", 67, 217)])
    assert [len(l) for l in ls] == [3, 1]


def test_texto_suelda_guion_de_corte():
    assert texto([w("PROV.SANTA", 0, 249), w("CRUZ", 0, 249), w("DE", 0, 249), w("TENE-", 0, 249), w("RIFE", 0, 261)]) \
        == "PROV.SANTA CRUZ DE TENERIFE"
    assert texto([w("PEAV", 0, 0), w("2022-2025", 0, 0)]) == "PEAV 2022-2025"
    # guion dentro de la misma línea: no es un corte de palabra
    assert texto([w("CANARIA-", 0, 300), w("RENOVACIÓN", 0, 300)]) == "CANARIA- RENOVACIÓN"


def test_tipo_pagina_ignora_indice_y_portadillas():
    portadilla = lineas([w("2.1.4.", 90, 470, B), w("Anexo", 130, 470, B), w("de", 160, 470, B),
                         w("Transferencias", 180, 470, B), w("Corrientes", 260, 470, B)])
    assert tipo_pagina(portadilla)[0] is None
    titulo = lineas([w("ANEXO", 292, 58, B), w("DE", 338, 58, B), w("TRANSFERENCIAS", 358, 58, B),
                     w("CORRIENTES", 472, 58, B)])
    assert tipo_pagina(titulo)[0] == "transf_corr"


def test_cabecera_distingue_ente_servicio_de_etiqueta_servicio():
    ls = lineas([w("ESTRUCTURA", 181, 58, B), w("ECONÓMICA", 266, 58, B), w("DE", 344, 58, B), w("GASTOS", 364, 58, B),
                 w("Servicio", 217, 98, B), w("Canario", 267, 98, B), w("de", 315, 98, B), w("la", 332, 98, B),
                 w("Salud", 346, 98, B),
                 w("Sección", 61, 123), w("39", 111, 123), w("SERVICIO", 147, 123),
                 w("Servicio", 61, 139), w("3918", 111, 139), w("DIRECCIÓN", 147, 139),
                 w("Programa", 61, 156), w("311A", 111, 156), w("Dirección", 147, 156),
                 w("Código", 97, 204, B), w("Descripción", 294, 204, B), w("IMPORTE", 486, 204, B)])
    cab = leer_cabecera(ls)
    assert (cab.tipo, cab.ente, cab.seccion, cab.servicio, cab.programa) == \
        ("estado_gastos", "Servicio Canario de la Salud", "39", "3918", "311A")
    assert cab.y_tabla == 204


def test_estado_gastos_niveles_y_total():
    cab = Cabecera("estado_gastos", y_tabla=204)
    ls = lineas([w("4", 66, 270, B), w("TRANSFERENCIAS", 167, 270), w("356.898", 507, 270, B),
                 w("48", 67, 280), w("A", 167, 280), w("familias", 173, 280), w("356.898", 507, 280),
                 w("48001", 78, 302), w("Transf.", 167, 302), w("356.898", 507, 302),
                 w("Total", 413, 356, B), w("Programa", 437, 356, B), w("4.725.213", 501, 356, B)])
    filas, totales, avisos = parsear_estado_gastos(ls, cab, 800)
    assert [(f["codigo"], f["nivel"], f["importe"]) for f in filas] == \
        [("4", "capitulo", 356898), ("48", "articulo", 356898), ("48001", "subconcepto", 356898)]
    assert totales == [{"nivel_total": "Programa", "importe": 4725213}]
    assert avisos == []


def test_anexo_denominacion_e_isla_partidas():
    """Proyecto con la denominación en dos líneas (la primera por encima del código) e isla partida."""
    cab = Cabecera("transf_corr", y_tabla=204)
    lim = {"municipio": 494, "isla": 582, "importe": 699, "n_importes": 1}
    ls = lineas([
        w("PROV.SANTA", 589, 249, B), w("CRUZ", 635, 249, B), w("DE", 657, 249, B), w("TENE-", 668, 249, B),
        w("14458002", 30, 255, B), w("COLEGIO", 118, 255, B), w("OFICIAL", 152, 255, B),
        w("SIN", 507, 255, B), w("ESPECIFICAR", 520, 255, B), w("148.449", 788, 255, B),
        w("RIFE", 631, 261, B),
        w("48001", 33, 272), w("Transf.", 121, 272), w("a", 144, 272), w("familias", 150, 272), w("148.449", 788, 272),
        w("Total", 434, 338, B), w("Programa", 458, 338, B), w("148.449", 788, 338, B)])
    filas, totales, avisos, abierto = parsear_anexo(ls, cab, lim, 560)
    assert avisos == []
    assert len(filas) == 1
    f = filas[0]
    assert (f["proyecto_cod"], f["proyecto_den"], f["municipio"], f["isla"], f["subconcepto"], f["importe"]) == \
        ("14458002", "COLEGIO OFICIAL", "SIN ESPECIFICAR", "PROV.SANTA CRUZ DE TENERIFE", "48001", 148449)
    assert totales[0]["importe"] == 148449
    assert abierto["proyecto_cod"] == "14458002"


def test_anexo_capital_dos_columnas_y_arrastre_de_pagina():
    cab = Cabecera("transf_cap", y_tabla=204)
    lim = {"municipio": 410, "isla": 507, "importe": 604, "n_importes": 2}
    ls = lineas([w("78002", 33, 238), w("Subvenc.", 122, 238), w("3.000.000", 675, 238), w("3.500.000", 782, 238)])
    previo = {"proyecto_cod": "197G0006", "proyecto_den": "FOMENTO", "municipio": "", "isla": "",
              "proyecto_importe": 3500000, "proyecto_importe_anterior": 3000000}
    filas, _, avisos, _ = parsear_anexo(ls, cab, lim, 560, previo)
    assert avisos == []
    assert (filas[0]["proyecto_cod"], filas[0]["importe_anterior"], filas[0]["importe"]) == ("197G0006", 3000000, 3500000)


def test_resumen_columnas_de_la_cabecera():
    cab = Cabecera("resumen")
    cols = ["CAP.I", "CAP.II", "CAP.III", "CAP.IV", "CAP.VI", "CAP.VII", "CAP.VIII", "CAP.IX", "Total"]
    cabecera = [w("Cód.", 41, 144, B), w("Programa", 153, 144, B)] + [w(c, 290 + 60 * i, 144, B) for i, c in enumerate(cols)]
    cifras = ["709.172", "489.431", "0", "14.473.909", "0", "0", "0", "0", "15.672.512"]
    fila = [w("231A", 30, 155, B), w("Atención", 87, 155, B)] + [w(c, 300 + 60 * i, 155, B) for i, c in enumerate(cifras)]
    filas, _, avisos = parsear_resumen(lineas(cabecera + fila), cab, 560)
    assert avisos == []
    assert filas[0]["programa"] == "231A" and filas[0]["cap_4"] == 14473909 and filas[0]["total"] == 15672512
    assert "cap_5" not in filas[0]


# ---------------------------------------------------------------- doradas contra el PDF real
@pytest.fixture(scope="module")
def extraido():
    """Extrae (una vez por sesión de tests) los Tomos 2 de 2018 y 2027."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("extraer_t2", RAIZ / "tomo2_entes" / "2_extraer.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    cache = {}

    def _get(anio, fase):
        if (anio, fase) not in cache:
            reg = manifest.vigente(anio, fase, TOMO)
            if reg is None:
                pytest.skip(f"Tomo 2 {anio} {fase} no descargado: python tomo2_entes/1_descargar.py")
            cache[(anio, fase)] = mod.extraer_pdf(RAIZ / reg["fichero"], anio, fase)
        return cache[(anio, fase)]
    return _get


DORADAS = [  # (año, fase, tabla, filtro, esperado) — leídas a mano en el PDF
    (2027, "proyecto", "estado_gastos", dict(ente="Servicio Canario de la Salud", programa="311A", codigo="4"), 356_898),
    (2027, "proyecto", "transf_corr", dict(proyecto_cod="14457902"), 148_449),
    (2027, "proyecto", "transf_cap", dict(servicio="4901", programa="261D"), 30_676_105),
    (2027, "proyecto", "transf_cap", dict(servicio="4970", programa="261D"), 5_000_000),
    (2018, "ley", "estado_gastos", dict(servicio="3918", programa="312C", codigo="4"), 37_892_105),
    (2018, "ley", "estado_gastos", dict(servicio="3918", programa="312C", codigo="7"), 300_000),
    (2018, "ley", "transf_corr", dict(proyecto_cod="14498302", subconcepto="44300"), 35_178_434),
    (2015, "ley", "estado_gastos", dict(ente="Servicio Canario de la Salud", servicio="3918", programa="311A",
                                        codigo="4"), 322_841),
    (2015, "ley", "transf_corr", dict(proyecto_cod="14478302"), 5_943),
]


@pytest.mark.parametrize("anio, fase, tabla, filtro, esperado", DORADAS)
def test_cifras_doradas(extraido, anio, fase, tabla, filtro, esperado):
    df = extraido(anio, fase)[0][tabla]
    for k, v in filtro.items():
        df = df[df[k] == v]
    assert df.importe.sum() == esperado


@pytest.mark.parametrize("anio, fase", [(2015, "ley"), (2018, "ley"), (2027, "proyecto")])
def test_sin_avisos_y_resumen_scs(extraido, anio, fase):
    dfs, informe = extraido(anio, fase)
    assert informe["avisos"] == []
    assert dfs["resumen"].ente.notna().all() and dfs["estado_gastos"].ente.notna().all()


def test_resumen_scs_312F_2015(extraido):
    rs = extraido(2015, "ley")[0]["resumen"]
    f = rs[(rs.ente == "Servicio Canario de la Salud") & (rs.programa == "312F")]
    assert (f.cap_4.sum(), f.total.sum()) == (477_274_164, 845_861_482)


def test_resumen_scs_2027(extraido):
    rs = extraido(2027, "proyecto")[0]["resumen"]
    scs = rs[rs.ente == "Servicio Canario de la Salud"]
    assert scs.total.sum() == 5_245_609_595 and scs.cap_4.sum() == 770_117_618


def test_portada_tomo2_2027():
    reg = manifest.vigente(2027, "proyecto", TOMO)
    if reg is None:
        pytest.skip("Tomo 2 2027 no descargado")
    from _comun.portada import leer_portada
    with pdfplumber.open(RAIZ / reg["fichero"]) as pdf:
        p = leer_portada(pdf)
    assert (p["anio"], p["fase"], p["tomo"]) == (2027, "proyecto", 2)


# ---------------------------------------------------------------- Fase 2: enlace y validación
import importlib.util  # noqa: E402

import pandas as pd  # noqa: E402

from t2_entes import codigos_por_nombre, normalizar  # noqa: E402


def _modulo(nombre, fichero):
    spec = importlib.util.spec_from_file_location(nombre, RAIZ / "tomo2_entes" / fichero)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


VAL = _modulo("validar_t2", "3_validar.py")
BLQ = dict(anio=2027, fase="proyecto", ente="X", servicio="0101", programa="911A")


def test_normalizar_y_alias_de_entes():
    assert normalizar("Consorcio El Rincon (La Orotava)") == normalizar("Consorcio El Rincón  (La Orotava)")
    mapa = codigos_por_nombre()
    assert mapa[normalizar("Ag.Protección Medio Urbano y Natural")] == "APMU"
    assert mapa[normalizar("Ag. Canaria Protección del Medio Natural")] == "APMU"
    assert mapa[normalizar("Parlamento de Canarias")] == "PC01"


def test_enlace_2015_igualdad_es_icm_en_la_web():
    """El Tomo 2 de 2015 ya dice «Instituto Canario de Igualdad»; la web lo tiene como ICM (EICM_2015)."""
    from t2_entes import enlazar
    ids = pd.DataFrame([{"anio": 2015, "codigo_ente": "ICM", "id_estable": "EICM_2015"},
                        {"anio": 2016, "codigo_ente": "ICI", "id_estable": "EICI_2016"}])
    df = pd.DataFrame([{"anio": a, "ente": "Instituto Canario de Igualdad"} for a in (2015, 2016)])
    assert list(enlazar(df, ids).id_estable) == ["EICM_2015", "EICI_2016"]


def test_v1_detecta_hijo_que_no_suma():
    eg = pd.DataFrame([{**BLQ, "codigo": c, "importe": i} for c, i in
                       [("4", 100), ("48", 100), ("480", 100), ("48001", 60), ("48002", 30)]])
    tot = pd.DataFrame([{**BLQ, "tabla": "estado_gastos", "nivel_total": "Programa", "importe": 100}])
    r = VAL.v1_jerarquia(eg, tot)
    malos = r[~r.ok]
    assert list(malos.comprobacion) == ["nivel 5→3"] and malos.dif.iloc[0] == -10


def test_v_anexo_por_bloque_y_subconcepto():
    eg = pd.DataFrame([{**BLQ, "codigo": c, "importe": i} for c, i in [("4", 50), ("48001", 30), ("44602", 20)]])
    anexo = pd.DataFrame([{**BLQ, "proyecto_cod": "P1", "subconcepto": "48001", "importe": 30},
                          {**BLQ, "proyecto_cod": "P2", "subconcepto": "44602", "importe": 15}])
    r = VAL.v_anexo(anexo, eg, "4")
    assert set(r[~r.ok].nivel) == {"servicio×programa", "subconcepto"}
    assert r[(r.nivel == "subconcepto") & (r.subconcepto == "48001")].ok.all()


def test_v6_solo_compara_anios_con_tomo2():
    resumen = pd.DataFrame([{"anio": 2027, "fase": "proyecto", "id_estable": "EPC01_2022", "programa": "911A",
                             **{c: 0 for c in VAL.CAPS}, "cap_4": 10}])
    cap = pd.DataFrame([{"dimension": "ente", "vista": "programa", "anio": a, "fase": f, "id_estable": "EPC01_2022",
                         "programa": "911A", **{c: 0 for c in VAL.CAPS}, "cap_4": 10}
                        for a, f in ((2027, "proyecto"), (2015, "ley"))])
    r = VAL.v6_externo(resumen, cap)
    assert set(r.anio) == {2027} and r.ok.all()


def test_v9_trasvase_parlamento():
    cfg = {"trasvases": {"PC01": {"desde": 2022, "antes": {"seccion": "01", "programas": ["911A"]},
                                  "financiacion": {"seccion": "08", "programa": "912L", "tipo_entidad_id": "PARL"}}}}
    resumen = pd.DataFrame([{"anio": 2021, "fase": "ley", "codigo_ente": "SCS", "total": 5},
                            {"anio": 2022, "fase": "ley", "codigo_ente": "PC01", "total": 100}])
    cap = pd.DataFrame([{"dimension": "programa", "anio": 2021, "seccion": "01", "programa": "911A"}])
    trf = pd.DataFrame([{"anio": 2022, "fase": "ley", "seccion": "08", "programa": "912L", "tipo_entidad_id": "PARL",
                         "importe": i} for i in (98, 2)])
    r = VAL.v9_trasvase(resumen, cap, trf, cfg)
    assert r.ok.all() and list(r.comprobacion) == ["antes: sección, no ente", "Tomo 2 = transferencia CAC"]
    trf.loc[0, "importe"] = 97
    assert not VAL.v9_trasvase(resumen, cap, trf, cfg).ok.all()


def test_validacion_completa_sobre_staging():
    """V0-V9 sobre el staging real: todas las bloqueantes cuadran (se omite sin staging)."""
    from t2_comun import STAGING, docs_vigentes
    docs = docs_vigentes()
    if not docs or not all((STAGING / f"{d['doc_id']}_resumen.parquet").exists() for d in docs):
        pytest.skip("sin staging del Tomo 2: python tomo2_entes/2_extraer.py")
    resultados, avisos = VAL.validar()
    for v, df in resultados.items():
        assert VAL.fallos_bloqueantes(v, df).empty, v
    v9 = resultados["V9"]
    assert v9[v9.comprobacion == "Tomo 2 = transferencia CAC"].con_referencia.sum() >= 6


# ---------------------------------------------------------------- Fase 3: clasificación
CLA = _modulo("clasificar_t2", "4_clasificar.py")
REGLAS = CLA.cargar_reglas()


@pytest.mark.parametrize("anio, sub, den, esperado", [
    (2018, "48000", "A familias e instituciones sin fines de lucro", "Sin distinguir"),
    (2018, "45002", "A otros entes públicos de Ayuntamientos", "Sin distinguir"),   # termina en 2, pero antes de 2019
    (2027, "48001", "Transf. a familias e Instituc. sin fines de lucro", "Transferencia"),
    (2027, "48002", "Subvenc. a familias e Instituc. sin fines de lucro", "Subvención"),
    (2027, "40005", "Transferencias al Estado", "Transferencia"),
    (2020, "45008", "Algo sin prefijo", "Subvención"),                               # último dígito
    (2020, "45009", "Algo sin prefijo", None),                                       # sin resolver → bloquea
])
def test_naturaleza(anio, sub, den, esperado):
    assert CLA.naturaleza(anio, sub, den, REGLAS) == esperado


def test_clasificar_tipos_y_bloqueo_de_concepto_desconocido():
    df = pd.DataFrame([
        {"anio": 2027, "subconcepto": "44301", "subconcepto_den": "Transferencias a Sdes", "capitulo": 4},
        {"anio": 2027, "subconcepto": "75004", "subconcepto_den": "Subvenciones a Ayuntamientos", "capitulo": 7},
        {"anio": 2027, "subconcepto": "48201", "subconcepto_den": "Transferencias a fundaciones", "capitulo": 4},
        {"anio": 2027, "subconcepto": "49001", "subconcepto_den": "Transf. al exterior", "capitulo": 4},
    ]).assign(importe=1, id_estable="X", ente="X")
    c = CLA.clasificar(df, REGLAS)
    assert list(c.tipo_entidad_id[:3]) == ["SMCAC", "AYTO", "FUND"]
    assert c.sector_orden.iloc[1] == 4 and c.tipo_entidad.iloc[0] == "Sociedades mercantiles públicas de la CAC"
    problemas = CLA.problemas_bloqueantes(c, REGLAS)
    assert len(problemas) == 1 and "concepto 490 sin tipo" in problemas[0]


def test_tipos_coinciden_con_los_de_la_web():
    """Los tipos compartidos con viz_transferencias.csv llevan la misma etiqueta, sector y orden."""
    ruta = RAIZ / "5_visualizacion" / "data" / "viz_transferencias.csv"
    web = pd.read_csv(ruta).drop_duplicates("tipo_entidad_id").set_index("tipo_entidad_id")
    for tid, t in REGLAS["tipos"].items():
        if tid in web.index:
            assert (t["tipo"], t["sector"], t["sector_orden"]) == \
                (web.loc[tid, "tipo_entidad"], web.loc[tid, "sector"], web.loc[tid, "sector_orden"]), tid


def test_clave_nombre_para_el_cruce():
    assert CLA._clave_nombre("Fundación ADSIS.") == CLA._clave_nombre("FUNDACION  ADSIS")


# ---------------------------------------------------------------- Fase 4: exportación
EXP = _modulo("exportar_t2", "5_exportar_viz.py")


def _caps_ref(cap4, cap7=0):
    return pd.DataFrame([{"dimension": "ente", "vista": "programa", "anio": 2027, "fase": "proyecto",
                          "id_estable": "EICV_2015", "programa": "261D", "cap_4": cap4, "cap_7": cap7}])


def _agregado(importe, capitulo=4):
    return pd.DataFrame([{"anio": 2027, "fase": "proyecto", "id_estable": "EICV_2015", "programa": "261D",
                          "capitulo": capitulo, "importe": importe}])


def test_guarda_cuadra_y_detecta_descuadres():
    assert EXP.cuadre(_agregado(100), _caps_ref(100)).ok.all()
    assert not EXP.cuadre(_agregado(99), _caps_ref(100)).ok.all()           # descuadre
    assert not EXP.cuadre(_agregado(100), _caps_ref(100, 5)).ok.all()       # cap. 7 en la web sin exportar


def test_csv_exportados_cuadran_con_la_web():
    datos = RAIZ / "5_visualizacion" / "data"
    ruta = datos / "viz_transferencias_entes.csv"
    if not ruta.exists():
        pytest.skip("sin viz_transferencias_entes.csv: python tomo2_entes/5_exportar_viz.py")
    agr = pd.read_csv(ruta, dtype={"programa": str, "servicio": str})
    assert list(agr.columns) == EXP.COLS_AGREGADO
    proy = pd.read_csv(datos / "viz_transferencias_entes_proyectos.csv",
                       dtype={"programa": str, "servicio": str, "proyecto_cod": str, "subconcepto": str})
    assert list(proy.columns) == EXP.COLS_PROYECTOS
    assert proy.importe.sum() == agr.importe.sum()
    cap = pd.read_csv(datos / "viz_capitulos.csv", dtype={"seccion": str, "programa": str})
    assert EXP.cuadre(agr, cap).ok.all()
    notas = pd.read_csv(datos / "viz_entes_notas.csv")
    assert list(notas.columns) == EXP.COLS_NOTAS
    assert (notas.id_estable == "EPC01_2022").any() and notas.nota.str.contains("Trasvase").all()


# ---------------------------------------------------------------- Fase 5: datos para la web
@pytest.mark.parametrize("valor, tabla, esperado", [
    ("VARIOS MUNICIPIOS", "MUNICIPIOS", "Varios municipios"),
    ("SIN ESPECIFICAR", "MUNICIPIOS", "Sin especificar"),
    ("Gáldar", "MUNICIPIOS", "Gáldar"),                       # los municipios con nombre propio no se tocan
    ("PROV.SANTA CRUZ DE TENERIFE", "ISLAS", "Provincia de Santa Cruz de Tenerife"),
    ("LA GOMERA", "ISLAS", "La Gomera"),
    ("VARIAS ISLAS", "ISLAS", "Varias islas"),
])
def test_normalizar_lugar_como_tomos_7_y_8(valor, tabla, esperado):
    assert EXP.normalizar_lugar(valor, getattr(EXP, tabla)) == esperado


def test_lugares_y_programas_exportados():
    datos = RAIZ / "5_visualizacion" / "data"
    if not (datos / "viz_entes_programas.csv").exists():
        pytest.skip("sin viz_entes_programas.csv: python tomo2_entes/5_exportar_viz.py")
    proy = pd.read_csv(datos / "viz_transferencias_entes_proyectos.csv", dtype=str)
    web = pd.read_csv(datos / "viz_transferencias_proyectos.csv", dtype=str)
    assert set(proy.isla.dropna()) <= set(web.isla.dropna())        # misma grafía de islas que los Tomos 7 y 8
    assert not proy.municipio.dropna().str.isupper().any()
    prog = pd.read_csv(datos / "viz_entes_programas.csv", dtype={"programa": str})
    assert list(prog.columns) == EXP.COLS_PROGRAMAS and not prog.duplicated(["anio", "id_estable", "programa"]).any()
    cap = pd.read_csv(datos / "viz_capitulos.csv", dtype={"programa": str})
    ref = cap[(cap.dimension == "ente") & (cap.vista == "programa")]
    assert set(zip(ref.anio, ref.id_estable, ref.programa)) <= set(zip(prog.anio, prog.id_estable, prog.programa))


# ---------------------------------------------------------------- integración en 00_maestro.py
EXT = _modulo("extraer_t2_cache", "2_extraer.py")


def test_cache_por_documento_de_la_extraccion(tmp_path, monkeypatch):
    monkeypatch.setattr(EXT, "STAGING", tmp_path)
    h = EXT.huella_codigo()
    informes = {"2027_proyecto_t2_x": {"huella_codigo": h}}
    assert not EXT.en_cache("2027_proyecto_t2_x", informes, h)            # falta el staging
    for t in EXT.TABLAS:
        (tmp_path / f"2027_proyecto_t2_x_{t}.parquet").write_bytes(b"")
    assert EXT.en_cache("2027_proyecto_t2_x", informes, h)
    assert not EXT.en_cache("2027_proyecto_t2_x", informes, "otra")       # cambió el parser
    assert not EXT.en_cache("2018_ley_t2_y", informes, h)                 # documento nuevo


# ---------------------------------------------------------------- gráfico 6: evolución de los programas de cada ente
@pytest.fixture(scope="module")
def serie_prog():
    datos = RAIZ / "5_visualizacion" / "data"
    from t2_entes import cargar_config, ids_estables
    cap = pd.read_csv(datos / "viz_capitulos.csv", dtype={"seccion": str, "programa": str})
    nombres = pd.read_csv(datos / "viz_entes_programas.csv", dtype={"programa": str})
    return EXP.serie_programas(cap, nombres, ids_estables(), cargar_config()), cap


def test_serie_programas_cuadra_con_viz_capitulos(serie_prog):
    s, cap = serie_prog
    assert EXP.cuadre_serie(s, cap).ok.all()
    assert list(s.columns) == EXP.COLS_SERIE and not s.duplicated(["anio", "id_serie"]).any()


def test_serie_programas_enlaces_trazables(serie_prog):
    s, cap = serie_prog
    b = s[s.id_serie == "ESCS_2015|312B"].set_index("anio")
    assert b.loc[2015, "fuente"].endswith("(ICHH)") and b.loc[2025, "fuente"].endswith("(ICHH)") and b.loc[2026, "fuente"] == "ente"
    assert (b.enlace == "traspaso").all()
    assert s[s.id_serie == "EICHH_2015|312B"].salida.iloc[0].startswith("Pasa al Servicio Canario de la Salud")
    i = s[s.id_serie == "EICI_2016|232B"].set_index("anio")
    assert i.loc[2015, "fuente"] == "Instituto Canario de la Mujer (ICM)" and i.loc[2016, "fuente"] == "ente"
    # Parlamento: hasta 2021, la suma de la sección 01 (programa 911A) de viz_capitulos
    p = s[s.id_serie == "EPC01_2022|911A"].set_index("anio")
    ref = cap[(cap.dimension == "programa") & (cap.seccion == "01") & (cap.programa == "911A") & (cap.anio == 2018)]
    assert p.loc[2018, "fuente"] == "Sección 01 de la CAC" and p.loc[2018, "importe"] == ref[EXP.CAPS_1_8].sum(axis=1).sum()
    assert (p.enlace == "trasvase").all() and p.primer_anio.iloc[0] == 2015


def test_serie_programas_etiquetas(serie_prog):
    s, _ = serie_prog
    meta = s.drop_duplicates("id_serie").set_index("id_serie")
    assert meta.loc["ESCS_2015|312D", "fondos_ue"] and meta.loc["ESCS_2015|312H", "fondos_ue"]
    assert not meta.loc["ESCS_2015|312F", "fondos_ue"]
    assert meta.loc["EISTA_2015|462A", "renombrado"] and not meta.loc["ESCS_2015|312F", "renombrado"]
    assert meta.loc["EISTA_2015|912A", "anios"] < meta.loc["EISTA_2015|912A", "ultimo_anio"] - meta.loc["EISTA_2015|912A", "primer_anio"] + 1


def test_documentos_vigentes_solo_tomo3_por_defecto(tmp_path, monkeypatch):
    """El manifiesto es compartido: el extractor del Tomo 3 no debe recibir los Tomos 2 (KeyError al leer su índice)."""
    import json
    pdf = tmp_path / "x.pdf"
    pdf.write_bytes(b"%PDF")
    regs = [{"anio": 2027, "fase": "proyecto", "tomo": t, "evento": "nuevo", "fichero": str(pdf), "sha256": "ab"} for t in (2, 3)]
    m = tmp_path / "manifest.jsonl"
    m.write_text("\n".join(json.dumps(r) for r in regs), encoding="utf-8")
    monkeypatch.setattr(manifest, "MANIFEST", m)
    monkeypatch.setattr(manifest, "RAIZ", tmp_path)
    assert [d["tomo"] for d in manifest.documentos_vigentes()] == [3]
    assert [d["tomo"] for d in manifest.documentos_vigentes(2)] == [2]
    assert sorted(d["tomo"] for d in manifest.documentos_vigentes(None)) == [2, 3]
