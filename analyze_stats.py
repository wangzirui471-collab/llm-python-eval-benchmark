# -*- coding: utf-8 -*-
"""统计分析：Wilson 区间、McNemar 精确检验、Cochran Q、Holm 校正、Bootstrap 排名、
单题剔除、权重敏感性、难度与题项区分度。结果写入 reports/05_统计分析与稳健性报告.md 与 JSON。"""
from __future__ import annotations
import itertools, json, math, os, sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
REP = ROOT / "reports"
DATA = REP / "data"
DATA.mkdir(parents=True, exist_ok=True)

summary = json.loads(Path("outputs/eval_summary.json").read_text(encoding="utf-8"))
metrics_path = Path("paper_figures/paper_metrics.json")
models_meta = {m["id"]: m for m in summary["models"]}
# display order as paper (pass_rate desc, composite desc)
if metrics_path.is_file():
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    ORDER = [m["id"] for m in sorted(metrics["models"], key=lambda x: (-x["pass_rate"], -x["composite"], x["id"]))]
    DISPLAY = {m["id"]: m["display"] for m in metrics["models"]}
else:
    ORDER = [m["id"] for m in summary["models"]]
    DISPLAY = {m["id"]: m["label"] for m in summary["models"]}
questions = summary["questions"]
matrix = summary["matrix"]
QIDS = [q["id"] for q in questions]
CAT = {q["id"]: q["category"] for q in questions}
DIFF = {q["id"]: q["difficulty"] for q in questions}
MODELS = ORDER

# binary X[model, question]
X = np.array([[1 if matrix[q][mid]["status"] == "pass" else 0 for q in QIDS] for mid in MODELS], dtype=int)
# stage matrices
EDGE = np.array([[1 if matrix[q][mid]["edge_ok"] else 0 for q in QIDS] for mid in MODELS], dtype=int)
PERF = np.array([[1 if matrix[q][mid]["perf_ok"] else 0 for q in QIDS] for mid in MODELS], dtype=int)


