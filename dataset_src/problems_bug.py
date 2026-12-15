# -*- coding: utf-8 -*-
"""第 2 批汇总：遗留缺陷修复题库 BUG_01 ~ BUG_10（4 Hard + 6 Extreme）。"""

try:
    from .problems_bug_1 import PROBLEMS_BUG_1
    from .problems_bug_2 import PROBLEMS_BUG_2
except ImportError:
    from problems_bug_1 import PROBLEMS_BUG_1
    from problems_bug_2 import PROBLEMS_BUG_2

PROBLEMS = PROBLEMS_BUG_1 + PROBLEMS_BUG_2
