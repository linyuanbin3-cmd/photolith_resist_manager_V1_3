(function () {
  "use strict";

  const el = {
    project: document.getElementById("spProject"),
    layer: document.getElementById("spLayer"),
    stepId: document.getElementById("spStepId"),
    refreshBtn: document.getElementById("spRefreshBtn"),
    subtitle: document.getElementById("spSubtitle"),
    addBtn: document.getElementById("spAddFieldBtn"),
    saveBtn: document.getElementById("spSaveBtn"),
    tbody: document.getElementById("spTbody"),
    toast: document.getElementById("spToast"),
  };

  const state = {
    bootstrap: null,
    templates: [],
    fields: [],
  };

  function setActionEnabled(enabled) {
    const next = Boolean(enabled);
    for (const btn of [el.addBtn, el.saveBtn]) {
      if (!btn) continue;
      btn.classList.toggle("is-disabled", !next);
      btn.setAttribute("aria-disabled", next ? "false" : "true");
    }
  }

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

  function setOptions(select, values, placeholder = null) {
    if (!select) return;
    const opts = [];
    if (placeholder) opts.push(`<option value="">${placeholder}</option>`);
    for (const v of values) opts.push(`<option value="${String(v)}">${String(v)}</option>`);
    select.innerHTML = opts.join("");
    if (!values.length && !placeholder) select.value = "";
  }

  function uniqSorted(arr) {
    return [...new Set(arr.filter(Boolean))].sort();
  }

  function layersFromBootstrap(project) {
    const wafers = state.bootstrap?.projects?.[project] || {};
    const set = new Set();
    for (const w of Object.keys(wafers)) for (const l of wafers[w]) set.add(l);
    return [...set].sort();
  }

  function templatesFor(project, layer) {
    return (state.templates || []).filter((t) => t.project === project && t.layer === layer);
  }

  function latestPublishedTemplate(project, layer) {
    const items = templatesFor(project, layer).filter((t) => t.status === "published");
    if (!items.length) return null;
    return items.slice().sort((a, b) => String(b.updatedAt || "").localeCompare(String(a.updatedAt || "")))[0];
  }

  function renderTable() {
    if (!el.tbody) return;
    el.tbody.innerHTML = state.fields
      .map((f, idx) => {
        const key = f.key ?? "";
        const label = f.label ?? "";
        const type = f.type ?? "text";
        return `
          <tr data-idx="${idx}">
            <td>
              <input class="pm-input" data-k="key" value="${String(key)}" placeholder="key" />
            </td>
            <td><input class="pm-input" data-k="label" value="${String(label)}" placeholder="label" /></td>
            <td>
              <select class="pm-input" data-k="type">
                <option value="text" ${type === "text" ? "selected" : ""}>text</option>
                <option value="number" ${type === "number" ? "selected" : ""}>number</option>
              </select>
            </td>
            <td class="sp-actions">
              <button class="pm-btn pm-btn-ghost" type="button" data-del="${idx}">删除</button>
            </td>
          </tr>
        `;
      })
      .join("");
  }

  async function loadFields(project, layer, stepId) {
    if (!project || !layer || !stepId) {
      state.fields = [];
      renderTable();
      setActionEnabled(false);
      return;
    }
    const res = await fetchJson(
      `/api/process/params?project=${encodeURIComponent(project)}&layer=${encodeURIComponent(layer)}&stepId=${encodeURIComponent(stepId)}`
    );
    const rows = (res.schema || []).filter((x) => x && typeof x === "object");
    state.fields = rows;
    el.subtitle.textContent = `${project} · ${layer} · ${stepId} · 字段 ${rows.length} 条`;
    setActionEnabled(true);
    renderTable();
  }

  async function loadStepIds(project, layer) {
    const tpl = latestPublishedTemplate(project, layer);
    if (!tpl) return [];
    const detail = await fetchJson(`/api/process/templates/${encodeURIComponent(tpl.id)}`);
    return (detail.steps || [])
      .slice()
      .sort((a, b) => (a.order ?? 0) - (b.order ?? 0))
      .map((s) => s.stepId)
      .filter(Boolean);
  }

  async function refresh() {
    const [bs, tpl] = await Promise.all([fetchJson("/api/process/bootstrap"), fetchJson("/api/process/templates")]);
    state.bootstrap = bs;
    state.templates = tpl.templates || [];

    const templateProjects = uniqSorted(state.templates.map((t) => t.project));
    const projects = uniqSorted([...Object.keys(bs.projects || {}), ...templateProjects]);
    setOptions(el.project, projects);

    const p = el.project?.value || projects[0] || "";
    const templateLayers = uniqSorted(state.templates.filter((t) => t.project === p).map((t) => t.layer));
    const layers = uniqSorted([...layersFromBootstrap(p), ...templateLayers]);
    setOptions(el.layer, layers);

    const layer = el.layer?.value || layers[0] || "";
    const stepIds = layer ? await loadStepIds(p, layer) : [];
    setOptions(el.stepId, stepIds, stepIds.length ? null : "（请先发布流程模板）");
    const stepId = el.stepId?.value || stepIds[0] || "";

    state.fields = [];
    setActionEnabled(Boolean(p && layer && stepId));
    el.subtitle.textContent = stepId ? `${p} · ${layer} · ${stepId}` : "";
    renderTable();
    if (p && layer && stepId) await loadFields(p, layer, stepId);
  }

  async function save() {
    const project = el.project?.value || "";
    const layer = el.layer?.value || "";
    const stepId = el.stepId?.value || "";
    if (!stepId || !project || !layer) return toast("\u8BF7\u5148\u9009\u62E9\u6B65\u9AA4", "error");

    const rows = state.fields.filter((r) => r && typeof r === "object");
    const seen = new Set();
    for (const r of rows) {
      const k = String(r.key || "").trim();
      if (!k) return toast("key 不能为空", "error");
      if (seen.has(k)) return toast(`key 重复: ${k}`, "error");
      seen.add(k);
    }
    await fetchJson("/api/process/params", { method: "POST", body: JSON.stringify({ project, layer, stepId, schema: rows }) });
    toast("\u5DF2\u4FDD\u5B58");
    await loadFields(project, layer, stepId);
  }

  function addField() {
    state.fields.push({ key: "", label: "", type: "number" });
    renderTable();
  }

  function wire() {
    el.refreshBtn?.addEventListener("click", () => refresh().catch((e) => toast(String(e.message || e), "error")));
    el.project?.addEventListener("change", () => refresh().catch((e) => toast(String(e.message || e), "error")));
    el.layer?.addEventListener("change", () => refresh().catch((e) => toast(String(e.message || e), "error")));
    el.stepId?.addEventListener("change", () => {
      const project = el.project?.value || "";
      const layer = el.layer?.value || "";
      const stepId = el.stepId?.value || "";
      loadFields(project, layer, stepId).catch((e) => toast(String(e.message || e), "error"));
    });
    el.addBtn?.addEventListener("click", () => {
      if (el.addBtn?.getAttribute("aria-disabled") === "true") return toast("\u8BF7\u5148\u9009\u62E9\u6B65\u9AA4\uFF08\u53EF\u5148\u5230\u300C\u6B65\u9AA4\u8FD0\u884C\u300D\u65B0\u5EFA\u6B65\u9AA4\uFF09", "error");
      addField();
    });
    el.saveBtn?.addEventListener("click", () => {
      if (el.saveBtn?.getAttribute("aria-disabled") === "true") return toast("\u8BF7\u5148\u9009\u62E9\u6B65\u9AA4\uFF08\u53EF\u5148\u5230\u300C\u6B65\u9AA4\u8FD0\u884C\u300D\u65B0\u5EFA\u6B65\u9AA4\uFF09", "error");
      save().catch((e) => toast(String(e.message || e), "error"));
    });
    el.tbody?.addEventListener("click", (e) => {
      const del = e.target?.getAttribute?.("data-del");
      if (del === null || del === undefined) return;
      const idx = Number(del);
      if (Number.isNaN(idx)) return;
      state.fields.splice(idx, 1);
      renderTable();
    });
    el.tbody?.addEventListener("input", (e) => {
      const tr = e.target?.closest?.("[data-idx]");
      const idx = Number(tr?.getAttribute?.("data-idx"));
      const k = e.target?.getAttribute?.("data-k");
      if (Number.isNaN(idx) || !k) return;
      const row = state.fields[idx] || {};
      let v = e.target.value;
      if (k === "type") v = String(v || "text");
      row[k] = v;
      state.fields[idx] = row;
    });
    el.tbody?.addEventListener("change", (e) => {
      const tr = e.target?.closest?.("[data-idx]");
      const idx = Number(tr?.getAttribute?.("data-idx"));
      const k = e.target?.getAttribute?.("data-k");
      if (Number.isNaN(idx) || !k) return;
      const row = state.fields[idx] || {};
      let v = e.target.value;
      if (k === "type") v = String(v || "text");
      row[k] = v;
      state.fields[idx] = row;
    });
  }

  wire();
  setActionEnabled(false);
  refresh().catch((e) => toast(String(e.message || e), "error"));
})();
