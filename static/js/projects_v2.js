(function () {
  "use strict";

  const BASELINES = {
    Z4_V1: {
      layers: {
        CPW: {
          version: "v1.0",
          steps: [
            {
              stepId: "coat",
              name: "Coat（旋涂）",
              fields: [
                { key: "resist", label: "Resist", type: "text", unit: "", default: "AZ" },
                { key: "spin_rpm", label: "Spin", type: "number", unit: "rpm", default: 3000 },
                { key: "spin_s", label: "Time", type: "number", unit: "s", default: 30 },
              ],
            },
            {
              stepId: "prebake",
              name: "Pre-bake（前烘）",
              fields: [
                { key: "temp_c", label: "Temp", type: "number", unit: "°C", default: 110 },
                { key: "time_s", label: "Time", type: "number", unit: "s", default: 90 },
              ],
            },
            {
              stepId: "expose",
              name: "Expose（曝光）",
              fields: [
                { key: "tool", label: "Tool", type: "text", unit: "", default: "MA6" },
                { key: "dose", label: "Dose", type: "number", unit: "mJ/cm²", default: 120 },
              ],
            },
            {
              stepId: "peb",
              name: "PEB（后烘）",
              fields: [
                { key: "temp_c", label: "Temp", type: "number", unit: "°C", default: 115 },
                { key: "time_s", label: "Time", type: "number", unit: "s", default: 60 },
              ],
            },
            {
              stepId: "develop",
              name: "Develop（显影）",
              fields: [
                { key: "developer", label: "Developer", type: "text", unit: "", default: "MIF 300" },
                { key: "time_s", label: "Time", type: "number", unit: "s", default: 45 },
              ],
            },
            {
              stepId: "inspect",
              name: "Inspect（检查）",
              fields: [{ key: "defect", label: "Defect", type: "text", unit: "", default: "" }],
            },
          ],
        },
      },
    },
    Z4_V2: {
      layers: {
        CPW: {
          version: "v2.1",
          steps: [
            { stepId: "coat", name: "Coat（旋涂）", fields: [{ key: "spin_rpm", label: "Spin", type: "number", unit: "rpm", default: 3200 }] },
            { stepId: "prebake", name: "Pre-bake（前烘）", fields: [{ key: "temp_c", label: "Temp", type: "number", unit: "°C", default: 115 }] },
            { stepId: "expose", name: "Expose（曝光）", fields: [{ key: "dose", label: "Dose", type: "number", unit: "mJ/cm²", default: 110 }] },
            { stepId: "peb", name: "PEB（后烘）", fields: [{ key: "time_s", label: "Time", type: "number", unit: "s", default: 70 }] },
            { stepId: "develop", name: "Develop（显影）", fields: [{ key: "time_s", label: "Time", type: "number", unit: "s", default: 50 }] },
            { stepId: "inspect", name: "Inspect（检查）", fields: [{ key: "result", label: "Result", type: "text", unit: "", default: "OK" }] },
          ],
        },
      },
    },
  };

  const state = {
    runs: {},
    currentRunId: null,
    selectedStepUid: null,
    bootstrap: null,
    templates: [],
    ui: { toastTimer: null },
    persistedRunIds: new Set(),
    schemaCache: new Map(),
  };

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

  function $(id) {
    return document.getElementById(id);
  }

  const el = {
    project: $("pmProject"),
    wafer: $("pmWafer"),
    layer: $("pmLayer"),
    runId: $("pmRunId"),
    baselineVersion: $("pmBaselineVersion"),
    createBtn: $("pmCreateBtn"),
    importBtn: $("pmImportBtn"),
    exportBtn: $("pmExportBtn"),
    importFile: $("pmImportFile"),
    timeline: $("pmTimeline"),
    timelineSubtitle: $("pmTimelineSubtitle"),
    runStatusPill: $("pmRunStatusPill"),
    stepForm: $("pmStepForm"),
    selectedStepTitle: $("pmSelectedStepTitle"),
    stepNote: $("pmStepNote"),
    saveNoteBtn: $("pmSaveNoteBtn"),
    markDoneBtn: $("pmMarkDoneBtn"),
    skipBtn: $("pmSkipBtn"),
    skipReasonBox: $("pmSkipReasonBox"),
    skipReason: $("pmSkipReason"),
    confirmSkipBtn: $("pmConfirmSkipBtn"),
    cancelSkipBtn: $("pmCancelSkipBtn"),
    reworkBtn: $("pmReworkBtn"),
    runsList: $("pmRunsList"),
    currentRunId: $("pmCurrentRunId"),
    currentCounts: $("pmCurrentCounts"),
    jumpFirstBtn: $("pmJumpFirstBtn"),
    jumpNextBtn: $("pmJumpNextBtn"),
    toast: $("pmToast"),
    darkBtn: $("pmDarkBtn"),
    compareBtn: $("pmCompareBtn"),
    compareModal: $("pmCompareModal"),
    compareA: $("pmCompareA"),
    compareB: $("pmCompareB"),
    doCompareBtn: $("pmDoCompareBtn"),
    compareResult: $("pmCompareResult"),
  };

  function escapeHtml(value) {
    return String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  }

  function cssEscape(value) {
    if (window.CSS && typeof window.CSS.escape === "function") return window.CSS.escape(value);
    return String(value).replace(/[^a-zA-Z0-9_\\-]/g, "\\$&");
  }

  function toast(message, type = "info") {
    if (!el.toast) return;
    if (state.ui.toastTimer) window.clearTimeout(state.ui.toastTimer);
    el.toast.textContent = message;
    el.toast.classList.toggle("is-error", type === "error");
    el.toast.classList.add("is-show");
    state.ui.toastTimer = window.setTimeout(() => {
      el.toast.classList.remove("is-show");
    }, 2200);
  }

  function pad2(value) {
    const s = String(value ?? "").trim();
    if (!s) return "01";
    const n = Number.parseInt(s, 10);
    if (Number.isNaN(n)) return s.padStart(2, "0").slice(-2);
    return String(Math.max(0, n)).padStart(2, "0").slice(-2);
  }

  function uid() {
    return `s_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 8)}`;
  }

  function deepClone(v) {
    return JSON.parse(JSON.stringify(v));
  }

  function schemaId(project, layer, baseStepId) {
    return `SCHEMA_${project}_${layer}_${baseStepId}`;
  }

  function normalizeSchemaRow(row) {
    if (!row || typeof row !== "object") return null;
    const key = String(row.key || row.name || "").trim();
    if (!key) return null;
    const label = String(row.label || row.name || key).trim() || key;
    const type = row.type === "number" ? "number" : "text";
    return { key, label, type };
  }

  async function getSchemaFields(project, layer, baseStepId) {
    const id = schemaId(project, layer, baseStepId);
    if (state.schemaCache.has(id)) return state.schemaCache.get(id);
    const res = await fetchJson(
      `/api/process/params?project=${encodeURIComponent(project)}&layer=${encodeURIComponent(layer)}&stepId=${encodeURIComponent(baseStepId)}`
    );
    const rows = (res.schema || []).filter((v) => v && typeof v === "object");
    const fields = rows.map(normalizeSchemaRow).filter(Boolean);
    state.schemaCache.set(id, fields);
    return fields;
  }

  function applySchemaToStep(step, schemaFields) {
    if (!schemaFields || !schemaFields.length) return;
    step.fields = schemaFields.map((f) => ({
      key: f.key,
      label: f.label,
      type: f.type,
      unit: f.unit || "",
      default: f.default ?? "",
      min: f.min,
      max: f.max,
      required: Boolean(f.required),
    }));
    step.values = step.values ?? {};
    for (const f of step.fields) {
      if (step.values[f.key] === undefined) step.values[f.key] = f.default ?? "";
    }
  }

  function stepBackendCode(step) {
    return step.backendCode || step.stepId;
  }

  async function persistRunBasics(run) {
    if (!run) return;
    // Keep allowing new rework nodes after initial sync.
    if (!state.persistedRunIds.has(run.runId)) {
      await fetchJson("/api/process/layer-runs", {
        method: "POST",
        body: JSON.stringify({ project: run.project, wafer: run.wafer, layer: run.layer }),
      });
      state.persistedRunIds.add(run.runId);
    }
    const steps = [...(run.stepInstances || [])].filter((s) => s.meta?.isRework)
      .sort((a, b) => a.order - b.order)
      .map((s) => ({
        stepCode: stepBackendCode(s),
        stepName: `Rework · ${s.name}`,
        equipment: "",
        sortOrder: s.order,
        status: s.status || "rework",
        values: s.values || {},
      }));
    if (!steps.length) return;
    await fetchJson("/api/process/step-runs", {
      method: "POST",
      body: JSON.stringify({ layerRunId: run.runId, steps }),
    });
  }

  async function persistStepParams(run, step) {
    if (!run || !step) return;
    await persistRunBasics(run);
    const stepRunId = `${run.runId}_${stepBackendCode(step)}`;
    const payload = {
      ...(step.values || {}),
      _kind: "values",
      _status: step.status || "pending",
      _note: step.note || "",
      _skippedReason: step.skippedReason || "",
      _updatedAt: new Date().toISOString(),
      _baseStepId: step.meta?.baseStepId || step.stepId,
    };
    await fetchJson(`/api/process/step-runs/${encodeURIComponent(stepRunId)}`, {
      method: "PUT",
      body: JSON.stringify({ status: step.status || "pending", values: payload }),
    });
  }

  function getBaseline(project, layer) {
    const p = BASELINES[project];
    const l = p?.layers?.[layer];
    return l ? { project, layer, version: l.version, steps: l.steps } : null;
  }

  function buildRunId(project, wafer2, layer) {
    return `${project}_${wafer2}_${layer}`;
  }

  function getCurrentRun() {
    if (!state.currentRunId) return null;
    return state.runs[state.currentRunId] ?? null;
  }

  function normalizeOrder(stepInstances) {
    const sorted = [...stepInstances].sort((a, b) => (a.order ?? 0) - (b.order ?? 0));
    sorted.forEach((s, idx) => {
      s.order = idx + 1;
    });
    return sorted;
  }

  function computeCounts(run) {
    const c = { done: 0, skipped: 0, rework: 0, pending: 0 };
    for (const s of run.stepInstances) {
      if (s.status === "done") c.done += 1;
      else if (s.status === "skipped") c.skipped += 1;
      else if (s.status === "rework") c.rework += 1;
      else c.pending += 1;
    }
    return c;
  }

  function statusLabel(status) {
    if (status === "done") return "\u5B8C\u6210";
    if (status === "skipped") return "\u8DF3\u8FC7";
    if (status === "rework") return "\u8FD4\u5DE5";
    return "\u5F85\u6267\u884C";
  }

  function ensureDerivedFields() {
    const project = el.project?.value || "";
    const wafer2 = pad2(el.wafer?.value || "01");
    const layer = el.layer?.value || "";
    if (el.runId) el.runId.value = layer ? buildRunId(project, wafer2, layer) : "";
    const tpl = latestPublishedTemplate(project, layer);
    if (el.baselineVersion) el.baselineVersion.value = tpl?.version ?? "—";
  }

  function publishedTemplates() {
    return (state.templates || []).filter((t) => t && t.status === "published");
  }

  function latestPublishedTemplate(project, layer) {
    const items = publishedTemplates().filter((t) => t.project === project && t.layer === layer);
    if (!items.length) return null;
    return items.slice().sort((a, b) => String(b.updatedAt || "").localeCompare(String(a.updatedAt || "")))[0];
  }

  function layersForProject(project) {
    return publishedTemplates()
      .filter((t) => t.project === project)
      .map((t) => t.layer)
      .filter(Boolean)
      .sort();
  }

  function populateLayers() {
    if (!el.project || !el.layer) return;
    const layers = layersForProject(el.project.value);
    el.layer.innerHTML = layers.map((l) => `<option value="${escapeHtml(l)}">${escapeHtml(l)}</option>`).join("");
    el.layer.value = layers[0] ?? "";
    ensureDerivedFields();
  }

  function populateSelectors() {
    if (!el.project) return;
    const projects = publishedTemplates()
      .map((t) => t.project)
      .filter(Boolean)
      .sort();
    el.project.innerHTML = projects.map((p) => `<option value="${escapeHtml(p)}">${escapeHtml(p)}</option>`).join("");
    el.project.value = projects[0] ?? "";
    populateLayers();
  }

  function parseLayerRunId(lrid) {
    const parts = String(lrid || "").split("_");
    return { project: parts[0] || "", wafer: parts[1] || "", layer: parts.slice(2).join("_") || "" };
  }

  function groupParamsByStepRun(params) {
    const map = new Map();
    for (const p of params || []) {
      const arr = map.get(p.stepRunId) || [];
      arr.push(p);
      map.set(p.stepRunId, arr);
    }
    for (const [k, arr] of map.entries()) {
      arr.sort((a, b) => String(a.createdAt || "").localeCompare(String(b.createdAt || "")));
      map.set(k, arr);
    }
    return map;
  }

  function buildRunFromBackend(lr, stepRuns, paramsMap) {
    const runId = lr.id;
    const tplVersion = lr.templateVersion || "—";
    const instances = stepRuns
      .slice()
      .sort((a, b) => (a.sortOrder ?? 0) - (b.sortOrder ?? 0))
      .map((sr) => {
        const code = sr.stepCode;
        const isRework = String(code).includes("__rw");
        const baseStepId = isRework ? String(code).split("__rw")[0] : code;
        const last = (paramsMap.get(sr.id) || []).slice(-1)[0]?.values ?? null;
        const values = sr.values && typeof sr.values === "object" ? deepClone(sr.values) : deepClone(last || {});
        const status = sr.status || String(values._status || "") || (last ? "done" : "pending");
        return {
          uid: uid(),
          stepId: baseStepId,
          backendCode: code,
          name: sr.stepName || code,
          order: sr.sortOrder ?? 0,
          status,
          skippedReason: String(values._skippedReason || ""),
          note: String(values._note || ""),
          fields: [],
          values,
          meta: { isRework, baseStepId: isRework ? baseStepId : undefined },
        };
      });
    return {
      runId,
      project: lr.project,
      wafer: lr.wafer,
      layer: lr.layer,
      templateVersion: tplVersion,
      createdAt: "",
      stepInstances: normalizeOrder(instances),
    };
  }

  function hydrateRunsFromBootstrap(bs) {
    const paramsMap = groupParamsByStepRun(bs?.params || []);
    const byRun = new Map();
    for (const sr of bs?.stepRuns || []) {
      const arr = byRun.get(sr.layerRunId) || [];
      arr.push(sr);
      byRun.set(sr.layerRunId, arr);
    }
    const nextRuns = {};
    for (const lr of bs?.layerRuns || []) {
      const srs = byRun.get(lr.id) || [];
      nextRuns[lr.id] = buildRunFromBackend(lr, srs, paramsMap);
    }
    state.runs = nextRuns;
  }

  async function refreshFromBackend({ keepCurrent = true } = {}) {
    const [bs, tpl] = await Promise.all([fetchJson("/api/process/bootstrap"), fetchJson("/api/process/templates")]);
    state.bootstrap = bs;
    state.templates = tpl.templates || [];
    hydrateRunsFromBootstrap(bs);
    populateSelectors();
    ensureDerivedFields();
    if (!keepCurrent) state.currentRunId = null;
  }

  async function createRunFromTemplate({ project, wafer, layer, overwrite }) {
    const wafer2 = pad2(wafer);
    const runId = buildRunId(project, wafer2, layer);
    if (state.runs[runId] && !overwrite) return state.runs[runId];

    await fetchJson("/api/process/layer-runs", { method: "POST", body: JSON.stringify({ project, wafer: wafer2, layer }) });
    await refreshFromBackend({ keepCurrent: true });
    const run = state.runs[runId] || null;
    if (!run) throw new Error("Run 创建失败");
    return run;
  }

  function openRun(runId, { selectFirst = true } = {}) {
    const run = state.runs[runId];
    if (!run) return;
    state.currentRunId = runId;
    if (selectFirst) state.selectedStepUid = run.stepInstances[0]?.uid ?? null;
    renderAll();
  }

  function selectStep(stepUid, { scroll = true } = {}) {
    state.selectedStepUid = stepUid;
    renderAll();
    if (!scroll) return;
    const node = el.timeline?.querySelector(`[data-step-uid="${cssEscape(stepUid)}"]`);
    node?.scrollIntoView?.({ behavior: "smooth", block: "nearest", inline: "nearest" });
  }

  function setStepStatus(run, stepUid, status, extra = {}) {
    const step = run.stepInstances.find((s) => s.uid === stepUid);
    if (!step) return;
    step.status = status;
    if (status === "skipped") step.skippedReason = extra.skippedReason ?? step.skippedReason ?? "";
    if (status !== "skipped") step.skippedReason = "";
  }

  function insertReworkAfter(run, stepUid) {
    const idx = run.stepInstances.findIndex((s) => s.uid === stepUid);
    if (idx < 0) return null;
    const base = run.stepInstances[idx];
    const baseCode = stepBackendCode(base);
    const existing = new Set(run.stepInstances.map((s) => stepBackendCode(s)));
    let n = 1;
    let code = `${baseCode}__rw${n}`;
    while (existing.has(code)) {
      n += 1;
      code = `${baseCode}__rw${n}`;
    }
    const inserted = {
      uid: uid(),
      stepId: base.stepId,
      backendCode: code,
      name: base.name,
      order: (base.order ?? idx + 1) + 0.5,
      status: "rework",
      skippedReason: "",
      note: "",
      fields: deepClone(base.fields ?? []),
      values: deepClone(base.values ?? {}),
      meta: { isRework: true, baseStepId: base.stepId },
    };
    run.stepInstances.splice(idx + 1, 0, inserted);
    run.stepInstances = normalizeOrder(run.stepInstances);
    return inserted.uid;
  }

  function renderSidebar(run) {
    if (!el.currentRunId || !el.currentCounts) return;
    if (!run) {
      el.currentRunId.textContent = "—";
      el.currentCounts.textContent = "Done 0 · Skip 0 · Rework 0";
      return;
    }
    const c = computeCounts(run);
    el.currentRunId.textContent = run.runId;
    el.currentCounts.textContent = `Done ${c.done} · Skip ${c.skipped} · Rework ${c.rework}`;
  }

  function renderRunHeader(run) {
    if (!el.runStatusPill) return;
    if (!run) {
      el.runStatusPill.textContent = "\u8FDB\u884C\u4E2D";
      return;
    }
    const hasOpen = run.stepInstances.some((s) => s.status === "pending" || s.status === "rework");
    el.runStatusPill.textContent = hasOpen ? "\u8FDB\u884C\u4E2D" : "\u5DF2\u5B8C\u6210";
  }

  function renderTimeline(run) {
    if (!el.timeline) return;
    if (!run) {
      el.timeline.innerHTML = ``;
      return;
    }
    const steps = [...run.stepInstances].sort((a, b) => a.order - b.order);
    const selected = state.selectedStepUid;
    el.timeline.innerHTML = steps
      .map((s) => {
        const isSelected = selected === s.uid ? "is-selected" : "";
        const displayStepId = s.meta?.baseStepId || s.stepId;
        const sub =
          s.status === "skipped" && s.skippedReason
            ? `\u539F\u56E0\uFF1A${s.skippedReason}`
            : `StepID\uFF1A${displayStepId}`;
        const name = s.meta?.isRework ? `Rework · ${s.name}` : s.name;
        return `
          <div class="pm-node ${isSelected}" data-step-uid="${escapeHtml(s.uid)}" role="button" tabindex="0">
            <div class="pm-node-top">
              <div class="pm-node-title">
                <span class="pm-dot status-${escapeHtml(s.status)}"></span>
                <div>
                  <div class="pm-node-name">${escapeHtml(String(s.order))}. ${escapeHtml(name)}</div>
                  <div class="pm-node-sub">${escapeHtml(sub)}</div>
                </div>
              </div>
              <span class="pm-tag status-${escapeHtml(s.status)}">${escapeHtml(statusLabel(s.status))}</span>
            </div>
          </div>
        `;
      })
      .join("");
  }

  function renderStepDetail(run) {
    if (!el.stepForm || !el.selectedStepTitle || !el.stepNote) return;
    if (!run) {
      el.selectedStepTitle.textContent = "";
      el.stepForm.innerHTML = "";
      el.stepNote.value = "";
      return;
    }
    const step = run.stepInstances.find((s) => s.uid === state.selectedStepUid) ?? null;
    if (!step) {
      el.selectedStepTitle.textContent = "";
      el.stepForm.innerHTML = "";
      el.stepNote.value = "";
      return;
    }

    const baseStepId = step.meta?.baseStepId || step.stepId;
    if (!step._schemaFetchStarted) {
      step._schemaFetchStarted = true;
      getSchemaFields(run.project, run.layer, baseStepId)
        .then((schemaFields) => {
          if (Array.isArray(schemaFields) && schemaFields.length) {
            step._schemaApplied = true;
            applySchemaToStep(step, schemaFields);
          } else if (!step._schemaMissingWarned) {
            step._schemaMissingWarned = true;
            toast("\u672A\u914D\u7F6E\u53C2\u6570\u6A21\u677F\uFF08\u6B64\u6B65\u9AA4\u5C06\u663E\u793A\u7A7A\u8868\u5355\uFF09", "info");
            step._schemaApplied = true;
          }
          if (state.selectedStepUid === step.uid) renderStepDetail(run);
        })
        .catch(() => {});
    } else if (!step._schemaApplied) {
      const id = schemaId(run.project, run.layer, baseStepId);
      const cached = state.schemaCache.get(id);
      if (Array.isArray(cached) && cached.length) {
        step._schemaApplied = true;
        applySchemaToStep(step, cached);
      } else if (Array.isArray(cached)) {
        step._schemaApplied = true;
      }
    }

    el.selectedStepTitle.textContent = `${step.order}. ${step.meta?.isRework ? `\u8FD4\u5DE5 \u00B7 ${step.name}` : step.name}\uFF08${statusLabel(
      step.status
    )}\uFF09`;
    el.stepNote.value = step.note ?? "";

    const disabled = step.status === "skipped";
    const fields = step.fields ?? [];
    if (!fields.length) {
      el.stepForm.innerHTML = `<div class="pm-muted">\u672A\u914D\u7F6E\u53C2\u6570\u6A21\u677F\uFF0C\u8BF7\u5230\u300C\u53C2\u6570\u6A21\u677F\u300D\u914D\u7F6E\u5B57\u6BB5\u3002</div>`;
      return;
    }

    const items = fields
      .map((f) => {
        const inputType = f.type === "number" ? "number" : "text";
        const v = step.values?.[f.key];
        const value = v === null || v === undefined ? "" : String(v);
        const minAttr = f.min === undefined ? "" : `min="${escapeHtml(String(f.min))}"`;
        const maxAttr = f.max === undefined ? "" : `max="${escapeHtml(String(f.max))}"`;
        const reqAttr = f.required ? "required" : "";
        return `
          <div class="pm-param">
            <label class="pm-label" for="pmField_${escapeHtml(step.uid)}_${escapeHtml(f.key)}">${escapeHtml(f.label ?? f.key)}</label>
            <div class="pm-param-inline">
              <input
                class="pm-input"
                id="pmField_${escapeHtml(step.uid)}_${escapeHtml(f.key)}"
                data-field-key="${escapeHtml(f.key)}"
                type="${escapeHtml(inputType)}"
                ${disabled ? "disabled" : ""}
                ${reqAttr}
                ${minAttr}
                ${maxAttr}
                value="${escapeHtml(value)}"
              />
              ${f.unit ? `<span class="pm-unit">${escapeHtml(f.unit)}</span>` : ""}
            </div>
          </div>
        `;
      })
      .join("");

    el.stepForm.innerHTML = `
      <div class="pm-param-grid" data-step-uid="${escapeHtml(step.uid)}">${items}</div>
      ${disabled ? `<div class="pm-readonly-note">\u8BE5\u8282\u70B9\u4E3A\u8DF3\u8FC7\uFF1A\u53C2\u6570\u4EC5\u5C55\u793A</div>` : ""}
    `;
  }

  function renderRunsList() {
    if (!el.runsList) return;
    const runIds = Object.keys(state.runs).sort();
    if (!runIds.length) {
      el.runsList.innerHTML = ``;
      return;
    }
    el.runsList.innerHTML = runIds
      .map((id) => {
        const r = state.runs[id];
        const active = id === state.currentRunId;
        const c = computeCounts(r);
        const sub = `${r.project} \u00B7 \u6676\u5706 ${r.wafer} \u00B7 \u5C42 ${r.layer} \u00B7 Template ${r.templateVersion || "—"} \u00B7 \u5B8C\u6210 ${c.done} / \u8DF3\u8FC7 ${c.skipped} / \u8FD4\u5DE5 ${c.rework}`;
        return `
          <div class="pm-run-item">
            <div class="pm-run-meta">
              <div class="pm-run-title">
                <span class="pm-mono">${escapeHtml(id)}</span>
                ${active ? `<span class="pm-tag status-done">\u5F53\u524D</span>` : ""}
              </div>
              <div class="pm-run-sub">${escapeHtml(sub)}</div>
            </div>
            <div class="pm-btn-row">
              <button class="pm-btn pm-btn-soft" type="button" data-open-run="${escapeHtml(id)}">\u6253\u5F00</button>
            </div>
          </div>
        `;
      })
      .join("");
  }

  function renderCompareSelectors() {
    if (!el.compareA || !el.compareB) return;
    const runIds = Object.keys(state.runs).sort();
    const options = runIds.map((id) => `<option value="${escapeHtml(id)}">${escapeHtml(id)}</option>`).join("");
    el.compareA.innerHTML = options;
    el.compareB.innerHTML = options;
    if (runIds.length) {
      el.compareA.value = runIds[0];
      el.compareB.value = runIds[Math.min(1, runIds.length - 1)];
    }
  }

  function renderAll() {
    const run = getCurrentRun();
    ensureDerivedFields();
    renderSidebar(run);
    renderRunHeader(run);
    renderTimeline(run);
    renderStepDetail(run);
    renderRunsList();
    renderCompareSelectors();
  }

  function downloadJson(filename, data) {
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  function openModal() {
    el.compareModal?.setAttribute("aria-hidden", "false");
  }

  function closeModal() {
    el.compareModal?.setAttribute("aria-hidden", "true");
  }

  function mergeImportedRuns(maybeRuns) {
    if (!maybeRuns || typeof maybeRuns !== "object") return { merged: 0, firstImported: null };
    const runsObj = maybeRuns.runs && typeof maybeRuns.runs === "object" ? maybeRuns.runs : maybeRuns;
    const keys = Object.keys(runsObj);
    let merged = 0;
    let firstImported = null;
    for (const k of keys) {
      const r = runsObj[k];
      if (!r || typeof r !== "object") continue;
      if (!Array.isArray(r.stepInstances)) continue;
      state.runs[k] = r;
      merged += 1;
      if (!firstImported) firstImported = k;
    }
    return { merged, firstImported };
  }

  function diffRuns(runA, runB) {
    const diffs = [];
    const stepsA = [...(runA?.stepInstances ?? [])].sort((a, b) => a.order - b.order);
    const stepsB = [...(runB?.stepInstances ?? [])].sort((a, b) => a.order - b.order);
    const max = Math.max(stepsA.length, stepsB.length);
    for (let i = 0; i < max; i += 1) {
      const a = stepsA[i];
      const b = stepsB[i];
      if (!a || !b) {
        diffs.push(`Step #${i + 1}: ${a ? "B 缺失" : "A 缺失"}`);
        continue;
      }
      const title = `#${i + 1} ${(a.meta?.isRework ? "Rework · " : "") + a.name}`;
      if (a.status !== b.status) diffs.push(`${title}: 状态不同(A=${statusLabel(a.status)} / B=${statusLabel(b.status)})`);
      const keys = new Set([...Object.keys(a.values ?? {}), ...Object.keys(b.values ?? {})]);
      for (const k of keys) {
        const va = a.values?.[k];
        const vb = b.values?.[k];
        if (JSON.stringify(va) !== JSON.stringify(vb)) {
          diffs.push(`${title}: 参数 ${k} 不同(A=${String(va ?? "")} / B=${String(vb ?? "")})`);
        }
      }
    }
    return diffs;
  }

  function wireEvents() {
    el.project?.addEventListener("change", () => {
      populateLayers();
      ensureDerivedFields();
    });
    el.layer?.addEventListener("change", ensureDerivedFields);
    el.wafer?.addEventListener("input", ensureDerivedFields);

    el.createBtn?.addEventListener("click", () => {
      const project = el.project?.value;
      const layer = el.layer?.value;
      if (!project || !layer) return;
      createRunFromTemplate({ project, wafer: el.wafer?.value, layer, overwrite: true })
        .then((run) => {
          openRun(run.runId, { selectFirst: true });
          toast(`已创建/刷新：${run.runId}`);
        })
        .catch((e) => toast(String(e?.message || e), "error"));
    });

    el.timeline?.addEventListener("click", (e) => {
      const target = e.target?.closest?.("[data-step-uid]");
      const stepUid = target?.getAttribute?.("data-step-uid");
      if (!stepUid) return;
      selectStep(stepUid, { scroll: true });
    });

    el.timeline?.addEventListener("keydown", (e) => {
      if (e.key !== "Enter" && e.key !== " ") return;
      const target = e.target?.closest?.("[data-step-uid]");
      const stepUid = target?.getAttribute?.("data-step-uid");
      if (!stepUid) return;
      e.preventDefault();
      selectStep(stepUid, { scroll: true });
    });

    el.stepForm?.addEventListener("input", (e) => {
      const run = getCurrentRun();
      if (!run) return;
      const grid = e.target?.closest?.("[data-step-uid]");
      const stepUid = grid?.getAttribute?.("data-step-uid");
      const key = e.target?.getAttribute?.("data-field-key");
      if (!stepUid || !key) return;
      const step = run.stepInstances.find((s) => s.uid === stepUid);
      if (!step) return;
      const field = (step.fields ?? []).find((f) => f.key === key);
      if (!field) return;
      let next = e.target.value;
      if (field.type === "number") {
        next = next === "" ? null : Number(next);
        if (next !== null && Number.isNaN(next)) next = null;
      }
      step.values = step.values ?? {};
      step.values[key] = next;
    });

    el.saveNoteBtn?.addEventListener("click", () => {
      const run = getCurrentRun();
      if (!run) return toast("请先创建/打开 Run", "error");
      const step = run.stepInstances.find((s) => s.uid === state.selectedStepUid);
      if (!step) return toast("请先选择节点", "error");
      step.note = el.stepNote?.value ?? "";
      persistStepParams(run, step)
        .then(() => toast("备注已保存"))
        .catch((e) => toast(String(e?.message || e), "error"));
      renderRunsList();
    });

    el.markDoneBtn?.addEventListener("click", () => {
      const run = getCurrentRun();
      if (!run) return toast("请先创建/打开 Run", "error");
      const step = run.stepInstances.find((s) => s.uid === state.selectedStepUid);
      if (!step) return toast("请先选择节点", "error");
      if (step.status === "skipped") return toast("Skipped 节点不可标记 Done（Demo）", "error");
      setStepStatus(run, step.uid, "done");
      persistStepParams(run, step).catch((e) => toast(String(e?.message || e), "error"));
      toast("已标记 Done");
      renderAll();
      const next = [...run.stepInstances]
        .sort((a, b) => a.order - b.order)
        .find((s) => s.status === "pending" || s.status === "rework");
      if (next) selectStep(next.uid, { scroll: true });
    });

    el.skipBtn?.addEventListener("click", () => {
      if (!el.skipReasonBox) return;
      el.skipReasonBox.hidden = false;
      el.skipReason?.focus?.();
    });

    el.cancelSkipBtn?.addEventListener("click", () => {
      if (!el.skipReasonBox) return;
      el.skipReasonBox.hidden = true;
      if (el.skipReason) el.skipReason.value = "";
    });

    el.confirmSkipBtn?.addEventListener("click", () => {
      const run = getCurrentRun();
      if (!run) return toast("请先创建/打开 Run", "error");
      const step = run.stepInstances.find((s) => s.uid === state.selectedStepUid);
      if (!step) return toast("请先选择节点", "error");
      const reason = (el.skipReason?.value ?? "").trim();
      if (!reason) return toast("跳过原因必填", "error");
      setStepStatus(run, step.uid, "skipped", { skippedReason: reason });
      persistStepParams(run, step).catch((e) => toast(String(e?.message || e), "error"));
      if (el.skipReasonBox) el.skipReasonBox.hidden = true;
      if (el.skipReason) el.skipReason.value = "";
      toast("已跳过");
      renderAll();
    });

    el.reworkBtn?.addEventListener("click", () => {
      const run = getCurrentRun();
      if (!run) return toast("请先创建/打开 Run", "error");
      const step = run.stepInstances.find((s) => s.uid === state.selectedStepUid);
      if (!step) return toast("请先选择节点", "error");
      const insertedUid = insertReworkAfter(run, step.uid);
      if (!insertedUid) return;
      persistRunBasics(run)
        .then(() => {
          toast("已插入 Rework 节点");
          selectStep(insertedUid, { scroll: true });
          renderRunsList();
        })
        .catch((e) => toast(String(e?.message || e), "error"));
    });

    el.runsList?.addEventListener("click", (e) => {
      const btn = e.target?.closest?.("[data-open-run]");
      const id = btn?.getAttribute?.("data-open-run");
      if (!id) return;
      openRun(id, { selectFirst: false });
      toast(`已打开：${id}`);
    });

    el.jumpFirstBtn?.addEventListener("click", () => {
      const run = getCurrentRun();
      if (!run) return toast("请先创建/打开 Run", "error");
      const first = [...run.stepInstances].sort((a, b) => a.order - b.order)[0];
      if (first) selectStep(first.uid, { scroll: true });
    });

    el.jumpNextBtn?.addEventListener("click", () => {
      const run = getCurrentRun();
      if (!run) return toast("请先创建/打开 Run", "error");
      const next = [...run.stepInstances]
        .sort((a, b) => a.order - b.order)
        .find((s) => s.status === "pending" || s.status === "rework");
      if (!next) return toast("没有未完成步骤", "info");
      selectStep(next.uid, { scroll: true });
    });

    el.exportBtn?.addEventListener("click", () => {
      downloadJson(`runs_${Date.now()}.json`, { runs: state.runs });
      toast("已导出 JSON");
    });

    el.importBtn?.addEventListener("click", () => {
      el.importFile?.click?.();
    });

    el.importFile?.addEventListener("change", async () => {
      const file = el.importFile.files?.[0];
      if (!file) return;
      try {
        const parsed = JSON.parse(await file.text());
        const { merged, firstImported } = mergeImportedRuns(parsed);
        if (!merged) return toast("导入失败：未找到 runs", "error");
        if (firstImported) openRun(firstImported, { selectFirst: false });
        toast(`已导入：${merged} 个 run`);
        renderAll();
      } catch (err) {
        toast(`导入失败：${String(err?.message ?? err)}`, "error");
      } finally {
        el.importFile.value = "";
      }
    });

    el.darkBtn?.addEventListener("click", () => {
      document.body.classList.toggle("dark");
    });

    el.compareBtn?.addEventListener("click", () => {
      const ids = Object.keys(state.runs);
      if (ids.length < 2) return toast("\u9700\u8981\u81F3\u5C11 2 \u4E2A\u8FD0\u884C\u624D\u80FD\u5BF9\u6BD4", "error");
      renderCompareSelectors();
      if (el.compareResult) el.compareResult.innerHTML = ``;
      openModal();
    });

    el.doCompareBtn?.addEventListener("click", () => {
      const a = state.runs[el.compareA?.value];
      const b = state.runs[el.compareB?.value];
      if (!a || !b) return toast("请选择 Run A / Run B", "error");
      const diffs = diffRuns(a, b);
      if (!el.compareResult) return;
      el.compareResult.innerHTML =
        diffs.length === 0
          ? `<div class="pm-muted">无差异（Demo 按顺序对齐）。</div>`
          : `<ul>${diffs.map((d) => `<li>${escapeHtml(d)}</li>`).join("")}</ul>`;
    });

    el.compareModal?.addEventListener("click", (e) => {
      const close = e.target?.getAttribute?.("data-close") === "1" || e.target?.closest?.("[data-close='1']");
      if (close) closeModal();
    });

    window.addEventListener("keydown", (e) => {
      if (e.key === "Escape") closeModal();
    });
  }

  function init() {
    wireEvents();
    refreshFromBackend()
      .then(() => {
        const ids = Object.keys(state.runs).sort();
        if (!state.currentRunId && ids.length) openRun(ids[0], { selectFirst: false });
        renderAll();
      })
      .catch((e) => toast(String(e?.message || e), "error"));
  }

  init();
})();
