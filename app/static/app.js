/* GEMA Frontend Controller — Vanilla JS (zero build step, 100% local) */

const state = {
  currentQueryId: null,
  currentPrompt: "",
  currentArtifactId: null,
  currentArtifactType: null,
  currentPayload: null,
  selectedRating: null,
  health: null,
  competencies: [],
  hasDocuments: false,
};

const $ = (id) => document.getElementById(id);

function escapeHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

async function apiJson(url, options = {}) {
  const resp = await fetch(url, options);
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    throw new Error(data.detail || `Error HTTP ${resp.status}`);
  }
  return data;
}

let skyTimer = null;

function applyTheme(theme, animate = false) {
  const root = document.documentElement;
  const sky = $("skyTransition");

  if (animate) {
    root.classList.add("theme-transitioning");
    if (sky) {
      sky.classList.remove("to-dark", "to-light");
      void sky.offsetWidth;
      sky.classList.add(theme === "dark" ? "to-dark" : "to-light");
    }
    if (skyTimer) clearTimeout(skyTimer);
    skyTimer = setTimeout(() => {
      root.classList.remove("theme-transitioning");
      if (sky) sky.classList.remove("to-dark", "to-light");
    }, 1600);
  }

  if (theme === "dark") {
    root.setAttribute("data-theme", "dark");
  } else {
    root.removeAttribute("data-theme");
  }

  try {
    localStorage.setItem("gema_theme", theme);
  } catch {
    // Ignore storage restriction
  }
}

function initTheme() {
  let saved = "light";
  try {
    saved = localStorage.getItem("gema_theme") || "light";
  } catch {
    saved = "light";
  }
  applyTheme(saved, false);

  const btn = $("themeToggleBtn");
  if (btn) {
    btn.addEventListener("click", () => {
      const isDark = document.documentElement.getAttribute("data-theme") === "dark";
      const next = isDark ? "light" : "dark";
      applyTheme(next, true);
      showToast(next === "dark" ? "Llega la noche · Modo Oscuro Esmeralda" : "Sale el sol · Modo Claro Esmeralda");
    });
  }
}

function showToast(message) {
  const container = $("toastContainer");
  if (!container) return;
  const el = document.createElement("div");
  el.className = "toast";
  el.textContent = message;
  container.appendChild(el);
  setTimeout(() => {
    el.classList.add("toast-out");
    setTimeout(() => el.remove(), 260);
  }, 2600);
}

function animateCounter(el, target) {
  if (!el) return;
  const end = Number(target) || 0;
  const start = Number(el.dataset.val || 0);
  el.dataset.val = String(end);
  if (start === end) {
    el.textContent = String(end);
    return;
  }
  const duration = 480;
  const t0 = performance.now();
  function step(now) {
    const p = Math.min(1, (now - t0) / duration);
    const eased = 1 - Math.pow(1 - p, 3);
    el.textContent = String(Math.round(start + (end - start) * eased));
    if (p < 1) requestAnimationFrame(step);
  }
  requestAnimationFrame(step);
}

function triggerPanelAnimation(el) {
  if (!el) return;
  el.classList.remove("panel-animate");
  void el.offsetWidth;
  el.classList.add("panel-animate");
}

function initScrollReveals() {
  const els = document.querySelectorAll(".reveal");
  if (!("IntersectionObserver" in window)) {
    els.forEach((el) => el.classList.add("is-visible"));
    return;
  }
  const observer = new IntersectionObserver(
    (entries) => {
      for (const entry of entries) {
        if (entry.isIntersecting) {
          entry.target.classList.add("is-visible");
          observer.unobserve(entry.target);
        }
      }
    },
    { threshold: 0.08 }
  );
  els.forEach((el) => observer.observe(el));
}

let spotlightTimer = null;

function updateSearchLockState(docsCount) {
  const hasDocs = Number(docsCount) > 0;
  state.hasDocuments = hasDocs;

  const searchForm = $("searchForm");
  const promptInput = $("promptInput");
  const routeBtn = $("routeBtn");
  const pillars = document.querySelector(".quick-pillars");

  if (!searchForm || !promptInput || !routeBtn) return;

  if (hasDocs) {
    searchForm.classList.remove("search-locked");
    routeBtn.classList.remove("btn-guided");
    routeBtn.innerHTML = 'Analizar solicitud <span class="btn-arrow" aria-hidden="true">&#8594;</span>';
    promptInput.readOnly = false;
    promptInput.placeholder =
      "Ej: Crea la guía GFPI-F-135 para establecer requisitos de la solución de software...";
    pillars?.classList.remove("pillars-locked");
  } else {
    searchForm.classList.add("search-locked");
    routeBtn.classList.add("btn-guided");
    routeBtn.innerHTML = 'Subir PDF primero <span class="btn-arrow" aria-hidden="true">&#8595;</span>';
    promptInput.readOnly = true;
    promptInput.placeholder =
      "Sube tu Diseño Curricular o documento curricular en PDF para activar el asistente...";
    pillars?.classList.add("pillars-locked");
  }
}

function guideToLibrary() {
  const biblioteca = $("biblioteca");
  const stage = $("uploadStage");
  if (biblioteca) {
    biblioteca.scrollIntoView({ behavior: "smooth", block: "start" });
  }
  if (stage) {
    stage.classList.remove("upload-spotlight");
    void stage.offsetWidth;
    stage.classList.add("upload-spotlight");
    if (spotlightTimer) clearTimeout(spotlightTimer);
    spotlightTimer = setTimeout(() => stage.classList.remove("upload-spotlight"), 1600);
  }
  showToast("Sube tu Diseño Curricular o documento curricular en PDF para continuar");
}

