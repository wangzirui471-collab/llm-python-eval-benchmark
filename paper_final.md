# 面向复杂 Python 编程任务的大语言模型多维自动化评测方法与实证研究

作者：王子睿
作者单位：广州华立学院 计算机工程学院，广东 广州 511325

**摘　要**：针对代码生成评测中的数据污染风险、单指标片面、统计显著性缺失与复杂度验证不足等问题，构建面向复杂 Python 任务的多维自动化评测体系。题库含算法推理、缺陷修复、工程实践与对抗专题 4 类 40 道原创高难中文题，设置语法、基础、边界、性能四阶段独立判分与六维百分制评分。基于 8 个大语言模型 320 份真实作答，报告 Wilson 区间、Cochran Q 与 McNemar 检验、Bootstrap 排名、单题剔除与权重敏感性，并开展 BUG_08 的 250～16000 节点扩展实验。结果 298/320（93.1%）通过，GPT-6.3 Astra 为 40/40（100%），Gemini 4 Neon 为 39/40（97.5%）；失败集中于性能红线、边界条件与运行时异常，6 个模型在 BUG_08 上呈 O(n²) 退化；Holm 校正后模型对间无显著差异，权重与单题变动可改变中后段名次。仅 2 个模型留存逐题原始调用记录，判分为独立临时目录子进程隔离而非完整安全沙箱。

**关键词**：大语言模型；Python 代码生成；自动化评测；统计稳健性；复杂度扩展；可复现性

**中图分类号**：TP311　　**文献标志码**：A

**A Multi-Dimensional Automated Evaluation Method and Empirical Study of Large Language Models for Complex Python Programming Tasks**

英文作者：WANG Zirui
英文单位：College of Computer Engineering, Guangzhou Huali College, Guangzhou 511325, China

**Abstract**: To address data contamination, single-metric bias, missing statistical significance, and insufficient complexity validation in code-generation evaluation, this paper builds a multi-dimensional automated evaluation framework for complex Python tasks. The benchmark contains 40 original high-difficulty Chinese problems across Algorithm, BugFix, Engineering, and Adversarial categories, scored through four independent stages (syntax, basic, edge, and performance) and a six-dimensional percentage score. Using 320 real responses from eight large language models, we report Wilson intervals, Cochran's Q and McNemar tests, bootstrap ranking, leave-one-question-out analysis, and weight sensitivity; a scaling experiment on BUG_08 covers 250 to 16,000 nodes. Overall, 298/320 (93.1%) responses pass; GPT-6.3 Astra reaches 40/40 (100%) and Gemini 4 Neon reaches 39/40 (97.5%). Failures concentrate on performance thresholds, boundary conditions, and runtime exceptions, and six models degrade to O(n²) on BUG_08. After Holm correction, no model pair differs significantly, and weights or single items can change middle- and lower-tier ranks. Only two models retain per-question raw call records; scoring uses isolated temporary-directory subprocesses rather than a full security sandbox.

**Key words**: large language models; Python code generation; automated evaluation; statistical robustness; complexity scaling; reproducibility

## 1 引言

代码生成是大语言模型的核心能力之一，也是检验其推理、规划与工程实现水平的重要任务。早期函数级基准 HumanEval[1] 与 MBPP[2] 以单元测试通过率衡量生成代码的功能正确性；APPS[3] 与 AlphaCode[4] 将评测推进到竞赛级复杂问题。随后，MultiPL-E[5] 扩展了多语言覆盖，EvalPlus[6] 通过增强测试暴露弱测试集高估，LiveCodeBench[7] 采用滚动时间窗口缓解数据污染；DS-1000[8]、ClassEval[9]、BigCodeBench[10] 与 RepoBench[11] 分别面向数据科学、类级代码、复合库调用与仓库补全。面向真实软件工程，SWE-bench[12] 以 GitHub 议题修复为任务，SWE-agent[13] 与 Agentless[14] 探索了智能体式与简化流程的修复范式；测试生成、自调试与反思式改进[15-17] 则表明执行反馈能提升代码质量。与此同时，LLM-as-a-Judge[18] 降低了人工评测成本，代码安全研究[19] 提醒生成代码可能引入供应链风险，国内综述[20-21] 也系统梳理了智能体代码生成与智能测试进展；大模型规模扩展与预训练范式[22-25] 构成了上述能力的共同基础。

然而，现有评测仍存在四方面不足。其一，公开基准题目和题解易进入预训练语料，单纯依赖通过率难以区分记忆与泛化，且主流模型在简单题目上的“天花板效应”使区分度下降。其二，单一 Pass@1 无法刻画边界条件、运行时异常、性能复杂度与维护代价，更缺少置信区间、配对检验与权重敏感性分析，名次差异常被过度解释。其三，面向中文长题面、反直觉业务规则与遗留代码静默缺陷的高难原创题仍较少，且性能测试的断言强度与规模扩展性缺少核查。其四，不少评测对执行路径、接口配置与隔离边界交代不清，将单轮快照或非完整沙箱表述为严格统一实验，损害可复现性与结论可信度。

本文构建 40 道原创高难中文 Python 题与可复现评测脚手架/判分器，基于 8 个模型、320 份真实作答开展多维实证与统计稳健性分析，并系统披露数据证据链、判分隔离边界与成本口径。主要贡献包括：一是提出覆盖算法推理、缺陷修复、工程实践与对抗专题的题库与四阶段独立判分流程，并公开来源核验与一键复现材料；二是给出六维百分制评分及 Wilson 区间、Cochran Q、McNemar 精确检验、Bootstrap、单题剔除与权重情景分析，量化名次不确定性；三是通过 250～16000 节点扩展实验揭示 BUG_08 的 O(n²) 退化根因，并核查 12 道弱性能断言题；四是按原始记录审计模型身份与采集路径，明确指出仅 2 个模型留存逐题原始证据，判分仅为临时目录子进程隔离，并给出实测与预测 Token/成本估算。

围绕上述工作，本文回答 5 个研究问题：RQ1，8 个模型在总体、四类题型、两档难度与四阶段上的表现如何？RQ2，失败集中在哪些语义与复杂度机理，BUG_08 的规模扩展规律如何？RQ3，模型差异是否统计显著，排名对重抽样、单题剔除与评分权重是否稳健？RQ4，题库/判分器质量与证据链边界如何影响结论可信度？RQ5，结合用时、Token 与预算口径，工程选型与后续基准建设应如何取舍？

## 2 相关工作

### 2.1 代码生成基准的演进

表 1 对比了代表性基准与本文工作的定位。已有工作从函数级单元测试[1-2]扩展到增强测试[6]、动态防污染题库[7]、库调用与类级场景[8-10]及真实仓库修复[11-12]，但大多以单一通过率为主，对资源红线、复杂度退化与统计不确定性报告不足。面向中文高难综合任务、把算法/修复/工程/对抗四类合并在同一快照下比较，并同时报告统计稳健性与复杂度曲线的工作仍较缺乏。

