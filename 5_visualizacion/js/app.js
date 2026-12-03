/* Orquestación: filtros (una fila, encima de todo) con ayuda emergente, pestañas, estado en la URL, buscadores,
   donut de capítulos enlazado al treemap (con «Sigue el dinero» y la composición año a año), ranking de cambios,
   recorrido guiado, tablas, CSV, filtros plegables en móvil y modo incrustado (bloque Divi). */
/* global d3 */
import { crearBuscador } from "./buscador.js";
import {
  cargarDatos, codigoFuncion, codigoSeccion, configDimension, descargarCSV, fmt, mostrarAyuda, ocultarTooltip,
  paleta, pintarTabla, sinCodigo, tono, varAbs, VARIAS,
} from "./comun.js";
import { pintarComposicion, pintarDonut, sumarCapitulos } from "./donut.js";
import { escribirEstado, estadoBase, leerEstado } from "./estado.js";
import { desplazarElemento, iniciarIncrustacion } from "./incrustar.js";
import { calcularFlujo, pintarFlujo } from "./flujo.js";
import {
  calcularEntidades, calcularProgramasEnte, esperarProyectos, pintarEntidades, pintarListaProyectos, pintarProgramasEnte,
  programaFiltrado, proyectosDe,
} from "./entidades.js";
import { candidatas, filasSeries, FORMATO_MEDIDA, MAX_SERIES, pintarLineas } from "./lineas.js";
import { calcularRanking, pintarRanking } from "./ranking.js";
import { calcularProgramasEnte6, ESTADOS, filasTooltipPrograma } from "./programas_ente.js";
import { construirPasos, pintarRecorrido } from "./recorrido.js";
import {
  filasDetalle, filasTreemap, filasVisibles, filtroSeccion, nombreFiltroSeccion, pesoEnSeccion, pintarTreemap, rutaHasta,
  zoomEfectivo,
} from "./treemap.js";

const $ = (id) => document.getElementById(id);
const estado = leerEstado();
let datos, cfg, seriesPintadas = [], senalado = null, modoComp = "eur", pasos = [];
let modoSuma = false;                          // gráfico 1: modo «Sumar varias» (no va en la URL; la suma sí, en «suma»)
let avisoSuma = { texto: "", clave: "" };     // aviso de doble conteo; solo se muestra mientras la suma sea la misma
const mayuscula = (t) => t[0].toUpperCase() + t.slice(1);
const desplazarA = (id) => requestAnimationFrame(() => desplazarElemento($(id)));
iniciarIncrustacion();

/* ---------- filtros plegables (solo se ve el botón en móvil): el botón resume la selección actual */
$("filtros-boton").addEventListener("click", () => {
  const abrir = $("filtros").classList.toggle("plegado") === false;
  $("filtros-boton").setAttribute("aria-expanded", abrir);
});
function resumirFiltros() {
  const visible = (el) => !el.closest("[hidden]");
  const partes = [...$("filtros").querySelectorAll('input[type="radio"]:checked')].filter(visible)
    .map((i) => textoPropio(i.closest("label")));
  if (visible($("anio")) && $("anio").selectedOptions[0]) partes.splice(1, 0, $("anio").selectedOptions[0].textContent);
  if ($("social").checked && visible($("social"))) partes.push("Solo gasto social");
  if (estado.tab === "peso" && cfg && filtroSeccion(cfg, estado)) partes.push(`Sección ${nombreFiltroSeccion(cfg, estado)}`);
  $("filtros-resumen").textContent = partes.join(" · ");
}

