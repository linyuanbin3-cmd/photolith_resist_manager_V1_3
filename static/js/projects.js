(() => {
  const app = document.querySelector(".process-app");
  if (!app) return;

  const $ = (sel) => app.querySelector(sel);
  const $$ = (sel) => Array.from(app.querySelectorAll(sel));

  const api = {
    async getBootstrap() {
      return fetchJson("/api/process/bootstrap");
    },
    async saveConfig(payload) {
      return fetchJson("/api/process/config", {
        method: "POST",
        body: JSON.stringify(payload),
      });
    },
    async saveLayerRun(payload) {
      return fetchJson("/api/process/layer-runs", {
        method: "POST",
        body: JSON.stringify(payload),
      });
    },
    async saveStepRuns(payload) {
      return fetchJson("/api/process/step-runs", {
        method: "POST",
        body: JSON.stringify(payload),
      });
    },
    async saveParams(payload) {
      return fetchJson("/api/process/params", {
        method: "POST",
        body: JSON.stringify(payload),
      });
    },
  };

  let db = {
    projects: {}, // { project: { wafer: [layers] } }
    layerRuns: [],
    stepRuns: [],
    params: [],
  };
  let stepSortMap = {};
  let currentLayerRunId = "";
  let PARAM_COLUMNS = [
    {
      key: "name",
      label: "参数名称",
      type: "text",
      placeholder: "示例：RF_Power",
      width: "160px",
      lock: true,
    },
    {
      key: "value",
      label: "实测值",
      type: "number",
      step: "0.1",
      placeholder: "请输入实测数值",
      lock: true,
    },
    {
      key: "remark",
      label: "备注",
      type: "text",
      placeholder: "备注说明（选填）",
      width: "180px",
      lock: true,
    },
  ];
  const PARAM_NAME_KEY = "name";
  const PARAM_VALUE_KEY = "value";
  const PARAM_TARGET_KEY = "target";
  const PARAM_LOW_KEY = "low";
  const PARAM_HIGH_KEY = "high";
  // ==== 通用工具 ====
  async function fetchJson(url, options = {}) {
    const resp = await fetch(url, {
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    });
    let payload = null;
    try {
      payload = await resp.json();
    } catch (err) {
      // ignore
    }
    if (!resp.ok) {
      const msg = payload?.error || payload?.message || resp.statusText;
      throw new Error(msg);
    }
    return payload;
  }

  function notifyError(err) {
    console.error(err);
    window.alert(err?.message || "请求失败");
  }

  function setSelectOptions(selectEl, optionsArray, disableIfEmpty = true) {
    if (!selectEl) return;
    const opts = Array.isArray(optionsArray) ? optionsArray : [];
    selectEl.innerHTML = "";
    opts.forEach((opt) => {
      const value = typeof opt === "string" ? opt : opt?.value;
      const label = typeof opt === "string" ? opt : opt?.label ?? value;
      if (value === undefined || value === null) return;
      const option = document.createElement("option");
      option.value = value;
      option.textContent = label ?? String(value);
      selectEl.appendChild(option);
    });
    const empty = opts.length === 0;
    if (disableIfEmpty) selectEl.disabled = empty;
    if (empty) {
      selectEl.value = "";
    } else if (selectEl.selectedIndex === -1) {
      selectEl.selectedIndex = 0;
    }
  }

  function getParamName(p) {
    return p?.values?.[PARAM_NAME_KEY] ?? p?.name ?? "";
  }

  function getParamField(p, key) {
    const val = p?.values ? p.values[key] : p?.[key];
    return val === "" ? NaN : val;
  }

  function readParamRows() {
    const rows = [];
    const trs = $$("#paramTable tbody tr");
    trs.forEach((tr) => {
      const inputs = Array.from(tr.querySelectorAll("input"));
      const values = {};
      PARAM_COLUMNS.forEach((col, idx) => {
        const input = inputs[idx];
        if (!input) return;
        if (col.type === "number") {
          const num = parseFloat(input.value);
          values[col.key] = isNaN(num) ? "" : num;
        } else {
          values[col.key] = input.value;
        }
      });
      rows.push(values);
    });
    return rows;
  }

  function renderParamRows(rows) {
    const tbody = $("#paramTable tbody");
    if (!tbody) return;
    tbody.innerHTML = "";
    rows.forEach((row) => {
      const tr = document.createElement("tr");
      tr.innerHTML = PARAM_COLUMNS.map((col) => {
        const type = col.type || "text";
        const step = col.step ? ` step="${col.step}"` : "";
        const placeholder = col.placeholder ? ` placeholder="${col.placeholder}"` : "";
        const inputType = type === "number" ? "number" : "text";
        const val = row[col.key] ?? "";
        const valueAttr =
          type === "number"
            ? isNaN(Number(val))
              ? ""
              : ` value="${val}"`
            : ` value="${val}"`;
        return `<td><input type="${inputType}"${step}${placeholder}${valueAttr}></td>`;
      }).join("");
      tbody.appendChild(tr);
    });
  }

  function resetParamTable() {
    const tbody = $("#paramTable tbody");
    if (!tbody) return;
    tbody.innerHTML = "";
    addParamRow();
  }

  function addParamColumn() {
    const nameInput = $("#paramColLabel");
    const typeSelect = $("#paramColType");
    if (!nameInput || !typeSelect) return;
    const label = (nameInput.value || "").trim();
    if (!label) {
      window.alert("请输入列名");
      return;
    }
    const type = typeSelect.value === "number" ? "number" : "text";
    const keyBase = label
      .replace(/\s+/g, "_")
      .replace(/[^\w]/g, "")
      .toLowerCase() || "col";
    let key = keyBase;
    let idx = 1;
    while (PARAM_COLUMNS.find((c) => c.key === key)) {
      key = `${keyBase}_${idx++}`;
    }
    const snapshot = readParamRows();
    PARAM_COLUMNS = [
      ...PARAM_COLUMNS,
      { key, label, type, lock: false, placeholder: label },
    ];
    buildParamHeader();
    renderParamRows(snapshot);
    nameInput.value = "";
  }

  function removeParamColumn(key) {
    if (!key) return;
    const col = PARAM_COLUMNS.find((c) => c.key === key);
    if (!col || col.lock) return;
    const snapshot = readParamRows().map((row) => {
      const copy = { ...row };
      delete copy[key];
      return copy;
    });
    PARAM_COLUMNS = PARAM_COLUMNS.filter((c) => c.key !== key);
    buildParamHeader();
    renderParamRows(snapshot);
  }

  function buildParamHeader() {
    const headRow = $("#paramTableHeadRow");
    if (!headRow) return;
    headRow.innerHTML = "";
    PARAM_COLUMNS.forEach((col) => {
      const th = document.createElement("th");
      th.className = "param-col-head";
      if (col.width) th.style.minWidth = col.width;
      th.innerHTML = `
        <span>${col.label}</span>
        ${
          col.lock
            ? ""
            : '<button class="param-col-remove" data-key="' +
              col.key +
              '"><span class="material-icons">close</span></button>'
        }
      `;
      headRow.appendChild(th);
    });
    headRow.querySelectorAll(".param-col-remove").forEach((btn) => {
      btn.addEventListener("click", () => {
        const key = btn.dataset.key;
        removeParamColumn(key);
      });
    });
  }

  function parseStepInfo(stepRunId) {
    const parts = stepRunId.split("_");
    const stepCode = parts[parts.length - 1];
    const layerRunId = parts.slice(0, parts.length - 1).join("_");
    return { layerRunId, stepCode };
  }

  function ensureProjectPath(project, wafer, layer) {
    if (!project || !wafer || !layer) return;
    if (!db.projects[project]) db.projects[project] = {};
    if (!db.projects[project][wafer]) db.projects[project][wafer] = [];
    if (!db.projects[project][wafer].includes(layer)) db.projects[project][wafer].push(layer);
    db.projects[project][wafer].sort();
  }

  function upsertLayerRunRecord(project, wafer, layer) {
    if (!project || !wafer || !layer) return;
    const id = `${project}_${wafer}_${layer}`;
    if (!db.layerRuns.find((lr) => lr.id === id)) {
      db.layerRuns.push({ id, project, wafer, layer });
    }
    return id;
  }

  function syncStepSortMap() {
    stepSortMap = {};
    db.stepRuns.forEach((sr) => {
      stepSortMap[sr.id] = sr.sortOrder ?? 0;
    });
  }

  // ==== 侧边导航 & 主题 ====
  $$(".pm-nav-item").forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = btn.dataset.target;
      if (!target) return;

      $$(".pm-nav-item").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");

      $$(".pm-page").forEach((p) => p.classList.remove("active"));
      const page = app.querySelector(`#${target}`);
      if (page) page.classList.add("active");
    });
  });

  const darkToggle = $("#pmDarkToggle");
  darkToggle?.addEventListener("click", () => {
    app.classList.toggle("dark");
  });

  // ==== Layer Run：级联 ====
  function setLayerRunInput(value) {
    const idInput = $("#layerRunID");
    if (!idInput) return;
    idInput.value = value || "";
    if (value) {
      idInput.classList.remove("pm-flash");
      void idInput.offsetWidth;
      idInput.classList.add("pm-flash");
    }
  }

  function updateLayerContext(layerRunId) {
    currentLayerRunId = layerRunId || "";
    setLayerRunInput(currentLayerRunId);
    refreshLayerRunDropdown();
    refreshParamStepDropdown();
    refreshChartLayerList();
    refreshChartParamList();
    refreshCompareLayerList();
    refreshCompareParamList();
    refreshCompareStepList();
    renderParamList();
    handleParamStepChange();
  }

  function handleProjectChange() {
    const prj = $("#prjSelect")?.value;
    const wafers = prj ? Object.keys(db.projects[prj] || {}) : [];
    setSelectOptions($("#waferSelect"), wafers);
    setSelectOptions($("#layerSelect"), []);
    updateLayerContext("");
  }

  function handleWaferChange() {
    const prj = $("#prjSelect")?.value;
    const wafer = $("#waferSelect")?.value;
    const layers = prj && wafer ? db.projects[prj][wafer] || [] : [];
    setSelectOptions($("#layerSelect"), layers);
    updateLayerContext("");
  }

  function handleLayerChange() {
    const prj = $("#prjSelect")?.value;
    const wafer = $("#waferSelect")?.value;
    const layer = $("#layerSelect")?.value;
    const newId = prj && wafer && layer ? `${prj}_${wafer}_${layer}` : "";
    updateLayerContext(newId);
  }

  function initProjectSelect() {
    setSelectOptions($("#prjSelect"), Object.keys(db.projects));
    handleProjectChange();
  }

  async function addConfigFromForm() {
    const prjInput = $("#newPrjInput");
    const waferInput = $("#newWaferInput");
    const layerInput = $("#newLayerInput");
    const project = (prjInput?.value || "").trim();
    const wafer = (waferInput?.value || "").trim();
    const layer = (layerInput?.value || "").trim();
    if (!project || !wafer || !layer) {
      window.alert("请填写项目 / 晶圆 / 层");
      return;
    }
    try {
      const res = await api.saveConfig({ project, wafer, layer });
      db.projects = res?.projects || db.projects;
      ensureProjectPath(project, wafer, layer);
      setSelectOptions($("#prjSelect"), Object.keys(db.projects));
      $("#prjSelect").value = project;
      handleProjectChange();
      $("#waferSelect").value = wafer;
      handleWaferChange();
      $("#layerSelect").value = layer;
      handleLayerChange();
      if (prjInput) prjInput.value = "";
      if (waferInput) waferInput.value = "";
      if (layerInput) layerInput.value = "";
      window.alert("新增配置已保存，可直接选择");
    } catch (err) {
      notifyError(err);
    }
  }

  async function saveLayerRun() {
    const prj = ($("#prjSelect")?.value || "").trim();
    const wafer = ($("#waferSelect")?.value || "").trim();
    const layer = ($("#layerSelect")?.value || "").trim();
    if (!prj || !wafer || !layer) {
      window.alert("请选择项目/晶圆/层后再保存 LayerRun");
      return;
    }
    try {
      const res = await api.saveLayerRun({ project: prj, wafer, layer });
      const id = res?.layerRunId || `${prj}_${wafer}_${layer}`;
      ensureProjectPath(prj, wafer, layer);
      upsertLayerRunRecord(prj, wafer, layer);
      updateLayerContext(id);
      window.alert(`已保存 LayerRun: ${id}`);
      renderLayerRunList();
      refreshLayerRunDropdown();
      refreshCompareLayerList();
      refreshChartLayerList();
    } catch (err) {
      notifyError(err);
    }
  }

  function renderLayerRunList() {
    const ul = $("#layerRunList");
    if (!ul) return;
    ul.innerHTML = "";
    db.layerRuns.forEach((lr) => {
      const li = document.createElement("li");
      li.textContent = lr.id;
      ul.appendChild(li);
    });
  }

  // ==== Step Run ====
  function getStepRunsByLayer(layerRunId) {
    if (!layerRunId) return [];
    return db.stepRuns.filter((sr) => sr.layerRunId === layerRunId).map((sr) => sr.id);
  }

  function refreshLayerRunDropdown() {
    const sel = $("#srLayerSelect");
    if (!sel) return;
    const options = currentLayerRunId ? [currentLayerRunId] : [];
    setSelectOptions(sel, options);
  }

  function addStepRow() {
    const tbody = $("#stepTable tbody");
    if (!tbody) return;
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td><input value="${tbody.children.length + 1}"></td>
      <td><input value="EXP"></td>
      <td><input value="旋涂"></td>
      <td><input value="EXP-01"></td>
    `;
    tbody.appendChild(tr);
  }

  async function saveStepRun() {
    if (!currentLayerRunId) {
      window.alert("请选择 LayerRun 后再保存 StepRun");
      return;
    }
    const rows = $$("#stepTable tbody tr");
    const steps = [];
    rows.forEach((r) => {
      const cells = Array.from(r.querySelectorAll("input"));
      const sort = Number(cells[0].value) || 0;
      const stepCode = (cells[1].value || "").trim();
      const stepName = (cells[2].value || "").trim();
      const equipment = (cells[3].value || "").trim();
      if (!stepCode) return;
      steps.push({ sortOrder: sort, stepCode, stepName, equipment });
    });
    if (steps.length === 0) {
      window.alert("请至少填写一条 Step");
      return;
    }
    try {
      const res = await api.saveStepRuns({ layerRunId: currentLayerRunId, steps });
      db.stepRuns = res?.stepRuns || [];
      syncStepSortMap();
      window.alert("StepRun 已保存");
      refreshParamStepDropdown();
    } catch (err) {
      notifyError(err);
    }
  }

  // ==== Param ====
  function refreshParamStepDropdown() {
    const sel = $("#paramStepSelect");
    if (!sel) return;
    const options = getStepRunsByLayer(currentLayerRunId);
    setSelectOptions(sel, options);
    handleParamStepChange();
  }

  function addParamRow() {
    const tbody = $("#paramTable tbody");
    if (!tbody) return;
    const tr = document.createElement("tr");
    tr.innerHTML = PARAM_COLUMNS.map((col) => {
      const type = col.type || "text";
      const step = col.step ? ` step="${col.step}"` : "";
      const placeholder = col.placeholder ? ` placeholder="${col.placeholder}"` : "";
      const inputType = type === "number" ? "number" : "text";
      return `<td><input type="${inputType}"${step}${placeholder}></td>`;
    }).join("");
    tbody.appendChild(tr);
  }

  async function saveParam() {
    const stepRunId = $("#paramStepSelect")?.value;
    if (!stepRunId) {
      window.alert("请先选择 StepRun");
      return;
    }
    const rows = readParamRows();
    try {
      const res = await api.saveParams({ stepRunId, params: rows });
      db.params = res?.params || [];
      window.alert("参数已保存");
      renderParamList();
      refreshChartParamList();
      refreshCompareParamList();
      refreshCompareStepList();
    } catch (err) {
      notifyError(err);
    }
  }

  function renderParamList() {
    const ul = $("#paramList");
    const empty = $("#paramHistoryEmpty");
    const panel = $("#paramHistoryPanel");
    if (!ul) return;
    const params = currentLayerRunId
      ? db.params.filter((p) => p.stepRunId.startsWith(`${currentLayerRunId}_`))
      : [];
    ul.innerHTML = "";
    if (params.length === 0) {
      if (empty) empty.style.display = "block";
      if (panel) panel.style.display = "none";
      return;
    }
    if (empty) empty.style.display = "none";
    if (panel && panel.style.display === "none") {
      panel.style.display = "block";
    }
    params.forEach((p) => {
      const li = document.createElement("li");
      const val = Number(getParamField(p, PARAM_VALUE_KEY));
      const tgt = Number(getParamField(p, PARAM_TARGET_KEY));
      const low = Number(getParamField(p, PARAM_LOW_KEY));
      const high = Number(getParamField(p, PARAM_HIGH_KEY));
      const out =
        isNaN(low) || isNaN(high) || isNaN(val) ? false : val < low || val > high;
      li.innerHTML = `
        <span class="${out ? "pm-param-out" : ""}">
          [${p.stepRunId}] ${getParamName(p)} = ${isNaN(val) ? "-" : val}
          ${!isNaN(tgt) ? `(目标 ${tgt})` : ""}
          ${
            !isNaN(low) && !isNaN(high)
              ? ` 范围 [${low}, ${high}]`
              : ""
          }
        </span>
      `;
      ul.appendChild(li);
    });
  }

  function handleParamStepChange() {
    const stepRunId = $("#paramStepSelect")?.value;
    if (!stepRunId) {
      resetParamTable();
      return;
    }
    const rows = db.params
      .filter((p) => p.stepRunId === stepRunId)
      .map((p) => p.values || {});
    if (rows.length === 0) {
      resetParamTable();
      return;
    }
    renderParamRows(rows);
  }

  // ==== Charts：趋势 ====
  let chartInstance = null;

  function refreshChartLayerList() {
    const sel = $("#chartLayerSelect");
    if (!sel) return;
    const options = currentLayerRunId
      ? db.layerRuns.filter((lr) => lr.id === currentLayerRunId).map((lr) => lr.id)
      : [];
    setSelectOptions(sel, options);
  }

  function refreshChartParamList() {
    const sel = $("#chartParamSelect");
    if (!sel) return;
    const params = currentLayerRunId
      ? db.params.filter((p) => p.stepRunId.startsWith(`${currentLayerRunId}_`))
      : [];
    const uniqueNames = [...new Set(params.map((p) => getParamName(p)).filter(Boolean))];
    setSelectOptions(sel, uniqueNames);
  }

  function getOrderedStepRuns(layerRunId) {
    const runs = db.stepRuns
      .filter((sr) => sr.layerRunId === layerRunId)
      .map((sr) => ({
        id: sr.id,
        stepCode: sr.stepCode,
        sort: sr.sortOrder ?? stepSortMap[sr.id] ?? 0,
      }));

    runs.sort((a, b) => a.sort - b.sort);
    return runs;
  }

  function drawChart() {
    if (typeof Chart === "undefined") {
      setChartEmpty("Chart.js 未加载");
      return;
    }
    const layerRun = $("#chartLayerSelect")?.value || currentLayerRunId;
    const paramName = $("#chartParamSelect")?.value;

    if (!layerRun || !paramName) {
      setChartEmpty("请选择 LayerRun 和参数后生成趋势图");
      return;
    }

    const steps = getOrderedStepRuns(layerRun);
    if (!steps.length) {
      setChartEmpty("该 LayerRun 下暂无 StepRun");
      return;
    }

    const labels = [];
    const values = [];
    const targets = [];
    const lows = [];
    const highs = [];
    const pointColors = [];

    steps.forEach((s) => {
      labels.push(s.stepCode);
      const p = db.params.find(
        (x) => x.stepRunId === s.id && getParamName(x) === paramName
      );

      if (!p) {
        values.push(null);
        targets.push(null);
        lows.push(null);
        highs.push(null);
        pointColors.push("#aaa");
        return;
      }

      const val = Number(getParamField(p, PARAM_VALUE_KEY));
      const tgt = Number(getParamField(p, PARAM_TARGET_KEY));
      const low = Number(getParamField(p, PARAM_LOW_KEY));
      const high = Number(getParamField(p, PARAM_HIGH_KEY));

      values.push(isNaN(val) ? null : val);
      targets.push(isNaN(tgt) ? null : tgt);
      lows.push(isNaN(low) ? null : low);
      highs.push(isNaN(high) ? null : high);

      const out =
        !isNaN(low) && !isNaN(high) && !isNaN(val) && (val < low || val > high);
      pointColors.push(out ? "#dc2626" : "#2563eb");
    });

    const ctx = $("#paramChart")?.getContext("2d");
    if (!ctx) return;
    if (chartInstance) chartInstance.destroy();

    setChartEmpty("");

    chartInstance = new Chart(ctx, {
      type: "line",
      data: {
        labels,
        datasets: [
          {
            label: `${paramName} 实测值`,
            data: values,
            borderColor: "#2563eb",
            backgroundColor: "rgba(37, 99, 235, 0.15)",
            pointBackgroundColor: pointColors,
            tension: 0.2,
            pointRadius: 5,
          },
          {
            label: "目标值",
            data: targets,
            borderColor: "#facc15",
            borderDash: [6, 4],
            pointRadius: 0,
          },
          {
            label: "下限",
            data: lows,
            borderColor: "#22c55e",
            borderDash: [4, 4],
            pointRadius: 0,
          },
          {
            label: "上限",
            data: highs,
            borderColor: "#f97316",
            borderDash: [4, 4],
            pointRadius: 0,
          },
        ],
      },
      options: {
        responsive: true,
        plugins: {
          legend: { position: "bottom" },
        },
        scales: {
          x: { title: { display: true, text: "StepCode（工序顺序）" } },
          y: { title: { display: true, text: paramName } },
        },
      },
    });
  }

  // ==== Compare：对比 ====
  let compareChartInstance = null;

  function refreshCompareLayerList() {
    const box = $("#compareLayerContainer");
    if (!box) return;
    box.innerHTML = "";
    const options = currentLayerRunId
      ? db.layerRuns.filter((lr) => lr.id === currentLayerRunId).map((lr) => lr.id)
      : [];
    options.forEach((id) => {
      const label = document.createElement("label");
      label.innerHTML = `<input type="checkbox" value="${id}"> ${id}`;
      box.appendChild(label);
    });
    box.querySelectorAll("input[type=checkbox]").forEach((chk) => {
      chk.addEventListener("change", updateCompareLayerChips);
    });
    updateCompareLayerChips();
  }

  function refreshCompareStepList() {
    const sel = $("#compareStepSelect");
    if (!sel) return;
    const params = currentLayerRunId
      ? db.params.filter((p) => p.stepRunId.startsWith(`${currentLayerRunId}_`))
      : [];
    const codes = [...new Set(params.map((p) => parseStepInfo(p.stepRunId).stepCode))];
    const opts = [{ value: "", label: "(全部步骤)" }, ...codes];
    setSelectOptions(sel, opts);
  }

  function refreshCompareParamList() {
    const sel = $("#compareParamSelect");
    if (!sel) return;
    const params = currentLayerRunId
      ? db.params.filter((p) => p.stepRunId.startsWith(`${currentLayerRunId}_`))
      : [];
    const names = [...new Set(params.map((p) => getParamName(p)).filter(Boolean))];
    setSelectOptions(sel, names);
  }

  function runCompare() {
    if (typeof Chart === "undefined") {
      setCompareEmpty("Chart.js 未加载");
      return;
    }
    const layerChecks = Array.from(
      app.querySelectorAll("#compareLayerContainer input[type=checkbox]:checked")
    );
    if (layerChecks.length < 2) {
      setCompareEmpty("请至少选择两条 LayerRun 进行对比");
      return;
    }
    const selectedLayers = layerChecks.map((c) => c.value);
    const selStep = $("#compareStepSelect")?.value;
    const selParam = $("#compareParamSelect")?.value;
    if (!selParam) {
      setCompareEmpty("请选择参数名称");
      return;
    }

    const waferMap = {};
    const stepSet = new Set();

    db.params.forEach((p) => {
      if (getParamName(p) !== selParam) return;
      const info = parseStepInfo(p.stepRunId);
      if (!selectedLayers.includes(info.layerRunId)) return;
      if (selStep && info.stepCode !== selStep) return;

      if (!waferMap[info.layerRunId]) waferMap[info.layerRunId] = {};
      waferMap[info.layerRunId][info.stepCode] = p;
      stepSet.add(info.stepCode);
    });

    const steps = Array.from(stepSet);
    if (!steps.length) {
      setCompareEmpty("组合下暂无可对比的数据");
      return;
    }
    steps.sort();

    const colors = [
      "#2563eb",
      "#dc2626",
      "#f97316",
      "#22c55e",
      "#a855f7",
      "#06b6d4",
      "#facc15",
    ];
    const datasets = [];

    selectedLayers.forEach((layerId, idx) => {
      const byStep = waferMap[layerId] || {};
      const vals = steps.map((stepCode) => {
        const p = byStep[stepCode];
        if (!p) return null;
        const v = Number(getParamField(p, PARAM_VALUE_KEY));
        return isNaN(v) ? null : v;
      });
      datasets.push({
        label: layerId,
        data: vals,
        borderColor: colors[idx % colors.length],
        backgroundColor: "transparent",
        tension: 0.2,
        pointRadius: 4,
      });
    });

    const ctx = $("#compareChart")?.getContext("2d");
    if (!ctx) return;
    if (compareChartInstance) compareChartInstance.destroy();
    setCompareEmpty("");
    compareChartInstance = new Chart(ctx, {
      type: "line",
      data: {
        labels: steps,
        datasets,
      },
      options: {
        responsive: true,
        plugins: { legend: { position: "bottom" } },
        scales: {
          x: { title: { display: true, text: "StepCode" } },
          y: { title: { display: true, text: selParam } },
        },
      },
    });

    const table = $("#compareTable");
    if (!table) return;
    let html = "<thead><tr><th>Step</th>";
    selectedLayers.forEach((l) => {
      html += `<th>${l}</th>`;
    });
    html += "</tr></thead><tbody>";

    steps.forEach((stepCode) => {
      html += `<tr><td>${stepCode}</td>`;
      selectedLayers.forEach((l) => {
        const p = (waferMap[l] || {})[stepCode];
        if (!p) {
          html += "<td>-</td>";
        } else {
          const v = Number(getParamField(p, PARAM_VALUE_KEY));
          const low = Number(getParamField(p, PARAM_LOW_KEY));
          const high = Number(getParamField(p, PARAM_HIGH_KEY));
          const out =
            !isNaN(low) && !isNaN(high) && !isNaN(v) && (v < low || v > high);
          html += `<td class="${out ? "pm-param-out" : ""}">${isNaN(v) ? "-" : v}</td>`;
        }
      });
      html += "</tr>";
    });

    html += "</tbody>";
    table.innerHTML = html;
  }

  // ==== 事件绑定 & 初始加载 ====
  $("#prjSelect")?.addEventListener("change", handleProjectChange);
  $("#waferSelect")?.addEventListener("change", handleWaferChange);
  $("#layerSelect")?.addEventListener("change", handleLayerChange);
  $("#paramStepSelect")?.addEventListener("change", handleParamStepChange);

  $("#btnSaveLayer")?.addEventListener("click", saveLayerRun);
  $("#btnAddConfig")?.addEventListener("click", addConfigFromForm);
  $("#btnAddStep")?.addEventListener("click", addStepRow);
  $("#btnSaveStep")?.addEventListener("click", saveStepRun);
  $("#btnAddParam")?.addEventListener("click", addParamRow);
  $("#btnAddParamCol")?.addEventListener("click", addParamColumn);
  $("#btnSaveParam")?.addEventListener("click", saveParam);
  $("#btnRefreshChart")?.addEventListener("click", drawChart);
  $("#btnCompare")?.addEventListener("click", runCompare);
  $("#paramHistoryToggle")?.addEventListener("click", () => {
    const panel = document.getElementById("paramHistoryPanel");
    if (!panel) return;
    panel.style.display = panel.style.display === "none" ? "block" : "none";
  });

  async function bootstrap() {
    try {
      const data = await api.getBootstrap();
      db.projects = data?.projects || {};
      db.layerRuns = data?.layerRuns || [];
      db.stepRuns = data?.stepRuns || [];
      db.params = data?.params || [];
      syncStepSortMap();
      initProjectSelect();
      renderLayerRunList();
      refreshLayerRunDropdown();
      refreshParamStepDropdown();
      refreshChartLayerList();
      refreshChartParamList();
      refreshCompareLayerList();
      refreshCompareParamList();
      refreshCompareStepList();
      buildParamHeader();
      if ($$("#stepTable tbody tr").length === 0) addStepRow();
      if ($$("#paramTable tbody tr").length === 0) addParamRow();
    } catch (err) {
      notifyError(err);
    }
  }

  bootstrap();

  function setChartEmpty(message) {
    const empty = $("#chartEmpty");
    const canvas = $("#paramChart");
    if (!empty || !canvas) return;
    if (message) {
      empty.textContent = message;
      empty.style.display = "block";
      canvas.style.display = "none";
    } else {
      empty.style.display = "none";
      canvas.style.display = "block";
    }
  }

  function setCompareEmpty(message) {
    const empty = $("#compareEmpty");
    const canvas = $("#compareChart");
    if (!empty || !canvas) return;
    if (message) {
      empty.textContent = message;
      empty.style.display = "block";
      canvas.style.display = "none";
      const table = $("#compareTable");
      if (table) table.innerHTML = "";
    } else {
      empty.style.display = "none";
      canvas.style.display = "block";
    }
  }

  function updateCompareLayerChips() {
    const chipsWrap = $("#compareLayerChips");
    const checks = Array.from(
      app.querySelectorAll("#compareLayerContainer input[type=checkbox]")
    );
    if (!chipsWrap) return;
    chipsWrap.innerHTML = "";
    checks
      .filter((c) => c.checked)
      .forEach((c) => {
        const chip = document.createElement("span");
        chip.className = "pm-chip";
        chip.innerHTML = `${c.value}<span class="pm-chip-close" data-value="${c.value}">×</span>`;
        chipsWrap.appendChild(chip);
      });

    chipsWrap.querySelectorAll(".pm-chip-close").forEach((btn) => {
      btn.addEventListener("click", () => {
        const val = btn.dataset.value;
        const target = checks.find((c) => c.value === val);
        if (target) {
          target.checked = false;
          updateCompareLayerChips();
        }
      });
    });
  }
})();
