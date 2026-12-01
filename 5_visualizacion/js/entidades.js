/* Pestaña «Peso», gráfico 3: ¿a quién se transfiere? Desglose de las porciones 4 (transferencias corrientes) y 7
   (transferencias de capital) del donut por tipo de entidad receptora, con los Tomos 7 y 8 («Anexo de Transferencias
   Corrientes» y «Anexo de Operaciones de Capital»), que sí publican el destinatario de cada proyecto.
   Misma selección que el donut (señalado › fijado › todo lo visible). Barras horizontales agrupadas por sector,
   apiladas cap. 4 / cap. 7 con los colores de esas porciones del donut; debajo, los proyectos de mayor importe.
   Los datos los genera el pipeline «transferencias a entidades» (4_carga/exportar_viz.py), que comprueba que cuadran
   al euro con los caps. 4 y 7 de viz_capitulos.csv.
   En la dimensión Entes, los datos salen del Tomo 2 (módulo tomo2_entes/, mismo cuadre al euro) y, con un ente fijado,
   la tabla de sus programas dice qué parte de cada uno se transfiere y filtra el gráfico a uno de ellos. */
/* global d3 */
import { anchoTexto, CAPITULOS, fmt, mostrarTooltip, moverTooltip, ocultarTooltip, paleta } from "./comun.js";
import { clavePar } from "./flujo.js";

const N_PROYECTOS = 10;
const NATURALEZAS = ["Transferencia", "Subvención", "Sin distinguir"];
const colorCap = (pal, n) => pal.series[CAPITULOS.findIndex((c) => c.n === n)];

/* ---------- proyectos: se piden la primera vez que hacen falta (1,2 MB) */
let proyectos = null, pidiendo = null;
function cargarProyectos(datos) {
  if (!pidiendo) {
    pidiendo = d3.csv("data/viz_transferencias_proyectos.csv", (d) => ({ ...d, anio: +d.anio, capitulo: +d.capitulo, importe: +d.importe }))
      .then((filas) => { for (const p of filas) Object.assign(p, datos.idsPrograma(p.anio, p.seccion, p.programa)); proyectos = filas; return filas; })
      .catch(() => { proyectos = []; return []; });
  }
  return pidiendo;
}

/* proyectos de los entes (Tomo 2): otro fichero, que solo se pide en la dimensión Entes (0,4 MB) */
let proyectosEntes = null, pidiendoEntes = null;
function cargarProyectosEntes() {
  if (!pidiendoEntes) {
    pidiendoEntes = d3.csv("data/viz_transferencias_entes_proyectos.csv",
      (d) => ({ ...d, anio: +d.anio, capitulo: +d.capitulo, importe: +d.importe }))
      .then((filas) => { proyectosEntes = filas; return filas; })
      .catch(() => { proyectosEntes = []; return []; });
  }
  return pidiendoEntes;
}

/** Programa al que se filtra el gráfico 3 en Entes: solo con un único ente, que además esté fijado. */
export function programaFiltrado(estado, filas) {
  return filas.length === 1 && filas[0].id_estable === estado.foco && estado.prog ? estado.prog : null;
}

/** Filas de transferencias (agregadas o proyectos) que pertenecen a la selección; null si no se puede seguir. */
function deLaSeleccion(cfg, estado, filas, candidatas) {
  if (!filas.length) return null;
  if (cfg.nombre === "entes") {        // entes (Tomo 2): por id del ente y, si hay filtro, por programa
    const ids = new Set(filas.map((f) => f.id_estable));
    const prog = programaFiltrado(estado, filas);
    return candidatas.filter((p) => ids.has(p.id_estable) && (!prog || p.programa === prog));
  }
  const claves = filas.map((f) => clavePar(cfg, estado, f));
  if (claves.some((c) => !c)) return null;
  return candidatas.filter((p) => claves.some((c) => c.de(p)));
}

