# -*- coding: utf-8 -*-
"""独立复核脚本：从冻结的 outputs/eval_summary.json 重算核心统计量，并与 analyze_stats.py 输出及论文关键数字比对。
仅读取冻结数据，不修改任何实验文件；结果写入 submission_revision/data/stats_independent_check.json。"""
from __future__ import annotations
import itertools, json, math, os, sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
OUT = ROOT / "submission_revision" / "data"
OUT.mkdir(parents=True, exist_ok=True)

summ = json.loads(Path("outputs/eval_summary.json").read_text(encoding="utf-8"))
stats = json.loads(Path("reports/data/stats_analysis.json").read_text(encoding="utf-8"))
metrics = json.loads(Path("paper_figures/paper_metrics.json").read_text(encoding="utf-8"))
paper = Path("paper_final.md").read_text(encoding="utf-8")
dataset = json.loads(Path("dataset.json").read_text(encoding="utf-8"))

qids = [q["id"] for q in summ["questions"]]
model_order = [m["id"] for m in summ["models"]]
X = np.array([[1 if summ["matrix"][q][m]["status"] == "pass" else 0 for q in qids] for m in model_order], dtype=int)
EDGE = np.array([[1 if summ["matrix"][q][m]["edge_ok"] else 0 for q in qids] for m in model_order], dtype=int)
PERF = np.array([[1 if summ["matrix"][q][m]["perf_ok"] else 0 for q in qids] for m in model_order], dtype=int)
DISPLAY = {m["id"]: m["display"] for m in metrics["models"]}

checks = []
def check(name, cond, detail=""):
    checks.append({"name": name, "pass": bool(cond), "detail": detail})

def wilson(k, n, z=1.959963984540054):
    p = k / n
    den = 1 + z * z / n
    center = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (center - half) * 100, (center + half) * 100

def binom_p(k, n):
    if n == 0:
        return 1.0
    k = min(k, n - k)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) * (0.5 ** n))

# 1) basic counts and 8x40
check("40 questions / 8 models / 320 cells", len(dataset) == 40 and len(model_order) == 8 and X.shape == (8, 40), f"dataset={len(dataset)}, shape={X.shape}")
check("total pass 298/320 (93.1%)", int(X.sum()) == 298, f"sum={int(X.sum())}")

# 2) Wilson intervals pairwise
for mi, mid in enumerate(model_order):
    k = int(X[mi].sum())
    lo, hi = wilson(k, 40)
    s = stats["models"][mid]
    check(f"Wilson {DISPLAY[mid]}", abs(round(lo, 2) - s["wilson_lo"]) < 1e-9 and abs(round(hi, 2) - s["wilson_hi"]) < 1e-9,
          f"independent=[{lo:.2f},{hi:.2f}], report=[{s['wilson_lo']},{s['wilson_hi']}]")
    check(f"paper contains Wilson interval {DISPLAY[mid]}", f"[{s['wilson_lo']:.2f}, {s['wilson_hi']:.2f}]" in paper, "")

# 3) McNemar exact + Holm independently
pair_p = {}
recs = {}
for i, j in itertools.combinations(range(8), 2):
    b = int(((X[i] == 1) & (X[j] == 0)).sum()); c = int(((X[i] == 0) & (X[j] == 1)).sum())
    p = binom_p(min(b, c), b + c) if b + c else 1.0
    pair_p[(i, j)] = (p, b, c)
order = sorted(pair_p.items(), key=lambda kv: kv[1][0])
m = len(order); adj = {}; run = 0.0
for rank, (key, val) in enumerate(order):
    a = min(1.0, val[0] * (m - rank)); run = max(run, a); adj[key] = run
by_pair = {frozenset((r["a"], r["b"])): r for r in stats["mcnemar"]}
all_ok = True; minp = (1.0, None)
for (i, j), (p, b, c) in pair_p.items():
    r = by_pair[frozenset((model_order[i], model_order[j]))]
    if not (abs(r["p_exact"] - p) < 1e-12 and abs(r["p_holm"] - adj[(i, j)]) < 1e-12):
        all_ok = False
    if p < minp[0]: minp = (p, (i, j, b, c))
check("McNemar exact p + Holm independently match", all_ok, f"min_p={minp[0]}, pairs={len(pair_p)}")
check("no Holm-significant model pair", all(v[1] >= 0.05 for v in [(k, adj[k]) for k in adj]), f"min Holm p={min(adj.values())}")
check("paper states no Holm significant", "Holm 校正后无任何模型对显著" in paper, "")