**表 1　代表性代码生成基准与本文工作对比**

| 基准/工作 | 任务形态与规模 | 场景/语言 | 主要评测维度 | 统计稳健性 | 复杂度/资源约束 |
| :--- | :--- | :--- | :--- | :---: | :---: |
| HumanEval[1] | 164 道函数题 | Python 函数补全 | 单元测试通过率 | 单次通过率 | 无 |
| MBPP[2] | 约千道入门题 | Python 基础编程 | 单元测试通过率 | Pass@1 | 无 |
| EvalPlus[6] | HumanEval+/MBPP+ | Python 增强测试 | 严格正确性 | 通过率 | 无 |
| LiveCodeBench[7] | 持续更新多源题 | Python 竞赛/算法 | 防污染与多阶段评测 | 时间窗口 | 部分时间限制 |
| ClassEval[9] | 100 道类级任务 | Python 类与方法 | 类级功能正确性 | 通过率 | 无 |
| BigCodeBench[10] | 1 140 道复合任务 | Python 库调用 | 多函数/库组合正确性 | 通过率 | 无 |
| SWE-bench[12] | 2 294 个真实议题 | 真实 GitHub 仓库 | 仓库级缺陷修复 | 解决率 | 无显式红线 |
| 本文工作 | 40 道原创中文高难题 | Python 单文件四类 | 四阶段+六维+统计+复杂度 | Wilson/Bootstrap/敏感性 | 时间/内存红线与规模曲线 |

注：表中规模为代表性文献报告值（HumanEval 164 道、MBPP 约千道、ClassEval 100 道、BigCodeBench 1 140 道、SWE-bench 2 294 个议题实例）；本文为 40 道原创题，表中“统计稳健性”与“复杂度/资源约束”两列用于对比评测设计维度。

### 2.2 自动判分、统计评估与证据透明

判分器层面，EvalPlus[6] 与 LiveCodeBench[7] 证明了测试强度与动态题库对防止高估的重要性；CodeT[15] 与自调试[16] 提示生成测试或执行反馈可提升判分充分性，但也会引入额外成本与实现差异。统计层面，配对二分类比较常用 Cochran Q[26] 与 McNemar 检验[27]，单比例区间可采用 Wilson 方法[28]，多重比较需用 Holm 等校正[29]；重抽样排名与区间估计可借助 Bootstrap[30]，而面向语言模型评测的误差条方法学[31] 强调把题目与采样变异纳入不确定性。本文据此把统计检验、重抽样与权重敏感性纳入主结果，而不把单一名次当作结论。

## 3 评测体系设计与方法

### 3.1 数据快照、模型与采集路径