/** Agrega por tipo de entidad: [{id, sector, sector_orden, tipo, c4, c7, total, nat:{…}}] y el total. */
export function calcularEntidades(datos, cfg, estado, filas) {
  const anio = +estado.anio;
  const fuente = cfg.nombre === "entes" ? datos.transferenciasEnteDe(anio) : datos.transferenciasDe(anio);
  const sel = deLaSeleccion(cfg, estado, filas, fuente);
  if (!sel) return null;
  const f = estado.precios === "constantes" ? datos.deflactorDe(anio) : 1;
  const porTipo = new Map();
  for (const r of sel) {
    const o = porTipo.get(r.tipo_entidad_id) || { id: r.tipo_entidad_id, sector: r.sector, sector_orden: r.sector_orden,
      tipo: r.tipo_entidad, c4: 0, c7: 0, total: 0, nat: Object.fromEntries(NATURALEZAS.map((n) => [n, 0])) };
    const v = r.importe * f;
    if (r.capitulo === 4) o.c4 += v; else o.c7 += v;
    o.total += v;
    o.nat[r.naturaleza] = (o.nat[r.naturaleza] || 0) + v;
    porTipo.set(r.tipo_entidad_id, o);
  }
  const tipos = [...porTipo.values()].filter((o) => o.total > 0)
    .sort((a, b) => a.sector_orden - b.sector_orden || b.total - a.total);
  return { tipos, total: d3.sum(tipos, (o) => o.total), factor: f };
}

export function pintarEntidades({ contenedor, leyenda, nota, lista, tituloLista, res, capsDonut, nombre, alListo,
  refCuadre = "las porciones 4 y 7 del gráfico 2" }) {
  const pal = paleta();
  contenedor.replaceChildren();
  leyenda.replaceChildren();
  nota.textContent = "";
  if (!res || !res.tipos.length) {
    const p = document.createElement("p"); p.className = "cargando";
    p.textContent = res ? "Esta selección no tiene transferencias (caps. 4 y 7)." : "";
    contenedor.append(p);
    lista.replaceChildren(); tituloLista.hidden = true;
    return;
  }
  // leyenda de capítulos (mismos colores que el donut)
  for (const n of [4, 7]) {
    const s = document.createElement("span"); s.className = "item";
    const i = document.createElement("span"); i.className = "sw"; i.style.background = colorCap(pal, n);
    s.append(i, document.createTextNode(`Cap. ${n} · ${CAPITULOS.find((c) => c.n === n).nombre}`));
    leyenda.append(s);
  }

  const ancho = Math.max(300, contenedor.clientWidth);
  const fuenteT = "500 13px Inter", fuenteS = "600 11px Inter", fuenteV = "600 13px Inter";
  const fila = 40, cabecera = 26, H = 12;
  const sectores = d3.groups(res.tipos, (o) => o.sector);
  const alto = sectores.length * cabecera + res.tipos.length * fila + 4;
  const k = ancho / d3.max(res.tipos, (o) => o.total);
  const svg = d3.select(contenedor).append("svg").attr("viewBox", `0 0 ${ancho} ${alto}`).attr("role", "img")
    .attr("aria-label", `${nombre}: ${fmt.meur(res.total)} transferidos. `
      + res.tipos.map((o) => `${o.tipo}, ${fmt.meur(o.total)}`).join("; ") + ".");
  const recorta = (t, max, fuente) => {
    let s = t;
    while (s.length > 4 && anchoTexto(s, fuente) > max) s = s.slice(0, -2).trimEnd() + "…";
    return s;
  };
  let y = 0;
  for (const [sector, tipos] of sectores) {
    const tot = d3.sum(tipos, (o) => o.total);
    svg.append("text").attr("x", 0).attr("y", y + 17).attr("fill", pal.muted).style("font", fuenteS)
      .style("text-transform", "uppercase").style("letter-spacing", ".04em")
      .text(recorta(`${sector} · ${fmt.meur(tot)} (${fmt.pct((100 * tot) / res.total)})`, ancho, fuenteS));
    y += cabecera;
    for (const o of tipos) {
      const g = svg.append("g").attr("transform", `translate(0,${y})`).attr("tabindex", 0).attr("role", "listitem")
        .style("cursor", "default")
        .attr("aria-label", `${o.tipo}: ${fmt.meur(o.total)}, ${fmt.pct((100 * o.total) / res.total)} de lo transferido`);
      const valor = `${fmt.meur(o.total)} · ${fmt.pct((100 * o.total) / res.total)}`;
      const anchoValor = anchoTexto(valor, fuenteV) + 12;
      g.append("text").attr("x", 0).attr("y", 13).attr("fill", pal.text).style("font", fuenteT)
        .text(recorta(o.tipo, ancho - anchoValor, fuenteT));
      g.append("text").attr("x", ancho).attr("y", 13).attr("text-anchor", "end").attr("fill", pal.strong).style("font", fuenteV).text(valor);
      g.append("rect").attr("x", 0).attr("y", 20).attr("width", ancho).attr("height", H).attr("rx", 2).attr("fill", pal.grid).attr("opacity", 0.35);
      let x = 0;
      for (const [n, v] of [[4, o.c4], [7, o.c7]]) {
        if (v <= 0) continue;
        const w = Math.max(1, v * k);
        g.append("rect").attr("x", x).attr("y", 20).attr("width", w).attr("height", H).attr("rx", 2).attr("fill", colorCap(pal, n));
        x += w + (v * k > 3 ? 2 : 0);                         // 2px de superficie entre segmentos
      }
      const tt = (e) => mostrarTooltip(e, o.tipo, [
        ["Cap. 4 · corrientes", fmt.meur(o.c4), colorCap(pal, 4)], ["Cap. 7 · capital", fmt.meur(o.c7), colorCap(pal, 7)],
        ...NATURALEZAS.filter((n) => o.nat[n] > 0).map((n) => [n === "Sin distinguir" ? "Sin distinguir (hasta 2018)" : n, fmt.meur(o.nat[n])]),
        ["Parte de lo transferido", fmt.pct((100 * o.total) / res.total)]], `Sector: ${o.sector}`);
      g.on("mouseenter focus", tt).on("mousemove", moverTooltip).on("mouseleave blur", ocultarTooltip);
      y += fila;
    }
  }
  // cuadre con el donut (caps. 4 + 7): deben coincidir al euro; si no, se dice
  const donut = (capsDonut[4] || 0) + (capsDonut[7] || 0);
  const cuadra = Math.abs(donut - res.total) <= 1000;
  nota.textContent = `Total transferido: ${fmt.meur(res.total)}`
    + (cuadra ? `, igual que ${refCuadre}. `
      : `; ${refCuadre} suman ${fmt.meur(donut)} (la diferencia está en partidas sin desglose). `)
    + "Tipo de entidad según el concepto económico del subconcepto (p. ej. 460 = cabildos); la naturaleza "
    + "(transferencia o subvención) solo se distingue desde 2019.";
  alListo && alListo();
}

