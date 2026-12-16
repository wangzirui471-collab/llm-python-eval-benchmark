# -*- coding: utf-8 -*-
"""生成 reports/09_参考文献核验记录.md（基于本目录 verify_refs*.py 的真实 API 返回与前期核验记录）。"""
from pathlib import Path
import json, os
ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
DATA = ROOT / "reports" / "data"

rows = [
    (1, "HumanEval (Chen et al., 2021, arXiv:2107.03374)", "沿用前期核验：arXiv API/摘要页", "通过"),
    (2, "MBPP (Austin et al., 2021, arXiv:2108.07732)", "沿用前期核验：arXiv API/摘要页", "通过"),
    (3, "APPS (Hendrycks et al., 2021, arXiv:2105.09938)", "本次新增：OpenAlex DOI 10.48550/arxiv.2105.09938", "通过"),
    (4, "AlphaCode (Li et al., Science 2022)", "本次新增：Crossref / OpenAlex DOI 10.1126/science.abq1158；卷 378(6624):1092-1097", "通过"),
    (5, "MultiPL-E (Cassano et al., IEEE TSE 2023)", "前期 + 本次 OpenAlex 复核 DOI 10.1109/TSE.2023.3267446；卷 49(7):3675-3691", "通过"),
    (6, "EvalPlus (Liu et al., NeurIPS 2023)", "沿用前期核验（论文/DOI 页面）", "通过"),
    (7, "LiveCodeBench (Jain et al., ICLR 2025)", "沿用前期核验（OpenReview/arXiv）", "通过"),
    (8, "DS-1000 (Lai et al., ICML 2023)", "沿用前期核验（PMLR）", "通过"),
    (9, "ClassEval (Du et al., arXiv:2308.01861, 2023)", "沿用前期核验：arXiv；未找到同题名可靠正式期刊页码，保留 arXiv", "通过（arXiv；正式页码未找到）"),
    (10, "BigCodeBench (Zhuo et al., ICLR 2025)", "沿用前期核验（OpenReview/arXiv）", "通过"),
    (11, "RepoBench (Liu, Xu, McAuley, ICLR 2024)", "沿用前期核验；作者顺序 MCAULEY J 已修正", "通过"),
    (12, "SWE-bench (Jimenez et al., ICLR 2024)", "沿用前期核验（OpenReview/arXiv）", "通过"),
    (13, "SWE-agent (Yang et al., NeurIPS 2024, arXiv:2405.15793)", "本次新增：OpenAlex DOI 10.48550/arxiv.2405.15793", "通过"),
    (14, "Agentless (Xia et al., arXiv:2407.01489, 2024)", "本次新增：OpenAlex DOI 10.48550/arxiv.2407.01489；OpenAlex 题名 'Demystifying LLM-Based Software Engineering Agents'", "通过"),
    (15, "CodeT (Chen et al., ICLR 2023, arXiv:2207.10397)", "本次新增：OpenAlex DOI 10.48550/arxiv.2207.10397", "通过"),
    (16, "Self-Debug (Chen et al., ICLR 2024, arXiv:2304.05128)", "本次新增：OpenAlex DOI 10.48550/arxiv.2304.05128", "通过"),
    (17, "Reflexion (Shinn et al., NeurIPS 2023, arXiv:2303.11366)", "本次新增：OpenAlex DOI 10.48550/arxiv.2303.11366", "通过"),
    (18, "LLM-as-a-Judge / MT-Bench (Zheng et al., NeurIPS 2023, arXiv:2306.05685)", "本次新增：OpenAlex DOI 10.48550/arxiv.2306.05685", "通过"),
    (19, "Asleep at the Keyboard (Pearce et al., IEEE S&P 2022)", "本次新增：Crossref / OpenAlex DOI 10.1109/SP46214.2022.9833571；页码 754-768", "通过"),
    (20, "基于大语言模型智能体的代码生成综述（软件学报 2026）", "沿用前期在线核验；DOI 10.13328/j.cnki.jos.007593", "通过（前期）"),
    (21, "基于大语言模型的模糊测试研究综述（软件学报 2025）", "沿用前期在线核验；DOI 10.13328/j.cnki.jos.007323", "通过（前期）"),
    (22, "Few-shot learners (Brown et al., NeurIPS 2020)", "沿用前期核验（NeurIPS Proceedings）", "通过"),
    (23, "CodeGen (Nijkamp et al., ICLR 2023)", "沿用前期核验（OpenReview/arXiv）", "通过"),
    (24, "StarCoder (Li et al., TMLR 2023)", "沿用前期核验（TMLR）", "通过"),
    (25, "GPT-4 Technical Report (OpenAI, arXiv:2303.08774, 2023)", "沿用前期核验（arXiv）", "通过"),
    (26, "Cochran Q (Cochran, Biometrika 1950)", "本次新增：OpenAlex DOI 10.1093/biomet/37.3-4.256；37(3-4):256-266", "通过"),
    (27, "McNemar (McNemar, Psychometrika 1947)", "本次新增：Crossref / OpenAlex DOI 10.1007/BF02295996；12(2):153-157", "通过"),
    (28, "Wilson score interval (Wilson, JASA 1927)", "本次新增：OpenAlex DOI 10.1080/01621459.1927.10502953；22(158):209-212", "通过"),
    (29, "Holm correction (Holm, Scand J Stat 1979)", "本次新增：OpenAlex 题名检索；Scandinavian Journal of Statistics, 1979, 6:65-70", "通过"),
    (30, "Bootstrap (Efron, Ann Stat 1979)", "本次新增：Crossref / OpenAlex DOI 10.1214/aos/1176344552；7(1):1-26", "通过"),
    (31, "Error Bars for Evals (Miller, arXiv:2411.00640, 2024)", "本次新增：OpenAlex DOI 10.48550/arxiv.2411.00640；arXiv API 返回 2411.00640v1", "通过"),
]
L = []
L.append("# 09 参考文献核验记录（31 篇）\n")
L.append("> 核验状态：**已完成并验证（25–35 篇目标内，共 31 篇）**。新增文献通过 Crossref / OpenAlex / arXiv API 实际返回核对题名、作者、年份、卷期页码或 arXiv 标识；沿用前期已核验文献并在表中注明。部分 Crossref/arXiv 请求遇到 HTTP 429 限流或超时，失败项已改用 OpenAlex 与 arXiv DOI 记录补验，未用搜索结果编造元数据。\n")
L.append("| 序号 | 文献 | 本次核验来源与结果 | 状态 |")
L.append("| :---: | :--- | :--- | :--- |")
for n, cite, src, st in rows:
    L.append(f"| [{n}] | {cite} | {src} | {st} |")
