# -*- coding: utf-8 -*-
"""11 模型统一口径统计分析：
- 先自证原 8 模型子矩阵 Cochran Q = 11.1481、卡方近似 p ≈ 0.1323；
- 再对 11 模型 × 40 题（440 份作答）计算：
  Wilson 95% 置信区间、55 对 McNemar 精确检验与 Holm 校正、
  Cochran Q（df=10，卡方近似 + 500,000 次题内置换检验）、
  10,000 次配对题项 Bootstrap 排名区间与头名概率、
  单题剔除、6 种权重情景、局部/全局 Dirichlet 扰动、难度与题项区分度。
结果写入 reports/data/stats_analysis.json 与 reports/05_统计分析与稳健性报告.md，
并将统计摘要回填 outputs/eval_summary.json 供展示网站直接读取。
"""
from __future__ import annotations

import itertools
import json
import math
import os
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
REP = ROOT / "reports"
DATA = REP / "data"
DATA.mkdir(parents=True, exist_ok=True)

summary_path = Path("outputs/eval_summary.json")
summary = json.loads(summary_path.read_text(encoding="utf-8"))
metrics_path = Path("paper_figures/paper_metrics.json")
metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
models_meta = {m["id"]: m for m in summary["models"]}

ORDER = [m["id"] for m in sorted(metrics["models"], key=lambda x: (-x["pass_rate"], -x["composite"], x["id"]))]
DISPLAY = {m["id"]: m["display"] for m in metrics["models"]}
questions = summary["questions"]
matrix = summary["matrix"]
QIDS = [q["id"] for q in questions]
CAT = {q["id"]: q["category"] for q in questions}
DIFF = {q["id"]: q["difficulty"] for q in questions}
MODELS = ORDER

k = len(MODELS)
n = len(QIDS)

X = np.array([[1 if matrix[q][mid]["status"] == "pass" else 0 for q in QIDS] for mid in MODELS], dtype=int)
BASIC = np.array([[1 if matrix[q][mid]["basic_ok"] else 0 for q in QIDS] for mid in MODELS], dtype=int)
EDGE = np.array([[1 if matrix[q][mid]["edge_ok"] else 0 for q in QIDS] for mid in MODELS], dtype=int)
PERF = np.array([[1 if matrix[q][mid]["perf_ok"] else 0 for q in QIDS] for mid in MODELS], dtype=int)
FUNC = (BASIC & EDGE).astype(int)


