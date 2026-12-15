# -*- coding: utf-8 -*-
"""第 4 批汇总：深水区对抗性专题题库 ADV_01 ~ ADV_10（4 Hard + 6 Extreme）。"""

try:
    from .problems_adv_1 import PROBLEMS_ADV_1
    from .problems_adv_2 import PROBLEMS_ADV_2
except ImportError:
    from problems_adv_1 import PROBLEMS_ADV_1
    from problems_adv_2 import PROBLEMS_ADV_2

PROBLEMS = PROBLEMS_ADV_1 + PROBLEMS_ADV_2
