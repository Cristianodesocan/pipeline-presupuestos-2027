"""Lectura de las páginas del Tomo 2 por coordenadas (pdfplumber.extract_words).

Cuatro tipos de página, reconocidos por el título de la cabecera:

    resumen        RESUMEN DE GASTOS POR PROGRAMAS Y CAPITULOS        ente × programa × capítulos I-IX
    estado_gastos  ESTRUCTURA ECONÓMICA DE GASTOS                     sección › servicio › programa › código económico
    transf_corr    ANEXO DE TRANSFERENCIAS CORRIENTES                 … › proyecto › subconcepto (cap. 4)
    transf_cap     ANEXO DE OPERACIONES DE CAPITAL. TRANSFERENCIAS DE CAPITAL   … › proyecto › subconcepto (cap. 7), t-1 y t

La maqueta es la misma de 2016 a 2027 (A4 vertical para el Estado de Gastos, apaisado para el resto).
Las funciones reciben listas de palabras (dicts con text, x0, x1, top, fontname) para poder probarlas sin PDF.
"""
import re
from dataclasses import dataclass, field

from _comun.numeros_es import a_numero, es_numero

TITULOS = [  # el orden importa: «TRANSFERENCIAS DE CAPITAL» antes que el resto de anexos de capital
    ("transf_cap", "ANEXO DE OPERACIONES DE CAPITAL. TRANSFERENCIAS DE CAPITAL"),
    ("transf_corr", "ANEXO DE TRANSFERENCIAS CORRIENTES"),
    ("estado_gastos", "ESTRUCTURA ECONÓMICA DE GASTOS"),
    ("resumen", "RESUMEN DE GASTOS POR PROGRAMAS Y CAPITULOS"),
]
RE_PROYECTO = re.compile(r"^[0-9A-Z]{8}$")
RE_SUBCONCEPTO = re.compile(r"^\d{5}$")
RE_ECONOMICO = re.compile(r"^\d{1,5}$")
RE_PROGRAMA = re.compile(r"^\d{3}[A-Z]$")
NIVELES = {1: "capitulo", 2: "articulo", 3: "concepto", 5: "subconcepto"}
TOLERANCIA_LINEA = 3.0      # pt: palabras con |Δtop| ≤ 3 son la misma línea visual
X_CODIGO = 112              # pt: la columna de códigos acaba antes (anexos: regla en x≈109-115)
X_CODIGO_EG = 150           # pt: Estado de Gastos (regla en x≈160)


def negrita(w: dict) -> bool:
    return "Bold" in w.get("fontname", "")


def lineas(palabras: list[dict], tol: float = TOLERANCIA_LINEA) -> list[list[dict]]:
    """Agrupa palabras en líneas visuales (orden vertical, y dentro de cada una de izquierda a derecha)."""
    out: list[list[dict]] = []
    for w in sorted(palabras, key=lambda w: (w["top"], w["x0"])):
        if out and w["top"] - out[-1][0]["top"] <= tol:
            out[-1].append(w)
        else:
            out.append([w])
    return [sorted(l, key=lambda w: w["x0"]) for l in out]


def texto(ws: list[dict]) -> str:
    """Une palabras. Un corte de palabra con guion al final de una línea visual («TENE-» | «RIFE» en la
    línea siguiente) se suelda; un guion dentro de la misma línea («CANARIA- RENOVACIÓN») se respeta."""
    partes: list[str] = []
    previa = None
    for w in ws:
        t = w["text"]
        cambia_linea = previa is not None and abs(w.get("top", 0) - previa.get("top", 0)) > TOLERANCIA_LINEA
        if (partes and cambia_linea and len(partes[-1]) > 1 and partes[-1].endswith("-")
                and partes[-1][-2].isalpha() and t[:1].isalpha()):
            partes[-1] = partes[-1][:-1] + t
        else:
            partes.append(t)
        previa = w
    return " ".join(partes).strip()