async function refreshHealth() {
  try {
    const h = await apiJson("/api/v1/health");
    state.health = h;
    const dot = $("statusDot");
    const txt = $("statusText");
    animateCounter($("statDocs"), h.documents_count);
    animateCounter($("statChunks"), h.chunks_count);
    updateSearchLockState(h.documents_count);
    if (h.llm_ready) {
      dot.classList.add("ok");
      const providers = [];
      if (h.has_gemini_key) providers.push("Gemini");
      if (h.has_groq_key) providers.push("Groq");
      txt.textContent = `IA lista (${providers.join(" + ")})`;
      if ($("statMode")) $("statMode").textContent = providers.join(" + ");
      $("noKeyBanner").classList.add("hidden");
    } else {
      dot.classList.remove("ok");
      txt.textContent = "Modo Local FTS5";
      if ($("statMode")) $("statMode").textContent = "Local FTS5";
      $("noKeyBanner").classList.remove("hidden");
    }
  } catch (err) {
    $("statusText").textContent = "Error de conexión local";
  }
}

function truncateLabel(text, maxLen = 78) {
  const clean = String(text || "").trim();
  return clean.length > maxLen ? `${clean.slice(0, maxLen - 1)}…` : clean;
}

async function loadDocumentStructure(docId) {
  const cascadeRow = $("curricularCascadeRow");
  const compSel = $("competencySelect");
  const rapSel = $("rapSelect");
  if (!cascadeRow || !compSel || !rapSel) return;

  state.competencies = [];
  compSel.innerHTML = '<option value="">2. Seleccionar Competencia (técnica o transversal)...</option>';
  rapSel.innerHTML = '<option value="">3. Seleccionar Resultado de Aprendizaje (RAP)...</option>';

  if (!docId) {
    cascadeRow.classList.add("hidden");
    return;
  }

  try {
    const data = await apiJson(`/api/v1/documents/${docId}/structure`);
    const comps = Array.isArray(data.competencies) ? data.competencies : [];
    state.competencies = comps;
    if (!comps.length) {
      cascadeRow.classList.add("hidden");
      return;
    }
    comps.forEach((c, idx) => {
      const opt = document.createElement("option");
      opt.value = String(idx);
      const code = c.code ? `[${c.code}] ` : "";
      const hrs = c.hours ? ` (${c.hours})` : "";
      const fullLabel = `${code}${c.name}${hrs}`;
      opt.textContent = truncateLabel(fullLabel, 72);
      opt.title = fullLabel;
      compSel.appendChild(opt);
    });
    cascadeRow.classList.remove("hidden");
  } catch {
    cascadeRow.classList.add("hidden");
  }
}

function updateExportButtons(artifactId, artifactType, payload) {
  const docxBtn = $("downloadDocxBtn");
  const xlsxBtn = $("downloadXlsxBtn");
  if (!artifactId) {
    docxBtn?.classList.add("hidden");
    xlsxBtn?.classList.add("hidden");
    return;
  }
  const isExcel =
    artifactType === "GFPI_F134_MATRIX" ||
    artifactType === "PROJECT_FORMATIVO" ||
    Array.isArray(payload?.filas) ||
    Array.isArray(payload?.fases_proyecto);

  if (isExcel) {
    xlsxBtn?.classList.remove("hidden");
    docxBtn?.classList.add("hidden");
  } else {
    docxBtn?.classList.remove("hidden");
    xlsxBtn?.classList.add("hidden");
  }
}

async function refreshDocuments() {
  const docs = await apiJson("/api/v1/documents");
  $("docsCountBadge").textContent = `${docs.length} PDF${docs.length === 1 ? "" : "s"}`;

  const filter = $("docFilter");
  const prevVal = filter.value;
  filter.innerHTML = '<option value="">Todos los PDFs indexados</option>';
  for (const d of docs) {
    const opt = document.createElement("option");
    opt.value = String(d.id);
    const code = d.program_code ? `[${d.program_code}] ` : "";
    opt.textContent = `${code}${d.filename} (${d.page_count} págs.)`;
    filter.appendChild(opt);
  }
  filter.value = prevVal;
  if (!filter.value && docs.length === 1) {
    filter.value = String(docs[0].id);
  }
  await loadDocumentStructure(filter.value);

  const list = $("docsList");
  if (!docs.length) {
    list.innerHTML =
      '<p class="empty-state-msg">Aún no hay PDFs indexados. Sube un Diseño Curricular o lineamiento GFPI para empezar.</p>';
    return;
  }

  list.innerHTML = docs
    .map(
      (d) => `
      <div class="doc-item">
        <div>
          <strong>${escapeHtml(d.filename)}</strong>
          <div class="doc-sub">
            <span class="badge">${escapeHtml(d.doc_type)}</span>
            ${d.program_code ? `<span class="badge badge-green">${escapeHtml(d.program_code)}</span>` : ""}
            ${d.page_count} págs. · ${d.chunks_count} fragmentos
          </div>
        </div>
        <button class="btn btn-danger-outline btn-sm" data-delete-doc="${d.id}" type="button">Eliminar</button>
      </div>`
    )
    .join("");

  list.querySelectorAll("[data-delete-doc]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const id = btn.getAttribute("data-delete-doc");
      if (!confirm("¿Eliminar este PDF y todos sus fragmentos del índice local?")) return;
      await apiJson(`/api/v1/documents/${id}`, { method: "DELETE" });
      await Promise.all([refreshDocuments(), refreshHealth()]);
    });
  });
}

async function refreshArtifacts() {
  const items = await apiJson("/api/v1/artifacts");
  animateCounter($("statArtifacts"), items.length);
  const list = $("artifactsList");
  if (!items.length) {
    list.innerHTML =
      '<p class="empty-state-msg">Aquí aparecerán los borradores GFPI-F-135, matrices y listas de chequeo que generes.</p>';
    return;
  }

  list.innerHTML = items
    .map((a) => {
      const ratingBadge =
        a.instructor_rating === 1
          ? '<span class="badge badge-green">Útil</span>'
          : a.instructor_rating === 0
          ? '<span class="badge">Ajustar</span>'
          : "";
      return `
        <div class="artifact-item">
          <div>
            <strong>${escapeHtml(a.title)}</strong>
            <div class="doc-sub">
              <span class="badge">${escapeHtml(a.artifact_type)}</span> ${ratingBadge}
            </div>
          </div>
          <button class="btn btn-secondary btn-sm" data-open-artifact="${a.id}" type="button">Ver</button>
        </div>`;
    })
    .join("");

  const byId = new Map(items.map((a) => [String(a.id), a]));
  list.querySelectorAll("[data-open-artifact]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const art = byId.get(btn.getAttribute("data-open-artifact"));
      if (!art) return;
      state.currentArtifactId = art.id;
      state.currentArtifactType = art.artifact_type;
      state.currentPayload = art.payload;
      $("resultSection").classList.remove("hidden");
      $("resultLoader").classList.add("hidden");
      $("resultTitle").textContent = art.title;
      $("resultMeta").textContent = `Borrador guardado #${art.id} · Tipo: ${art.artifact_type}`;
      $("resultContent").innerHTML = renderStructuredPayload(art.artifact_type, art.payload);
      updateExportButtons(art.id, art.artifact_type, art.payload);
      $("citationsWrapper").classList.add("hidden");
      $("feedbackBar").classList.remove("hidden");
      $("feedbackNotes").value = art.instructor_notes || "";
      $("feedbackStatus").textContent = "";
      $("resultSection").scrollIntoView({ behavior: "smooth" });
    });
  });
}

