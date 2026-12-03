/* Pestaña «Evolución», gráfico 5: ¿qué ha cambiado entre dos años? Las 10 partidas que más suben y las 10 que más
   bajan en euros (con los filtros de arriba). Barras divergentes desde un eje central (verde sube ▲, rojo baja ▼),
   nombres a la izquierda y valores en una columna alineada a la derecha. Clic = añadir la partida a las líneas.
   También lo usa el gráfico 6 (programas de un ente): con etiquetas bajo cada nombre (nuevo, desaparece, viene de…),
   un bloque «Sin cambio» y filas que no se pueden pulsar (alElegir = null). */
/* global d3 */
import { anchoTexto, fmt, mostrarTooltip, moverTooltip, ocultarTooltip, paleta, tono } from "./comun.js";
import { filasSeries } from "./lineas.js";

const N = 10;

export function calcularRanking(datos, cfg, estado, idsSociales, desde, hasta) {
  const porId = d3.group(filasSeries(datos, cfg, estado, idsSociales), (d) => d.id_estable);
  const vista = cfg.vistas ? estado.vista : cfg.vistaFija;
  const comparables = [];
  let excluidas = 0;
  for (const [id, l] of porId) {
    const a = l.find((d) => d.anio === desde), b = l.find((d) => d.anio === hasta);
    const va = a ? a.importe : null, vb = b ? b.importe : null;
    if (va == null || vb == null) { if (va || vb) excluidas++; continue; }
    const o = { id, etiqueta: (b || a).etiqueta, v0: va, v1: vb, dif: vb - va, pct: va ? 100 * (vb / va - 1) : null };
    // si entre los dos años cambia el perímetro (entran o salen carteras), la diferencia no es solo gasto: se avisa
    const cambios = datos.rupturas(cfg.lineasDim, vista, id).filter((r) => r.anio > desde && r.anio <= hasta);
    if (cambios.length) o.tags = [{ texto: `Cambio de perímetro en ${cambios.map((r) => r.anio).join(" y ")}` }];
    comparables.push(o);
  }
  return {
    suben: comparables.filter((d) => d.dif > 0).sort((x, y) => y.dif - x.dif).slice(0, N),
    bajan: comparables.filter((d) => d.dif < 0).sort((x, y) => x.dif - y.dif).slice(0, N),
    excluidas, n: comparables.length,
  };
}

const corta = (t, ancho, fuente) => {
  if (anchoTexto(t, fuente) <= ancho) return t;
  let s = t;
  while (s.length > 4 && anchoTexto(s + "…", fuente) > ancho) s = s.slice(0, -1);
  return s.trimEnd() + "…";
};