/** Proyectos de la selección (de mayor a menor importe). Devuelve null mientras se cargan. */
export function proyectosDe(datos, cfg, estado, filas) {
  const entes = cfg.nombre === "entes";
  if (entes ? !proyectosEntes : !proyectos) { if (entes) cargarProyectosEntes(); else cargarProyectos(datos); return null; }
  const anio = +estado.anio;
  const f = estado.precios === "constantes" ? datos.deflactorDe(anio) : 1;
  const sel = deLaSeleccion(cfg, estado, filas, (entes ? proyectosEntes : proyectos).filter((p) => p.anio === anio)) || [];
  return sel.map((p) => ({ ...p, valor: p.importe * f })).sort((a, b) => b.valor - a.valor);
}

export function esperarProyectos(datos, cfg) { return cfg && cfg.nombre === "entes" ? cargarProyectosEntes() : cargarProyectos(datos); }

/* ---------- Entes: qué parte de cada programa del ente se transfiere (caps. 4 y 7 sobre el total de caps. 1-8) */
export function calcularProgramasEnte(datos, estado, idEnte) {
  const anio = +estado.anio;
  const f = estado.precios === "constantes" ? datos.deflactorDe(anio) : 1;
  return datos.programasEnteDe(anio, idEnte).map((p) => {
    const total = CAPITULOS.reduce((s, c) => s + (p.caps[c.n] || 0), 0) * f;
    const c4 = (p.caps[4] || 0) * f, c7 = (p.caps[7] || 0) * f;
    return { programa: p.programa, programa_den: p.programa_den, total, c4, c7,
      pct4: total > 0 ? (100 * c4) / total : 0, pct7: total > 0 ? (100 * c7) / total : 0 };
  }).filter((p) => p.total > 0).sort((a, b) => b.total - a.total);
}