function renderActivityCardHtml(act, includeEval = false) {
  if (!act || typeof act !== "object") return "";
  return `
    <div class="moment-block">
      ${act.nombre_evidencia ? `<p><strong><u>${escapeHtml(act.nombre_evidencia)}</u></strong></p>` : ""}
      <h4>${escapeHtml(`${act.codigo || ""} ${act.titulo || ""}`.trim())}</h4>
      ${act.descripcion ? `<p><strong>Descripción de la actividad:</strong> ${escapeHtml(act.descripcion)}</p>` : ""}
      ${act.entregable ? `<p><strong>Entregable:</strong> ${escapeHtml(act.entregable)}</p>` : ""}
      ${includeEval ? `<p><strong>Nota: esta actividad es calificable.</strong></p>` : ""}
      ${act.criterio_evaluacion_literal ? `<p><strong>Criterio de Evaluación:</strong> ${escapeHtml(act.criterio_evaluacion_literal)}</p>` : ""}
      <p><strong>Ambiente requerido:</strong> ${escapeHtml(act.ambiente_requerido || "")}</p>
      <p><strong>Estrategias o técnicas didácticas activas:</strong> ${escapeHtml(act.estrategias_didacticas || "")}</p>
      <p><strong>Materiales de formación:</strong> ${escapeHtml(act.materiales_formacion || "")}</p>
      ${act.material_apoyo ? `<p><strong>Material de apoyo:</strong> ${escapeHtml(act.material_apoyo)}</p>` : ""}
      ${includeEval && act.evidencias_aprendizaje ? `<p><strong>Evidencias de aprendizaje:</strong> ${escapeHtml(act.evidencias_aprendizaje)}</p>` : ""}
      ${includeEval && act.instrumentos_evaluacion ? `<p><strong>Instrumentos de evaluación:</strong> ${escapeHtml(act.instrumentos_evaluacion)}</p>` : ""}
      <p><strong>Duración de la actividad:</strong> ${escapeHtml(act.duracion_horas || "")}</p>
    </div>
  `;
}