def top_medio(l: list[dict]) -> float:
    return sum(w["top"] for w in l) / len(l)


# ---------------------------------------------------------------- cabecera de página
@dataclass
class Cabecera:
    tipo: str | None
    ente: str | None = None
    seccion: str | None = None
    seccion_den: str | None = None
    servicio: str | None = None
    servicio_den: str | None = None
    programa: str | None = None
    programa_den: str | None = None
    y_tabla: float = 0.0          # top de la fila de títulos de la tabla
    columnas: dict = field(default_factory=dict)


def tipo_pagina(ls: list[list[dict]]) -> tuple[str | None, int]:
    """(tipo, índice de la línea del título) mirando las 8 primeras líneas."""
    for i, l in enumerate(ls[:8]):
        t = texto(l)          # sensible a mayúsculas: el índice y las portadillas lo escriben en minúscula
        for tipo, titulo in TITULOS:
            if titulo in t:
                return tipo, i
    return None, -1


def leer_cabecera(ls: list[list[dict]]) -> Cabecera:
    tipo, i_titulo = tipo_pagina(ls)
    cab = Cabecera(tipo)
    if tipo is None:
        return cab
    ente: list[str] = []
    for l in ls[i_titulo + 1:]:
        t = texto(l)
        primera = l[0]["text"]
        # «Servicio Canario de la Salud» (ente, en negrita) no es la etiqueta «Servicio 3918 …» (redonda)
        if primera in ("Sección", "Servicio", "Programa") and len(l) >= 2 and not negrita(l[0]):
            cod = l[1]["text"]
            den = texto(l[2:])
            if primera == "Sección":
                cab.seccion, cab.seccion_den = cod, den
            elif primera == "Servicio":
                cab.servicio, cab.servicio_den = cod, den
            else:
                cab.programa, cab.programa_den = cod, den
            continue
        if t.startswith("(IMPORTE"):
            continue
        if any(w["text"] in ("Código", "Cód.", "DENOMINACION", "PROYECTO") for w in l):
            cab.y_tabla = l[0]["top"]
            break
        if cab.seccion is None and all(negrita(w) for w in l):
            ente.append(t)
    cab.ente = " ".join(ente) or None
    return cab


# ---------------------------------------------------------------- columnas de los anexos
def limites_anexo(cab_lineas: list[list[dict]], reglas_x: list[float], tipo: str) -> dict:
    """Límites x de las columnas Denominación | Municipio | Isla | importe(s), a partir de las reglas verticales
    de la tabla (la regla inmediatamente a la izquierda de cada título de columna). Sin reglas: título − 20 pt."""
    titulos = {}
    for l in cab_lineas:
        for w in l:
            if w["text"] in ("Municipio", "Isla") and w["text"] not in titulos:
                titulos[w["text"]] = w["x0"]
            if w["text"] in ("IMPORTE", "PRESUPUESTO") and "importe" not in titulos:
                titulos["importe"] = w["x0"]
    if len(titulos) < 3:
        raise ValueError(f"cabecera de anexo incompleta: {titulos}")

    def regla_antes(x: float) -> float:
        previas = [r for r in reglas_x if x - 80 < r < x - 1]
        return max(previas) if previas else x - 20

    return {"municipio": regla_antes(titulos["Municipio"]), "isla": regla_antes(titulos["Isla"]),
            "importe": regla_antes(titulos["importe"]), "n_importes": 2 if tipo == "transf_cap" else 1}


def numeros_finales(l: list[dict], n: int, x_min: float) -> tuple[list[int], list[dict]]:
    """Separa los n últimos tokens numéricos a la derecha de x_min. Devuelve (valores, resto de palabras)."""
    nums, resto = [], list(l)
    while resto and len(nums) < n and resto[-1]["x0"] >= x_min and es_numero(resto[-1]["text"]):
        nums.insert(0, a_numero(resto.pop()["text"])[0])
    return nums, resto


