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
| 2 · Validación | `3_validar.py` | `logs/validacion_tomo2.json` (V1-V8) | pendiente |
| 3 · Clasificación | `4_clasificar.py` | `config/clasificacion_subconceptos.yml`, `revision_clasificacion.md` | pendiente |
| 4 · Exportación | `5_exportar_viz.py` | `5_visualizacion/data/viz_transferencias_entes*.csv` | pendiente |
| 5 · Web | `5_visualizacion/js/*` | gráfico 3 en la dimensión Entes | pendiente |

```bash
.venv/bin/python tomo2_entes/1_descargar.py                     # 15 PDF (2016-2027, ley y proyectos)
.venv/bin/python tomo2_entes/2_extraer.py                       # ≈ 45 s por documento
.venv/bin/python tomo2_entes/2_extraer.py --anio 2018 --anio 2027
.venv/bin/python -m pytest tests/test_tomo2.py
```

## Fuentes (`config/fuentes_tomo2.yml`)

Hay 15 documentos: la ley de 2016 a 2026; el proyecto de 2027; y los proyectos de 2023, 2025 y 2026.
Los nombres de fichero no siguen una plantilla (`TOMO_2_-_2016_Organismos_Autxnomos…`, `TOMO-2-Organismos-Autonomos.pdf` en 2020…).
Las rutas salen de la carpeta de cada Tomo 3, del portal de transparencia (`presupuestos-entes/`) y del portal de 2025.

**2015 no está disponible**: no aparece en la galería con ningún nombre probado, y el archivo antiguo
(`dgplani/presupuestos/2015_2001/`) da 404. Si se consigue el PDF, basta con añadir su entrada al catálogo.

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
