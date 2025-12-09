// offline1_chart.js - Updated and Patched Version for New UI
// (Safe against missing DOM elements)

console.log("offline1_chart.js 已加载：使用新版 UI 模式");

(function () {
  const chartDom   = document.getElementById("offline1Chart");
  const msgEl      = document.getElementById("offline1Message");
  const selResist  = document.getElementById("selResist");
  const selTarget  = document.getElementById("selTarget");

  if (!chartDom || !msgEl || !selResist || !selTarget) {
    console.error("【offline1_chart】页面缺少必要元素");
    return;
  }

  const chart = echarts.init(chartDom);

  function setMessage(text, isError) {
    msgEl.textContent = text || "";
    msgEl.classList.toggle("text-danger", !!isError);
    msgEl.classList.toggle("text-muted", !isError);
  }

  function safeGet(id) {
    const el = document.getElementById(id);
    return el ? el.value : "";
  }

  function buildOption(data) {
    const months = data.months || [];
    const mean   = data.mean   || [];
    const cv     = (data.cv || []).map(v => v * 100);

    const lower   = data.lower;
    const upper   = data.upper;
    const cvLimit = data.cv_limit != null ? data.cv_limit * 100 : null;

    return {
      tooltip: { trigger: "axis" },
      legend: { top: 0 },
      grid: { left: "8%", right: "8%", top: 40, bottom: 60 },
      xAxis: {
        type: "category",
        data: months,
        axisLabel: { rotate: -45 }
      },
      yAxis: [
        { type: "value", name: "厚度 (nm)" },
        { type: "value", name: "CV (%)" }
      ],
      series: [
        { name: "平均厚度", type: "line", yAxisIndex: 0, smooth: true, showSymbol: true, data: mean },
        { name: "厚度下限", type: "line", yAxisIndex: 0, symbol: "none", lineStyle: { type: "dashed" }, data: months.map(() => lower) },
        { name: "厚度上限", type: "line", yAxisIndex: 0, symbol: "none", lineStyle: { type: "dashed" }, data: months.map(() => upper) },
        { name: "CV",        type: "line", yAxisIndex: 1, smooth: true, showSymbol: true, data: cv },
        { name: "CV 上限",   type: "line", yAxisIndex: 1, symbol: "none", lineStyle: { type: "dashed" }, data: months.map(() => cvLimit) },

        // ★ 备注标记点（按 months / mean / remarks 生成）
        {
          name: "备注",
          type: "scatter",
          yAxisIndex: 0,
          symbol: "pin",
          symbolSize: 20,
          itemStyle: { color: "#ff6b6b" },
          data: (data.remarks || [])
            .map((txt, idx) => {
              if (!txt || !txt.trim()) return null;      // 没备注就不画点
              const x = months[idx];
              const y = mean[idx];
              if (x == null || y == null) return null;   // 防御一下空值
              return {
                name: "备注",
                value: [x, y],        // [日期, 平均值]，适配类目轴
                remark: txt.trim(),
              };
            })
            .filter(Boolean),
          tooltip: {
            formatter: (p) => {
              const [x, y] = p.value;
              const remark = p.data.remark || "";
              const yText =
                typeof y === "number" ? y.toFixed(1) : y;
              return `${x}<br/>平均值：${yText}<br/>备注：${remark}`;
            },
          },
        },
      ]
    };
  }

  async function loadCurve() {
    const resist = selResist.value;
    const target = selTarget.value;

    if (!resist || !target) {
      chart.clear();
      setMessage("请选择光刻胶与目标厚度。", true);
      return;
    }

    setMessage("加载中...");

    try {
      const resp = await axios.get("/machine/api/offline1/curve", {
        params: { resist, target: parseInt(target, 10) }
      });

      const data = resp.data;
      if (!data.months || data.months.length === 0) {
        chart.clear();
        setMessage("没有找到数据。", true);
        return;
      }

      chart.setOption(buildOption(data));
      setMessage(`当前：${data.resist} / ${data.target} nm`);
    } catch (err) {
      console.error(err);
      chart.clear();
      setMessage("加载失败，请检查服务器接口。", true);
    }
  }

  selResist.addEventListener("change", () => {
    if (selTarget.value) loadCurve();
  });

  selTarget.addEventListener("change", () => {
    if (selResist.value) loadCurve();
  });

  window.addEventListener("load", () => {
    if (selResist.options.length > 0 && !selResist.value) selResist.selectedIndex = 0;
    if (selTarget.options.length > 0 && !selTarget.value) selTarget.selectedIndex = 0;
    if (selResist.value && selTarget.value) loadCurve();
  });

  window.addEventListener("resize", () => chart.resize());
})();