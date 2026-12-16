/* ============================================================
   主流大语言模型编程能力多维自动化评测 —— 前端交互与学术矢量图渲染
   纯原生实现，无外部依赖，支持高清图片/矢量图导出与论文三线表复制
   ============================================================ */

(function () {
  "use strict";

  const PALETTE = ["#1d4ed8", "#0f766e", "#b45309", "#7e22ce", "#0369a1", "#be123c", "#4d7c0f", "#a21caf"];

  const CAT_LABEL = {
    Algorithm: "算法推理",
    BugFix: "缺陷修复",
    Engineering: "工程实践",
    Adversarial: "对抗专题",
  };

  const DIFF_LABEL = {
    Easy: "基础",
    Medium: "中等",
    Hard: "困难",
    Extreme: "极难",
  };

  const MODE_LABEL = {
    api: "API",
    cli: "CLI",
  };

  const STATUS_LABEL = {
    pass: "全部通过",
    partial: "部分通过",
    fail: "未通过",
    pending: "待评测",
  };

  const ERROR_ITEMS = [
    { key: "assertion_failed", label: "常规断言失败", color: "#dc2626" },
    { key: "edge_failed", label: "边界条件遗漏", color: "#d97706" },
    { key: "perf_failed", label: "性能未达标", color: "#2563eb" },
    { key: "timeout", label: "执行超时", color: "#7c3aed" },
    { key: "runtime_error", label: "运行异常", color: "#0891b2" },
    { key: "syntax_error", label: "语法错误", color: "#4b5563" },
    { key: "api_error", label: "调用失败", color: "#9ca3af" },
  ];

  const IS_STATIC = document.documentElement.dataset.static === "true";

  const state = {
    data: null,
    mode: "auto", // auto | real | demo
    activeView: "overview",
    selectedReviewQid: null,
    reviewTabCache: {},
    staticQuestionsCache: { real: null, demo: null },
    problemDetailsCache: { real: null, demo: null },
  };

  const $ = (id) => document.getElementById(id);

  function catName(c) {
    return CAT_LABEL[c] || c;
  }

  function diffName(d) {
    return DIFF_LABEL[d] || d;
  }

  function modelColor(idx) {
    return PALETTE[idx % PALETTE.length];
  }

  function rankedModels() {
    return [...state.data.models].sort(
      (a, b) =>
        (b.pass_rate - a.pass_rate) ||
        ((b.completed || 0) - (a.completed || 0)) ||
        ((a.avg_latency_s ?? 9e9) - (b.avg_latency_s ?? 9e9))
    );
  }

  function colorForModel(m) {
    const idx = state.data.models.findIndex((x) => x.id === m.id);
    return modelColor(idx < 0 ? 0 : idx);
  }

  function modelTotalMinutes(m) {
    if (typeof m.total_time_s === "number") return m.total_time_s / 60;
    if (typeof m.avg_latency_s === "number") return m.avg_latency_s;
    return null;
  }

  function shortModelLabel(label) {
    return label.replace(/（.*?）/g, "").trim();
  }

  function escHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  let toastTimer = null;
  function showToast(msg) {
    const el = $("toast");
    el.textContent = msg;
    el.classList.remove("is-hidden");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.add("is-hidden"), 2600);
  }

  function showTooltip(evt, html) {
    const tip = $("chartTooltip");
    tip.innerHTML = html;
    tip.classList.remove("is-hidden");
    const pad = 14;
    let x = evt.clientX + pad;
    let y = evt.clientY + pad;
    const rect = tip.getBoundingClientRect();
    if (x + rect.width > window.innerWidth - 10) x = evt.clientX - rect.width - pad;
    if (y + rect.height > window.innerHeight - 10) y = evt.clientY - rect.height - pad;
    tip.style.left = `${x}px`;
    tip.style.top = `${y}px`;
  }

  function hideTooltip() {
    $("chartTooltip").classList.add("is-hidden");
  }

  /* ---------------- 数据拉取（自动兼容本地动态服务与线上纯静态托管） ---------------- */
  async function loadSummary(mode) {
    try {
      let data;
      if (IS_STATIC) {
        let targetMode = mode;
        if (mode === "auto") {
          try {
            const realResp = await fetch("./data/summary_real.json", { cache: "no-store" });
            if (realResp.ok) {
              const realData = await realResp.json();
              if (realData.has_real_results) {
                data = realData;
              }
            }
          } catch (_) {
            // 忽略预读异常，回退至演示样例
          }
          if (!data) {
            targetMode = "demo";
          }
        }
        if (!data) {
          const file = targetMode === "real" ? "./data/summary_real.json" : "./data/summary_demo.json";
          const resp = await fetch(file, { cache: "no-store" });
          if (!resp.ok) throw new Error("读取静态评测数据失败");
          data = await resp.json();
        }
      } else {
        const resp = await fetch(`/api/summary?mode=${encodeURIComponent(mode)}`);
        if (!resp.ok) throw new Error("读取评测汇总失败");
        data = await resp.json();
      }
      state.data = data;
      state.mode = data.is_demo ? "demo" : "real";
      renderAll();
    } catch (err) {
      showToast("数据加载失败：" + err.message);
    }
  }

  async function triggerRescore() {
    const btn = $("btnRescore");
    btn.disabled = true;
    btn.textContent = "评测中…";
    try {
      const resp = await fetch("/api/rescore", { method: "POST" });
      if (!resp.ok) throw new Error("重新评测失败");
      const data = await resp.json();
      state.data = data;
      state.mode = "real";
      renderAll();
      if (data.has_real_results) {
        showToast("已完成本地全部生成代码的自动化判分");
      } else {
        showToast("尚未检测到模型生成的代码文件，已显示真实空状态");
      }
    } catch (err) {
      showToast("评测过程出错：" + err.message);
    } finally {
      btn.disabled = false;
      btn.textContent = "重新评测";
    }
  }

  /* ---------------- 顶部与核心指标 ---------------- */
  function renderHeaderAndKpi() {
    const d = state.data;
    const isDemo = Boolean(d.is_demo);

    $("btnModeReal").classList.toggle("is-active", !isDemo);
    $("btnModeDemo").classList.toggle("is-active", isDemo);

    const banner = $("demoBanner");
    if (isDemo) {
      banner.classList.remove("is-hidden");
      if (IS_STATIC) {
        $("demoBannerText").textContent = d.has_real_results
          ? "当前处于「演示样例」预览视图；站点已收录真实评测数据，可随时切回「真实数据」。"
          : "当前展示的是基于真实题库生成的演示样例数据，仅供论文版式与图表效果预览。在本地跑完批量评测后，运行静态导出脚本并推送仓库即可同步更新线上真实数据。";
      } else {
        $("demoBannerText").textContent = d.has_real_results
          ? "当前处于「演示样例」预览视图；本地已检测到真实评测产出，可随时切回「真实数据」。"
          : "当前展示的是基于现有真实题库生成的演示样例数据，仅供论文版式与图表预览。运行批量评测后，请切换至「真实数据」并点击「重新评测」。";
      }
    } else if (!d.has_real_results) {
      banner.classList.remove("is-hidden");
      $("demoBannerText").textContent = IS_STATIC
        ? "当前为真实评测视图，尚未收录已生成的模型代码数据。在本地运行批量评测并执行静态导出脚本推送仓库后，此处将自动展示真实数据；当前可先切至「演示样例」预览图表效果。"
        : "当前为真实评测视图，尚未检测到已生成的模型代码文件。运行评测脚本后点击右上角「重新评测」，或先切至「演示样例」预览论文图表效果。";
    } else {
      banner.classList.add("is-hidden");
    }

    $("btnSwitchRealFromBanner").textContent = isDemo ? "切换真实数据" : "查看演示样例";

    const catText = (d.categories || []).map(catName).join("、") || "多维题型";
    const catCount = (d.categories || []).length || 3;
    $("heroSubtitle").textContent =
      `基于统一中文题面与独立临时目录子进程隔离判分（非完整安全沙箱），围绕${catText}共 ${catCount} 个维度，对 ${d.models.length} 个主流模型开展一次性通过率、统计稳健性与运行效率定量评测。`;
    $("heroMeta").textContent = isDemo
      ? "数据口径：论文演示样例"
      : `真实评测更新时间：${d.generated_at}`;

    $("kpiTotal").textContent = `${d.total_questions} 题`;
    $("kpiTotalNote").textContent = `涵盖 ${(d.difficulties || []).map(diffName).join(" / ")} 难度梯度`;

    const ranked = [...d.models].sort((a, b) => (b.pass_rate - a.pass_rate) || ((a.avg_latency_s ?? 9e9) - (b.avg_latency_s ?? 9e9)));
    const top = ranked[0];
    if (top && (top.completed > 0 || isDemo)) {
      $("kpiLeader").textContent = shortModelLabel(top.label);
      $("kpiLeaderNote").textContent = `通过 ${top.passed} / ${top.total} 题（${top.effort}）`;
      $("kpiBestRate").textContent = `${top.pass_rate.toFixed(1)}%`;
      $("kpiBestNote").textContent = `语法正确率 ${top.syntax_rate.toFixed(1)}%，性能达标率 ${top.perf_rate.toFixed(1)}%`;
    } else {
      $("kpiLeader").textContent = "等待实测";
      $("kpiLeaderNote").textContent = "请先运行评测脚本生成代码";
      $("kpiBestRate").textContent = "0.0%";
      $("kpiBestNote").textContent = "基础、边界与性能全部通过才计满分";
    }

    const validLats = d.models.filter((m) => typeof m.avg_time_per_q_s === "number");
    if (validLats.length) {
      const avgLat = validLats.reduce((a, b) => a + b.avg_time_per_q_s, 0) / validLats.length;
      $("kpiAvgLatency").textContent = `${avgLat.toFixed(1)} 秒`;
      const fastest = [...validLats].sort((a, b) => a.avg_time_per_q_s - b.avg_time_per_q_s)[0];
      $("kpiLatencyNote").textContent = `平均单题最快：${shortModelLabel(fastest.label)}（${fastest.avg_time_per_q_s.toFixed(1)} 秒）`;
    } else {
      $("kpiAvgLatency").textContent = "--";
      $("kpiLatencyNote").textContent = "暂无总用时记录";
    }
  }

  /* ---------------- 论文标准三线表 ---------------- */
  function renderSummaryTable() {
    const models = rankedModels();
    const tbody = $("summaryTableBody");
    if (!models.length) {
      tbody.innerHTML = '<tr><td colspan="11" class="col-left">暂无受测模型配置</td></tr>';
      return;
    }

    const hasAny = models.some((m) => m.completed > 0);
    const maxOf = (key) => (hasAny ? Math.max(...models.map((m) => m[key] ?? -1)) : -999);
    const avgTimes = models.map((m) => m.avg_time_per_q_s).filter((v) => typeof v === "number");
    const minAvgTime = avgTimes.length ? Math.min(...avgTimes) : -999;

    const bestPass = maxOf("pass_rate");
    const bestBasic = maxOf("basic_rate");
    const bestEdge = maxOf("edge_rate");
    const bestPerf = maxOf("perf_rate");
    const bestSyntax = maxOf("syntax_rate");

    const fmtPct = (v, best) => {
      const s = `${Number(v || 0).toFixed(1)}%`;
      return hasAny && v === best && best > 0 ? `<span class="best-num">${s}</span>` : s;
    };

    tbody.innerHTML = models
      .map((m, idx) => {
        const avgStr = typeof m.avg_time_per_q_s === "number" ? m.avg_time_per_q_s.toFixed(2) : "—";
        const avgCell =
          typeof m.avg_time_per_q_s === "number" && m.avg_time_per_q_s === minAvgTime
            ? `<span class="best-num">${avgStr}</span>`
            : avgStr;
        const timeCell = m.total_time_label ? escHtml(m.total_time_label) : "—";
        return `<tr>
          <td class="cell-center" style="font-weight:${idx === 0 ? 700 : 500};color:${idx === 0 ? "#b45309" : "#71717a"};">${idx + 1}</td>
          <td class="col-left">
            <span class="model-cell">
              <i class="model-dot" style="background:${colorForModel(m)}"></i>
              <span>${escHtml(m.label)}</span>
            </span>
          </td>
          <td>${escHtml(MODE_LABEL[m.mode] || m.mode)}</td>
          <td>${m.completed} / ${m.total}</td>
          <td>${fmtPct(m.pass_rate, bestPass)}</td>
          <td>${fmtPct(m.basic_rate, bestBasic)}</td>
          <td>${fmtPct(m.edge_rate, bestEdge)}</td>
          <td>${fmtPct(m.perf_rate, bestPerf)}</td>
          <td>${fmtPct(m.syntax_rate, bestSyntax)}</td>
          <td>${avgCell}</td>
          <td>${timeCell}</td>
        </tr>`;
      })
      .join("");
  }

  /* ---------------- 表 2：答题方式、速度与代码风格画像 ---------------- */
  function renderStyleTable() {
    const models = rankedModels();
    const tbody = $("styleTableBody");
    if (!tbody) return;
    if (!models.length) {
      tbody.innerHTML = '<tr><td colspan="9" class="col-left">暂无受测模型配置</td></tr>';
      return;
    }
    const fmt = (v, digits, suffix = "") =>
      typeof v === "number" && Number.isFinite(v) ? `${v.toFixed(digits)}${suffix}` : "—";
    tbody.innerHTML = models
      .map((m) => {
        const st = m.style_stats || {};
        const incomplete = (m.completed || 0) < (m.total || 0);
        const tech = st.tech_counts && typeof st.tech_counts === "object" ? Object.entries(st.tech_counts) : [];
        const tagHtml = tech.length
          ? `<div class="tech-tags">${tech
              .slice(0, 5)
              .map(([name, count]) => `<span class="tag-chip">${escHtml(name)} ×${count}</span>`)
              .join("")}</div>`
          : "—";
        const defsCell =
          typeof st.avg_defs === "number"
            ? `${st.avg_defs.toFixed(1)} / ${typeof st.avg_classes === "number" ? st.avg_classes.toFixed(1) : "0.0"}`
            : "—";
        return `<tr>
          <td class="col-left">
            <span class="model-cell">
              <i class="model-dot" style="background:${colorForModel(m)}"></i>
              <span>${escHtml(m.label)}</span>
            </span>${incomplete && st.files ? `<div class="q-meta-sub">画像基于已完成 ${st.files}/${m.total} 题</div>` : ""}
          </td>
          <td>${escHtml(MODE_LABEL[m.mode] || m.mode)}</td>
          <td>${escHtml(m.effort || "—")}</td>
          <td>${fmt(m.avg_time_per_q_s, 2)}</td>
          <td>${escHtml(m.total_time_label || "—")}</td>
          <td>${fmt(st.avg_lines, 1)}</td>
          <td>${fmt(st.comment_ratio, 2, "%")}</td>
          <td>${defsCell}</td>
          <td class="col-left">${tagHtml}</td>
        </tr>`;
      })
      .join("");
  }

  /* ---------------- 图 6：答题速度对比（平均单题用时） ---------------- */
  function renderSpeedChart() {
    const el = $("chartSpeed");
    if (!el) return;
    const models = state.data.models
      .filter((m) => typeof m.avg_time_per_q_s === "number")
      .sort((a, b) => a.avg_time_per_q_s - b.avg_time_per_q_s);
    const W = 1120;
    const rowH = 38;
    if (!models.length) {
      el.innerHTML = makeSvg(W, 120, `<text x="${W / 2}" y="64" text-anchor="middle" font-size="13" fill="#71717a">暂无平均单题用时数据</text>`);
      return;
    }
    const pad = { top: 40, right: 96, bottom: 28, left: 262 };
    const H = pad.top + pad.bottom + models.length * rowH;
    const plotW = W - pad.left - pad.right;
    const maxV = Math.max(...models.map((m) => m.avg_time_per_q_s));
    const axisMax = Math.ceil((maxV * 1.12) / 10) * 10 || 10;
    const parts = [];

    for (let i = 0; i <= 4; i++) {
      const v = (axisMax * i) / 4;
      const x = pad.left + (i / 4) * plotW;
      parts.push(
        `<line x1="${x.toFixed(1)}" y1="${pad.top - 6}" x2="${x.toFixed(1)}" y2="${H - pad.bottom}" stroke="${i === 0 ? "#a1a1aa" : "#eef0f3"}" stroke-width="1"${i > 0 ? ' stroke-dasharray="3,3"' : ""}/>`,
        `<text x="${x.toFixed(1)}" y="${H - 10}" text-anchor="middle" font-size="11" fill="#71717a">${v.toFixed(v % 1 === 0 ? 0 : 1)} 秒</text>`
      );
    }
    parts.push(`<text x="${pad.left}" y="20" font-size="11.5" font-weight="600" fill="#52525b">平均单题用时（计分总用时 ÷ 40 题；DeepSeek 为前 11 题外推，越短越快）</text>`);

    models.forEach((m, i) => {
      const y = pad.top + i * rowH;
      const cy = y + rowH / 2;
      const bw = Math.max(2, (m.avg_time_per_q_s / axisMax) * plotW);
      const color = colorForModel(m);
      const tip = `<b>${escHtml(m.label)}</b><br/>平均单题用时：${m.avg_time_per_q_s.toFixed(2)} 秒<br/>总用时：${escHtml(m.total_time_label || "—")}<br/>综合通过率：${m.pass_rate.toFixed(1)}%`;
      if (i % 2 === 1) {
        parts.push(`<rect x="12" y="${y + 1}" width="${W - 24}" height="${rowH - 2}" rx="4" fill="#fafafa"/>`);
      }
      parts.push(
        `<text x="36" y="${cy + 4}" text-anchor="end" font-size="11.5" font-weight="700" fill="${i === 0 ? "#b45309" : "#71717a"}">#${i + 1}</text>`,
        `<text x="${pad.left - 12}" y="${cy + 4}" text-anchor="end" font-size="12" font-weight="500" fill="#27272a">${escHtml(shortModelLabel(m.label))}</text>`,
        `<rect x="${pad.left}" y="${y + 12}" width="${plotW}" height="15" rx="4" fill="#f1f5f9"/>`,
        `<rect x="${pad.left}" y="${y + 12}" width="${bw.toFixed(1)}" height="15" rx="4" fill="${color}" fill-opacity="0.9" data-tip="${escHtml(tip)}"/>`,
        `<text x="${(pad.left + bw + 8).toFixed(1)}" y="${cy + 4}" font-size="11.5" font-weight="600" fill="#18181b">${m.avg_time_per_q_s.toFixed(2)} 秒</text>`
      );
    });

    el.innerHTML = makeSvg(W, H, parts.join(""));
    bindSvgTooltips(el);
  }

  /* ---------------- 矢量图辅助 ---------------- */
  function makeSvg(w, h, body) {
    return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" style="background:#ffffff;font-family:'PingFang SC','Microsoft YaHei UI',sans-serif;">
      <rect x="0" y="0" width="${w}" height="${h}" fill="#ffffff"/>
      ${body}
    </svg>`;
  }

  function bindSvgTooltips(container) {
    container.querySelectorAll("[data-tip]").forEach((el) => {
      el.style.cursor = "pointer";
      el.addEventListener("mousemove", (e) => showTooltip(e, el.getAttribute("data-tip")));
      el.addEventListener("mouseleave", hideTooltip);
    });
  }

  function estimateTextWidth(str, fontSize) {
    let w = 0;
    for (const ch of String(str)) {
      w += ch.charCodeAt(0) > 255 ? fontSize : fontSize * 0.58;
    }
    return w;
  }

  function layoutLegend(models, startX, maxWidth, style) {
    // 流式自适应两行图例排布，避免较长模型名相互紧贴
    const items = [];
    let x = startX;
    let y = 12;
    let rows = 1;
    const rowGap = 20;
    models.forEach((m, i) => {
      const text = shortModelLabel(m.label);
      const itemW = 20 + estimateTextWidth(text, 11.5) + 18;
      if (x > startX && x + itemW > startX + maxWidth) {
        x = startX;
        y += rowGap;
        rows += 1;
      }
      if (style === "line") {
        items.push(
          `<line x1="${x.toFixed(1)}" y1="${y + 5}" x2="${(x + 14).toFixed(1)}" y2="${y + 5}" stroke="${modelColor(i)}" stroke-width="2.5"/>`,
          `<circle cx="${(x + 7).toFixed(1)}" cy="${y + 5}" r="3" fill="${modelColor(i)}"/>`,
          `<text x="${(x + 19).toFixed(1)}" y="${y + 9}" font-size="11.5" fill="#27272a">${escHtml(text)}</text>`
        );
      } else {
        items.push(
          `<rect x="${x.toFixed(1)}" y="${y}" width="10" height="10" rx="2" fill="${modelColor(i)}"/>`,
          `<text x="${(x + 15).toFixed(1)}" y="${y + 9}" font-size="11.5" fill="#27272a">${escHtml(text)}</text>`
        );
      }
      x += itemW;
    });
    return { svg: items.join(""), topPad: rows > 1 ? 62 : 44 };
  }

  /* ---------------- 图 1：综合通过率排行榜（Leaderboard 横向条形图） ---------------- */
  function renderCategoryChart() {
    const models = rankedModels();
    const W = 1120;
    const rowH = 44;
    const pad = { top: 34, right: 96, bottom: 34, left: 300 };
    const H = pad.top + pad.bottom + Math.max(models.length, 1) * rowH;
    const plotW = W - pad.left - pad.right;
    const parts = [];

    for (let v = 0; v <= 100; v += 25) {
      const x = pad.left + (v / 100) * plotW;
      parts.push(
        `<line x1="${x.toFixed(1)}" y1="${pad.top}" x2="${x.toFixed(1)}" y2="${H - pad.bottom}" stroke="${v === 0 ? "#a1a1aa" : "#eef0f3"}" stroke-width="1"${v > 0 ? ' stroke-dasharray="3,3"' : ""}/>`,
        `<text x="${x.toFixed(1)}" y="${H - 12}" text-anchor="middle" font-size="11" fill="#71717a">${v}%</text>`
      );
    }
    parts.push(
      `<text x="${pad.left}" y="18" font-size="11.5" font-weight="600" fill="#52525b">综合通过率（一次性通过语法 + 基础 + 边界 + 性能四阶段）</text>`
    );

    models.forEach((m, i) => {
      const y = pad.top + i * rowH;
      const cy = y + 16;
      const color = colorForModel(m);
      const val = Number(m.pass_rate || 0);
      const bw = Math.max(0, Math.min(plotW, (val / 100) * plotW));
      const incomplete = (m.completed || 0) < (m.total || 0);
      const tip = `<b>${escHtml(m.label)}</b><br/>综合通过率：${val.toFixed(1)}%（${m.passed || 0}/${m.total || 0} 题）<br/>调用方式：${escHtml(MODE_LABEL[m.mode] || m.mode)} · ${escHtml(m.effort || "标准")}<br/>总用时：${escHtml(m.total_time_label || "—")}`;
      if (i % 2 === 1) {
        parts.push(`<rect x="14" y="${y + 2}" width="${W - 28}" height="${rowH - 4}" rx="4" fill="#fafafa"/>`);
      }
      parts.push(
        `<text x="42" y="${cy + 5}" text-anchor="end" font-size="12" font-weight="700" fill="${i === 0 ? "#b45309" : "#71717a"}">#${i + 1}</text>`,
        `<text x="56" y="${cy + 1}" font-size="12.5" font-weight="600" fill="#18181b" data-tip="${escHtml(tip)}">${escHtml(shortModelLabel(m.label))}</text>`
      );
      const sub = `${MODE_LABEL[m.mode] || m.mode} · ${m.effort || "标准"} · ${m.completed}/${m.total} 题`;
      parts.push(`<text x="56" y="${cy + 16}" font-size="10.5" fill="${incomplete ? "#b45309" : "#71717a"}">${escHtml(sub)}</text>`);
      parts.push(
        `<rect x="${pad.left}" y="${y + 10}" width="${plotW}" height="18" rx="4" fill="#f1f5f9"/>`,
        `<rect x="${pad.left}" y="${y + 10}" width="${bw.toFixed(1)}" height="18" rx="4" fill="${color}" fill-opacity="${incomplete ? 0.45 : 1}" data-tip="${escHtml(tip)}"/>`,
        `<text x="${W - 18}" y="${cy + 5}" text-anchor="end" font-size="13.5" font-weight="700" fill="#18181b">${val.toFixed(1)}%</text>`
      );
      if (incomplete) {
        parts.push(`<text x="${W - 18}" y="${cy + 19}" text-anchor="end" font-size="9.5" fill="#b45309">未完赛</text>`);
      }
    });

    const el = $("chartCategory");
    el.innerHTML = makeSvg(W, H, parts.join(""));
    bindSvgTooltips(el);
  }

  /* ---------------- 图 2：多维编程能力热力矩阵 ---------------- */
  function renderRadarChart() {
    const d = state.data;
    const models = rankedModels();
    const cols = [
      { key: "_overall", label: "综合", get: (m) => m.pass_rate ?? 0 },
      ...((d.categories || []).map((c) => ({ key: c, label: catName(c), get: (m) => m.by_category?.[c] ?? 0 }))),
      { key: "_edge", label: "边界鲁棒", get: (m) => m.edge_rate ?? 0 },
      { key: "_perf", label: "性能达标", get: (m) => m.perf_rate ?? 0 },
      { key: "_syntax", label: "语法规范", get: (m) => m.syntax_rate ?? 0 },
    ];
    const W = 1120;
    const rowH = 38;
    const pad = { top: 44, left: 238, right: 24 };
    const H = pad.top + Math.max(models.length, 1) * rowH + 30;
    const plotW = W - pad.left - pad.right;
    const cellW = plotW / cols.length;
    const parts = [];

    const heat = (v) => {
      if (v >= 93) return ["#1d4ed8", "#ffffff"];
      if (v >= 85) return ["#60a5fa", "#ffffff"];
      if (v >= 75) return ["#bfdbfe", "#1e3a8a"];
      if (v >= 60) return ["#dbeafe", "#1e3a8a"];
      return ["#f1f5f9", "#475569"];
    };

    cols.forEach((col, ci) => {
      const cx = pad.left + ci * cellW + cellW / 2;
      parts.push(`<text x="${cx.toFixed(1)}" y="26" text-anchor="middle" font-size="11.5" font-weight="600" fill="#52525b">${escHtml(col.label)}</text>`);
    });

    models.forEach((m, i) => {
      const y = pad.top + i * rowH;
      const cy = y + rowH / 2;
      const color = colorForModel(m);
      if (i % 2 === 1) {
        parts.push(`<rect x="14" y="${y + 2}" width="${W - 28}" height="${rowH - 4}" rx="4" fill="#fafafa"/>`);
      }
      parts.push(
        `<text x="38" y="${cy + 4}" text-anchor="end" font-size="11.5" font-weight="700" fill="${i === 0 ? "#b45309" : "#71717a"}">#${i + 1}</text>`,
        `<circle cx="52" cy="${cy}" r="4" fill="${color}"/>`,
        `<text x="62" y="${cy + 4}" font-size="12.5" font-weight="600" fill="#18181b">${escHtml(shortModelLabel(m.label))}</text>`
      );
      cols.forEach((col, ci) => {
        const val = Number(col.get(m) || 0);
        const [bg, fg] = heat(val);
        const cx = pad.left + ci * cellW + 1.5;
        const tip = `<b>${escHtml(m.label)}</b><br/>${escHtml(col.label)}：${val.toFixed(1)}%`;
        parts.push(
          `<rect x="${cx.toFixed(1)}" y="${y + 4}" width="${(cellW - 3).toFixed(1)}" height="${rowH - 8}" rx="4" fill="${bg}" data-tip="${escHtml(tip)}"/>`,
          `<text x="${(cx + cellW / 2 - 1.5).toFixed(1)}" y="${cy + 4}" text-anchor="middle" font-size="11.5" font-weight="600" fill="${fg}" pointer-events="none">${val.toFixed(1)}</text>`
        );
      });
    });

    // 底部图例
    const ly = H - 10;
    parts.push(`<text x="24" y="${ly}" font-size="10.5" fill="#71717a">低</text>`);
    ["#f1f5f9", "#dbeafe", "#bfdbfe", "#60a5fa", "#1d4ed8"].forEach((c, idx) => {
      parts.push(`<rect x="${44 + idx * 18}" y="${ly - 9}" width="16" height="10" rx="2" fill="${c}" stroke="#e5e7eb" stroke-width="0.6"/>`);
    });
    parts.push(`<text x="${44 + 5 * 18}" y="${ly}" font-size="10.5" fill="#71717a">高（%）</text>`);

    const el = $("chartRadar");
    el.innerHTML = makeSvg(W, H, parts.join(""));
    bindSvgTooltips(el);
  }

  /* ---------------- 图 3：难度梯度对比（哑铃图） ---------------- */
  function renderDifficultyChart() {
    const d = state.data;
    const models = rankedModels();
    const diffs = d.difficulties && d.difficulties.length ? d.difficulties : ["Hard", "Extreme"];
    const hardKey = diffs.includes("Hard") ? "Hard" : diffs[0];
    const extremeKey = diffs.find((x) => x !== hardKey) || hardKey;
    const W = 560;
    const rowH = 34;
    const pad = { top: 54, right: 34, bottom: 34, left: 156 };
    const H = pad.top + Math.max(models.length, 1) * rowH + pad.bottom;
    const plotW = W - pad.left - pad.right;
    const parts = [];
    const xOf = (v) => pad.left + (Math.max(0, Math.min(100, v)) / 100) * plotW;

    // 图例
    parts.push(
      `<circle cx="${pad.left + 4}" cy="17" r="4.5" fill="#ffffff" stroke="#94a3b8" stroke-width="2"/>`,
      `<text x="${pad.left + 14}" y="21" font-size="11" fill="#52525b">${escHtml(diffName(hardKey))}（Hard）</text>`,
      `<circle cx="${pad.left + 116}" cy="17" r="4.5" fill="#1d4ed8"/>`,
      `<text x="${pad.left + 126}" y="21" font-size="11" fill="#52525b">${escHtml(diffName(extremeKey))}（Extreme）</text>`
    );

    for (let v = 0; v <= 100; v += 25) {
      const x = xOf(v);
      parts.push(
        `<line x1="${x.toFixed(1)}" y1="${pad.top - 6}" x2="${x.toFixed(1)}" y2="${H - pad.bottom}" stroke="${v === 0 ? "#a1a1aa" : "#eef0f3"}" stroke-width="1"${v > 0 ? ' stroke-dasharray="3,3"' : ""}/>`,
        `<text x="${x.toFixed(1)}" y="${H - 12}" text-anchor="middle" font-size="11" fill="#71717a">${v}%</text>`
      );
    }

    models.forEach((m, i) => {
      const y = pad.top + i * rowH;
      const cy = y + rowH / 2;
      const color = colorForModel(m);
      const hardVal = Number(m.by_difficulty?.[hardKey] ?? 0);
      const extVal = Number(m.by_difficulty?.[extremeKey] ?? 0);
      const xh = xOf(hardVal);
      const xe = xOf(extVal);
      if (i % 2 === 1) {
        parts.push(`<rect x="12" y="${y + 1}" width="${W - 24}" height="${rowH - 2}" rx="4" fill="#fafafa"/>`);
      }
      parts.push(`<text x="${pad.left - 12}" y="${cy + 4}" text-anchor="end" font-size="11.5" font-weight="500" fill="#27272a">${escHtml(shortModelLabel(m.label))}</text>`);
      parts.push(`<line x1="${xh.toFixed(1)}" y1="${cy}" x2="${xe.toFixed(1)}" y2="${cy}" stroke="#d4d4d8" stroke-width="2.5"/>`);
      const tip = `<b>${escHtml(m.label)}</b><br/>${escHtml(diffName(hardKey))}：${hardVal.toFixed(1)}%<br/>${escHtml(diffName(extremeKey))}：${extVal.toFixed(1)}%`;
      parts.push(
        `<circle cx="${xh.toFixed(1)}" cy="${cy}" r="4.5" fill="#ffffff" stroke="#94a3b8" stroke-width="2" data-tip="${escHtml(tip)}"/>`,
        `<circle cx="${xe.toFixed(1)}" cy="${cy}" r="5" fill="${color}" stroke="#ffffff" stroke-width="1.4" data-tip="${escHtml(tip)}"/>`
      );
      if (Math.abs(xe - xh) > 34) {
        parts.push(`<text x="${(xh - 8).toFixed(1)}" y="${cy + 4}" text-anchor="end" font-size="10" fill="#71717a">${hardVal.toFixed(1)}</text>`);
      }
      parts.push(`<text x="${(xe + 8).toFixed(1)}" y="${cy + 4}" text-anchor="start" font-size="10" fill="#3f3f46">${extVal.toFixed(1)}</text>`);
    });

    const el = $("chartDifficulty");
    el.innerHTML = makeSvg(W, H, parts.join(""));
    bindSvgTooltips(el);
  }

  /* ---------------- 图 4：通过率与总用时效率前沿 ---------------- */
  function renderScatterChart() {
    const models = rankedModels();
    const W = 560;
    const H = 320;
    const pad = { top: 34, right: 32, bottom: 48, left: 50 };
    const plotW = W - pad.left - pad.right;
    const plotH = H - pad.top - pad.bottom;
    const valid = models
      .map((m, idx) => ({ m, t: modelTotalMinutes(m), color: colorForModel(m), rank: idx + 1 }))
      .filter((x) => typeof x.t === "number");
    const el = $("chartScatter");
    if (!valid.length) {
      el.innerHTML = makeSvg(W, H, `<text x="${W / 2}" y="${H / 2}" text-anchor="middle" font-size="13" fill="#71717a">暂无作答总用时数据，完成评测后自动绘制效率前沿图</text>`);
      return;
    }

    const maxT = Math.max(10, Math.ceil((Math.max(...valid.map((v) => v.t)) * 1.15) / 10) * 10);
    const parts = [];
    parts.push(`<rect x="${pad.left}" y="${pad.top}" width="${plotW * 0.5}" height="${plotH * 0.5}" fill="#f0fdf4" opacity="0.7"/>`);
    parts.push(`<text x="${pad.left + 8}" y="${pad.top + 15}" font-size="11" fill="#15803d">理想区域：用时更短且通过率更高</text>`);

    for (let v = 0; v <= 100; v += 25) {
      const y = pad.top + plotH - (v / 100) * plotH;
      parts.push(
        `<line x1="${pad.left}" y1="${y}" x2="${W - pad.right}" y2="${y}" stroke="${v === 0 ? "#a1a1aa" : "#e5e7eb"}" stroke-width="1"/>`,
        `<text x="${pad.left - 8}" y="${y + 4}" text-anchor="end" font-size="11" fill="#71717a">${v}%</text>`
      );
    }
    for (let step = 0; step <= 4; step++) {
      const lv = (maxT * step) / 4;
      const x = pad.left + (step / 4) * plotW;
      parts.push(
        `<line x1="${x.toFixed(1)}" y1="${pad.top}" x2="${x.toFixed(1)}" y2="${pad.top + plotH}" stroke="${step === 0 ? "#a1a1aa" : "#f1f3f5"}"/>`,
        `<text x="${x.toFixed(1)}" y="${H - 22}" text-anchor="middle" font-size="11" fill="#71717a">${lv.toFixed(lv % 1 === 0 ? 0 : 1)}</text>`
      );
    }
    parts.push(`<text x="${pad.left + plotW / 2}" y="${H - 4}" text-anchor="middle" font-size="11.5" fill="#52525b">整轮作答总用时（分钟）</text>`);

    const points = valid.map((v) => {
      const x = pad.left + (Math.min(maxT, v.t) / maxT) * plotW;
      const y = pad.top + plotH - (v.m.pass_rate / 100) * plotH;
      const label = `#${v.rank} ${shortModelLabel(v.m.label)}`;
      return { ...v, x, y, label };
    });

    const placedBoxes = [];
    const hitBox = (b1, b2) =>
      !(b1.x2 + 4 < b2.x1 || b1.x1 - 4 > b2.x2 || b1.y2 + 3 < b2.y1 || b1.y1 - 3 > b2.y2);
    points.forEach((p) => {
      const tw = estimateTextWidth(p.label, 11);
      const th = 15;
      const candidates = [
        { tx: p.x, ty: p.y - 14, anchor: "middle" },
        { tx: p.x, ty: p.y + 22, anchor: "middle" },
        { tx: p.x + 12, ty: p.y + 4, anchor: "start" },
        { tx: p.x - 12, ty: p.y + 4, anchor: "end" },
        { tx: p.x, ty: p.y - 28, anchor: "middle" },
        { tx: p.x, ty: p.y + 36, anchor: "middle" },
      ];
      let chosen = candidates[0];
      for (const cand of candidates) {
        let x1 = cand.tx;
        if (cand.anchor === "middle") x1 = cand.tx - tw / 2;
        else if (cand.anchor === "end") x1 = cand.tx - tw;
        const box = { x1, y1: cand.ty - 12, x2: x1 + tw, y2: cand.ty + (th - 12) };
        const inBounds = box.x1 >= pad.left + 2 && box.x2 <= W - pad.right + 14 && box.y1 >= pad.top + 16 && box.y2 <= pad.top + plotH - 2;
        const collidesLabel = placedBoxes.some((b) => hitBox(box, b));
        const collidesDot = points.some((o) => o !== p && hitBox(box, { x1: o.x - 9, y1: o.y - 9, x2: o.x + 9, y2: o.y + 9 }));
        if (inBounds && !collidesLabel && !collidesDot) {
          chosen = cand;
          placedBoxes.push(box);
          break;
        }
      }
      const tipParts = [
        `<b>${escHtml(p.m.label)}</b>`,
        `综合通过率：${p.m.pass_rate.toFixed(1)}%（${p.m.passed || 0}/${p.m.total || 0}）`,
        `总用时：${escHtml(p.m.total_time_label || p.t.toFixed(1) + " 分钟")}`,
      ];
      if (typeof p.m.avg_latency_s === "number") tipParts.push(`平均单题耗时：${p.m.avg_latency_s.toFixed(2)} 秒`);
      if ((p.m.completed || 0) < (p.m.total || 0)) tipParts.push("状态：未完赛");
      const tip = tipParts.join("<br/>");
      parts.push(
        `<circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="7" fill="${p.color}" fill-opacity="0.9" stroke="#ffffff" stroke-width="2"${(p.m.completed || 0) < (p.m.total || 0) ? ' stroke-dasharray="2,2"' : ""} data-tip="${escHtml(tip)}"/>`,
        `<text x="${chosen.tx.toFixed(1)}" y="${chosen.ty.toFixed(1)}" text-anchor="${chosen.anchor}" font-size="11" font-weight="500" fill="#18181b">${escHtml(p.label)}</text>`
      );
    });

    el.innerHTML = makeSvg(W, H, parts.join(""));
    bindSvgTooltips(el);
  }

  /* ---------------- 图 5：错误归因堆叠条形图 ---------------- */
  function renderErrorsChart() {
    const models = rankedModels();
    const W = 1120;
    const rowH = 42;
    const pad = { top: 46, right: 88, bottom: 18, left: 220 };
    const H = pad.top + pad.bottom + Math.max(models.length, 1) * rowH;
    const plotW = W - pad.left - pad.right;
    const totals = models.map((m) =>
      ERROR_ITEMS.reduce((acc, it) => acc + ((m.error_counts && m.error_counts[it.key]) || 0), 0)
    );
    const maxErr = Math.max(1, ...totals);
    const parts = [];

    let lx = pad.left;
    ERROR_ITEMS.forEach((it) => {
      const w = estimateTextWidth(it.label, 12) + 38;
      parts.push(
        `<rect x="${lx}" y="14" width="10" height="10" rx="2" fill="${it.color}"/>`,
        `<text x="${lx + 14}" y="23" font-size="12" fill="#3f3f46">${it.label}</text>`
      );
      lx += w;
    });

    for (let v = 0; v <= 100; v += 25) {
      const x = pad.left + (v / 100) * plotW;
      parts.push(`<line x1="${x.toFixed(1)}" y1="${pad.top - 4}" x2="${x.toFixed(1)}" y2="${H - pad.bottom}" stroke="#eef0f3" stroke-dasharray="3,3"/>`);
    }

    models.forEach((m, mi) => {
      const y = pad.top + mi * rowH + 8;
      const barH = 22;
      if (mi % 2 === 1) {
        parts.push(`<rect x="14" y="${y - 6}" width="${W - 28}" height="${rowH - 4}" rx="4" fill="#fafafa"/>`);
      }
      parts.push(
        `<text x="${pad.left - 14}" y="${y + 15}" text-anchor="end" font-size="12.5" font-weight="500" fill="#18181b">${escHtml(shortModelLabel(m.label))}</text>`,
        `<rect x="${pad.left}" y="${y}" width="${plotW}" height="${barH}" rx="3" fill="#f4f4f5"/>`
      );
      let cx = pad.left;
      const tot = totals[mi];
      ERROR_ITEMS.forEach((it) => {
        const cnt = (m.error_counts && m.error_counts[it.key]) || 0;
        if (!cnt) return;
        const w = (cnt / maxErr) * plotW;
        const tip = `<b>${escHtml(m.label)}</b><br/>${it.label}：${cnt} 题`;
        parts.push(`<rect x="${cx.toFixed(1)}" y="${y}" width="${w.toFixed(1)}" height="${barH}" fill="${it.color}" data-tip="${escHtml(tip)}"/>`);
        if (w >= 22) {
          parts.push(`<text x="${(cx + w / 2).toFixed(1)}" y="${y + 15}" text-anchor="middle" font-size="11" font-weight="600" fill="#ffffff">${cnt}</text>`);
        }
        cx += w;
      });
      parts.push(`<text x="${(cx + 8).toFixed(1)}" y="${y + 15}" font-size="12" fill="#52525b">${tot} 题未满分</text>`);
    });

    const el = $("chartErrors");
    el.innerHTML = makeSvg(W, H, parts.join(""));
    bindSvgTooltips(el);
  }

  /* ---------------- 逐题热力矩阵 ---------------- */
  function syncFilterOptions() {
    const d = state.data;
    const selCat = $("filterCategory");
    const selDiff = $("filterDifficulty");
    const curCat = selCat.value;
    const curDiff = selDiff.value;

    selCat.innerHTML =
      '<option value="all">全部类别</option>' +
      (d.categories || []).map((c) => `<option value="${escHtml(c)}">${escHtml(catName(c))}</option>`).join("");
    selDiff.innerHTML =
      '<option value="all">全部难度</option>' +
      (d.difficulties || []).map((df) => `<option value="${escHtml(df)}">${escHtml(diffName(df))}</option>`).join("");

    if ([...selCat.options].some((o) => o.value === curCat)) selCat.value = curCat;
    if ([...selDiff.options].some((o) => o.value === curDiff)) selDiff.value = curDiff;
  }

  function renderMatrix() {
    const d = state.data;
    const models = d.models;
    const catVal = $("filterCategory").value;
    const diffVal = $("filterDifficulty").value;
    const onlyDiv = $("filterDivergent").checked;

    const headCols = [
      '<th class="col-left">题目信息</th>',
      '<th>类别</th>',
      '<th>难度</th>',
      ...models.map(
        (m, i) =>
          `<th><span class="model-cell"><i class="model-dot" style="background:${modelColor(i)}"></i>${escHtml(shortModelLabel(m.label))}</span></th>`
      ),
    ];
    $("matrixHead").innerHTML = `<tr>${headCols.join("")}</tr>`;

    const rows = d.questions.filter((q) => {
      if (catVal !== "all" && q.category !== catVal) return false;
      if (diffVal !== "all" && q.difficulty !== diffVal) return false;
      if (onlyDiv) {
        const statuses = new Set(models.map((m) => (d.matrix[q.id]?.[m.id]?.status) || "pending"));
        if (statuses.size <= 1) return false;
      }
      return true;
    });

    $("matrixCount").textContent = `显示 ${rows.length} / ${d.questions.length} 题`;

    if (!rows.length) {
      $("matrixBody").innerHTML = `<tr><td colspan="${models.length + 3}" class="cell-center" style="padding:32px;color:#71717a;">当前筛选条件下没有匹配的题目</td></tr>`;
      return;
    }

    $("matrixBody").innerHTML = rows
      .map((q) => {
        const cells = models
          .map((m) => {
            const c = d.matrix[q.id]?.[m.id] || { status: "pending" };
            const st = c.status || "pending";
            const lat = typeof c.latency_s === "number" ? `<small>${c.latency_s.toFixed(1)} 秒</small>` : "";
            return `<td class="cell-center"><span class="status-pill pill-${st}">${STATUS_LABEL[st] || st}${lat}</span></td>`;
          })
          .join("");
        return `<tr data-qid="${escHtml(q.id)}">
          <td>
            <div class="q-title-cell">
              <span class="q-title-main">${escHtml(q.id)}　${escHtml(q.title)}</span>
              <span class="q-meta-sub">入口函数：${escHtml(q.entry_point)}</span>
            </div>
          </td>
          <td class="cell-center">${escHtml(catName(q.category))}</td>
          <td class="cell-center">${escHtml(diffName(q.difficulty))}</td>
          ${cells}
        </tr>`;
      })
      .join("");

    $("matrixBody").querySelectorAll("tr[data-qid]").forEach((tr) => {
      tr.addEventListener("click", () => openQuestionDrawer(tr.getAttribute("data-qid")));
    });
  }

  /* ---------------- 单题详情渲染（抽屉与代码审阅页共用） ---------------- */
  function buildQuestionDetailDom(container, detail) {
    const tabs = [
      { id: "_prompt", label: "题目规约" },
      { id: "_ref", label: "参考答案" },
      ...detail.outputs.map((o) => {
        const st = o.result?.status || "pending";
        const mark = st === "pass" ? "✓" : st === "partial" ? "△" : st === "fail" ? "×" : "·";
        return { id: o.model_id, label: `${mark} ${shortModelLabel(o.model_label)}` };
      }),
    ];

    const saved = state.reviewTabCache[detail.id];
    let activeTab = tabs.some((t) => t.id === saved) ? saved : tabs[0].id;

    function paint() {
      state.reviewTabCache[detail.id] = activeTab;
      let panelHtml = "";

      if (activeTab === "_prompt") {
        panelHtml = `<div class="prompt-box">${escHtml(detail.prompt)}</div>`;
        if (detail.buggy_code && detail.buggy_code.trim()) {
          panelHtml += `<h4 style="margin:16px 0 8px;font-size:13.5px;">附带待修复代码</h4><pre class="code-box">${escHtml(detail.buggy_code)}</pre>`;
        }
      } else if (activeTab === "_ref") {
        panelHtml = `<pre class="code-box">${escHtml(detail.reference_solution)}</pre>`;
      } else {
        const item = detail.outputs.find((o) => o.model_id === activeTab);
        const r = item?.result || {};
        const badge = (ok, label) => {
          const cls = ok === true ? "ok" : ok === false ? "no" : "";
          const txt = ok === true ? "通过" : ok === false ? "未通过" : "待测";
          return `<span class="check-badge ${cls}">${label}：${txt}</span>`;
        };
        const latBadge =
          typeof r.latency_s === "number"
            ? `<span class="check-badge">响应耗时：${r.latency_s.toFixed(2)} 秒</span>`
            : "";
        const perfBadge =
          typeof r.perf_time_s === "number"
            ? `<span class="check-badge">压测运行：${r.perf_time_s.toFixed(3)} 秒</span>`
            : "";

        panelHtml += `<div class="check-strip">
          ${badge(r.syntax_ok, "语法")}
          ${badge(r.basic_ok, "基础用例")}
          ${badge(r.edge_ok, "边界用例")}
          ${badge(r.perf_ok, "性能红线")}
          ${latBadge}
          ${perfBadge}
        </div>`;

        if (r.error_detail && r.status !== "pass") {
          panelHtml += `<div class="err-banner">${escHtml(r.error_detail)}</div>`;
        }

        const code = item?.code && item.code.trim()
          ? item.code
          : "# 该模型尚未生成本题代码。运行评测脚本后刷新即可查看。";
        panelHtml += `<pre class="code-box">${escHtml(code)}</pre>`;

        if (item?.reasoning && item.reasoning.trim()) {
          panelHtml += `<details class="reasoning-details">
            <summary>查看模型内部推理草稿（共 ${item.reasoning.length} 字）</summary>
            <pre class="code-box" style="margin-top:10px;max-height:260px;">${escHtml(item.reasoning)}</pre>
          </details>`;
        }
      }

      container.innerHTML = `
        <div class="detail-header-meta">
          <span class="meta-tag">${escHtml(detail.id)}</span>
          <span class="meta-tag">${escHtml(catName(detail.category))}</span>
          <span class="meta-tag">难度：${escHtml(diffName(detail.difficulty))}</span>
          <span>入口函数：${escHtml(detail.entry_point)}</span>
        </div>
        <div class="sub-tabs">
          ${tabs
            .map(
              (t) =>
                `<button class="sub-tab ${t.id === activeTab ? "is-active" : ""}" data-stab="${escHtml(t.id)}">${escHtml(t.label)}</button>`
            )
            .join("")}
        </div>
        <div>${panelHtml}</div>
      `;

      container.querySelectorAll("[data-stab]").forEach((btn) => {
        btn.addEventListener("click", () => {
          activeTab = btn.getAttribute("data-stab");
          paint();
        });
      });
    }

    paint();
  }

  async function fetchQuestionDetail(qid) {
    const mode = state.data.is_demo ? "demo" : "real";
    if (IS_STATIC) {
      if (!state.staticQuestionsCache[mode]) {
        const file = mode === "demo" ? "./data/questions_demo.json" : "./data/questions_real.json";
        const resp = await fetch(file, { cache: "no-store" });
        if (!resp.ok) throw new Error("读取静态题库详情失败");
        state.staticQuestionsCache[mode] = await resp.json();
      }
      const detail = state.staticQuestionsCache[mode][qid];
      if (!detail) throw new Error("未找到该题目");
      return detail;
    }
    const resp = await fetch(`/api/question/${encodeURIComponent(qid)}?mode=${encodeURIComponent(mode)}`);
    if (!resp.ok) throw new Error("获取题目详情失败");
    return await resp.json();
  }

  async function openQuestionDrawer(qid) {
    $("drawerQid").textContent = qid;
    $("drawerTitle").textContent = "加载中…";
    $("drawerBody").innerHTML = '<div class="empty-hint">正在读取题目详情与模型代码…</div>';
    $("drawerBackdrop").classList.remove("is-hidden");
    $("detailDrawer").classList.remove("is-hidden");
    try {
      const detail = await fetchQuestionDetail(qid);
      $("drawerQid").textContent = `${detail.id}　${catName(detail.category)}　${diffName(detail.difficulty)}`;
      $("drawerTitle").textContent = detail.title;
      buildQuestionDetailDom($("drawerBody"), detail);
    } catch (err) {
      $("drawerBody").innerHTML = `<div class="err-banner">${escHtml(err.message)}</div>`;
    }
  }

  function closeDrawer() {
    $("drawerBackdrop").classList.add("is-hidden");
    $("detailDrawer").classList.add("is-hidden");
  }

  /* ---------------- 视图四：代码审阅列表 ---------------- */
  function renderReviewList() {
    const d = state.data;
    const kw = ($("reviewSearch").value || "").trim().toLowerCase();
    const list = d.questions.filter(
      (q) => !kw || q.id.toLowerCase().includes(kw) || q.title.toLowerCase().includes(kw)
    );

    if (!state.selectedReviewQid && list.length) {
      state.selectedReviewQid = list[0].id;
    }

    $("reviewList").innerHTML = list
      .map(
        (q) => `<li class="question-item ${q.id === state.selectedReviewQid ? "is-active" : ""}" data-rqid="${escHtml(q.id)}">
          <span class="q-item-top">${escHtml(q.id)}　${escHtml(q.title)}</span>
          <span class="q-item-sub">${escHtml(catName(q.category))} · ${escHtml(diffName(q.difficulty))}</span>
        </li>`
      )
      .join("");

    $("reviewList").querySelectorAll("li[data-rqid]").forEach((li) => {
      li.addEventListener("click", () => {
        state.selectedReviewQid = li.getAttribute("data-rqid");
        renderReviewList();
        loadReviewDetail(state.selectedReviewQid);
      });
    });

    if (state.activeView === "review" && state.selectedReviewQid) {
      loadReviewDetail(state.selectedReviewQid);
    }
  }

  async function loadReviewDetail(qid) {
    const main = $("reviewMain");
    main.innerHTML = '<div class="empty-hint">正在读取题目详情与模型代码…</div>';
    try {
      const detail = await fetchQuestionDetail(qid);
      main.innerHTML = `<h2 class="block-title" style="margin-bottom:12px;">${escHtml(detail.id)}　${escHtml(detail.title)}</h2><div id="reviewInner"></div>`;
      buildQuestionDetailDom($("reviewInner"), detail);
    } catch (err) {
      main.innerHTML = `<div class="err-banner">${escHtml(err.message)}</div>`;
    }
  }

  /* ---------------- 视图五：论文题目 ---------------- */
  async function ensureAllQuestionDetails() {
    const mode = state.data.is_demo ? "demo" : "real";
    if (state.problemDetailsCache[mode]) return state.problemDetailsCache[mode];
    if (IS_STATIC) {
      const file = mode === "demo" ? "./data/questions_demo.json" : "./data/questions_real.json";
      const resp = await fetch(file, { cache: "no-store" });
      if (!resp.ok) throw new Error("读取静态题库详情失败");
      const map = await resp.json();
      state.staticQuestionsCache[mode] = map;
      state.problemDetailsCache[mode] = map;
      return map;
    }
    const qids = state.data.questions.map((q) => q.id);
    const fetched = await Promise.all(
      qids.map(async (qid) => {
        const resp = await fetch(`/api/question/${encodeURIComponent(qid)}?mode=${encodeURIComponent(mode)}`);
        if (!resp.ok) throw new Error("获取题目详情失败");
        return await resp.json();
      })
    );
    const map = {};
    fetched.forEach((detail) => {
      map[detail.id] = detail;
    });
    state.problemDetailsCache[mode] = map;
    state.staticQuestionsCache[mode] = map;
    return map;
  }

  function syncProblemFilterOptions() {
    const d = state.data;
    const selCat = $("problemCategory");
    const selDiff = $("problemDifficulty");
    if (!selCat || !selDiff) return;
    const curCat = selCat.value;
    const curDiff = selDiff.value;
    selCat.innerHTML =
      '<option value="all">全部类别</option>' +
      (d.categories || []).map((c) => `<option value="${escHtml(c)}">${escHtml(catName(c))}</option>`).join("");
    selDiff.innerHTML =
      '<option value="all">全部难度</option>' +
      (d.difficulties || []).map((df) => `<option value="${escHtml(df)}">${escHtml(diffName(df))}</option>`).join("");
    if ([...selCat.options].some((o) => o.value === curCat)) selCat.value = curCat;
    if ([...selDiff.options].some((o) => o.value === curDiff)) selDiff.value = curDiff;
  }

  function problemToCopyText(detail) {
    const title = detail.title ? `《${detail.title}》` : "";
    let text = `【${detail.id}】${title}\n\n${detail.prompt || ""}`.trim();
    if (detail.buggy_code && detail.buggy_code.trim()) {
      text += `\n\n附带待修复代码（buggy_code）：\n${detail.buggy_code}`;
    }
    return text;
  }

  function paintProblemList(details) {
    const d = state.data;
    const listEl = $("problemList");
    const kw = ($("problemSearch").value || "").trim().toLowerCase();
    const catVal = $("problemCategory").value;
    const diffVal = $("problemDifficulty").value;
    const rows = d.questions.filter((q) => {
      if (catVal !== "all" && q.category !== catVal) return false;
      if (diffVal !== "all" && q.difficulty !== diffVal) return false;
      if (kw) {
        const hay = `${q.id} ${q.title} ${q.entry_point || ""}`.toLowerCase();
        if (!hay.includes(kw)) return false;
      }
      return true;
    });
    $("problemCount").textContent = `显示 ${rows.length} / ${d.questions.length} 题`;
    if (!rows.length) {
      listEl.innerHTML = '<div class="empty-hint">当前筛选条件下没有匹配的题目</div>';
      return;
    }
    const cats = d.categories && d.categories.length ? d.categories : [...new Set(rows.map((q) => q.category))];
    const parts = [];
    cats.forEach((cat) => {
      const catRows = rows.filter((q) => q.category === cat);
      if (!catRows.length) return;
      parts.push(`<div class="problem-group-head"><h3>${escHtml(catName(cat))}</h3><span>${catRows.length} 题</span></div>`);
      catRows.forEach((q) => {
        const detail = details[q.id] || { prompt: "", buggy_code: "" };
        const buggy = detail.buggy_code && detail.buggy_code.trim();
        parts.push(`<details class="problem-card" open data-problem-qid="${escHtml(q.id)}">
          <summary class="problem-summary">
            <span class="problem-id">${escHtml(q.id)}</span>
            <span class="problem-title">${escHtml(q.title)}</span>
            <span class="meta-tag">${escHtml(diffName(q.difficulty))}</span>
            <span class="problem-entry">入口函数：<code>${escHtml(q.entry_point)}</code></span>
          </summary>
          <div class="problem-body">
            <pre class="problem-prompt">${escHtml(detail.prompt || "")}</pre>
            ${buggy ? `<h4 class="problem-subtitle">附带待修复代码（buggy_code）</h4><pre class="code-box problem-buggy">${escHtml(detail.buggy_code)}</pre>` : ""}
            <div class="problem-card-actions">
              <button class="mini-btn" type="button" data-copy-problem="${escHtml(q.id)}">复制本题题面</button>
            </div>
          </div>
        </details>`);
      });
    });
    listEl.innerHTML = parts.join("");
    listEl.querySelectorAll("[data-copy-problem]").forEach((btn) => {
      btn.addEventListener("click", (evt) => {
        evt.preventDefault();
        evt.stopPropagation();
        const qid = btn.getAttribute("data-copy-problem");
        const detail = details[qid];
        if (!detail) return;
        copyText(problemToCopyText(detail), `已复制 ${qid} 题面`);
      });
    });
  }

  function refreshProblemList() {
    if (!state.data) return;
    const mode = state.data.is_demo ? "demo" : "real";
    const details = state.problemDetailsCache[mode];
    if (details) paintProblemList(details);
  }

  async function renderProblemsSection() {
    if (!state.data) return;
    const listEl = $("problemList");
    if (!listEl) return;
    syncProblemFilterOptions();
    listEl.innerHTML = '<div class="empty-hint">正在读取题目详情…</div>';
    try {
      const details = await ensureAllQuestionDetails();
      if (!state.data) return;
      paintProblemList(details);
    } catch (err) {
      listEl.innerHTML = `<div class="err-banner">${escHtml(err.message)}</div>`;
    }
  }

  /* ---------------- 论文表格复制与高清图导出 ---------------- */
  function copyText(text, successMsg) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(() => showToast(successMsg)).catch(() => fallbackCopy(text, successMsg));
    } else {
      fallbackCopy(text, successMsg);
    }
  }

  function fallbackCopy(text, successMsg) {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    try {
      document.execCommand("copy");
      showToast(successMsg);
    } finally {
      document.body.removeChild(ta);
    }
  }

  function exportTableMarkdown() {
    const models = rankedModels();
    const header = "| 排名 | 受测模型 | 完成题数 | 综合通过率 | 基础通过率 | 边界通过率 | 性能达标率 | 语法正确率 | 平均单题用时（秒） | 总用时 |";
    const sep = "| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |";
    const rows = models.map((m, i) => {
      const avg = typeof m.avg_time_per_q_s === "number" ? m.avg_time_per_q_s.toFixed(2) : "-";
      return `| ${i + 1} | ${m.label} | ${m.completed}/${m.total} | ${m.pass_rate.toFixed(1)}% | ${m.basic_rate.toFixed(1)}% | ${m.edge_rate.toFixed(1)}% | ${m.perf_rate.toFixed(1)}% | ${m.syntax_rate.toFixed(1)}% | ${avg} | ${m.total_time_label || "-"} |`;
    });
    copyText([header, sep, ...rows].join("\n"), "已复制三线表纯文本，可直接粘贴至论文草稿");
  }

  function exportTableLatex() {
    const models = rankedModels();
    const lines = [
      "\\begin{table}[htbp]",
      "\\centering",
      "\\caption{主流大语言模型编程能力多维评测综合对比}",
      "\\begin{tabular}{clcccccccc}",
      "\\toprule",
      "排名 & 受测模型 & 完成题数 & 综合通过率 & 基础通过率 & 边界通过率 & 性能达标率 & 语法正确率 & 平均单题用时(秒) & 总用时 \\\\",
      "\\midrule",
      ...models.map((m, i) => {
        const avg = typeof m.avg_time_per_q_s === "number" ? m.avg_time_per_q_s.toFixed(2) : "--";
        return `${i + 1} & ${m.label} & ${m.completed}/${m.total} & ${m.pass_rate.toFixed(1)}\\% & ${m.basic_rate.toFixed(1)}\\% & ${m.edge_rate.toFixed(1)}\\% & ${m.perf_rate.toFixed(1)}\\% & ${m.syntax_rate.toFixed(1)}\\% & ${avg} & ${m.total_time_label || "--"} \\\\`;
      }),
      "\\bottomrule",
      "\\end{tabular}",
      "\\end{table}",
    ];
    copyText(lines.join("\n"), "已复制论文三线表排版源码");
  }

  function exportChartSvg(containerId, filename) {
    const svg = $(containerId)?.querySelector("svg");
    if (!svg) return;
    const source = new XMLSerializer().serializeToString(svg);
    const blob = new Blob([source], { type: "image/svg+xml;charset=utf-8" });
    triggerDownload(blob, `${filename}.svg`);
    showToast(`已导出无损矢量图：${filename}`);
  }

  function exportChartPng(containerId, filename) {
    const svg = $(containerId)?.querySelector("svg");
    if (!svg) return;
    const w = Number(svg.getAttribute("width")) || 600;
    const h = Number(svg.getAttribute("height")) || 320;
    const scale = 3; // 3 倍高清晰度，满足论文印刷要求
    const source = new XMLSerializer().serializeToString(svg);
    const url = URL.createObjectURL(new Blob([source], { type: "image/svg+xml;charset=utf-8" }));
    const img = new Image();
    img.onload = () => {
      const canvas = document.createElement("canvas");
      canvas.width = w * scale;
      canvas.height = h * scale;
      const ctx = canvas.getContext("2d");
      ctx.fillStyle = "#ffffff";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.scale(scale, scale);
      ctx.drawImage(img, 0, 0, w, h);
      URL.revokeObjectURL(url);
      canvas.toBlob((blob) => {
        if (blob) {
          triggerDownload(blob, `${filename}.png`);
          showToast(`已导出 3 倍高清图片：${filename}`);
        }
      }, "image/png");
    };
    img.src = url;
  }

  function triggerDownload(blob, filename) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(() => URL.revokeObjectURL(a.href), 1500);
  }

  /* ---------------- 全局渲染与事件绑定 ---------------- */
  function switchView(viewName) {
    state.activeView = viewName;
    document.querySelectorAll(".nav-tab").forEach((btn) => {
      btn.classList.toggle("is-active", btn.getAttribute("data-view") === viewName);
    });
    document.querySelectorAll(".view-section").forEach((sec) => {
      sec.classList.toggle("is-active", sec.id === `view-${viewName}`);
    });
    if (viewName === "problems") {
      renderProblemsSection();
    } else if (viewName === "review" && state.selectedReviewQid) {
      loadReviewDetail(state.selectedReviewQid);
    }
  }

  function renderAll() {
    if (!state.data) return;
    renderHeaderAndKpi();
    renderSummaryTable();
    renderCategoryChart();
    renderRadarChart();
    renderDifficultyChart();
    renderScatterChart();
    renderErrorsChart();
    syncFilterOptions();
    renderMatrix();
    renderReviewList();
    renderStyleTable();
    renderSpeedChart();
    if (state.activeView === "problems") {
      renderProblemsSection();
    }
  }

  function initEvents() {
    document.querySelectorAll(".nav-tab").forEach((btn) => {
      btn.addEventListener("click", () => switchView(btn.getAttribute("data-view")));
    });

    $("brandHome").addEventListener("click", () => switchView("overview"));
    $("btnModeReal").addEventListener("click", () => loadSummary("real"));
    $("btnModeDemo").addEventListener("click", () => loadSummary("demo"));
    $("btnSwitchRealFromBanner").addEventListener("click", () =>
      loadSummary(state.data?.is_demo ? "real" : "demo")
    );
    if (IS_STATIC) {
      $("btnRescore").classList.add("is-hidden");
    } else {
      $("btnRescore").addEventListener("click", triggerRescore);
    }
    $("btnPrint").addEventListener("click", () => window.print());

    $("btnCopyTableMd").addEventListener("click", exportTableMarkdown);
    $("btnCopyTableTex").addEventListener("click", exportTableLatex);

    document.querySelectorAll("[data-export-png]").forEach((btn) => {
      btn.addEventListener("click", () =>
        exportChartPng(btn.getAttribute("data-export-png"), btn.getAttribute("data-filename"))
      );
    });
    document.querySelectorAll("[data-export-svg]").forEach((btn) => {
      btn.addEventListener("click", () =>
        exportChartSvg(btn.getAttribute("data-export-svg"), btn.getAttribute("data-filename"))
      );
    });

    $("filterCategory").addEventListener("change", renderMatrix);
    $("filterDifficulty").addEventListener("change", renderMatrix);
    $("filterDivergent").addEventListener("change", renderMatrix);
    $("reviewSearch").addEventListener("input", renderReviewList);

    $("problemSearch").addEventListener("input", refreshProblemList);
    $("problemCategory").addEventListener("change", refreshProblemList);
    $("problemDifficulty").addEventListener("change", refreshProblemList);
    $("btnExpandProblems").addEventListener("click", () => {
      $("problemList").querySelectorAll("details.problem-card").forEach((el) => {
        el.open = true;
      });
    });
    $("btnCollapseProblems").addEventListener("click", () => {
      $("problemList").querySelectorAll("details.problem-card").forEach((el) => {
        el.open = false;
      });
    });
    $("btnCopyAllProblems").addEventListener("click", () => {
      const mode = state.data?.is_demo ? "demo" : "real";
      const details = state.problemDetailsCache[mode] || {};
      const cards = [...$("problemList").querySelectorAll("details[data-problem-qid]")];
      if (!cards.length) {
        showToast("当前没有可复制的题面");
        return;
      }
      const text = cards
        .map((card) => {
          const detail = details[card.getAttribute("data-problem-qid")];
          return detail ? problemToCopyText(detail) : "";
        })
        .filter(Boolean)
        .join("\n\n" + "-".repeat(60) + "\n\n");
      copyText(text, `已复制 ${cards.length} 道题面（当前筛选结果）`);
    });

    $("btnCloseDrawer").addEventListener("click", closeDrawer);
    $("drawerBackdrop").addEventListener("click", closeDrawer);
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") closeDrawer();
    });
  }

  initEvents();
  loadSummary("auto");
})();
