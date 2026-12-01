# Tomo 2 · Transferencias de los entes con presupuesto limitativo

Lleva a la dimensión **Entes** de la pestaña Peso el mismo análisis que ya tienen programas y secciones
(gráfico 3, «¿A quién se transfiere?»). Para cada ente › sección › servicio › programa responde a tres preguntas:

- qué parte del gasto son **transferencias corrientes** (cap. 4) y qué parte **de capital** (cap. 7);
- **a qué proyectos** van esas transferencias (anexos de transferencias corrientes y de capital);
- **a qué tipo de entidad** llegan y con qué naturaleza (subvención o transferencia), según el subconcepto
  (sociedades públicas, cabildos, ayuntamientos, empresas privadas, familias e ISFL…).

**Alcance:** Parlamento y órganos estatutarios, organismos autónomos, entidades públicas y consorcios.
Son los entes que ya están en `viz_capitulos.csv`, así que todo se cuadra al euro con el resto de la web.
Las sociedades mercantiles, las EPE, las fundaciones y los fondos (presupuesto estimativo, formato PGC,
sin programas ni subconceptos) quedan fuera.

## Fases

Cada fase acaba en un punto de control. No se pasa a la siguiente sin revisarla.

| Fase | Script | Salida | Estado |
|---|---|---|---|
| 1a · Fuentes | `1_descargar.py` | `1_extraccion/raw/<año>/<fase>/tomo2_<sha8>.pdf` + `logs/manifest.jsonl` | hecho |
| 1b · Extracción | `2_extraer.py` | `1_extraccion/staging/stg_tomo2/<doc_id>_<tabla>.parquet` + `logs/extraccion_tomo2.json` | hecho |
| 2 · Enlace y validación | `3_validar.py` | `logs/validacion_tomo2.json` (V0-V9) | hecho |
| 3 · Clasificación | `4_clasificar.py` | `stg_tomo2/clasificado_transferencias.parquet`, `revision_clasificacion.md` | hecho |
| 4 · Exportación | `5_exportar_viz.py` | `5_visualizacion/data/viz_transferencias_entes*.csv`, `viz_entes_notas.csv` | hecho |
| 5 · Web | `5_visualizacion/js/*` | gráfico 3 en la dimensión Entes + tabla de programas | hecho |

Con el orquestador, que es lo habitual: las dos fases van al final del DAG de `config/pipeline.yml`.

```bash
.venv/bin/python 00_maestro.py --pasos tomo2_extraccion,tomo2    # descarga, extracción, validación, clasificación y exportación
.venv/bin/python 00_maestro.py --pasos tomo2_extraccion --anio 2027 --fase proyecto --forzar   # repetir un documento
```

- `tomo2_extraccion` no se cachea como fase: `1_descargar.py` hace descargas condicionales y `2_extraer.py` omite los
  documentos cuyo staging ya se extrajo con el mismo código (huella de `2_extraer.py` y `t2_parseo.py`).
- `tomo2` se cachea por la huella de su código, su configuración, el staging y los CSV de la web contra los que cuadra.
- Sus tres tareas son puertas de calidad: si una falla, el maestro se detiene y no se escribe nada en la web.

Scripts sueltos, en el mismo orden:

```bash
.venv/bin/python tomo2_entes/1_descargar.py                     # 16 PDF (2015-2027, ley y proyectos)
.venv/bin/python tomo2_entes/2_extraer.py                       # ≈ 45 s por documento
.venv/bin/python tomo2_entes/2_extraer.py --anio 2018 --anio 2027
.venv/bin/python tomo2_entes/3_validar.py                      # V0-V9; sale ≠ 0 si falla una bloqueante
.venv/bin/python tomo2_entes/4_clasificar.py                   # tipo de entidad y naturaleza → revision_clasificacion.md
.venv/bin/python tomo2_entes/5_exportar_viz.py                 # CSV de la web; se niega a escribir si no cuadra (--comprobar: solo informa)
.venv/bin/python -m pytest tests/test_tomo2.py
```

## Fuentes (`config/fuentes_tomo2.yml`)

Hay 16 documentos: la ley de 2015 a 2026; el proyecto de 2027; y los proyectos de 2023, 2025 y 2026.
Los nombres de fichero no siguen una plantilla (`TOMO_2_-_2016_Organismos_Autxnomos…`, `TOMO-2-Organismos-Autonomos.pdf` en 2020…).
Las rutas salen de la carpeta de cada Tomo 3, del portal de transparencia (`presupuestos-entes/`) y del portal de 2025.

**2015** está en `2015/TOMO_2_-_2015_Organismos_Autonomos_y_otros_entes_Publicos.pdf`, con «entes» en minúscula.
El servidor distingue mayúsculas, por eso el primer sondeo, con «Entes», no lo encontró.

