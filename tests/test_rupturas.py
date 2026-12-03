"""Cambios de perímetro (config/rupturas_perimetro.yml → viz_rupturas.csv) y la serie continua de la sección 23."""
import importlib.util
import sys
from pathlib import Path

import pandas as pd
import pytest

RAIZ = Path(__file__).resolve().parents[1]
DATA = RAIZ / "5_visualizacion" / "data"
sys.path.insert(0, str(RAIZ / "3_carga"))
spec = importlib.util.spec_from_file_location("exportar_viz", RAIZ / "3_carga" / "exportar_viz.py")
EXP = importlib.util.module_from_spec(spec)
spec.loader.exec_module(EXP)


def _series(anios_por_id):
    return pd.DataFrame([{"dimension": "seccion", "vista": "organica", "id_estable": i, "anio": a,
                          "etiqueta": "BIENESTAR SOCIAL (23)"} for i, anios in anios_por_id.items() for a in anios])


def _conf(tmp_path, anio=2020):
    ruta = tmp_path / "r.yml"
    ruta.write_text(f"rupturas:\n  - {{dimension: seccion, vista: organica, codigo: '23', anio: {anio},\n"
                    "      nota: 'Cede Empleo\n        y Vivienda.'}\n", encoding="utf-8")
    return ruta


def test_rupturas_resuelve_id_y_limpia_nota(tmp_path):
    r = EXP.rupturas(_series({"S23_2015": range(2015, 2028)}), _conf(tmp_path))
    assert r.to_dict("records") == [{"dimension": "seccion", "vista": "organica", "id_estable": "S23_2015",
                                     "anio": 2020, "nota": "Cede Empleo y Vivienda."}]


def test_rupturas_falla_si_la_serie_no_es_continua(tmp_path):
    # sin el enlace validado, 2015-2019 y 2020-2027 son dos series: la ruptura no tiene año anterior
    with pytest.raises(SystemExit, match="no es continua"):
        EXP.rupturas(_series({"S23_2015": range(2015, 2020), "S23_2020": range(2020, 2028)}), _conf(tmp_path))


def test_rupturas_sin_config(tmp_path):
    assert EXP.rupturas(_series({"S23_2015": [2020]}), tmp_path / "no.yml").empty


def test_enlace_23_validado():
    v = pd.read_csv(RAIZ / "2_transformacion" / "crosswalks" / "xwalk_seccion_validado.csv", dtype=str)
    fila = v[(v.anio_origen == "2019") & (v.codigo_origen == "23") & (v.codigo_destino == "23")]
    assert fila.decision.tolist() == ["aceptar"]


@pytest.fixture
def series():
    if not (DATA / "viz_series.csv").exists():
        pytest.skip("sin viz_series.csv")
    return pd.read_csv(DATA / "viz_series.csv", dtype={"id_estable": str})


def test_seccion_23_continua_2015_2027(series):
    s = series[(series.dimension == "seccion") & (series.vista == "organica") & (series.precios == "corrientes")
               & series.etiqueta.str.endswith("(23)")]
    assert s.id_estable.unique().tolist() == ["S23_2015"]
    assert sorted(s.anio.unique()) == list(range(2015, 2028))
    nombre = s.drop_duplicates("anio").set_index("anio").denominacion_anio
    assert nombre[2015].startswith("CULTURA, DEPORTES, POLÍTICAS SOCIALES")
    assert nombre[2018] == "EMPLEO, POLÍTICAS SOCIALES Y VIVIENDA"
    assert nombre[2024].startswith("BIENESTAR SOC")


def test_viz_rupturas(series):
    r = pd.read_csv(DATA / "viz_rupturas.csv", dtype={"id_estable": str})
    assert list(r.columns) == ["dimension", "vista", "id_estable", "anio", "nota"]
    assert set(zip(r.id_estable, r.anio)) == {("S23_2015", 2016), ("S23_2015", 2020)}
    # el año de cada ruptura trae la variación homogénea (año anterior reexpresado en la estructura nueva)
    s = series[(series.id_estable == "S23_2015") & (series.vista == "organica") & (series.precios == "corrientes")]
    assert s[s.anio == 2020].var_pct_homog.notna().all()