export function pintarRanking({ contenedor, res, desde, hasta, enLineas, alElegir, conEtiquetas = false,
  titulos = ["Más suben", "Más bajan"], filasTooltip = null, vacio = "Sin partidas comparables entre esos dos años." }) {
  const pal = paleta();
  const cs = getComputedStyle(document.documentElement);
  const verde = cs.getPropertyValue("--pos-text").trim(), rojo = cs.getPropertyValue("--neg-text").trim();
  contenedor.replaceChildren();
  const iguales = res.iguales || [];
  if (!res.suben.length && !res.bajan.length && !iguales.length) {
    const p = document.createElement("p"); p.className = "cargando"; p.textContent = vacio;
    contenedor.append(p); return;
  }
  const ancho = Math.max(300, contenedor.clientWidth), estrecho = ancho < 640;
  // escritorio: nombre a la izquierda, barra divergente en el centro y cifra a la derecha (una fila por partida);
  // móvil (vertical): el nombre ocupa su propia línea, a todo lo ancho, y debajo van la barra y la cifra
  const colNombre = estrecho ? 0 : Math.min(330, ancho * 0.42), colValor = estrecho ? 92 : 170;
  const x0 = estrecho ? 0 : colNombre + 8, x1 = ancho - colValor - 8, centro = (x0 + x1) / 2;
  const max = d3.max([...res.suben, ...res.bajan, ...iguales], (d) => Math.abs(d.dif)) || 1;
  const k = (x1 - x0) / 2 / max;
  const extra = conEtiquetas ? 16 : 0;                       // una línea más para las etiquetas
  const fila = (estrecho ? 52 : 32) + extra, cab = 32, hBarra = 16;
  const yBarra = estrecho ? 26 + extra : (fila - hBarra) / 2, yTexto = estrecho ? 17 : fila / 2 + 5 - extra / 2;
  const yEtiq = yTexto + 15;
  const bloques = [[titulos[0], res.suben], [titulos[1], res.bajan], ["Sin cambio", iguales]].filter(([, l]) => l.length);
  const alto = d3.sum(bloques, ([, l]) => cab + l.length * fila) + 6;
  const svg = d3.select(contenedor).append("svg").attr("viewBox", `0 0 ${ancho} ${alto}`).attr("role", "img")
    .attr("aria-label", `Partidas que más suben y más bajan entre ${desde} y ${hasta}. Usa «Ver tabla» del gráfico 4 para las series.`);
  // eje del cero: línea continua en escritorio; en móvil, un tramo por fila para no tachar los nombres
  if (!estrecho) svg.append("line").attr("x1", centro).attr("x2", centro).attr("y1", 0).attr("y2", alto).attr("stroke", pal.muted);
  let y = 0;
  for (const [titulo, lista] of bloques) {
    svg.append("text").attr("x", 0).attr("y", y + 20).attr("fill", pal.muted).style("font", "700 12px 'Space Grotesk'")
      .style("letter-spacing", ".1em").text(titulo.toUpperCase());
    y += cab;
    const textoEtiq = (d) => (d.tags || []).map((x) => x.texto).join(" · ");
    const g = svg.append("g").selectAll("g").data(lista).join("g").attr("transform", (d, i) => `translate(0,${y + i * fila})`)
      .style("cursor", alElegir ? "pointer" : "default").attr("tabindex", 0).attr("role", alElegir ? "button" : "listitem")
      .attr("aria-label", (d) => `${d.etiqueta}: ${fmt.meurSigno(d.dif)} (${fmt.var(d.pct)}).`
        + (textoEtiq(d) ? ` ${textoEtiq(d)}.` : "")
        + (alElegir ? ` ${enLineas.has(d.id) ? "Ya está en el gráfico de líneas." : "Intro para añadirla al gráfico de líneas."}` : ""));
    g.append("rect").attr("x", 0).attr("y", 0).attr("width", ancho).attr("height", fila).attr("fill", "transparent");
    if (estrecho) g.append("line").attr("x1", centro).attr("x2", centro).attr("y1", yBarra - 4).attr("y2", yBarra + hBarra + 4)
      .attr("stroke", pal.muted);
    const fuenteNombre = (d) => `${enLineas.has(d.id) ? 700 : 400} 14px Inter`;
    g.append("text").attr("x", estrecho ? 0 : colNombre).attr("y", yTexto).attr("text-anchor", estrecho ? "start" : "end")
      .attr("fill", pal.text).style("font", fuenteNombre)
      .text((d) => corta(d.etiqueta, estrecho ? ancho : colNombre, fuenteNombre(d)));
    if (conEtiquetas) {     // la primera etiqueta (estado: nuevo / desaparece) en su color; el resto, en gris
      const fuenteEtiq = "600 11.5px Inter";
      const txt = g.append("text").attr("x", estrecho ? 0 : colNombre).attr("y", yEtiq)
        .attr("text-anchor", estrecho ? "start" : "end").style("font", fuenteEtiq);
      txt.each(function (d) {
        const tags = d.tags || [];
        if (!tags.length) return;
        const disponible = estrecho ? ancho : colNombre;
        const conTono = tags[0].tono ? tags[0] : null;
        const resto = tags.slice(conTono ? 1 : 0).map((x) => x.texto).join(" · ");
        const sel = d3.select(this);
        if (conTono) sel.append("tspan").attr("fill", conTono.tono === "pos" ? verde : rojo).text(conTono.texto);
        if (resto) {
          const pre = conTono ? " · " : "";
          const libre = disponible - (conTono ? anchoTexto(conTono.texto + pre, fuenteEtiq) : 0);
          sel.append("tspan").attr("fill", pal.muted).text(pre + corta(resto, Math.max(40, libre), fuenteEtiq));
        }
      });
    }
    g.append("rect").attr("x", (d) => (d.dif > 0 ? centro : centro + d.dif * k)).attr("y", yBarra)
      .attr("width", (d) => Math.max(1, Math.abs(d.dif) * k)).attr("height", hBarra).attr("rx", 3)
      .attr("fill", (d) => (d.dif > 0 ? verde : rojo));
    g.append("text").attr("x", ancho).attr("y", yBarra + hBarra / 2 + 5).attr("text-anchor", "end")
      .attr("fill", (d) => (d.dif > 0 ? verde : rojo)).style("font", "600 14px Inter").style("font-variant-numeric", "tabular-nums")
      .text((d) => (estrecho ? fmt.meurSigno(d.dif) : `${fmt.meurSigno(d.dif)} · ${fmt.var(d.pct)}`));
    g.on("pointerenter focus", (e, d) => mostrarTooltip(e, d.etiqueta, [[`${desde}`, fmt.meur(d.v0)], [`${hasta}`, fmt.meur(d.v1)],
      ["Diferencia", fmt.meurSigno(d.dif), null, tono(d.dif)], ["Variación", fmt.var(d.pct), null, tono(d.pct)],
      ...(filasTooltip ? filasTooltip(d) : [])],
      alElegir ? (enLineas.has(d.id) ? "ya está en el gráfico de líneas" : "clic: añadir al gráfico de líneas") : textoEtiq(d)))
      .on("pointermove", moverTooltip).on("pointerleave blur", ocultarTooltip);
    if (alElegir) {
      g.on("click", (e, d) => { ocultarTooltip(); alElegir(d.id); })
        .on("keydown", (e, d) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); alElegir(d.id); } });
    }
    y += lista.length * fila;
  }
}
