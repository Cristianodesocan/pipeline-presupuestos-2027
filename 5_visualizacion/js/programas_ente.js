/* Pestaña «Evolución», gráfico 6 (dimensión Entes): ¿qué ha cambiado en los programas del ente elegido en el gráfico 5,
   entre los mismos años Desde / Hasta? Barras divergentes como el gráfico 5 (se pinta con pintarRanking), con todos
   los programas del ente y una etiqueta para lo que no es una comparación directa:
     · nuevo (no estaba en Desde) y desaparece (no está en Hasta), o «pasa al …» si se traspasó a otro organismo;
     · viene de otro organismo (traspaso o cambio de ente) o trasvase desde la sección 01 de la CAC (Parlamento): se
       compara con su importe allí, así la serie es trazable (viz_entes_programas_serie.csv, módulo tomo2_entes/);
     · fondos UE (MRR / REACT-EU), cambia de nombre e intermitente (le faltan años dentro del periodo).
   Importe = caps. 1-8 del programa (Tomo 3, tabla 3.2), en los precios elegidos. */
/* global d3 */

const codigoEntre = (t) => (/\(([^()]+)\)\s*$/.exec(t || "") || [])[1] || t;

export function calcularProgramasEnte6(datos, estado, idEnte, desde, hasta) {
  const f = (a) => (estado.precios === "constantes" ? datos.deflactorDe(a) : 1);
  const series = d3.group(datos.serieProgramasEnte(idEnte), (d) => d.id_serie);
  const programas = [], entreMedias = [];
  for (const [id, filas] of series) {
    filas.sort((a, b) => a.anio - b.anio);
    const m = filas[filas.length - 1];
    const de = (a) => filas.find((r) => r.anio === a);
    const a0 = de(desde), a1 = de(hasta);
    const v0 = a0 ? a0.importe * f(desde) : null, v1 = a1 ? a1.importe * f(hasta) : null;
    const enPeriodo = filas.filter((r) => r.anio >= desde && r.anio <= hasta);
    const estadoP = a0 && a1 ? "continuo" : a1 ? "nuevo" : a0 ? "desaparece" : "entre";
    const tags = [];
    if (estadoP === "nuevo") tags.push({ texto: `Nuevo en ${d3.min(enPeriodo, (r) => r.anio)}`, tono: "pos" });
    if (estadoP === "desaparece") {
      const ultimo = d3.max(enPeriodo, (r) => r.anio);
      tags.push({ texto: m.salida || `Desaparece en ${ultimo + 1}`, tono: "neg" });
    }
    const ajenos = enPeriodo.filter((r) => r.fuente !== "ente");
    if (ajenos.length) {
      const ultimoAjeno = d3.max(ajenos, (r) => r.anio);
      const fuente = ajenos[0].fuente[0].toLowerCase() + ajenos[0].fuente.slice(1);     // «sección 01 de la CAC»
      tags.push({ texto: m.enlace === "trasvase" ? `Trasvase: ${fuente} hasta ${ultimoAjeno}`
        : `Viene del ${codigoEntre(ajenos[0].fuente)} en ${ultimoAjeno + 1}` });
    }
    if (m.fondos_ue) tags.push({ texto: "Fondos UE (MRR / REACT-EU)" });
    if (m.renombrado && new Set(enPeriodo.map((r) => (r.programa_den || "").replace(/[\s.]+$/, ""))).size > 1) {
      tags.push({ texto: "Cambia de nombre" });
    }
    if (enPeriodo.length && d3.max(enPeriodo, (r) => r.anio) - d3.min(enPeriodo, (r) => r.anio) + 1 > enPeriodo.length) {
      tags.push({ texto: "Intermitente" });
    }
    const o = { id, programa: m.programa, etiqueta: `${m.programa} · ${m.etiqueta}`, v0, v1,
      dif: (v1 || 0) - (v0 || 0), pct: v0 && v1 ? 100 * (v1 / v0 - 1) : null, estado: estadoP, tags, filas, meta: m,
      ajenoDesde: a0 && a0.fuente !== "ente" ? a0.fuente : null };
    if (estadoP === "entre") entreMedias.push(o); else programas.push(o);
  }
  return {
    suben: programas.filter((d) => d.dif > 0).sort((a, b) => b.dif - a.dif),
    bajan: programas.filter((d) => d.dif < 0).sort((a, b) => a.dif - b.dif),
    iguales: programas.filter((d) => d.dif === 0),
    entreMedias: entreMedias.sort((a, b) => d3.ascending(a.programa, b.programa)),
    todos: [...programas, ...entreMedias].sort((a, b) => d3.ascending(a.programa, b.programa)),
    n: programas.length,
  };
}

export const ESTADOS = { continuo: "En los dos años", nuevo: "Nuevo", desaparece: "Desaparece", entre: "Solo entre medias" };

/** Filas extra del tooltip: años en que existe el programa y de dónde sale el importe de Desde si es de otro organismo. */
export function filasTooltipPrograma(d) {
  const m = d.meta;
  const filas = [["Existe", `${m.primer_anio}-${m.ultimo_anio} (${m.anios} ${m.anios === 1 ? "año" : "años"})`]];
  if (d.ajenoDesde) filas.push(["Importe inicial", d.ajenoDesde]);
  return filas;
}