function renderStructuredPayload(actionOrType, payload, fallbackMarkdown = "") {
  if (!payload || payload.abstained) {
    const msg =
      payload?.resumen_markdown ||
      payload?.reason ||
      payload?.respuesta_directa ||
      fallbackMarkdown ||
      "Sin evidencia suficiente en los PDFs cargados.";
    return `<div class="banner banner-warn banner-flush"><div><strong>Sin evidencia suficiente:</strong> ${escapeHtml(msg)}</div></div>`;
  }

  // GFPI-F-135 V04 Official 8-Section Guía de Aprendizaje
  if (
    payload.reflexion_inicial ||
    payload.apropiacion ||
    payload.momentos ||
    actionOrType === "DRAFT_GFPI_F135" ||
    actionOrType === "GFPI_F135_ACTIVITY"
  ) {
    const idf = payload.identificacion || {};
    const evals = Array.isArray(payload.evaluacion) ? payload.evaluacion : [];
    const raps = Array.isArray(idf.raps_literales) ? idf.raps_literales : [];
    const aprop = Array.isArray(payload.apropiacion) ? payload.apropiacion : [];
    const transf = Array.isArray(payload.transferencia) ? payload.transferencia : [];
    const glosario = Array.isArray(payload.glosario) ? payload.glosario : [];
    const refs = Array.isArray(payload.referentes_bibliograficos) ? payload.referentes_bibliograficos : [];
    const ctrl = payload.control_documento || {};

    return `
      <h3>FORMATO GUÍA DE APRENDIZAJE (GFPI-F-135 V04)</h3>

      <h4>1. IDENTIFICACIÓN DE LA GUÍA DE APRENDIZAJE</h4>
      <table class="sena-table">
        <tr><th class="col-label-w26">Denominación del Programa</th><td>${escapeHtml(idf.programa || "")}</td></tr>
        <tr><th>Código del Programa</th><td>${escapeHtml(idf.codigo_programa || "")}</td></tr>
        <tr><th>Nombre del Proyecto Formativo</th><td>${escapeHtml(idf.nombre_proyecto || "")}</td></tr>
        <tr><th>Fase del Proyecto</th><td>${escapeHtml(idf.fase_proyecto || "")}</td></tr>
        <tr><th>Actividad de Proyecto Formativo</th><td>${escapeHtml(idf.actividad_proyecto || "")}</td></tr>
        <tr><th>Competencia</th><td>${escapeHtml(idf.competencia || "")}</td></tr>
        <tr><th>Resultados de Aprendizaje (Literales)</th><td>${raps.map((r) => `• ${escapeHtml(r)}`).join("<br/>")}</td></tr>
        <tr><th>Duración de la Guía</th><td>${escapeHtml(idf.duracion_horas || "")}</td></tr>
      </table>

      ${payload.presentacion ? `<h4>2. PRESENTACIÓN</h4><p>${escapeHtml(payload.presentacion)}</p>` : ""}

      <h4>3. FORMULACIÓN DE LAS ACTIVIDADES DE APRENDIZAJE</h4>
      ${payload.descripcion_actividades ? `<p><strong>Descripción de la(s) Actividad(es):</strong> ${escapeHtml(payload.descripcion_actividades)}</p>` : ""}

      <h4>3.1 Actividades de reflexión inicial</h4>
      ${
        payload.reflexion_inicial
          ? renderActivityCardHtml(payload.reflexion_inicial, false)
          : `<div class="moment-block"><p>${escapeHtml(payload.momentos?.reflexion_inicial || "")}</p></div>`
      }

      <h4>3.2 Actividades de contextualización e identificación de conocimientos necesarios</h4>
      ${
        payload.contextualizacion
          ? renderActivityCardHtml(payload.contextualizacion, false)
          : `<div class="moment-block"><p>${escapeHtml(payload.momentos?.contextualizacion || "")}</p></div>`
      }

      <h4>3.3 Actividades de apropiación del conocimiento</h4>
      ${
        aprop.length
          ? aprop.map((a) => renderActivityCardHtml(a, true)).join("")
          : `<div class="moment-block"><p>${escapeHtml(payload.momentos?.apropiacion_conocimiento || "")}</p></div>`
      }

      <h4>3.4 Actividades de Transferencia del Conocimiento</h4>
      ${
        transf.length
          ? transf.map((a) => renderActivityCardHtml(a, true)).join("")
          : `<div class="moment-block"><p>${escapeHtml(payload.momentos?.transferencia_conocimiento || "")}</p></div>`
      }

      <h4>4. PLANTEAMIENTO DE EVIDENCIAS DE APRENDIZAJE PARA LA EVALUACIÓN</h4>
      <table class="sena-table">
        <thead>
          <tr>
            <th>Fase del proyecto</th>
            <th>Actividad del proyecto</th>
            <th>Actividad de Aprendizaje</th>
            <th>Evidencias de Aprendizaje</th>
            <th>Criterios de Evaluación (Literal)</th>
            <th>Técnicas e Instrumentos</th>
          </tr>
        </thead>
        <tbody>
          ${evals
            .map(
              (ev) => `<tr>
                <td>${escapeHtml(ev.fase_proyecto || idf.fase_proyecto || "")}</td>
                <td>${escapeHtml(ev.actividad_proyecto || idf.actividad_proyecto || "")}</td>
                <td>${escapeHtml(ev.actividad_aprendizaje || "")}</td>
                <td><strong>${escapeHtml(ev.tipo_evidencia || "")}</strong><br/>${escapeHtml(ev.evidencia || "")}${ev.forma_entrega ? `<br/><em>Entrega: ${escapeHtml(ev.forma_entrega)}</em>` : ""}</td>
                <td>${escapeHtml(ev.criterio_evaluacion_literal || "")}</td>
                <td>${escapeHtml(ev.tecnica_instrumento || "")}</td>
              </tr>`
            )
            .join("")}
        </tbody>
      </table>

      ${
        glosario.length
          ? `<h4>5. GLOSARIO DE TÉRMINOS</h4><ul>${glosario
              .map((g) => `<li><strong>${escapeHtml(g.termino)}:</strong> ${escapeHtml(g.definicion)}</li>`)
              .join("")}</ul>`
          : ""
      }

      ${
        refs.length
          ? `<h4>6. REFERENTES BIBLIOGRÁFICOS</h4><ul>${refs.map((r) => `<li>${escapeHtml(r)}</li>`).join("")}</ul>`
          : ""
      }

      <h4>7. CONTROL DEL DOCUMENTO</h4>
      <table class="sena-table">
        <thead><tr><th>Rol</th><th>Nombre</th><th>Cargo</th><th>Dependencia</th><th>Fecha</th></tr></thead>
        <tbody>
          <tr>
            <td><strong>Autor (es)</strong></td>
            <td>${escapeHtml(ctrl.nombre || "")}</td>
            <td>${escapeHtml(ctrl.cargo || "Instructor")}</td>
            <td>${escapeHtml(ctrl.dependencia || "Formación")}</td>
            <td>${escapeHtml(ctrl.fecha || "")}</td>
          </tr>
        </tbody>
      </table>
    `;
  }

  // Proyecto Formativo 2026 (8 official sections -> Excel .xlsx)
  if (payload.informacion_basica || Array.isArray(payload.fases_proyecto) || actionOrType === "DRAFT_PROJECT_FORMATIVO" || actionOrType === "PROJECT_FORMATIVO") {
    const info = payload.informacion_basica || {};
    const alc = payload.alcance || {};
    const fases = Array.isArray(payload.fases_proyecto) ? payload.fases_proyecto : [];
    return `
      <h3>FORMATO PROYECTO FORMATIVO 2026 (Exportable a Excel .xlsx)</h3>
      <h4>1. INFORMACIÓN BÁSICA DEL PROYECTO</h4>
      <table class="sena-table">
        <tr><th class="col-label-w26">Nombre del Proyecto</th><td>${escapeHtml(info.nombre_proyecto || "")}</td></tr>
        <tr><th>Tiempo estimado (meses)</th><td>${escapeHtml(info.tiempo_meses || "")}</td></tr>
        <tr><th>Planteamiento del Problema</th><td>${escapeHtml(info.planteamiento_problema || "")}</td></tr>
        <tr><th>Justificación</th><td>${escapeHtml(info.justificacion || "")}</td></tr>
        <tr><th>Objetivo General</th><td>${escapeHtml(info.objetivo_general || "")}</td></tr>
      </table>
      <h4>2. ALCANCE E IMPACTOS</h4>
      <table class="sena-table">
        <tr><th class="col-label-w26">Beneficiarios</th><td>${escapeHtml(alc.beneficiarios || "")}</td></tr>
        <tr><th>Impacto Social / Económico</th><td>${escapeHtml(alc.impacto_social || "")}<br/>${escapeHtml(alc.impacto_economico || "")}</td></tr>
        <tr><th>Impacto Ambiental / Tecnológico</th><td>${escapeHtml(alc.impacto_ambiental || "")}<br/>${escapeHtml(alc.impacto_tecnologico || "")}</td></tr>
      </table>
      <h4>7. FASES DEL PROYECTO FORMATIVO</h4>
      <table class="sena-table">
        <thead>
          <tr><th>Fase</th><th>Actividad de Proyecto</th><th>Duración</th><th>Competencia</th><th>RAP (Literal)</th><th>Recursos</th></tr>
        </thead>
        <tbody>
          ${fases
            .map(
              (f) => `<tr>
                <td><strong>${escapeHtml(f.fase)}</strong></td>
                <td>${escapeHtml(f.actividad_proyecto)}</td>
                <td>${escapeHtml(f.duracion_horas)}</td>
                <td>${escapeHtml(f.competencia)}</td>
                <td>${escapeHtml(f.rap_literal)}</td>
                <td>${escapeHtml(f.recursos)}</td>
              </tr>`
            )
            .join("")}
        </tbody>
      </table>
    `;
  }

  // GFPI-F-134 V04 Matriz de Planeación Pedagógica (16 official columns -> Excel .xlsx)
  if (Array.isArray(payload.filas) || actionOrType === "BUILD_RAP_MATRIX" || actionOrType === "GFPI_F134_MATRIX") {
    const filas = Array.isArray(payload.filas) ? payload.filas : [];
    return `
      <h3>FORMATO PLANEACIÓN PEDAGÓGICA GFPI-F-134 V04 (Exportable a Excel .xlsx)</h3>
      <table class="sena-table">
        <thead>
          <tr>
            <th>Fase / Act. Proyecto</th>
            <th>Competencia / RAP (Literal)</th>
            <th>Saberes de Saber (4.6.2)</th>
            <th>Saberes de Proceso (4.6.1)</th>
            <th>Criterios de Evaluación (Literal)</th>
            <th>Actividades de Aprendizaje</th>
            <th>Horas (Dir / Ind)</th>
            <th>Evidencias y Estrategias</th>
          </tr>
        </thead>
        <tbody>
          ${filas
            .map(
              (f) => `<tr>
                <td><strong>${escapeHtml(f.fase)}</strong><br/>${escapeHtml(f.actividad_proyecto)}</td>
                <td><strong>${escapeHtml(f.competencia)}</strong><br/>${escapeHtml(f.rap_literal)}</td>
                <td class="pre-wrap-text">${escapeHtml(f.saberes_saber || "")}</td>
                <td class="pre-wrap-text">${escapeHtml(f.saberes_proceso || "")}</td>
                <td class="pre-wrap-text">${escapeHtml(f.criterio_evaluacion_literal || "")}</td>
                <td class="pre-wrap-text">${escapeHtml(f.actividad_aprendizaje || "")}</td>
                <td>Dir: ${escapeHtml(f.horas_directas ?? "")}<br/>Ind: ${escapeHtml(f.horas_independientes ?? "")}</td>
                <td class="pre-wrap-text">${escapeHtml(f.evidencia_descripcion || f.evidencia_tipo || "")}<br/><em>${escapeHtml(f.estrategia_didactica || "")}</em></td>
              </tr>`
            )
            .join("")}
        </tbody>
      </table>
    `;
  }

  // Checklist / Instrumento de Evaluación
  if (Array.isArray(payload.items) || actionOrType === "BUILD_CHECKLIST" || actionOrType === "CHECKLIST") {
    const items = Array.isArray(payload.items) ? payload.items : [];
    return `
      <h3>Lista de Chequeo / Instrumento de Evaluación</h3>
      <p><strong>Programa:</strong> ${escapeHtml(payload.programa || "")} · <strong>RAP:</strong> ${escapeHtml(payload.rap_literal || "")}</p>
      <table class="sena-table">
        <thead>
          <tr>
            <th>#</th>
            <th>Criterio de Evaluación (Literal)</th>
            <th>Indicador Verificable</th>
            <th>Tipo</th>
            <th>Cumple (Sí/No)</th>
            <th>Observaciones</th>
            <th>Cita</th>
          </tr>
        </thead>
        <tbody>
          ${items
            .map(
              (it, idx) => `<tr>
                <td>${escapeHtml(it.numero ?? idx + 1)}</td>
                <td>${escapeHtml(it.criterio_evaluacion_literal)}</td>
                <td>${escapeHtml(it.indicador_verificable)}</td>
                <td>${escapeHtml(it.tipo_evidencia)}</td>
                <td>[ ] Sí &nbsp; [ ] No</td>
                <td></td>
                <td>${escapeHtml(it.cita)}</td>
              </tr>`
            )
            .join("")}
        </tbody>
      </table>
    `;
  }

  // Consultation with key findings
  if (Array.isArray(payload.hallazgos_clave)) {
    return `
      <p>${escapeHtml(payload.respuesta_directa || fallbackMarkdown)}</p>
      <table class="sena-table">
        <thead><tr><th>Tipo</th><th>Texto Literal del PDF</th><th>Cita</th></tr></thead>
        <tbody>
          ${payload.hallazgos_clave
            .map(
              (h) => `<tr>
                <td><span class="badge">${escapeHtml(h.tipo)}</span></td>
                <td>${escapeHtml(h.texto_literal)}</td>
                <td>${escapeHtml(h.cita)}</td>
              </tr>`
            )
            .join("")}
        </tbody>
      </table>
    `;
  }

  // Local FTS5 search matches
  if (payload.mode === "local_fts5" && Array.isArray(payload.matches)) {
    return `
      <p><strong>Búsqueda exacta local (SQLite FTS5)</strong> — ${payload.matches.length} fragmentos encontrados:</p>
      <table class="sena-table">
        <thead><tr><th>Documento y Página</th><th>Sección</th><th>Extracto literal</th></tr></thead>
        <tbody>
          ${payload.matches
            .map(
              (m) => `<tr>
                <td><strong>${escapeHtml(m.filename)}</strong><br/>Pág. ${m.page_number}</td>
                <td>${escapeHtml(m.section_type)}<br/><em>${escapeHtml(m.section_title || "")}</em></td>
                <td class="pre-wrap-text">${escapeHtml(m.excerpt)}</td>
              </tr>`
            )
            .join("")}
        </tbody>
      </table>
    `;
  }

  return `<div class="pre-wrap-text">${escapeHtml(fallbackMarkdown || JSON.stringify(payload, null, 2))}</div>`;
}

