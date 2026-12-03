/* Pestaña «Evolución»: líneas con bandas de gobierno (§8.4 del diseño).
   Una sola escala Y. Medidas: euros, euros por habitante, % del PIB o variación % interanual. Huecos (line.defined) donde no hay
   serie comparable; tramo discontinuo en los años en fase de Proyecto. Crosshair que se ajusta al año más cercano.
   Cambio de perímetro (viz_rupturas.csv, p. ej. la sección 23 en 2016 y 2020): el tramo que lo cruza va punteado, con una
   marca vertical; el tooltip da el nombre de ese año y, en el año del cambio, la variación homogénea en vez de la bruta. */
/* global d3 */
import { anchoTexto, fmt, mostrarTooltip, ocultarTooltip, paleta } from "./comun.js";

export const MAX_SERIES = 7;
const ETIQUETA_VENTANA = { base: "Rivero", clavijo_i: "Clavijo I", torres: "Torres", clavijo_ii: "Clavijo II" };
const ETIQUETA_CORTA = { base: "R.", clavijo_i: "C. I", torres: "T.", clavijo_ii: "C. II" };

export function filasSeries(datos, cfg, estado, idsSociales) {
  const vista = cfg.vistas ? estado.vista : cfg.vistaFija;
  return datos.series.filter((d) => d.dimension === cfg.lineasDim && d.vista === vista && d.precios === estado.precios
    && d.id_estable !== "__total__" && (!(cfg.social && estado.social === "1") || idsSociales.has(d.id_estable)));
}

/** Candidatas ordenadas por importe del último año (corrientes, para que el orden no cambie con los precios). */
export function candidatas(datos, cfg, estado, idsSociales) {
  const vista = cfg.vistas ? estado.vista : cfg.vistaFija;
  const ult = d3.max(datos.series, (d) => d.anio);
  const peso = new Map();
  const etiqueta = new Map();
  for (const d of datos.series) {
    if (d.dimension !== cfg.lineasDim || d.vista !== vista || d.id_estable === "__total__") continue;
    if (cfg.social && estado.social === "1" && !idsSociales.has(d.id_estable)) continue;
    etiqueta.set(d.id_estable, d.etiqueta);
    if (d.precios === "corrientes" && d.anio === ult) peso.set(d.id_estable, d.importe || 0);
  }
  return [...etiqueta.keys()].map((id) => ({ id, etiqueta: etiqueta.get(id), peso: peso.get(id) || 0 }))
    .sort((a, b) => b.peso - a.peso);
}

/** Valor de una fila de la serie según la medida. Por habitante: importe / población del año (en los precios elegidos).
    % del PIB: importe en euros corrientes / PIB nominal (sin PIB publicado, no hay valor). */
export function valorMedida(d, medida, datos) {
  if (!d) return null;
  if (medida === "por_habitante") { const p = datos.poblacion(d.anio); return d.importe != null && p ? d.importe / p : null; }
  if (medida === "pct_pib") { const pib = datos.pib(d.anio); return d.importe != null && pib ? (100 * d.importe) / pib : null; }
  return d[medida];
}
export const FORMATO_MEDIDA = {
  importe: { valor: (v) => fmt.meur(v), eje: (v) => fmt.meurEje(v), unidad: "M€", texto: "en euros" },
  por_habitante: { valor: (v) => (v == null ? "—" : `${fmt.entero(v)} €`), eje: (v) => fmt.entero(v), unidad: "€/hab.", texto: "en euros por habitante" },
  pct_pib: { valor: (v) => (v == null ? "—" : fmt.pct(v, 2)), eje: (v) => `${fmt.num(v)} %`, unidad: "% PIB", texto: "en % del PIB de Canarias" },
  var_pct: { valor: (v) => fmt.var(v), eje: (v) => `${fmt.entero(v)} %`, unidad: "", texto: "en variación % interanual" },
};