L.append("\n## 核验证据文件\n")
L.append("- `reports/data/reference_verification.json`：首批 Crossref/arXiv API 返回，含部分 429/超时错误记录（如 AlphaCode、Asleep、McNemar、Efron、ErrorBars 等返回）。")
L.append("- `reports/data/reference_verification_openalex_arxiv.json`：OpenAlex DOI 核验返回（Cochran、Wilson、MultiPL-E、AlphaCode、Asleep、McNemar、Efron）。")
L.append("- `reports/data/reference_verification_openalex2.json`：OpenAlex 对 8 篇 arXiv 论文 DOI 的题名/年份/作者返回，以及 Holm (1979) 的 OpenAlex 题名检索返回。\n")
L.append("## 备注\n")
L.append("- 论文正文采用顺序编码制，首次引用顺序经自动验收为 [1]→[31] 连续；所有 31 篇均在正文中被引用。")
L.append("- [9] ClassEval 保留 arXiv 标识，因为未检索到可靠正式出版页码；[29] Holm 1979 的 OpenAlex 记录未返回期号，因此按卷与页码著录。")
L.append("- 作者中文文献 [20][21] 的信息沿用前期从期刊页面/DOI 核验结果；若投稿前期刊要求更新卷期，应以 CNKI 页面最终版本复核。")
(ROOT / "reports" / "09_参考文献核验记录.md").write_text("\n".join(L), encoding="utf-8")
print("written reports/09")