El validador propio del Tomo 2 comprueba la firma %PDF, el tamaño, la portada (año, fase y «TOMO 2») y que
aparezca «ESTRUCTURA ECONÓMICA DE GASTOS». El de `1_extraccion/_comun/validacion_pdf.py` no sirve aquí:
espera el índice del Tomo 3.

## Extracción (`t2_parseo.py`)

Lee por coordenadas (`pdfplumber.extract_words`, fuente incluida para distinguir la negrita).
Hay cuatro tipos de página, que se reconocen por el título **en mayúsculas**. Así se descartan el índice
y las portadillas («2.1.4. Anexo de Transferencias Corrientes»).

| Tabla de staging | Página | Grano |
|---|---|---|
| `resumen` | RESUMEN DE GASTOS POR PROGRAMAS Y CAPITULOS | ente × programa × cap_1…cap_9, total |
| `estado_gastos` | ESTRUCTURA ECONÓMICA DE GASTOS | ente × sección × servicio × programa × código económico (capítulo 1, artículo 2, concepto 3, subconcepto 5 dígitos) |
| `transf_corr` | ANEXO DE TRANSFERENCIAS CORRIENTES | … × proyecto (código, denominación, municipio, isla) × subconcepto |
| `transf_cap` | ANEXO DE OPERACIONES DE CAPITAL. TRANSFERENCIAS DE CAPITAL | lo mismo, con `importe_anterior` (t-1) e `importe` (t) |
| `totales` | todas | filas «Total Programa / Servicio / Sección / Ente» del PDF, para validar |

Detalles de la maqueta que resuelve el parser:
- **Cabecera**: el ente (en negrita) se distingue de la etiqueta «Servicio 3918 …» (en redonda) por la fuente.
  Hace falta para el Servicio Canario de la Salud y el Servicio Canario de Empleo.
- **Columnas de los anexos**: se toman de las reglas verticales de la tabla (la inmediatamente a la izquierda de
  «Municipio», «Isla» e «IMPORTE»/«PRESUPUESTO»).
- **Filas partidas**: las denominaciones, municipios o islas en dos líneas pueden quedar por encima o por debajo
  del código. Si la línea suelta va en negrita, se asigna al proyecto más cercano; si va en redonda, a la
  descripción del subconcepto anterior. Un corte con guion al final de línea se suelda («TENE-» + «RIFE»).
- **Proyecto que sigue en la página siguiente**: se arrastra por (tipo, ente, servicio, programa).

## Enlace con la web (`config/entes_tomo2.yml`, `t2_entes.py`)

Cada denominación del Tomo 2 se pasa a un código de ente (SCS, ICV, PC01…) mediante su nombre normalizado
(sin tildes ni espacios, en mayúsculas), con alias para los cambios de nombre:
- APMU: «Ag.Protección Medio Urbano y Natural» en 2016-2017, «Ag. Canaria (de) Protección del Medio Natural» desde 2018;
- RINC: «Rincon» o «Rincón».
- ICI en 2015: el Tomo 2 ya dice «Instituto Canario de Igualdad», pero la web lo tiene ese año como **ICM**
  (Instituto Canario de la Mujer, EICM_2015). `codigos_alternativos` lo resuelve: si el código no existe en la web
  ese año, se prueba el antecesor.

El `id_estable` de cada año **no se escribe a mano**: se toma de la etiqueta «Nombre (CÓDIGO)» de
`viz_treemap.csv`. Así el enlace usa exactamente los mismos ids que la web.

### Trasvase del Parlamento

Hasta 2021, el Parlamento era la **sección 01** de la CAC (programas 911A/B/E/F/O/P), y sus transferencias
ya están en `viz_transferencias.csv`. Desde 2022 es un **ente** con presupuesto propio (EPC01_2022, en el Tomo 2),
financiado por la transferencia de la **sección 08, programa 912L** (tipo PARL).

Es un **trasvase**, no gasto nuevo: el total del Parlamento en el Tomo 2 es, al euro, esa transferencia
(V9, 2022-2027). Por ejemplo, en 2027: 48.508.816 € = 47.886.503 (cap. 4) + 622.313 (cap. 7). Por eso no se
suma al gasto de la CAC. La nota vive en `config/entes_tomo2.yml` (`trasvases`): se exportará en la Fase 4
y la web la mostrará en la Fase 5.

## Validación (`3_validar.py`)

