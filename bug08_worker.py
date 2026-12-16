# -*- coding: utf-8 -*-
"""BUG_08 规模扩展实验单次运行器（子进程隔离）。
用法: python -I bug08_worker.py <solution.py> <reference.py> <n> <trace:0|1>
输出一行 JSON：elapsed_s, peak_mb, match, completed_len, total_ticks, history_len, error。
工作负载与 dataset.json 中 BUG_08 的 run_perf_test 同构：长度为 n 的任务链，
每 5 个节点带 1 次重试（[False, True]），每 10 个节点使用 SOFT 依赖，其余 HARD。
"""
import copy, json, sys, time, traceback, tracemalloc


def build_workload(n: int):
    jobs = []
    outcomes = {}
    for i in range(n):
        deps = [] if i == 0 else [{"id": f"j_{i - 1}", "mode": "SOFT" if i % 10 == 0 else "HARD"}]
        jobs.append({"id": f"j_{i}", "deps": deps, "max_retries": 1 if i % 5 == 0 else 0, "priority": i % 7})
        outcomes[f"j_{i}"] = [False, True] if i % 5 == 0 else [True]
    return jobs, outcomes


def load_func(path: str, entry: str):
    ns = {}
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        src = f.read()
    exec(compile(src, path, "exec"), ns)
    fn = ns.get(entry)
    if not callable(fn):
        raise AttributeError(f"missing entry {entry}")
    return fn


def main():
    sol_path, ref_path, n_s, trace_s = sys.argv[1:5]
    n = int(n_s)
    trace = trace_s == "1"
    entry = "schedule_cron_jobs_legacy"
    out = {"n": n, "trace": trace, "elapsed_s": None, "peak_mb": None, "match": None,
           "completed_len": None, "total_ticks": None, "history_len": None, "error": None}
    try:
        fn = load_func(sol_path, entry)
        ref_fn = load_func(ref_path, entry)
        jobs, outcomes = build_workload(n)
        max_ticks = int(2.5 * n)
        ref_jobs = copy.deepcopy(jobs)
        ref_outcomes = copy.deepcopy(outcomes)
        ref_res = ref_fn(ref_jobs, ref_outcomes, max_ticks)
        sol_jobs = copy.deepcopy(jobs)
        sol_outcomes = copy.deepcopy(outcomes)
        if trace:
            tracemalloc.start()
        t0 = time.perf_counter()
        try:
            res = fn(sol_jobs, sol_outcomes, max_ticks)
        finally:
            dt = time.perf_counter() - t0
            if trace:
                _, peak = tracemalloc.get_traced_memory()
                tracemalloc.stop()
        out["elapsed_s"] = round(dt, 6)
        if trace:
            out["peak_mb"] = round(peak / (1024 * 1024), 3)
        out["match"] = bool(res == ref_res)
        if isinstance(res, dict):
            out["completed_len"] = len(res.get("completed", [])) if isinstance(res.get("completed"), list) else None
            out["total_ticks"] = res.get("total_ticks")
            out["history_len"] = len(res.get("history", [])) if isinstance(res.get("history"), list) else None
    except BaseException as e:
        out["error"] = f"{type(e).__name__}: {e}"
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
