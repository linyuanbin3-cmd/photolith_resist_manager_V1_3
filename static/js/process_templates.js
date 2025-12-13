(function () {
  "use strict";

  const el = {
    project: document.getElementById("ptProject"),
    layer: document.getElementById("ptLayer"),
    version: document.getElementById("ptVersion"),
    status: document.getElementById("ptStatus"),
    subtitle: document.getElementById("ptSubtitle"),
    refreshBtn: document.getElementById("ptRefreshBtn"),
    copyBtn: document.getElementById("ptCopyBtn"),
    publishBtn: document.getElementById("ptPublishBtn"),
    deleteBtn: document.getElementById("ptDeleteBtn"),
    addBtn: document.getElementById("ptAddBtn"),
    saveBtn: document.getElementById("ptSaveBtn"),
    tbody: document.getElementById("ptTbody"),
    toast: document.getElementById("ptToast"),
  };

  const state = {
    bootstrap: null,
    templates: [],
    selectedTemplateId: null,
    selectedTemplate: null,
    steps: [],
    _t: null,
  };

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

  function selectedTemplateSummary() {
    const t = state.selectedTemplate;
    if (!t) return "—";
    const steps = state.steps || [];
    return `${t.project} · ${t.layer} · ${t.version} · ${t.status} · steps=${steps.length}`;
  }

  function isDraft() {
    return state.selectedTemplate?.status === "draft";
  }

  function setStatus(status) {
    if (!el.status) return;
    el.status.textContent = status || "—";
    el.status.classList.toggle("is-draft", status === "draft");
    el.status.classList.toggle("is-published", status === "published");
  }

  function renderTable() {
    if (!el.tbody) return;
    const editable = isDraft();
    const steps = state.steps || [];
    el.tbody.innerHTML = steps
      .map((s, idx) => {
        const order = idx + 1;
        const stepId = s.stepId ?? "";
        const name = s.name ?? "";
        const enabled = s.enabled !== false;
        return `
          <tr data-idx="${idx}">
            <td>
              <div class="pt-order">
                <span class="pt-num">${order}</span>
                <button class="pt-mini-btn" type="button" data-move="-1" ${!editable || idx === 0 ? "disabled" : ""}>↑</button>
                <button class="pt-mini-btn" type="button" data-move="1" ${!editable || idx === steps.length - 1 ? "disabled" : ""}>↓</button>
              </div>
            </td>
            <td><input class="pm-input" data-k="stepId" value="${String(stepId)}" ${!editable ? "disabled" : ""} /></td>
            <td><input class="pm-input" data-k="name" value="${String(name)}" ${!editable ? "disabled" : ""} /></td>
            <td>
              <select class="pm-input" data-k="enabled" ${!editable ? "disabled" : ""}>
                <option value="1" ${enabled ? "selected" : ""}>Yes</option>
                <option value="0" ${!enabled ? "selected" : ""}>No</option>
              </select>
            </td>
            <td>
              <div class="pt-actions">
                <button class="pt-mini-btn" type="button" data-insert="1" ${!editable ? "disabled" : ""}>在此后插入</button>
                <button class="pt-mini-btn" type="button" data-del="1" ${!editable ? "disabled" : ""}>删除</button>
              </div>
            </td>
          </tr>
        `;
      })
      .join("");

    if (el.subtitle) el.subtitle.textContent = selectedTemplateSummary();
    if (el.addBtn) el.addBtn.disabled = !editable;
    if (el.saveBtn) el.saveBtn.disabled = !editable;
    if (el.publishBtn) el.publishBtn.disabled = !state.selectedTemplateId || !editable;
    if (el.deleteBtn) el.deleteBtn.disabled = !state.selectedTemplateId || !editable;
  }

  function rebuildSelectors() {
    const templateProjects = uniqSorted((state.templates || []).map((t) => t.project));
    const bootstrapProjects = uniqSorted(Object.keys(state.bootstrap?.projects || {}));
    const projects = uniqSorted([...bootstrapProjects, ...templateProjects]);
    setOptions(el.project, projects, "—");

    if (el.project && !el.project.value && projects.length) el.project.value = projects[0];
    const project = el.project?.value || projects[0] || "";
    const templateLayers = uniqSorted((state.templates || []).filter((t) => t.project === project).map((t) => t.layer));
    const bootstrapLayers = layersFromBootstrap(project);
    const layers = uniqSorted([...bootstrapLayers, ...templateLayers]);
    setOptions(el.layer, layers, "—");

    if (el.layer && !el.layer.value && layers.length) el.layer.value = layers[0];
    const layer = el.layer?.value || layers[0] || "";
    const versions = templatesFor(project, layer)
      .slice()
      .sort((a, b) => String(b.updatedAt || "").localeCompare(String(a.updatedAt || "")))
      .map((t) => ({ id: t.id, label: `${t.version} · ${t.status}` }));

    el.version.innerHTML = versions.map((v) => `<option value="${String(v.id)}">${v.label}</option>`).join("");
    if (!versions.length) el.version.value = "";
    state.selectedTemplateId = Number(el.version?.value || 0) || null;
  }

  async function loadSelectedTemplate() {
    const id = state.selectedTemplateId;
    if (!id) {
      state.selectedTemplate = null;
      state.steps = [];
      setStatus("");
      renderTable();
      return;
    }
    const detail = await fetchJson(`/api/process/templates/${encodeURIComponent(id)}`);
    state.selectedTemplate = detail;
    state.steps = (detail.steps || []).slice().sort((a, b) => (a.order ?? 0) - (b.order ?? 0));
    setStatus(detail.status);
    renderTable();
  }

  async function refresh() {
    const [bs, res] = await Promise.all([fetchJson("/api/process/bootstrap"), fetchJson("/api/process/templates")]);
    state.bootstrap = bs;
    state.templates = res.templates || [];
    rebuildSelectors();
    await loadSelectedTemplate();
  }

  function currentMeta() {
    const project = el.project?.value || "";
    const layer = el.layer?.value || "";
    return { project, layer };
  }

  async function createVersionCopy() {
    const { project, layer } = currentMeta();
    if (!project || !layer) return toast("请先选择 Project / Layer", "error");
    const baseTemplateId = state.selectedTemplateId || null;
    const version = window.prompt("请输入新版本号（如 v1.1）：", "");
    if (!version) return;
    const res = await fetchJson("/api/process/templates", {
      method: "POST",
      body: JSON.stringify({ project, layer, version: version.trim(), baseTemplateId }),
    });
    toast("已创建草稿版本");
    await refresh();
    if (res?.id) {
      el.version.value = String(res.id);
      state.selectedTemplateId = Number(res.id);
      await loadSelectedTemplate();
    }
  }

  async function publish() {
    if (!state.selectedTemplateId) return;
    if (!window.confirm("确认发布？发布后不可编辑。")) return;
    await fetchJson(`/api/process/templates/${encodeURIComponent(state.selectedTemplateId)}/publish`, { method: "POST" });
    toast("已发布");
    await refresh();
  }

  async function deleteDraft() {
    if (!state.selectedTemplateId) return;
    if (!window.confirm("确认删除草稿版本？")) return;
    await fetchJson(`/api/process/templates/${encodeURIComponent(state.selectedTemplateId)}`, { method: "DELETE" });
    toast("已删除");
    await refresh();
  }

  function addStep(afterIdx = null) {
    const next = { stepId: "", name: "", enabled: true };
    const arr = state.steps || [];
    if (afterIdx === null || afterIdx === undefined) arr.push(next);
    else arr.splice(afterIdx + 1, 0, next);
    state.steps = arr;
    renderTable();
  }

  function moveStep(idx, delta) {
    const arr = state.steps || [];
    const j = idx + delta;
    if (idx < 0 || idx >= arr.length) return;
    if (j < 0 || j >= arr.length) return;
    const [it] = arr.splice(idx, 1);
    arr.splice(j, 0, it);
    state.steps = arr;
    renderTable();
  }

  function deleteStep(idx) {
    const arr = state.steps || [];
    arr.splice(idx, 1);
    state.steps = arr;
    renderTable();
  }

  function validateSteps(steps) {
    const re = /^[a-z0-9_]+$/;
    const ids = new Set();
    for (const [i, s] of steps.entries()) {
      const stepId = String(s.stepId || "").trim();
      if (!stepId) return `第 ${i + 1} 行 stepId 不能为空`;
      if (!re.test(stepId)) return `stepId 仅允许 [a-z0-9_]: ${stepId}`;
      if (ids.has(stepId)) return `stepId 重复: ${stepId}`;
      ids.add(stepId);
    }
    return null;
  }

  async function save() {
    if (!state.selectedTemplateId) return toast("请先选择版本（如无版本先创建）", "error");
    if (!isDraft()) return toast("已发布模板不可编辑", "error");
    const steps = (state.steps || []).map((s, idx) => ({
      stepId: String(s.stepId || "").trim(),
      name: String(s.name || "").trim(),
      enabled: s.enabled !== false,
      order: idx + 1,
    }));
    const err = validateSteps(steps);
    if (err) return toast(err, "error");
    await fetchJson(`/api/process/templates/${encodeURIComponent(state.selectedTemplateId)}`, {
      method: "PUT",
      body: JSON.stringify({ steps }),
    });
    toast("已保存");
    await refresh();
  }

  function wire() {
    el.refreshBtn?.addEventListener("click", () => refresh().catch((e) => toast(String(e.message || e), "error")));
    el.project?.addEventListener("change", () => {
      rebuildSelectors();
      loadSelectedTemplate().catch((e) => toast(String(e.message || e), "error"));
    });
    el.layer?.addEventListener("change", () => {
      rebuildSelectors();
      loadSelectedTemplate().catch((e) => toast(String(e.message || e), "error"));
    });
    el.version?.addEventListener("change", () => {
      state.selectedTemplateId = Number(el.version?.value || 0) || null;
      loadSelectedTemplate().catch((e) => toast(String(e.message || e), "error"));
    });
    el.copyBtn?.addEventListener("click", () => createVersionCopy().catch((e) => toast(String(e.message || e), "error")));
    el.publishBtn?.addEventListener("click", () => publish().catch((e) => toast(String(e.message || e), "error")));
    el.deleteBtn?.addEventListener("click", () => deleteDraft().catch((e) => toast(String(e.message || e), "error")));
    el.addBtn?.addEventListener("click", () => addStep());
    el.saveBtn?.addEventListener("click", () => save().catch((e) => toast(String(e.message || e), "error")));

    el.tbody?.addEventListener("click", (e) => {
      const tr = e.target?.closest?.("[data-idx]");
      const idx = Number(tr?.getAttribute?.("data-idx"));
      if (Number.isNaN(idx)) return;
      if (e.target?.getAttribute?.("data-del") === "1") return deleteStep(idx);
      if (e.target?.getAttribute?.("data-insert") === "1") return addStep(idx);
      const move = e.target?.getAttribute?.("data-move");
      if (move === "-1" || move === "1") return moveStep(idx, Number(move));
    });
    el.tbody?.addEventListener("input", (e) => {
      const tr = e.target?.closest?.("[data-idx]");
      const idx = Number(tr?.getAttribute?.("data-idx"));
      const k = e.target?.getAttribute?.("data-k");
      if (Number.isNaN(idx) || !k) return;
      const row = state.steps[idx] || {};
      let v = e.target.value;
      if (k === "enabled") v = v === "1";
      row[k] = v;
      state.steps[idx] = row;
    });
    el.tbody?.addEventListener("change", (e) => {
      const tr = e.target?.closest?.("[data-idx]");
      const idx = Number(tr?.getAttribute?.("data-idx"));
      const k = e.target?.getAttribute?.("data-k");
      if (Number.isNaN(idx) || !k) return;
      const row = state.steps[idx] || {};
      let v = e.target.value;
      if (k === "enabled") v = v === "1";
      row[k] = v;
      state.steps[idx] = row;
    });
  }

  wire();
  refresh().catch((e) => toast(String(e.message || e), "error"));
})();