def wilson(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if n == 0:
        return (0.0, 100.0)
    p = k / n
    den = 1 + z * z / n
    center = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return ((center - half) * 100, (center + half) * 100)


def binom_two_sided(k: int, n: int) -> float:
    if n == 0:
        return 1.0
    k = min(k, n - k)
    tail = sum(math.comb(n, i) for i in range(k + 1)) * (0.5 ** n)
    return min(1.0, 2 * tail)


def gammaincc(a: float, x: float) -> float:
    """Regularized upper incomplete gamma Q(a,x), Numerical Recipes style."""
    if x <= 0:
        return 1.0
    if x < a + 1:
        # series for P
        ap = a
        summ = 1.0 / a
        term = summ
        for _ in range(10000):
            ap += 1
            term *= x / ap
            summ += term
            if abs(term) < abs(summ) * 1e-15:
                break
        p = summ * math.exp(-x + a * math.log(x) - math.lgamma(a))
        return max(0.0, min(1.0, 1.0 - p))
    # continued fraction for Q
    tiny = 1e-300
    b = x + 1 - a
    c = 1 / tiny
    d = 1 / b
    h = d
    for i in range(1, 10000):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        if abs(d) < tiny:
            d = tiny
        c = b + an / c
        if abs(c) < tiny:
            c = tiny
        d = 1 / d
        delta = d * c
        h *= delta
        if abs(delta - 1) < 1e-15:
            break
    q = math.exp(-x + a * math.log(x) - math.lgamma(a)) * h
    return max(0.0, min(1.0, q))


def chi2_sf(x: float, df: int) -> float:
    return gammaincc(df / 2.0, x / 2.0)


def holm(pvals: dict) -> dict:
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    m = len(items)
    out = {}
    running = 0.0
    for i, (k, p) in enumerate(items):
        adj = min(1.0, p * (m - i))
        running = max(running, adj)
        out[k] = running
    return out


out: dict = {"models": {}, "questions": {}}

# 1) Wilson CI
for mi, mid in enumerate(MODELS):
    k = int(X[mi].sum())
    lo, hi = wilson(k, len(QIDS))
    m = models_meta[mid]
    mtr = next(x for x in metrics["models"] if x["id"] == mid) if metrics_path.is_file() else None
    out["models"][mid] = {
        "display": DISPLAY[mid], "passed": k, "total": len(QIDS),
        "pass_rate": round(k / len(QIDS) * 100, 1), "wilson_lo": round(lo, 2), "wilson_hi": round(hi, 2),
        "avg_latency_s": m.get("avg_latency_s"), "total_time_s": m.get("total_time_s"),
        "avg_time_per_q_s": m.get("avg_time_per_q_s"),
        "composite": mtr["composite"] if mtr else None,
        "composite_raw": mtr["composite_raw"] if mtr else None,
        "dims_raw": mtr["dims_raw"] if mtr else None,
        "by_difficulty": m.get("by_difficulty"), "error_counts": m.get("error_counts"),
    }

# 2) Pairwise McNemar exact
pairs = list(itertools.combinations(range(len(MODELS)), 2))
pair_records = []
pair_p = {}
for i, j in pairs:
    b = int(((X[i] == 1) & (X[j] == 0)).sum())  # i pass, j fail
    c = int(((X[i] == 0) & (X[j] == 1)).sum())
    p = binom_two_sided(min(b, c), b + c) if (b + c) > 0 else 1.0
    key = f"{MODELS[i]}|{MODELS[j]}"
    pair_p[key] = p
    pair_records.append({"a": MODELS[i], "b": MODELS[j], "a_only": b, "b_only": c, "discordant": b + c,
                         "p_exact": p})
adj = holm(pair_p)
for rec in pair_records:
    rec["p_holm"] = adj[f"{rec['a']}|{rec['b']}"]
    rec["significant_0.05"] = bool(rec["p_holm"] < 0.05)
out["mcnemar"] = pair_records
out["mcnemar_significant"] = [r for r in pair_records if r["significant_0.05"]]
out["mcnemar_min_p"] = min(pair_records, key=lambda r: r["p_exact"])

# 3) Cochran Q (40 questions as paired blocks, 8 models as groups/treatments)
k = len(MODELS)
n = len(QIDS)
T_model = X.sum(axis=1)     # model totals (length k=8)
b_question = X.sum(axis=0)  # question pass counts (length n=40)
Qstat = (k - 1) * (k * int((T_model ** 2).sum()) - int(T_model.sum()) ** 2) / (
    k * int(b_question.sum()) - int((b_question ** 2).sum())
)
df = k - 1
pQ = chi2_sf(Qstat, df)


def cochran_q_exact_permutation(mat: np.ndarray) -> tuple[float, int, int]:
    """题内精确置换检验：固定每题失败组数 k_i，在每道分歧题内对模型等可能分配失败，
    逐题合并排序后的失败计数向量，以失败数平方和不小于观测值的排列占比求精确尾概率。"""
    k_groups = mat.shape[0]
    fail_mat = 1 - mat
    obs_fail = fail_mat.sum(axis=1)
    obs_sq = int((obs_fail ** 2).sum())
    fail_per_q = [int(c) for c in fail_mat.sum(axis=0) if 0 < int(c) < k_groups]
    dist: dict[tuple[int, ...], int] = {tuple([0] * k_groups): 1}
    total_perms = 1
    for ki in fail_per_q:
        combos = list(itertools.combinations(range(k_groups), ki))
        total_perms *= len(combos)
        next_dist: dict[tuple[int, ...], int] = {}
        for state, cnt in dist.items():
            for idxs in combos:
                arr = list(state)
                for pos in idxs:
                    arr[pos] += 1
                key = tuple(sorted(arr))
                next_dist[key] = next_dist.get(key, 0) + cnt
        dist = next_dist
    ge_perms = sum(cnt for state, cnt in dist.items() if sum(v * v for v in state) >= obs_sq)
    return ge_perms / total_perms, ge_perms, total_perms


pQ_exact, exact_ge, exact_total = cochran_q_exact_permutation(X)
out["cochran_q"] = {
    "Q": round(Qstat, 4),
    "df": df,
    "p": pQ,
    "p_chi2_approx": round(pQ, 4),
    "p_exact_perm": round(pQ_exact, 4),
    "p_exact_perm_raw": pQ_exact,
    "exact_perm_ge_count": exact_ge,
    "exact_perm_total_count": exact_total,
    "significant_0.05": bool(pQ_exact < 0.05),
    "T_model_counts": {MODELS[j]: int(T_model[j]) for j in range(k)},
    "b_question_counts": {QIDS[i]: int(b_question[i]) for i in range(n)},
    "T_question_counts": {QIDS[i]: int(b_question[i]) for i in range(n)},
    "correction_note": "2026-12-18 线上网页先更正、2026-12-20 全仓脚本与文档同步更正（历史误算值 56.55 系颠倒配对单位与组别所致，已更正）。",
}
# Friedman equivalent check
# 4) Bootstrap (resample 40 questions with replacement, 10,000)
rng = np.random.default_rng(20261216)
B = 10000
boot_counts = np.zeros((B, k), dtype=int)
boot_composite = np.zeros((B, k), dtype=float)
# Precompute question-level dims for composite: category indicators & edge/perf
qcat = [CAT[q] for q in QIDS]
cats = ["Algorithm", "BugFix", "Engineering", "Adversarial"]
cat_idx = np.array([[1 if qcat[q] == c else 0 for c in cats] for q in range(n)], dtype=float)  # n x 4
avg_t = np.array([models_meta[mid]["total_time_s"] / 40.0 for mid in MODELS], dtype=float)
min_t = avg_t.min()
E_score = min_t / avg_t * 100.0
weights6 = np.array([0.20, 0.20, 0.20, 0.20, 0.12, 0.08])

for b in range(B):
    # 关键：对全部模型使用同一组重抽样题目索引 idx，保留模型间题目配对结构
    idx = rng.integers(0, n, n)
    counts = X[:, idx].sum(axis=1)
    boot_counts[b] = counts
    # category rates on resampled items（同一 idx）
    cat_rates = np.zeros((k, 4))
    for ci in range(4):
        mask = cat_idx[idx, ci] == 1
        den = mask.sum()
        if den > 0:
            cat_rates[:, ci] = X[:, idx][:, mask].sum(axis=1) / den * 100.0
        else:
            cat_rates[:, ci] = 0
    robust = 0.5 * EDGE[:, idx].sum(axis=1) / n * 100.0 + 0.5 * PERF[:, idx].sum(axis=1) / n * 100.0
    S = 0.20 * cat_rates.sum(axis=1) + 0.12 * robust + 0.08 * E_score
    boot_composite[b] = S

# ranks by pass count (average rank for ties)
def ranks_from_scores(scores: np.ndarray, descending: bool = True) -> np.ndarray:
    """scores shape (B,k) -> average ranks (1=best)."""
    Bn, kn = scores.shape
    ranks = np.zeros_like(scores, dtype=float)
    if descending:
        s = -scores
    else:
        s = scores
    order = np.argsort(s, axis=1, kind="mergesort")
    for b in range(Bn):
        vals = s[b, order[b]]
        r = 1
        pos = 0
        while pos < kn:
            end = pos + 1
            while end < kn and vals[end] == vals[pos]:
                end += 1
            avg_rank = (pos + 1 + end) / 2.0
            ranks[b, order[b][pos:end]] = avg_rank
            pos = end
    return ranks

boot_rank_pass = ranks_from_scores(boot_counts.astype(float))
boot_rank_comp = ranks_from_scores(boot_composite)
boot_summary = {}
for mi, mid in enumerate(MODELS):
    boot_summary[mid] = {
        "display": DISPLAY[mid],
        "pass_rate_ci_boot_lo": round(float(np.percentile(boot_counts[:, mi] / n * 100, 2.5)), 2),
        "pass_rate_ci_boot_hi": round(float(np.percentile(boot_counts[:, mi] / n * 100, 97.5)), 2),
        "prob_rank1_pass": round(float((boot_rank_pass[:, mi] == 1).mean()), 4),
        "prob_any_first_pass": round(float((boot_rank_pass[:, mi] <= 1.5).mean()), 4),
        "prob_top3_pass": round(float((boot_rank_pass[:, mi] <= 3).mean()), 4),
        "mean_rank_pass": round(float(boot_rank_pass[:, mi].mean()), 3),
        "rank_pass_ci_lo": round(float(np.percentile(boot_rank_pass[:, mi], 2.5)), 2),
        "rank_pass_ci_hi": round(float(np.percentile(boot_rank_pass[:, mi], 97.5)), 2),
        "prob_rank1_composite": round(float((boot_rank_comp[:, mi] == 1).mean()), 4),
        "prob_any_first_composite": round(float((boot_rank_comp[:, mi] <= 1.5).mean()), 4),
        "prob_top3_composite": round(float((boot_rank_comp[:, mi] <= 3).mean()), 4),
        "mean_rank_composite": round(float(boot_rank_comp[:, mi].mean()), 3),
        "rank_composite_ci_lo": round(float(np.percentile(boot_rank_comp[:, mi], 2.5)), 2),
        "rank_composite_ci_hi": round(float(np.percentile(boot_rank_comp[:, mi], 97.5)), 2),
        "composite_boot_lo": round(float(np.percentile(boot_composite[:, mi], 2.5)), 2),
        "composite_boot_hi": round(float(np.percentile(boot_composite[:, mi], 97.5)), 64),
    }
out["bootstrap"] = {"B": B, "seed": 20261216, "paired_by_question": True,
                    "design": "每一轮对40道题有放回抽取索引idx；同一idx同时应用于8个模型的通过率、类别通过率与边界/性能矩阵，保持模型间题目配对；效率维E为整轮汇总值，不随题项重抽样变化。",
                    "models": boot_summary}

# 5) Leave-one-question-out
loo = []
nominal_rank_pass = ranks_from_scores(X.sum(axis=1).astype(float).reshape(1, -1))[0]
nominal_rank_comp = ranks_from_scores(np.array([[next(x for x in metrics["models"] if x["id"] == mid)["composite_raw"] for mid in MODELS]]))[0] if metrics_path.is_file() else None
for hi, qid in enumerate(QIDS):
    keep = [i for i in range(n) if i != hi]
    counts = X[:, keep].sum(axis=1)
    # pass-rate rank: use pass rate primary then composite? For LOO rank report purely pass rate (avg ranks ties)
    rank_pass = ranks_from_scores(counts.astype(float).reshape(1, -1))[0]
    rec = {"held_out": qid, "pass_counts": {MODELS[mi]: int(counts[mi]) for mi in range(k)},
           "pass_rate_rank_tie_avg": {MODELS[mi]: float(rank_pass[mi]) for mi in range(k)}}
    if metrics_path.is_file():
        cat_rates = np.zeros((k, 4))
        for ci, c in enumerate(cats):
            idxs = [i for i in keep if CAT[QIDS[i]] == c]
            cat_rates[:, ci] = X[:, idxs].sum(axis=1) / len(idxs) * 100.0 if idxs else 0
        robust = 0.5 * EDGE[:, keep].sum(axis=1) / len(keep) * 100.0 + 0.5 * PERF[:, keep].sum(axis=1) / len(keep) * 100.0
        S = 0.20 * cat_rates.sum(axis=1) + 0.12 * robust + 0.08 * E_score
        rank_comp = ranks_from_scores(S.reshape(1, -1))[0]
        rec["composite"] = {MODELS[mi]: round(float(S[mi]), 4) for mi in range(k)}
        rec["composite_rank_tie_avg"] = {MODELS[mi]: float(rank_comp[mi]) for mi in range(k)}
        rec["top_model"] = MODELS[int(np.argmax(S))]
    loo.append(rec)
out["loo"] = loo
# summary per model
loo_sum = {}
for mi, mid in enumerate(MODELS):
    rp = [r["pass_rate_rank_tie_avg"][mid] for r in loo]
    rc = [r["composite_rank_tie_avg"][mid] for r in loo if "composite_rank_tie_avg" in r]
    loo_sum[mid] = {
        "pass_rank_min": min(rp), "pass_rank_max": max(rp),
        "comp_rank_min": min(rc) if rc else None, "comp_rank_max": max(rc) if rc else None,
        "top_pass_when_held_out": sorted({r["held_out"] for r in loo if r["pass_rate_rank_tie_avg"][mid] == min(r["pass_rate_rank_tie_avg"].values())}),
    }
out["loo_summary"] = loo_sum
# which questions are pivotal: removing them changes #1? (best rank shared by >1 model)
out["loo_pivotal"] = []
for r in loo:
    vals = r["pass_rate_rank_tie_avg"].values()
    best = min(vals)
    best_models = [m for m, v in r["pass_rate_rank_tie_avg"].items() if v == best]
    if len(best_models) > 1 or r["held_out"] in ("BUG_08",):
        out["loo_pivotal"].append({"held_out": r["held_out"], "pass_rank1_models": best_models,
                                   "composite_top": r.get("top_model")})

# 6) Weight sensitivity
if metrics_path.is_file():
    dim_names = ["algorithm", "bugfix", "engineering", "adversarial", "robust", "speed"]
    D = np.array([[next(x for x in metrics["models"] if x["id"] == mid)["dims_raw"][d] for d in dim_names] for mid in MODELS], dtype=float)
    scenarios = {
        "论文基准权重 0.20×4+0.12+0.08": np.array([0.20, 0.20, 0.20, 0.20, 0.12, 0.08]),
        "六维等权 1/6": np.array([1/6]*6),
        "四类等权 + 稳健0.15 + 效率0.05": np.array([0.20, 0.20, 0.20, 0.20, 0.15, 0.05]),
        "不计用时（效率权重0）": np.array([0.21, 0.21, 0.21, 0.21, 0.16, 0.0]),
        "强化稳健性（0.20+0.08）": np.array([0.18, 0.18, 0.18, 0.18, 0.20, 0.08]),
        "仅类别通过率（四类各0.25）": np.array([0.25, 0.25, 0.25, 0.25, 0.0, 0.0]),
    }
    scen_out = {}
    for name, w in scenarios.items():
        S = D @ w
        order = sorted(range(k), key=lambda i: (-S[i], MODELS[i]))
        ranks = ranks_from_scores(S.reshape(1, -1))[0]
        scen_out[name] = {
            "weights": [round(float(x), 4) for x in w],
            "scores": {MODELS[i]: round(float(S[i]), 3) for i in range(k)},
            "ranking": [DISPLAY[MODELS[i]] for i in order],
            "ranks": {MODELS[i]: float(ranks[i]) for i in range(k)},
        }
    # Monte Carlo Dirichlet: local alpha = nominal * 30; global alpha = ones
    rngw = np.random.default_rng(20261217)
    def mc_weights(alpha: np.ndarray, n_draws: int = 10000):
        W = rngw.dirichlet(alpha, size=n_draws)
        S = W @ D.T  # n_draws x k
        R = ranks_from_scores(S)
        res = {}
        nominal_order = list(np.argsort(-(D @ weights6)))
        for i, mid in enumerate(MODELS):
            res[mid] = {
                "display": DISPLAY[mid],
                "prob_rank1": round(float((R[:, i] == 1).mean()), 4),
                "prob_top3": round(float((R[:, i] <= 3).mean()), 4),
                "mean_rank": round(float(R[:, i].mean()), 3),
                "rank_ci_lo": round(float(np.percentile(R[:, i], 2.5)), 2),
                "rank_ci_hi": round(float(np.percentile(R[:, i], 97.5)), 2),
                "score_ci_lo": round(float(np.percentile(S[:, i], 2.5)), 2),
                "score_ci_hi": round(float(np.percentile(S[:, i], 97.5)), 2),
                "nominal_rank": int(nominal_order.index(i) + 1),
            }
        # probability nominal adjacent order held? record pairwise P(S_i > S_j) for all pairs
        pair_prob = {}
        for i, j in itertools.combinations(range(k), 2):
            pair_prob[f"{MODELS[i]}|{MODELS[j]}"] = round(float((S[:, i] > S[:, j]).mean()), 4)
        return {"models": res, "pair_prob_i_gt_j": pair_prob}
    out["weight_scenarios"] = scen_out
    out["weight_mc_local"] = mc_weights(weights6 * 30.0)
    out["weight_mc_global"] = mc_weights(np.ones(6))
    out["nominal_composite"] = {MODELS[i]: round(float(D[i] @ weights6), 3) for i in range(k)}

# 7) Difficulty, item difficulty/discrimination, reliability
diff_stats = {}
for d in ["Hard", "Extreme"]:
    idxs = [i for i in range(n) if DIFF[QIDS[i]] == d]
    tot = int(X[:, idxs].sum())
    diff_stats[d] = {
        "n_questions": len(idxs), "passed": tot, "total": int(k * len(idxs)),
        "pass_rate": round(tot / (k * len(idxs)) * 100, 2),
        "by_model": {MODELS[mi]: round(float(X[mi, idxs].mean() * 100), 1) for mi in range(k)},
    }
out["difficulty"] = diff_stats
# Item stats
item_rows = []
tot_scores = X.sum(axis=1).astype(float)  # across models (0..40)
# item minus total correlation (corrected point-biserial across 8 models)
for qi, qid in enumerate(QIDS):
    col = X[:, qi].astype(float)
    p = col.mean()
    rest = tot_scores - col
    if col.std() == 0 or rest.std() == 0:
        r_it = float("nan")
    else:
        r_it = float(np.corrcoef(col, rest)[0, 1])
    item_rows.append({
        "id": qid, "category": CAT[qid], "difficulty": DIFF[qid], "passed_models": int(col.sum()),
        "pass_rate": round(float(p * 100), 1), "discrimination_rit": None if math.isnan(r_it) else round(r_it, 3),
    })
out["items"] = item_rows
# KR-20 across 40 items, units = 8 models
item_p = X.mean(axis=0)
var_total = tot_scores.var(ddof=1)
kr20 = (n / (n - 1)) * (1 - float((item_p * (1 - item_p)).sum()) / var_total) if var_total > 0 else None
# split-half? odd-even Spearman-Brown
odd = X[:, 0::2].sum(axis=1); even = X[:, 1::2].sum(axis=1)
if odd.std() > 0 and even.std() > 0:
    r_half = float(np.corrcoef(odd, even)[0, 1])
    sb = 2 * r_half / (1 + r_half)
else:
    r_half = None; sb = None
out["reliability"] = {"kr20": round(kr20, 3) if kr20 is not None else None,
                      "odd_even_r": round(r_half, 3) if r_half is not None else None,
                      "spearman_brown": round(sb, 3) if sb is not None else None,
                      "note": "KR-20 以 8 个模型为被试、40 题为题项，仅作内部一致性参考，样本量小。"}
# BUG_08 removal effect explicit
bi = QIDS.index("BUG_08")
keep = [i for i in range(n) if i != bi]
out["without_bug08"] = {MODELS[mi]: {"passed": int(X[mi, keep].sum()), "rate": round(float(X[mi, keep].mean() * 100), 1)} for mi in range(k)}

# write JSON
(DATA / "stats_analysis.json").write_text(json.dumps(out, ensure_ascii=False, indent=2, default=lambda o: float(o) if isinstance(o, (np.floating,)) else int(o) if isinstance(o, np.integer) else str(o)), encoding="utf-8")

# ---------------- Markdown report ----------------
L = []
L.append("# 05 统计分析与稳健性检验报告\n")
L.append("> 口径说明：以 8 个模型 × 40 道题为观测矩阵，`pass`=1，其余状态（partial/fail）=0；主分析使用整体 Pass@1。以下检验把 40 道题视为重抽样的题项单位，结论仅适用于本基准题的模型比较，不等同于从真实任务总体随机抽样；40 题样本量小，区间估计与检验功效有限。\n")
L.append("## 1 各模型通过率与 Wilson 95% 置信区间\n")
L.append("| 模型 | 通过/总数 | Pass@1/% | Wilson 95%CI/% | Bootstrap 95%CI/% | 综合得分 |")
L.append("| :--- | :---: | ---: | :---: | :---: | ---: |")
for mid in MODELS:
    r = out["models"][mid]; bs = boot_summary[mid]
    L.append(f"| {r['display']} | {r['passed']}/{r['total']} | {r['pass_rate']:.1f} | [{r['wilson_lo']:.2f}, {r['wilson_hi']:.2f}] | [{bs['pass_rate_ci_boot_lo']:.2f}, {bs['pass_rate_ci_boot_hi']:.2f}] | {r['composite']:.2f} |")
L.append("\n注：Wilson 区间按二项比例公式；Bootstrap 区间为对 40 道题有放回重抽样 10,000 次（固定随机种子 20261216）所得 2.5%–97.5% 分位。区间较宽反映 40 题样本下的抽样不确定性，模型间 1 题差距（2.5 个百分点）通常不具统计显著性。\n")

L.append("## 2 配对 McNemar 精确检验与 Cochran Q 检验\n")
L.append(f"- **Cochran Q 检验**（以 40 道题为配对单位、8 个模型为组别）：Q = {out['cochran_q']['Q']:.4f}，df = {out['cochran_q']['df']}，卡方近似 p ≈ {out['cochran_q']['p']:.4f}，题内精确置换 p = {out['cochran_q']['p_exact_perm_raw']:.4f}。")
if out['cochran_q']['p_exact_perm_raw'] >= 0.05:
    L.append("- 结论：在 0.05 显著性水平下未检出组间总体差异（这不代表各组等效）；受限于 40 题且大部分题全员通过（29/40），检验功效有限。")
else:
    L.append("- 结论：在 0.05 显著性水平下检出模型间整体通过模式存在差异。")
L.append("- 更正记录：2026-12-18 线上网页先更正、2026-12-20 全仓脚本与文档同步更正（原误算值 56.55 系颠倒配对单位与组别所致，已更正）。")
L.append(f"- **McNemar 精确检验**：28 个模型对，仅对不一致对数 (b,c) 进行双侧精确二项检验，并用 Holm 法控制族错误率。最小原始 p 值出现在 {DISPLAY[out['mcnemar_min_p']['a']]} vs {DISPLAY[out['mcnemar_min_p']['b']]}（不一致对 {out['mcnemar_min_p']['a_only']}/{out['mcnemar_min_p']['b_only']}，p={out['mcnemar_min_p']['p_exact']:.4g}，Holm p={out['mcnemar_min_p']['p_holm']:.4g}）。")
if out["mcnemar_significant"]:
    for r in out["mcnemar_significant"]:
        L.append(f"  - 显著：{DISPLAY[r['a']]} vs {DISPLAY[r['b']]}：仅前者过 {r['a_only']} 题、仅后者过 {r['b_only']} 题，p_exact={r['p_exact']:.4g}，p_Holm={r['p_holm']:.4g}")
else:
    L.append("- **Holm 校正后没有任何模型对达到 p<0.05**。即本数据不足以宣称任意两个模型之间的通过率差异具有统计显著性，尤其相邻名次间常仅相差 1–2 题。")
L.append("\n<details><summary>全部 28 个模型对 McNemar 检验明细</summary>\n")
L.append("| 模型 A | 模型 B | 仅 A 过 | 仅 B 过 | 不一致对 | p（精确） | p（Holm） |")
L.append("| :--- | :--- | :---: | :---: | :---: | ---: | ---: |")
for r in pair_records:
    L.append(f"| {DISPLAY[r['a']]} | {DISPLAY[r['b']]} | {r['a_only']} | {r['b_only']} | {r['discordant']} | {r['p_exact']:.4g} | {r['p_holm']:.4g} |")
L.append("\n</details>\n")

L.append("## 3 Bootstrap 排名不确定性（10,000 次重抽样）\n")
L.append("| 模型 | 按通过率独占第1 | 按通过率并列/独占第1 | P(前3) | 平均名次 [95%CI] | 按综合得分独占第1 | 按综合得分并列/独占第1 | P(前3) | 平均名次 [95%CI] |")
L.append("| :--- | ---: | ---: | ---: | :---: | ---: | ---: | ---: | :---: |")
for mid in MODELS:
    b = boot_summary[mid]
    L.append(f"| {b['display']} | {b['prob_rank1_pass']*100:.1f}% | {b['prob_any_first_pass']*100:.1f}% | {b['prob_top3_pass']*100:.1f}% | {b['mean_rank_pass']:.2f} [{b['rank_pass_ci_lo']:.1f}, {b['rank_pass_ci_hi']:.1f}] | {b['prob_rank1_composite']*100:.1f}% | {b['prob_any_first_composite']*100:.1f}% | {b['prob_top3_composite']*100:.1f}% | {b['mean_rank_composite']:.2f} [{b['rank_composite_ci_lo']:.1f}, {b['rank_composite_ci_hi']:.1f}] |")
L.append("\n注：按通过率重抽样时以题为单位、并列取平均名次。由于 GPT-6.3 Astra 在全部 40 题均通过，任何重抽样题集上它都不会失败，因此其余模型只能在“未抽中其失败题”时与 GPT 并列第一，无法独占第一；剔除 BUG_08 后 Gemini 与 GPT 并列第一。按综合得分重抽样时将类别通过率、边界/性能达标率一并按重抽样题集重算，效率维 E 不变（用时为整轮汇总，无法按题重抽）。Bootstrap 对 8 个模型使用同一组重抽样题目索引（paired_by_question=true），未破坏模型与题目的对应关系。综合得分的 Bootstrap 区间仅反映题项抽样不确定性。\n")

L.append("## 4 单题剔除（Leave-One-Question-Out）敏感性\n")
L.append("去除任意 1 题后重新计算各项指标：\n")
L.append("| 模型 | 通过率名次范围（39题） | 综合得分名次范围（39题） | 是否曾在 n=39 时并列第1（通过率） |")
L.append("| :--- | :---: | :---: | :---: |")
for mid in MODELS:
    s = loo_sum[mid]
    tie1 = any(mid in r["pass_rank1_models"] for r in out["loo_pivotal"])
    L.append(f"| {DISPLAY[mid]} | {s['pass_rank_min']:.1f}–{s['pass_rank_max']:.1f} | {s['comp_rank_min']:.1f}–{s['comp_rank_max']:.1f} | {'是' if tie1 else '否'} |")
L.append(f"\n关键单题：BUG_08 被 6 个模型未通过；剔除 BUG_08 后通过情况变为 " + "，".join(f"{DISPLAY[mid]} {out['without_bug08'][mid]['passed']}/39（{out['without_bug08'][mid]['rate']:.1f}%）" for mid in MODELS) + "。")
L.append("仅剔除 BUG_08 一题，Gemini 4 Neon 即与 GPT-6.3 Astra 同为 39/39 并列第 1（综合得分口径下 Gemini 反以 1 名领先，因效率维权重不变），说明第 1、2 名在通过率上的差距完全由单题 BUG_08 承载，不应据此宣称显著优劣。\n")

if metrics_path.is_file():
    L.append("## 5 评分权重敏感性分析\n")
    L.append("平衡加权综合得分 `S = 0.20×四类通过率 + 0.12×稳健性 + 0.08×效率` 中，权重改变会如何影响排名：\n")
    L.append("| 权重情景 | 第 1 名 | 第 2 名 | 第 3 名 | 末位模型 | 名次序列（前→后） |")
    L.append("| :--- | :--- | :--- | :--- | :--- | :--- |")
    for name, sc in out["weight_scenarios"].items():
        rk = sc["ranking"]
        L.append(f"| {name} | {rk[0]} | {rk[1]} | {rk[2]} | {rk[-1]} | {' > '.join(x.replace('DeepSeek-V4.1-Flash','DeepSeek') for x in rk)} |")
    L.append("\n### 5.1 局部与全局权重扰动 Monte Carlo（10,000 次）\n")
    L.append("| 模型 | 基准名次 | 局部扰动平均名次 [95%CI] | 局部 P(第1) | 全局扰动平均名次 [95%CI] | 全局 P(第1) |")
    L.append("| :--- | :---: | :---: | ---: | :---: | ---: |")
    for mid in MODELS:
        lo = out["weight_mc_local"]["models"][mid]; gl = out["weight_mc_global"]["models"][mid]
        L.append(f"| {DISPLAY[mid]} | {lo['nominal_rank']} | {lo['mean_rank']:.2f} [{lo['rank_ci_lo']:.1f}, {lo['rank_ci_hi']:.1f}] | {lo['prob_rank1']*100:.1f}% | {gl['mean_rank']:.2f} [{gl['rank_ci_lo']:.1f}, {gl['rank_ci_hi']:.1f}] | {gl['prob_rank1']*100:.1f}% |")
    L.append("\n注：局部扰动为 Dirichlet(30×基准权重)，权重相对变化适中；全局扰动为 Dirichlet(1,…,1)，即单纯形上均匀取权。基准权重下 GPT-6.3 Astra（98.06）仅领先 Gemini 4 Neon（97.85）0.21 分；将效率权重提高到六维等权（1/6）时 Gemini 反超（98.12 vs 95.96），不计效率或仅按类别通过率时 GPT 第一且差距扩大。中后段相邻模型（MiniMax/Kimi/Hunyuan/DeepSeek，GLM/Step）分差均小于 1 分，权重或单题变动即可交换名次，故**不得将综合得分视为唯一排序依据**。\n")
    L.append("各情景完整得分：\n")
    for name, sc in out["weight_scenarios"].items():
        L.append(f"- **{name}**：" + "，".join(f"{DISPLAY[m]} {sc['scores'][m]:.2f}" for m in sorted(sc["scores"], key=lambda x: -sc["scores"][x])))
    L.append("")

L.append("## 6 难度、题项区分度与内部一致性\n")
L.append("| 难度 | 题数 | 通过/总作答 | 平均通过率/% | 各模型通过率/% |")
L.append("| :--- | :---: | :---: | ---: | :--- |")
for d, r in diff_stats.items():
    L.append(f"| {d} | {r['n_questions']} | {r['passed']}/{r['total']} | {r['pass_rate']:.2f} | " + "，".join(f"{DISPLAY[m]} {r['by_model'][m]:.1f}" for m in MODELS) + " |")
L.append(f"\n- 难度区分度：Hard 与 Extreme 平均通过率差仅 {diff_stats['Hard']['pass_rate'] - diff_stats['Extreme']['pass_rate']:.2f} 个百分点，说明难度标签区分度弱，需扩充中等难度题与更大样本。")
L.append("- 题项统计（8 模型）：29 题通过率 100%（天花板效应），11 题存在分歧；题项通过率与校正题总相关（点二列 r_it）用于区分度初筛：\n")
L.append("| 题号 | 类别 | 难度 | 通过模型数/8 | 通过率/% | 校正题总相关 r_it |")
L.append("| :--- | :--- | :---: | :---: | ---: | ---: |")
for r in item_rows:
    if r["passed_models"] < 8:
        L.append(f"| {r['id']} | {r['category']} | {r['difficulty']} | {r['passed_models']} | {r['pass_rate']:.1f} | {r['discrimination_rit'] if r['discrimination_rit'] is not None else 'N/A'} |")
L.append("\n（其余 29 题全部模型通过，r_it 无定义，未列出；完整 JSON 见 `reports/data/stats_analysis.json`。）")
L.append(f"- 内部一致性：KR-20 = {out['reliability']['kr20']}，奇偶折半相关 r = {out['reliability']['odd_even_r']}，Spearman-Brown 校正 = {out['reliability']['spearman_brown']}（仅作参考，样本为 8 个模型）。\n")

(REP / "05_统计分析与稳健性报告.md").write_text("\n".join(L), encoding="utf-8")
print("written reports/05_统计分析与稳健性报告.md")
print("Cochran Q", round(Qstat, 4), "df", df, "p_chi2", round(pQ, 6), "p_exact_perm", round(pQ_exact, 6))
print("min mcnemar", out["mcnemar_min_p"])
print("bootstrap rank1 pass", [(DISPLAY[m], boot_summary[m]["prob_rank1_pass"]) for m in MODELS])
print("KR20", out["reliability"])
