/* Estado de la vista en la URL (#tab=peso&dim=programas&anio=2026&precios=constantes&seccion=14&foco=P312F_2015&prog=312F…)
   para compartir vistas concretas. Incrustada, el estado se comunica también a la página (su enlace lo conserva). */
import { comunicarEstado } from "./incrustar.js";

const POR_DEFECTO = { tab: "peso", dim: "funciones", vista: "", anio: "", precios: "corrientes", color: "categoria",
  medida: "importe", social: "0", seccion: "", zoom: "", sel: "", foco: "", suma: "", prog: "", ente6: "", desde: "", hasta: "", paso: "" };
const VALIDOS = {
  tab: ["peso", "evolucion"], dim: ["funciones", "secciones", "programas", "entes"],
  precios: ["corrientes", "constantes"], color: ["categoria", "delta"], medida: ["importe", "por_habitante", "pct_pib", "var_pct"], social: ["0", "1"],
  paso: ["1", "2", "3", "4", "5"],
};

export function leerEstado() {
  const p = new URLSearchParams(location.hash.slice(1));
  const e = { ...POR_DEFECTO };
  for (const k of Object.keys(POR_DEFECTO)) {
    const v = p.get(k);
    if (v == null) continue;
    if ((k === "desde" || k === "hasta" || k === "anio") && !/^\d{4}$/.test(v)) continue;
    if (k === "seccion" && !/^(\d{2}|varias|sin)$/.test(v)) continue;
    if (k === "prog" && !/^\d{3}[A-Z]$/.test(v)) continue;
    if (k === "ente6" && !/^E[A-Z0-9]+_\d{4}$/.test(v)) continue;
    if (k === "suma" && !/^[A-Za-z0-9_.~-]+$/.test(v)) continue;
    if (!VALIDOS[k] || VALIDOS[k].includes(v)) e[k] = v;
  }
  // selección de series: posición = ranura de color (los huecos se conservan para no repintar a nadie)
  e.sel = e.sel ? e.sel.split("~").map((x) => x || null).slice(0, 7) : null;
  e.zoom = e.zoom ? e.zoom.split("~") : [];
  e.foco = e.foco || null;
  e.suma = e.suma ? e.suma.split("~").filter(Boolean).slice(0, 40) : [];   // pestaña Peso: partidas que se suman     // partida fijada en el donut de capítulos (pestaña Peso)
  e.seccion = e.seccion || null;   // programas: solo los de una sección (clic en la leyenda); «varias» y «sin» incluidos
  e.prog = e.prog || "";
  e.ente6 = e.ente6 || "";         // entes, pestaña Evolución: ente cuyos programas desglosa el gráfico 6           // entes: programa del ente fijado al que se filtra el gráfico 3 (tabla de programas)
  return e;
}

/** Estado limpio (lo usa el recorrido guiado antes de aplicar cada paso). */
export function estadoBase() {
  return { ...POR_DEFECTO, zoom: [], sel: null, foco: null, seccion: null, suma: [] };
}

export function escribirEstado(e) {
  const p = new URLSearchParams();
  for (const k of Object.keys(POR_DEFECTO)) {
    let v = e[k];
    if (k === "sel") v = Array.isArray(v) ? v.map((x) => x || "").join("~").replace(/~+$/, "") : "";
    if (k === "zoom" || k === "suma") v = (v || []).join("~");
    if (v != null && v !== "" && v !== POR_DEFECTO[k]) p.set(k, v);
  }
  const h = p.toString();
  history.replaceState(null, "", h ? `#${h}` : location.pathname + location.search);
  comunicarEstado(h);
}