| Id | Comprobación | Tipo | Resultado (2015-2027) |
|---|---|---|---|
| V0 | Cada ente tiene `id_estable` y los entes de cada año = los de `viz_capitulos.csv` | bloqueante | 16/16 documentos |
| V1 | Estado de Gastos: subconcepto → concepto → artículo → capítulo → «Total Programa» | bloqueante | 38.492/38.492 |
| V2 | Resumen = Estado de Gastos (ente × programa × capítulo) | bloqueante | 5.176/5.176 |
| V3 | Anexo de transferencias corrientes = cap. 4 (servicio × programa y subconcepto) | bloqueante | 1.266/1.266 |
| V4 | Anexo de transferencias de capital (año t) = cap. 7 (ídem) | bloqueante | 259/259 |
| V5 | Totales impresos (Programa/Servicio/Sección/Ente) y proyecto = Σ subconceptos | bloqueante en el año t | 6.992/7.003 (las 11 restantes son t-1, informativas) |
| V6 | Cuadre externo con `viz_capitulos.csv` (ente × programa) | bloqueante en caps. 4 y 7 | 4.120/4.120 (todos los capítulos) |
| V7 | Claves únicas y ningún subconcepto sin proyecto | bloqueante | 48/48 (sin duplicados) |
| V8 | Avisos | aviso | ver abajo |
| V9 | Trasvase del Parlamento | bloqueante | 2015-2021: sección 01; 2022-2027: Tomo 2 = transferencia CAC al euro |

Avisos (V8):
- Los **proyectos 2023, 2025 y 2026** no tienen referencia en la web: solo se validan por dentro.
- Hay servicios **MRR** en 2022-2027 (ICV 4970, SCE 5070/5071, SCS 3918/395x, ATC 7271, ISTA 4571, ICI 4870). Se exportan como el resto.
- Altas, bajas y cambios de nombre: PC01 entra en 2022; ICHH sale en 2026 (su programa 312B pasa al SCS);
  APMU y RINC cambian de denominación.
- En tres proyectos del **anexo de capital**, la columna t-1 del proyecto no suma la de sus subconceptos.
  **El error está en el PDF**: el subconcepto se recodificó (78000 → 78002 en 2019; 78001 nuevo en 2027) y su t-1 sale a 0.
  Los casos son ICV 2019 (14700033, 187G0002) y SCE 2027 (237G0520). No afecta al año t, que es el que se exporta.

## Clasificación (`4_clasificar.py`, `config/clasificacion_subconceptos.yml`)

**Tipo de entidad receptora**: lo da el **concepto** económico, los 3 primeros dígitos del subconcepto.
Entre 2015 y 2027 aparecen 17 conceptos (44 subconceptos), todos con tipo asignado. Los tipos, sectores y su orden
son los de `viz_transferencias.csv`, salvo uno nuevo: **ACAC · Administración de la CAC** (concepto 410). Corresponde a
las aportaciones del ente a la propia CAC, unos 0,1 M€ al año, y no existe en los Tomos 7 y 8 porque la CAC no se
transfiere a sí misma.

**Naturaleza**: «Sin distinguir» hasta 2018. Desde 2019 se toma de la descripción («Transf.» → Transferencia,
«Subvenc.» → Subvención) y, si no basta, del último dígito del subconcepto.

**Bloquea** si hay un concepto sin tipo, una naturaleza sin resolver, un subconcepto en el anexo de otro capítulo
o filas sin `id_estable`.

**Cruce con los Tomos 7 y 8**: los códigos de proyecto no se comparten, así que se cruza por la denominación normalizada.
De 9 proyectos comunes, 6 coinciden. Los otros 3 tienen explicación:
- el proyecto del Parlamento se reparte entre dos subconceptos (ISFL y universidades);
- en El Pinar, los Tomos 7 y 8 recogen el tramo CAC → ICV y el Tomo 2 el tramo ICV → ayuntamiento;
- la Real Academia de Medicina cae en el mismo sector (FAMISFL frente a FAMISFL/FUND).

La revisión humana está en `revision_clasificacion.md`: concepto → tipo, subconceptos y naturaleza, casos dudosos
(410, 482), los 5 mayores proyectos de cada tipo, el cruce y la distribución por ente.

**Decisiones de la revisión (2026-12-01):**
1. El concepto 410 se queda como tipo nuevo **ACAC · Administración de la CAC**.
2. Las **recetas farmacéuticas del SCS** (unos 7.000 M€ entre 2015 y 2027) se quedan en **familias e ISFL**, junto al resto
   de partidas, para reflejar la realidad de la clasificación económica. La web lo explica en la nota del gráfico.

## Exportación (`5_exportar_viz.py`)

Exporta la serie que usa la web (ley 2015-2026 y proyecto 2027) a `5_visualizacion/data/`:

