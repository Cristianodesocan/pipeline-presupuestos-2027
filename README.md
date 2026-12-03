# Pipeline · Presupuestos Generales de la CAC 2027

Pipeline de análisis de los Presupuestos de Canarias 2015-2027. Diseño: `../../1. Diseño de informe /diseno_pipeline_presupuestos_2027.md` y, para la extracción, `diseno_extraccion_tomo3.md`.

**Estado (28-10-2026):**
- ✅ **1 · Extracción**: construida y validada. 15 documentos y 10 tablas cada uno (incluida 2.2 *Servicios*), con todas las puertas en verde.
- ✅ **2 · Transformación**: construida y validada.
  - Los crosswalks quedan **pendientes de revisión humana**: 11 enlaces de secciones, 7 de programas y 1 de entes.
  - La cobertura de programas comparables es del 96,9 % del importe de 2026.
- ✅ **3 · Carga**: la carga local en DuckDB y CSV está hecha. La de Supabase está **probada contra un PostgreSQL local de prueba; producción todavía no se ha cargado**.
- ✅ **4 · Análisis**: los cuatro scripts (funciones, secciones, programas, entes) escriben `ana_metricas` (141.723 filas), los insights y las tablas APA. Los CSV de la web ya tienen datos.
- ✅ **5 · Visualización**: web D3 en `5_visualizacion/` con dos pestañas: Peso (treemap, donut de capítulos, «Sigue el dinero» y composición por año) y Evolución (líneas y ranking de cambios), más un recorrido guiado de 5 claves. Lee los `viz_*.csv`.
- ✅ **Maestro** `00_maestro.py`: ejecuta todo el pipeline siguiendo el DAG de `config/pipeline.yml`. Tiene caché por fase, se detiene si falla una puerta de calidad (*fail-fast*) y guarda un log estructurado. La serie completa tarda unos 50 s, casi todo en las comprobaciones web.

## Puesta en marcha

```bash
python3 -m venv .venv.nosync && ln -s .venv.nosync .venv   # fuera de iCloud (ver nota)
.venv/bin/pip install -r requirements.txt
.venv/bin/python 00_maestro.py --paralelo        # todo el pipeline, destino local
```

> **Entorno fuera de iCloud.** El Escritorio se sincroniza con iCloud y «Optimizar almacenamiento» descargó del disco los ficheros de `.venv` (2026-11-26): `import pandas` se quedaba bloqueado sin consumir CPU. El entorno vive ahora en `.venv.nosync` (las carpetas `*.nosync` no se sincronizan) y `.venv` es un enlace a él, así que los comandos no cambian.

## Orquestador (`00_maestro.py`)

```bash
.venv/bin/python 00_maestro.py --dry-run                         # plan sin ejecutar (indica qué fases están en caché)
.venv/bin/python 00_maestro.py --pasos transformacion,analisis   # solo esas fases, en el orden del DAG
.venv/bin/python 00_maestro.py --anio 2027 --fase proyecto       # extracción incremental de un documento
.venv/bin/python 00_maestro.py --pasos analisis --solo programas
.venv/bin/python 00_maestro.py --destino ambos --confirmar-produccion   # también Supabase (producción)
.venv/bin/python 00_maestro.py --forzar --estricto               # sin cachés; los avisos de calidad también bloquean
.venv/bin/python 00_maestro.py --pasos tomo2_extraccion,tomo2    # solo el Tomo 2 (transferencias de los entes)
```

- **DAG:** `config/pipeline.yml` contiene las fases `extraccion → transformacion → carga → analisis → carga_analisis → viz → tomo2_extraccion → tomo2`, sus tareas, dependencias, entradas y salidas.
  Las dos últimas son el módulo [`tomo2_entes/`](tomo2_entes/README.md):
  - `tomo2_extraccion` descarga y extrae los Tomos 2 (acepta `--anio`, `--fase` y `--forzar`, y tiene caché por documento);
  - `tomo2` valida (V0-V9), clasifica y exporta los CSV de la dimensión Entes. Depende de `viz`, porque cuadra al euro contra `viz_capitulos.csv`. Cada tarea es un script que se lanza como subproceso con el mismo intérprete, así que sigue pudiendo ejecutarse suelto.
- **Caché por fase:**
  - **Cuándo se omite una fase:** cuando la huella SHA-256 de sus entradas (código, configuración, crosswalks validados y artefactos previos) no ha cambiado desde la última ejecución correcta y sus salidas existen.
  - **Qué cuenta en la caché:** también los parámetros (`--destino`, `--solo`, `--anio`, `--fase`).
  - **Extracción:** no se cachea a nivel de fase, porque tiene su propia caché por documento y comprueba la web.
- **Fail-fast:** si `validar_extraccion.py` o `2_transformacion/validar.py` fallan, el pipeline se detiene antes de cargar nada. En el Tomo 2 son puertas `3_validar.py`, `4_clasificar.py` y `5_exportar_viz.py`, que no escribe si no cuadra. El maestro nunca lanza una fase cuyas dependencias no tienen salidas.
- **Log:**
  - `logs/pipeline.jsonl` guarda una línea por tarea (`run_id`, script, código, duración).
  - `logs/maestro/<run_id>.log` guarda la salida completa.
