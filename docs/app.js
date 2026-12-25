/* ============================================================
   主流大语言模型编程能力多维自动化评测 —— 11 模型交互式展示前端
   ============================================================ */

(function () {
  "use strict";

  // 11 款模型高区分度学术配色（互不重复）
  const MODEL_COLORS = {
    gpt_6_3_astra_max: "#1d4ed8",
    gemini_helium_xhigh: "#0d9488",
    gemini_4_neon_xhigh: "#0284c7",
    kimi_k3_2_flash: "#d97706",
    minimax_m4_max: "#7c3aed",
    kimi_k3_1_pro: "#b45309",
    hunyuan_4: "#9333ea",
    deepseek_v4_1_flash_1214_max: "#059669",
    hy4_1_flash: "#e11d48",
    glm_5_4: "#be123c",
    step_5_max: "#475569",
  };
  const FALLBACK_PALETTE = [
    "#1d4ed8", "#0d9488", "#0284c7", "#d97706", "#7c3aed",
    "#b45309", "#9333ea", "#059669", "#e11d48", "#be123c", "#475569",
  ];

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
    api: "接口调用",
    cli: "命令行工具",
  };

  const ERROR_ITEMS = [
    { key: "perf_failed", label: "性能超时", color: "#2563eb", pillClass: "mc-perf", shortLabel: "性能超时" },
    { key: "edge_failed", label: "边界失败", color: "#ea580c", pillClass: "mc-edge", shortLabel: "边界失败" },
    { key: "runtime_error", label: "运行异常", color: "#9333ea", pillClass: "mc-runtime", shortLabel: "运行异常" },
    { key: "assertion_failed", label: "基础断言失败", color: "#dc2626", pillClass: "mc-assert", shortLabel: "断言失败" },
    { key: "timeout", label: "强制超时", color: "#4f46e5", pillClass: "mc-perf", shortLabel: "执行超时" },
    { key: "syntax_error", label: "语法错误", color: "#475569", pillClass: "mc-assert", shortLabel: "语法错误" },
    { key: "api_error", label: "调用失败", color: "#94a3b8", pillClass: "mc-pending", shortLabel: "调用失败" },
  ];
  const ERROR_MAP = Object.fromEntries(ERROR_ITEMS.map((e) => [e.key, e]));

  const IS_STATIC = document.documentElement.dataset.static === "true";

  const state = {
    data: null,
    mode: "auto",
    activeView: "overview",
    // 主排行榜交互状态
    sortBy: "pass_rate",       // pass_rate | composite | total_time_s | median_perf_time_s
    filterBy: "all",           // all | api | cli | new
    viewDensity: "compact",    // compact | full
    expandedFails: new Set(),  // 已展开错题明细的 model_id
    // 逐题热力图交互状态
    matrixScope: "divergent",  // divergent | all
    matrixCat: "all",
    // 代码审阅与缓存
    selectedReviewQid: null,
    reviewTabCache: {},
    staticQuestionsCache: { real: null, demo: null },
    problemDetailsCache: { real: null, demo: null },
  };

  const $ = (id) => document.getElementById(id);

  function catName(c) { return CAT_LABEL[c] || c; }
  function diffName(d) { return DIFF_LABEL[d] || d; }

  function colorForModel(m) {
    if (MODEL_COLORS[m.id]) return MODEL_COLORS[m.id];
    const idx = (state.data?.models || []).findIndex((x) => x.id === m.id);
    return FALLBACK_PALETTE[(idx < 0 ? 0 : idx) % FALLBACK_PALETTE.length];
  }

  function shortModelLabel(label) {
    return String(label || "").replace(/（.*?）/g, "").trim();
  }

  function twoLineModelName(label) {
    const s = shortModelLabel(label);
    const map = {
      "GPT-6.3 Astra": "GPT-6.3<br/>Astra",
      "gemini helium": "gemini<br/>helium",
      "Gemini 4 Neon": "Gemini 4<br/>Neon",
      "kimi-K3.2 flash": "kimi-K3.2<br/>flash",
      "MiniMax-M4": "MiniMax<br/>M4",
      "Kimi K3.1 Pro": "Kimi K3.1<br/>Pro",
      "Hunyuan 4": "Hunyuan<br/>4",
      "DeepSeek-V4.1-Flash": "DeepSeek<br/>V4.1-Flash",
      "hy4.1 flash": "hy4.1<br/>flash",
      "GLM-5.4": "GLM-5.4",
      "Step-5": "Step-5",
    };
    return map[s] || escHtml(s);
  }

  function escHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function baseRankedModels() {
    const models = [...(state.data?.models || [])];
    return models.sort(
      (a, b) =>
        (b.pass_rate - a.pass_rate) ||
        ((b.composite ?? 0) - (a.composite ?? 0)) ||
        ((a.total_time_s ?? 9e9) - (b.total_time_s ?? 9e9)) ||
        a.id.localeCompare(b.id)
    );
  }

  function computeRanks(models, key, ascending) {
    const vals = models.map((m) => m[key]);
    return models.map((m, idx) => {
      const v = vals[idx];
      if (typeof v !== "number") return { rank: idx + 1, tied: false };
      const better = vals.filter((x) => typeof x === "number" && (ascending ? x < v - 1e-9 : x > v + 1e-9)).length;
      const same = vals.filter((x) => typeof x === "number" && Math.abs(x - v) < 1e-9).length;
      return { rank: better + 1, tied: same > 1 };
    });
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
    tip.style.left = `${Math.max(8, x)}px`;
    tip.style.top = `${Math.max(8, y)}px`;
  }

  function hideTooltip() { $("chartTooltip").classList.add("is-hidden"); }

  /* ---------------- 数据拉取 ---------------- */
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
              if (realData.has_real_results) data = realData;
            }
          } catch (_) {}
          if (!data) targetMode = "demo";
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
      state.data = await resp.json();
      state.mode = "real";
      renderAll();
      showToast("已完成本地自动化判分");
    } catch (err) {
      showToast("评测过程出错：" + err.message);
    } finally {
      btn.disabled = false;
      btn.textContent = "重新评测";
    }
  }

  /* ---------------- 顶部总览卡片 ---------------- */
  function renderHeaderAndKpi() {
    const d = state.data;
    const isDemo = Boolean(d.is_demo);
    $("btnModeReal").classList.toggle("is-active", !isDemo);
    $("btnModeDemo").classList.toggle("is-active", isDemo);

    const banner = $("demoBanner");
    if (isDemo) {
      banner.classList.remove("is-hidden");
      $("demoBannerText").textContent = "当前处于「演示样例」预览视图；站点已收录 11 款模型真实评测数据，可随时切回「真实数据」。";
      $("btnSwitchRealFromBanner").textContent = "切换真实数据";
      $("expansionBanner").classList.add("is-hidden");
    } else {
      banner.classList.add("is-hidden");
      $("expansionBanner").classList.remove("is-hidden");
    }

    const models = baseRankedModels();
    const k = models.length;
    const apiCnt = models.filter((m) => m.mode === "api").length;
    const cliCnt = models.filter((m) => m.mode === "cli").length;
    const nq = d.total_questions || 40;
    const totalResp = k * nq;

    const totalPassed = models.reduce((s, m) => s + (m.passed || 0), 0);
    const totalFunc = models.reduce((s, m) => s + (m.functional_passed ?? m.passed ?? 0), 0);
    const passPct = totalResp ? (totalPassed / totalResp * 100) : 0;
    const funcPct = totalResp ? (totalFunc / totalResp * 100) : 0;

    $("heroSubtitle").textContent =
      `基于统一中文题面与独立临时目录子进程隔离判分（进程级隔离），覆盖 ${k} 款主流模型（${apiCnt} 款接口调用 + ${cliCnt} 款命令行工具调用）、${nq} 道高难原创题与 ${totalResp} 份真实作答。`;
    $("heroMeta").textContent = isDemo ? "数据口径：演示样例" : `数据更新时间：${d.generated_at}`;

    $("kpiModels").textContent = `${k} 款 / ${totalResp} 份`;
    $("kpiModelsNote").textContent = `${apiCnt} 接口调用 + ${cliCnt} 命令行工具（各 ${nq} 题）`;

    $("kpiOverallPass").textContent = `${passPct.toFixed(2)}%`;
    $("kpiOverallPassNote").textContent = `完整通过 ${totalPassed} / ${totalResp} 份（四阶段全过）`;

    $("kpiFuncPass").textContent = `${funcPct.toFixed(2)}%`;
    $("kpiFuncPassNote").textContent = `功能通过 ${totalFunc} / ${totalResp} 份（基础与边界全过）`;

    const maxPass = Math.max(...models.map((m) => m.passed || 0));
    const leaders = models.filter((m) => (m.passed || 0) === maxPass);
    $("kpiLeader").textContent = leaders.map((m) => shortModelLabel(m.label)).join(" / ");
    $("kpiLeaderNote").textContent = leaders.length > 1
      ? `并列第 1（${maxPass}/${nq} 满分全通）`
      : `独占第 1（${maxPass}/${nq}）`;

    const st = d.stats_overview;
    const divCnt = st?.divergent_questions_count ?? d.questions.filter((q) => {
      const sts = new Set(models.map((m) => d.matrix[q.id]?.[m.id]?.status || "pending"));
      return sts.size > 1;
    }).length;
    const allPassCnt = nq - divCnt;
    $("kpiDivergent").textContent = `${divCnt} / ${nq} 题`;
    $("kpiDivergentNote").textContent = `其余 ${allPassCnt} 题全部模型满分通过`;

    if (st?.cochran_q) {
      const cq = st.cochran_q;
      const mc = st.mcnemar;
      $("kpiStatsConclusion").textContent = `Q = ${cq.Q.toFixed(2)}（p = ${cq.p_perm_mc.toFixed(4)}）`;
      $("kpiStatsNote").textContent = `${mc.total_pairs} 对配对比较经霍尔姆校正后 ${mc.significant_holm_count} 对显著`;
      $("statCardCochranTitle").textContent = cq["significant_0.05"] ? "11 模型总体存在显著差异" : "11 模型呈边缘趋势、未达总体显著";
      $("statCardCochranDesc").textContent =
        `以 ${nq} 道题为配对区组、${k} 款模型为比较组别，配对检验统计量 Q = ${cq.Q.toFixed(4)}（自由度 ${cq.df}），卡方近似概率 p = ${cq.p_chi2_approx.toFixed(4)}，50 万次题内置换概率 p = ${cq.p_perm_mc.toFixed(4)}，在 0.05 显著性水平下未检出总体显著差异。`;
      $("statCardMcnemarTitle").textContent = `${mc.total_pairs} 对配对比较均无统计显著差异`;
      $("statCardMcnemarDesc").textContent =
        `全部 ${mc.total_pairs} 对两两精确配对检验中，最小原始概率为 ${mc.min_p_exact.toFixed(4)}（${mc.min_p_pair}），经霍尔姆多重检验校正后仅 ${mc.significant_holm_count} 对低于 0.05，宜结合梯队与多维强项解读。`;
      $("statCardCeilingTitle").textContent = `${allPassCnt} 题全员通过 · ${divCnt} 题拉开差距`;
      $("statCardCeilingDesc").textContent =
        `${nq} 道题中有 ${allPassCnt} 题被全部 ${k} 款模型通过，仅 ${divCnt} 题存在结果分歧；困难题均值 ${st.difficulty_avg.Hard.toFixed(2)}% 与极难题均值 ${st.difficulty_avg.Extreme.toFixed(2)}% 仅差 ${(st.difficulty_avg.Hard - st.difficulty_avg.Extreme).toFixed(2)} 个百分点。`;
    } else {
      $("kpiStatsConclusion").textContent = "演示样例口径";
      $("kpiStatsNote").textContent = "请切换至真实数据查看配对检验结果";
    }
  }

  /* ---------------- 表 1：交互式主成绩排行榜 ---------------- */
  function getDisplayedLeaderboardModels() {
    let list = baseRankedModels();
    if (state.filterBy === "api") list = list.filter((m) => m.mode === "api");
    else if (state.filterBy === "cli") list = list.filter((m) => m.mode === "cli");
    else if (state.filterBy === "new") list = list.filter((m) => m.is_new);

    if (state.sortBy === "composite") {
      list.sort((a, b) => ((b.composite ?? 0) - (a.composite ?? 0)) || (b.pass_rate - a.pass_rate));
    } else if (state.sortBy === "total_time_s") {
      list.sort((a, b) => ((a.total_time_s ?? 9e9) - (b.total_time_s ?? 9e9)) || (b.pass_rate - a.pass_rate));
    } else if (state.sortBy === "median_perf_time_s") {
      list.sort((a, b) => ((a.median_perf_time_s ?? 9e9) - (b.median_perf_time_s ?? 9e9)) || (b.pass_rate - a.pass_rate));
    }
    return list;
  }

  function renderSummaryTable() {
    const models = getDisplayedLeaderboardModels();
    const thead = $("summaryTableHead");
    const tbody = $("summaryTableBody");
    const isFull = state.viewDensity === "full";

    const cols = [
      '<th class="col-center">名次</th>',
      '<th class="sticky-col col-left">受测模型</th>',
      '<th class="col-center">调用方式</th>',
      '<th>完整通过率</th>',
      '<th>六维综合分</th>',
      '<th class="col-center">四阶段校验</th>',
    ];
    if (isFull) {
      cols.push('<th>功能通过</th>', '<th>单题均时（秒）</th>');
    }
    cols.push('<th>整轮用时</th>', '<th>压测中位（秒）</th>', '<th class="col-center">未通过题</th>');
    thead.innerHTML = `<tr>${cols.join("")}</tr>`;
    const colSpan = cols.length;

    if (!models.length) {
      tbody.innerHTML = `<tr><td colspan="${colSpan}" class="col-center" style="padding:28px;color:#64748b;">当前筛选条件下暂无模型</td></tr>`;
      return;
    }

    const asc = state.sortBy === "total_time_s" || state.sortBy === "median_perf_time_s";
    const rankInfos = computeRanks(models, state.sortBy, asc);

    const bestTime = Math.min(...models.map((m) => m.total_time_s ?? 9e9));
    const bestPerf = Math.min(...models.map((m) => m.median_perf_time_s ?? 9e9));

    const stageChip = (label, rate) => {
      const v = Number(rate ?? 0);
      const cls = v >= 99.9 ? "st-ok" : v >= 95 ? "st-mid" : "st-low";
      return `<span class="stage-chip ${cls}" title="${label}通过率 ${v.toFixed(1)}%">${label} ${v.toFixed(0)}%</span>`;
    };

    const rowsHtml = [];
    models.forEach((m, idx) => {
      const rk = rankInfos[idx];
      const rkLabel = rk.tied ? `并列 ${rk.rank}` : `第 ${rk.rank}`;
      const rkCls = rk.rank === 1 ? "rank-gold" : rk.rank <= 3 ? "rank-silver" : rk.rank <= 5 ? "rank-bronze" : "";
      const color = colorForModel(m);
      const passVal = Number(m.pass_rate || 0);
      const compVal = Number(m.composite ?? m.pass_rate ?? 0);
      const fails = m.failed_questions || [];
      const isExpanded = state.expandedFails.has(m.id);

      const failCell = fails.length === 0
        ? `<span class="all-pass-pill">全通 ✓</span>`
        : `<button class="fail-btn ${isExpanded ? "is-open" : ""}" type="button" data-toggle-fail="${escHtml(m.id)}">错 ${fails.length} 题 ${isExpanded ? "▴" : "▾"}</button>`;

      const timeStr = m.total_time_label || "—";
      const timeIsBest = typeof m.total_time_s === "number" && Math.abs(m.total_time_s - bestTime) < 1e-6;
      const perfStr = typeof m.median_perf_time_s === "number" ? m.median_perf_time_s.toFixed(4) : "—";
      const perfIsBest = typeof m.median_perf_time_s === "number" && Math.abs(m.median_perf_time_s - bestPerf) < 1e-6;

      let tds = `
        <td class="col-center"><span class="rank-badge ${rkCls}">${rkLabel}</span></td>
        <td class="sticky-col col-left">
          <span class="model-cell">
            <i class="model-dot" style="background:${color}"></i>
            <span>${escHtml(shortModelLabel(m.label))}</span>
            ${m.is_new ? '<span class="badge-new">新增</span>' : ""}
          </span>
        </td>
        <td class="col-center"><span class="mode-pill mode-${escHtml(m.mode)}">${escHtml(MODE_LABEL[m.mode] || m.mode)}</span></td>
        <td>
          <div class="bar-cell">
            <div class="bar-top">
              <span class="bar-sub-num">${m.passed}/${m.total}</span>
              <span class="bar-main-num">${passVal.toFixed(1)}%</span>
            </div>
            <div class="bar-track"><div class="bar-fill" style="width:${Math.min(100, passVal)}%;background:${passVal >= 99.9 ? "#16a34a" : color};"></div></div>
          </div>
        </td>
        <td>
          <div class="bar-cell">
            <div class="bar-top">
              <span class="bar-sub-num">满分100</span>
              <span class="bar-main-num">${compVal.toFixed(2)}</span>
            </div>
            <div class="bar-track"><div class="bar-fill" style="width:${Math.min(100, compVal)}%;background:#2563eb;"></div></div>
          </div>
        </td>
        <td class="col-center">
          <div class="stage-minis">
            ${stageChip("语", m.syntax_rate)}
            ${stageChip("基", m.basic_rate)}
            ${stageChip("边", m.edge_rate)}
            ${stageChip("性", m.perf_rate)}
          </div>
        </td>`;

      if (isFull) {
        const funcStr = typeof m.functional_passed === "number" ? `${m.functional_passed}/${m.total} (${Number(m.functional_pass_rate).toFixed(1)}%)` : "—";
        const avgQ = typeof m.avg_time_per_q_s === "number" ? m.avg_time_per_q_s.toFixed(2) : "—";
        tds += `<td>${funcStr}</td><td>${avgQ}</td>`;
      }

      tds += `
        <td>${timeIsBest ? `<span class="best-num">${escHtml(timeStr)}</span>` : escHtml(timeStr)}</td>
        <td>${perfIsBest ? `<span class="best-num">${perfStr}</span>` : perfStr}</td>
        <td class="col-center">${failCell}</td>`;

      rowsHtml.push(`<tr class="lb-row">${tds}</tr>`);

      if (isExpanded && fails.length > 0) {
        const cards = fails.map((f) => {
          const eMeta = ERROR_MAP[f.error_type] || { label: "未通过", color: "#dc2626", pillClass: "mc-assert" };
          const pTime = typeof f.perf_time_s === "number" ? ` · 压测耗时 ${f.perf_time_s.toFixed(3)} 秒` : "";
          return `<div class="fail-card">
            <div class="fail-card-top">
              <button type="button" class="fail-qid-link" data-open-qid="${escHtml(f.id)}">${escHtml(f.id)}　${escHtml(f.title)}</button>
              <span class="fail-reason-tag ${eMeta.pillClass}">${escHtml(eMeta.label)}</span>
            </div>
            <div class="fail-card-msg">${escHtml(catName(f.category))} · ${escHtml(diffName(f.difficulty))}${escHtml(pTime)}<br/>${escHtml(f.error_detail || "未通过全部校验")}</div>
          </div>`;
        }).join("");
        rowsHtml.push(`<tr class="fail-detail-row"><td colspan="${colSpan}">
          <div class="fail-detail-box">
            <div class="fail-detail-title">${escHtml(shortModelLabel(m.label))} 未通过题目明细（共 ${fails.length} 题，点击题号可直看源码对比）：</div>
            <div class="fail-detail-list">${cards}</div>
          </div>
        </td></tr>`);
      }
    });

    tbody.innerHTML = rowsHtml.join("");
    tbody.querySelectorAll("[data-toggle-fail]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const mid = btn.getAttribute("data-toggle-fail");
        if (state.expandedFails.has(mid)) state.expandedFails.delete(mid);
        else state.expandedFails.add(mid);
        renderSummaryTable();
      });
    });
    tbody.querySelectorAll("[data-open-qid]").forEach((btn) => {
      btn.addEventListener("click", () => openQuestionDrawer(btn.getAttribute("data-open-qid")));
    });
  }

  /* ---------------- 表 2：分类别与分难度色阶对比矩阵 ---------------- */
  function renderCatDiffMatrix() {
    const models = baseRankedModels();
    const tbody = $("catDiffMatrixBody");
    const tfoot = $("catDiffMatrixFoot");
    if (!tbody || !models.length) return;

    const heatCls = (passed, total) => {
      const miss = total - passed;
      if (miss <= 0) return "heat-full";
      if (miss === 1) return "heat-warn";
      return "heat-low";
    };

    const cats = ["Algorithm", "BugFix", "Engineering", "Adversarial"];
    const diffs = ["Hard", "Extreme"];
    const diffTotals = { Hard: 16, Extreme: 24 };

    const sums = { Algorithm: 0, BugFix: 0, Engineering: 0, Adversarial: 0, Hard: 0, Extreme: 0, overall: 0 };

    tbody.innerHTML = models.map((m) => {
      const color = colorForModel(m);
      const cells = [];
      cats.forEach((c) => {
        const pct = Number(m.by_category?.[c] ?? 0);
        const cnt = Math.round(pct / 10);
        sums[c] += cnt;
        cells.push(`<td><span class="heat-cell ${heatCls(cnt, 10)}">${cnt}/10<small>${pct.toFixed(0)}%</small></span></td>`);
      });
      diffs.forEach((df) => {
        const pct = Number(m.by_difficulty?.[df] ?? 0);
        const tot = diffTotals[df];
        const cnt = Math.round(pct / 100 * tot);
        sums[df] += cnt;
        cells.push(`<td><span class="heat-cell ${heatCls(cnt, tot)}">${cnt}/${tot}<small>${pct.toFixed(1)}%</small></span></td>`);
      });
      const ov = Number(m.pass_rate || 0);
      sums.overall += Number(m.passed || 0);
      cells.push(`<td><span class="heat-cell ${heatCls(m.passed, m.total)}">${m.passed}/${m.total}<small>${ov.toFixed(1)}%</small></span></td>`);

      return `<tr>
        <td class="sticky-col col-left">
          <span class="model-cell">
            <i class="model-dot" style="background:${color}"></i>
            <span>${escHtml(shortModelLabel(m.label))}</span>
            ${m.is_new ? '<span class="badge-new">新增</span>' : ""}
          </span>
        </td>
        ${cells.join("")}
      </tr>`;
    }).join("");

    const k = models.length;
    tfoot.innerHTML = `<tr>
      <td class="sticky-col col-left">${k} 款模型平均通过率</td>
      <td>${(sums.Algorithm / (k * 10) * 100).toFixed(2)}%</td>
      <td>${(sums.BugFix / (k * 10) * 100).toFixed(2)}%</td>
      <td>${(sums.Engineering / (k * 10) * 100).toFixed(2)}%</td>
      <td>${(sums.Adversarial / (k * 10) * 100).toFixed(2)}%</td>
      <td>${(sums.Hard / (k * 16) * 100).toFixed(2)}%</td>
      <td>${(sums.Extreme / (k * 24) * 100).toFixed(2)}%</td>
      <td>${(sums.overall / (k * 40) * 100).toFixed(2)}%</td>
    </tr>`;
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
    for (const ch of String(str)) w += ch.charCodeAt(0) > 255 ? fontSize : fontSize * 0.58;
    return w;
  }

  /* ---------------- 图 1：11 模型综合通过率排行榜 ---------------- */
  function renderCategoryChart() {
    const models = baseRankedModels();
    const ranks = computeRanks(models, "pass_rate", false);
    const W = 1140;
    const rowH = 42;
    const pad = { top: 34, right: 165, bottom: 32, left: 270 };
    const H = pad.top + pad.bottom + Math.max(models.length, 1) * rowH;
    const plotW = W - pad.left - pad.right;
    const parts = [];

    for (let v = 0; v <= 100; v += 25) {
      const x = pad.left + (v / 100) * plotW;
      parts.push(
        `<line x1="${x.toFixed(1)}" y1="${pad.top}" x2="${x.toFixed(1)}" y2="${H - pad.bottom}" stroke="${v === 0 ? "#94a3b8" : "#eef2f6"}" stroke-width="1"${v > 0 ? ' stroke-dasharray="3,3"' : ""}/>`,
        `<text x="${x.toFixed(1)}" y="${H - 10}" text-anchor="middle" font-size="11" fill="#64748b">${v}%</text>`
      );
    }
    parts.push(`<text x="${pad.left}" y="18" font-size="11.5" font-weight="600" fill="#475569">完整通过率（语法 + 基础 + 边界 + 性能四阶段全部达标）</text>`);

    models.forEach((m, i) => {
      const y = pad.top + i * rowH;
      const cy = y + 17;
      const color = colorForModel(m);
      const val = Number(m.pass_rate || 0);
      const bw = Math.max(0, Math.min(plotW, (val / 100) * plotW));
      const rk = ranks[i];
      const rkText = rk.tied ? `并列${rk.rank}` : `#${rk.rank}`;
      const tip = `<b>${escHtml(shortModelLabel(m.label))}</b><br/>完整通过：${m.passed}/${m.total}（${val.toFixed(1)}%）<br/>六维综合分：${Number(m.composite ?? 0).toFixed(2)}<br/>调用方式：${escHtml(MODE_LABEL[m.mode] || m.mode)}<br/>整轮用时：${escHtml(m.total_time_label || "—")}`;
      if (i % 2 === 1) parts.push(`<rect x="10" y="${y + 2}" width="${W - 20}" height="${rowH - 4}" rx="4" fill="#f8fafc"/>`);
      parts.push(
        `<text x="58" y="${cy + 5}" text-anchor="end" font-size="11.5" font-weight="700" fill="${rk.rank === 1 ? "#b45309" : "#64748b"}">${rkText}</text>`,
        `<text x="68" y="${cy + 1}" font-size="12.5" font-weight="600" fill="#0f172a" data-tip="${escHtml(tip)}">${escHtml(shortModelLabel(m.label))}${m.is_new ? " [新]" : ""}</text>`,
        `<text x="68" y="${cy + 15}" font-size="10.2" fill="#64748b">${escHtml(MODE_LABEL[m.mode] || m.mode)} · ${escHtml(m.total_time_label || "—")}</text>`,
        `<rect x="${pad.left}" y="${y + 10}" width="${plotW}" height="18" rx="4" fill="#e2e8f0"/>`,
        `<rect x="${pad.left}" y="${y + 10}" width="${bw.toFixed(1)}" height="18" rx="4" fill="${color}" data-tip="${escHtml(tip)}"/>`,
        `<text x="${(pad.left + plotW + 12).toFixed(1)}" y="${cy + 4}" font-size="13" font-weight="700" fill="#0f172a">${val.toFixed(1)}% (${m.passed}/${m.total})</text>`,
        `<text x="${(pad.left + plotW + 12).toFixed(1)}" y="${cy + 17}" font-size="10.2" fill="#64748b">六维 ${Number(m.composite ?? 0).toFixed(2)}</text>`
      );
    });

    const el = $("chartCategory");
    el.innerHTML = makeSvg(W, H, parts.join(""));
    bindSvgTooltips(el);
  }

  /* ---------------- 图 2：多维编程能力色阶图 ---------------- */
  function renderRadarChart() {
    const d = state.data;
    const models = baseRankedModels();
    const cols = [
      { label: "完整通过", get: (m) => m.pass_rate ?? 0 },
      ...((d.categories || []).map((c) => ({ label: catName(c), get: (m) => m.by_category?.[c] ?? 0 }))),
      { label: "边界稳健", get: (m) => m.edge_rate ?? 0 },
      { label: "性能达标", get: (m) => m.perf_rate ?? 0 },
      { label: "六维综合", get: (m) => m.composite ?? 0 },
    ];
    const W = 1140;
    const rowH = 36;
    const pad = { top: 42, left: 225, right: 20 };
    const H = pad.top + Math.max(models.length, 1) * rowH + 30;
    const plotW = W - pad.left - pad.right;
    const cellW = plotW / cols.length;
    const parts = [];

    const heat = (v) => {
      if (v >= 99.9) return ["#15803d", "#ffffff"];
      if (v >= 92) return ["#2563eb", "#ffffff"];
      if (v >= 85) return ["#93c5fd", "#1e3a8a"];
      if (v >= 78) return ["#fef3c7", "#92400e"];
      return ["#fee2e2", "#991b1b"];
    };

    cols.forEach((col, ci) => {
      const cx = pad.left + ci * cellW + cellW / 2;
      parts.push(`<text x="${cx.toFixed(1)}" y="25" text-anchor="middle" font-size="11.5" font-weight="600" fill="#475569">${escHtml(col.label)}</text>`);
    });

    models.forEach((m, i) => {
      const y = pad.top + i * rowH;
      const cy = y + rowH / 2;
      const color = colorForModel(m);
      if (i % 2 === 1) parts.push(`<rect x="10" y="${y + 1}" width="${W - 20}" height="${rowH - 2}" rx="4" fill="#f8fafc"/>`);
      parts.push(
        `<circle cx="28" cy="${cy}" r="4" fill="${color}"/>`,
        `<text x="38" y="${cy + 4}" font-size="12" font-weight="600" fill="#0f172a">${escHtml(shortModelLabel(m.label))}</text>`
      );
      cols.forEach((col, ci) => {
        const val = Number(col.get(m) || 0);
        const [bg, fg] = heat(val);
        const cx = pad.left + ci * cellW + 2;
        const tip = `<b>${escHtml(shortModelLabel(m.label))}</b><br/>${escHtml(col.label)}：${val.toFixed(1)}`;
        parts.push(
          `<rect x="${cx.toFixed(1)}" y="${y + 4}" width="${(cellW - 4).toFixed(1)}" height="${rowH - 8}" rx="5" fill="${bg}" data-tip="${escHtml(tip)}"/>`,
          `<text x="${(cx + cellW / 2 - 2).toFixed(1)}" y="${cy + 4}" text-anchor="middle" font-size="11.5" font-weight="600" fill="${fg}" pointer-events="none">${val.toFixed(1)}</text>`
        );
      });
    });

    const el = $("chartRadar");
    el.innerHTML = makeSvg(W, H, parts.join(""));
    bindSvgTooltips(el);
  }

  /* ---------------- 图 3：难度梯度对比（哑铃图） ---------------- */
  function renderDifficultyChart() {
    const models = baseRankedModels();
    const W = 560;
    const rowH = 32;
    const pad = { top: 48, right: 34, bottom: 32, left: 158 };
    const H = pad.top + Math.max(models.length, 1) * rowH + pad.bottom;
    const plotW = W - pad.left - pad.right;
    const parts = [];
    const xOf = (v) => pad.left + (Math.max(0, Math.min(100, v)) / 100) * plotW;

    parts.push(
      `<circle cx="${pad.left + 4}" cy="16" r="4.5" fill="#ffffff" stroke="#64748b" stroke-width="2"/>`,
      `<text x="${pad.left + 14}" y="20" font-size="11" fill="#475569">困难题（16 题）</text>`,
      `<circle cx="${pad.left + 116}" cy="16" r="4.5" fill="#1d4ed8"/>`,
      `<text x="${pad.left + 126}" y="20" font-size="11" fill="#475569">极难题（24 题）</text>`
    );

    for (let v = 60; v <= 100; v += 10) {
      const x = pad.left + ((v - 60) / 40) * plotW;
      parts.push(
        `<line x1="${x.toFixed(1)}" y1="${pad.top - 4}" x2="${x.toFixed(1)}" y2="${H - pad.bottom}" stroke="${v === 60 ? "#94a3b8" : "#eef2f6"}" stroke-width="1"${v > 60 ? ' stroke-dasharray="3,3"' : ""}/>`,
        `<text x="${x.toFixed(1)}" y="${H - 10}" text-anchor="middle" font-size="10.5" fill="#64748b">${v}%</text>`
      );
    }
    const xScale = (v) => pad.left + (Math.max(0, Math.min(40, v - 60)) / 40) * plotW;

    models.forEach((m, i) => {
      const y = pad.top + i * rowH;
      const cy = y + rowH / 2;
      const color = colorForModel(m);
      const hardVal = Number(m.by_difficulty?.Hard ?? 0);
      const extVal = Number(m.by_difficulty?.Extreme ?? 0);
      const xh = xScale(hardVal);
      const xe = xScale(extVal);
      if (i % 2 === 1) parts.push(`<rect x="8" y="${y + 1}" width="${W - 16}" height="${rowH - 2}" rx="4" fill="#f8fafc"/>`);
      parts.push(
        `<text x="${pad.left - 10}" y="${cy + 4}" text-anchor="end" font-size="11.5" font-weight="500" fill="#1e293b">${escHtml(shortModelLabel(m.label))}</text>`,
        `<line x1="${xh.toFixed(1)}" y1="${cy}" x2="${xe.toFixed(1)}" y2="${cy}" stroke="#cbd5e1" stroke-width="2.5"/>`
      );
      const tip = `<b>${escHtml(shortModelLabel(m.label))}</b><br/>困难题：${hardVal.toFixed(1)}%<br/>极难题：${extVal.toFixed(1)}%`;
      parts.push(
        `<circle cx="${xh.toFixed(1)}" cy="${cy}" r="4.5" fill="#ffffff" stroke="#64748b" stroke-width="2" data-tip="${escHtml(tip)}"/>`,
        `<circle cx="${xe.toFixed(1)}" cy="${cy}" r="5" fill="${color}" stroke="#ffffff" stroke-width="1.4" data-tip="${escHtml(tip)}"/>`
      );
    });

    const el = $("chartDifficulty");
    el.innerHTML = makeSvg(W, H, parts.join(""));
    bindSvgTooltips(el);
  }

  /* ---------------- 图 4：完整通过率与总用时效率前沿 ---------------- */
  function renderScatterChart() {
    const models = baseRankedModels();
    const W = 580;
    const H = 390;
    const pad = { top: 28, right: 26, bottom: 48, left: 50 };
    const plotW = W - pad.left - pad.right;
    const plotH = H - pad.top - pad.bottom;
    const valid = models
      .map((m) => ({ m, t: typeof m.total_time_s === "number" ? m.total_time_s / 60 : null, color: colorForModel(m) }))
      .filter((x) => typeof x.t === "number");
    const el = $("chartScatter");
    if (!valid.length) {
      el.innerHTML = makeSvg(W, H, `<text x="${W / 2}" y="${H / 2}" text-anchor="middle" font-size="13" fill="#64748b">暂无用时数据</text>`);
      return;
    }

    const maxT = Math.ceil((Math.max(...valid.map((v) => v.t)) * 1.12) / 10) * 10;
    const minY = 83;
    const maxY = 102.5;
    const xOf = (t) => pad.left + (t / maxT) * plotW;
    const yOf = (val) => pad.top + plotH - ((val - minY) / (maxY - minY)) * plotH;
    const parts = [];

    // 理想区放在左上（0~25 分钟, 94%~102%），说明文字置于区域左下角空白处，远离 GPT-6.3 Astra 与 Gemini 4 Neon
    const idealX2 = xOf(Math.min(25, maxT * 0.42));
    const idealY2 = yOf(94);
    parts.push(`<rect x="${pad.left}" y="${pad.top}" width="${(idealX2 - pad.left).toFixed(1)}" height="${(idealY2 - pad.top).toFixed(1)}" fill="#f0fdf4" opacity="0.85"/>`);
    parts.push(`<text x="${pad.left + 8}" y="${(idealY2 - 7).toFixed(1)}" font-size="10.5" font-weight="600" fill="#15803d">高效高准理想区（左上）</text>`);

    for (let v = 85; v <= 100; v += 5) {
      const y = yOf(v);
      parts.push(
        `<line x1="${pad.left}" y1="${y.toFixed(1)}" x2="${W - pad.right}" y2="${y.toFixed(1)}" stroke="#e2e8f0" stroke-width="1"/>`,
        `<text x="${pad.left - 8}" y="${(y + 4).toFixed(1)}" text-anchor="end" font-size="11" fill="#64748b">${v}%</text>`
      );
    }
    for (let step = 0; step <= 4; step++) {
      const lv = (maxT * step) / 4;
      const x = pad.left + (step / 4) * plotW;
      parts.push(
        `<line x1="${x.toFixed(1)}" y1="${pad.top}" x2="${x.toFixed(1)}" y2="${pad.top + plotH}" stroke="${step === 0 ? "#94a3b8" : "#f1f5f9"}"/>`,
        `<text x="${x.toFixed(1)}" y="${H - 22}" text-anchor="middle" font-size="11" fill="#64748b">${lv.toFixed(0)}</text>`
      );
    }
    parts.push(`<text x="${pad.left + plotW / 2}" y="${H - 4}" text-anchor="middle" font-size="11.5" fill="#475569">整轮作答总用时（分钟）</text>`);

    // 针对 11 款模型的邻近点显式错位偏移（带短引线，保证零重叠且美观可读）
    const LABEL_OFFSETS = {
      gpt_6_3_astra_max: { dx: 12, dy: 4, anchor: "start", leader: false },
      gemini_helium_xhigh: { dx: -12, dy: 4, anchor: "end", leader: false },
      gemini_4_neon_xhigh: { dx: 12, dy: 4, anchor: "start", leader: false },
      kimi_k3_2_flash: { dx: 0, dy: -13, anchor: "middle", leader: false },
      minimax_m4_max: { dx: 0, dy: -13, anchor: "middle", leader: false },
      kimi_k3_1_pro: { dx: -14, dy: -16, anchor: "end", leader: true },
      hunyuan_4: { dx: -2, dy: 24, anchor: "middle", leader: true },
      deepseek_v4_1_flash_1214_max: { dx: 14, dy: -14, anchor: "start", leader: true },
      hy4_1_flash: { dx: 12, dy: 4, anchor: "start", leader: false },
      glm_5_4: { dx: -14, dy: 20, anchor: "end", leader: true },
      step_5_max: { dx: 14, dy: 4, anchor: "start", leader: false },
    };

    const points = valid.map((v) => ({
      ...v,
      x: xOf(v.t),
      y: yOf(v.m.pass_rate),
      label: shortModelLabel(v.m.label),
    }));

    const placedBoxes = [];
    const hitBox = (b1, b2) => !(b1.x2 + 4 < b2.x1 || b1.x1 - 4 > b2.x2 || b1.y2 + 3 < b2.y1 || b1.y1 - 3 > b2.y2);

    points.forEach((p) => {
      const tw = estimateTextWidth(p.label, 10.5);
      const th = 14;
      const preset = LABEL_OFFSETS[p.m.id];
      let chosen;
      if (preset) {
        chosen = { tx: p.x + preset.dx, ty: p.y + preset.dy, anchor: preset.anchor, leader: preset.leader };
      } else {
        const candidates = [
          { tx: p.x + 11, ty: p.y + 4, anchor: "start", leader: false },
          { tx: p.x - 11, ty: p.y + 4, anchor: "end", leader: false },
          { tx: p.x, ty: p.y - 13, anchor: "middle", leader: false },
          { tx: p.x, ty: p.y + 21, anchor: "middle", leader: false },
          { tx: p.x + 14, ty: p.y - 16, anchor: "start", leader: true },
          { tx: p.x - 14, ty: p.y + 22, anchor: "end", leader: true },
        ];
        chosen = candidates[0];
        for (const cand of candidates) {
          let x1 = cand.tx;
          if (cand.anchor === "middle") x1 = cand.tx - tw / 2;
          else if (cand.anchor === "end") x1 = cand.tx - tw;
          const box = { x1, y1: cand.ty - 11, x2: x1 + tw, y2: cand.ty + (th - 11) };
          const inBounds = box.x1 >= pad.left + 2 && box.x2 <= W - pad.right + 10 && box.y1 >= pad.top + 2 && box.y2 <= pad.top + plotH - 2;
          if (inBounds && !placedBoxes.some((b) => hitBox(box, b))) {
            chosen = cand;
            placedBoxes.push(box);
            break;
          }
        }
      }
      const tip = `<b>${escHtml(p.label)}</b><br/>完整通过：${p.m.passed}/${p.m.total}（${p.m.pass_rate.toFixed(1)}%）<br/>整轮用时：${escHtml(p.m.total_time_label || "")}（${p.t.toFixed(1)} 分钟）<br/>六维得分：${Number(p.m.composite ?? 0).toFixed(2)}`;
      if (chosen.leader) {
        const ly = chosen.ty < p.y ? chosen.ty + 3 : chosen.ty - 10;
        const lx = chosen.anchor === "end" ? chosen.tx + 2 : chosen.anchor === "start" ? chosen.tx - 2 : chosen.tx;
        parts.push(`<line x1="${p.x.toFixed(1)}" y1="${p.y.toFixed(1)}" x2="${lx.toFixed(1)}" y2="${ly.toFixed(1)}" stroke="#94a3b8" stroke-width="1" stroke-dasharray="2,2"/>`);
      }
      parts.push(
        `<circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="6" fill="${p.color}" stroke="#ffffff" stroke-width="1.8" data-tip="${escHtml(tip)}"/>`,
        `<text x="${chosen.tx.toFixed(1)}" y="${chosen.ty.toFixed(1)}" text-anchor="${chosen.anchor}" font-size="10.5" font-weight="600" fill="#1e293b">${escHtml(p.label)}</text>`
      );
    });

    el.innerHTML = makeSvg(W, H, parts.join(""));
    bindSvgTooltips(el);
  }

  /* ---------------- 图 5：错误归因分布 ---------------- */
  function renderErrorsChart() {
    const models = [...baseRankedModels()].sort((a, b) => ((b.total - b.passed) - (a.total - a.passed)) || (b.pass_rate - a.pass_rate));
    const W = 1140;
    const rowH = 38;
    const pad = { top: 44, right: 98, bottom: 18, left: 210 };
    const H = pad.top + pad.bottom + Math.max(models.length, 1) * rowH;
    const plotW = W - pad.left - pad.right;
    const totals = models.map((m) => ERROR_ITEMS.reduce((acc, it) => acc + ((m.error_counts && m.error_counts[it.key]) || 0), 0));
    const maxErr = Math.max(1, ...totals);
    const parts = [];

    let lx = pad.left;
    ERROR_ITEMS.slice(0, 4).forEach((it) => {
      const w = estimateTextWidth(it.label, 12) + 38;
      parts.push(
        `<rect x="${lx}" y="12" width="11" height="11" rx="2" fill="${it.color}"/>`,
        `<text x="${lx + 15}" y="22" font-size="12" fill="#334155">${it.label}</text>`
      );
      lx += w;
    });

    models.forEach((m, mi) => {
      const y = pad.top + mi * rowH + 7;
      const barH = 22;
      if (mi % 2 === 1) parts.push(`<rect x="10" y="${y - 5}" width="${W - 20}" height="${rowH - 4}" rx="4" fill="#f8fafc"/>`);
      parts.push(
        `<text x="${pad.left - 12}" y="${y + 15}" text-anchor="end" font-size="12" font-weight="600" fill="#0f172a">${escHtml(shortModelLabel(m.label))}</text>`,
        `<rect x="${pad.left}" y="${y}" width="${plotW}" height="${barH}" rx="4" fill="#f1f5f9"/>`
      );
      let cx = pad.left;
      const tot = totals[mi];
      ERROR_ITEMS.forEach((it) => {
        const cnt = (m.error_counts && m.error_counts[it.key]) || 0;
        if (!cnt) return;
        const w = (cnt / maxErr) * plotW;
        const tip = `<b>${escHtml(shortModelLabel(m.label))}</b><br/>${it.label}：${cnt} 题`;
        parts.push(`<rect x="${cx.toFixed(1)}" y="${y}" width="${w.toFixed(1)}" height="${barH}" fill="${it.color}" data-tip="${escHtml(tip)}"/>`);
        if (w >= 20) parts.push(`<text x="${(cx + w / 2).toFixed(1)}" y="${y + 15}" text-anchor="middle" font-size="11" font-weight="700" fill="#ffffff">${cnt}</text>`);
        cx += w;
      });
      parts.push(`<text x="${(cx + 8).toFixed(1)}" y="${y + 15}" font-size="12" font-weight="600" fill="${tot === 0 ? "#15803d" : "#475569"}">${tot === 0 ? "全通（0 错）" : `${tot} 题未通`}</text>`);
    });

    const el = $("chartErrors");
    el.innerHTML = makeSvg(W, H, parts.join(""));
    bindSvgTooltips(el);
  }

  /* ---------------- 表 3 与图 6：代码风格画像与答题速度 ---------------- */
  function renderStyleTable() {
    const models = baseRankedModels();
    const tbody = $("styleTableBody");
    if (!tbody) return;
    const fmt = (v, digits, suffix = "") => (typeof v === "number" && Number.isFinite(v) ? `${v.toFixed(digits)}${suffix}` : "—");
    tbody.innerHTML = models.map((m) => {
      const st = m.style_stats || {};
      const tech = st.tech_counts && typeof st.tech_counts === "object" ? Object.entries(st.tech_counts) : [];
      const tagHtml = tech.length
        ? `<div class="tech-tags">${tech.slice(0, 5).map(([name, count]) => `<span class="tag-chip">${escHtml(name)} ×${count}</span>`).join("")}</div>`
        : "—";
      const defsCell = typeof st.avg_defs === "number" ? `${st.avg_defs.toFixed(1)} / ${(st.avg_classes ?? 0).toFixed(1)}` : "—";
      return `<tr>
        <td class="sticky-col col-left"><span class="model-cell"><i class="model-dot" style="background:${colorForModel(m)}"></i><span>${escHtml(shortModelLabel(m.label))}</span></span></td>
        <td><span class="mode-pill mode-${escHtml(m.mode)}">${escHtml(MODE_LABEL[m.mode] || m.mode)}</span></td>
        <td>${escHtml(m.effort || "—")}</td>
        <td class="col-num">${fmt(m.avg_time_per_q_s, 2)}</td>
        <td>${escHtml(m.total_time_label || "—")}</td>
        <td class="col-num">${fmt(st.avg_lines, 1)}</td>
        <td class="col-num">${fmt(st.comment_ratio, 2, "%")}</td>
        <td class="col-num">${defsCell}</td>
        <td class="col-left">${tagHtml}</td>
      </tr>`;
    }).join("");
  }

  function renderSpeedChart() {
    const el = $("chartSpeed");
    if (!el) return;
    const models = state.data.models.filter((m) => typeof m.avg_time_per_q_s === "number").sort((a, b) => a.avg_time_per_q_s - b.avg_time_per_q_s);
    const W = 1140;
    const rowH = 36;
    const pad = { top: 38, right: 110, bottom: 28, left: 240 };
    const H = pad.top + pad.bottom + Math.max(1, models.length) * rowH;
    const plotW = W - pad.left - pad.right;
    const maxV = Math.max(10, ...models.map((m) => m.avg_time_per_q_s));
    const axisMax = Math.ceil((maxV * 1.1) / 10) * 10;
    const parts = [];

    for (let i = 0; i <= 4; i++) {
      const v = (axisMax * i) / 4;
      const x = pad.left + (i / 4) * plotW;
      parts.push(
        `<line x1="${x.toFixed(1)}" y1="${pad.top - 4}" x2="${x.toFixed(1)}" y2="${H - pad.bottom}" stroke="${i === 0 ? "#94a3b8" : "#eef2f6"}" stroke-width="1"${i > 0 ? ' stroke-dasharray="3,3"' : ""}/>`,
        `<text x="${x.toFixed(1)}" y="${H - 8}" text-anchor="middle" font-size="11" fill="#64748b">${v.toFixed(0)} 秒</text>`
      );
    }
    parts.push(`<text x="${pad.left}" y="20" font-size="11.5" font-weight="600" fill="#475569">平均单题用时（整轮计分用时 ÷ 40 题，越短越快）</text>`);

    models.forEach((m, i) => {
      const y = pad.top + i * rowH;
      const cy = y + rowH / 2;
      const bw = Math.max(3, (m.avg_time_per_q_s / axisMax) * plotW);
      const color = colorForModel(m);
      const tip = `<b>${escHtml(shortModelLabel(m.label))}</b><br/>平均单题用时：${m.avg_time_per_q_s.toFixed(2)} 秒<br/>整轮用时：${escHtml(m.total_time_label || "—")}<br/>完整通过：${m.passed}/${m.total}`;
      if (i % 2 === 1) parts.push(`<rect x="10" y="${y + 1}" width="${W - 20}" height="${rowH - 2}" rx="4" fill="#f8fafc"/>`);
      parts.push(
        `<text x="38" y="${cy + 4}" text-anchor="end" font-size="11.5" font-weight="700" fill="${i < 3 ? "#15803d" : "#64748b"}">#${i + 1}</text>`,
        `<text x="${pad.left - 12}" y="${cy + 4}" text-anchor="end" font-size="12" font-weight="600" fill="#1e293b">${escHtml(shortModelLabel(m.label))}</text>`,
        `<rect x="${pad.left}" y="${y + 10}" width="${plotW}" height="16" rx="4" fill="#e2e8f0"/>`,
        `<rect x="${pad.left}" y="${y + 10}" width="${bw.toFixed(1)}" height="16" rx="4" fill="${color}" data-tip="${escHtml(tip)}"/>`,
        `<text x="${(pad.left + bw + 8).toFixed(1)}" y="${cy + 4}" font-size="11.5" font-weight="700" fill="#0f172a">${m.avg_time_per_q_s.toFixed(2)} 秒</text>`
      );
    });
    el.innerHTML = makeSvg(W, H, parts.join(""));
    bindSvgTooltips(el);
  }

  /* ---------------- 视图二：11 模型 × 40 题全景热力矩阵 ---------------- */
  function syncFilterOptions() {
    const d = state.data;
    const selDiff = $("filterDifficulty");
    const curDiff = selDiff.value;
    selDiff.innerHTML = '<option value="all">全部难度</option>' +
      (d.difficulties || []).map((df) => `<option value="${escHtml(df)}">${escHtml(diffName(df))}</option>`).join("");
    if ([...selDiff.options].some((o) => o.value === curDiff)) selDiff.value = curDiff;
  }

  function renderMatrix() {
    const d = state.data;
    const models = baseRankedModels();
    const diffVal = $("filterDifficulty").value;

    // 同步分歧题按钮上的实时题数
    const divTotal = d.questions.filter((q) => {
      const sts = new Set(models.map((m) => (d.matrix[q.id]?.[m.id]?.status) || "pending"));
      return sts.size > 1;
    }).length;
    const btnDiv = $("matrixScopePills")?.querySelector('[data-mscope="divergent"]');
    if (btnDiv) btnDiv.textContent = `仅看分歧题（${divTotal} 题）`;

    const headCols = [
      '<th class="sticky-col">题目信息（点击查看代码）</th>',
      ...models.map((m) => `<th class="m-col-model"><i class="model-dot" style="background:${colorForModel(m)};display:inline-block;margin-bottom:3px;"></i><div>${twoLineModelName(m.label)}</div></th>`),
    ];
    $("matrixHead").innerHTML = `<tr>${headCols.join("")}</tr>`;

    const rows = d.questions.filter((q) => {
      if (state.matrixCat !== "all" && q.category !== state.matrixCat) return false;
      if (diffVal !== "all" && q.difficulty !== diffVal) return false;
      if (state.matrixScope === "divergent") {
        const sts = new Set(models.map((m) => (d.matrix[q.id]?.[m.id]?.status) || "pending"));
        if (sts.size <= 1) return false;
      }
      return true;
    });

    $("matrixCount").textContent = `显示 ${rows.length} / ${d.questions.length} 题`;

    if (!rows.length) {
      $("matrixBody").innerHTML = `<tr><td colspan="${models.length + 1}" style="padding:32px;text-align:center;color:#64748b;">当前筛选条件下没有匹配的题目</td></tr>`;
      return;
    }

    $("matrixBody").innerHTML = rows.map((q) => {
      const passCnt = models.filter((m) => d.matrix[q.id]?.[m.id]?.status === "pass").length;
      const cells = models.map((m) => {
        const c = d.matrix[q.id]?.[m.id] || { status: "pending" };
        const st = c.status || "pending";
        const pt = typeof c.perf_time_s === "number" ? `${c.perf_time_s.toFixed(2)}s` : "";
        let pillCls = "mc-pending";
        let label = "待测";
        if (st === "pass") {
          pillCls = "mc-pass";
          label = "通过";
        } else {
          const eMeta = ERROR_MAP[c.error_type] || { pillClass: "mc-assert", shortLabel: "未通过" };
          pillCls = eMeta.pillClass;
          label = eMeta.shortLabel;
        }
        const tipLines = [
          `<b>${escHtml(q.id)} · ${escHtml(shortModelLabel(m.label))}</b>`,
          `结果：${st === "pass" ? "四阶段完整通过" : escHtml((ERROR_MAP[c.error_type]?.label) || "未通过")}`,
        ];
        if (typeof c.perf_time_s === "number") tipLines.push(`压测实测耗时：${c.perf_time_s.toFixed(4)} 秒`);
        if (st !== "pass" && c.error_detail) tipLines.push(`原因：${escHtml(c.error_detail)}`);
        const tip = tipLines.join("<br/>");
        return `<td><button type="button" class="m-cell-pill ${pillCls}" data-open-qid="${escHtml(q.id)}" data-open-mid="${escHtml(m.id)}" data-tip="${escHtml(tip)}"><span>${label}</span>${pt ? `<small>${pt}</small>` : ""}</button></td>`;
      }).join("");

      return `<tr>
        <td class="sticky-col" data-open-qid="${escHtml(q.id)}">
          <div class="q-title-cell">
            <span class="q-title-main">${escHtml(q.id)}　${escHtml(q.title)}</span>
            <span class="q-meta-sub">${escHtml(catName(q.category))} · ${escHtml(diffName(q.difficulty))} · 通过 ${passCnt}/${models.length}</span>
          </div>
        </td>
        ${cells}
      </tr>`;
    }).join("");

    const body = $("matrixBody");
    body.querySelectorAll("[data-open-qid]").forEach((el) => {
      el.addEventListener("click", () => {
        const qid = el.getAttribute("data-open-qid");
        const mid = el.getAttribute("data-open-mid");
        if (mid) state.reviewTabCache[qid] = mid;
        openQuestionDrawer(qid);
      });
    });
    bindSvgTooltips(body);
  }

  /* ---------------- 单题详情抽屉与代码审阅 ---------------- */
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
          panelHtml += `<h4 style="margin:14px 0 8px;font-size:13.5px;">附带待修复代码</h4><pre class="code-box">${escHtml(detail.buggy_code)}</pre>`;
        }
      } else if (activeTab === "_ref") {
        panelHtml = `<pre class="code-box">${escHtml(detail.reference_solution)}</pre>`;
      } else {
        const item = detail.outputs.find((o) => o.model_id === activeTab);
        const r = item?.result || {};
        const badge = (ok, label) => `<span class="check-badge ${ok === true ? "ok" : ok === false ? "no" : ""}">${label}：${ok === true ? "通过" : ok === false ? "未通过" : "待测"}</span>`;
        const perfBadge = typeof r.perf_time_s === "number" ? `<span class="check-badge">压测运行：${r.perf_time_s.toFixed(4)} 秒</span>` : "";
        panelHtml += `<div class="check-strip">${badge(r.syntax_ok, "语法")}${badge(r.basic_ok, "基础")}${badge(r.edge_ok, "边界")}${badge(r.perf_ok, "性能")}${perfBadge}</div>`;
        if (r.error_detail && r.status !== "pass") panelHtml += `<div class="err-banner">${escHtml(r.error_detail)}</div>`;
        panelHtml += `<pre class="code-box">${escHtml(item?.code || "# 暂无代码记录")}</pre>`;
      }

      container.innerHTML = `
        <div class="detail-header-meta">
          <span class="meta-tag">${escHtml(detail.id)}</span>
          <span class="meta-tag">${escHtml(catName(detail.category))}</span>
          <span class="meta-tag">难度：${escHtml(diffName(detail.difficulty))}</span>
          <span>入口函数：${escHtml(detail.entry_point)}</span>
        </div>
        <div class="sub-tabs">
          ${tabs.map((t) => `<button class="sub-tab ${t.id === activeTab ? "is-active" : ""}" data-stab="${escHtml(t.id)}">${escHtml(t.label)}</button>`).join("")}
        </div>
        <div>${panelHtml}</div>`;
      container.querySelectorAll("[data-stab]").forEach((btn) => {
        btn.addEventListener("click", () => { activeTab = btn.getAttribute("data-stab"); paint(); });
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

  /* ---------------- 代码审阅与题目集 ---------------- */
  function renderReviewList() {
    const d = state.data;
    const kw = ($("reviewSearch").value || "").trim().toLowerCase();
    const list = d.questions.filter((q) => !kw || q.id.toLowerCase().includes(kw) || q.title.toLowerCase().includes(kw));
    if (!state.selectedReviewQid && list.length) state.selectedReviewQid = list[0].id;

    $("reviewList").innerHTML = list.map((q) =>
      `<li class="question-item ${q.id === state.selectedReviewQid ? "is-active" : ""}" data-rqid="${escHtml(q.id)}">
        <span class="q-item-top">${escHtml(q.id)}　${escHtml(q.title)}</span>
        <span class="q-item-sub">${escHtml(catName(q.category))} · ${escHtml(diffName(q.difficulty))}</span>
      </li>`
    ).join("");

    $("reviewList").querySelectorAll("li[data-rqid]").forEach((li) => {
      li.addEventListener("click", () => {
        state.selectedReviewQid = li.getAttribute("data-rqid");
        renderReviewList();
        loadReviewDetail(state.selectedReviewQid);
      });
    });
    if (state.activeView === "review" && state.selectedReviewQid) loadReviewDetail(state.selectedReviewQid);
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
    const fetched = await Promise.all(state.data.questions.map(async (q) => {
      const resp = await fetch(`/api/question/${encodeURIComponent(q.id)}?mode=${encodeURIComponent(mode)}`);
      return await resp.json();
    }));
    const map = Object.fromEntries(fetched.map((dt) => [dt.id, dt]));
    state.problemDetailsCache[mode] = map;
    state.staticQuestionsCache[mode] = map;
    return map;
  }

  function syncProblemFilterOptions() {
    const d = state.data;
    const selCat = $("problemCategory");
    const selDiff = $("problemDifficulty");
    if (!selCat || !selDiff) return;
    selCat.innerHTML = '<option value="all">全部类别</option>' + (d.categories || []).map((c) => `<option value="${escHtml(c)}">${escHtml(catName(c))}</option>`).join("");
    selDiff.innerHTML = '<option value="all">全部难度</option>' + (d.difficulties || []).map((df) => `<option value="${escHtml(df)}">${escHtml(diffName(df))}</option>`).join("");
  }

  function problemToCopyText(detail) {
    let text = `【${detail.id}】《${detail.title || ""}》\n\n${detail.prompt || ""}`.trim();
    if (detail.buggy_code && detail.buggy_code.trim()) text += `\n\n附带待修复代码：\n${detail.buggy_code}`;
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
      if (kw && !`${q.id} ${q.title} ${q.entry_point || ""}`.toLowerCase().includes(kw)) return false;
      return true;
    });
    $("problemCount").textContent = `显示 ${rows.length} / ${d.questions.length} 题`;
    if (!rows.length) { listEl.innerHTML = '<div class="empty-hint">无匹配题目</div>'; return; }
    const cats = d.categories || [...new Set(rows.map((q) => q.category))];
    const parts = [];
    cats.forEach((cat) => {
      const catRows = rows.filter((q) => q.category === cat);
      if (!catRows.length) return;
      parts.push(`<div class="problem-group-head"><h3>${escHtml(catName(cat))}</h3><span>${catRows.length} 题</span></div>`);
      catRows.forEach((q) => {
        const detail = details[q.id] || {};
        parts.push(`<details class="problem-card" open data-problem-qid="${escHtml(q.id)}">
          <summary class="problem-summary">
            <span class="problem-id">${escHtml(q.id)}</span>
            <span class="problem-title">${escHtml(q.title)}</span>
            <span class="meta-tag">${escHtml(diffName(q.difficulty))}</span>
            <span class="problem-entry">入口函数：<code>${escHtml(q.entry_point)}</code></span>
          </summary>
          <div class="problem-body">
            <pre class="problem-prompt">${escHtml(detail.prompt || "")}</pre>
            ${detail.buggy_code ? `<h4>附带待修复代码</h4><pre class="code-box">${escHtml(detail.buggy_code)}</pre>` : ""}
            <button class="mini-btn" type="button" data-copy-problem="${escHtml(q.id)}">复制本题题面</button>
          </div>
        </details>`);
      });
    });
    listEl.innerHTML = parts.join("");
    listEl.querySelectorAll("[data-copy-problem]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.preventDefault(); e.stopPropagation();
        const detail = details[btn.getAttribute("data-copy-problem")];
        if (detail) copyText(problemToCopyText(detail), `已复制 ${detail.id} 题面`);
      });
    });
  }

  async function renderProblemsSection() {
    if (!state.data) return;
    syncProblemFilterOptions();
    $("problemList").innerHTML = '<div class="empty-hint">正在读取题目详情…</div>';
    try {
      const details = await ensureAllQuestionDetails();
      paintProblemList(details);
    } catch (err) {
      $("problemList").innerHTML = `<div class="err-banner">${escHtml(err.message)}</div>`;
    }
  }

  /* ---------------- 复制表格与导出图片 ---------------- */
  function copyText(text, successMsg) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(() => showToast(successMsg)).catch(() => fallbackCopy(text, successMsg));
    } else fallbackCopy(text, successMsg);
  }

  function fallbackCopy(text, successMsg) {
    const ta = document.createElement("textarea");
    ta.value = text; ta.style.position = "fixed"; ta.style.opacity = "0";
    document.body.appendChild(ta); ta.select();
    try { document.execCommand("copy"); showToast(successMsg); } finally { document.body.removeChild(ta); }
  }

  function exportTableMarkdown() {
    const models = baseRankedModels();
    const ranks = computeRanks(models, "pass_rate", false);
    const header = "| 名次 | 受测模型 | 调用方式 | 完整通过 | 完整通过率 | 六维综合分 | 整轮总用时 | 压测中位耗时（秒） |";
    const sep = "| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: |";
    const rows = models.map((m, i) => `| ${ranks[i].tied ? "并列第 " : "第 "}${ranks[i].rank} | ${shortModelLabel(m.label)} | ${MODE_LABEL[m.mode] || m.mode} | ${m.passed}/${m.total} | ${m.pass_rate.toFixed(1)}% | ${Number(m.composite ?? 0).toFixed(2)} | ${m.total_time_label || "-"} | ${typeof m.median_perf_time_s === "number" ? m.median_perf_time_s.toFixed(4) : "-"} |`);
    copyText([header, sep, ...rows].join("\n"), "已复制 11 模型排行榜纯文本表格");
  }

  function exportTableLatex() {
    const models = baseRankedModels();
    const lines = [
      "\\begin{table}[htbp]", "\\centering", "\\caption{11 款主流大语言模型多维评测综合对比}",
      "\\begin{tabular}{clcccccc}", "\\toprule",
      "名次 & 受测模型 & 调用方式 & 完整通过 & 完整通过率 & 六维综合分 & 整轮用时 & 压测中位(秒) \\\\", "\\midrule",
      ...models.map((m, i) => `${i + 1} & ${shortModelLabel(m.label)} & ${MODE_LABEL[m.mode] || m.mode} & ${m.passed}/${m.total} & ${m.pass_rate.toFixed(1)}\\% & ${Number(m.composite ?? 0).toFixed(2)} & ${m.total_time_label || "--"} & ${typeof m.median_perf_time_s === "number" ? m.median_perf_time_s.toFixed(4) : "--"} \\\\`),
      "\\bottomrule", "\\end{tabular}", "\\end{table}",
    ];
    copyText(lines.join("\n"), "已复制论文三线表排版源码");
  }

  function exportChartSvg(containerId, filename) {
    const svg = $(containerId)?.querySelector("svg");
    if (!svg) return;
    const blob = new Blob([new XMLSerializer().serializeToString(svg)], { type: "image/svg+xml;charset=utf-8" });
    triggerDownload(blob, `${filename}.svg`);
    showToast(`已导出无损矢量图：${filename}`);
  }

  function exportChartPng(containerId, filename) {
    const svg = $(containerId)?.querySelector("svg");
    if (!svg) return;
    const w = Number(svg.getAttribute("width")) || 800;
    const h = Number(svg.getAttribute("height")) || 400;
    const scale = 3;
    const url = URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(svg)], { type: "image/svg+xml;charset=utf-8" }));
    const img = new Image();
    img.onload = () => {
      const canvas = document.createElement("canvas");
      canvas.width = w * scale; canvas.height = h * scale;
      const ctx = canvas.getContext("2d");
      ctx.fillStyle = "#ffffff"; ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.scale(scale, scale); ctx.drawImage(img, 0, 0, w, h);
      URL.revokeObjectURL(url);
      canvas.toBlob((blob) => { if (blob) { triggerDownload(blob, `${filename}.png`); showToast(`已导出 3 倍高清图：${filename}`); } }, "image/png");
    };
    img.src = url;
  }

  function triggerDownload(blob, filename) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob); a.download = filename;
    document.body.appendChild(a); a.click(); document.body.removeChild(a);
    setTimeout(() => URL.revokeObjectURL(a.href), 1500);
  }

  /* ---------------- 视图切换与事件绑定 ---------------- */
  function switchView(viewName) {
    state.activeView = viewName;
    document.querySelectorAll(".nav-tab").forEach((btn) => btn.classList.toggle("is-active", btn.getAttribute("data-view") === viewName));
    document.querySelectorAll(".view-section").forEach((sec) => sec.classList.toggle("is-active", sec.id === `view-${viewName}`));
    if (viewName === "problems") renderProblemsSection();
    else if (viewName === "review" && state.selectedReviewQid) loadReviewDetail(state.selectedReviewQid);
  }

  function renderAll() {
    if (!state.data) return;
    renderHeaderAndKpi();
    renderSummaryTable();
    renderCatDiffMatrix();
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
    if (state.activeView === "problems") renderProblemsSection();
  }

  function initEvents() {
    document.querySelectorAll(".nav-tab").forEach((btn) => {
      btn.addEventListener("click", () => switchView(btn.getAttribute("data-view")));
    });
    $("brandHome").addEventListener("click", () => switchView("overview"));
    $("btnModeReal").addEventListener("click", () => loadSummary("real"));
    $("btnModeDemo").addEventListener("click", () => loadSummary("demo"));
    $("btnSwitchRealFromBanner").addEventListener("click", () => loadSummary(state.data?.is_demo ? "real" : "demo"));
    if (IS_STATIC) $("btnRescore").classList.add("is-hidden");
    else $("btnRescore").addEventListener("click", triggerRescore);
    $("btnPrint").addEventListener("click", () => window.print());
    $("btnCopyTableMd").addEventListener("click", exportTableMarkdown);
    $("btnCopyTableTex").addEventListener("click", exportTableLatex);

    // 主排行榜排序 / 筛选 / 视图切换
    $("sortPills")?.querySelectorAll("[data-sort]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.sortBy = btn.getAttribute("data-sort");
        $("sortPills").querySelectorAll(".pill-btn").forEach((b) => b.classList.toggle("is-active", b === btn));
        renderSummaryTable();
      });
    });
    $("filterPills")?.querySelectorAll("[data-filter]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.filterBy = btn.getAttribute("data-filter");
        $("filterPills").querySelectorAll(".pill-btn").forEach((b) => b.classList.toggle("is-active", b === btn));
        renderSummaryTable();
      });
    });
    $("densityPills")?.querySelectorAll("[data-viewmode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.viewDensity = btn.getAttribute("data-viewmode");
        $("densityPills").querySelectorAll(".pill-btn").forEach((b) => b.classList.toggle("is-active", b === btn));
        renderSummaryTable();
      });
    });

    // 全景热力图快捷按钮
    $("matrixScopePills")?.querySelectorAll("[data-mscope]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.matrixScope = btn.getAttribute("data-mscope");
        $("matrixScopePills").querySelectorAll(".pill-btn").forEach((b) => b.classList.toggle("is-active", b === btn));
        renderMatrix();
      });
    });
    $("matrixCatPills")?.querySelectorAll("[data-mcat]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.matrixCat = btn.getAttribute("data-mcat");
        $("matrixCatPills").querySelectorAll(".pill-btn").forEach((b) => b.classList.toggle("is-active", b === btn));
        renderMatrix();
      });
    });
    $("filterDifficulty").addEventListener("change", renderMatrix);

    document.querySelectorAll("[data-export-png]").forEach((btn) => {
      btn.addEventListener("click", () => exportChartPng(btn.getAttribute("data-export-png"), btn.getAttribute("data-filename")));
    });
    document.querySelectorAll("[data-export-svg]").forEach((btn) => {
      btn.addEventListener("click", () => exportChartSvg(btn.getAttribute("data-export-svg"), btn.getAttribute("data-filename")));
    });

    $("reviewSearch").addEventListener("input", renderReviewList);
    $("problemSearch").addEventListener("input", () => { const dt = state.problemDetailsCache[state.data?.is_demo ? "demo" : "real"]; if (dt) paintProblemList(dt); });
    $("problemCategory").addEventListener("change", () => { const dt = state.problemDetailsCache[state.data?.is_demo ? "demo" : "real"]; if (dt) paintProblemList(dt); });
    $("problemDifficulty").addEventListener("change", () => { const dt = state.problemDetailsCache[state.data?.is_demo ? "demo" : "real"]; if (dt) paintProblemList(dt); });
    $("btnExpandProblems").addEventListener("click", () => $("problemList").querySelectorAll("details.problem-card").forEach((el) => { el.open = true; }));
    $("btnCollapseProblems").addEventListener("click", () => $("problemList").querySelectorAll("details.problem-card").forEach((el) => { el.open = false; }));
    $("btnCopyAllProblems").addEventListener("click", () => {
      const details = state.problemDetailsCache[state.data?.is_demo ? "demo" : "real"] || {};
      const cards = [...$("problemList").querySelectorAll("details[data-problem-qid]")];
      const text = cards.map((c) => problemToCopyText(details[c.getAttribute("data-problem-qid")] || {})).join("\n\n" + "-".repeat(60) + "\n\n");
      copyText(text, `已复制 ${cards.length} 道题面`);
    });

    $("btnCloseDrawer").addEventListener("click", closeDrawer);
    $("drawerBackdrop").addEventListener("click", closeDrawer);
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeDrawer(); });
  }

  initEvents();
  loadSummary("auto");
})();
