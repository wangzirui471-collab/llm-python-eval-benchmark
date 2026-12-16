# ALG_01 加固版 run_perf_test 精确断言（仅用于对比验证，不替代主结果原测试口径）
def run_basic_tests(func):
    assert func([(0, 2, 10, 1), (1, 3, -8, 0), (5, 7, 6, 0)]) == 24
    assert func([(0, 3, 10, 0), (3, 5, 10, 0), (6, 8, 9, 0)]) == 14
    assert func([(1, 2, -5, 1), (2, 3, -20, 1)]) == 15


def run_edge_tests(func):
    assert func([]) == 0
    assert func([(5, 5, 100, 1), (8, 2, 999, 0)]) == 0
    # 同起点多任务：奇标签不能衔接同起点（必须 >= s+1），且单负权不如不选
    assert func([(0, 1, 10, 1), (0, 1, -50, 1)]) == 10
    assert func([(0, 2, -3, 0)]) == 0
    # 负坐标与超长冷却
    assert func([(-10, -5, 7, 0), (-1, 2, 9, 1), (0, 4, -12, 0)]) == 19


def run_perf_test(func):
    import random
    import time
    import tracemalloc

    rng = random.Random(202601)
    n = 40000
    jobs = []
    for _ in range(n):
        s = rng.randint(0, 60000)
        dur = rng.randint(1, 25)
        w = rng.randint(-1000, 1000)
        tag = rng.randint(0, 10)
        jobs.append((s, s + dur, w, tag))

    t0 = time.perf_counter()
    ans = func(jobs)
    dt = time.perf_counter() - t0
    assert ans == 3505348, f'大规模精确值不符: {ans}'
    assert dt < 0.5, f"耗时过长: {dt:.3f}s"

    mem_jobs = jobs[:10000]
    tracemalloc.start()
    try:
        ans2 = func(mem_jobs)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert ans2 == 1630869, f'内存规模精确值不符: {ans2}'
    assert peak < 24 * 1024 * 1024, f"峰值内存超标: {peak / (1024 * 1024):.1f}MB"