- **Códigos de salida:** 0 = bien; 1 = error o puerta de calidad fallida; 2 = bien, pero con avisos. Por ejemplo, `descubrir_fuentes.py` encontró URLs nuevas que hay que revisar en `config/fuentes_propuestas.yml`.
- **Supabase:** solo se toca con `--destino supabase|ambos` y, contra producción, además con `--confirmar-produccion`.
- **No implementado:** el disparo automático desde `alerta-presupuestos-2027` (`repository_dispatch`). Requiere que este pipeline tenga su propio repositorio en GitHub.

## Extracción

Los pasos se ejecutan en este orden, siempre desde la raíz del pipeline:

```bash
.venv/bin/python 1_extraccion/descubrir_fuentes.py     # propone URLs nuevas (no descarga)
.venv/bin/python 1_extraccion/descargar_tomos.py       # catálogo → raw/ + logs/manifest.jsonl
.venv/bin/python 1_extraccion/extraer_tomo3.py         # raw/ → staging/stg_tomo3/*.parquet
.venv/bin/python 1_extraccion/validar_extraccion.py    # puertas E0-E10 → logs/validacion_extraccion.json
.venv/bin/python -m pytest tests                        # 90 tests (extracción, transformación, carga, análisis y maestro; la web se prueba en el navegador)
```

| Script | Lee | Escribe | Código de salida |
|---|---|---|---|
| `descubrir_fuentes.py` | portal web (2023+), `config/fuentes.yml` | `config/fuentes_propuestas.yml` | 2 si hay propuestas |
| `descargar_tomos.py` | `config/fuentes.yml` | `1_extraccion/raw/<año>/<fase>/tomo3_<sha8>.pdf`, `logs/manifest.jsonl` | 1 si algún documento se rechaza |
| `extraer_tomo3.py` | manifest + `config/tablas_tomo3.yml` | `1_extraccion/staging/stg_tomo3/<doc_id>.parquet` | 1 si algún documento falla |
| `validar_extraccion.py` | staging + `config/referencias_tomo3.yml` | `logs/validacion_extraccion.json` | 1 si hay errores (`--estricto`: también con avisos) |

Opciones comunes: `--anio 2027 --fase proyecto` filtra; `--forzar` ignora la caché, o el ETag en el caso de la descarga.

### Configuración

- `config/fuentes.yml` es el **catálogo canónico** de URLs y SHA-256. Los nombres de fichero no siguen ningún patrón, así que no se construyen a mano.
- `config/tablas_tomo3.yml` es la especificación declarativa de las tablas. Para añadir una tabla basta con añadir una entrada.
- `config/referencias_tomo3.yml` contiene las cifras de regresión leídas en los PDF. **No se usan las de Canarias en Datos**: tenían un error con los programas extinguidos.

### Salida tidy

Hay una fila por celda de cada tabla. Campos principales:

- `tabla`, `nivel` (`detalle` / `grupo` / `total`), `codigo`, `codigo_padre`, `ente`, `denominacion_raw`;
- `columna`, `anio_importe`, `version_importe` (`inicial` / `ajustado`), `capitulo`, `valor`, `unidad` (`eur` / `pct`);
- `perimetro` (`cac_cap_1_8` / `cac_cap_1_9` / `entes`), más la trazabilidad (`sha256`, `pagina`, `version_extractor`).

Para leer el staging desde Python:

```python
import sys; sys.path.insert(0, "1_extraccion")
from _comun.staging import leer_staging
programas = leer_staging(tabla="programas", fase="ley")
```

⚠ **No hay que sumar perímetros distintos.** Las tablas comparativas (2.1, 2.8, 2.9, 2.10, 3.1) excluyen el capítulo 9; las de capítulos (2.11, 2.14, 2.16, 3.2) lo incluyen.

### Avisos conocidos (esperados)

- **E8 · 2017:** el ajustado de 2016 en el tomo de 2017 supera en 159,2 M€ al inicial de la Ley 2016. Es un cambio de perímetro y está pendiente de investigar.
- **E5 · 2018:** «Agencia Canaria de Protección del Medio Natural» tiene otro nombre en 3.1, así que se empareja por importe.

## Transformación

Los pasos se ejecutan en este orden, siempre desde la raíz:

```bash
.venv/bin/python 2_transformacion/externos.py              # IPC, población y PIB (CSV versionado; --actualizar consulta el INE)
.venv/bin/python 2_transformacion/normalizar.py            # staging → fact_base, dim_anio, fondos_extraordinarios
.venv/bin/python 2_transformacion/crosswalks.py            # propone enlaces entre años (5 dimensiones)
.venv/bin/python 2_transformacion/construir_modelo.py      # id_estable, familias, dim_*, fact_presupuesto (+ € constantes)
.venv/bin/python 2_transformacion/retroproyectar_secciones.py   # vista de secciones en la estructura del último año
.venv/bin/python 2_transformacion/validar.py               # puertas T1-T13 → logs/validacion_transformacion.json
```