# ---------------------------------------------------------------- parsers por tipo
def parsear_estado_gastos(ls: list[list[dict]], cab: Cabecera, y_pie: float) -> tuple[list[dict], list[dict], list[str]]:
    """Filas (codigo, nivel, descripcion, importe), totales y avisos."""
    filas, totales, avisos = [], [], []
    for l in ls:
        if l[0]["top"] <= cab.y_tabla + 2 or l[0]["top"] >= y_pie:
            continue
        nums, resto = numeros_finales(l, 1, 400)
        cod = resto[0]["text"] if resto and resto[0]["x0"] < X_CODIGO_EG and RE_ECONOMICO.match(resto[0]["text"]) else None
        desc_ws = resto[1:] if cod else resto
        desc = texto(desc_ws)
        if cod is None and desc.startswith("Total"):
            if nums:
                totales.append({"nivel_total": desc.replace("Total", "").strip(), "importe": nums[0]})
            continue
        if cod:
            if not nums:
                avisos.append(f"código {cod} sin importe (p. ej. descripción partida)")
            filas.append({"codigo": cod, "nivel": NIVELES.get(len(cod), f"len{len(cod)}"),
                          "descripcion": desc, "importe": nums[0] if nums else None, "top": l[0]["top"]})
        elif desc and not nums and filas:
            filas[-1]["descripcion"] += " " + desc          # descripción en dos líneas
        elif desc or nums:
            avisos.append(f"línea sin código: {texto(l)!r}")
    # una descripción partida puede llevar el importe en la segunda línea
    for i, f in enumerate(filas):
        if f["importe"] is None:
            avisos.append(f"fila sin importe: {f['codigo']} {f['descripcion']!r}")
    return filas, totales, avisos


def parsear_anexo(ls: list[list[dict]], cab: Cabecera, lim: dict, y_pie: float,
                  previo: dict | None = None) -> tuple[list[dict], list[dict], list[str], dict | None]:
    """Filas a nivel de subconcepto con su proyecto (código, denominación, municipio, isla), totales, avisos y
    el último proyecto abierto. `previo` es el proyecto que quedó abierto en la página anterior del mismo
    servicio × programa: si la página empieza por subconceptos, son de ese proyecto."""
    n_imp = lim["n_importes"]
    cuerpo = [l for l in ls if cab.y_tabla + 14 < l[0]["top"] < y_pie]
    anclas, sueltas, totales, avisos = [], [], [], []
    for l in cuerpo:
        nums, resto = numeros_finales(l, n_imp, lim["importe"] - 2)
        primero = resto[0] if resto else None
        es_cod = primero is not None and primero["x0"] < X_CODIGO
        if es_cod and RE_SUBCONCEPTO.match(primero["text"]) and not negrita(primero):
            anclas.append({"clase": "S", "linea": l, "cod": primero["text"], "resto": resto[1:], "nums": nums})
        elif es_cod and RE_PROYECTO.match(primero["text"]):
            anclas.append({"clase": "P", "linea": l, "cod": primero["text"], "resto": resto[1:], "nums": nums})
        elif texto(resto).startswith("Total"):
            totales.append({"nivel_total": texto(resto).replace("Total", "").strip(),
                            "importe": nums[-1] if nums else None,
                            "importe_anterior": nums[0] if n_imp == 2 and len(nums) == 2 else None})
        elif es_cod:
            avisos.append(f"código no reconocido {primero['text']!r} en {texto(l)!r}")
        else:
            sueltas.append(l)

    # cada línea suelta en negrita (denominación, municipio o isla partidos) va al proyecto más cercano;
    # en redonda, a la descripción del subconcepto anterior
    proyectos = [a for a in anclas if a["clase"] == "P"]
    for a in anclas:
        a["extra"] = []
    for l in sueltas:
        if all(negrita(w) for w in l) and proyectos:
            p = min(proyectos, key=lambda a: abs(top_medio(a["linea"]) - top_medio(l)))
            if abs(top_medio(p["linea"]) - top_medio(l)) > 16:
                avisos.append(f"línea suelta lejos de su proyecto: {texto(l)!r}")
            p["extra"].append(l)
        else:
            previas = [a for a in anclas if a["clase"] == "S" and top_medio(a["linea"]) < top_medio(l)]
            if previas:
                previas[-1]["extra"].append(l)
            else:
                avisos.append(f"línea suelta sin destino: {texto(l)!r}")

    def columnas(a: dict) -> dict:
        ws = sorted(a["resto"] + [w for l in a["extra"] for w in l], key=lambda w: (round(w["top"]), w["x0"]))
        # orden de lectura: por línea visual, luego por x
        ws = [w for l in lineas(ws) for w in l]
        return {"den": texto([w for w in ws if w["x0"] < lim["municipio"]]),
                "municipio": texto([w for w in ws if lim["municipio"] <= w["x0"] < lim["isla"]]),
                "isla": texto([w for w in ws if lim["isla"] <= w["x0"] < lim["importe"]])}

    filas, actual = [], previo
    for a in sorted(anclas, key=lambda a: a["linea"][0]["top"]):
        c = columnas(a)
        imp = a["nums"][-1] if a["nums"] else None
        ant = a["nums"][0] if n_imp == 2 and len(a["nums"]) == 2 else None
        if a["clase"] == "P":
            actual = {"proyecto_cod": a["cod"], "proyecto_den": c["den"], "municipio": c["municipio"],
                      "isla": c["isla"], "proyecto_importe": imp, "proyecto_importe_anterior": ant}
            if imp is None:
                avisos.append(f"proyecto {a['cod']} sin importe")
        else:
            if actual is None:
                avisos.append(f"subconcepto {a['cod']} sin proyecto en la página (¿continúa de la anterior?)")
            filas.append({**(actual or {"proyecto_cod": None, "proyecto_den": None, "municipio": None, "isla": None,
                                         "proyecto_importe": None, "proyecto_importe_anterior": None}),
                          "subconcepto": a["cod"], "subconcepto_den": c["den"], "importe": imp,
                          "importe_anterior": ant, "top": a["linea"][0]["top"]})
    return filas, totales, avisos, actual