export function pintarProgramasEnte({ contenedor, filas, activo, alElegir }) {
  const pal = paleta();
  contenedor.replaceChildren();
  const tabla = document.createElement("table");
  tabla.className = "tabla-programas";
  const thead = tabla.createTHead().insertRow();
  for (const [t, n] of [["Programa", false], ["Total", true], ["Cap. 4", true], ["Cap. 7", true], ["Parte transferida", false]]) {
    const th = document.createElement("th"); th.scope = "col"; th.textContent = t; if (n) th.className = "n"; thead.append(th);
  }
  const tb = tabla.createTBody();
  for (const p of filas) {
    const tr = tb.insertRow();
    const sinTransf = p.c4 + p.c7 <= 0;
    tr.className = (p.programa === activo ? "activo" : "") + (sinTransf ? " sin-transf" : "");
    if (!sinTransf) {
      tr.tabIndex = 0;
      tr.setAttribute("role", "button");
      tr.setAttribute("aria-pressed", p.programa === activo);
      tr.title = p.programa === activo ? "Quitar el filtro de programa" : "Ver solo las transferencias de este programa";
      const elegir = () => alElegir(p.programa === activo ? null : p.programa);
      tr.addEventListener("click", elegir);
      tr.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); elegir(); } });
    }
    const td0 = tr.insertCell();
    const cod = document.createElement("b"); cod.textContent = p.programa;
    td0.append(cod, document.createTextNode(p.programa_den ? ` · ${p.programa_den}` : ""));
    for (const v of [p.total, p.c4, p.c7]) {
      const td = tr.insertCell(); td.className = "n"; td.textContent = v > 0 ? fmt.meur(v) : "—";
    }
    const td = tr.insertCell();
    const barra = document.createElement("span"); barra.className = "barra-prog";
    barra.setAttribute("aria-hidden", "true");
    for (const [n, pct] of [[4, p.pct4], [7, p.pct7]]) {
      if (pct <= 0) continue;
      const s = document.createElement("span"); s.style.width = `${Math.max(1, pct)}%`; s.style.background = colorCap(pal, n);
      barra.append(s);
    }
    const txt = document.createElement("span"); txt.className = "pct-prog";
    txt.textContent = sinTransf ? "sin transferencias"
      : `${fmt.pct(p.pct4)} cap. 4` + (p.pct7 > 0 ? ` · ${fmt.pct(p.pct7)} cap. 7` : "");
    td.append(barra, txt);
  }
  contenedor.append(tabla);
}

export function pintarListaProyectos({ lista, titulo, filas, nombresTipo, total }) {
  lista.replaceChildren();
  titulo.hidden = !filas || !filas.length;
  if (!filas) {
    const li = document.createElement("li"); li.className = "cargando"; li.textContent = "Cargando proyectos…"; lista.append(li);
    titulo.hidden = false;
    return;
  }
  titulo.textContent = filas.length > N_PROYECTOS
    ? `Los ${N_PROYECTOS} proyectos con mayor importe (de ${filas.length}; todos en «Ver tabla»)`
    : `Proyectos (${filas.length})`;
  for (const p of filas.slice(0, N_PROYECTOS)) {
    const li = document.createElement("li");
    const cab = document.createElement("div"); cab.className = "lp-cab";
    const nom = document.createElement("span"); nom.className = "lp-nombre"; nom.textContent = p.proyecto_den;
    const imp = document.createElement("b"); imp.textContent = fmt.meur(p.valor);
    cab.append(nom, imp);
    const meta = document.createElement("div"); meta.className = "lp-meta";
    const lugar = [p.municipio, p.isla].filter((x) => x && !/^(Varios municipios|Sin especificar)$/.test(x)).join(" · ") || p.isla;
    meta.textContent = `${nombresTipo.get(p.tipo_entidad_id) || p.tipo_entidad_id} · cap. ${p.capitulo} · ${lugar}`
      + (total > 0 ? ` · ${fmt.pct((100 * p.valor) / total)}` : "");
    li.append(cab, meta);
    lista.append(li);
  }
}