| Salida (`2_transformacion/staging/`) | Contenido |
|---|---|
| `fact_presupuesto.parquet` | Hechos en € corrientes y constantes (base 2025). Llevan `dimension`, `codigo`, `id_estable`, `familia_id`, `id_padre`, `serie_oficial` (Ley o, si no hay, Proyecto), `perimetro` y `es_fondo_extraordinario` |
| `dim_{seccion,funcion,subfuncion,programa,ente}.parquet` | Vigencia, `denominacion_std`, `familia_id`, `comparabilidad` (continua · familia · parcial · subfuncion · pendiente) y `concepto_ced` |
| `dim_anio.parquet` | IPC, deflactor, población, PIB y ventana de gobierno (`config/legislaturas.yml`) |
| `fact_seccion_estructura.parquet` | Secciones de cada año en la estructura de consejerías del último año (método de asignación por fila) |
| `fact_seccion_estructura_detalle.parquet` | El reparto de cada par (sección, programa) a la estructura del último año (`peso_reparto`). Se carga en la base: con él, `v_viz_capitulos` reparte también los capítulos |
| `fondos_extraordinarios.{parquet,csv}` | Servicios MRR / REACT-EU de la tabla 2.2 |
| `xwalk_<dim>.parquet` | Enlaces efectivos y su estado (`auto`, `validado`, `pendiente`, `rechazado`, `sin_enlace`) |

### Revisión humana de los crosswalks

1. Lee `2_transformacion/crosswalks/revision_<dim>.md`. Tiene los casos pendientes ordenados por importe y las unidades sin origen.
2. Copia la fila que quieras decidir de `xwalk_<dim>_propuesto.csv` a `xwalk_<dim>_validado.csv`. Rellena `decision=aceptar|rechazar`, `validado_por` y `validado_en`. Si quieres, corrige también `tipo_enlace`.
3. Para enlaces que el algoritmo no vio, añade la fila a mano con `decision=aceptar`.
4. Vuelve a ejecutar `crosswalks.py`, `construir_modelo.py`, `retroproyectar_secciones.py` y `validar.py`.

Los enlaces `auto` se usan salvo que se rechacen. Los que están en revisión sin decidir dejan sus series como `comparabilidad=pendiente`. Los `*_validado.csv` y `externos/externos_canarias.csv` se versionan, porque son decisiones metodológicas o datos fijados.

### Hallazgos de la transformación

- **FDCAN:** el cambio de perímetro de 2017 (+159,2 M€, aviso E8/T7) es el **Fondo de Desarrollo de Canarias** (`943A`). Aparece con el ajustado exacto.
- **Parlamento:** en 2022 los programas `911x` se funden en `912L` y salen de las secciones (pasan a la tabla de entes).
- **Fondos MRR / REACT-EU** (servicios 70-71 de la tabla 2.2): 170 M€ en 2022, 280 M€ en 2023, 378 M€ en 2024, 418 M€ en 2025 y 447 M€ en 2026. **No** se limitan a 2021-2023. La Ley 2021 no los etiqueta.
- **Retroproyección a la estructura de 2026:** el 94 % del importe se asigna sin ambigüedad (familia en una sola sección). Lo que queda sin equivalente pesa un 1,5 % en 2015 y un 0 % desde 2022.

## Carga

```bash
.venv/bin/python 3_carga/local/cargar_local.py           # DuckDB 3_carga/local/presupuestos.duckdb + espejo CSV en 3_carga/local/csv/
.venv/bin/python 3_carga/exportar_viz.py                 # vistas v_viz_* → 5_visualizacion/data/viz_*.csv
.venv/bin/python 3_carga/supabase/cargar_supabase.py --escribir-esquema   # regenera 3_carga/supabase/esquema.sql (sin conexión)
.venv/bin/python 3_carga/supabase/cargar_supabase.py --confirmar-produccion  # carga en Supabase (requiere .env)
```

- **Un solo modelo.** Tablas, tipos y claves naturales se definen en `3_carga/modelo_bd.py`, y de ahí sale el DDL de los dos destinos. Las vistas de la web están en `3_carga/vistas_viz.sql`, con un SQL común a DuckDB y PostgreSQL. `supabase/esquema.sql` se **genera**, no se edita a mano.
- **Idempotente y espejo.** Cada tabla se vuelca a una temporal, se hace `INSERT … ON CONFLICT DO UPDATE` y se borra lo que ya no está en el origen, todo en una sola transacción. Si se ejecuta dos veces, queda igual. Cada carga se anota en `carga_registro` (`run_id`, filas nuevas y borradas).
- **`--que base|analisis|todo`.** La primera pasada carga la transformación; la segunda, `ana_metricas`, cuando exista la fase 4.
- **Seguridad en Supabase:**
  - RLS activado en todas las tablas y sin políticas para `anon`/`authenticated`; solo las vistas `v_viz_*` tienen `GRANT SELECT`.
  - Contra un host que no sea localhost, la carga se niega sin `--confirmar-produccion`.
  - Credenciales en `.env`; la plantilla es `.env.example`.
  - Para exponer el esquema por la API REST, añade `presupuestos_can` a *Exposed schemas* en el panel de Supabase.
