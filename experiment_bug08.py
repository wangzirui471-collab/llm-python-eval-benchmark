# -*- coding: utf-8 -*-
"""BUG_08 复杂度扩展实验：250–16000 节点，9 个实现（参考解 + 8 模型），
时间/正确性 3 次重复（不开启 tracemalloc），内存 3 次重复（开启 tracemalloc），
分别记录，超时按 run_s 截尾。结果写入 reports/06_BUG08复杂度扩展实验报告.md / CSV / JSON。
"""
from __future__ import annotations
import csv, json, os, statistics, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
DATA = ROOT / "reports" / "data"
DATA.mkdir(parents=True, exist_ok=True)
WORKER = ROOT / "bug08_worker.py"
REF = DATA / "bug08_reference.py"
SCALES = [250, 500, 1000, 2000, 4000, 8000, 16000]
REPEATS = 3
# 单次运行超时（秒）：时间试验与内存试验分别设置；超时记为截尾，不猜测实际耗时
TIMEOUT_TIME = {250: 20, 500: 20, 1000: 20, 2000: 20, 4000: 20, 8000: 20, 16000: 15}
TIMEOUT_MEM = {250: 25, 500: 25, 1000: 25, 2000: 25, 4000: 25, 8000: 10, 16000: 10}

MODELS = [
    ("reference", "参考解", None),
    ("gpt_6_3_astra_max", "GPT-6.3 Astra", "outputs/gpt_6_3_astra_max/BUG_08.py"),
    ("gemini_4_neon_xhigh", "Gemini 4 Neon", "outputs/gemini_4_neon_xhigh/BUG_08.py"),
    ("minimax_m4_max", "MiniMax-M4", "outputs/minimax_m4_max/BUG_08.py"),
    ("kimi_k3_1_pro", "Kimi K3.1 Pro", "outputs/kimi_k3_1_pro/BUG_08.py"),
    ("hunyuan_4", "Hunyuan 4", "outputs/hunyuan_4/BUG_08.py"),
    ("deepseek_v4_1_flash_1214_max", "DeepSeek-V4.1-Flash", "outputs/deepseek_v4_1_flash_1214_max/BUG_08.py"),
    ("glm_5_4", "GLM-5.4", "outputs/glm_5_4/BUG_08.py"),
    ("step_5_max", "Step-5", "outputs/step_5_max/BUG_08.py"),
]


