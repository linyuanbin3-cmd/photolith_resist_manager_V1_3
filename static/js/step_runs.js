(function () {
  "use strict";

  const el = {
    project: document.getElementById("srProject"),
    wafer: document.getElementById("srWafer"),
    layer: document.getElementById("srLayer"),
    status: document.getElementById("srStatus"),
    stepFilter: document.getElementById("srStepFilter"),
    refreshBtn: document.getElementById("srRefreshBtn"),
    subtitle: document.getElementById("srSubtitle"),
    countPill: document.getElementById("srCountPill"),
    tbody: document.getElementById("srTbody"),
    detailTitle: document.getElementById("srDetailTitle"),
    stepName: document.getElementById("srStepName"),
    equipment: document.getElementById("srEquipment"),
    statusEdit: document.getElementById("srStatusEdit"),
    sortOrder: document.getElementById("srSortOrder"),
    paramsJson: document.getElementById("srParamsJson"),
    saveStepRunBtn: document.getElementById("srSaveStepRunBtn"),
    saveParamsBtn: document.getElementById("srSaveParamsBtn"),
    toast: document.getElementById("srToast"),
  };

  const state = {
    bootstrap: null,
    selectedStepRunId: null,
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

  function layerRunId() {
    const p = el.project?.value || "";
    const w = el.wafer?.value || "";
    const l = el.layer?.value || "";
    if (!p || !w || !l) return "";
    return `${p}_${w}_${l}`;
  }

  function buildTreeOptions(tree) {
    const projects = Object.keys(tree || {}).sort();
    return projects;
  }

  function setOptions(select, values) {
    if (!select) return;
    select.innerHTML = values.map((v) => `<option value="${String(v)}">${String(v)}</option>`).join("");
    if (!values.length) select.value = "";
  }

  function paramsByStepRunId(params) {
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

  function deriveStatus(stepRunId, paramsMap) {
    const rows = paramsMap.get(stepRunId) || [];
    if (!rows.length) return "pending";
    const last = rows[rows.length - 1]?.values || {};
    const s = String(last._status || "");
    return s || "done";
  }

  function statusText(status) {
    if (status === "done") return "\u5B8C\u6210";
    if (status === "skipped") return "\u8DF3\u8FC7";
    if (status === "rework") return "\u8FD4\u5DE5";
    return "\u5F85\u6267\u884C";
  }

  function humanTime(iso) {
    if (!iso) return "—";
    try {
      return new Date(iso).toLocaleString();
    } catch {
      return String(iso);
    }
  }

  function renderTable() {
    const bs = state.bootstrap;
    if (!bs || !el.tbody) return;
    const lrid = layerRunId();
    const all = (bs.stepRuns || []).filter((sr) => !lrid || sr.layerRunId === lrid);
    const paramsMap = paramsByStepRunId(bs.params || []);
    const statusFilter = el.status?.value || "";
    const q = (el.stepFilter?.value || "").trim().toLowerCase();

    const rows = all
      .map((sr) => ({
        ...sr,
        status: sr.status || deriveStatus(sr.id, paramsMap),
      }))
      .filter((sr) => (statusFilter ? sr.status === statusFilter : true))
      .filter((sr) => {
        if (!q) return true;
        return String(sr.stepCode || "").toLowerCase().includes(q) || String(sr.stepName || "").toLowerCase().includes(q);
      })
      .sort((a, b) => String(a.layerRunId).localeCompare(String(b.layerRunId)) || (a.sortOrder ?? 0) - (b.sortOrder ?? 0));

    el.countPill.textContent = String(rows.length);
    el.subtitle.textContent = lrid ? `${lrid}` : "\u663E\u793A\u5168\u90E8";

    el.tbody.innerHTML = rows
      .map((sr) => {
        const selected = sr.id === state.selectedStepRunId ? "is-selected" : "";
        const badge = `<span class="sr-badge ${sr.status}">${statusText(sr.status)}</span>`;
        return `
          <tr class="sr-row ${selected}" data-step-run-id="${sr.id}">
            <td><span class="pm-mono">${sr.id}</span></td>
            <td>${sr.stepCode || ""}${sr.stepName ? ` · ${sr.stepName}` : ""}</td>
            <td>${badge}</td>
            <td>${humanTime(sr.createdAt)}</td>
            <td>${sr.equipment || "—"}</td>
            <td>${String(sr.sortOrder ?? 0)}</td>
          </tr>
        `;
      })
      .join("");
  }

  function setDetail(stepRunId) {
    const bs = state.bootstrap;
    if (!bs) return;
    state.selectedStepRunId = stepRunId;
    const sr = (bs.stepRuns || []).find((x) => x.id === stepRunId);
    const pMap = paramsByStepRunId(bs.params || []);
    const lastParam = (pMap.get(stepRunId) || []).slice(-1)[0]?.values ?? {};

    const enabled = Boolean(sr);
    el.saveStepRunBtn.disabled = !enabled;
    el.saveParamsBtn.disabled = !enabled;
    el.stepName.disabled = true;
    el.equipment.disabled = !enabled;
    el.statusEdit.disabled = !enabled;
    el.sortOrder.disabled = true;
    el.paramsJson.disabled = !enabled;

    if (!sr) {
      el.detailTitle.textContent = "\u8BF7\u9009\u62E9\u4E00\u6761";
      el.stepName.value = "";
      el.equipment.value = "";
      el.sortOrder.value = "";
      el.paramsJson.value = "";
      renderTable();
      return;
    }

    el.detailTitle.textContent = sr.id;
    el.stepName.value = sr.stepName || "";
    el.equipment.value = sr.equipment || "";
    el.statusEdit.value = sr.status || deriveStatus(sr.id, pMap);
    el.sortOrder.value = String(sr.sortOrder ?? 0);
    el.paramsJson.value = JSON.stringify(sr.values || lastParam, null, 2);
    renderTable();
  }

  async function refresh() {
    const bs = await fetchJson("/api/process/bootstrap");
    state.bootstrap = bs;

    const projects = buildTreeOptions(bs.projects);
    setOptions(el.project, projects);

    const p = el.project?.value || projects[0] || "";
    const wafers = Object.keys(bs.projects?.[p] || {}).sort();
    setOptions(el.wafer, wafers);

    const w = el.wafer?.value || wafers[0] || "";
    const layers = (bs.projects?.[p]?.[w] || []).slice().sort();
    setOptions(el.layer, layers);

    renderTable();
    if (state.selectedStepRunId) setDetail(state.selectedStepRunId);
  }

  async function saveStepRun() {
    const bs = state.bootstrap;
    const id = state.selectedStepRunId;
    const sr = bs?.stepRuns?.find((x) => x.id === id);
    if (!sr) return toast("\u8BF7\u5148\u9009\u62E9\u4E00\u6761", "error");
    const res = await fetchJson(`/api/process/step-runs/${encodeURIComponent(id)}`, {
      method: "PUT",
      body: JSON.stringify({
        device: (el.equipment.value || "").trim(),
        status: el.statusEdit.value || "pending",
      }),
    });
    const updated = res.stepRun;
    state.bootstrap.stepRuns = (state.bootstrap.stepRuns || []).map((x) => (x.id === updated.id ? updated : x));
    toast("\u5DF2\u4FDD\u5B58");
    renderTable();
  }

  async function saveParams() {
    const bs = state.bootstrap;
    const id = state.selectedStepRunId;
    if (!bs || !id) return toast("\u8BF7\u5148\u9009\u62E9\u4E00\u6761", "error");
    let values = {};
    try {
      values = JSON.parse(el.paramsJson.value || "{}");
    } catch {
      return toast("JSON \u683C\u5F0F\u9519\u8BEF", "error");
    }
    const res = await fetchJson(`/api/process/step-runs/${encodeURIComponent(id)}`, {
      method: "PUT",
      body: JSON.stringify({
        values: values && typeof values === "object" ? values : {},
        status: el.statusEdit.value || "pending",
      }),
    });
    const updated = res.stepRun;
    state.bootstrap.stepRuns = (state.bootstrap.stepRuns || []).map((x) => (x.id === updated.id ? updated : x));
    toast("\u53C2\u6570\u5DF2\u4FDD\u5B58");
    renderTable();
  }

  function wire() {
    el.refreshBtn?.addEventListener("click", () => refresh().catch((e) => toast(String(e.message || e), "error")));
    for (const x of [el.project, el.wafer, el.layer, el.status]) {
      x?.addEventListener("change", () => renderTable());
    }
    el.stepFilter?.addEventListener("input", () => renderTable());
    el.tbody?.addEventListener("click", (e) => {
      const tr = e.target?.closest?.("[data-step-run-id]");
      const id = tr?.getAttribute?.("data-step-run-id");
      if (!id) return;
      setDetail(id);
    });
    el.saveStepRunBtn?.addEventListener("click", () => saveStepRun().catch((e) => toast(String(e.message || e), "error")));
    el.saveParamsBtn?.addEventListener("click", () => saveParams().catch((e) => toast(String(e.message || e), "error")));
  }

  wire();
  refresh().catch((e) => toast(String(e.message || e), "error"));
})();