- **Probado** contra un PostgreSQL 17 local que imita los roles de Supabase. Resultados:
  - las dos pasadas son idempotentes;
  - `anon` no puede leer las tablas y sí las vistas;
  - los totales cuadran con DuckDB;
  - `viz_meta.csv` sale idéntico desde las dos fuentes.

  El test `test_postgres_rls_solo_vistas` se ejecuta si `PG_TEST_URL` apunta a un PostgreSQL de prueba en localhost.
- **`v_viz_capitulos`** (→ `viz_capitulos.csv`): presupuesto inicial por capítulos 1-9 de cada sección (orgánica y estructura), función, subfunción, ente, programa de cada ente y par (sección, programa), en euros corrientes con su deflactor. Los pares y los programas de los entes llevan el código de programa del año, que la web usa para enlazar transferencias y entes por subfunción.
- **`viz_rupturas.csv`** (lo escribe `3_carga/exportar_viz.py` desde [`config/rupturas_perimetro.yml`](config/rupturas_perimetro.yml)): cambios de perímetro dentro de una serie continua, es decir, años en que la unidad sigue siendo la misma pero entran o salen carteras. Hoy es la sección 23 en la vista orgánica: en 2016 recibe Empleo y cede Cultura y Deportes; en 2020 cede Empleo y Vivienda. El exportador falla si la serie no es continua en ese año. `viz_series.csv` lleva además `denominacion_anio` (el nombre de cada año) y `var_abs_homog` / `var_pct_homog` (la variación frente al año anterior reexpresado con la estructura nueva).
- **`viz_transferencias.csv` y `viz_transferencias_proyectos.csv`** (gráfico 3, opcionales): **no salen de este pipeline**, sino del pipeline hermano «Pipeline - transferencias a entidades» (Tomos 7 y 8), con `.venv/bin/python -I 4_carga/exportar_viz.py --destino <este repo>/5_visualizacion/data`. Son las transferencias corrientes (cap. 4) y de capital (cap. 7) por año × sección × programa × tipo de entidad receptora × naturaleza, y la lista de proyectos. El exportador se niega a escribir si su suma por (año, sección, programa, capítulo) no coincide al euro con `cap_4`/`cap_7` de `viz_capitulos.csv`; hoy cuadra en los 2.074 pares. Si faltan, la web oculta el gráfico 3. Hay que volver a exportarlos cuando cambie `viz_capitulos.csv`.
- **`viz_transferencias_entes.csv`, `viz_transferencias_entes_proyectos.csv`, `viz_entes_programas.csv`, `viz_entes_programas_serie.csv` y `viz_entes_notas.csv`** (gráficos 3 y 6 en la dimensión Entes, opcionales): **salen del módulo [`tomo2_entes/`](tomo2_entes/README.md)** (Tomo 2, 2015-2027), con `.venv/bin/python tomo2_entes/5_exportar_viz.py`.
  - Contienen las transferencias corrientes (cap. 4) y de capital (cap. 7) de los entes con presupuesto limitativo por año × ente (`id_estable`) × programa × servicio × tipo de entidad receptora × naturaleza, y la lista de proyectos con su subconcepto.
  - `viz_entes_notas.csv` lleva el trasvase del Parlamento: sección 01 hasta 2021 y ente desde 2022.
  - `viz_entes_programas.csv` da el nombre de cada programa de cada ente. Con él, la web pinta la tabla de programas del ente fijado:
    qué parte de cada programa va a los caps. 4 y 7. Un clic en un programa filtra el gráfico 3, los proyectos y el CSV; el filtro queda en la URL como `prog=312F`.
  - `viz_entes_programas_serie.csv` contiene la evolución de los programas de cada ente, con importe de caps. 1-8 de 2015 a 2027, para el **gráfico 6** de la pestaña Evolución: «¿Qué ha cambiado en los programas del ente?», con los mismos años Desde/Hasta que el gráfico 5.
    Cada programa se sigue por su código dentro del ente. Los que cambian de organismo son **trazables**: 312B del ICHH al SCS (2026), 232B del ICM al ICI (2016) y los programas del Parlamento, que hasta 2021 eran de la sección 01 de la CAC.
    Las etiquetas son: nuevo, desaparece, viene de / trasvase, fondos UE (MRR/REACT-EU), cambia de nombre e intermitente.
    La guarda comprueba que lo propio de cada ente suma, al euro, sus caps. 1-8 de `viz_capitulos.csv`.
  - Como en los Tomos 7 y 8, el exportador se niega a escribir si no cuadra al euro con `cap_4`/`cap_7` de `viz_capitulos.csv` (`dimension=ente`). Hoy cuadran los 341 pares.
  - Hay que volver a exportarlos cuando cambie `viz_capitulos.csv`.