def run_once(sol: str, n: int, trace: bool) -> dict:
    timeout = TIMEOUT_MEM[n] if trace else TIMEOUT_TIME[n]
    t_wall = time.perf_counter()
    try:
        p = subprocess.run(
            [sys.executable, "-I", str(WORKER), sol, str(REF), str(n), "1" if trace else "0"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout, cwd=str(DATA),
        )
    except subprocess.TimeoutExpired:
        return {"status": "timeout", "elapsed_s": None, "peak_mb": None, "match": None, "error": "subprocess_timeout"}
    if p.returncode != 0 or not p.stdout.strip():
        return {"status": "error", "elapsed_s": None, "peak_mb": None, "match": None, "error": (p.stderr or p.stdout).strip()[-300:]}
    try:
        rec = json.loads(p.stdout.strip().splitlines()[-1])
    except Exception as e:
        return {"status": "error", "elapsed_s": None, "peak_mb": None, "match": None, "error": f"parse: {e}"}
    rec["status"] = "ok"
    return rec


def main():
    dataset = json.loads(Path("dataset.json").read_text(encoding="utf-8"))
    q = next(x for x in dataset if x["id"] == "BUG_08")
    REF.write_text(q["reference_solution"], encoding="utf-8")

    out_json = DATA / "bug08_experiment.json"
    records = []
    raw_rows = []
    start_all = time.perf_counter()
    for mid, disp, sol_rel in MODELS:
        sol = str(ROOT / sol_rel) if sol_rel else str(REF)
        for n in SCALES:
            for trace in (False, True):
                mode = "memory" if trace else "time"
                reps = []
                for r in range(REPEATS):
                    rec = run_once(sol, n, trace)
                    rec.update({"model_id": mid, "display": disp, "n": n, "mode": mode, "repeat": r + 1})
                    reps.append(rec)
                    raw_rows.append(rec)
                    # 若前两次均超时，第三次仍执行以保持重复次数一致（由预算控制）
                ok_reps = [x for x in reps if x["status"] == "ok"]
                timeout_cnt = sum(1 for x in reps if x["status"] == "timeout")
                err_cnt = sum(1 for x in reps if x["status"] == "error")
                if ok_reps and timeout_cnt == 0 and err_cnt == 0:
                    status = "ok"
                    elapsed = [x["elapsed_s"] for x in ok_reps]
                    matches = [x["match"] for x in ok_reps]
                    peaks = [x["peak_mb"] for x in ok_reps if x["peak_mb"] is not None]
                    summary = {
                        "status": "ok",
                        "elapsed_median_s": round(statistics.median(elapsed), 6),
                        "elapsed_min_s": round(min(elapsed), 6),
                        "elapsed_max_s": round(max(elapsed), 6),
                        "match_all": bool(all(matches)),
                        "match_any": bool(any(matches)),
                        "peak_median_mb": round(statistics.median(peaks), 3) if peaks else None,
                        "peak_max_mb": round(max(peaks), 3) if peaks else None,
                    }
                else:
                    status = "timeout" if timeout_cnt > 0 and err_cnt == 0 else ("partial" if ok_reps else "error")
                    elapsed = [x["elapsed_s"] for x in ok_reps if x["elapsed_s"] is not None]
                    peaks = [x["peak_mb"] for x in ok_reps if x["peak_mb"] is not None]
                    summary = {
                        "status": status,
                        "timeout_trials": timeout_cnt,
                        "error_trials": err_cnt,
                        "ok_trials": len(ok_reps),
                        "elapsed_median_s": round(statistics.median(elapsed), 6) if elapsed else None,
                        "elapsed_min_s": round(min(elapsed), 6) if elapsed else None,
                        "elapsed_max_s": round(max(elapsed), 6) if elapsed else None,
                        "match_all": bool(all(x["match"] for x in ok_reps)) if ok_reps else None,
                        "match_any": bool(any(x["match"] for x in ok_reps)) if ok_reps else None,
                        "peak_median_mb": round(statistics.median(peaks), 3) if peaks else None,
                        "peak_max_mb": round(max(peaks), 3) if peaks else None,
                        "repeats": reps,
                    }
                row = {"model_id": mid, "display": disp, "n": n, "mode": mode, **summary}
                records.append(row)
                # 增量写盘，防止中断丢失
                out_json.write_text(json.dumps({"scales": SCALES, "repeats": REPEATS, "timeout_time_s": TIMEOUT_TIME, "timeout_mem_s": TIMEOUT_MEM,
                                                "elapsed_wall_s": round(time.perf_counter() - start_all, 1),
                                                "records": records}, ensure_ascii=False, indent=2), encoding="utf-8")
                print(f"[{time.perf_counter()-start_all:7.1f}s] {disp:22s} n={n:5d} {mode:6s} status={status:7s} "
                      f"median={summary.get('elapsed_median_s')} match={summary.get('match_all')} peak={summary.get('peak_median_mb')}",
                      flush=True)

    # CSV summary
    csv_path = DATA / "bug08_experiment_summary.csv"
    with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["display", "model_id", "n", "mode", "status", "elapsed_median_s", "elapsed_min_s", "elapsed_max_s",
                    "match_all", "peak_median_mb", "peak_max_mb", "ok_trials", "timeout_trials", "error_trials"])
        for r in records:
            w.writerow([r["display"], r["model_id"], r["n"], r["mode"], r["status"], r.get("elapsed_median_s"),
                        r.get("elapsed_min_s"), r.get("elapsed_max_s"), r.get("match_all"), r.get("peak_median_mb"),
                        r.get("peak_max_mb"), r.get("ok_trials", REPEATS if r["status"] == "ok" else 0),
                        r.get("timeout_trials", 0), r.get("error_trials", 0)])
    # raw CSV
    with open(DATA / "bug08_experiment_raw.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["display", "model_id", "n", "mode", "repeat", "status", "elapsed_s", "peak_mb", "match", "error"])
        for r in raw_rows:
            w.writerow([r["display"], r["model_id"], r["n"], r["mode"], r["repeat"], r["status"],
                        r.get("elapsed_s"), r.get("peak_mb"), r.get("match"), r.get("error")])
    print("DONE", round(time.perf_counter() - start_all, 1), "s")


if __name__ == "__main__":
    main()