# 4) Cochran Q independently (40 questions as paired blocks, 8 models as groups) + exact within-question permutation
T_model = X.sum(axis=1)
b_question = X.sum(axis=0)
Q = (8 - 1) * (8 * int((T_model ** 2).sum()) - int(T_model.sum()) ** 2) / (
    8 * int(b_question.sum()) - int((b_question ** 2).sum())
)
# chi2 sf df=7 via exact gamma series
def gamma_q(a, x):
    if x <= 0:
        return 1.0
    if x < a + 1:
        term = 1.0 / a; summ = term; ap = a
        for _ in range(10000):
            ap += 1; term *= x / ap; summ += term
            if abs(term) < abs(summ) * 1e-15: break
        p = summ * math.exp(-x + a * math.log(x) - math.lgamma(a))
        return max(0.0, min(1.0, 1 - p))
    # Lentz continued fraction for upper incomplete gamma
    tiny = 1e-300
    b = x + 1 - a; c = 1 / tiny; d = 1 / b; h = d
    for i in range(1, 10000):
        an = -i * (i - a); b += 2; d = an * d + b
        if abs(d) < tiny: d = tiny
        c = b + an / c
        if abs(c) < tiny: c = tiny
        d = 1 / d; delta = d * c; h *= delta
        if abs(delta - 1) < 1e-15: break
    return max(0.0, min(1.0, math.exp(-x + a * math.log(x) - math.lgamma(a)) * h))
pQ = gamma_q(7 / 2, Q / 2)
# exact within-question permutation test
fail_mat = 1 - X
obs_sq = int((fail_mat.sum(axis=1) ** 2).sum())
dist = {tuple([0] * 8): 1}
tot_perm = 1
for ki in [int(c) for c in fail_mat.sum(axis=0) if 0 < int(c) < 8]:
    combos = list(itertools.combinations(range(8), ki))
    tot_perm *= len(combos)
    nd = {}
    for st, cnt in dist.items():
        for idxs in combos:
            a = list(st)
            for pos in idxs:
                a[pos] += 1
            k_st = tuple(sorted(a))
            nd[k_st] = nd.get(k_st, 0) + cnt
    dist = nd
pQ_exact = sum(cnt for st, cnt in dist.items() if sum(v * v for v in st) >= obs_sq) / tot_perm
check("Cochran Q matches report", abs(Q - stats["cochran_q"]["Q"]) < 1e-4, f"independent={Q:.4f}, report={stats['cochran_q']['Q']}")
check("Cochran Q chi2 p matches report", abs(pQ - stats["cochran_q"]["p"]) / max(stats["cochran_q"]["p"], 1e-300) < 1e-6, f"independent={pQ:.6f}")
check("Cochran Q exact permutation p matches report", abs(pQ_exact - stats["cochran_q"]["p_exact_perm_raw"]) < 1e-9, f"independent={pQ_exact:.6f}")
# sanity chi2 critical value check: Q(7,14.0671/2)
check("chi2 p implementation sanity (approx p=0.05 at chi2=14.067)", abs(gamma_q(7/2, 14.0671/2) - 0.05) < 5e-4, f"approx={gamma_q(7/2,14.0671/2):.5f}")

# 5) weight scenarios recomputation from dims_raw
dim_names = ["algorithm", "bugfix", "engineering", "adversarial", "robust", "speed"]
D = np.array([[next(x for x in metrics["models"] if x["id"] == mid)["dims_raw"][d] for d in dim_names] for mid in model_order], dtype=float)
weights = {
    "论文基准权重 0.20×4+0.12+0.08": np.array([.2, .2, .2, .2, .12, .08]),
    "六维等权 1/6": np.array([1/6] * 6),
    "四类等权 + 稳健0.15 + 效率0.05": np.array([.2, .2, .2, .2, .15, .05]),
    "不计用时（效率权重0）": np.array([.21, .21, .21, .21, .16, 0]),
    "强化稳健性（0.20+0.08）": np.array([.18, .18, .18, .18, .20, .08]),
    "仅类别通过率（四类各0.25）": np.array([.25, .25, .25, .25, 0, 0]),
}
ok_w = True; sum1 = True
for name, w in weights.items():
    sum1 = sum1 and abs(w.sum() - 1) < 1e-12
    S = D @ w
    sc = stats["weight_scenarios"][name]["scores"]
    for i, mid in enumerate(model_order):
        if abs(S[i] - sc[mid]) > 0.0011:
            ok_w = False
check("six weight scenarios sum to 1", sum1, "")
check("six weight scenarios scores independently match", ok_w, "")
# paper claims
check("paper weight equal 6 dims 98.12 vs 95.96", "98.12" in paper and "95.96" in paper, "")
check("paper non-efficiency ranking statement", "不依赖时间的排名" in paper and "100.00" in paper and "97.50" in paper, "")