- **`v_viz_anios`** (→ `viz_anios.csv`): población, PIB nominal, deflactor y su estatus (verificado o estimación) por año, para las medidas por habitante y % del PIB. Sale de las tablas 2.11, 2.14, 2.16 y 3.2 del Tomo. La suma de los caps. 1-8 cuadra con el importe del treemap en todas las partidas; la única diferencia es el SCS en 2021 (0,55 M€, un 0,02 %), que viene de las propias tablas 3.1 y 3.2.
- **Convenciones de `ana_metricas`.** Las vistas de la web dependen de ellas (`ventana`, `incluye_mrr`, `ruta_jerarquia`), que están al principio de `vistas_viz.sql`.
- **DuckDB 2.0.0 reemplaza cada tabla completa.** El anti-join (`NOT EXISTS`/`EXCEPT`) contra una tabla con clave primaria daba resultados erróneos dentro de una transacción de escritura: la primera carga de `ana_metricas` quedó vacía sin error. Las altas y bajas se cuentan ahora en pandas y se comprueba que se escriben todas las filas. PostgreSQL mantiene el *upsert*.

## Análisis

Cada script es independiente y lee de la carga local, o de Supabase con `--fuente supabase --confirmar-produccion`:

```bash
.venv/bin/python 4_analisis/analisis_funciones.py    # área → función → subfunción · capítulos del crecimiento · gasto social
.venv/bin/python 4_analisis/analisis_secciones.py    # vistas orgánica y estructura_<último año> · reorganización · sin MRR
.venv/bin/python 4_analisis/analisis_programas.py    # individual · familia · concepto CED · altas y bajas · calidad
.venv/bin/python 4_analisis/analisis_entes.py        # tabla 3.1 (no aditiva con la CAC) · tipos de ente · consolidación
.venv/bin/python 3_carga/local/cargar_local.py --que analisis && .venv/bin/python 3_carga/exportar_viz.py
```

**Hipótesis «el gasto social se acentúa en los presupuestos de años electorales».** La contrasta `4_analisis/analisis_hipotesis_electoral.py`:

```bash
.venv/bin/python 4_analisis/analisis_hipotesis_electoral.py   # o: 00_maestro.py --pasos analisis --solo hipotesis
```

- **Años electorales:** 2019, 2023 y 2027; se configuran en `config/analisis.yml`.
- **Tres perímetros de gasto social con perímetro estable:** la Consejería de Bienestar Social retroproyectada, la función 23 y la subfunción 231 con su desglose por programas.
- **Medida principal:** crecimiento real del gasto social **menos** el del presupuesto total.
- **Contraste:**
  - permutación exacta frente a los años no electorales;
  - cada año electoral frente a su legislatura;
  - robustez sin MRR, con Δ peso y en precios corrientes.
- **Salidas:** `4_analisis/salidas/hipotesis_electoral/`, con el informe, el CSV tidy y las tablas APA.
- **Resultado con 2015-2026:** **2019 sí** muestra una acentuación clara (mayor diferencial de la serie). **2023 no**: queda por debajo de la media de su legislatura. El efecto medio no se distingue del azar (p ≈ 0,25 con 2 casos). El informe incluye los umbrales con los que juzgar el Proyecto 2027.

**Exploración «¿qué suele pasar en los presupuestos preelectorales?».** La hace `4_analisis/analisis_preelectoral.py` (`00_maestro.py --pasos analisis --solo preelectoral`):

- **Qué recorre:** todas las partidas en cinco niveles: total, capítulos, funciones, consejerías (estructura actual), y subfunciones y programas con peso ≥ 0,5 %.
- **Medida:** la *anomalía* de cada partida, es decir, su diferencial frente al total en el año electoral menos la media de los tres presupuestos previos de su legislatura. Se acompaña del exceso en € y de una permutación exacta con *q* de Benjamini-Hochberg por nivel.
- **Salidas:** `4_analisis/salidas/preelectoral/`.
- **Resultado con 2019 y 2023:**
  - **Tamaño:** los presupuestos electorales son **más expansivos** (+7,0 % y +7,7 % real, frente al 3,5 % del resto).
  - **Composición:** no hay un desplazamiento sistemático hacia inversión.
  - **Lo que más se repite al alza:** las **transferencias a corporaciones locales** (+128 M€ acumulados) y la consejería de **Turismo y Empleo**.
  - **Lo que crece menos que el total:** sanidad y educación.
  - **Significación:** ninguna partida supera la corrección por comparaciones múltiples (q ≤ 0,10).

**Salidas:**
- `4_analisis/salidas/<dim>/` contiene `ana_<dim>.csv` (tidy, §7.1 del diseño), `insights_<dim>.md` (hallazgos con estatus) y `tablas_<dim>.xlsx` (tablas APA).
- `4_analisis/salidas/ana_<dim>.parquet` es lo que carga `3_carga`.
- `--anio-actual` limita la serie a un año (útil para comparar con informes anteriores).