/* ---------- ayudas de los filtros: 1-2 frases al pasar el ratón o al llegar con el teclado */
const AYUDA_VISTA = {
  organica: "Cada consejería tal como se aprobó en su año: el reparto real de cada presupuesto.",
  estructura: "Proyecta hacia atrás las consejerías actuales: cuánto se destinaba cada año a lo que hoy gestiona cada una. Sirve para comparar competencias en el tiempo.",
  individual: "Cada programa por separado, con su código de ese año.",
  familia: "Une los programas que se dividieron, fusionaron o cambiaron de código, para que la serie sea comparable en el tiempo.",
};
const AYUDA_COLOR = {
  funciones: "Cada función (sanidad, educación, servicios sociales…) tiene su color: el mismo que la sección que la gestiona principalmente.",
  secciones: "Cada sección o consejería tiene su propio color. Los programas usan estos mismos colores.",
  programas: "Cada programa toma el color de la sección que lo gestiona (los mismos colores que en Secciones); gris si se reparte entre varias.",
  entes: "Cada rectángulo toma el color de su tipo de ente: organismo autónomo, entidad pública, consorcio…",
};
const textoPropio = (el) => [...el.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join("").trim();
function ayudaFiltro(e) {
  const el = e.target.closest && e.target.closest("[data-ayuda]");
  if (!el || !$("filtros").contains(el)) return;
  mostrarAyuda(e, textoPropio(el), el.dataset.ayuda, el);
}
$("filtros").addEventListener("pointerover", ayudaFiltro);
$("filtros").addEventListener("focusin", ayudaFiltro);
$("filtros").addEventListener("pointerout", (e) => {
  const desde = e.target.closest && e.target.closest("[data-ayuda]");
  if (desde && !desde.contains(e.relatedTarget)) ocultarTooltip();
});
$("filtros").addEventListener("focusout", ocultarTooltip);

/* ---------- controles */
function radio(nombre, valor) { const i = document.querySelector(`input[name="${nombre}"][value="${valor}"]`); if (i) i.checked = true; }

function prepararControles() {
  cfg = configDimension(estado.dim, datos);
  // vista
  const seg = $("seg-vista");
  seg.replaceChildren();
  $("campo-vista").hidden = !cfg.vistas;
  if (cfg.vistas) {
    if (!cfg.vistas.some(([v]) => v === estado.vista)) estado.vista = cfg.vistas[0][0];
    for (const [v, t] of cfg.vistas) {
      const l = document.createElement("label");
      l.dataset.ayuda = AYUDA_VISTA[v.startsWith("estructura") ? "estructura" : v] || "";
      const i = Object.assign(document.createElement("input"), { type: "radio", name: "vista", value: v, checked: v === estado.vista });
      l.append(i, document.createTextNode(t));
      seg.append(l);
    }
  } else estado.vista = "";
  // años disponibles para la dimensión
  const anios = [...new Set(datos.treemap.filter((d) => d.dimension === cfg.treemapDim).map((d) => d.anio))].sort((a, b) => b - a);
  if (!anios.includes(+estado.anio)) estado.anio = String(anios[0]);
  const sel = $("anio");
  sel.replaceChildren(...anios.map((a) => Object.assign(document.createElement("option"),
    { value: a, textContent: `${a}${datos.fases.get(a) === "proyecto" ? " (Proyecto)" : ""}`, selected: String(a) === estado.anio })));
  radio("dim", estado.dim); radio("precios", estado.precios); radio("color", estado.color); radio("medida", estado.medida);
  $("social").checked = estado.social === "1";
  $("campo-social").hidden = !cfg.social;
  $("ayuda-color-cat").dataset.ayuda = AYUDA_COLOR[estado.dim];
  const peso = estado.tab === "peso";
  $("campo-anio").hidden = !peso; $("campo-color").hidden = !peso; $("campo-medida").hidden = peso;
  for (const [id, activa] of [["tab-peso", peso], ["tab-evolucion", !peso]]) {
    $(id).setAttribute("aria-selected", activa); $(id).tabIndex = activa ? 0 : -1;
  }
  $("panel-peso").hidden = !peso; $("panel-evolucion").hidden = peso;
  resumirFiltros();
}

$("filtros").addEventListener("change", (e) => {
  const { name, value, checked } = e.target;
  if (name === "dim") { estado.dim = value; estado.zoom = []; estado.sel = null; estado.foco = null; estado.seccion = null; estado.prog = ""; estado.suma = []; modoSuma = false; }
  else if (name === "vista") { estado.vista = value; estado.zoom = []; estado.sel = null; estado.foco = null; estado.suma = []; }
  else if (e.target.id === "anio") estado.anio = value;
  else if (e.target.id === "social") { estado.social = checked ? "1" : "0"; estado.zoom = []; estado.sel = null; estado.foco = null; estado.suma = []; }
  else if (name) estado[name] = value;
  actualizar();
});
for (const [id, tab] of [["tab-peso", "peso"], ["tab-evolucion", "evolucion"]]) {
  $(id).addEventListener("click", () => { estado.tab = tab; actualizar(); });
  $(id).addEventListener("keydown", (e) => {
    if (e.key === "ArrowRight" || e.key === "ArrowLeft") { estado.tab = estado.tab === "peso" ? "evolucion" : "peso"; actualizar(); $(`tab-${estado.tab}`).focus(); }
  });
}
for (const [boton, tabla] of [["ver-tabla-peso", "tabla-peso"], ["ver-tabla-evo", "tabla-evo"], ["ver-tabla-entidades", "tabla-entidades"],
  ["ver-tabla-programas-6", "tabla-programas-6"]]) {
  $(boton).addEventListener("click", () => {
    const t = $(tabla); t.hidden = !t.hidden;
    $(boton).setAttribute("aria-expanded", !t.hidden); $(boton).textContent = t.hidden ? "Ver tabla" : "Ocultar tabla";
  });
}

/* ---------- textos y tablas */
const vistaNombre = () => (cfg.vistas ? cfg.vistas.find(([v]) => v === estado.vista)[1].toLowerCase() : "");
const preciosTxt = () => (estado.precios === "corrientes" ? "euros corrientes" : "euros constantes de 2025");
const idsSociales = () => new Set(datos.treemap.filter((d) => d.dimension === "programa" && d.concepto_ced).map((d) => d.id_estable));
const codigoPrograma = (t) => (/\(([0-9]{3}[A-Z])\)\s*$/.exec(t || "") || [])[1] || "";
const nombreSeccionDe = (d) => {
  const c = datos.seccionDe(d.vista, d.anio, d.id_estable);
  return c === VARIAS ? "Varias" : c ? `${c} · ${datos.nombreSeccion(c, d.anio)}` : "—";
};

const COLS_PESO = [
  { titulo: "Partida", valor: (d) => d.etiqueta },
  { titulo: "Grupo", valor: (d) => (d.dimension === "funcion" ? "" : [d.nivel_1, d.nivel_2].filter(Boolean).join(" › ")) },
  { titulo: "Importe (M€)", valor: (d) => d.importe, fmt: (v) => fmt.meur(v).replace(" M€", ""), numero: true },
  { titulo: "Peso total", valor: (d) => d.peso_total_pct, fmt: (v) => fmt.pct(v, 2), numero: true },
  { titulo: "Peso en el grupo", valor: (d) => (d.dimension === "funcion" ? null : d.peso_padre_pct), fmt: fmt.pct, numero: true },
  { titulo: "Var. interanual (M€)", valor: varAbs, fmt: (v) => fmt.meurSigno(v).replace(" M€", ""), numero: true, signo: true },
  { titulo: "Var. interanual (%)", valor: (d) => d.var_pct_interanual, fmt: fmt.var, numero: true, signo: true },
  { titulo: "Δ peso gobierno actual", valor: (d) => d.delta_peso_pp_clavijo_ii, fmt: fmt.pp, numero: true, signo: true },
  { titulo: "Comparabilidad", valor: (d) => d.comparabilidad },
];

function tituloPeso() {
  const anio = +estado.anio;
  const fase = datos.fases.get(anio) === "proyecto" ? " (Proyecto)" : "";
  const zoom = zoomEfectivo(cfg, estado);
  const vista = cfg.vistas ? ` · vista ${vistaNombre()}` : "";
  const sec = nombreFiltroSeccion(cfg, estado);
  if (cfg.capas && zoom.length) return `Peso de las subfunciones de ${zoom[zoom.length - 1]} en ${anio}${fase}`;
  return `Peso de ${cfg.art} ${cfg.unidad}${sec ? ` de ${sec}` : ""} en ${anio}${fase}${vista}`;
}

function pintarPeso() {
  const anio = +estado.anio;
  const zoom = zoomEfectivo(cfg, estado);
  $("titulo-treemap").textContent = tituloPeso();
  const pista = cfg.capas ? (zoom.length < cfg.capas.length - 1 ? " · clic en una función para ver sus subfunciones" : "")
    : (cfg.niveles.length > zoom.length ? " · clic en un grupo para ampliar" : "");
  $("sub-treemap").textContent = `${preciosTxt()[0].toUpperCase()}${preciosTxt().slice(1)} · ${estado.color === "delta"
    ? `color = cambio de peso ${datos.ventanaActual.base}→${datos.ventanaActual.fin}` : "color = " + cfg.colorNombre}${pista}`
    + (estado.dim === "entes" ? " · no aditivo con la Administración general" : "");
  ocultarTooltip();
  pintarTreemap({ contenedor: $("treemap"), leyenda: $("leyenda-peso"), migas: $("migas"), datos, cfg, estado,
    alZoom: (z) => { estado.zoom = z; senalado = null; actualizar(); },
    alSenalar: (d) => { senalado = d; pintarCapitulos(); },
    alFijar: (id) => { estado.foco = estado.foco === id ? null : id; estado.prog = ""; estado.suma = []; senalado = null; pintar(); },
    alFiltrar: filtrarSeccion, seleccion: new Set(estado.suma), modoSuma, alSumar: sumarPartida });
  pintarBarraFoco();
  pintarResumenSuma();
  const filas = filasVisibles(datos, cfg, estado).sort((a, b) => b.importe - a.importe);
  const cols = cfg.nombre === "programas" ? [...COLS_PESO.slice(0, 2), { titulo: "Sección", valor: nombreSeccionDe },
    ...COLS_PESO.slice(2, 4),
    { titulo: "Peso en su sección", valor: (d) => pesoEnSeccion(d, datos, cfg), fmt: (v) => fmt.pct(v, 2), numero: true },
    ...COLS_PESO.slice(4)] : COLS_PESO;
  pintarTabla($("tabla-peso"), cols, filas);
  const sufijo = filtroSeccion(cfg, estado) ? `_seccion_${estado.seccion}` : "";
  $("csv-peso").onclick = () => descargarCSV(`peso_${estado.dim}${sufijo}_${anio}_${estado.precios}.csv`,
    [{ titulo: "id_estable", valor: (d) => d.id_estable }, ...cols.map((c) => ({ titulo: c.titulo, valor: c.valor }))], filas);
  pintarCapitulos();
}

/** Programas: clic en una sección de la leyenda = solo sus programas en el treemap, la tabla, el CSV, el buscador, el
    donut de capítulos y su composición año a año (null = todas). Se conserva el zoom: la leyenda solo ofrece las
    secciones que se ven en él. Si la partida fijada no es de la sección, se suelta. */
function filtrarSeccion(clave) {
  estado.seccion = clave;
  senalado = null;
  if (estado.foco && !filasBuscables().some((d) => d.id_estable === estado.foco)) estado.foco = null;
  actualizar();
}

/* ---------- buscador de la pestaña Peso y partida fijada */
/** Partidas que se pueden buscar: en funciones, las funciones y sus subfunciones; si no, la capa entera (sin zoom). */
function filasBuscables() {
  if (!cfg.capas) return filasTreemap(datos, cfg, estado);
  const base = { ...estado, zoom: [] };
  const funciones = filasTreemap(datos, cfg, base);
  const subs = datos.treemap.filter((d) => d.dimension === cfg.capas[1].dim && d.vista === cfg.vistaFija && d.anio === +estado.anio
    && d.precios === estado.precios && d.id_estable !== "__total__" && d.importe > 0);
  return [...funciones, ...subs];
}

const colorSeccion = (c) => { const pal = paleta(); return configDimension("secciones", datos).colorCategoria(c, pal); };
const ordenEs = (a, b) => a.localeCompare(b, "es", { sensitivity: "base" });

function opcionesPeso(filas) {
  const anio = +estado.anio;
  if (cfg.nombre === "programas") {
    // por sección presupuestaria (orden numérico) y, dentro, por orden alfabético; un programa compartido sale en cada sección
    const out = [];
    for (const d of filas) {
      const secs = datos.seccionesDe(d.vista, d.anio, d.id_estable);
      for (const s of secs.length ? secs : [{ seccion: null }]) {
        out.push({ id: d.id_estable, fila: d, etiqueta: sinCodigo(d.etiqueta), codigo: codigoPrograma(d.etiqueta), orden: s.seccion ?? "99",
          grupo: s.seccion ? `${s.seccion} · ${datos.nombreSeccion(s.seccion, anio)}` : "Sin sección asignada",
          color: s.seccion ? colorSeccion(s.seccion) : null });
      }
    }
    return out.sort((a, b) => d3.ascending(a.orden, b.orden) || ordenEs(a.etiqueta, b.etiqueta));
  }
  if (cfg.nombre === "funciones") {
    const fun = filas.filter((d) => d.dimension === "funcion").map((d) => ({ id: d.id_estable, fila: d, etiqueta: d.etiqueta,
      codigo: codigoFuncion(d.id_estable), grupo: "Funciones", orden: "0" + codigoFuncion(d.id_estable) }));
    const sub = filas.filter((d) => d.dimension !== "funcion").map((d) => ({ id: d.id_estable, fila: d, etiqueta: d.etiqueta,
      codigo: (/^SF(\d{3})/.exec(d.id_estable) || [])[1] || "", grupo: `Subfunciones de ${d.nivel_2}`,
      orden: "1" + codigoFuncion(d.id_estable) }));
    return [...fun, ...sub].sort((a, b) => d3.ascending(a.orden, b.orden) || d3.ascending(a.codigo, b.codigo));
  }
  if (cfg.nombre === "secciones") {
    return filas.map((d) => ({ id: d.id_estable, fila: d, etiqueta: sinCodigo(d.etiqueta), codigo: codigoSeccion(d.id_estable) || "" }))
      .sort((a, b) => d3.ascending(a.codigo || "zz", b.codigo || "zz"));
  }
  return filas.map((d) => ({ id: d.id_estable, fila: d, etiqueta: d.etiqueta, grupo: d.nivel_1 || "Otros" }))
    .sort((a, b) => ordenEs(a.grupo, b.grupo) || ordenEs(a.etiqueta, b.etiqueta));
}

function pintarBarraFoco() {
  const cont = $("barra-foco");
  cont.replaceChildren();
  const filas = filasBuscables();
  crearBuscador({ contenedor: cont, opciones: opcionesPeso(filas),
    placeholder: cfg.nombre === "programas" ? "Buscar programa o sección…" : `Buscar ${cfg.singular}…`,
    etiqueta: `Buscar ${cfg.singular} y fijarlo en el gráfico de capítulos`,
    alElegir: (o) => { estado.zoom = rutaHasta(cfg, o.fila); estado.foco = o.id; estado.prog = ""; senalado = null; actualizar(); } });
  // filtro de sección activo: chip con su color y × para quitarlo (visible también con el color «Δ peso», sin leyenda de secciones)
  const sec = filtroSeccion(cfg, estado);
  if (sec) {
    const chip = document.createElement("span"); chip.className = "chip foco filtro";
    const sw = document.createElement("span"); sw.className = "sw";
    sw.style.background = sec === "sin" ? paleta().otro : colorSeccion(sec);
    const t = document.createElement("span"); t.className = "t"; t.textContent = `Sección: ${nombreFiltroSeccion(cfg, estado)}`;
    const x = document.createElement("button"); x.type = "button"; x.textContent = "×";
    x.setAttribute("aria-label", "Quitar el filtro de sección y ver todos los programas");
    x.addEventListener("click", () => filtrarSeccion(null));
    chip.append(sw, t, x);
    cont.append(chip);
  }
  // «Sumar varias»: con el modo activado, cada clic en el gráfico añade o quita la partida de la suma
  const bSuma = Object.assign(document.createElement("button"), { type: "button",
    className: `btn btn-suma${modoSuma ? " activo" : ""}`, textContent: modoSuma ? "✓ Sumando: clic para terminar" : "Sumar varias" });
  bSuma.setAttribute("aria-pressed", modoSuma);
  bSuma.title = modoSuma ? "Termina el modo suma (la suma se mantiene)" : "Activa el modo suma: cada clic en el gráfico añade o quita una partida";
  bSuma.addEventListener("click", () => {
    modoSuma = !modoSuma;
    if (modoSuma && estado.foco && !estado.suma.length) { estado.suma = [estado.foco]; estado.foco = null; }   // la fijada abre la suma
    senalado = null; pintar();
  });
  cont.append(bSuma);
  if (estado.suma.length) {
    const porId = new Map(filas.map((d) => [d.id_estable, d]));
    for (const id of estado.suma) {
      const d = porId.get(id);
      const chip = document.createElement("span"); chip.className = "chip foco suma";
      const tx = document.createElement("span"); tx.className = "t"; tx.textContent = d ? d.etiqueta : `${id} (no está en ${estado.anio})`;
      const x = document.createElement("button"); x.type = "button"; x.textContent = "×";
      x.setAttribute("aria-label", `Quitar ${d ? d.etiqueta : id} de la suma`);
      x.addEventListener("click", () => { estado.suma = estado.suma.filter((s) => s !== id); pintar(); });
      chip.append(tx, x);
      cont.append(chip);
    }
    const vaciar = Object.assign(document.createElement("button"), { type: "button", className: "btn btn-vaciar", textContent: "Vaciar suma" });
    vaciar.addEventListener("click", () => { estado.suma = []; pintar(); });
    cont.append(vaciar);
    return;
  }
  const fijada = estado.foco && filas.find((d) => d.id_estable === estado.foco);
  if (fijada) {
    const chip = document.createElement("span"); chip.className = "chip foco";
    const t = document.createElement("span"); t.className = "t"; t.textContent = `Fijado: ${fijada.etiqueta}`;
    const x = document.createElement("button"); x.type = "button"; x.textContent = "×";
    x.setAttribute("aria-label", `Quitar ${fijada.etiqueta} del gráfico de capítulos`);
    x.addEventListener("click", () => { estado.foco = null; estado.prog = ""; pintar(); });
    chip.append(t, x);
    cont.append(chip);
  } else {
    const p = document.createElement("span"); p.className = "pista";
    p.textContent = "o haz clic en un rectángulo para ver su reparto por capítulos";
    cont.append(p);
  }
}

/* ---------- gráfico 1, «Sumar varias»: suma de partidas elegidas (absoluta y relativa) */
/** Filas del año de las partidas de la suma, en su orden, y las que no están este año (o fuera del filtro). */
function filasSuma() {
  const porId = new Map(filasBuscables().map((d) => [d.id_estable, d]));
  return { filas: estado.suma.map((id) => porId.get(id)).filter(Boolean), faltan: estado.suma.filter((id) => !porId.has(id)) };
}

/** Añade o quita una partida. En Funciones no se suma a la vez una función y una de sus subfunciones (doble conteo). */
function sumarPartida(id) {
  let aviso = "";
  if (estado.suma.includes(id)) estado.suma = estado.suma.filter((s) => s !== id);
  else {
    const filas = filasBuscables();
    const d = filas.find((x) => x.id_estable === id);
    if (d && cfg.capas) {
      const campo = cfg.capas[1].campo, esSub = d.dimension === cfg.capas[1].dim;
      const choca = (x) => (esSub ? x.dimension === cfg.capas[0].dim && x.etiqueta === d[campo]
        : x.dimension === cfg.capas[1].dim && x[campo] === d.etiqueta);
      const fuera = filas.filter((x) => estado.suma.includes(x.id_estable) && choca(x));
      if (fuera.length) {
        estado.suma = estado.suma.filter((s) => !fuera.some((x) => x.id_estable === s));
        aviso = `Se ha quitado ${fuera.map((x) => x.etiqueta).join(", ")}: ${esSub ? "es la función que contiene" : "está dentro de"} `
          + `${d.etiqueta}, y sumar las dos contaría dos veces el mismo gasto.`;
      }
    }
    estado.suma = [...estado.suma, id];
  }
  avisoSuma = { texto: aviso, clave: estado.suma.join("~") };
  estado.foco = null; estado.prog = ""; senalado = null;
  pintar();
}

function pintarResumenSuma() {
  const cont = $("suma-peso");
  cont.replaceChildren();
  cont.hidden = !estado.suma.length;
  if (cont.hidden) return;
  const { filas, faltan } = filasSuma();
  const total = d3.sum(filas, (d) => d.importe);
  const conVar = filas.filter((d) => varAbs(d) != null);
  const va = d3.sum(conVar, (d) => varAbs(d));
  const baseVar = d3.sum(conVar, (d) => d.importe) - va;
  const pesoTotal = d3.sum(filas, (d) => d.peso_total_pct || 0);
  const visibles = filasVisibles(datos, cfg, estado);
  const todasVisibles = filas.every((d) => visibles.some((v) => v.id_estable === d.id_estable));
  const totalVisible = d3.sum(visibles, (d) => d.importe);
  const h = document.createElement("h3");
  if (!filas.length) {
    h.textContent = `Ninguna de las partidas sumadas está en ${estado.anio}`;
    const p = document.createElement("p"); p.className = "nota-caps";
    p.textContent = `Las ${faltan.length} partida(s) de la suma no existen este año${filtroSeccion(cfg, estado) ? " o quedan fuera del filtro de sección" : ""}. `
      + "Cambia de año para verlas o vacía la suma; la composición por años del gráfico 2 sí las sigue.";
    cont.append(h, p);
    return;
  }
  h.textContent = `Suma de ${filas.length} ${filas.length === 1 ? cfg.singular : cfg.unidad} en ${estado.anio}`;
  const cifras = document.createElement("div"); cifras.className = "suma-cifras";
  const dato = (k, v, signo) => {
    const s = document.createElement("span");
    const b = document.createElement("b"); b.textContent = v; if (signo) b.className = signo;
    s.append(b, document.createTextNode(` ${k}`)); cifras.append(s);
  };
  dato(preciosTxt(), fmt.meur(total));
  dato(`(${fmt.var(baseVar > 0 ? (100 * va) / baseVar : null)}) frente a ${+estado.anio - 1}`, fmt.meurSigno(va), tono(va));
  dato(`del total de ${cfg.art} ${cfg.unidad}`, fmt.pct(pesoTotal, 2));
  if (todasVisibles && totalVisible > 0 && filas.length) dato("de lo visible en el gráfico", fmt.pct((100 * total) / totalVisible, 2));
  const tabla = document.createElement("table"); tabla.className = "tabla-suma";
  const cab = tabla.createTHead().insertRow();
  for (const [tt, n] of [["Partida", false], ["Importe", true], ["% del total", true], ["Parte de la suma", false]]) {
    const th = document.createElement("th"); th.scope = "col"; th.textContent = tt; if (n) th.className = "n"; cab.append(th);
  }
  const tb = tabla.createTBody();
  for (const d of [...filas].sort((a, b) => b.importe - a.importe)) {
    const tr = tb.insertRow();
    tr.insertCell().textContent = d.etiqueta;
    for (const v of [fmt.meur(d.importe), fmt.pct(d.peso_total_pct, 2)]) { const td = tr.insertCell(); td.className = "n"; td.textContent = v; }
    const td = tr.insertCell();
    const parte = total > 0 ? (100 * d.importe) / total : 0;
    const barra = document.createElement("span"); barra.className = "barra-prog"; barra.setAttribute("aria-hidden", "true");
    const s = document.createElement("span"); s.style.width = `${Math.max(1, parte)}%`; s.style.background = paleta().series[0];
    barra.append(s);
    const txt = document.createElement("span"); txt.className = "pct-prog"; txt.textContent = fmt.pct(parte);
    td.append(barra, txt);
  }
  const notas = [];
  if (avisoSuma.texto && avisoSuma.clave === estado.suma.join("~")) notas.push(avisoSuma.texto);
  if (conVar.length < filas.length) notas.push(`La variación interanual deja fuera ${filas.length - conVar.length} partida(s) sin dato comparable con ${+estado.anio - 1}.`);
  if (faltan.length) notas.push(`${faltan.length} partida(s) de la suma no están en ${estado.anio}${filtroSeccion(cfg, estado) ? " o quedan fuera del filtro de sección" : ""}: no se suman.`);
  if (estado.dim === "entes") notas.push("Los entes no se suman a la Administración general: se financian con sus transferencias.");
  notas.push(modoSuma ? "Modo suma activado: clic en el gráfico para añadir o quitar partidas." : "Los gráficos 2 y 3 muestran esta suma.");
  const nota = document.createElement("p"); nota.className = "nota-caps"; nota.textContent = notas.join(" ");
  cont.append(h, cifras, tabla, nota);
}

/* ---------- donut de capítulos: lo señalado (ratón) › lo fijado (clic o buscador) › todo lo visible */
function pintarCapitulos() {
  if (!datos || estado.tab !== "peso") return;
  const card = $("card-capitulos");
  card.hidden = !datos.hayCapitulos;
  if (!datos.hayCapitulos) return;
  const visibles = filasVisibles(datos, cfg, estado);
  const enSuma = estado.suma.length ? filasSuma().filas : [];
  const suma = enSuma.length ? enSuma : null;          // «Sumar varias»: manda sobre lo señalado y lo fijado (si alguna existe este año)
  const fijada = !suma && estado.foco && filasBuscables().find((d) => d.id_estable === estado.foco);
  const objeto = suma ? null : senalado || fijada || null;
  const filas = suma || (objeto ? [objeto] : visibles);
  const zoom = zoomEfectivo(cfg, estado);
  const sec = nombreFiltroSeccion(cfg, estado);
  const social = cfg.social && estado.social === "1";
  const nombre = suma ? `la suma de ${suma.length} ${suma.length === 1 ? cfg.singular : cfg.unidad}`
    : objeto ? objeto.etiqueta
    : zoom.length ? zoom[zoom.length - 1] + (sec ? ` (programas de ${sec})` : "")
      : sec ? `los programas${social ? " de gasto social" : ""} de ${sec}`
        : social ? "los programas de gasto social"
          : `${cfg.art === "los" ? "todos los" : "todas las"} ${cfg.unidad}`;
  $("titulo-donut").textContent = `¿En qué tipo de gasto? Capítulos de ${nombre}`;
  const anio = +estado.anio;
  $("sub-donut").textContent = `${anio}${datos.fases.get(anio) === "proyecto" ? " (Proyecto)" : ""} · ${preciosTxt()} · `
    + (suma ? "partidas elegidas con «Sumar varias» (× arriba para quitarlas)"
      : senalado ? "partida señalada" : fijada ? "partida fijada (× arriba para quitarla)" : `suma de ${visibles.length} partidas visibles`);
  const ficha = $("ficha-donut");
  ficha.replaceChildren();
  if (objeto) {
    for (const [k, v, , signo] of filasDetalle(objeto, datos, cfg, estado).filter(([k]) => /^(Importe|Peso sobre|Peso en su sección|Peso en «Varias|Var\. interanual|Sección)/.test(k))) {
      const s = document.createElement("span"); s.append(document.createTextNode(`${k}: `));
      const b = document.createElement("b"); b.textContent = signo ? `${signo === "pos" ? "▲" : "▼"} ${v}` : v;
      if (signo) b.className = signo;
      s.append(b); ficha.append(s);
    }
  } else {
    const total = d3.sum(filas, (d) => d.importe), va = d3.sum(filas, (d) => varAbs(d) || 0);
    for (const [k, v, signo] of [["Importe", fmt.meur(total)], ["Var. interanual de las partidas comparables", fmt.meurSigno(va), tono(va)]]) {
      const s = document.createElement("span"); s.append(document.createTextNode(`${k}: `));
      const b = document.createElement("b"); b.textContent = signo ? `${signo === "pos" ? "▲" : "▼"} ${v}` : v;
      if (signo) b.className = signo;
      s.append(b); ficha.append(s);
    }
  }
  const { caps, faltan } = sumarCapitulos(datos, cfg, estado, filas);
  const { cuota4 } = pintarDonut({ contenedor: $("donut"), nota: $("nota-donut"), caps, faltan, n: filas.length });
  // si el desglose por capítulos no suma exactamente el importe de la tabla resumen, se dice (pasa en el propio Tomo:
  // SCS 2021, tablas 3.1 y 3.2); el treemap usa la tabla resumen y el donut, la de capítulos
  const sumaCaps = [1, 2, 3, 4, 6, 7, 8].reduce((s, k) => s + (caps[k] || 0), 0), importe = d3.sum(filas, (d) => d.importe);
  if (!faltan && sumaCaps > 0 && Math.abs(sumaCaps - importe) > 1000) {
    $("nota-donut").textContent += ` El desglose por capítulos del Tomo suma ${fmt.meur(sumaCaps)}, ${fmt.meurSigno(sumaCaps - importe)} `
      + `frente al importe de su tabla resumen (${fmt.meur(importe)}): la diferencia está en el propio documento oficial.`;
  }
  // sigue el dinero: transferencias → entes que gastan en las mismas subfunciones
  const flujo = calcularFlujo(datos, cfg, estado, filas);
  const verFlujo = !!(flujo && flujo.transf >= 1e6 && flujo.entes.length);
  $("bloque-flujo").hidden = !verFlujo;
  if (verFlujo) {
    pintarFlujo({ contenedor: $("flujo"), flujo, caps, nombre: mayuscula(nombre), datos, alIrAEnte: irAEnte });
    $("nota-flujo").textContent = "Enlace por subfunción: el Tomo 3 no publica a quién va cada transferencia. Se muestran los entes con "
      + "presupuesto propio que gastan en las mismas subfunciones; tienen además otros ingresos (Estado, fondos europeos, tasas), "
      + "por eso sus importes no coinciden con lo transferido. Clic en un ente para verlo completo."
      + (flujo.otrosEntes > 0.5e6 ? ` Otros entes de esas subfunciones suman ${fmt.meur(flujo.otrosEntes)}.` : "")
      + (datos.hayTransferencias ? " A quién va realmente cada transferencia, por tipo de entidad (Tomos 7 y 8), está en el gráfico 3." : "");
  }
  avisoTransferencias(verFlujo ? 0 : cuota4, objeto);
  pintarComposicionAnual(objeto);
  pintarTransferencias(filas, nombre, caps);
}

/* ---------- gráfico 3: ¿a quién se transfiere? (Tomos 7 y 8; en Entes, Tomo 2; misma selección que el donut) */
let turnoEntidades = 0;
const COL_IMPORTE = { titulo: "Importe (M€)", valor: (p) => p.valor, fmt: (v) => fmt.meur(v).replace(" M€", ""), numero: true,
  completo: (v) => `${fmt.entero(v)} €` };
const COLS_PROYECTOS = (tipos) => [
  { titulo: "Proyecto", valor: (p) => p.proyecto_den },
  { titulo: "Código", valor: (p) => p.proyecto_cod },
  { titulo: "Tipo de entidad", valor: (p) => (tipos.get(p.tipo_entidad_id) || {}).tipo || p.tipo_entidad_id },
  { titulo: "Sector", valor: (p) => (tipos.get(p.tipo_entidad_id) || {}).sector || "" },
  { titulo: "Naturaleza", valor: (p) => p.naturaleza },
  { titulo: "Cap.", valor: (p) => p.capitulo },
  { titulo: "Sección", valor: (p) => p.seccion },
  { titulo: "Programa", valor: (p) => p.programa },
  { titulo: "Municipio", valor: (p) => p.municipio },
  { titulo: "Isla", valor: (p) => p.isla },
  COL_IMPORTE,
];
// Entes (Tomo 2): en lugar de la sección, el ente y su servicio; y el subconcepto, que dice el tipo de receptor
const COLS_PROYECTOS_ENTES = (tipos) => [
  ...COLS_PROYECTOS(tipos).slice(0, 6),
  { titulo: "Ente", valor: (p) => sinCodigo(datos.nombreEnte(p.id_estable)) },
  { titulo: "Servicio", valor: (p) => p.servicio },
  { titulo: "Programa", valor: (p) => p.programa },
  { titulo: "Subconcepto", valor: (p) => `${p.subconcepto} · ${p.subconcepto_den}` },
  { titulo: "Municipio", valor: (p) => p.municipio },
  { titulo: "Isla", valor: (p) => p.isla },
  COL_IMPORTE,
];
const ID_SCS = "ESCS_2015";

function pintarTransferencias(filas, nombre, caps) {
  const card = $("card-entidades");
  const enEntes = cfg.nombre === "entes";
  card.hidden = enEntes ? !datos.hayTransferenciasEntes : !datos.hayTransferencias;
  if (card.hidden) return;
  const turno = ++turnoEntidades;
  const anio = +estado.anio;

  // Entes: con un ente fijado, sus programas (qué parte de cada uno se transfiere) y el filtro a uno de ellos
  const ente = enEntes && filas.length === 1 ? filas[0] : null;
  const fijado = !!(ente && ente.id_estable === estado.foco);
  const programas = fijado ? calcularProgramasEnte(datos, estado, ente.id_estable) : [];
  if (estado.prog && fijado && !programas.some((p) => p.programa === estado.prog && p.c4 + p.c7 > 0)) {
    estado.prog = ""; escribirEstado(estado);                      // el programa no existe (o no transfiere) este año
  }
  const prog = enEntes ? programaFiltrado(estado, filas) : null;
  const progFila = prog && programas.find((p) => p.programa === prog);
  pintarBloqueProgramas(enEntes, ente, fijado, programas, prog);

  $("titulo-entidades").textContent = `¿A quién se transfiere? ${mayuscula(nombre)}${prog ? ` · programa ${prog}` : ""}`;
  $("sub-entidades").textContent = `${anio}${datos.fases.get(anio) === "proyecto" ? " (Proyecto)" : ""} · ${preciosTxt()} · `
    + "caps. 4 y 7 por tipo de entidad receptora" + (enEntes ? " · Tomo 2" : "");
  const res = calcularEntidades(datos, cfg, estado, filas);
  const lienzo = $("entidades"), tablaProy = $("tabla-entidades");
  if (!res) {        // secciones en vista estructura: los programas se reparten entre consejerías y no se siguen
    for (const id of ["leyenda-entidades", "lista-proyectos"]) $(id).replaceChildren();
    tablaProy.replaceChildren();
    $("titulo-proyectos").hidden = true;
    $("nota-entidades").textContent = "";
    lienzo.replaceChildren(Object.assign(document.createElement("p"), { className: "cargando",
      textContent: "En la vista Estructura cada sección reúne programas de varias consejerías: cambia a la vista Orgánica para ver a quién transfiere cada una." }));
    $("csv-entidades").onclick = null;
    return;
  }
  pintarEntidades({ contenedor: lienzo, leyenda: $("leyenda-entidades"), nota: $("nota-entidades"),
    lista: $("lista-proyectos"), tituloLista: $("titulo-proyectos"), res, nombre: mayuscula(nombre),
    capsDonut: progFila ? { 4: progFila.c4, 7: progFila.c7 } : caps,
    refCuadre: progFila ? `los caps. 4 y 7 del programa ${prog}` : "las porciones 4 y 7 del gráfico 2" });
  if (enEntes) {
    const extra = [" Fuente en Entes: anexos de transferencias corrientes y de capital del Tomo 2 de cada organismo."];
    for (const f of filas) for (const n of datos.notasEnte(f.id_estable, anio)) extra.push(` ${n.nota}`);
    $("nota-entidades").textContent += extra.join("");
  }
  if (!res.tipos.length) { tablaProy.replaceChildren(); $("csv-entidades").onclick = null; return; }
  const fuente = enEntes ? datos.transferenciasEnteDe(anio) : datos.transferenciasDe(anio);
  const tipos = new Map(fuente.map((t) => [t.tipo_entidad_id, { tipo: t.tipo_entidad, sector: t.sector }]));
  const nombresTipo = new Map([...tipos].map(([k, v]) => [k, v.tipo]));
  const pintarProyectos = () => {
    if (turno !== turnoEntidades) return true;          // la selección ha cambiado mientras se cargaban
    const proys = proyectosDe(datos, cfg, estado, filas);
    pintarListaProyectos({ lista: $("lista-proyectos"), titulo: $("titulo-proyectos"), filas: proys, nombresTipo, total: res.total });
    if (!proys) return false;
    const cols = (enEntes ? COLS_PROYECTOS_ENTES : COLS_PROYECTOS)(tipos);
    pintarTabla(tablaProy, cols, proys);
    // SCS: las recetas farmacéuticas son casi todo «familias e ISFL» (se dejan ahí, como en la clasificación económica)
    const recetas = enEntes && filas.some((f) => f.id_estable === ID_SCS)
      ? d3.sum(proys.filter((p) => p.id_estable === ID_SCS && /RECETAS/i.test(p.proyecto_den)), (p) => p.valor) : 0;
    if (recetas > 0) {
      const famisfl = (res.tipos.find((o) => o.id === "FAMISFL") || {}).total || 0;
      const casiTodo = famisfl > 0 && recetas / famisfl > 0.995;
      $("nota-entidades").textContent += ` En el Servicio Canario de la Salud, ${fmt.meur(recetas)}`
        + (casiTodo ? " (todo lo que va a familias e instituciones sin fines de lucro)"
          : famisfl > 0 ? ` de los ${fmt.meur(famisfl)} que van a familias e instituciones sin fines de lucro` : "")
        + " son recetas farmacéuticas: la clasificación económica las cuenta como transferencias a familias.";
    }
    const sufijo = enEntes ? `_${ente ? ente.id_estable : "todos"}${prog ? `_${prog}` : ""}`
      : filtroSeccion(cfg, estado) ? `_seccion_${estado.seccion}` : "";
    $("csv-entidades").onclick = () => descargarCSV(`transferencias_${estado.dim}${sufijo}_${anio}_${estado.precios}.csv`,
      [...cols.slice(0, -1).map((c) => ({ titulo: c.titulo, valor: c.valor })), { titulo: "Importe (€)", valor: (p) => Math.round(p.valor) }], proys);
    return true;
  };
  if (!pintarProyectos()) esperarProyectos(datos, cfg).then(pintarProyectos);   // 1.ª vez: se piden los proyectos
}

/** Entes: tabla de programas del ente fijado (qué parte de cada uno se transfiere); clic = filtrar el gráfico 3. */
function pintarBloqueProgramas(enEntes, ente, fijado, programas, prog) {
  const bloque = $("bloque-programas-ente");
  bloque.hidden = !enEntes;
  if (!enEntes) return;
  const chip = $("filtro-programa"), cont = $("programas-ente"), pista = $("pista-programas-ente");
  chip.replaceChildren();
  chip.hidden = !prog;
  if (!fijado) {
    $("titulo-programas-ente").textContent = "Programas del ente";
    pista.textContent = ente ? "Fija este ente (clic en el gráfico 1) para ver qué parte de cada uno de sus programas se transfiere."
      : "Fija un ente (clic en el gráfico 1 o búsqueda) para ver qué parte de cada uno de sus programas se transfiere y filtrar este gráfico a uno de ellos.";
    cont.replaceChildren();
    return;
  }
  $("titulo-programas-ente").textContent = `Programas de ${sinCodigo(ente.etiqueta)}: qué parte se transfiere`;
  pista.textContent = `${programas.length} programas en ${estado.anio}. Total = caps. 1-8 de cada programa; la barra es la parte que va a `
    + "transferencias corrientes (cap. 4) y de capital (cap. 7). Clic en un programa para ver solo sus transferencias.";
  if (prog) {
    const t = document.createElement("span"); t.textContent = `Filtrado al programa ${prog}`;
    const b = Object.assign(document.createElement("button"), { type: "button", className: "btn", textContent: "Quitar filtro ×" });
    b.addEventListener("click", () => elegirPrograma(null));
    chip.append(t, b);
  }
  pintarProgramasEnte({ contenedor: cont, filas: programas, activo: prog, alElegir: elegirPrograma });
}
function elegirPrograma(prog) {
  estado.prog = prog || "";
  escribirEstado(estado);
  pintarCapitulos();
  if (prog) desplazarA("card-entidades");
}

function irAEnte(id) {
  Object.assign(estado, { dim: "entes", zoom: [], sel: null, foco: id || null, prog: "" });
  senalado = null; actualizar(); desplazarA("card-capitulos");
}

/** Composición por capítulos en cada año: de la partida señalada o fijada, o de lo visible con los mismos filtros. */
function pintarComposicionAnual(objeto) {
  const vista = cfg.vistas ? estado.vista : cfg.vistaFija;
  const suma = estado.suma.length ? new Set(estado.suma) : null;
  const serie = datos.anios.map((a) => {
    if (objeto) return { anio: a, caps: datos.capitulos(cfg.capDim(objeto), vista, a, objeto.id_estable, estado.precios) };
    if (suma) {          // «Sumar varias»: las mismas partidas (id estable) en cada año
      const e = { ...estado, anio: String(a), zoom: [] };
      const base = cfg.capas ? [...filasTreemap(datos, cfg, e), ...datos.treemap.filter((d) => d.dimension === cfg.capas[1].dim
        && d.vista === cfg.vistaFija && d.anio === a && d.precios === estado.precios && d.importe > 0)] : filasTreemap(datos, cfg, e);
      const filas = base.filter((d) => suma.has(d.id_estable));
      return { anio: a, caps: filas.length ? sumarCapitulos(datos, cfg, estado, filas).caps : null };
    }
    const filas = filasVisibles(datos, cfg, { ...estado, anio: String(a) });
    return { anio: a, caps: filas.length ? sumarCapitulos(datos, cfg, estado, filas).caps : null };
  });
  pintarComposicion({ contenedor: $("composicion"), serie, anioSel: +estado.anio, modo: modoComp, fases: datos.fases,
    alElegirAnio: (a) => { estado.anio = String(a); senalado = null; actualizar(); } });
  $("nota-composicion").textContent = `${preciosTxt()[0].toUpperCase()}${preciosTxt().slice(1)} · caps. 1-8 · * Proyecto · `
    + (objeto ? "misma partida en cada año (huecos: años sin ella)"
      : estado.suma.length ? "las mismas partidas sumadas en cada año (huecos: años sin ninguna)"
      : "suma de lo visible en cada año, con los mismos filtros"
      + (!objeto && filtroSeccion(cfg, estado) ? " (en cada año, los programas que esa sección gestiona ese año)" : ""))
    + " · clic en una columna para ver ese año.";
}
document.querySelectorAll('input[name="comp"]').forEach((i) => i.addEventListener("change", (e) => {
  modoComp = e.target.value; pintarCapitulos();
}));

/** Si más de la mitad es transferencia corriente (cap. 4), el gasto final lo hace otro: lo más frecuente, un organismo
    autónomo como el Servicio Canario de la Salud. Se explica y se ofrece ir a la dimensión Entes. */
const ENTE_POR_AMBITO = { 14: "ESCS_2015", 31: "ESCS_2015", 16: "ESCE_2015", 24: "ESCE_2015" };
function avisoTransferencias(cuota4, objeto) {
  const aviso = $("aviso-donut");
  aviso.replaceChildren();
  aviso.hidden = !(estado.dim !== "entes" && cuota4 > 0.5);
  if (aviso.hidden) return;
  const ambito = objeto && (cfg.nombre === "funciones" ? codigoFuncion(objeto.id_estable)
    : cfg.nombre === "secciones" ? codigoSeccion(objeto.id_estable) : null);
  const ente = ENTE_POR_AMBITO[ambito];
  const t = document.createElement("span");
  t.textContent = `El ${fmt.pct(100 * cuota4)} es transferencia corriente (cap. 4): dinero que se entrega para que lo gasten otros, `
    + (ente === "ESCS_2015" ? "aquí sobre todo el Servicio Canario de la Salud, que lo dedica en su mayor parte a personal."
      : "como el Servicio Canario de la Salud, el Servicio Canario de Empleo, cabildos, ayuntamientos, familias o empresas.")
    + " El reparto final de los organismos con presupuesto propio se ve en la dimensión Entes.";
  const b = Object.assign(document.createElement("button"), { type: "button", className: "btn", textContent: "Ver en Entes →" });
  b.addEventListener("click", () => {
    irAEnte(ente);
  });
  aviso.append(t, b);
}

/* ---------- pestaña Evolución */
function pintarEvolucion() {
  const soc = idsSociales();
  const cands = candidatas(datos, cfg, estado, soc);
  const validos = new Set(cands.map((c) => c.id));
  if (!estado.sel || !estado.sel.some((id) => id && validos.has(id))) estado.sel = cands.slice(0, 6).map((c) => c.id);
  estado.sel = estado.sel.map((id) => (id && validos.has(id) ? id : null));
  const fm = FORMATO_MEDIDA[estado.medida];
  $("titulo-lineas").textContent = `Evolución de ${cfg.artLineas} ${cfg.unidadLineas}${cfg.vistas ? ` · vista ${vistaNombre()}` : ""}`;
  $("sub-lineas").textContent = `${mayuscula(fm.texto)} · `
    + (estado.medida === "pct_pib" ? `euros corrientes sobre PIB nominal (INE), publicado hasta ${datos.ultimoPib}`
      : preciosTxt() + (estado.medida === "por_habitante"
        ? ` · población del INE${datos.poblacionEstimada(datos.ultimo) ? ` (${datos.ultimo}, estimada)` : ""}` : ""));
  seriesPintadas = pintarLineas({ contenedor: $("lineas"), leyenda: $("leyenda-evo"), datos, cfg, estado, idsSociales: soc, seleccion: estado.sel });
  pintarSelector(cands, new Set(seriesPintadas.filter((s) => s.familia).map((s) => s.id)));
  const unidad = estado.medida === "importe" ? (v) => fmt.meur(v).replace(" M€", "") : fm.valor;
  const cols = [{ titulo: "Partida", valor: (s) => s.etiqueta },
    ...datos.anios.map((a) => ({ titulo: String(a), valor: (s) => (s.valores.find((p) => p.anio === a) || {}).v, fmt: unidad, numero: true }))];
  pintarTabla($("tabla-evo"), cols, seriesPintadas);
  const largas = filasSeries(datos, cfg, estado, soc).filter((d) => estado.sel.includes(d.id_estable));
  $("csv-evo").onclick = () => descargarCSV(`evolucion_${estado.dim}_${estado.precios}.csv`,
    [...["id_estable", "etiqueta", "denominacion_anio", "anio", "fase", "importe", "var_abs", "var_pct", "ventana", "comparabilidad"]
      .map((k) => ({ titulo: k, valor: (d) => d[k] })),
    { titulo: "euros_por_habitante", valor: (d) => (d.importe != null && datos.poblacion(d.anio) ? d.importe / datos.poblacion(d.anio) : null) }],
    largas);
  const { desde, hasta } = pintarCambios(soc);
  pintarProgramasEnte6(desde, hasta, cands);
}

/* ---------- ranking «¿qué ha cambiado?» entre dos años */
function pintarCambios(soc) {
  const anios = datos.anios;
  let desde = +estado.desde || datos.ventanaActual.base, hasta = +estado.hasta || datos.ultimo;
  if (!anios.includes(desde)) desde = anios[0];
  if (!anios.includes(hasta)) hasta = datos.ultimo;
  if (desde > hasta) [desde, hasta] = [hasta, desde];
  for (const [id, valor] of [["rank-desde", desde], ["rank-hasta", hasta]]) {
    $(id).replaceChildren(...anios.map((a) => Object.assign(document.createElement("option"),
      { value: a, textContent: `${a}${datos.fases.get(a) === "proyecto" ? " (P)" : ""}`, selected: a === valor })));
  }
  const res = desde === hasta ? { suben: [], bajan: [], excluidas: 0, n: 0 } : calcularRanking(datos, cfg, estado, soc, desde, hasta);
  $("titulo-ranking").textContent = `¿Qué ha cambiado entre ${desde} y ${hasta}${datos.fases.get(hasta) === "proyecto" ? " (Proyecto)" : ""}?`;
  $("sub-ranking").textContent = `${mayuscula(cfg.unidadLineas)} que más suben y más bajan, en ${preciosTxt()}`
    + `${cfg.vistas ? ` · vista ${vistaNombre()}` : ""}${cfg.social && estado.social === "1" ? " · solo gasto social" : ""}`;
  pintarRanking({ contenedor: $("ranking"), res, desde, hasta, enLineas: new Set((estado.sel || []).filter(Boolean)),
    conEtiquetas: [...res.suben, ...res.bajan].some((d) => d.tags && d.tags.length),
    alElegir: (id) => {
      const enEntes = cfg.nombre === "entes";
      if (enEntes) estado.ente6 = id;                      // Entes: el ente elegido se desglosa por programas (gráfico 6)
      if (!estado.sel.includes(id)) {
        const libre = estado.sel.indexOf(null);
        if (libre >= 0) estado.sel[libre] = id;
        else if (estado.sel.length < MAX_SERIES) estado.sel.push(id);
        else estado.sel[MAX_SERIES - 1] = id;             // lleno: sustituye la última
        actualizar();
      } else if (enEntes) pintar();
      desplazarA(enEntes && datos.hayProgramasEntes ? "card-programas-ente" : "card-lineas");
    } });
  $("pie-ranking").textContent = `${res.n} partidas comparables en los dos años.`
    + (res.excluidas ? ` ${res.excluidas} quedan fuera por no tener dato comparable en uno de ellos (altas, bajas o cambios de código)`
      + (cfg.nombre === "programas" && estado.vista !== "familia" ? "; la vista Familia recupera parte de ellas." : ".") : "")
    + (cfg.nombre === "entes" && datos.hayProgramasEntes
      ? " Clic en una barra para añadirla al gráfico 4 y ver sus programas en el gráfico 6."
      : " Clic en una barra para añadirla al gráfico 4.")
    + " Fuente: Tomo 3. Elaboración propia, ODESOCAN.";
  return { desde, hasta };
}

/* ---------- gráfico 6 (Entes): ¿qué ha cambiado en los programas del ente elegido en el gráfico 5? */
function pintarProgramasEnte6(desde, hasta, cands) {
  const card = $("card-programas-ente");
  card.hidden = cfg.nombre !== "entes" || !datos.hayProgramasEntes;
  if (card.hidden) return;
  const conDatos = cands.filter((c) => datos.serieProgramasEnte(c.id).length);
  const id = conDatos.some((c) => c.id === estado.ente6) ? estado.ente6
    : (estado.sel || []).find((s) => s && conDatos.some((c) => c.id === s)) || (conDatos[0] || {}).id;
  const sel = $("ente-6");
  sel.replaceChildren(...conDatos.map((c) => Object.assign(document.createElement("option"),
    { value: c.id, textContent: sinCodigo(c.etiqueta), selected: c.id === id })));
  const nombre = sinCodigo((conDatos.find((c) => c.id === id) || {}).etiqueta || "");
  $("titulo-programas-6").textContent = `¿Qué ha cambiado en los programas de ${nombre} entre ${desde} y ${hasta}`
    + `${datos.fases.get(hasta) === "proyecto" ? " (Proyecto)" : ""}?`;
  $("sub-programas-6").textContent = `Programas del ente en ${preciosTxt()} · caps. 1-8 · mismos años que el gráfico 5`;
  if (!id || desde === hasta) {
    $("programas-6").replaceChildren(Object.assign(document.createElement("p"), { className: "cargando",
      textContent: desde === hasta ? "Elige dos años distintos en el gráfico 5." : "Sin programas para este ente." }));
    $("tabla-programas-6").replaceChildren(); $("csv-programas-6").onclick = null; $("pie-programas-6").textContent = "";
    return;
  }
  const res = calcularProgramasEnte6(datos, estado, id, desde, hasta);
  pintarRanking({ contenedor: $("programas-6"), res, desde, hasta, enLineas: new Set(), alElegir: null, conEtiquetas: true,
    titulos: ["Suben", "Bajan"], filasTooltip: filasTooltipPrograma, vacio: "Este ente no tiene programas en ninguno de los dos años." });

  // tabla y CSV: todos los programas del ente, con su importe en cada año (precios elegidos)
  const f = (a) => (estado.precios === "constantes" ? datos.deflactorDe(a) : 1);
  const valorEn = (d, a) => { const r = d.filas.find((x) => x.anio === a); return r ? r.importe * f(a) : null; };
  const cols = [{ titulo: "Programa", valor: (d) => d.etiqueta },
    { titulo: `${desde}→${hasta}`, valor: (d) => ESTADOS[d.estado] },
    { titulo: "Etiquetas", valor: (d) => d.tags.map((x) => x.texto).join(" · ") || "—" },
    ...datos.anios.map((a) => ({ titulo: String(a), valor: (d) => valorEn(d, a), fmt: (v) => (v == null ? "—" : fmt.meur(v).replace(" M€", "")),
      numero: true, completo: (v) => `${fmt.entero(v)} €` }))];
  pintarTabla($("tabla-programas-6"), cols, res.todos);
  const largas = res.todos.flatMap((d) => d.filas.map((r) => ({ ...r, d })));
  $("csv-programas-6").onclick = () => descargarCSV(`programas_${id}_${desde}_${hasta}_${estado.precios}.csv`, [
    { titulo: "id_serie", valor: (r) => r.id_serie }, { titulo: "programa", valor: (r) => r.programa },
    { titulo: "programa_den", valor: (r) => r.programa_den }, { titulo: "anio", valor: (r) => r.anio },
    { titulo: `importe_${estado.precios}`, valor: (r) => Math.round(r.importe * f(r.anio)) },
    { titulo: "fuente", valor: (r) => (r.fuente === "ente" ? nombre : r.fuente) }, { titulo: "enlace", valor: (r) => r.enlace || "" },
    { titulo: `estado_${desde}_${hasta}`, valor: (r) => ESTADOS[r.d.estado] },
    { titulo: "etiquetas", valor: (r) => r.d.tags.map((x) => x.texto).join(" · ") }], largas);

  // pie: lo que no se ve en las barras y el cuadre con el total del ente del gráfico 5
  const serieEnte = datos.series.filter((d) => d.dimension === "ente" && d.id_estable === id && d.precios === estado.precios);
  const totalEnte = (a) => (serieEnte.find((d) => d.anio === a) || {}).importe;
  const propio = (a) => d3.sum(res.todos, (d) => { const r = d.filas.find((x) => x.anio === a && x.fuente === "ente"); return r ? r.importe * f(a) : 0; });
  const partes = [`${res.n} ${res.n === 1 ? "programa" : "programas"} con importe en ${desde} o en ${hasta}.`];
  if (res.entreMedias.length) {
    partes.push(`Además, solo entre medias: ${res.entreMedias.map((d) => `${d.programa} (${d3.min(d.filas, (r) => r.anio)}`
      + `${d3.max(d.filas, (r) => r.anio) > d3.min(d.filas, (r) => r.anio) ? `-${d3.max(d.filas, (r) => r.anio)}` : ""})`).join(", ")}.`);
  }
  for (const a of [desde, hasta]) {
    const te = totalEnte(a), sp = propio(a);
    if (te != null && Math.abs(te - sp) > 1000) {
      partes.push(`En ${a}, la suma de sus programas (${fmt.meur(sp)}) difiere en ${fmt.meurSigno(sp - te)} del total del ente en el gráfico 5: diferencia del propio Tomo.`);
    }
  }
  const ajenos = res.todos.filter((d) => d.ajenoDesde);
  if (ajenos.length) {
    partes.push(`En ${desde}, ${ajenos.map((d) => d.programa).join(", ")} se compara${ajenos.length > 1 ? "n" : ""} con su importe en `
      + `${[...new Set(ajenos.map((d) => d.ajenoDesde))].join(" y ")}. ${ajenos[0].meta.nota_enlace}`);
  }
  partes.push("Fuente: Tomo 3 (programas de cada ente, caps. 1-8) y Tomo 2 (nombres). Elaboración propia, ODESOCAN.");
  $("pie-programas-6").textContent = partes.join(" ");
}
$("ente-6").addEventListener("change", (e) => { estado.ente6 = e.target.value; pintar(); });
for (const id of ["rank-desde", "rank-hasta"]) {
  $(id).addEventListener("change", (e) => { estado[id === "rank-desde" ? "desde" : "hasta"] = e.target.value; pintar(); });
}

/* ---------- recorrido guiado: cada clave fija una vista (compartible con #paso=N) y la cuenta en dos frases */
function mostrarRecorrido() {
  const i = estado.paso ? +estado.paso - 1 : -1;
  const panel = $("recorrido");
  panel.hidden = i < 0 || !pasos[i];
  document.body.classList.toggle("con-recorrido", !panel.hidden);
  if (!panel.hidden) pintarRecorrido({ contenedor: panel, pasos, i, alIr: irAPaso,
    alCerrar: () => { estado.paso = ""; mostrarRecorrido(); escribirEstado(estado); $("abrir-recorrido").focus(); } });
}
function irAPaso(i) {
  if (!pasos.length) return;
  i = Math.max(0, Math.min(pasos.length - 1, i));
  Object.assign(estado, estadoBase(), pasos[i].estado, { paso: String(i + 1) });
  senalado = null;
  actualizar();
  mostrarRecorrido();
  desplazarA(pasos[i].destino);
}
$("abrir-recorrido").addEventListener("click", () => irAPaso(estado.paso ? +estado.paso - 1 : 0));

/** Secciones de un programa en el año más reciente en que tiene datos (para agrupar el buscador de Evolución). */
function seccionesRecientes(vista, id) {
  for (let i = datos.anios.length - 1; i >= 0; i--) {
    const l = datos.seccionesDe(vista, datos.anios[i], id);
    if (l.length) return { anio: datos.anios[i], secciones: l };
  }
  return { anio: datos.ultimo, secciones: [] };
}

function opcionesEvolucion(cands) {
  const libres = cands.filter((c) => !estado.sel.includes(c.id));
  if (cfg.nombre !== "programas") {
    const vista = cfg.vistas ? estado.vista : cfg.vistaFija;
    // series con cambio de perímetro: sus nombres anteriores, visibles y buscables («empleo» encuentra la sección 23)
    return libres.map((c) => ({ id: c.id, etiqueta: c.etiqueta, detalle: datos.nombresAnteriores(cfg.lineasDim, vista, c.id) }));
  }
  const vista = cfg.vistas ? estado.vista : cfg.vistaFija;
  const out = [];
  for (const c of libres) {
    const { anio, secciones } = seccionesRecientes(vista, c.id);
    for (const s of secciones.length ? secciones : [{ seccion: null }]) {
      // un grupo por código de sección, con su nombre actual; si el programa ya no existe, se indica su último año
      out.push({ id: c.id, etiqueta: sinCodigo(c.etiqueta) + (anio < datos.ultimo ? ` (hasta ${anio})` : ""),
        codigo: codigoPrograma(c.etiqueta), orden: s.seccion ?? "99",
        grupo: s.seccion ? `${s.seccion} · ${datos.nombreSeccion(s.seccion, datos.ultimo)}` : "Sin sección asignada",
        color: s.seccion ? colorSeccion(s.seccion) : null });
    }
  }
  return out.sort((a, b) => d3.ascending(a.orden, b.orden) || ordenEs(a.etiqueta, b.etiqueta));
}

function pintarSelector(cands, familias = new Set()) {
  const cont = $("selector");
  cont.replaceChildren();
  const pal = getComputedStyle(document.documentElement);
  const porId = new Map(cands.map((c) => [c.id, c]));
  estado.sel.forEach((id, ranura) => {
    if (!id) return;
    const chip = document.createElement("span"); chip.className = "chip";
    const ln = document.createElement("span"); ln.className = "ln"; ln.style.background = pal.getPropertyValue(`--s${ranura + 1}`);
    const t = document.createElement("span"); t.className = "t";
    t.textContent = ((porId.get(id) || {}).etiqueta || id) + (familias.has(id) ? " ◆" : "");
    const antes = datos.nombresAnteriores(cfg.lineasDim, cfg.vistas ? estado.vista : cfg.vistaFija, id);
    if (antes) {
      const s = document.createElement("small"); s.className = "det"; s.textContent = ` · ${antes}`;
      t.append(s); t.classList.add("con-det"); chip.classList.add("con-det");
    }
    const x = document.createElement("button"); x.type = "button"; x.textContent = "×";
    x.setAttribute("aria-label", `Quitar ${t.textContent}`);
    x.addEventListener("click", () => { estado.sel[ranura] = null; actualizar(); });   // la ranura queda libre: nadie cambia de color
    chip.append(ln, t, x); cont.append(chip);
  });
  const ocupadas = estado.sel.filter(Boolean).length;
  const lleno = ocupadas >= MAX_SERIES;
  crearBuscador({ contenedor: cont, opciones: lleno ? [] : opcionesEvolucion(cands), deshabilitado: lleno,
    placeholder: lleno ? `Máximo ${MAX_SERIES} partidas` : cfg.nombre === "programas" ? "Añadir programa (por sección)…" : "Añadir partida…",
    etiqueta: "Buscar partida para añadir",
    alElegir: (o) => {
      const libre = estado.sel.indexOf(null);
      if (libre >= 0) estado.sel[libre] = o.id; else if (estado.sel.length < MAX_SERIES) estado.sel.push(o.id);
      actualizar();
    } });
}

/* ---------- ciclo de pintado */
function pintar() {
  if (!datos) return;
  if (estado.tab === "peso") pintarPeso(); else pintarEvolucion();
  escribirEstado(estado);
}
function actualizar() { prepararControles(); pintar(); }
// un enlace compartido o «Atrás» que cambie el #estado se aplica sin recargar (replaceState no dispara este evento)
addEventListener("hashchange", () => {
  Object.assign(estado, leerEstado()); senalado = null;
  if (datos) { actualizar(); mostrarRecorrido(); }
});

let temporizador, anchoPrevio = 0;
new ResizeObserver(([e]) => {
  const w = Math.round(e.contentRect.width);
  if (w === anchoPrevio) return;          // solo al cambiar el ancho (no al crecer la página con el donut o la tabla)
  anchoPrevio = w;
  clearTimeout(temporizador); temporizador = setTimeout(pintar, 150);
}).observe(document.querySelector("main"));

cargarDatos().then((d) => {
  datos = d;
  const ult = d.ultimo;
  $("rango-anios").textContent = `${d.anios[0]}-${ult}`;
  $("badge-fase").textContent = `Serie oficial ${d.anios[0]}-${ult} · ${ult} en fase de ${d.fases.get(ult) === "proyecto" ? "Proyecto" : "Ley"}`;
  if (d.ultimaCarga) $("pie-carga").textContent = `Datos actualizados el ${d.ultimaCarga.slice(0, 10).split("-").reverse().join("/")}`;
  pasos = construirPasos(d);
  $("abrir-recorrido").hidden = !pasos.length;
  $("abrir-recorrido").textContent = `▶ Recorrido guiado: ${pasos.length} claves del presupuesto`;
  if (estado.paso && pasos[+estado.paso - 1]) irAPaso(+estado.paso - 1);   // enlace compartido a una clave
  else actualizar();
}).catch((e) => {
  $("treemap").replaceChildren(Object.assign(document.createElement("p"), { className: "cargando",
    textContent: "No se pudieron cargar los datos. Abre la página desde un servidor (p. ej. python3 -m http.server) y comprueba data/*.csv." }));
  console.error(e);
});