# 6) bootstrap JSON metadata & paired property
check("bootstrap design paired_by_question=True", stats["bootstrap"].get("paired_by_question") is True, "")
check("bootstrap B=10000 seed=20261216", stats["bootstrap"]["B"] == 10000 and stats["bootstrap"]["seed"] == 20261216, "")
# independent paired bootstrap small-B sanity: same idx yields counts; verify algorithm structure by recomputing exact B=10000? use vectorized same seed to compare one value
rng = np.random.default_rng(20261216)
B = 10000
boot_counts = np.zeros((B, 8), dtype=int); boot_comp = np.zeros((B, 8))
avg_t = np.array([next(m for m in summ["models"] if m["id"] == mid)["total_time_s"] / 40.0 for mid in model_order])
E_score = avg_t.min() / avg_t * 100.0
cats = ["Algorithm", "BugFix", "Engineering", "Adversarial"]
cat_idx = np.array([[1 if next(q for q in summ["questions"] if q["id"] == qids[qi])["category"] == c else 0 for c in cats] for qi in range(40)], dtype=float)
for b in range(B):
    idx = rng.integers(0, 40, 40)
    boot_counts[b] = X[:, idx].sum(axis=1)
    cr = np.zeros((8, 4))
    for ci in range(4):
        mask = cat_idx[idx, ci] == 1
        cr[:, ci] = X[:, idx][:, mask].sum(axis=1) / mask.sum() * 100.0
    robust = .5 * EDGE[:, idx].sum(axis=1) / 40 * 100 + .5 * PERF[:, idx].sum(axis=1) / 40 * 100
    boot_comp[b] = .2 * cr.sum(axis=1) + .12 * robust + .08 * E_score
# compare known bootstrap rank1 probabilities for composite via independent ranks
def rank_avg(mat):
    order = np.argsort(-mat, axis=1, kind="mergesort")
    out = np.zeros_like(mat, dtype=float)
    for b in range(mat.shape[0]):
        s = mat[b, order[b]]
        pos = 0
        while pos < 8:
            end = pos + 1
            while end < 8 and s[end] == s[pos]: end += 1
            out[b, order[b][pos:end]] = (pos + 1 + end) / 2.0
            pos = end
    return out
Rk = rank_avg(boot_comp)
gi = model_order.index("gemini_4_neon_xhigh")
check("bootstrap composite rank1 GPT/Gemini independently ~0.540/0.460",
      abs((Rk[:, 0] == 1).mean() - stats["bootstrap"]["models"]["gpt_6_3_astra_max"]["prob_rank1_composite"]) < 1e-9 and
      abs((Rk[:, gi] == 1).mean() - stats["bootstrap"]["models"]["gemini_4_neon_xhigh"]["prob_rank1_composite"]) < 1e-9,
      f"gpt={(Rk[:,0]==1).mean():.4f}, gemini={(Rk[:,gi]==1).mean():.4f}")

# 7) LOO BUG_08 recomputation (39 questions, no BUG_08)
keep = [i for i, q in enumerate(qids) if q != "BUG_08"]
S_bug = []
for mi in range(8):
    cr = []
    for c in cats:
        idxs = [i for i in keep if next(q for q in summ["questions"] if q["id"] == qids[i])["category"] == c]
        cr.append(X[mi, idxs].mean() * 100)
    robust = .5 * EDGE[mi, keep].mean() * 100 + .5 * PERF[mi, keep].mean() * 100
    S_bug.append(.2 * sum(cr) + .12 * robust + .08 * E_score[mi])
loo_bug = next(r for r in stats["loo"] if r["held_out"] == "BUG_08")
ok_loo = all(abs(S_bug[i] - loo_bug["composite"][model_order[i]]) < 1e-4 for i in range(8))
top_id = model_order[max(range(8), key=lambda i: S_bug[i])]
check("LOO without BUG_08 composite matches report; Gemini top", ok_loo and top_id == "gemini_4_neon_xhigh", f"top={top_id}, scores={[round(x,2) for x in S_bug]}")

# 8) per-model paper metrics table values
pm = {m["id"]: m for m in metrics["models"]}
for mid in model_order:
    m = pm[mid]
    check(f"paper contains composite {m['display']} {m['composite']:.2f}", f"{m['display']} | {m['composite']:.2f}" in paper, "")
check("paper contains BUG_08 16000 completion detail", "0.0914" in paper and "0.0454" in paper and "0.0722" in paper, "")
check("paper explicitly says tracemalloc not RSS", "不是整个进程的 RSS" in paper, "")
check("paper retry count corrected to 5 questions", "共涉及 5 题" in paper and "共 3 题出现重试" not in paper, "")
check("paper calls 2035.06 estimate not measured", "估算值，非完整 40 题实测" in paper, "")
check("paper refs 31 count", len([l for l in paper.splitlines() if l.startswith("[") and "] " in l[:5]]) == 31, "")

summary = {"n_checks": len(checks), "n_pass": sum(c["pass"] for c in checks),
           "all_pass": all(c["pass"] for c in checks), "checks": checks}
(OUT / "stats_independent_check.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({"n_checks": summary["n_checks"], "n_pass": summary["n_pass"], "all_pass": summary["all_pass"],
                  "failed": [c for c in checks if not c["pass"]]}, ensure_ascii=False, indent=2))