| Fichero | Grano | Filas |
|---|---|---|
| `viz_transferencias_entes.csv` | año × ente × programa × servicio × capítulo × tipo de entidad × naturaleza | 737 |
| `viz_transferencias_entes_proyectos.csv` | proyecto × subconcepto (con municipio e isla) | 2.087 |
| `viz_entes_notas.csv` | notas por ente (el trasvase del Parlamento) | 1 |
| `viz_entes_programas.csv` | nombre de cada programa de cada ente y año | 515 |
| `viz_entes_programas_serie.csv` | evolución de cada programa de cada ente (gráfico 6), con trazabilidad | 568 |

**Guarda**: antes de escribir comprueba, en los dos sentidos, que la suma por año × `id_estable` × programa × capítulo
coincide al euro con `cap_4`/`cap_7` de `viz_capitulos.csv`. Hoy cuadran los 341 pares. Si no cuadra, no escribe
nada y sale con código 1. La escritura es atómica.

El informe de control (consola y `logs/exportacion_tomo2.json`) da, por ente y año, los caps. 4 y 7, su % sobre el
total del ente y los 5 tipos receptores principales. Para el último año da también el desglose por servicio.

Municipios e islas se escriben como en los Tomos 7 y 8 («Varios municipios», «Provincia de Las Palmas», «La Gomera»…).
Así la web los trata igual en las dos fuentes.

## Web (dimensión Entes, pestaña Peso)

- **Gráfico 3** («¿A quién se transfiere?»): con la misma selección que el donut (el ente señalado, el fijado o todos los visibles), muestra
  los caps. 4 y 7 por tipo de entidad receptora, la lista de los proyectos de mayor importe, «Ver tabla» y «Descargar CSV».
  En Entes, la tabla y el CSV añaden las columnas Ente, Servicio y Subconcepto.
- **Programas del ente fijado**: una tabla con el total (caps. 1-8), el cap. 4, el cap. 7 y una barra con la parte transferida de cada programa.
  Un clic (o Intro) en un programa filtra el gráfico, los proyectos y el CSV a ese programa. El filtro aparece en un chip («Quitar filtro ×»)
  y se guarda en la URL (`prog=…`). Se borra al cambiar de ente o de dimensión; si el programa no existe ese año, se ignora.
- **Cuadre**: la nota dice si el total coincide con las porciones 4 y 7 del donut o, con el filtro activo, con los caps. 4 y 7 del programa.
- **Notas**:
  - el origen (Tomo 2);
  - el **trasvase del Parlamento**, desde 2022 (`viz_entes_notas.csv`);
  - en el **SCS**, cuánto de «familias e ISFL» son recetas farmacéuticas.
- Los datos son opcionales: sin estos CSV, la web oculta el gráfico 3 en Entes, igual que antes.

## Gráfico 6: evolución de los programas de cada ente (pestaña Evolución)

`serie_programas()` en `5_exportar_viz.py` genera `viz_entes_programas_serie.csv`: una fila por año × ente × programa, con el importe de los caps. 1-8.

- **Trazabilidad.** Cada programa se sigue por su código dentro del ente. Los que cambian de organismo son el mismo programa y se enlazan:
  - en el ente de destino, los años anteriores se toman del de origen (columna `fuente`) y se etiquetan (`enlace`, `nota_enlace`);
  - en el de origen, `salida` dice adónde pasa.

  | Caso | Origen | Destino | Desde | Configuración |
  |---|---|---|---|---|
  | 312B Hemodonación y Hemoterapia | ICHH | SCS | 2026 | `config/entes_tomo2.yml · enlaces_programas` |
  | 232B Igualdad | ICM | ICI | 2016 | `config/entes_tomo2.yml · enlaces_programas` |
  | 911A/B/E/F/O/P | sección 01 de la CAC | Parlamento | 2022 | `trasvases` |

  No hay más enlaces. Por ejemplo, el ACEC 323A (hasta 2021) y el 321C (desde 2022) tienen nombres distintos, así que no se tratan como el mismo programa.
- **Metadatos de cada serie:** `primer_anio`, `ultimo_anio`, `anios` (con ellos la web detecta los programas intermitentes), `renombrado` y `fondos_ue` (MRR o REACT-EU en el nombre).
- **Guarda:** las filas propias del ente (`fuente = ente`) suman, al euro, sus caps. 1-8 de `viz_capitulos.csv`. Hoy cuadran 198/198.

En la web (`js/programas_ente.js`, que dibuja con `pintarRanking`), los programas del ente se comparan entre los años Desde y Hasta del gráfico 5:
- cada uno sale como *continuo*, *nuevo*, *desaparece* o *solo entre medias*, con sus etiquetas;
- un clic en un ente del gráfico 5 lo elige para el gráfico 6, y la elección queda en la URL (`ente6=…`).