async function handleRouteIntent(e) {
  e.preventDefault();
  if (!state.hasDocuments) {
    guideToLibrary();
    return;
  }
  const prompt = $("promptInput").value.trim();
  if (prompt.length < 3) return;

  $("routeBtn").disabled = true;
  try {
    const res = await apiJson("/api/v1/route-intent", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ user_prompt: prompt }),
    });

    state.currentQueryId = res.query_id;
    state.currentPrompt = prompt;

    $("intentSummary").textContent = res.summary;
    $("intentBadge").textContent = `Intención: ${res.detected_intent}`;

    const iconMap = {
      DRAFT_PROJECT_FORMATIVO: "01",
      BUILD_RAP_MATRIX: "02",
      DRAFT_GFPI_F135: "03",
      BUILD_CHECKLIST: "04",
      CONSULT_CRITERIA: "05",
      LOCAL_SEARCH: "PC",
    };

    const grid = $("actionGrid");
    grid.innerHTML = res.suggested_actions
      .map(
        (act) => `
        <button class="action-card ${act.requires_llm ? "" : "local"}" data-action="${act.action_id}" type="button">
          <span class="action-icon">${iconMap[act.action_id] || "IA"}</span>
          <h3>${escapeHtml(act.label)}</h3>
          <p>${escapeHtml(act.description)}</p>
          <span class="action-link">${act.requires_llm ? "Ejecutar con IA →" : "Buscar en local →"}</span>
        </button>`
      )
      .join("");

    grid.querySelectorAll("[data-action]").forEach((card) => {
      card.addEventListener("click", () => executeAction(card.getAttribute("data-action")));
    });

    $("intentSection").classList.remove("hidden");
    triggerPanelAnimation($("intentSection"));
    $("intentSection").scrollIntoView({ behavior: "smooth", block: "nearest" });
  } catch (err) {
    alert(`Error analizando solicitud: ${err.message}`);
  } finally {
    $("routeBtn").disabled = false;
  }
}

