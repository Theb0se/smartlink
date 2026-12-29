/* SmartLink – Chart.js rendering utilities (local offline compatible) */

(function () {
  "use strict";

  const PALETTE = [
    "#4f46e5",
    "#0ea5e9",
    "#10b981",
    "#f59e0b",
    "#8b5cf6",
    "#ec4899",
    "#14b8a6",
    "#64748b",
  ];

  const instances = [];

  function themeColors() {
    const isDark = document.documentElement.getAttribute("data-theme") === "dark";
    return {
      text: isDark ? "#cbd5e1" : "#475569",
      muted: isDark ? "#94a3b8" : "#64748b",
      grid: isDark ? "rgba(148, 163, 184, 0.14)" : "rgba(15, 23, 42, 0.06)",
      tooltipBg: isDark ? "#1e293b" : "#0f172a",
      surfaceBorder: isDark ? "#111827" : "#ffffff",
    };
  }

  function renderActivityChart(canvasId, series) {
    const canvas = document.getElementById(canvasId);
    if (!canvas || typeof Chart === "undefined") return null;

    const colors = themeColors();
    const ctx = canvas.getContext("2d");

    const gradient = ctx.createLinearGradient(0, 0, 0, 220);
    gradient.addColorStop(0, "rgba(79, 70, 229, 0.24)");
    gradient.addColorStop(1, "rgba(79, 70, 229, 0.01)");

    const chart = new Chart(ctx, {
      type: "line",
      data: {
        labels: series.labels || [],
        datasets: [
          {
            label: "Clicks",
            data: series.counts || [],
            borderColor: "#4f46e5",
            backgroundColor: gradient,
            borderWidth: 2.2,
            fill: true,
            tension: 0.32,
            pointRadius: 2.5,
            pointHoverRadius: 5,
            pointBackgroundColor: "#4f46e5",
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: {
          mode: "index",
          intersect: false,
        },
        plugins: {
          legend: { display: false },
          tooltip: {
            backgroundColor: colors.tooltipBg,
            padding: 10,
            cornerRadius: 8,
            displayColors: false,
            callbacks: {
              label: function (context) {
                const v = context.parsed.y || 0;
                return v === 1 ? "1 click" : v + " clicks";
              },
            },
          },
        },
        scales: {
          x: {
            grid: { display: false },
            ticks: {
              color: colors.muted,
              maxRotation: 0,
              autoSkip: true,
              maxTicksLimit: 8,
              font: { size: 11 },
            },
            border: { display: false },
          },
          y: {
            beginAtZero: true,
            grid: { color: colors.grid },
            ticks: {
              color: colors.muted,
              precision: 0,
              font: { size: 11 },
            },
            border: { display: false },
          },
        },
      },
    });

    instances.push({ type: "line", chart });
    return chart;
  }

  function renderDoughnutChart(canvasId, series) {
    const canvas = document.getElementById(canvasId);
    if (!canvas || typeof Chart === "undefined") return null;

    const colors = themeColors();
    const chart = new Chart(canvas.getContext("2d"), {
      type: "doughnut",
      data: {
        labels: series.labels || [],
        datasets: [
          {
            data: series.counts || [],
            backgroundColor: PALETTE.slice(0, (series.labels || []).length),
            borderColor: colors.surfaceBorder,
            borderWidth: 2,
            hoverOffset: 4,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: "66%",
        plugins: {
          legend: {
            position: "bottom",
            labels: {
              color: colors.text,
              usePointStyle: true,
              pointStyle: "circle",
              boxWidth: 8,
              padding: 14,
              font: { size: 12 },
            },
          },
          tooltip: {
            backgroundColor: colors.tooltipBg,
            padding: 10,
            cornerRadius: 8,
          },
        },
      },
    });

    instances.push({ type: "doughnut", chart });
    return chart;
  }

  function renderBarChart(canvasId, series) {
    const canvas = document.getElementById(canvasId);
    if (!canvas || typeof Chart === "undefined") return null;

    const colors = themeColors();
    const chart = new Chart(canvas.getContext("2d"), {
      type: "bar",
      data: {
        labels: series.labels || [],
        datasets: [
          {
            label: "Clicks",
            data: series.counts || [],
            backgroundColor: PALETTE[0],
            borderRadius: 6,
            maxBarThickness: 36,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
          tooltip: {
            backgroundColor: colors.tooltipBg,
            padding: 10,
            cornerRadius: 8,
            displayColors: false,
          },
        },
        scales: {
          x: {
            grid: { display: false },
            ticks: { color: colors.muted, font: { size: 11 } },
            border: { display: false },
          },
          y: {
            beginAtZero: true,
            grid: { color: colors.grid },
            ticks: { color: colors.muted, precision: 0, font: { size: 11 } },
            border: { display: false },
          },
        },
      },
    });

    instances.push({ type: "bar", chart });
    return chart;
  }

  window.addEventListener("smartlink:theme-changed", function () {
    const colors = themeColors();
    instances.forEach(function (entry) {
      const c = entry.chart;
      if (entry.type === "doughnut") {
        c.data.datasets[0].borderColor = colors.surfaceBorder;
        c.options.plugins.legend.labels.color = colors.text;
      } else {
        c.options.scales.x.ticks.color = colors.muted;
        c.options.scales.y.ticks.color = colors.muted;
        c.options.scales.y.grid.color = colors.grid;
      }
      c.options.plugins.tooltip.backgroundColor = colors.tooltipBg;
      c.update("none");
    });
  });

  window.SmartLinkCharts = {
    renderActivityChart,
    renderDoughnutChart,
    renderBarChart,
  };
})();