export function pintarLineas({ contenedor, leyenda, datos, cfg, estado, idsSociales, seleccion }) {
  const pal = paleta();
  const medida = estado.medida;
  // el % del PIB se calcula siempre con euros corrientes (el PIB es nominal), elija quien elija los precios
  const filas = filasSeries(datos, cfg, medida === "pct_pib" ? { ...estado, precios: "corrientes" } : estado, idsSociales);
  const anios = datos.anios;
  const fm = FORMATO_MEDIDA[medida] || FORMATO_MEDIDA.importe;
  const vista = cfg.vistas ? estado.vista : cfg.vistaFija;
  const series = seleccion.map((id, ranura) => {
    if (!id) return null;
    const puntos = new Map(filas.filter((d) => d.id_estable === id).map((d) => [d.anio, d]));
    const etiqueta = (puntos.values().next().value || {}).etiqueta || id;
    const rupturas = datos.rupturas(cfg.lineasDim, vista, id);
    const enRuptura = new Set(rupturas.map((r) => r.anio));
    // en el año del cambio de perímetro, la variación % es la homogénea (el año anterior reexpresado con la estructura nueva)
    const valor = (a) => (medida === "var_pct" && enRuptura.has(a) ? (puntos.get(a) || {}).var_pct_homog ?? null
      : valorMedida(puntos.get(a), medida, datos));
    return { id, ranura, etiqueta, color: pal.series[ranura], rupturas, valores: anios.map((a) => ({ anio: a, fila: puntos.get(a) || null,
      v: valor(a), fase: datos.fases.get(a), nombre: datos.nombreEnAnio(cfg.lineasDim, vista, id, a) })),
      familia: [...puntos.values()].some((d) => d.comparabilidad === "familia") };
  }).filter(Boolean);

  contenedor.replaceChildren();
  leyenda.replaceChildren();
  if (!series.length) {
    const p = document.createElement("p"); p.className = "cargando"; p.textContent = "Añade alguna partida con el buscador.";
    contenedor.append(p); return;
  }
  // La leyenda son los chips del selector (clave de línea + nombre en tinta de texto, siempre visibles);
  // aquí solo se explica el símbolo de las series agregadas por familia, si hay alguna.
  const notasLeyenda = [];
  if (series.some((s) => s.familia)) notasLeyenda.push("◆ = serie agregada por familia de programas (incluye divisiones o fusiones)");
  for (const s of series) for (const r of s.rupturas) notasLeyenda.push(`Tramo punteado ${r.anio - 1}-${r.anio} · ${r.nota}`);
  leyenda.textContent = notasLeyenda.join(" · ");

  const ancho = Math.max(300, contenedor.clientWidth);
  const estrecho = ancho < 640;
  const etiquetasFinales = !estrecho && series.length <= 4;
  const m = { t: 32, r: etiquetasFinales ? 190 : 18, b: 34, l: medida === "importe" || medida === "por_habitante" ? 70 : 58 };
  const alto = estrecho ? 380 : 440;
  const x = d3.scaleLinear([anios[0], anios[anios.length - 1]], [m.l, ancho - m.r]);
  const todos = series.flatMap((s) => s.valores.map((p) => p.v)).filter((v) => v != null);
  let dom = d3.extent(todos);
  if (!todos.length) dom = [0, 1];
  if (medida !== "var_pct") dom = [0, dom[1]];
  if (medida === "var_pct") dom = [Math.min(0, dom[0]), Math.max(0, dom[1])];
  const y = d3.scaleLinear(dom, [alto - m.b, m.t]).nice();

  const svg = d3.select(contenedor).append("svg").attr("viewBox", `0 0 ${ancho} ${alto}`).attr("role", "img")
    .attr("aria-label", `Evolución ${fm.texto} de ${series.length} partidas. Usa «Ver tabla» para leer los valores.`);

  // bandas de gobierno
  const bandas = svg.append("g");
  for (const v of datos.ventanas) {
    const x0 = x(Math.max(anios[0], v.inicio) - 0.5), x1 = x(Math.min(anios[anios.length - 1], v.fin) + 0.5);
    const xa = Math.max(m.l, x0), xb = Math.min(ancho - m.r, x1);
    if (xb <= xa) continue;
    const actual = datos.actual && v.id === datos.actual.id;
    bandas.append("rect").attr("x", xa).attr("y", m.t - 18).attr("width", xb - xa).attr("height", alto - m.b - m.t + 18)
      .attr("fill", actual ? pal.bandActual : (datos.ventanas.indexOf(v) % 2 ? pal.band : "transparent"));
    // la etiqueta solo se pinta si cabe en su banda (larga → corta → ninguna)
    const fuente = "700 12px 'Space Grotesk'";
    const opciones = [(ETIQUETA_VENTANA[v.id] || v.id) + (actual ? " · actual" : ""), ETIQUETA_VENTANA[v.id] || v.id, ETIQUETA_CORTA[v.id]]
      .filter(Boolean).map((t) => t.toUpperCase());
    const texto = opciones.find((t) => anchoTexto(t, fuente) * 1.12 + 6 <= xb - xa);
    if (texto) bandas.append("text").attr("x", (xa + xb) / 2).attr("y", m.t - 6).attr("text-anchor", "middle").attr("fill", pal.muted)
      .style("font", fuente).style("letter-spacing", ".08em").text(texto);
  }
  // rejilla y ejes (líneas finas, sólidas, recesivas)
  const fmtEje = fm.eje;
  const gy = svg.append("g").attr("transform", `translate(${m.l},0)`)
    .call(d3.axisLeft(y).ticks(estrecho ? 5 : 6).tickSize(-(ancho - m.l - m.r)).tickFormat(fmtEje));
  gy.select(".domain").remove();
  gy.selectAll("line").attr("stroke", pal.grid);
  gy.selectAll("text").attr("fill", pal.muted).style("font", "400 13px Inter").style("font-variant-numeric", "tabular-nums");
  if (fm.unidad) svg.append("text").attr("x", m.l - 8).attr("y", m.t - 22 < 0 ? 10 : 12).attr("text-anchor", "end")
    .attr("fill", pal.muted).style("font", "400 13px Inter").text(fm.unidad);
  const ref = medida === "var_pct" ? 0 : null;
  if (ref != null) svg.append("line").attr("x1", m.l).attr("x2", ancho - m.r).attr("y1", y(ref)).attr("y2", y(ref))
    .attr("stroke", pal.muted).attr("stroke-width", 1);
  const paso = estrecho ? 2 : 1;
  const gx = svg.append("g").attr("transform", `translate(0,${alto - m.b})`)
    .call(d3.axisBottom(x).tickValues(anios.filter((a, i) => (anios.length - 1 - i) % paso === 0)).tickFormat(d3.format("d")).tickSize(4));
  gx.select(".domain").attr("stroke", pal.grid);
  gx.selectAll("line").attr("stroke", pal.grid);
  gx.selectAll("text").attr("fill", pal.muted).style("font", "400 13px Inter");

  // cambios de perímetro: una marca vertical por año (entre el año anterior y el del cambio)
  const aniosRuptura = [...new Set(series.flatMap((s) => s.rupturas.map((r) => r.anio)))];
  for (const a of aniosRuptura) {
    const xr = x(a - 0.5);
    svg.append("line").attr("x1", xr).attr("x2", xr).attr("y1", m.t).attr("y2", alto - m.b).attr("stroke", pal.muted)
      .attr("stroke-width", 1).attr("stroke-dasharray", "2 3");
    if (!estrecho) svg.append("text").attr("x", xr + 4).attr("y", alto - m.b - 8).attr("fill", pal.muted)
      .style("font", "400 13px Inter").text("cambio de perímetro");
  }

  // líneas: tramo Ley continuo; tramo Proyecto discontinuo desde el último año en Ley; tramo punteado si cambia el perímetro
  const linea = d3.line().defined((p) => p.v != null).x((p) => x(p.anio)).y((p) => y(p.v)).curve(d3.curveMonotoneX);
  const capa = svg.append("g");
  for (const s of series) {
    const cortes = new Set(s.rupturas.map((r) => r.anio));
    // un punto vacío entre el año anterior y el del cambio corta la línea continua en ese tramo
    const ley = s.valores.flatMap((p) => {
      const q = p.fase === "proyecto" ? { ...p, v: null } : p;
      return cortes.has(p.anio) ? [{ anio: p.anio - 0.5, v: null }, q] : [q];
    });
    capa.append("path").attr("d", linea(ley)).attr("fill", "none").attr("stroke", s.color).attr("stroke-width", 2)
      .attr("stroke-linejoin", "round").attr("stroke-linecap", "round");
    for (const a of cortes) {
      const par = s.valores.filter((p) => (p.anio === a - 1 || p.anio === a) && p.v != null);
      if (par.length === 2) capa.append("path").attr("d", d3.line().x((p) => x(p.anio)).y((p) => y(p.v))(par))
        .attr("fill", "none").attr("stroke", s.color).attr("stroke-width", 2).attr("stroke-dasharray", "1 5")
        .attr("stroke-linecap", "round");
    }
    const iProy = s.valores.findIndex((p) => p.fase === "proyecto");
    if (iProy > 0) capa.append("path").attr("d", linea(s.valores.slice(iProy - 1))).attr("fill", "none").attr("stroke", s.color)
      .attr("stroke-width", 2).attr("stroke-dasharray", "4 4");
    const ult = [...s.valores].reverse().find((p) => p.v != null);
    if (ult) {
      capa.append("circle").attr("cx", x(ult.anio)).attr("cy", y(ult.v)).attr("r", 4.5).attr("fill", s.color)
        .attr("stroke", pal.surface).attr("stroke-width", 2);
      if (etiquetasFinales) capa.append("text").attr("x", x(ult.anio) + 9).attr("y", y(ult.v) + 4).attr("fill", pal.text)
        .style("font", "600 13px Inter").text(corta(s.etiqueta, 24));
    }
  }
  if (etiquetasFinales) evitarSolapes(capa.selectAll("text").nodes());

  // crosshair + tooltip con todas las series del año
  const guia = svg.append("line").attr("y1", m.t - 18).attr("y2", alto - m.b).attr("stroke", pal.muted).attr("stroke-width", 1).style("display", "none");
  const marcas = svg.append("g");
  const unidadV = fm.valor;
  svg.append("rect").attr("x", m.l).attr("y", m.t - 18).attr("width", ancho - m.l - m.r).attr("height", alto - m.b - m.t + 18)
    .attr("fill", "transparent").style("cursor", "crosshair")
    .on("pointermove", (e) => {
      const [px] = d3.pointer(e);
      const anio = Math.round(x.invert(px));
      if (anio < anios[0] || anio > anios[anios.length - 1]) return;
      guia.style("display", null).attr("x1", x(anio)).attr("x2", x(anio));
      const enAnio = series.map((s) => ({ s, p: s.valores.find((p) => p.anio === anio) })).filter((o) => o.p);
      marcas.selectAll("circle").data(enAnio.filter((o) => o.p.v != null)).join("circle").attr("cx", x(anio))
        .attr("cy", (o) => y(o.p.v)).attr("r", 4.5).attr("fill", (o) => o.s.color).attr("stroke", pal.surface).attr("stroke-width", 2);
      const filasTt = enAnio.sort((a, b) => (b.p.v ?? -Infinity) - (a.p.v ?? -Infinity))
        .map((o) => [corta(o.p.nombre || o.s.etiqueta, 34), o.p.v == null ? (medida === "pct_pib" && !datos.pib(anio) ? "sin PIB" : "no comparable")
          : unidadV(o.p.v), o.s.color]);
      const fase = datos.fases.get(anio);
      const vent = (enAnio[0] && enAnio[0].p.fila && enAnio[0].p.fila.ventana) || "";
      // año de un cambio de perímetro: la nota y la variación homogénea (la bruta mezcla carteras que entran o salen)
      const cambios = enAnio.flatMap(({ s, p }) => s.rupturas.filter((r) => r.anio === anio).map((r) => {
        const h = p.fila && p.fila.var_pct_homog;
        return ` · Cambio de perímetro: ${r.nota}${h != null ? ` Variación homogénea: ${fmt.var(h)}.` : ""}`;
      }));
      mostrarTooltip(e, `${anio}${fase === "proyecto" ? " · Proyecto" : ""}`, filasTt,
        `${ETIQUETA_VENTANA[vent] || vent}${estado.precios === "constantes" && medida !== "pct_pib" ? " · euros constantes 2025" : ""}`
        + (medida === "por_habitante" && datos.poblacionEstimada(anio) ? " · población estimada" : "") + cambios.join(""));
    })
    .on("pointerleave", () => { guia.style("display", "none"); marcas.selectAll("*").remove(); ocultarTooltip(); });
  return series;
}

function corta(t, n) { return t.length > n ? t.slice(0, n - 1).trimEnd() + "…" : t; }

/** Etiquetas finales (≤ 4 series): si dos se pisan no se desplazan (se despegarían de su línea): se quitan todas y
    la leyenda y el tooltip llevan la identidad. */
function evitarSolapes(nodos) {
  const ys = nodos.map((n) => +n.getAttribute("y")).sort((a, b) => a - b);
  if (ys.some((v, i) => i > 0 && v - ys[i - 1] < 16)) nodos.forEach((n) => n.remove());
}