async function executeAction(actionId) {
  $("resultSection").classList.remove("hidden");
  triggerPanelAnimation($("resultSection"));
  $("resultLoader").classList.remove("hidden");
  $("resultContent").innerHTML = "";
  $("citationsWrapper").classList.add("hidden");
  $("feedbackBar").classList.add("hidden");
  $("resultTitle").textContent = "Procesando...";
  $("resultMeta").textContent = "";

  const docFilterVal = $("docFilter").value;
  const compIdx = $("competencySelect")?.value;
  const selectedComp =
    compIdx !== undefined && compIdx !== "" ? state.competencies[Number(compIdx)] : null;
  const selectedRap = $("rapSelect")?.value || null;

  const body = {
    query_id: state.currentQueryId,
    user_prompt: state.currentPrompt,
    action_id: actionId,
    document_id: docFilterVal ? Number(docFilterVal) : null,
    competency_name: selectedComp ? selectedComp.name : null,
    rap_text: selectedRap,
    project_name: $("projectNameInput")?.value.trim() || null,
    project_phase: $("phaseSelect").value || null,
    project_activity: $("projectActivityInput").value.trim() || null,
    instructor_name: $("instructorNameInput")?.value.trim() || null,
  };

  try {
    const res = await apiJson("/api/v1/rag/execute", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });

    state.currentArtifactId = res.artifact_id;
    state.currentPayload = res.structured_payload;
    state.selectedRating = null;

    $("resultLoader").classList.add("hidden");
    $("resultTitle").textContent = res.title;
    $("resultMeta").textContent = `Proveedor: ${res.provider_used} (${res.model_used}) · Latencia: ${res.latency_ms} ms · Citas: ${res.citations.length}`;
    $("resultContent").innerHTML = renderStructuredPayload(
      actionId,
      res.structured_payload,
      res.answer_markdown
    );

    if (res.citations && res.citations.length) {
      $("citationsList").innerHTML = res.citations
        .map(
          (c) => `
          <div class="citation-item">
            <div class="citation-meta">
              <span>#${c.rank_order} · ${escapeHtml(c.filename)}</span>
              <span class="badge badge-green">Pág. ${c.page_number}</span>
              <span class="badge">${escapeHtml(c.section_type)}</span>
              <span class="citation-score">Relevancia: ${Math.round(c.similarity_score * 100)}%</span>
            </div>
            <p class="citation-excerpt">${escapeHtml(c.excerpt)}</p>
          </div>`
        )
        .join("");
      $("citationsWrapper").classList.remove("hidden");
    }

    if (res.artifact_id) {
      updateExportButtons(res.artifact_id, actionId, res.structured_payload);
      $("feedbackBar").classList.remove("hidden");
      $("feedbackNotes").value = "";
      $("feedbackStatus").textContent = "";
    } else {
      updateExportButtons(null, null, null);
    }

    await refreshArtifacts();
  } catch (err) {
    $("resultLoader").classList.add("hidden");
    $("resultTitle").textContent = "No se pudo completar la acción";
    $("resultContent").innerHTML = `<p class="error-text">${escapeHtml(err.message)}</p>`;
  }
}

async function copyRenderedForWord() {
  const html = $("resultContent").innerHTML;
  const plain = $("resultContent").innerText;
  try {
    if (window.ClipboardItem && navigator.clipboard?.write) {
      const item = new ClipboardItem({
        "text/html": new Blob([html], { type: "text/html" }),
        "text/plain": new Blob([plain], { type: "text/plain" }),
      });
      await navigator.clipboard.write([item]);
    } else {
      await navigator.clipboard.writeText(plain);
    }
    const btn = $("copyWordBtn");
    const prev = btn.textContent;
    btn.textContent = "Copiado para Word";
    showToast("Tabla copiada lista para pegar en Word");
    setTimeout(() => (btn.textContent = prev), 1800);
  } catch {
    alert("No se pudo acceder al portapapeles. Selecciona el texto y usa Ctrl+C.");
  }
}