def wilson(pass_cnt: int, total_cnt: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if total_cnt == 0:
        return (0.0, 100.0)
    p = pass_cnt / total_cnt
    den = 1 + z * z / total_cnt
    center = (p + z * z / (2 * total_cnt)) / den
    half = z * math.sqrt(p * (1 - p) / total_cnt + z * z / (4 * total_cnt * total_cnt)) / den
    return ((center - half) * 100, (center + half) * 100)


def binom_two_sided(k_val: int, n_val: int) -> float:
    if n_val == 0:
        return 1.0
    k_val = min(k_val, n_val - k_val)
    tail = sum(math.comb(n_val, i) for i in range(k_val + 1)) * (0.5 ** n_val)
    return min(1.0, 2 * tail)


def gammaincc(a: float, x: float) -> float:
    if x <= 0:
        return 1.0
    if x < a + 1:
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


def chi2_sf(x: float, df_val: int) -> float:
    return gammaincc(df_val / 2.0, x / 2.0)


def holm(pvals: dict[str, float]) -> dict[str, float]:
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    m = len(items)
    out_map = {}
    running = 0.0
    for i, (key, p) in enumerate(items):
        adj = min(1.0, p * (m - i))
        running = max(running, adj)
        out_map[key] = running
    return out_map


def calc_cochran_q(mat: np.ndarray) -> tuple[float, int, float]:
    km, _ = mat.shape
    T_model = mat.sum(axis=1)
    b_question = mat.sum(axis=0)
    denom = km * int(b_question.sum()) - int((b_question ** 2).sum())
    if denom == 0:
        return 0.0, km - 1, 1.0
    q_val = (km - 1) * (km * int((T_model ** 2).sum()) - int(T_model.sum()) ** 2) / denom
    df_val = km - 1
    return q_val, df_val, chi2_sf(q_val, df_val)


def cochran_q_mc_permutation(mat: np.ndarray, n_perm: int = 500000, seed: int = 20261225) -> dict:
    km, nq = mat.shape
    q_val, df_val, p_chi2 = calc_cochran_q(mat)
    L = mat.sum(axis=0).astype(np.int64)
    disc_mask = (L > 0) & (L < km)
    disc_L = L[disc_mask]
    C_disc = mat[:, disc_mask].sum(axis=1).astype(np.int64)
    obs_sum_sq = int((C_disc ** 2).sum())

    rng = np.random.default_rng(seed)
    batch_size = 50000
    ge_count = 0
    done = 0
    while done < n_perm:
        cur = min(batch_size, n_perm - done)
        counts = np.zeros((cur, km), dtype=np.int16)
        rows = np.arange(cur)[:, None]
        for lv in disc_L:
            r = rng.random((cur, km))
            idx = np.argpartition(r, int(lv), axis=1)[:, :int(lv)]
            counts[rows, idx] += 1
        sum_sq = (counts.astype(np.int32) ** 2).sum(axis=1)
        ge_count += int((sum_sq >= obs_sum_sq).sum())
        done += cur

    p_mc = ge_count / n_perm
    p_mc_plus1 = (ge_count + 1) / (n_perm + 1)
    se = math.sqrt(p_mc * (1.0 - p_mc) / n_perm)
    return {
        "k_models": int(km),
        "n_questions": int(nq),
        "total_passes": int(mat.sum()),
        "discordant_questions": int(disc_mask.sum()),
        "Q": round(q_val, 4),
        "df": int(df_val),
        "p": p_chi2,
        "p_chi2_approx": round(p_chi2, 4),
        "n_perm": n_perm,
        "seed": seed,
        "perm_ge_count": ge_count,
        "p_perm_mc": round(p_mc, 4),
        "p_perm_mc_raw": p_mc,
        "p_perm_mc_plus1": round(p_mc_plus1, 4),
        "perm_mc_se": round(se, 6),
        "significant_0.05": bool(p_mc < 0.05),
    }


# 0) 强制自证：原 8 模型子矩阵必须精确复现 Cochran Q = 11.1481、p ≈ 0.1323
ORIG8_IDS = [
    "gpt_6_3_astra_max", "gemini_4_neon_xhigh", "minimax_m4_max", "kimi_k3_1_pro",
    "hunyuan_4", "deepseek_v4_1_flash_1214_max", "glm_5_4", "step_5_max",
]
X_orig8 = np.array([[1 if matrix[q][mid]["status"] == "pass" else 0 for q in QIDS] for mid in ORIG8_IDS], dtype=int)
q8, df8, p8 = calc_cochran_q(X_orig8)
assert abs(q8 - 11.1481) < 1e-4 and abs(p8 - 0.1323) < 1e-4, f"原 8 模型复算不吻合: Q={q8}, p={p8}"
print(f"[自证通过] 原 8 模型 Cochran Q = {q8:.4f} (df={df8}), p_chi2 = {p8:.4f}")

out: dict = {
    "k_models": k,
    "n_questions": n,
    "total_responses": k * n,
    "total_passed": int(X.sum()),
    "overall_pass_rate": round(float(X.sum()) / (k * n) * 100, 2),
    "total_functional_passed": int(FUNC.sum()),
    "overall_functional_pass_rate": round(float(FUNC.sum()) / (k * n) * 100, 2),
    "orig8_verification": {"Q": round(q8, 4), "df": df8, "p_chi2_approx": round(p8, 4)},
    "models": {},
    "questions": {},
}

# 1) Wilson CI & model stats (with competition rank for ties)
pass_counts_ordered = [int(X[mi].sum()) for mi in range(k)]
comp_ranks = []
for mi in range(k):
    higher = sum(1 for c in pass_counts_ordered if c > pass_counts_ordered[mi])
    comp_ranks.append(higher + 1)

for mi, mid in enumerate(MODELS):
    pc = int(X[mi].sum())
    fc = int(FUNC[mi].sum())
    lo, hi = wilson(pc, n)
    m = models_meta[mid]
    mtr = next(x for x in metrics["models"] if x["id"] == mid)
    tie_count = pass_counts_ordered.count(pc)
    out["models"][mid] = {
        "display": DISPLAY[mid],
        "rank_pass": comp_ranks[mi],
        "is_tied_pass": tie_count > 1,
        "mode": mtr["mode"],
        "is_new": bool(mtr.get("is_new", False)),
        "passed": pc,
        "functional_passed": fc,
        "functional_pass_rate": round(fc / n * 100, 1),
        "total": n,
        "pass_rate": round(pc / n * 100, 1),
        "wilson_lo": round(lo, 2),
        "wilson_hi": round(hi, 2),
        "avg_latency_s": m.get("avg_latency_s"),
        "total_time_s": m.get("total_time_s"),
        "total_time_label": m.get("total_time_label"),
        "avg_time_per_q_s": m.get("avg_time_per_q_s"),
        "median_perf_time_s": m.get("median_perf_time_s"),
        "composite": mtr["composite"],
        "composite_raw": mtr["composite_raw"],
        "dims_raw": mtr["dims_raw"],
        "by_category": m.get("by_category"),
        "by_difficulty": m.get("by_difficulty"),
        "error_counts": m.get("error_counts"),
        "static": mtr.get("static"),
    }

# 2) Pairwise McNemar exact (55 pairs) + Holm
pairs = list(itertools.combinations(range(k), 2))
pair_records = []
pair_p = {}
for i, j in pairs:
    b = int(((X[i] == 1) & (X[j] == 0)).sum())
    c = int(((X[i] == 0) & (X[j] == 1)).sum())
    p = binom_two_sided(min(b, c), b + c) if (b + c) > 0 else 1.0
    key = f"{MODELS[i]}|{MODELS[j]}"
    pair_p[key] = p
    pair_records.append({
        "a": MODELS[i], "b": MODELS[j],
        "a_only": b, "b_only": c, "discordant": b + c,
        "p_exact": p,
    })
adj = holm(pair_p)
for rec in pair_records:
    rec["p_holm"] = adj[f"{rec['a']}|{rec['b']}"]
    rec["significant_0.05"] = bool(rec["p_holm"] < 0.05)
out["mcnemar"] = pair_records
out["mcnemar_total_pairs"] = len(pair_records)
out["mcnemar_significant"] = [r for r in pair_records if r["significant_0.05"]]
out["mcnemar_raw_lt_005"] = [r for r in pair_records if r["p_exact"] < 0.05]
out["mcnemar_min_p"] = min(pair_records, key=lambda r: r["p_exact"])

# 3) Cochran Q (df=10, chi2 + 500,000 permutations)
cq = cochran_q_mc_permutation(X, n_perm=500000, seed=20261225)
T_model = X.sum(axis=1)
b_question = X.sum(axis=0)
cq["T_model_counts"] = {MODELS[j]: int(T_model[j]) for j in range(k)}
cq["b_question_counts"] = {QIDS[i]: int(b_question[i]) for i in range(n)}
cq["correction_note"] = "遵循 2026-12-18/20 更正后的标准配对口径（40 题为区组、11 模型为组别）；已先自证原 8 模型子矩阵 Q=11.1481、p≈0.1323。"
out["cochran_q"] = cq

# 4) Bootstrap (10,000 paired item resamples)
rng = np.random.default_rng(20261225)
B = 10000
boot_counts = np.zeros((B, k), dtype=int)
boot_composite = np.zeros((B, k), dtype=float)
qcat = [CAT[q] for q in QIDS]
cats = ["Algorithm", "BugFix", "Engineering", "Adversarial"]
cat_idx = np.array([[1 if qcat[q] == c else 0 for c in cats] for q in range(n)], dtype=float)
avg_t = np.array([float(models_meta[mid]["total_time_s"]) / 40.0 for mid in MODELS], dtype=float)
min_t = avg_t.min()
E_score = min_t / avg_t * 100.0
weights6 = np.array([0.20, 0.20, 0.20, 0.20, 0.12, 0.08])

for b in range(B):
    idx = rng.integers(0, n, n)
    counts = X[:, idx].sum(axis=1)
    boot_counts[b] = counts
    cat_rates = np.zeros((k, 4))
    for ci in range(4):
        mask = cat_idx[idx, ci] == 1
        den = mask.sum()
        if den > 0:
            cat_rates[:, ci] = X[:, idx][:, mask].sum(axis=1) / den * 100.0
    robust = 0.5 * EDGE[:, idx].sum(axis=1) / n * 100.0 + 0.5 * PERF[:, idx].sum(axis=1) / n * 100.0
    S = 0.20 * cat_rates.sum(axis=1) + 0.12 * robust + 0.08 * E_score
    boot_composite[b] = S


def ranks_from_scores(scores: np.ndarray, descending: bool = True) -> np.ndarray:
    Bn, kn = scores.shape
    ranks = np.zeros_like(scores, dtype=float)
    s = -scores if descending else scores
    order = np.argsort(s, axis=1, kind="mergesort")
    for b in range(Bn):
        vals = s[b, order[b]]
        pos = 0
        while pos < kn:
            end = pos + 1
            while end < kn and abs(vals[end] - vals[pos]) < 1e-12:
                end += 1
            avg_rank = (pos + 1 + end) / 2.0
            ranks[b, order[b][pos:end]] = avg_rank
            pos = end
    return ranks


boot_rank_pass = ranks_from_scores(boot_counts.astype(float))
boot_rank_comp = ranks_from_scores(boot_composite)
max_pass_per_b = boot_counts.max(axis=1, keepdims=True)
is_top_pass = (boot_counts == max_pass_per_b)
is_sole_top_pass = is_top_pass & (is_top_pass.sum(axis=1, keepdims=True) == 1)

max_comp_per_b = boot_composite.max(axis=1, keepdims=True)
is_top_comp = (np.abs(boot_composite - max_comp_per_b) < 1e-12)
is_sole_top_comp = is_top_comp & (is_top_comp.sum(axis=1, keepdims=True) == 1)

boot_summary = {}
for mi, mid in enumerate(MODELS):
    boot_summary[mid] = {
        "display": DISPLAY[mid],
        "pass_rate_ci_boot_lo": round(float(np.percentile(boot_counts[:, mi] / n * 100, 2.5)), 2),
        "pass_rate_ci_boot_hi": round(float(np.percentile(boot_counts[:, mi] / n * 100, 97.5)), 2),
        "prob_rank1_pass": round(float(is_sole_top_pass[:, mi].mean()), 4),
        "prob_any_first_pass": round(float(is_top_pass[:, mi].mean()), 4),
        "prob_top3_pass": round(float((boot_rank_pass[:, mi] <= 3.0).mean()), 4),
        "mean_rank_pass": round(float(boot_rank_pass[:, mi].mean()), 3),
        "rank_pass_ci_lo": round(float(np.percentile(boot_rank_pass[:, mi], 2.5)), 2),
        "rank_pass_ci_hi": round(float(np.percentile(boot_rank_pass[:, mi], 97.5)), 2),
        "prob_rank1_composite": round(float(is_sole_top_comp[:, mi].mean()), 4),
        "prob_any_first_composite": round(float(is_top_comp[:, mi].mean()), 4),
        "prob_top3_composite": round(float((boot_rank_comp[:, mi] <= 3.0).mean()), 4),
        "mean_rank_composite": round(float(boot_rank_comp[:, mi].mean()), 3),
        "rank_composite_ci_lo": round(float(np.percentile(boot_rank_comp[:, mi], 2.5)), 2),
        "rank_composite_ci_hi": round(float(np.percentile(boot_rank_comp[:, mi], 97.5)), 2),
        "composite_boot_lo": round(float(np.percentile(boot_composite[:, mi], 2.5)), 2),
        "composite_boot_hi": round(float(np.percentile(boot_composite[:, mi], 97.5)), 2),
    }
out["bootstrap"] = {
    "B": B,
    "seed": 20261225,
    "paired_by_question": True,
    "design": f"每一轮对 40 道题有放回抽取索引 idx；同一 idx 同时应用于全部 {k} 个模型，保持模型间题目配对结构；效率维 E 为整轮汇总值，不随题项重抽样变化。",
    "models": boot_summary,
}

# 5) Leave-one-question-out
loo = []
for hi, qid in enumerate(QIDS):
    keep = [i for i in range(n) if i != hi]
    counts = X[:, keep].sum(axis=1)
    rank_pass = ranks_from_scores(counts.astype(float).reshape(1, -1))[0]
    cat_rates = np.zeros((k, 4))
    for ci, c in enumerate(cats):
        idxs = [i for i in keep if CAT[QIDS[i]] == c]
        cat_rates[:, ci] = X[:, idxs].sum(axis=1) / len(idxs) * 100.0 if idxs else 0
    robust = 0.5 * EDGE[:, keep].sum(axis=1) / len(keep) * 100.0 + 0.5 * PERF[:, keep].sum(axis=1) / len(keep) * 100.0
    S = 0.20 * cat_rates.sum(axis=1) + 0.12 * robust + 0.08 * E_score
    rank_comp = ranks_from_scores(S.reshape(1, -1))[0]
    rec = {
        "held_out": qid,
        "pass_counts": {MODELS[mi]: int(counts[mi]) for mi in range(k)},
        "pass_rate_rank_tie_avg": {MODELS[mi]: float(rank_pass[mi]) for mi in range(k)},
        "composite": {MODELS[mi]: round(float(S[mi]), 4) for mi in range(k)},
        "composite_rank_tie_avg": {MODELS[mi]: float(rank_comp[mi]) for mi in range(k)},
        "top_model": MODELS[int(np.argmax(S))],
    }
    loo.append(rec)
out["loo"] = loo

loo_sum = {}
for mi, mid in enumerate(MODELS):
    rp = [r["pass_rate_rank_tie_avg"][mid] for r in loo]
    rc = [r["composite_rank_tie_avg"][mid] for r in loo]
    loo_sum[mid] = {
        "pass_rank_min": min(rp),
        "pass_rank_max": max(rp),
        "comp_rank_min": min(rc),
        "comp_rank_max": max(rc),
        "top_pass_when_held_out": sorted({r["held_out"] for r in loo if r["pass_rate_rank_tie_avg"][mid] == min(r["pass_rate_rank_tie_avg"].values())}),
    }
out["loo_summary"] = loo_sum
out["loo_pivotal"] = []
for r in loo:
    best = min(r["pass_rate_rank_tie_avg"].values())
    best_models = [m for m, v in r["pass_rate_rank_tie_avg"].items() if v == best]
    if len(best_models) > 2 or r["held_out"] in ("BUG_08",):
        out["loo_pivotal"].append({
            "held_out": r["held_out"],
            "pass_rank1_models": best_models,
            "composite_top": r.get("top_model"),
        })

# 6) Weight sensitivity (6 scenarios + local/global Dirichlet)
dim_names = ["algorithm", "bugfix", "engineering", "adversarial", "robust", "speed"]
D = np.array([[next(x for x in metrics["models"] if x["id"] == mid)["dims_raw"][d] for d in dim_names] for mid in MODELS], dtype=float)
scenarios = {
    "论文基准权重 0.20×4+0.12+0.08": np.array([0.20, 0.20, 0.20, 0.20, 0.12, 0.08]),
    "六维等权 1/6": np.array([1 / 6] * 6),
    "四类等权 + 稳健0.15 + 效率0.05": np.array([0.20, 0.20, 0.20, 0.20, 0.15, 0.05]),
    "不计用时（效率权重0）": np.array([0.21, 0.21, 0.21, 0.21, 0.16, 0.0]),
    "强化稳健性（0.20+0.08）": np.array([0.18, 0.18, 0.18, 0.18, 0.20, 0.08]),
    "仅类别通过率（四类各0.25）": np.array([0.25, 0.25, 0.25, 0.25, 0.0, 0.0]),
}
scen_out = {}
for name, w in scenarios.items():
    S = D @ w
    order = sorted(range(k), key=lambda i: (-round(float(S[i]), 6), MODELS[i]))
    ranks = ranks_from_scores(S.reshape(1, -1))[0]
    scen_out[name] = {
        "weights": [round(float(x), 4) for x in w],
        "scores": {MODELS[i]: round(float(S[i]), 3) for i in range(k)},
        "ranking": [DISPLAY[MODELS[i]] for i in order],
        "ranks": {MODELS[i]: float(ranks[i]) for i in range(k)},
    }

rngw = np.random.default_rng(20261225)


def mc_weights(alpha: np.ndarray, n_draws: int = 10000):
    W = rngw.dirichlet(alpha, size=n_draws)
    S = W @ D.T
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
    return {"models": res}


out["weight_scenarios"] = scen_out
out["weight_mc_local"] = mc_weights(weights6 * 30.0)
out["weight_mc_global"] = mc_weights(np.ones(6))
out["nominal_composite"] = {MODELS[i]: round(float(D[i] @ weights6), 3) for i in range(k)}

# 7) Category, Difficulty, Errors, Items, Reliability
cat_summary = {}
for c in cats:
    idxs = [i for i in range(n) if CAT[QIDS[i]] == c]
    tot = int(X[:, idxs].sum())
    cat_summary[c] = {
        "n_questions": len(idxs),
        "passed": tot,
        "total": int(k * len(idxs)),
        "pass_rate": round(tot / (k * len(idxs)) * 100, 2),
    }
out["category_summary"] = cat_summary

diff_stats = {}
for d in ["Hard", "Extreme"]:
    idxs = [i for i in range(n) if DIFF[QIDS[i]] == d]
    tot = int(X[:, idxs].sum())
    diff_stats[d] = {
        "n_questions": len(idxs),
        "passed": tot,
        "total": int(k * len(idxs)),
        "pass_rate": round(tot / (k * len(idxs)) * 100, 2),
        "by_model": {MODELS[mi]: round(float(X[mi, idxs].mean() * 100), 1) for mi in range(k)},
    }
out["difficulty"] = diff_stats

err_counter: Counter = Counter()
for mid in MODELS:
    for et, cnt in (models_meta[mid].get("error_counts") or {}).items():
        if cnt:
            err_counter[et] += cnt
out["error_totals"] = dict(err_counter)
out["stage_totals"] = {
    "syntax_passed": int(sum(1 for q in QIDS for mid in MODELS if matrix[q][mid].get("syntax_ok"))),
    "basic_passed": int(BASIC.sum()),
    "edge_passed": int(EDGE.sum()),
    "perf_passed": int(PERF.sum()),
    "functional_passed": int(FUNC.sum()),
    "full_passed": int(X.sum()),
    "total_responses": k * n,
}

item_rows = []
tot_scores = X.sum(axis=1).astype(float)
for qi, qid in enumerate(QIDS):
    col = X[:, qi].astype(float)
    p = col.mean()
    rest = tot_scores - col
    r_it = float("nan") if (col.std() == 0 or rest.std() == 0) else float(np.corrcoef(col, rest)[0, 1])
    failed_models = [DISPLAY[MODELS[mi]] for mi in range(k) if X[mi, qi] == 0]
    item_rows.append({
        "id": qid,
        "title": next(q["title"] for q in questions if q["id"] == qid),
        "category": CAT[qid],
        "difficulty": DIFF[qid],
        "passed_models": int(col.sum()),
        "failed_models": failed_models,
        "pass_rate": round(float(p * 100), 1),
        "discrimination_rit": None if math.isnan(r_it) else round(r_it, 3),
    })
out["items"] = item_rows
out["all_pass_questions_count"] = sum(1 for r in item_rows if r["passed_models"] == k)
out["divergent_questions_count"] = sum(1 for r in item_rows if r["passed_models"] < k)

item_p = X.mean(axis=0)
var_total = tot_scores.var(ddof=1)
kr20 = (n / (n - 1)) * (1 - float((item_p * (1 - item_p)).sum()) / var_total) if var_total > 0 else None
odd = X[:, 0::2].sum(axis=1)
even = X[:, 1::2].sum(axis=1)
if odd.std() > 0 and even.std() > 0:
    r_half = float(np.corrcoef(odd, even)[0, 1])
    sb = 2 * r_half / (1 + r_half)
else:
    r_half = sb = None
out["reliability"] = {
    "kr20": round(kr20, 3) if kr20 is not None else None,
    "odd_even_r": round(r_half, 3) if r_half is not None else None,
    "spearman_brown": round(sb, 3) if sb is not None else None,
    "note": f"KR-20 以 {k} 个模型为被试、40 题为题项，仅作内部一致性参考，样本量小。",
}

bi = QIDS.index("BUG_08")
keep = [i for i in range(n) if i != bi]
out["without_bug08"] = {MODELS[mi]: {"passed": int(X[mi, keep].sum()), "rate": round(float(X[mi, keep].mean() * 100), 1)} for mi in range(k)}

# 写出 stats_analysis.json
(DATA / "stats_analysis.json").write_text(
    json.dumps(out, ensure_ascii=False, indent=2, default=lambda o: float(o) if isinstance(o, np.floating) else int(o) if isinstance(o, np.integer) else str(o)),
    encoding="utf-8",
)

# 回填精简统计摘要进 outputs/eval_summary.json，供前端网站直接展示最新 11 模型统计结论
summary["stats_overview"] = {
    "k_models": k,
    "api_models": sum(1 for m in summary["models"] if m.get("mode") == "api"),
    "cli_models": sum(1 for m in summary["models"] if m.get("mode") == "cli"),
    "total_responses": k * n,
    "total_passed": int(X.sum()),
    "overall_pass_rate": round(float(X.sum()) / (k * n) * 100, 2),
    "total_functional_passed": int(FUNC.sum()),
    "overall_functional_pass_rate": round(float(FUNC.sum()) / (k * n) * 100, 2),
    "all_pass_questions_count": out["all_pass_questions_count"],
    "divergent_questions_count": out["divergent_questions_count"],
    "cochran_q": {
        "Q": cq["Q"],
        "df": cq["df"],
        "p_chi2_approx": cq["p_chi2_approx"],
        "p_perm_mc": cq["p_perm_mc"],
        "n_perm": cq["n_perm"],
        "significant_0.05": cq["significant_0.05"],
    },
    "mcnemar": {
        "total_pairs": len(pair_records),
        "significant_holm_count": len(out["mcnemar_significant"]),
        "min_p_exact": round(out["mcnemar_min_p"]["p_exact"], 4),
        "min_p_holm": round(out["mcnemar_min_p"]["p_holm"], 4),
        "min_p_pair": f"{DISPLAY[out['mcnemar_min_p']['a']]} 对比 {DISPLAY[out['mcnemar_min_p']['b']]}",
    },
    "category_avg": {c: cat_summary[c]["pass_rate"] for c in cats},
    "difficulty_avg": {d: diff_stats[d]["pass_rate"] for d in ["Hard", "Extreme"]},
    "error_totals": out["error_totals"],
    "stage_totals": out["stage_totals"],
}
summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

# ---------------- 生成 Markdown 报告 ----------------
L = []
L.append("# 05 统计分析与稳健性检验报告（11 模型统一口径）\n")
L.append(f"> 口径说明：以 **{k} 个模型（9 接口调用 + 2 命令行工具调用）× 40 道题 = {k * n} 份真实作答** 为观测矩阵，完整通过记 1、其余记 0。原 8 模型子矩阵先经程序强制复算验证：配对总体差异统计量 Q = {q8:.4f}（自由度 {df8}，卡方近似 p = {p8:.4f}），与 2026-12-20 核定基准完全吻合。\n")

L.append("## 1 全部 11 模型总排名、通过率与 95% 置信区间\n")
L.append("| 名次 | 模型 | 调用方式 | 完整通过 | 完整通过率/% | 功能通过 | 威尔逊 95% 区间/% | 自助重抽样 95% 区间/% | 六维综合得分 | 整轮总用时 |")
L.append("| :---: | :--- | :---: | :---: | ---: | :---: | :---: | :---: | ---: | :---: |")
for mid in MODELS:
    r = out["models"][mid]
    bs = boot_summary[mid]
    rk_str = f"并列第 {r['rank_pass']}" if r["is_tied_pass"] else f"第 {r['rank_pass']}"
    L.append(
        f"| {rk_str} | {r['display']} | {r['mode']} | {r['passed']}/40 | {r['pass_rate']:.1f} | {r['functional_passed']}/40 | "
        f"[{r['wilson_lo']:.2f}, {r['wilson_hi']:.2f}] | [{bs['pass_rate_ci_boot_lo']:.2f}, {bs['pass_rate_ci_boot_hi']:.2f}] | "
        f"{r['composite']:.2f} | {r['total_time_label']} |"
    )
L.append(f"\n总计 440 份作答：完整通过 **{out['total_passed']}/440（{out['overall_pass_rate']:.2f}%）**，功能通过（基础+边界）**{out['total_functional_passed']}/440（{out['overall_functional_pass_rate']:.2f}%）**，语法正确率 **440/440（100.0%）**，基础通过 **{out['stage_totals']['basic_passed']}/440（{out['stage_totals']['basic_passed']/4.4:.2f}%）**，边界通过 **{out['stage_totals']['edge_passed']}/440（{out['stage_totals']['edge_passed']/4.4:.2f}%）**，性能达标 **{out['stage_totals']['perf_passed']}/440（{out['stage_totals']['perf_passed']/4.4:.2f}%）**。\n")

L.append("## 2 配对总体差异检验与 55 对两两精确比较\n")
L.append(f"- **配对总体差异检验（科克伦 Q 检验，以 40 道题为配对区组、11 个模型为比较组别）**：Q = **{cq['Q']:.4f}**，自由度 = **{cq['df']}**，卡方近似 p = **{cq['p_chi2_approx']:.4f}**，500,000 次题内置换检验 p = **{cq['p_perm_mc']:.4f}**（标准误 ±{cq['perm_mc_se']:.4f}）。")
if cq["p_perm_mc"] < 0.05:
    L.append(f"- 结论：在 0.05 显著性水平下，11 个模型在全部 40 题上的总体通过模式存在统计显著差异（{out['divergent_questions_count']} 道分歧题驱动了组间差异）。")
else:
    L.append(f"- 结论：在 0.05 显著性水平下，尚未检出 11 个模型间的总体显著差异（40 题中有 {out['all_pass_questions_count']} 题全员通过，样本量与检验功效有限，不代表各模型能力等效）。")
L.append(f"- **55 对两两精确配对检验（麦克尼马尔精确检验 + 霍尔姆多重检验校正）**：最小原始 p 值为 **{out['mcnemar_min_p']['p_exact']:.4f}**（{DISPLAY[out['mcnemar_min_p']['a']]} 对比 {DISPLAY[out['mcnemar_min_p']['b']]}，不一致题数 {out['mcnemar_min_p']['a_only']}/{out['mcnemar_min_p']['b_only']}，霍尔姆校正后 p = {out['mcnemar_min_p']['p_holm']:.4f}）。原始 p < 0.05 的模型对共 **{len(out['mcnemar_raw_lt_005'])} 对**，**霍尔姆多重校正后达到 p < 0.05 的模型对共 {len(out['mcnemar_significant'])} 对**。\n")

L.append("## 3 10,000 次配对题项自助重抽样排名不确定性\n")
L.append("| 模型 | 通过率独占第1 | 通过率并列/独占第1 | 通过率进前3 | 通过率平均名次 [95%区间] | 综合分独占第1 | 综合分进前3 | 综合分平均名次 [95%区间] |")
L.append("| :--- | ---: | ---: | ---: | :---: | ---: | ---: | :---: |")
for mid in MODELS:
    b = boot_summary[mid]
    L.append(
        f"| {b['display']} | {b['prob_rank1_pass']*100:.1f}% | {b['prob_any_first_pass']*100:.1f}% | {b['prob_top3_pass']*100:.1f}% | "
        f"{b['mean_rank_pass']:.2f} [{b['rank_pass_ci_lo']:.1f}, {b['rank_pass_ci_hi']:.1f}] | "
        f"{b['prob_rank1_composite']*100:.1f}% | {b['prob_top3_composite']*100:.1f}% | "
        f"{b['mean_rank_composite']:.2f} [{b['rank_composite_ci_lo']:.1f}, {b['rank_composite_ci_hi']:.1f}] |"
    )

L.append("\n## 4 单题剔除敏感性与 6 种评分权重情景\n")
L.append("| 模型 | 39 题通过率名次范围 | 39 题综合分名次范围 | 剔除 BUG_08 后通过数/39 |")
L.append("| :--- | :---: | :---: | :---: |")
for mid in MODELS:
    s = loo_sum[mid]
    wb = out["without_bug08"][mid]
    L.append(f"| {DISPLAY[mid]} | {s['pass_rank_min']:.1f}–{s['pass_rank_max']:.1f} | {s['comp_rank_min']:.1f}–{s['comp_rank_max']:.1f} | {wb['passed']}/39 ({wb['rate']:.1f}%) |")

L.append("\n### 4.1 6 种评分权重情景名次变化\n")
L.append("| 权重情景 | 第 1 名 | 第 2 名 | 第 3 名 | 末位模型 |")
L.append("| :--- | :--- | :--- | :--- | :--- |")
for name, sc in out["weight_scenarios"].items():
    rk = sc["ranking"]
    L.append(f"| {name} | {rk[0]} | {rk[1]} | {rk[2]} | {rk[-1]} |")

L.append("\n## 5 分歧题明细与内部一致性\n")
L.append(f"40 道题中有 **{out['all_pass_questions_count']} 题** 被全部 11 款模型通过，**{out['divergent_questions_count']} 题** 存在分歧；困难题平均通过率 **{diff_stats['Hard']['pass_rate']:.2f}%**，极难题平均通过率 **{diff_stats['Extreme']['pass_rate']:.2f}%**；内部一致性系数 KR-20 = **{out['reliability']['kr20']}**。\n")
L.append("| 题号 | 题名 | 类别 | 难度 | 通过模型数/11 | 通过率/% | 校正题总相关 | 未通过模型 |")
L.append("| :--- | :--- | :---: | :---: | :---: | ---: | ---: | :--- |")
cat_cn = {"Algorithm": "算法推理", "BugFix": "缺陷修复", "Engineering": "工程实践", "Adversarial": "对抗专题"}
diff_cn = {"Hard": "困难", "Extreme": "极难"}
for r in item_rows:
    if r["passed_models"] < k:
        L.append(
            f"| {r['id']} | {r['title']} | {cat_cn.get(r['category'], r['category'])} | {diff_cn.get(r['difficulty'], r['difficulty'])} | "
            f"{r['passed_models']}/11 | {r['pass_rate']:.1f} | {r['discrimination_rit'] if r['discrimination_rit'] is not None else '—'} | {'、'.join(r['failed_models'])} |"
        )

(REP / "05_统计分析与稳健性报告.md").write_text("\n".join(L), encoding="utf-8")
print("已写入 reports/data/stats_analysis.json、reports/05_统计分析与稳健性报告.md 并更新 outputs/eval_summary.json")
print(f"11 模型总通过: {out['total_passed']}/440 ({out['overall_pass_rate']}%), 功能通过: {out['total_functional_passed']}/440 ({out['overall_functional_pass_rate']}%)")
print(f"11 模型 Cochran Q = {cq['Q']} (df={cq['df']}), p_chi2 = {cq['p_chi2_approx']}, p_perm_500k = {cq['p_perm_mc']}")
print(f"55 对 McNemar 最小原始 p = {out['mcnemar_min_p']['p_exact']:.4f} (Holm p = {out['mcnemar_min_p']['p_holm']:.4f}), 显著对数 = {len(out['mcnemar_significant'])}")
print(f"分歧题数: {out['divergent_questions_count']}/40, 全通题数: {out['all_pass_questions_count']}/40")
print(f"错误类型总计: {out['error_totals']}")
print(f"四类平均通过率: { {c: v['pass_rate'] for c, v in cat_summary.items()} }")
print(f"双难度平均通过率: { {d: v['pass_rate'] for d, v in diff_stats.items()} }")
print("Bootstrap 综合分独占第 1 概率:", {DISPLAY[m]: round(boot_summary[m]["prob_rank1_composite"] * 100, 1) for m in MODELS if boot_summary[m]["prob_rank1_composite"] > 0})
print("6 种权重情景第 1/2/3 名:", {name: sc["ranking"][:3] for name, sc in out["weight_scenarios"].items()})
