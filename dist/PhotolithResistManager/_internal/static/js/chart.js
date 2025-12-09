// static/js/chart.js
document.addEventListener("DOMContentLoaded", () => {
  const chartDom = document.getElementById("usageChart");
  const modelSelect = document.getElementById("modelSelect");
  if (!chartDom || !modelSelect) return;

  const chart = echarts.init(chartDom);

  // 自适应
  if (window.ResizeObserver) {
    const ro = new ResizeObserver(() => chart.resize());
    ro.observe(chartDom);
  }
  window.addEventListener("resize", () => chart.resize());
  window.addEventListener("orientationchange", () => chart.resize());

  // 显示“暂无数据 / 加载失败”等简单提示
  function showTip(text) {
    chart.clear();
    chart.setOption({
      title: {
        text,
        left: "center",
        top: "middle",
        textStyle: { color: "#bbb", fontSize: 16 }
      }
    }, true);
  }

  // 1. 拉型号列表：/resist/api/models
  async function loadModels() {
    try {
      const res = await fetch("/resist/api/models");
      if (!res.ok) throw new Error("HTTP " + res.status);
      const models = await res.json();   // [{id, name}, ...]

      if (!Array.isArray(models) || !models.length) {
        modelSelect.innerHTML = "";
        showTip("暂无型号数据");
        return;
      }

      modelSelect.innerHTML = models
        .map(m => `<option value="${m.id}">${m.name}</option>`)
        .join("");

      // 默认加载第一个型号
      await loadSeries(models[0].id);
    } catch (e) {
      console.error("加载型号列表失败:", e);
      showTip("加载失败");
    }
  }

  // 2. 加载某个型号的耗用曲线：/resist/api/usage/<id>
  async function loadSeries(modelId) {
    try {
      const res = await fetch(`/resist/api/usage/${encodeURIComponent(modelId)}`);
      if (!res.ok) throw new Error("HTTP " + res.status);
      const data = await res.json();  // {model, dates:[], use_days:[]}

      const dates = Array.isArray(data.dates) ? data.dates : [];
      const values = Array.isArray(data.use_days) ? data.use_days : [];

      if (!dates.length || !values.length) {
        showTip(`${data.model || "该型号"} 暂无耗用数据`);
        return;
      }

      // 最多保留 30 条，初始窗口显示最近 10 条
      const MAX_POINTS = 30;
      const DEFAULT_POINTS = 10;
      const startCut = Math.max(0, dates.length - MAX_POINTS);

      const xAll = dates.slice(startCut);
      const yAll = values.slice(startCut);
      const startIdx = Math.max(0, xAll.length - DEFAULT_POINTS);
      const endIdx = xAll.length - 1;

      chart.setOption({
        title: {
          text: `${data.model} 耗用趋势`,
          left: "center",
          top: 20,
          textStyle: { color: "#333", fontSize: 14 }
        },
        tooltip: {
          trigger: "axis",
          axisPointer: { type: "line" },
          formatter: params => {
            const p = params[0];
            return `${p.axisValue}<br/>耗用时间：${p.data} 天`;
          }
        },
        grid: { top: 60, left: 56, right: 40, bottom: 60, containLabel: true },
        xAxis: {
          type: "category",
          data: xAll,
          boundaryGap: false,
          axisTick: { alignWithLabel: true, length: 6 },
          axisLabel: {
            rotate: 30,
            margin: 16,
            color: "#666",
            hideOverlap: true,
            formatter: v => v    // 直接显示 YYYY-MM-DD
          }
        },
        yAxis: {
          type: "value",
          name: "耗用天数",
          minInterval: 1,
          axisLabel: { color: "#333" },
          splitLine: { lineStyle: { type: "dashed", color: "#ddd" } }
        },
        dataZoom: [
          {
            type: "inside",
            xAxisIndex: 0,
            startValue: startIdx,
            endValue: endIdx
          },
          {
            type: "slider",
            xAxisIndex: 0,
            height: 30,
            bottom: 10,
            startValue: startIdx,
            endValue: endIdx
          }
        ],
        series: [
          {
            name: "耗用天数",
            type: "line",
            smooth: true,
            symbol: "circle",
            symbolSize: 6,
            lineStyle: { width: 2 },
            data: yAll
          }
        ]
      }, true);
    } catch (e) {
      console.error("加载耗用曲线失败:", e);
      showTip("加载失败");
    }
  }

  // 下拉框切换型号
  modelSelect.addEventListener("change", e => {
    const id = e.target.value;
    if (id) {
      loadSeries(id);
    }
  });

  // 启动
  loadModels();
});