**Módulos comunes:**
- `_metricas.py`: funciones **puras** de §7.2 (pesos, variaciones, homogéneas y reestructuración, ventanas, TCAC, Δ peso, elasticidad, ruptura de tendencia, HHI, volatilidad, saltos, per cápita, % PIB). Todas se calculan en corrientes y en constantes.
- `_lectura.py`: E/S y paneles.
- `_informes.py`: insights comunes y tablas APA.
- `config/analisis.yml`: áreas de gasto, secciones no departamentales, tipos de ente y umbrales.

**Notas de método:**
- **Ventana actual incompleta.** `clavijo_ii` es 2023→2026 hasta que salga 2027, y los insights lo indican. La ventana completa se llama `<primer año>_<último año>`.
- **Métricas de ventana de programas por familia.** Se calculan sobre la vista `familia`, que agrega divisiones y fusiones aceptadas.
- **Reorganizaciones de secciones por código.** Se calculan con el código y no con el `id_estable`, porque los enlaces de secciones pendientes de revisión cortan los id.
- **Estatus `estimacion`.** Lo llevan todas las métricas en constantes que tocan 2026, cuyo IPC solo tiene 9 meses. La atribución causal al gobierno (`hipotesis`) no la genera el pipeline.

**Hallazgos destacados (serie 2015-2026, ventana actual 2023→2026):**
- **Crecimiento real frente a nominal.** El total crece un 13,8 % real (22,8 % nominal), frente al 11,7 % real de 2019→2023 (8,5 % sin MRR/REACT-EU) y al 23,1 % de 2015→2019.
- **Quién gana y quién pierde peso.** Ganan Industria y Energía (+1,6 pp, programa 425A *Desarrollo Energético*), Sanidad (+1,3 pp) y Dependencia (+0,6 pp). Pierde sobre todo Educación (−1,5 pp: Infantil/Primaria y Secundaria/FP), seguida de Infraestructuras, Empleo y Agricultura.
- **Reorganización de 2024.** Nace *Universidades, Ciencia e Innovación y Cultura* con 395 M€, sobre todo de Educación (−324 M€). Presidencia recibe 156 M€ y Política Territorial, 114 M€.
- **Fondos MRR / REACT-EU.** Son el 3,8 % del total en 2025-2026.
- **Gasto social.** Las áreas 2 y 3 pesan un 70 % (74 % en 2015). Su crecimiento se canaliza sobre todo por transferencias corrientes (capítulo 4: la CAC financia al Servicio Canario de la Salud).
- **Programas nuevos.** El mayor de la legislatura es *Reconstrucción de La Palma* (929B), con 53 M€ en 2026.

## Visualización

```bash
.venv/bin/python 5_visualizacion/servir.py   # sirve en http://localhost:8027 y abre el navegador (Ctrl+C para parar)
```

Hace falta un servidor: abierta con doble clic (`file://`), el navegador no ejecuta los módulos JS ni deja leer los CSV.

**Tras tocar `css/` o `js/`, ejecuta `python 5_visualizacion/versionar.py`** antes del commit. Pone a cada fichero una versión (huella de su contenido) en `index.html`, para que el navegador no mezcle ficheros nuevos con otros de la versión anterior guardados en caché: GitHub Pages los deja guardar 10 minutos y, sin versión, la web puede quedarse sin datos o con el aspecto anterior. `tests/test_visualizacion.py` falla si se olvida. Los datos son `5_visualizacion/data/viz_*.csv`: la exportación de las vistas `v_viz_*` (`3_carga/exportar_viz.py`). La web no necesita credenciales ni conexión con Supabase. Puede publicarse tal cual en GitHub Pages o integrarse en el Hub de Canarias en Datos.

**En la web de Odesocan (Divi):** se pega [`5_visualizacion/divi/bloque-divi.html`](5_visualizacion/divi/bloque-divi.html) en un módulo Código. Es un iframe que ajusta su altura al contenido, con fondo transparente y sin pie; los pasos y los ajustes de la fila están en [`5_visualizacion/divi/README.md`](5_visualizacion/divi/README.md). `?incrustada` en la URL muestra ese aspecto fuera del iframe.

**Estructura:**
- `index.html` y `css/odesocan.css`, con la identidad ODESOCAN (Space Grotesk/Inter, paleta teal/navy, solo modo claro, cabecera clara con el logo oficial).
- `js/comun.js`: datos, formato es-ES, paleta y tooltip.
- `js/estado.js`: el estado en la URL.
- `js/treemap.js`, `js/donut.js` y `js/lineas.js`: los gráficos.
- `js/buscador.js`: buscador con lista agrupada (combobox accesible), común a las dos pestañas.
- `js/flujo.js` («Sigue el dinero»), `js/ranking.js` (¿qué ha cambiado?) y `js/recorrido.js` (recorrido guiado).
- `js/app.js`: filtros (plegables en móvil), tablas y CSV.
- `js/incrustar.js`: modo incrustado (altura, zona visible y estado compartidos con la página de Divi por `postMessage`).
- `divi/`: el bloque para Divi y sus instrucciones.
- D3 7.9.0 fijo, desde cdnjs.

