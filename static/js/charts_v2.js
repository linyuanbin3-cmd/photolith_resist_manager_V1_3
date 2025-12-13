(function () {
  "use strict";

  const el = {
    project: document.getElementById("chProject"),
    layer: document.getElementById("chLayer"),
    step: document.getElementById("chStep"),
    paramKey: document.getElementById("chParamKey"),
    refreshBtn: document.getElementById("chRefreshBtn"),
    renderBtn: document.getElementById("chRenderBtn"),
    trendSub: document.getElementById("chTrendSub"),
    trend: document.getElementById("chTrend"),
    stats: document.getElementById("chStats"),
    toast: document.getElementById("chToast"),
  };

  const state = { bootstrap: null, _t: null };

  function toast(msg, type = "info") {
    if (!el.toast) return;
    el.toast.textContent = msg;
    el.toast.classList.toggle("is-error", type === "error");
    el.toast.classList.add("is-show");
    window.clearTimeout(state._t);
    state._t = window.setTimeout(() => el.toast.classList.remove("is-show"), 2200);
  }

  async function fetchJson(url, options = {}) {
    const resp = await fetch(url, {
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    });
    let payload = null;
    try {
      payload = await resp.json();
    } catch {
      // ignore
    }
    if (!resp.ok) throw new Error(payload?.error || payload?.message || resp.statusText);
    return payload;
  }

  function setOptions(select, values) {
    if (!select) return;
    select.innerHTML = values.map((v) => `<option value="${String(v)}">${String(v)}</option>`).join("");
    if (!values.length) select.value = "";
  }

  function deriveLayerOptions(projects, project) {
    const wafers = projects?.[project] || {};
    const set = new Set();
    for (const w of Object.keys(wafers)) for (const l of wafers[w]) set.add(l);
    return [...set].sort();
  }

  function deriveStepOptions(stepRuns, project, layer) {
    const set = new Set();
    for (const sr of stepRuns || []) {
      const [p, , l] = String(sr.layerRunId || "").split("_");
      if (p !== project || l !== layer) continue;
      set.add(sr.stepCode);
    }
    return [...set].sort();
  }

  function parseLayerRunId(lrid) {
    const parts = String(lrid || "").split("_");
    return { project: parts[0] || "", wafer: parts[1] || "", layer: parts.slice(2).join("_") || "" };
  }

  function renderSparkline(points) {
    if (!points.length) return `<div class="pm-muted">暂无数据</div>`;
    const w = 920;
    const h = 240;
    const pad = 24;
    const xs = points.map((p) => p.x);
    const ys = points.map((p) => p.y);
    const minX = Math.min(...xs);
    const maxX = Math.max(...xs);
    const minY = Math.min(...ys);
    const maxY = Math.max(...ys);
    const sx = (x) => (maxX === minX ? w / 2 : pad + ((x - minX) / (maxX - minX)) * (w - pad * 2));
    const sy = (y) => (maxY === minY ? h / 2 : pad + (1 - (y - minY) / (maxY - minY)) * (h - pad * 2));
    const d = points
      .map((p, i) => `${i === 0 ? "M" : "L"} ${sx(p.x).toFixed(2)} ${sy(p.y).toFixed(2)}`)
      .join(" ");
    const circles = points
      .map((p) => `<circle cx="${sx(p.x).toFixed(2)}" cy="${sy(p.y).toFixed(2)}" r="4" fill="var(--primary)"><title>${p.label}: ${p.y}</title></circle>`)
      .join("");
    return `
      <svg class="ch-svg" viewBox="0 0 ${w} ${h}" role="img" aria-label="Trend">
        <path d="${d}" fill="none" stroke="var(--primary)" stroke-width="3" />
        ${circles}
      </svg>
    `;
  }

  function renderStats(bs, project, layer) {
    if (!el.stats) return;
    const layerRuns = (bs.layerRuns || []).filter((lr) => lr.project === project && lr.layer === layer);
    const stepRuns = bs.stepRuns || [];

    let totalSteps = 0;
    let pendingSteps = 0;
    for (const lr of layerRuns) {
      const lrid = lr.id;
      const steps = stepRuns.filter((sr) => sr.layerRunId === lrid);
      totalSteps += steps.length;
      for (const sr of steps) {
        if ((sr.status || "pending") === "pending") pendingSteps += 1;
      }
    }

    el.stats.innerHTML = `
      <div class="ch-kv">
        <div class="ch-kv-item"><div class="ch-k">LayerRuns</div><div class="ch-v">${layerRuns.length}</div></div>
        <div class="ch-kv-item"><div class="ch-k">StepRuns</div><div class="ch-v">${totalSteps}</div></div>
        <div class="ch-kv-item"><div class="ch-k">Pending（无参数）</div><div class="ch-v">${pendingSteps}</div></div>
      </div>
    `;
  }

  function renderTrend() {
    const bs = state.bootstrap;
    if (!bs) return;
    const project = el.project?.value || "";
    const layer = el.layer?.value || "";
    const stepCode = el.step?.value || "";
    const key = (el.paramKey?.value || "").trim();
    if (!project || !layer || !stepCode || !key) return toast("\u8BF7\u5148\u9009\u62E9\u9879\u76EE/\u5C42/\u6B65\u9AA4\uFF0C\u518D\u8F93\u5165\u53C2\u6570\u540D", "error");

    const layerRuns = (bs.layerRuns || []).filter((lr) => lr.project === project && lr.layer === layer);
    const points = [];

    for (const lr of layerRuns) {
      const lrid = lr.id;
      const wafer = parseLayerRunId(lrid).wafer;
      const sr = (bs.stepRuns || []).find((x) => x.layerRunId === lrid && x.stepCode === stepCode);
      if (!sr) continue;
      const raw = sr.values?.[key];
      const y = typeof raw === "number" ? raw : Number(raw);
      if (!Number.isFinite(y)) continue;
      points.push({ x: Number(wafer) || points.length + 1, y, label: wafer || lrid });
    }

    points.sort((a, b) => a.x - b.x);
    el.trendSub.textContent = `${project} · ${layer} · ${stepCode} · ${key} · N=${points.length}`;
    el.trend.innerHTML = renderSparkline(points);
    renderStats(bs, project, layer);
  }

  async function refresh() {
    const bs = await fetchJson("/api/process/bootstrap");
    state.bootstrap = bs;
    const projects = Object.keys(bs.projects || {}).sort();
    setOptions(el.project, projects);
    const project = el.project?.value || projects[0] || "";
    setOptions(el.layer, deriveLayerOptions(bs.projects, project));
    const layer = el.layer?.value || "";
    setOptions(el.step, deriveStepOptions(bs.stepRuns, project, layer));
    el.trend.innerHTML = ``;
    el.stats.innerHTML = ``;
  }

  function wire() {
    el.refreshBtn?.addEventListener("click", () => refresh().catch((e) => toast(String(e.message || e), "error")));
    el.project?.addEventListener("change", () => {
      const bs = state.bootstrap;
      if (!bs) return;
      setOptions(el.layer, deriveLayerOptions(bs.projects, el.project.value));
      setOptions(el.step, deriveStepOptions(bs.stepRuns, el.project.value, el.layer.value));
    });
    el.layer?.addEventListener("change", () => {
      const bs = state.bootstrap;
      if (!bs) return;
      setOptions(el.step, deriveStepOptions(bs.stepRuns, el.project.value, el.layer.value));
    });
    el.renderBtn?.addEventListener("click", () => {
      try {
        renderTrend();
      } catch (e) {
        toast(String(e?.message || e), "error");
      }
    });
  }

  wire();
  refresh().catch((e) => toast(String(e.message || e), "error"));
})();