def parsear_resumen(ls: list[list[dict]], cab: Cabecera, y_pie: float) -> tuple[list[dict], list[dict], list[str]]:
    """Programas del ente con CAP.I…CAP.IX y Total (las columnas se leen de la cabecera)."""
    filas, totales, avisos = [], [], []
    cols = None
    for l in ls:
        if l[0]["top"] >= y_pie:
            continue
        ts = [w["text"] for w in l]
        if "Cód." in ts:
            cols = [w["text"].replace("CAP.", "cap_") for w in l if w["text"].startswith("CAP.") or w["text"] == "Total"]
            continue
        if cols is None:
            continue
        nums, resto = numeros_finales(l, len(cols), 250)
        if resto and RE_PROGRAMA.match(resto[0]["text"]) and resto[0]["x0"] < 70:
            if len(nums) != len(cols):
                avisos.append(f"programa {resto[0]['text']}: {len(nums)} cifras ≠ {len(cols)} columnas")
                continue
            filas.append({"programa": resto[0]["text"], "programa_den": texto(resto[1:]), **dict(zip(cols, nums))})
        elif texto(resto).startswith("Total") and len(nums) == len(cols):
            totales.append({"nivel_total": texto(resto).replace("Total", "").strip(), **dict(zip(cols, nums))})
        elif resto and not nums and filas:
            filas[-1]["programa_den"] += " " + texto(resto)
        elif nums or resto:
            avisos.append(f"línea no reconocida: {texto(l)!r}")
    roman = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8, "IX": 9}
    ren = lambda d: {(f"cap_{roman[k[4:]]}" if k.startswith("cap_") else k.lower()): v for k, v in d.items()}
    return [ren(f) for f in filas], [ren(t) for t in totales], avisos