**Funcionalidades:**
- **Pestañas** grandes, con icono y la pregunta que responde cada una; la activa va rellena y señala su contenido.
- **Filtros.** Van en una sola fila encima de los gráficos. Cada filtro y cada opción explican en una o dos frases qué son y qué hacen al pasar el ratón o llegar con el teclado:
  - dimensión (funciones · secciones · programas · entes);
  - vista (secciones: orgánica / estructura del último año; programas: programa / familia);
  - año, precios (corrientes / constantes 2025) y filtro de gasto social (programas, conceptos CED).
  - El estado se guarda en la URL (`#dim=programas&anio=2026…`) para compartir vistas concretas.
- **Peso.**
  - **Jerarquía:** función (Sanidad, Educación, Servicios sociales…) → subfunción; grupo → sección; función → subfunción → programa; tipo → ente.
  - **Ampliar:** clic en una función o en la cabecera de un grupo; las migas de pan permiten volver.
  - **Color por ámbito de política:** cada sección tiene su color y la función equivalente comparte el mismo (Sanidad: sección 14 y función 31). Cada programa toma el de su sección; si ninguna reúne el 75 % de su gasto, va en gris («varias secciones»). Paleta ampliada de 21 colores validada con `validate_palette.js` (pares contiguos). También se puede colorear por **Δ peso del gobierno actual** (escala divergente rojo · gris · teal centrada en 0).
  - **Tooltip:** importe, pesos, variación interanual en euros y en %, y cambio en la ventana. Las subidas van en verde con ▲ y las bajadas en rojo con ▼.
  - **Buscador:** encuentra cualquier partida y la fija. Los programas se agrupan por sección (en orden numérico) y, dentro de cada una, van en orden alfabético; un programa compartido aparece en cada sección.
  - **Sumar varias:** con el botón «Sumar varias» activado, cada clic en el gráfico 1 (o en la lista móvil) añade o quita una partida de la suma, sin fijarla ni ampliar. Bajo el treemap aparece el resumen: importe total, variación interanual (solo de las partidas comparables), % del total y % de lo visible, más una tabla con lo que aporta cada partida a la suma. El donut, «Sigue el dinero», la composición año a año (las mismas partidas en cada año) y el gráfico 3 pasan a la suma. En Funciones no se suman a la vez una función y una de sus subfunciones: la nueva sustituye a la otra y un aviso lo explica. La suma va en la URL (`suma=id1~id2`) y se vacía al cambiar de dimensión, de vista o del filtro de gasto social; un clic normal con el modo apagado vuelve a fijar una sola partida.
  - **Sigue el dinero:** bajo el donut, qué parte se gasta directamente y qué parte se transfiere (caps. 4 y 7), y qué entes con presupuesto propio gastan en las mismas subfunciones (enlace por subfunción, porque el Tomo no publica el destinatario de cada transferencia). Clic en un ente para verlo.
  - **Composición año a año:** columnas apiladas por capítulo (M€ o % del total) de la partida fijada o de lo visible; clic en una columna para ver ese año.
  - **Capítulos (donut):** reparto por capítulos 1-8 de lo que se señala (ratón), se fija (clic o buscador) o, sin selección, de todo lo visible. Cada capítulo explica en una frase qué incluye. Si más de la mitad es transferencia corriente (p. ej., Sanidad → Servicio Canario de la Salud), un aviso lo explica y lleva a la dimensión Entes. El cap. 9 se indica aparte.
- **Evolución.**
  - **Medidas:** euros, euros por habitante (población del INE), % del PIB de Canarias (euros corrientes / PIB nominal, publicado hasta 2024) o variación % interanual.
  - **¿Qué ha cambiado?** Las 10 partidas que más suben y las 10 que más bajan en euros entre dos años (por defecto, de la base del gobierno actual al último presupuesto). Clic en una barra para añadirla a las líneas.
  - **Partidas:** hasta 7, elegidas con el buscador (los programas, agrupados por sección). Cada una conserva su color al quitar otras.
  - **Contexto político:** bandas por ventana de gobierno, con la actual destacada.
  - **Honestidad de la serie:** huecos donde la serie no es comparable; tramo discontinuo si el año está en fase de Proyecto.
  - **Cambios de perímetro:** si una consejería cambia de carteras (`viz_rupturas.csv`), el tramo que cruza el cambio va punteado y lleva una marca vertical. El tooltip, el treemap y la tabla dan el nombre de cada año, y en el año del cambio el tooltip da la variación homogénea en vez de la bruta. El buscador y la etiqueta de la partida elegida muestran los nombres anteriores («antes: Empleo, Políticas Sociales y Vivienda (2016-2019)…»), y el gráfico 5 marca «Cambio de perímetro en 2020» cuando los dos años lo cruzan.
  - **Tooltip:** una cruceta con todas las series del año.