let selectedPdfFile = null;
let uploadResetTimer = null;

function setTravelProgress(pct) {
  const clamped = Math.max(0, Math.min(100, Math.round(pct)));
  $("travelPercent").textContent = `${clamped}%`;
  $("travelFill").style.width = `${clamped}%`;

  const track = $("travelTrack");
  const car = $("travelFileCar");
  if (!track || !car) return;

  const trackWidth = track.clientWidth || 320;
  const minLeft = 58;
  const maxLeft = Math.max(minLeft, trackWidth - 52);
  const pos = minLeft + ((maxLeft - minLeft) * clamped) / 100;
  car.style.left = `${pos}px`;
}

function selectPdfFile(file) {
  if (!file) return;
  if (uploadResetTimer) {
    clearTimeout(uploadResetTimer);
    uploadResetTimer = null;
  }
  if (!file.name.toLowerCase().endsWith(".pdf")) {
    $("uploadStatus").textContent = "Solo se admiten archivos PDF (.pdf).";
    $("uploadStage").classList.add("error");
    return;
  }
  selectedPdfFile = file;
  const stage = $("uploadStage");
  stage.classList.remove("done", "error", "uploading");
  $("travelPlaceholder").classList.add("hidden");
  $("travelFilename").textContent = file.name;
  $("travelFilename").classList.remove("hidden");
  $("travelFileCar").classList.add("visible");
  $("travelHint").textContent = "Archivo listo — presiona Subir e indexar PDF";
  $("uploadStatus").textContent = "";
  setTravelProgress(4);
}

function resetUploadStage(keepStatusMsg = false) {
  if (uploadResetTimer) {
    clearTimeout(uploadResetTimer);
    uploadResetTimer = null;
  }
  selectedPdfFile = null;
  $("pdfFileInput").value = "";
  const stage = $("uploadStage");
  stage.classList.remove("done", "error", "uploading", "dragging");
  $("travelFileCar").classList.remove("visible");
  $("travelFilename").classList.add("hidden");
  $("travelFilename").textContent = "";
  $("travelPlaceholder").classList.remove("hidden");
  $("travelHint").textContent = "Arrastra tu PDF aquí o haz clic en la pista";
  if (!keepStatusMsg) {
    $("uploadStatus").textContent = "";
  }
  setTravelProgress(0);
}

function uploadWithProgress(formData, onProgress) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/v1/documents/upload");
    xhr.upload.addEventListener("progress", (ev) => {
      if (ev.lengthComputable && ev.total > 0) {
        onProgress((ev.loaded / ev.total) * 100);
      }
    });
    xhr.onload = () => {
      let data = {};
      try {
        data = JSON.parse(xhr.responseText || "{}");
      } catch {
        data = {};
      }
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(data);
      } else {
        reject(new Error(data.detail || `Error HTTP ${xhr.status}`));
      }
    };
    xhr.onerror = () => reject(new Error("Error de conexión local al subir el PDF."));
    xhr.send(formData);
  });
}

async function handleUpload(e) {
  e.preventDefault();
  const fileInput = $("pdfFileInput");
  const file = selectedPdfFile || (fileInput.files && fileInput.files[0]);
  if (!file) {
    $("pdfFileInput").click();
    return;
  }

  const formData = new FormData();
  formData.append("file", file);

  const stage = $("uploadStage");
  stage.classList.remove("done", "error");
  stage.classList.add("uploading");
  $("uploadBtn").disabled = true;
  $("travelHint").textContent = "Enviando e indexando fragmentos en SQLite...";
  $("uploadStatus").textContent = "";

  let currentPct = 12;
  setTravelProgress(currentPct);
  const creepTimer = setInterval(() => {
    if (currentPct < 92) {
      currentPct += currentPct < 60 ? 5 : 2;
      setTravelProgress(currentPct);
    }
  }, 220);

  try {
    const res = await uploadWithProgress(formData, (uploadPct) => {
      const mapped = Math.max(currentPct, Math.min(72, 12 + uploadPct * 0.6));
      currentPct = mapped;
      setTravelProgress(currentPct);
    });
    clearInterval(creepTimer);
    setTravelProgress(100);
    $("travelFileCar").classList.remove("visible");
    stage.classList.remove("uploading");
    stage.classList.add("done");
    $("travelHint").textContent = res.duplicate
      ? "Documento verificado (ya estaba en biblioteca)"
      : "¡PDF indexado y listo para consultar!";
    $("uploadStatus").textContent = res.message;
    showToast(res.duplicate ? "PDF ya estaba indexado" : "PDF indexado correctamente");
    selectedPdfFile = null;
    fileInput.value = "";
    await Promise.all([refreshDocuments(), refreshHealth()]);
    uploadResetTimer = setTimeout(() => {
      resetUploadStage(true);
    }, 2200);
  } catch (err) {
    clearInterval(creepTimer);
    setTravelProgress(0);
    $("travelFileCar").classList.remove("visible");
    $("travelPlaceholder").classList.remove("hidden");
    stage.classList.remove("uploading");
    stage.classList.add("error");
    $("travelHint").textContent = "Documento rechazado — no es un Diseño Curricular";
    $("uploadStatus").textContent = err.message;
    showToast("El archivo no es un Diseño Curricular válido");
  } finally {
    $("uploadBtn").disabled = false;
  }
}

