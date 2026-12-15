# -*- coding: utf-8 -*-
"""第 3 批汇总：高难工程与复杂数据处理题库 ENG_01 ~ ENG_10（4 Hard + 6 Extreme）。"""

try:
    from .problems_eng_1 import PROBLEMS_ENG_1
    from .problems_eng_2 import PROBLEMS_ENG_2
except ImportError:
    from problems_eng_1 import PROBLEMS_ENG_1
    from problems_eng_2 import PROBLEMS_ENG_2

PROBLEMS = PROBLEMS_ENG_1 + PROBLEMS_ENG_2