- **Recorrido guiado.** Botón en la cabecera: 5 claves (Sanidad y Educación; la Consejería que transfiere; el personal del SCS; qué ha cambiado con el gobierno actual; el gasto por habitante sin inflación). Cada clave fija una vista y la cuenta en dos frases con cifras calculadas de los datos; `#paso=N` comparte una clave concreta.
- **Accesibilidad.**
  - Vista de tabla en las dos pestañas y descarga del CSV filtrado.
  - Celdas del treemap navegables con el teclado.
  - Las etiquetas solo se pintan si caben.
  - Paleta categórica **validada** con `validate_palette.js` (contraste, daltonismo y visión normal).
  - Textos con contraste ≥ 4,5:1; cuerpo de 16 px y textos secundarios, leyendas, tablas y rótulos de los gráficos de 13-15 px; controles de 40 px (44 px en móvil).
  - **Versión móvil (< 640 px):** el treemap pasa a ser una lista de barras ordenada con nombre y peso en cada fila (en secciones y entes, las partidas bajo el encabezado de su grupo; en programas, una fila por grupo); los filtros se pliegan tras un botón que resume la selección; el ranking pone cada nombre sobre su barra; el recorrido guiado es una hoja inferior.
  - Probado en escritorio y móvil (390 px, sin desplazamiento horizontal).

**Limitación conocida:** en la vista orgánica de secciones, las series de varias consejerías empiezan en 2020 o en 2024. Es así hasta que se revisen los enlaces pendientes del crosswalk de secciones (`2_transformacion/crosswalks/revision_seccion.md`). La sección 23 (Bienestar Social) ya es continua de 2015 a 2027: el enlace 2019→2020 está validado en `xwalk_seccion_validado.csv` y sus cambios de perímetro están marcados. La vista estructura no tiene ese corte. Validar un enlace también cambia la vista estructura cuando la sección pasa a tener heredera en 2027 (método `seccion_heredera` de `retroproyectar_secciones.py`). Con la 23 solo se mueve el programa 912A (dirección política y servicios generales) de 2015-2019, unos 1-6 M€ al año: antes se repartía entre todas las consejerías de 2027 en proporción a su peso; ahora va entero a Bienestar Social.

## Auditoría de datos

`auditoria/` comprueba que lo que muestra la web es correcto, en cuatro niveles independientes. El resultado está en
`auditoria/informe_auditoria.md`: 54 comprobaciones sobre unas 170.000 cifras, sin errores y con 6 avisos explicados.

1. **Fuente.** Cada importe, peso, variación y capítulo se compara con el Tomo 3 oficial de cada año. Los PDF se leen con
   `auditoria/fuente_pdf.py`, un lector escrito aparte del extractor del pipeline.
2. **Coherencia.** Totales entre dimensiones, pesos, precios constantes, capítulos, ventanas y fases. El IPC y la población se
   contrastan con la API del INE.
3. **Cálculos de la web.** Variación en euros, por habitante, % del PIB, donut, ranking, «Sigue el dinero» y recorrido.
4. **Pantalla.** Un navegador automático lee tablas, tooltips, donut, ranking, recorrido y CSV descargado, y compara cada cifra.

```bash
.venv/bin/python auditoria/auditar_datos.py   # niveles 1-3 (~2 min; necesita los PDF en 1_extraccion/raw)
node auditoria/auditar_web.cjs                 # nivel 4 (Playwright)
.venv/bin/python auditoria/informe.py          # regenera el informe
```

El nivel 2 corre también con los tests (`tests/test_auditoria.py`): una carga que rompa algún invariante falla antes de publicarse.

## Cuando salga el Proyecto 2027

1. Ejecuta `00_maestro.py --pasos extraccion --anio 2027`: sale con código 2 y deja `config/fuentes_propuestas.yml`. Revísalo y copia la entrada a `config/fuentes.yml`. Después ejecuta `00_maestro.py --paralelo`, que equivale a los pasos 2 y 4.
2. Ejecuta `descargar_tomos.py --anio 2027 --fase proyecto`, después `extraer_tomo3.py` y por último `validar_extraccion.py`.
3. **Si falla, ha cambiado la maqueta.** Ajusta `config/tablas_tomo3.yml` o los parámetros de `_comun/tomo3.py`. Después vuelve a ejecutar toda la serie con `--forzar` y los tests.
4. Ejecuta la cadena de transformación. El Proyecto 2027 entra solo en la serie oficial, porque todavía no hay Ley. Después:
   1. Revisa `revision_<dim>.md`: aparecerán los cambios 2026 → 2027.
   2. Fija `deflactor.tasa_prevision.2027` en `config/transformacion.yml` con el cuadro macroeconómico del Tomo 4.
   3. Fija `validacion.techo_gasto_no_financiero.2027` con el límite aprobado.
   4. Ejecuta `externos.py --actualizar`.
5. Lo mismo con la Ley 2027 (`--fase ley`) a finales de diciembre. Al existir Ley, sustituye al Proyecto en la serie oficial.