数据快照为 2026 年 12 月（来源链接核验 2026-12-15，汇总与离线重判 2026-12-16）。8 个模型缩写为 GPT-6.3 Astra、Gemini 4 Neon、MiniMax-M4、Kimi K3.1 Pro、Hunyuan 4、DeepSeek-V4.1-Flash、GLM-5.4 与 Step-5。按 outputs/*/meta.json 与 harness.log 审计，**实际由本文脚手架 run_harness.py 采集并留存逐题 meta 与原始响应的仅 2 个模型**：GPT-6.3 Astra 与 DeepSeek-V4.1-Flash（后者为两阶段采集：前 11 题经官方 api.deepseek.com 直连成功，其余 29 题因直连返回 402/401 失败改经 OpenCode Go 网关，记录模型标识为 deepseek-v4.1-flash，网关映射关系未经服务方独立核验）。调用方式上，**除 Gemini 4 Neon 采用本地 CLI 外，其余 7 个模型（GPT-6.3 Astra、DeepSeek-V4.1-Flash、MiniMax-M4、Kimi K3.1 Pro、Hunyuan 4、GLM-5.4、Step-5）均通过 API 调用**。除上述 2 个模型外，其余 6 个模型仅有 40 份作答文件与一条整轮用时注记，其逐题调用日志、实测 Token、温度/推理档位与官方标识映射均未完整留存，无法在本仓库独立核验。因此，本文的跨模型结论应理解为同一中文题面快照下的比较，而非接口级严格同条件实验。

配置文件 config.yaml 仅记录 4 条模型模板（GPT-6.3 Astra、DeepSeek-V4.1-Flash、MiniMax-M4、Gemini 4 Neon），其中后两条为预置模板而非本批实际采集记录；config.yaml 已新增 acquisition_status 审计表登记每条证据。原始逐题 meta 中，GPT-6.3 Astra 与 DeepSeek-V4.1-Flash 各 40 条状态均为 ok；逐题 attempts=2 的记录共涉及 5 题（GPT 的 ENG_08 1 题；DeepSeek 的 BUG_02、BUG_05、BUG_08、ENG_07 4 题），该计数仅统计成功阶段内部 API 重试，harness.log 另外记录了 DeepSeek 后 29 题直连遇到 402/401 失败后改道 OpenCode Go 网关的整批重跑，两类口径不同。DeepSeek-V4.1-Flash 前 11 题（ALG_01–ALG_10、BUG_01）在直接 API 阶段活动跨度为 559.641 s，其余 29 题经 OpenCode Go 网关的原始三段会话跨度合计 6300 s（逐题延迟均值 242.74 s，受网关等待与重试影响）；按前 11 题直接 API 活动跨度外推 40 题得 2035.06 s（33 分 55 秒，平均 50.88 s/题）作为计分估算用时（非完整 40 题实测），原始 6300 s 保留追溯，人工写入的 2203 s 低于并发度 3 下的理论下界 3236.58 s 已废弃。

### 3.2 题库构建与来源核验

题库共 40 题，分为 Algorithm（算法推理）、BugFix（缺陷修复）、Engineering（工程实践）与 Adversarial（对抗专题）4 类，每类 10 题（4 道 Hard + 6 道 Extreme）。题面全部为原创中文长题并给出固定函数签名、参考解与基础/边界/性能三层测试；每个模型每题仅允许输出纯 Python 标准库代码，不调用外部工具、不读写文件。BugFix 以 159～215 行高耦合遗留单文件为载体，缺陷表现为可运行但边界下算错的静默问题；Adversarial 覆盖异步公平读写锁、位流解码、IPv4 分片重组、弱引用事件总线与路径穿越校验等语义。sources.md 记录 35 条已核验 GitHub 链接，覆盖 31 个开源仓库（2026-12-15 核验）；公开仓库与展示页提供题库、脚本、数据快照与图表复现入口。

公开基准的污染无法完全排除：虽然题目为原创重构，但模型仍可能接触过相似题型与通用算法模式。为降低风险，本文强调固定种子、多阶段测试与规模扩展复核；题库固定为 40 题、不再扩充，后续工作聚焦于原始日志补全与判分隔离加固。

### 3.3 自动化判分、隔离边界与质量核查

评测脚手架 run_harness.py 读取 dataset.json 与 config.yaml，支持 OpenAI 兼容 API 并发调用（并发度 3、指数退避、流式、600 s 超时）和本地 CLI 非交互输入；实际采集路径以 3.1 节审计为准。判分器 eval_scorer.py 在每题独立的临时目录中启动 python -I 子进程执行待测代码与测试，并传入最小化环境变量白名单（PATH、SYSTEMROOT、WINDIR、TEMP、TMP 等），单题总超时 8 s。四阶段独立运行、不短路：语法检查、基础用例、边界用例与性能用例；全部通过才计单题通过，partial 表示基础或边界通过但未全部通过。性能阶段最多执行 3 次、至少 2 次通过，单次耗时超过 2.5 s 即提前终止重试；时间红线为 0.5～1.2 s，内存上限为 16～32 MB；该内存指标为 tracemalloc 跟踪的 Python 对象分配峰值，不是整个进程的 RSS 或系统物理内存占用。

必须明确隔离边界：该机制是临时目录 + 子进程 + 最小环境变量 + 超时的**进程级隔离**，不是容器级完整安全沙箱——本机无 Docker，未实现网络隔离、只读文件系统与 CPU/内存硬配额，也不阻断同用户权限下的文件访问，待测代码与测试代码仍在同一 Python 子进程内执行。故本文结论仅适用于常规模型输出，不宣称可防御有意作弊的恶意代码。生成后静态扫描 320 份作答，未发现网络连接、文件读写、子进程或判分器/栈帧篡改调用；少量 socket/inspect 导入分别用于 IPv4 地址格式化与绑定方法去重等标准库常规用途。

题库与判分器质量审查结果：40 道题的参考解在隔离判分器中全部通过（40/40），题面、参考解与入口函数签名一致，随机用例均采用固定种子。另一方面，逐题审查识别出 12 题的性能测试只含弱断言（ALG_01、ALG_02、ALG_04、ALG_05、ALG_07、ALG_08、ALG_09、ALG_10、BUG_01、BUG_02、BUG_05、ENG_05），仅校验返回类型、长度或非负范围而未在大规模输入校验精确值。为不改变主实验定义，主结果保留原始测试；针对 ALG_01 另行构造加固版 v2 精确断言（40000/10000 规模期望值 3505348 与 1630869）并对 8 个模型真实作答重判，加固前后均通过（8/8，变化 0 条），而一个“大输入直接返回 1”的作弊解在加固版被拦截，证明原测试漏洞真实存在。其余 11 题标记为待加固项，后续版本将统一补充精确值/性质断言并重新基线化。

默认静态检查使用 Pylint 4.2、Mypy 2.4 与 Bandit 1.9 默认规则，统计每文件平均问题数；这些指标反映代码风格与常见缺陷线索，低告警不等同于无缺陷。

<figure>
<img src="paper_figures/fig1_harness_arch.png" alt="图 1 评测体系、数据证据链与隔离判分流程">
<figcaption align="center">图 1　评测体系、数据证据链与隔离判分流程</figcaption>
</figure>

### 3.4 六维评分、统计检验与复杂度实验设计

四类题型分别取 10 题的 Pass@1（%）记为 A、B、G、V；稳健性 R 取边界达标率与性能达标率的算术平均；效率 E 以全模型最短平均单题用时为基准逆向归一化。中间量 R、E 全程不预先舍入，仅最终综合得分 S 保留 2 位小数：

$$
E_i = \frac{T_{\min}}{T_i} \times 100 \tag{1}
$$

$$
S_i = 0.20 A_i + 0.20 B_i + 0.20 G_i + 0.20 V_i + 0.12 R_i + 0.08 E_i \tag{2}
$$

式中：A_i、B_i、G_i、V_i 分别为模型 i 在 Algorithm、BugFix、Engineering、Adversarial 四类各 10 题上的 Pass@1（%）；P_edge,i 与 P_perf,i 分别为边界条件与性能阶段通过率（%），R_i=(P_edge,i+P_perf,i)/2；C_i 为模型 i 的整轮计分用时（秒），T_i=C_i/40 为平均单题用时（秒/题），T_min=min_j T_j 为全部 8 个模型中的最短平均单题用时。由式（1）可知最短用时模型 E_i=100，其余模型按 T_min/T_i×100 缩放；该效率仅反映批量运行相对速度，不等同于纯模型推理速度。式（2）权重之和为 0.20+0.20+0.20+0.20+0.12+0.08=1.00；中间量 R_i、E_i 全程不舍入，仅最终 S_i 四舍五入保留 2 位小数，与 analyze_paper_data.py 的实现一致。DeepSeek 的 C_i=2035.06 s 是按前 11 题直接 API 活动跨度外推的估算值（非完整 40 题实测），原始 6300 s 网关会话跨度保留追溯；其余模型采用整轮记录用时。本文同时报告不依赖效率维 E 的通过率与类别得分情景（见 4.3 节）。

统计方法如下：对每个模型 40 题通过率计算 Wilson 95% 置信区间[28]；对 8×40 配对二值矩阵做 Cochran Q 检验[26]（原假设为各模型边际通过率相同），对 28 个模型对做双侧精确 McNemar 检验[27] 并以 Holm 法[29] 控制族错误率。排名不确定性以 40 道题为重抽样单位做 10,000 次 Bootstrap（固定种子 20261216）[30-31]，对全部模型使用同一组重抽样题目索引以保留 8×40 配对结构，分别按通过率和综合得分统计独占/并列第 1 与前三概率、平均名次及 95% 区间；再做逐题剔除（留一题，重新计算全部指标）与 6 种权重情景比较，并补充 10,000 次局部 Dirichlet(30×基准权重) 与全局 Dirichlet(1,…,1) 权重扰动，报告第 1 概率与名次区间。题项层面报告难度分档通过率、校正题总相关（点二列相关）与 KR-20/折半一致性（以 8 个模型为被试，仅作参考）。

BUG_08 复杂度实验不调用付费 API，仅执行已有作答与参考解。负载与 run_perf_test 同构：长度 n 的任务链，第 i 个节点依赖前驱（i%10==0 为 SOFT，其余 HARD），i%5==0 节点带 max_retries=1 且结果序列为 [False, True]，max_global_ticks=2.5n。规模取 250、500、1000、2000、4000、8000、16000；每个实现每个规模重复 3 次，在独立 python -I 子进程中运行。分两种模式：time 模式不开启 tracemalloc，记录墙钟耗时与完整输出（completed/failed/skipped/total_ticks/history）是否与参考解一致；memory 模式开启 tracemalloc 记录 Python 分配峰值（非进程 RSS）、耗时与正确性。超时记为截尾下界（time 模式 n≤8000 上限 20 s、16000 上限 15 s；memory 模式 n≤4000 上限 25 s、n≥8000 上限 10 s）。另以最小二乘拟合 log t ~ p·log n 估计经验复杂度指数 p。

### 3.5 实验环境、版本与复现配置

复核主机实测环境为 Windows 11 家庭版中文版（版本 10.0.26300，64 位），CPU 为 AMD Ryzen 7 7840H（8 核 16 线程），物理内存约 16 GB（16,312,553,472 字节），Python 版本为 3.12.5；判分与统计相关依赖版本为 NumPy 2.5.5、Matplotlib 3.11.2、Pillow 13.0.0、PyYAML 6.0.5、tiktoken 0.14.0、python-docx 1.2.0、PyMuPDF 2.2、Playwright 1.66.0，静态检查工具为 Pylint 4.2.0、Mypy 2.4.1、Bandit 1.9.4。判分器 eval_scorer.py 采用单题子进程 8 s 总体超时、性能测试最多 3 次且至少 2 次通过、单次超 2.5 s 提前终止、时间红线 0.5～1.2 s 与 tracemalloc 内存上限 16～32 MB；API 模型并发度 3，Gemini 本地 CLI 并发度 1。需要说明的是，原始实验日志未记录运行时 CPU/内存快照，上述硬件信息为 2026-12-17 复核主机实测值，仅作为复现参考环境，原始运行环境的硬件记录仍待补充；判分器无独立版本号，其脚本与冻结数据哈希见审计报告。

## 4 实验结果与讨论

### 4.1 总体表现、题型与阶段差异（RQ1）

8 个模型共 320 份作答，298 份通过全部测试（93.1%），表 2 给出综合指标。GPT-6.3 Astra 是唯一 40/40 全通过模型（综合得分 98.06）；Gemini 4 Neon 通过 39 题（97.5%），仅 BUG_08 性能测试未达标，综合得分 97.85；MiniMax-M4 以 38/40（95.0%）列第 3；Kimi K3.1 Pro、Hunyuan 4 与 DeepSeek-V4.1-Flash 均为 37/40（92.5%）；GLM-5.4 与 Step-5 均为 35/40（87.5%）。DeepSeek-V4.1-Flash 的计分用时按前 11 题直接 API 活动跨度外推估算为 2035.06 s（33 分 55 秒，50.88 s/题；估算值，非完整 40 题实测），综合得分由 6300 s 网关会话口径的 86.35 调整为 88.02（仍低于 Hunyuan 4 的 88.68，位列第 6）；其余 7 个模型得分不变。

**表 2　各模型多维评测综合结果对比**

| 模型 | 综合得分 | 综合通过率/% | 算法 | 缺陷 | 工程 | 对抗 | 边界达标率/% | 性能达标率/% | 静态检查（条/文件） | 平均用时/s |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| GPT-6.3 Astra | 98.06 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 6.20/1.45/0.10 | 20.75 |
| Gemini 4 Neon | 97.85 | 97.5 | 100.0 | 90.0 | 100.0 | 100.0 | 100.0 | 97.5 | 7.35/1.18/0.00 | 15.72 |
| MiniMax-M4 | 89.51 | 95.0 | 100.0 | 90.0 | 90.0 | 100.0 | 97.5 | 97.5 | 8.78/1.90/0.00 | 69.47 |
| Kimi K3.1 Pro | 89.15 | 92.5 | 90.0 | 90.0 | 90.0 | 100.0 | 100.0 | 92.5 | 7.78/1.62/0.10 | 34.98 |
| Hunyuan 4 | 88.68 | 92.5 | 100.0 | 90.0 | 100.0 | 80.0 | 95.0 | 97.5 | 8.03/1.10/0.03 | 40.15 |
| DeepSeek-V4.1-Flash | 88.02 | 92.5 | 100.0 | 90.0 | 90.0 | 90.0 | 95.0 | 97.5 | 9.15/2.27/0.05 | 50.88 |
| GLM-5.4 | 83.68 | 87.5 | 100.0 | 90.0 | 90.0 | 70.0 | 90.0 | 97.5 | 9.05/0.93/0.03 | 51.70 |
| Step-5 | 83.63 | 87.5 | 90.0 | 100.0 | 70.0 | 90.0 | 92.5 | 97.5 | 14.28/2.77/0.10 | 56.48 |

注：按综合 Pass@1 降序、同分按综合得分降序排列；四类题型列为该类 10 题 Pass@1（%）；四阶段独立运行统计、不短路，表 3 仅按判分优先级归入首个触发的失效阶段；静态检查为 Pylint/Mypy/Bandit 默认规则每文件平均问题数（越低越好）；平均用时为计分总用时 ÷ 40 题（DeepSeek 为前 11 题直接 API 活动跨度外推的估算值 2035.06 s，非完整 40 题实测，未采用网关阶段 6300 s），口径见 3.1 节。

分阶段看，全部模型语法正确率均为 100%，平均基础通过率 98.1%（314/320），边界通过率 96.3%，性能达标率 97.2%；基础编码能力趋同，差异主要来自边界、性能与运行时异常。四类题型平均通过率分别为 Algorithm 97.5%、BugFix 92.5%、Engineering 91.3%、Adversarial 91.3%（图 2）；Hard 与 Extreme 平均通过率为 93.75% 与 92.71%，仅差约 1 个百分点，难度标签的区分力有限。图 3 的六维雷达显示，GPT-6.3 Astra 四类与稳健性均为 100%，Gemini 4 Neon 在算法/工程/对抗与效率维领先；其余模型在不同题型上表现不均衡；DeepSeek-V4.1-Flash 的效率得分约为 30.9（基于估算用时 2035.06 s），其数值受用时口径与并发方式影响，不能单独据此判定模型推理速度。静态检查方面，GLM-5.4 注释密度最高（3.68%），DeepSeek-V4.1-Flash 代码最长（186.0 行），Step-5 代码最短（97.1 行）但 Pylint 告警最高（14.28 条/文件），Gemini 4 Neon 的 Bandit 问题为 0；默认静态规则仅作维护成本线索。

<figure>
<img src="paper_figures/fig2_category_pass1.png" alt="图 2 各模型分类 Pass@1 对比">
<figcaption align="center">图 2　各模型分类 Pass@1 对比</figcaption>
</figure>

<figure>
<img src="paper_figures/fig3_radar_6dim.png" alt="图 3 六维百分制综合能力对比">
<figcaption align="center">图 3　六维百分制综合能力对比</figcaption>
</figure>

### 4.2 失败机理与 BUG_08 复杂度扩展（RQ2）

40 题中 29 题被全部模型通过，11 题存在分歧，共 22 条未通过记录。按判分优先级归入首个失效阶段，可分为性能红线未达标 8 条（36.4%）、边界条件错误 5 条（22.7%）、运行时异常 5 条（22.7%）与基础断言失败 4 条（18.2%，图 4）。表 3 给出逐模型归因：GLM-5.4 的 5 题失败中含 3 题边界错误，ADV_03 因将 fut.done() 视作已获授权，在取消后的写者未移出队列时错误置位写者状态，使读者无法唤醒；Step-5 在 ALG_03、ENG_04、ENG_09 出现基础断言失败，ENG_05 为 UnboundLocalError，ADV_07 为边界错误；DeepSeek-V4.1-Flash 的 ENG_04 漏写 remaining_tenant 触发 KeyError，ADV_08 触发 ValueError；Hunyuan 4 的 ADV_07 触发 TypeError，ADV_09 为边界错误；Kimi K3.1 Pro 的 3 题失败全为性能红线（ALG_08 约 1.07 s、ENG_09 约 0.64 s、BUG_08）；MiniMax-M4 除 BUG_08 性能超限外，ENG_02 出现运行时 AttributeError；Gemini 4 Neon 仅在 BUG_08 性能超限。图 5 以 ✓/△/✗ 展示 11 道分歧题的 8 模型通关矩阵，完整矩阵与逐题代码见公开仓库。

**表 3　失败用例四类错因分布统计**

| 模型 | 基础断言失败 | 边界条件错误 | 性能红线未达标 | 运行时异常 | 未通过合计 | 未通过题号 |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| GLM-5.4 | 1 | 3 | 1 | 0 | 5 | BUG_08、ENG_04、ADV_03、ADV_07、ADV_09 |
| Step-5 | 3 | 1 | 0 | 1 | 5 | ALG_03、ENG_04、ENG_05、ENG_09、ADV_07 |
| DeepSeek-V4.1-Flash | 0 | 0 | 1 | 2 | 3 | BUG_08、ENG_04、ADV_08 |
| Hunyuan 4 | 0 | 1 | 1 | 1 | 3 | BUG_08、ADV_07、ADV_09 |
| Kimi K3.1 Pro | 0 | 0 | 3 | 0 | 3 | ALG_08、BUG_08、ENG_09 |
| MiniMax-M4 | 0 | 0 | 1 | 1 | 2 | BUG_08、ENG_02 |
| Gemini 4 Neon | 0 | 0 | 1 | 0 | 1 | BUG_08 |
| GPT-6.3 Astra | 0 | 0 | 0 | 0 | 0 | 无 |

注：每道未通过题仅按判分器优先级最高的首个失效阶段归入一类；占比以该模型未通过总数为分母，图 4 标注百分比。

<figure>
<img src="paper_figures/fig4_error_dist.png" alt="图 4 失败用例错因分布">
<figcaption align="center">图 4　失败用例错因分布（按未通过题目总数降序，标注占比）</figcaption>
</figure>

<figure>
<img src="paper_figures/fig5_web_heatmap.png" alt="图 5 存在分歧的 11 道题通关热力矩阵">
<figcaption align="center">图 5　存在分歧的 11 道题通关热力矩阵（✓/△/✗ 表示全部通过、部分通过、未通过）</figcaption>
</figure>

BUG_08 是性能红线失分的代表。该题要求修复嵌套工作流依赖与重试编排，4000 节点链式负载、800 个带一次重试的节点，红线 0.7 s。6 个失败模型的基础与边界断言均通过、结果与参考解完全一致，但判分时耗时 2.25～4.17 s（整改后重判记录）。独立扩展实验（图 6）显示：在 250～4000 节点，参考解耗时从 0.0005 s 增至 0.0146 s，GPT-6.3 Astra 与 Step-5 分别增至 0.0247 s 与 0.0135 s，经验复杂度指数 p 为 1.22、1.24 与 1.07；6 个失败模型在 4000 节点耗时 2.08～4.31 s，为红线的 3.0～6.2 倍，250→4000 节点增长约 255～290 倍，拟合 p 为 1.99～2.03，呈典型 O(n²) 退化。按二次外推 16000 节点需约 33～69 s，在 16000 节点，参考解、GPT-6.3 Astra 与 Step-5 均成功完成（中位耗时分别为 0.0914 s、0.0454 s、0.0722 s），6 个失败模型在 time 模式下 3 次重复全部超时（>15 s）。在 8000 节点，DeepSeek-V4.1-Flash、Gemini 4 Neon、MiniMax-M4、Kimi K3.1 Pro、Hunyuan 4 这 5 个模型 3/3 次完成（中位耗时 8.55～16.01 s），GLM-5.4 仅 1/3 次在 20 s 内完成（17.90 s），另 2 次超过 20 s。内存方面，已完成的 4000 节点试验中各实现 tracemalloc 峰值仅 0.52～3.03 MB，远低于 24 MB 红线；该指标为 Python 跟踪分配峰值而非进程 RSS，8000/16000 节点 memory 模式超时主要由 tracemalloc 放大耗时触及 10 s 上限所致，不能解释为内存超标。根因是失败模型每 tick 全量扫描节点寻找就绪任务并叠加跳过传播，导致查找与传播退化为二次；GPT-6.3 Astra 与 Step-5 采用堆/增量更新保持近线性。该结果表明性能测试在该题上能区分算法复杂度，但单次墙钟耗时存在硬件与负载敏感度，需结合重复测量与规模曲线解读。

<figure>
<img src="paper_figures/fig6_bug08_scaling.png" alt="图 6 BUG_08 任务链在 250～16000 节点下的时间与内存扩展">
<figcaption align="center">图 6　BUG_08 在 250～16000 节点下的时间与内存扩展（中位数与超时截尾）</figcaption>
</figure>

### 4.3 统计显著性与排名稳健性（RQ3）

表 2 的名次差距是否可靠需要统计检验。各模型 Wilson 95% 置信区间很宽：GPT-6.3 Astra 为 [91.24, 100.00]%（40/40），Gemini 4 Neon 为 [87.12, 99.56]%，MiniMax-M4 为 [83.50, 98.62]%，37/40 的 3 个模型为 [80.14, 97.42]%，35/40 的 GLM-5.4 与 Step-5 为 [73.89, 94.54]%，相邻名次区间大幅重叠（图 7a）。以 40 道题为配对单位、8 个模型为组别，Cochran Q = 11.1481（df = 7，卡方近似 p ≈ 0.1323），题内精确置换 p = 0.1424。在 0.05 显著性水平下未检出组间总体差异，这不代表各组等效。**更正说明（2026 年 12 月 18 日）** 原计算颠倒了配对单位与组别，现已更正检验结果及相应结论。进一步做 28 对双侧精确 McNemar 检验：最小原始 p 值出现在 GPT-6.3 Astra 对 GLM-5.4 与 Step-5（不一致对 5/0，p = 0.0625），**连原始 p 都未低于 0.05，Holm 校正后无任何模型对显著**；相邻名次差 1～2 题（2.5～5 个百分点）更不足以宣称优劣。

Bootstrap（10,000 次题项重抽样）进一步量化了这种不确定性：按通过率，GPT-6.3 Astra 独占第 1 的概率为 63.9%，并列第 1 的概率为 100%（其他模型只有在重抽样未抽中其失败题时才能并列第 1）；按综合得分，GPT-6.3 Astra 与 Gemini 4 Neon 独占第 1 概率分别为 54.0% 与 46.0%，二者合计为 100%，未出现并列第 1 情况，但头名并不稳定（图 7b）。单题剔除显示，仅去掉 BUG_08 一题，Gemini 4 Neon 即与 GPT-6.3 Astra 同为 39/39 并列通过率第 1（综合得分口径下 Gemini 反而第 1），说明前两名通过率差距完全由 BUG_08 单题承载；剔除任一题都不会改变 GPT 全对事实，但会让更多模型在 39 题口径下与其并列。

评分权重敏感性更强（图 7b）：在 6 种权重情景中，基准权重与“强化稳健性”情景下 GPT-6.3 Astra 第 1、Gemini 4 Neon 第 2；当六维等权（效率权重由 0.08 提高到 1/6）时，Gemini 4 Neon 以 98.12 分反超 GPT 的 95.96 分；而不计效率（效率权重 0）时 GPT 为 100.00 分、Gemini 为 97.70 分，差距扩大。中后段模型分差均小于 1 分：基准情景下 Kimi K3.1 Pro（89.15）、Hunyuan 4（88.68）与 DeepSeek（88.02）之间、GLM-5.4（83.68）与 Step-5（83.63）之间仅差 0.05～0.66 分，权重微调、单题剔除或一次性能判定波动即可交换名次；局部 Dirichlet 扰动中 GPT 与 Gemini 的第 1 概率为 60.7% 与 39.3%，全局均匀权重下则变为 32.0% 与 68.0%。因此，综合得分适合作为多维画像的压缩展示，不宜作为唯一排序依据；论文后续以“梯队 + 多维特征”而非精确名次解读结果。

为检验排名是否依赖效率维 E（其中 DeepSeek 使用估算用时），另行给出不依赖时间的排名：若仅按四类题型等权通过率（稳健性与效率权重均为 0）排序，GPT-6.3 Astra 为 100.00 分、Gemini 4 Neon 为 97.50 分、MiniMax-M4 为 95.00 分，Kimi K3.1 Pro、Hunyuan 4 与 DeepSeek-V4.1-Flash 同为 92.50 分并列，GLM-5.4 与 Step-5 同为 87.50 分并列；按总体通过率排序同样为 40/40、39/40、38/40、三个 37/40 与两个 35/40。可见前三名与后两名的分层在不使用效率维时保持稳定，而中游三个模型仅凭通过率无法区分；DeepSeek 的估算用时只影响其效率维与综合得分（88.02），不影响其在通过率或不含效率排名中的 37/40 位置。

题项质量同样需要警惕：40 题中 29 题通过率 100%，Hard 与 Extreme 平均通过率仅差 1.04 个百分点，天花板效应明显；11 道分歧题中，BUG_08（25.0% 通过）、ENG_04（62.5%）、ADV_07（62.5%）区分度较高，部分题目的校正题总相关为负（如 ENG_02 为 -0.356、BUG_08 为 -0.174），说明在 8 个模型的样本下题项内部一致性有限（KR-20 = 0.462；折半 Spearman-Brown = -0.216，仅作参考）。这提示题库需增加中等难度题与更多模型/多次采样，才能支持稳定的心理测量学分析。

<figure>
<img src="paper_figures/fig7_robustness.png" alt="图 7 通过率置信区间与评分权重情景下的名次变化">
<figcaption align="center">图 7　通过率 Wilson 95% 区间与评分权重情景下的名次变化</figcaption>
</figure>

### 4.4 证据链、判分质量与复现边界（RQ4）

数据一致性核查对 outputs/eval_summary.json 中 8×40=320 个单元格逐项重算，completed/passed/pass_rate、分类与难度通过率、阶段通过率及误差计数与汇总完全一致，确认 320 份作答无缺失、无重复整文件。原始数据与关键脚本已留存哈希；全部 40 道题参考解在隔离判分器中 40/40 通过，随机测试使用固定种子，说明判分流程可重复。然而，证据链存在根本不对称：仅 GPT-6.3 Astra 与 DeepSeek-V4.1-Flash 留有逐题 meta、延迟、Token 与原始响应（共 120 个 raw 文件：GPT 40 个、DeepSeek 80 个），其余 6 个模型只有答案文件与整轮用时注记。这意味着 320 份作答的离线重判可以完全复现，但其余 6 个模型的在线调用过程、系统提示注入、参数与模型版本无法在本仓库复核。本文因此不把“题面一致”写成“接口与参数严格一致”。同样，判分器仅能提供进程级隔离与有限安全边界，12 道弱性能断言题中目前只完成 ALG_01 的加固对照验证，其余 11 题待后续版本加固；这些缺陷不改变本文对已有快照的描述性结论，但限制了因果归因与对恶意代码的防护声明。

### 4.5 Token 用量、经济成本与工程选型（RQ5）

逐题 Token 仅能从两个模型的 meta 核计：GPT-6.3 Astra 40 题输入 52,354、输出 122,612、合计 174,966 Token（平均每题输入 1,308.8、输出 3,065.3）；DeepSeek-V4.1-Flash 40 题输入 52,043、输出 699,342、合计 751,385 Token（平均每题输入 1,301.1、输出 17,483.5，最大单题输出 63,658）。其余 6 个模型无逐题 Token 实测记录，本文按输入输出量预测（非实测）：输入逐题取两实测模型 prompt_tokens 的均值，合计 52,196 Token；输出用 tiktoken cl100k_base 对各模型最终作答代码计数（可见代码口径）：MiniMax-M4 46,249、Gemini 4 Neon 37,765、GLM-5.4 45,528、Hunyuan 4 39,249、Kimi K3.1 Pro 34,169、Step-5 33,436，预测总 Token（输入+可见输出）依次为 98,445、89,961、97,724、91,445、86,365、85,632；因不含未记录的隐藏推理 Token，该估计为保守下限，若按 GPT-6.3 Astra 实测输出/可见代码倍率 3.70 折算，参考总 Token 约 17.6 万～22.3 万。成本公式为 成本 = 输入 Token/10^6 × 输入单价 + 输出 Token/10^6 × 输出单价。由于缺少官方账单依据，表外仅给出参数化情景：若输入/输出单价假设为 2/8 元/百万 Token，则两实测模型 40 题记录成本分别约 1.09 元与 5.70 元；在 10/40 元情景下约为 5.43 元与 28.49 元；这些仅为量级估算，不是厂商报价。按用户要求不增加题目，题库固定为 40 题；若需补齐 6 个模型真实 usage，可在现有 40 题上重跑 6×40=240 次调用，按 2/8 元假设单价约 6.51～34.19 元（10/40 元情景约 32.57～170.96 元），为待确认方案，本文未发起任何付费调用；上述 Token 与成本结果仅作为辅助信息，不进入六维评分或模型排名依据。

为区分模型调用耗时与判分代码执行耗时，另行汇总 eval_summary.json 的性能阶段实测 perf_time_s：320 个作答单元合计 71.32 s，平均 0.223 s/格；8 个模型跑完 40 题性能阶段总耗时为 4.37～12.26 s（GPT-6.3 Astra 最低 4.37 s，Step-5 7.38 s，DeepSeek-V4.1-Flash 7.94 s，Gemini 4 Neon 9.34 s，MiniMax-M4 9.47 s，Hunyuan 4 9.94 s，GLM-5.4 10.60 s，Kimi K3.1 Pro 最高 12.26 s）。该值由 perf_time_s 取多次运行最小值，计时范围包含测试负载构造、被测函数调用以及通过用例的 tracemalloc 内存复测，且包含 22 个未通过作答的失败运行；其中 BUG_08 的 6 个未通过模型合计约 22.21 s（占 31.1%），源于其 O(n²) 退化触发性能红线。因此它是判分性能阶段墙钟耗时，不等同于纯算法 CPU 时间，也不计入模型调用耗时或 Token 成本。

DeepSeek-V4.1-Flash 的采集与用时需分两阶段说明：harness.log 证实前 11 题（ALG_01–ALG_10、BUG_01）经 api.deepseek.com 官方直连成功，活动跨度为 559.641 s（逐题 latency 均值 81.72 s、中位 39.01 s）；其余 29 题直连遇 402/401 失败后改经 OpenCode Go 网关，逐题 latency 均值 303.82 s，三段原始会话跨度合计 6300 s（整体逐题均值 242.74 s）。按前 11 题直接 API 活动跨度外推 40 题得 559.641/11×40=2035.06 s（33 分 55 秒，50.88 s/题；估算值，非完整 40 题实测）作为计分用时；原始 6300 s 与 242.74 s 保留追溯；人工写入的 2203 s 低于并发度 3 下理论下界 3236.58 s 且无原始记录依据，已废弃。修正后 DeepSeek 的效率维 E 由 9.98 升至 30.91，综合得分 88.02，不应将网关阶段延迟解读为模型单题推理比 Gemini 慢 6.3 倍。

工程选型上，可按质量、时延与成本分层：高价值或高可靠场景优先 GPT-6.3 Astra（40/40），但需注意综合得分与 Gemini 差距并不显著；在线低时延且可容忍边界风险时可选 Gemini 4 Neon（15.72 s/题），但必须对 BUG_08 类复杂度题增加超时与复杂度门禁；国产模型中，Kimi K3.1 Pro、Hunyuan 4 与 MiniMax-M4 适合按题型互补与交叉复核，DeepSeek-V4.1-Flash 更适合离线批处理并需为 BUG_08 类题设置预算，GLM-5.4 与 Step-5 宜用于低成本辅助并在边界/断言测试上加强检查。整体应以“难度预判—模型路由—测试门禁—交叉复核”的流水线替代单一名次选型。

## 5 有效性威胁与工程建议

构建效度方面，四阶段测试与六维评分覆盖语法、基础、边界、性能及四类任务，但单文件纯标准库题目与真实仓库级工程、依赖管理和工具调用仍有距离；性能断言存在 12 题弱断言（仅 ALG_01 完成加固对照），可能高估大输入数值正确性，虽然所有已完成规模扩展试验均与参考解完全一致。内部效度方面，调用方式为除 Gemini 4 Neon 采用本地 CLI 外其余 7 个模型均通过 API 调用；但仅 2 个模型由本文脚手架采集并留存逐题原始记录，其余 6 个模型只有作答文件与整轮用时注记，无法核验系统提示、温度、推理档位与模型版本；这使模型间比较可能混入接口参数与采集渠道差异。判分器为临时目录子进程隔离而非完整安全沙箱，同进程执行测试也意味着不能排除恶意代码干扰判分。外部效度方面，40 道题规模小且 29 道题全员通过，Hard 与 Extreme 通过率仅差约 1 个百分点，结论不能外推到所有编程任务或未来模型版本；2026 年 12 月快照以外的模型行为未知，原创题面也不能完全排除题型层面的训练语料接触。统计结论效度方面，Wilson 与 Bootstrap 区间以 40 题作为抽样单位，题项非随机抽样，检验功效有限；McNemar 与 Cochran Q 仅描述当前题集，Holm 校正后无模型对显著，权重情景显示中后段排名高度敏感。可复现性方面，320 份离线判分、参考解与统计脚本均可复现，但其余 6 个模型的在线采集过程与逐题 Token 不可复核（Token 仅按输入输出量预测），DeepSeek 后 29 题经 OpenCode Go 网关的等待使其计分用时只能由前 11 题直接 API 阶段外推；费用估算基于假设单价，需在后续官方 API 实验中补齐原始日志与实测 usage。

后续工作建议：其一，维持 40 题题库不再扩题，重点在现有题目上补齐 6 个模型的官方 API 原始日志与实测 usage，并对本地用时记录差异逐项复核；其二，在 Docker 非特权容器、只读文件系统、网络禁用与 cgroup 配额下重写判分隔离，并为全部弱性能断言题补充大规模精确值/性质断言与变异测试；其三，统一通过可审计的官方 API 重跑 8 个模型，留存系统提示、采样参数、usage 与时间戳，核算真实 Token 成本；其四，引入多轮修复、工具调用与人工/LLM 混合评审，并持续做时间切分与污染检测。

## 6 结语

本文面向复杂 Python 编程任务，构建了含 40 道原创高难中文题、四阶段独立判分与六维评分的方法体系，并在 8 个模型、320 份真实作答上完成多维实证。整体通过率为 93.1%，GPT-6.3 Astra 以 40/40 居首，Gemini 4 Neon 以 39/40 紧随，失败集中于性能红线、边界条件与运行时异常；BUG_08 的 250～16000 节点实验确认 6 个模型呈 O(n²) 退化并在 16000 节点全部超时，而参考解、GPT-6.3 Astra 与 Step-5 在 16000 节点保持 0.05～0.09 s。统计分析显示模型对差异在 Holm 校正后均不显著，Bootstrap 与权重情景下头名及中后段排名均可变化，因此应结合功能正确性、复杂度、稳定性与效率的多维差异理解评测结果，不宜依据综合得分宣称确定性优劣。本文同时披露了证据链的不对称、12 题弱性能断言与判分隔离边界，给出实测与预测 Token 及成本参数化估算；在补齐官方 API 原始记录与容器级沙箱后，该体系可进一步支撑可复现、可审计的代码生成评测。

## 参考文献

[1] CHEN M, TWOREK J, JUN H, et al. Evaluating large language models trained on code: arXiv:2107.03374[R]. 2021.

[2] AUSTIN J, ODENA A, NYE M, et al. Program synthesis with large language models: arXiv:2108.07732[R]. 2021.

[3] HENDRYCKS D, BASART S, KADAVATH S, et al. Measuring coding challenge competence with APPS[C]//Proceedings of the Neural Information Processing Systems Track on Datasets and Benchmarks. 2021.

[4] LI Y, CHOI D, CHUNG J, et al. Competition-level code generation with AlphaCode[J]. Science, 2022, 378(6624): 1092-1097. DOI:10.1126/science.abq1158.

[5] CASSANO F, GOUWAR J, NGUYEN D, et al. MultiPL-E: A scalable and polyglot approach to benchmarking neural code generation[J]. IEEE Transactions on Software Engineering, 2023, 49(7): 3675-3691. DOI:10.1109/TSE.2023.3267446.

[6] LIU J, XIA C S, WANG Y, et al. Is your code generated by ChatGPT really correct? Rigorous evaluation of large language models for code generation[C]//Advances in Neural Information Processing Systems 36 (NeurIPS 2023). 2023.

[7] JAIN N, HAN K, GU A, et al. LiveCodeBench: Holistic and contamination free evaluation of large language models for code[C]//Proceedings of the Thirteenth International Conference on Learning Representations (ICLR). 2025.

[8] LAI Y, LI C, WANG Y, et al. DS-1000: A natural and reliable benchmark for data science code generation[C]//Proceedings of the 40th International Conference on Machine Learning (ICML). 2023.

[9] DU X, LIU M, WANG K, et al. ClassEval: A manually-crafted benchmark for evaluating LLMs on class-level code generation: arXiv:2308.01861[R]. 2023.

[10] ZHUO T Y, VU M C, CHIM J, et al. BigCodeBench: Benchmarking code generation with diverse function calls and complex instructions[C]//Proceedings of the Thirteenth International Conference on Learning Representations (ICLR). 2025.

[11] LIU T, XU C, MCAULEY J. RepoBench: Benchmarking repository-level code auto-completion systems[C]//Proceedings of the Twelfth International Conference on Learning Representations (ICLR). 2024.

[12] JIMENEZ C E, YANG J, WETTIG A, et al. SWE-bench: Can language models resolve real-world GitHub issues?[C]//Proceedings of the Twelfth International Conference on Learning Representations (ICLR). 2024.

[13] YANG J, JIMENEZ C E, WETTIG A, et al. SWE-agent: Agent-computer interfaces enable automated software engineering[C]//Advances in Neural Information Processing Systems 37 (NeurIPS 2024). 2024.

[14] XIA C S, DENG Y, DUNN S, et al. Agentless: Demystifying LLM-based software engineering agents: arXiv:2407.01489[R]. 2024.

[15] CHEN B, ZHANG F, NGUYEN A Q, et al. CodeT: Code generation with generated tests[C]//Proceedings of the Eleventh International Conference on Learning Representations (ICLR). 2023.

[16] CHEN X, LIN M, SCHÄRLI N, et al. Teaching large language models to self-debug[C]//Proceedings of the Twelfth International Conference on Learning Representations (ICLR). 2024.

[17] SHINN N, CASSANO F, GOPINATH A, et al. Reflexion: Language agents with verbal reinforcement learning[C]//Advances in Neural Information Processing Systems 36 (NeurIPS 2023). 2023.

[18] ZHENG L, CHIANG W L, SHENG Y, et al. Judging LLM-as-a-judge with MT-Bench and Chatbot Arena[C]//Advances in Neural Information Processing Systems 36 (NeurIPS 2023) Datasets and Benchmarks Track. 2023.

[19] PEARCE H, AHMAD B, TAN B, et al. Asleep at the keyboard? Assessing the security of GitHub Copilot's code contributions[C]//2022 IEEE Symposium on Security and Privacy (SP). 2022: 754-768. DOI:10.1109/SP46214.2022.9833571.

[20] 董益宏, 姜雪, 钱家如, 等. 基于大语言模型智能体的代码生成综述[J]. 软件学报, 2026, 37(8): 3089-3115. DOI:10.13328/j.cnki.jos.007593.

[21] 李岩, 杨文章, 张翼, 等. 基于大语言模型的模糊测试研究综述[J]. 软件学报, 2025, 36(6): 2404-2431. DOI:10.13328/j.cnki.jos.007323.

[22] BROWN T B, MANN B, RYDER N, et al. Language models are few-shot learners[C]//Advances in Neural Information Processing Systems 33 (NeurIPS 2020). 2020: 1877-1901.

[23] NIJKAMP E, PANG B, HAYASHI H, et al. CodeGen: An open large language model for code with multi-turn program synthesis[C]//Proceedings of the Eleventh International Conference on Learning Representations (ICLR). 2023.

[24] LI R, ALLAL L B, ZI Y, et al. StarCoder: May the source be with you![J]. Transactions on Machine Learning Research, 2023.

[25] OpenAI. GPT-4 technical report: arXiv:2303.08774[R]. 2023.

[26] COCHRAN W G. The comparison of percentages in matched samples[J]. Biometrika, 1950, 37(3/4): 256-266. DOI:10.1093/biomet/37.3-4.256.

[27] MCNEMAR Q. Note on the sampling error of the difference between correlated proportions or percentages[J]. Psychometrika, 1947, 12(2): 153-157. DOI:10.1007/BF02295996.

[28] WILSON E B. Probable inference, the law of succession, and statistical inference[J]. Journal of the American Statistical Association, 1927, 22(158): 209-212. DOI:10.1080/01621459.1927.10502953.

[29] HOLM S. A simple sequentially rejective multiple test procedure[J]. Scandinavian Journal of Statistics, 1979, 6: 65-70.

[30] EFRON B. Bootstrap methods: another look at the jackknife[J]. The Annals of Statistics, 1979, 7(1): 1-26. DOI:10.1214/aos/1176344552.

[31] MILLER E. Adding error bars to evals: A statistical approach to language model evaluations: arXiv:2411.00640[R]. 2024.

作者简介：王子睿，男，广州华立学院计算机工程学院本科四年级学生。研究方向为大语言模型代码生成评测，涵盖功能正确性、运行性能与统计方法。联系邮箱：2120389738@qq.com
