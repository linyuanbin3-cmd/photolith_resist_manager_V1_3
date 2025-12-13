(function () {
  "use strict";

  const BASELINES = {
    Z4_V1: {
      CPW: {
        version: "v1.0",
        steps: [
          { stepCode: "coat", defaults: { spin_rpm: 3000 } },
          { stepCode: "prebake", defaults: { temp_c: 110 } },
          { stepCode: "expose", defaults: { dose: 120 } },
          { stepCode: "peb", defaults: { time_s: 60 } },
          { stepCode: "develop", defaults: { time_s: 45 } },
          { stepCode: "inspect", defaults: { result: "OK" } },
        ],
      },
    },
  };

  const el = {
    mode: document.getElementById("cpMode"),
    a: document.getElementById("cpA"),
    b: document.getElementById("cpB"),
    onlyDiff: document.getElementById("cpOnlyDiff"),
    refreshBtn: document.getElementById("cpRefreshBtn"),
    doBtn: document.getElementById("cpDoBtn"),
    result: document.getElementById("cpResult"),
    toast: document.getElementById("cpToast"),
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

  function setOptions(select, pairs) {
    if (!select) return;
    select.innerHTML = pairs.map((p) => `<option value="${p.value}">${p.label}</option>`).join("");
    if (!pairs.length) select.value = "";
  }

  function parseLayerRunId(lrid) {
    const parts = String(lrid || "").split("_");
    return { project: parts[0] || "", wafer: parts[1] || "", layer: parts.slice(2).join("_") || "" };
  }

  function runSnapshot(bs, layerRunId) {
    const stepRuns = (bs.stepRuns || [])
      .filter((sr) => sr.layerRunId === layerRunId)
      .slice()
      .sort((a, b) => (a.sortOrder ?? 0) - (b.sortOrder ?? 0));
    const steps = stepRuns.map((sr) => {
      return {
        stepCode: sr.stepCode,
        stepName: sr.stepName,
        status: sr.status || (sr.values ? "done" : "pending"),
        values: sr.values || {},
      };
    });
    return { layerRunId, steps };
  }

  function baselineSnapshot(project, layer, baselineKey) {
    const base = BASELINES[baselineKey]?.[layer];
    if (!base) return null;
    return {
      baselineKey,
      project,
      layer,
      version: base.version,
      steps: base.steps.map((s) => ({ stepCode: s.stepCode, status: "baseline", values: s.defaults || {} })),
    };
  }

  function diffByStepCode(aSteps, bSteps) {
    const aMap = new Map(aSteps.map((s) => [s.stepCode, s]));
    const bMap = new Map(bSteps.map((s) => [s.stepCode, s]));
    const codes = [...new Set([...aMap.keys(), ...bMap.keys()])].sort();
    const diffs = [];
    for (const code of codes) {
      const a = aMap.get(code);
      const b = bMap.get(code);
      if (!a || !b) {
        diffs.push({ code, type: "missing", a, b });
        continue;
      }
      if (a.status !== b.status) diffs.push({ code, type: "status", a, b });
      const keys = new Set([...Object.keys(a.values || {}), ...Object.keys(b.values || {})]);
      for (const k of keys) {
        const va = a.values?.[k];
        const vb = b.values?.[k];
        if (JSON.stringify(va) !== JSON.stringify(vb)) diffs.push({ code, type: "param", key: k, a: va, b: vb });
      }
    }
    return diffs;
  }

  function renderDiffs(header, diffs, onlyDiff) {
    if (!el.result) return;
    if (!diffs.length) {
      el.result.innerHTML = ``;
      return;
    }
    const items = diffs
      .filter((d) => (onlyDiff ? true : true))
      .map((d) => {
        if (d.type === "missing") {
          return `<li><span class="cp-title">${d.code}</span>: \u7F3A\u5931\uFF08A=${d.a ? "\u6709" : "\u65E0"} / B=${d.b ? "\u6709" : "\u65E0"}\uFF09</li>`;
        }
        if (d.type === "status") {
          return `<li><span class="cp-title">${d.code}</span>: \u72B6\u6001\u4E0D\u540C\uFF08A=${d.a.status} / B=${d.b.status}\uFF09</li>`;
        }
        return `<li><span class="cp-title">${d.code}</span>: \u53C2\u6570 <span class="cp-code">${d.key}</span> \u4E0D\u540C\uFF08A=${String(d.a ?? "")} / B=${String(
          d.b ?? ""
        )}\uFF09</li>`;
      })
      .join("");
    el.result.innerHTML = `<div class="pm-muted">${header}</div><ul class="cp-list">${items}</ul>`;
  }

  function rebuildSelectors() {
    const bs = state.bootstrap;
    if (!bs) return;
    const runs = (bs.layerRuns || []).slice().sort((a, b) => String(b.id).localeCompare(String(a.id)));
    const pairs = runs.map((r) => ({ value: r.id, label: `${r.id} (${r.project} ${r.wafer} ${r.layer})` }));
    setOptions(el.a, pairs);
    setOptions(el.b, pairs);
    if (pairs.length >= 2) el.b.value = pairs[1].value;
  }

  function updateMode() {
    const mode = el.mode?.value;
    const bs = state.bootstrap;
    if (!bs) return;
    if (mode === "run-baseline") {
      const keys = Object.keys(BASELINES).sort();
      const pairs = keys.map((k) => ({ value: k, label: `Baseline ${k}` }));
      setOptions(el.b, pairs);
    } else {
      rebuildSelectors();
    }
  }

  function compare() {
    const bs = state.bootstrap;
    if (!bs) return;
    const mode = el.mode?.value || "run-run";
    const aId = el.a?.value || "";
    const only = (el.onlyDiff?.value || "1") === "1";
    if (!aId) return toast("\u8BF7\u9009\u62E9 A", "error");

    if (mode === "run-baseline") {
      const baselineKey = el.b?.value || "";
      const meta = parseLayerRunId(aId);
      const a = runSnapshot(bs, aId);
      const b = baselineSnapshot(meta.project, meta.layer, baselineKey);
      if (!b) return toast("\u672A\u627E\u5230\u57FA\u7EBF", "error");
      const diffs = diffByStepCode(a.steps, b.steps);
      renderDiffs(`Run ${aId} vs Baseline ${baselineKey} (${b.version})`, diffs, only);
      return;
    }

    const bId = el.b?.value || "";
    if (!bId) return toast("\u8BF7\u9009\u62E9 B", "error");
    const a = runSnapshot(bs, aId);
    const b = runSnapshot(bs, bId);
    const diffs = diffByStepCode(a.steps, b.steps);
    renderDiffs(`Run ${aId} vs Run ${bId}`, diffs, only);
  }

  async function refresh() {
    const bs = await fetchJson("/api/process/bootstrap");
    state.bootstrap = bs;
    rebuildSelectors();
    updateMode();
    if (el.result) el.result.innerHTML = ``;
  }

  function wire() {
    el.refreshBtn?.addEventListener("click", () => refresh().catch((e) => toast(String(e.message || e), "error")));
    el.mode?.addEventListener("change", updateMode);
    el.doBtn?.addEventListener("click", () => {
      try {
        compare();
      } catch (e) {
        toast(String(e?.message || e), "error");
      }
    });
  }

  wire();
  refresh().catch((e) => toast(String(e.message || e), "error"));
})();