async function handleSaveKeys(e) {
  e.preventDefault();
  const gemini = $("geminiKeyInput").value.trim();
  const groq = $("groqKeyInput").value.trim();
  if (!gemini && !groq) {
    $("keyFormMsg").textContent = "Ingresa al menos una clave (Gemini o Groq).";
    return;
  }
  $("saveKeyBtn").disabled = true;
  $("keyFormMsg").textContent = "Guardando en .env local...";
  try {
    const payload = {};
    if (gemini) payload.gemini_api_key = gemini;
    if (groq) payload.groq_api_key = groq;
    const res = await apiJson("/api/v1/setup-key", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    $("keyFormMsg").textContent = res.message;
    showToast("API Key guardada localmente en .env");
    $("geminiKeyInput").value = "";
    $("groqKeyInput").value = "";
    await refreshHealth();
  } catch (err) {
    $("keyFormMsg").textContent = `Error: ${err.message}`;
  } finally {
    $("saveKeyBtn").disabled = false;
  }
}

async function saveFeedback(ratingOverride = null) {
  if (!state.currentArtifactId) return;
  if (ratingOverride !== null) state.selectedRating = ratingOverride;
  try {
    await apiJson(`/api/v1/artifacts/${state.currentArtifactId}/feedback`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        instructor_rating: state.selectedRating,
        instructor_notes: $("feedbackNotes").value.trim() || null,
      }),
    });
    $("feedbackStatus").textContent = "Feedback guardado en gema.db";
    showToast("Calificación guardada");
    await refreshArtifacts();
  } catch (err) {
    $("feedbackStatus").textContent = `Error: ${err.message}`;
  }
}

function initEvents() {
  $("searchForm").addEventListener("submit", handleRouteIntent);
  $("routeBtn").addEventListener("click", (ev) => {
    if (!state.hasDocuments) {
      ev.preventDefault();
      guideToLibrary();
    }
  });
  $("promptInput").addEventListener("click", () => {
    if (!state.hasDocuments) guideToLibrary();
  });
  $("uploadForm").addEventListener("submit", handleUpload);
  $("resetUploadBtn").addEventListener("click", resetUploadStage);

  const dropzone = $("travelDropzone");
  const stage = $("uploadStage");
  const fileInput = $("pdfFileInput");

  dropzone.addEventListener("click", () => fileInput.click());
  dropzone.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter" || ev.key === " ") {
      ev.preventDefault();
      fileInput.click();
    }
  });
  fileInput.addEventListener("change", () => {
    if (fileInput.files && fileInput.files[0]) selectPdfFile(fileInput.files[0]);
  });

  ["dragenter", "dragover"].forEach((evt) => {
    stage.addEventListener(evt, (ev) => {
      ev.preventDefault();
      stage.classList.add("dragging");
    });
  });
  ["dragleave", "drop"].forEach((evt) => {
    stage.addEventListener(evt, (ev) => {
      ev.preventDefault();
      stage.classList.remove("dragging");
    });
  });
  stage.addEventListener("drop", (ev) => {
    const files = ev.dataTransfer?.files;
    if (files && files[0]) selectPdfFile(files[0]);
  });

  $("keyForm").addEventListener("submit", handleSaveKeys);
  $("docFilter").addEventListener("change", () => loadDocumentStructure($("docFilter").value));

  $("competencySelect").addEventListener("change", () => {
    const idx = $("competencySelect").value;
    const rapSel = $("rapSelect");
    rapSel.innerHTML = '<option value="">3. Seleccionar Resultado de Aprendizaje (RAP)...</option>';
    if (idx === "") return;
    const comp = state.competencies[Number(idx)];
    if (!comp || !Array.isArray(comp.raps)) return;
    comp.raps.forEach((rap) => {
      const opt = document.createElement("option");
      opt.value = rap;
      opt.textContent = truncateLabel(rap, 76);
      opt.title = rap;
      rapSel.appendChild(opt);
    });
    if (!$("promptInput").value.trim()) {
      $("promptInput").value = `Competencia: ${comp.name}`;
    }
  });

  $("rapSelect").addEventListener("change", () => {
    const rap = $("rapSelect").value;
    const idx = $("competencySelect").value;
    const comp = idx !== "" ? state.competencies[Number(idx)] : null;
    if (!rap) return;
    const compTxt = comp ? ` de la competencia ${comp.name}` : "";
    $("promptInput").value = `Generar Guía de Aprendizaje GFPI-F-135 V04${compTxt} para el resultado: ${rap}`;
    showToast("RAP seleccionado — listo para generar Guía, Planeación o Rúbrica");
  });

  $("downloadDocxBtn").addEventListener("click", () => {
    if (!state.currentArtifactId) return;
    window.location.href = `/api/v1/artifacts/${state.currentArtifactId}/docx`;
    showToast("Descargando documento Word (.docx)");
  });

  $("downloadXlsxBtn").addEventListener("click", () => {
    if (!state.currentArtifactId) return;
    window.location.href = `/api/v1/artifacts/${state.currentArtifactId}/xlsx`;
    showToast("Descargando formato oficial en Excel (.xlsx)");
  });
  $("copyWordBtn").addEventListener("click", copyRenderedForWord);
  $("copyJsonBtn").addEventListener("click", async () => {
    await navigator.clipboard.writeText(JSON.stringify(state.currentPayload || {}, null, 2));
    const btn = $("copyJsonBtn");
    const prev = btn.textContent;
    btn.textContent = "JSON copiado";
    showToast("Estructura JSON copiada al portapapeles");
    setTimeout(() => (btn.textContent = prev), 1500);
  });
  $("refreshArtifactsBtn").addEventListener("click", refreshArtifacts);
  $("rateUpBtn").addEventListener("click", () => saveFeedback(1));
  $("rateDownBtn").addEventListener("click", () => saveFeedback(0));
  $("saveFeedbackBtn").addEventListener("click", () => saveFeedback(null));

  const openModal = () => {
    $("keyFormMsg").textContent = "";
    $("keyModal").classList.add("open");
  };
  const closeModal = () => $("keyModal").classList.remove("open");
  $("openKeyModalBtn").addEventListener("click", openModal);
  $("bannerSetupBtn").addEventListener("click", openModal);
  $("closeKeyModalBtn").addEventListener("click", closeModal);
  $("keyModal").addEventListener("click", (ev) => {
    if (ev.target === $("keyModal")) closeModal();
  });

  document.querySelectorAll(".chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      if (!state.hasDocuments) {
        guideToLibrary();
        return;
      }
      $("promptInput").value = chip.getAttribute("data-prompt");
      $("promptInput").focus();
    });
  });
}

document.addEventListener("DOMContentLoaded", async () => {
  initTheme();
  initEvents();
  initScrollReveals();
  await Promise.all([refreshHealth(), refreshDocuments(), refreshArtifacts()]);
});
