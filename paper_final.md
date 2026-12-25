# 面向复杂 Python 编程任务的大语言模型多维自动化评测方法与实证研究

作者：王子睿
作者单位：广州华立学院 计算机工程学院，广东 广州 511325

**摘　要**：针对代码生成评测中的数据污染、单指标片面、统计显著性缺失与复杂度验证不足，构建含算法推理、缺陷修复、工程实践与对抗专题 4 类 40 道原创高难中文题的多维自动化评测体系，设置四阶段独立判分与六维百分制评分。基于 11 个模型（9 接口调用与 2 命令行工具）440 份真实作答，开展威尔逊区间、科克伦 Q、55 对麦克尼马尔检验、自助重抽样、权重敏感性与 BUG_08 的 250～16000 节点扩展实验。结果 411/440（93.41%）完整通过，421/440（95.68%）功能通过；GPT-6.3 Astra 与 gemini helium 以 40/40 并列第 1，Gemini 4 Neon 39/40 列第 3，kimi-K3.2 flash 与 MiniMax-M4 38/40 并列第 4，hy4.1 flash 35/40 速度居第 3。7 个模型在 BUG_08 呈二次复杂度退化；配对检验 Q=17.5926（50 万次置换 p=0.0633），霍尔姆校正后无模型对显著。判分为临时目录子进程隔离而非完整安全沙箱。

**关键词**：大语言模型；Python 代码生成；自动化评测；统计稳健性；复杂度扩展；可复现性

**中图分类号**：TP311　　**文献标志码**：A

**A Multi-Dimensional Automated Evaluation Method and Empirical Study of Large Language Models for Complex Python Programming Tasks**

英文作者：WANG Zirui
英文单位：College of Computer Engineering, Guangzhou Huali College, Guangzhou 511325, China

**Abstract**: To address data contamination, single-metric bias, missing statistical significance, and insufficient complexity validation in code-generation evaluation, this paper builds a multi-dimensional automated evaluation framework for complex Python tasks. The benchmark contains 40 original high-difficulty Chinese problems across Algorithm, BugFix, Engineering, and Adversarial categories, scored through four independent stages (syntax, basic, edge, and performance) and a six-dimensional percentage score. Using 440 real responses from 11 large language models (9 API-based and 2 CLI-based), we report Wilson intervals, Cochran's Q with 500,000 permutations and pairwise exact McNemar tests, paired bootstrap ranking, leave-one-question-out analysis, and weight sensitivity, alongside a 250–16,000 node scaling experiment on BUG_08. Overall, 411/440 (93.41%) responses pass all stages and 421/440 (95.68%) pass functional checks. GPT-6.3 Astra and gemini helium tie for first at 40/40 (100%), followed by Gemini 4 Neon at 39/40 (97.5%), kimi-K3.2 flash and MiniMax-M4 at 38/40 (95.0%), and hy4.1 flash at 35/40 (87.5%) with the third-fastest turnaround. Failures concentrate on performance thresholds, edge cases, and runtime exceptions, with seven models exhibiting quadratic degradation on BUG_08. Cochran's Q equals 17.5926 (permutation p = 0.0633), and zero of 55 pairs remain significant after Holm adjustment. Scoring uses isolated temporary-directory subprocesses rather than a full security sandbox.

**Key words**: large language models; Python code generation; automated evaluation; statistical robustness; complexity scaling; reproducibility

## 1 引言

代码生成是大语言模型的核心能力之一，也是检验其推理、规划与工程实现水平的重要任务。早期函数级基准 HumanEval[1] 与 MBPP[2] 以单元测试通过率衡量生成代码的功能正确性；APPS[3] 与 AlphaCode[4] 将评测推进到竞赛级复杂问题。随后，MultiPL-E[5] 扩展了多语言覆盖，EvalPlus[6] 通过增强测试暴露弱测试集高估，LiveCodeBench[7] 采用滚动时间窗口缓解数据污染；DS-1000[8]、ClassEval[9]、BigCodeBench[10] 与 RepoBench[11] 分别面向数据科学、类级代码、复合库调用与仓库补全。面向真实软件工程，SWE-bench[12] 以 GitHub 议题修复为任务，SWE-agent[13] 与 Agentless[14] 探索了智能体式与简化流程的修复范式；测试生成、自调试与反思式改进[15-17] 则表明执行反馈能提升代码质量。与此同时，LLM-as-a-Judge[18] 降低了人工评测成本，代码安全研究[19] 提醒生成代码可能引入供应链风险，国内综述[20-21] 也系统梳理了智能体代码生成与智能测试进展；大模型规模扩展与预训练范式[22-25] 构成了上述能力的共同基础。

然而，现有评测仍存在四方面不足。其一，公开基准题目和题解易进入预训练语料，单纯依赖通过率难以区分记忆与泛化，且主流模型在简单题目上的天花板效应使区分度下降。其二，单一一次性通过率无法刻画边界条件、运行时异常、性能复杂度与维护代价，更缺少置信区间、配对检验与权重敏感性分析，名次差异常被过度解释。其三，面向中文长题面、反直觉业务规则与遗留代码静默缺陷的高难原创题仍较少，且性能测试的断言强度与规模扩展性缺少核查。其四，不少评测对执行路径、接口配置与隔离边界交代不清，将单轮快照或非完整沙箱表述为严格统一实验，损害可复现性与结论可信度。

本文构建 40 道原创高难中文 Python 题与可复现评测脚手架及判分器，基于 11 个模型、440 份真实作答开展多维实证与统计稳健性分析，并系统披露数据证据链、判分隔离边界与成本口径。主要贡献包括：一是提出覆盖算法推理、缺陷修复、工程实践与对抗专题的题库与四阶段独立判分流程，并公开来源核验与一键复现材料；二是给出六维百分制评分及威尔逊区间、科克伦 Q、麦克尼马尔精确检验、自助重抽样、单题剔除与权重情景分析，量化名次不确定性，并开展同系列新旧模型三组代际对比；三是通过 250～16000 节点扩展实验揭示 BUG_08 上 7 个模型二次复杂度退化与 4 个模型近线性实现的机理差异，并核查 12 道弱性能断言题；四是按原始记录审计模型身份与采集路径，明确指出判分仅为临时目录子进程隔离，并给出实测与预测词元开销及成本口径。

围绕上述工作，本文回答 5 个研究问题：问题一，11 个模型在总体、四类题型、两档难度与四阶段上的表现及三组代际演进特征如何？问题二，失败集中在哪些语义与复杂度机理，BUG_08 的规模扩展规律如何？问题三，11 模型差异是否统计显著，排名对重抽样、单题剔除与评分权重是否稳健？问题四，题库及判分器质量与证据链边界如何影响结论可信度？问题五，结合用时、运行性能与预算口径，工程选型与后续基准建设应如何取舍？

## 2 相关工作

### 2.1 代码生成基准的演进

表 1 对比了代表性基准与本文工作的定位。已有工作从函数级单元测试[1-2]扩展到增强测试[6]、动态防污染题库[7]、库调用与类级场景[8-10]及真实仓库修复[11-12]，但大多以单一通过率为主，对资源红线、复杂度退化与统计不确定性报告不足。面向中文高难综合任务、把算法推理、缺陷修复、工程实践与对抗专题四类合并在同一快照下比较，并同时报告统计稳健性与复杂度曲线的工作仍较缺乏。

**表 1　代表性代码生成基准与本文工作对比**

| 基准/工作 | 任务形态与规模 | 场景/语言 | 主要评测维度 | 统计稳健性 | 复杂度/资源约束 |
| :--- | :--- | :--- | :--- | :---: | :---: |
| HumanEval[1] | 164 道函数题 | Python 函数补全 | 单元测试通过率 | 单次通过率 | 无 |
| MBPP[2] | 约千道入门题 | Python 基础编程 | 单元测试通过率 | 一次性通过率 | 无 |
| EvalPlus[6] | HumanEval+/MBPP+ | Python 增强测试 | 严格正确性 | 通过率 | 无 |
| LiveCodeBench[7] | 持续更新多源题 | Python 竞赛/算法 | 防污染与多阶段评测 | 时间窗口 | 部分时间限制 |
| ClassEval[9] | 100 道类级任务 | Python 类与方法 | 类级功能正确性 | 通过率 | 无 |
| BigCodeBench[10] | 1 140 道复合任务 | Python 库调用 | 多函数/库组合正确性 | 通过率 | 无 |
| SWE-bench[12] | 2 294 个真实议题 | 真实开源仓库 | 仓库级缺陷修复 | 解决率 | 无显式红线 |
| 本文工作 | 40 道原创中文高难题 | Python 单文件四类 | 四阶段+六维+统计+复杂度 | 威尔逊/重抽样/敏感性 | 时间/内存红线与规模曲线 |

注：表中规模为代表性文献报告值（HumanEval 164 道、MBPP 约千道、ClassEval 100 道、BigCodeBench 1 140 道、SWE-bench 2 294 个议题实例）；本文为 40 道原创题，表中“统计稳健性”与“复杂度/资源约束”两列用于对比评测设计维度。

### 2.2 自动判分、统计评估与证据透明

判分器层面，EvalPlus[6] 与 LiveCodeBench[7] 证明了测试强度与动态题库对防止高估的重要性；CodeT[15] 与自调试[16] 提示生成测试或执行反馈可提升判分充分性，但也会引入额外成本与实现差异。统计层面，配对二分类比较常用科克伦 Q 检验[26] 与麦克尼马尔检验[27]，单比例区间可采用威尔逊方法[28]，多重比较需用霍尔姆等校正[29]；重抽样排名与区间估计可借助自助重抽样法[30]，而面向语言模型评测的误差条方法学[31] 强调把题目与采样变异纳入不确定性。本文据此把统计检验、重抽样与权重敏感性纳入主结果，而不把单一名次当作结论。

## 3 评测体系设计与方法

### 3.1 数据快照、11 模型口径与采集路径

数据快照为 2026 年 12 月：初始 8 个模型于 2026-12-16 冻结（320 份作答），2026-12-25 按完全一致的冻结中文题面、纯标准库约束与三阶段隔离判分器同口径扩充至 11 个模型、440 份真实作答。全部 11 款模型按调用方式划分为 **9 款接口调用模型**（GPT-6.3 Astra、kimi-K3.2 flash、MiniMax-M4、Kimi K3.1 Pro、Hunyuan 4、DeepSeek-V4.1-Flash、hy4.1 flash、GLM-5.4、Step-5）与 **2 款命令行工具调用模型**（gemini helium、Gemini 4 Neon）。

按采集留证审计，原有 8 模型中实际由脚手架采集并留存逐题记录与原始响应的为 GPT-6.3 Astra 与 DeepSeek-V4.1-Flash（后者前 11 题经官方直连成功，其余 29 题因直连返回 402/401 失败改经 OpenCode Go 网关，网关映射关系未经服务方独立核验）；其余 6 款原有模型仅有 40 份作答文件与整轮用时记录。2026-12-25 新增的 3 款模型中：gemini helium 采用命令行工具逐题独立子会话串行完成（零外部工具调用），留存全部 40 份答卷与逐题耗时明细表，总用时 3187.245 s（53 分 07 秒，单题均值 79.68 s）；kimi-K3.2 flash 经接口调用在单会话内连续完成，留存全部 40 份答卷与定稿间隔耗时明细，总用时 1921.727 s（32 分 02 秒，单题均值 48.04 s）；hy4.1 flash 经接口调用按四大题型分批完成，留存全部 40 份答卷与完整做题时间记录，总用时 972.0 s（16 分 12 秒，单题均值 24.30 s）。由于各模型分属不同客户端或接口采集渠道，本文跨模型结论应理解为同一中文题面快照下的横向对比，而非严格同接口参数的受控对照。

DeepSeek-V4.1-Flash 的计时口径沿用已核定方案：前 11 题（ALG_01–ALG_10、BUG_01）在官方直连阶段活动跨度为 559.641 s，其余 29 题经 OpenCode Go 网关的原始三段会话跨度合计 6300 s（逐题延迟均值 242.74 s，受网关排队与重试影响）；按前 11 题直连活动跨度外推 40 题得 2035.06 s（33 分 55 秒，平均 50.88 s/题）作为计分估算用时，原始 6300 s 保留追溯，低于并发度 3 理论下界 3236.58 s 的人工估算值 2203 s 已废弃。

### 3.2 题库构建与来源核验

题库共 40 题，分为算法推理（Algorithm）、缺陷修复（BugFix）、工程实践（Engineering）与对抗专题（Adversarial）4 类，每类 10 题（4 道困难题 + 6 道极难题）。题面全部为原创中文长题并给出固定函数签名、参考解与基础/边界/性能三层测试；每个模型每题仅允许输出纯 Python 标准库代码，不调用外部工具、不读写文件。缺陷修复题以 159～215 行高耦合遗留单文件为载体，缺陷表现为可运行但边界下算错的静默问题；对抗专题覆盖异步公平读写锁、位流解码、IPv4 分片重组、弱引用事件总线与路径穿越校验等语义。溯源文档记录了 35 条已核验开源仓库链接，覆盖 31 个仓库（2026-12-15 核验）；公开仓库与在线展示站提供题库、脚本、11 模型数据快照与图表复现入口。

公开基准的污染无法完全排除：虽然题目为原创重构，但模型仍可能接触过相似题型与通用算法模式。为降低风险，本文强调固定种子、多阶段测试与规模扩展复核；题库固定为 40 题、不再扩充，以保持纵向对比口径一致。

### 3.3 自动化判分、隔离边界与质量核查

判分器 eval_scorer.py 在每题独立的临时目录中启动带隔离参数的 Python 子进程执行待测代码与测试，传入最小化环境变量白名单，单题总超时 8 s；2026-12-25 修复了 Windows 隔离参数下子进程中文报错序列化编码转义问题，确保所有未通过原因无损呈现简体中文。四阶段独立运行、不短路：语法检查、基础用例、边界用例与性能用例；全部通过才计单题完整通过，基础与边界同时通过记为功能通过。性能阶段最多执行 3 次、至少 2 次通过，单次耗时超过 2.5 s 即提前终止重试；时间红线为 0.5～1.2 s，内存上限为 16～32 MB，该内存指标为 Python 对象分配峰值，不是系统物理内存占用。

必须明确隔离边界：该机制是临时目录、子进程、最小环境变量与超时构成的**进程级隔离**，不是容器级完整安全沙箱，未实现网络隔离、只读文件系统与硬件资源硬配额，待测代码与测试代码仍在同一子进程内执行。故本文结论仅适用于常规模型输出，不宣称可防御恶意代码。对全部 440 份作答静态检查未发现网络连接、文件读写或篡改判分器行为。

题库与判分器质量审查结果：40 道题的参考解在隔离判分器中全部通过（40/40），题面、参考解与入口函数签名一致，随机用例均采用固定种子。逐题审查识别出 12 题的性能测试只含弱断言（ALG_01、ALG_02、ALG_04、ALG_05、ALG_07、ALG_08、ALG_09、ALG_10、BUG_01、BUG_02、BUG_05、ENG_05），仅校验返回类型、长度或非负范围而未在大规模输入校验精确值。主实验保留原始测试口径不变；针对 ALG_01 另行构造加固版精确断言（40000/10000 规模期望值 3505348 与 1630869）对照验证，真实作答加固前后均通过，而大输入直接返回常数的作弊解被成功拦截。其余 11 题标记为后续加固项。

静态代码质量检查采用 Pylint 4.2、Mypy 2.4 与 Bandit 1.9 默认规则，对全部 11 款模型共 440 份答卷真实扫描统计每文件平均问题数；此类指标用于反映代码规范与维护线索，低告警不等同于无逻辑缺陷。

<figure>
<img src="paper_figures/fig1_harness_arch.png" alt="图 1 11 模型评测体系、数据证据链与隔离判分流程">
<figcaption align="center">图 1　11 模型评测体系、数据证据链与隔离判分流程</figcaption>
</figure>

### 3.4 六维评分、统计检验与复杂度实验设计

四类题型分别取 10 题的完整通过率（%）记为 A、B、G、V；稳健性 R 取边界达标率与性能达标率的算术平均；效率 E 以 11 个模型中最短平均单题用时为基准逆向归一化。中间量 R、E 全程不预先舍入，仅最终综合得分 S 保留 2 位小数：

$$
E_i = \frac{T_{\min}}{T_i} \times 100 \tag{1}
$$

$$
S_i = 0.20 A_i + 0.20 B_i + 0.20 G_i + 0.20 V_i + 0.12 R_i + 0.08 E_i \tag{2}
$$

式中：A_i、B_i、G_i、V_i 分别为模型 i 在算法推理、缺陷修复、工程实践、对抗专题四类各 10 题上的完整通过率（%）；R_i 为边界与性能阶段通过率的均值；T_i 为模型 i 整轮计分总用时除以 40 题的平均单题用时（秒/题），T_min 在全部 11 个模型中仍为 Gemini 4 Neon 的 15.725 s/题，因此原有 8 模型的效率维与六维综合分在扩容后保持精确不变。效率维反映整轮端到端吞吐速度，不等同于纯模型推理延迟，本文同时报告不含效率维的排名情景（见 4.3 节）。

统计方法如下：对每个模型 40 题通过率计算威尔逊 95% 置信区间[28]；对 11×40 配对二值矩阵做科克伦 Q 检验[26]（以 40 道题为配对区组、11 个模型为组别，自由度 10），同时报告卡方近似概率与 500,000 次题内置换检验概率（并先在程序内复算原 8 模型子矩阵强制核验 Q=11.1481、p≈0.1323）；对全部 55 个模型对做双侧精确麦克尼马尔检验[27] 并以霍尔姆法[29] 控制族错误率。排名不确定性采用 10,000 次配对题项自助重抽样[30-31]，另开展单题剔除、6 种权重情景比较与 10,000 次局部/全局权重扰动分析。

BUG_08 复杂度扩展实验覆盖全部 11 个模型与参考解，负载与性能测试同构（长度 250～16000 节点任务链，每规模每模式重复 3 次，在独立子进程中分别测试纯耗时模式与内存追踪模式），并以最小二乘拟合双对数斜率估计经验复杂度指数 p。

### 3.5 实验环境与复现配置

复核主机环境为 Windows 11 64 位，处理器为 AMD Ryzen 7 7840H（8 核 16 线程），物理内存 16 GB，Python 3.12.5；依赖库含 NumPy、Matplotlib、Pillow、PyYAML、python-docx 与 Playwright，静态检查工具为 Pylint 4.2.0、Mypy 2.4.1 与 Bandit 1.9.4。判分器采用单题子进程 8 s 超时、性能阶段最多 3 次至少 2 次达标机制，新增 3 款模型全部未通过题、临界耗时题与 BUG_08 均额外完成 2 次独立复测，结果 100% 稳定一致。

## 4 实验结果与讨论

### 4.1 总体表现、三组代际对比与阶段差异

11 个模型共 440 份真实作答，完整通过 **411/440（93.41%）**，功能通过（基础与边界均过）**421/440（95.68%）**，表 2 给出完整多维对比。按完整通过数降序、同数按六维综合得分降序排列，形成清晰的四个梯队：第一梯队由 GPT-6.3 Astra（40/40，六维 98.06）与新增命令行模型 gemini helium（40/40，六维 93.58）并列第 1，二者是全部 11 模型中唯二实现 40 题全通的模型；Gemini 4 Neon 以 39/40（97.5%，六维 97.85）紧随其后居第 3。第二梯队由新增模型 kimi-K3.2 flash（38/40，六维 90.47）与 MiniMax-M4（38/40，六维 89.51）并列第 4。第三梯队为 Kimi K3.1 Pro（37/40，89.15）、Hunyuan 4（37/40，88.68）与 DeepSeek-V4.1-Flash（37/40，88.02）并列第 6。第四梯队为新增模型 hy4.1 flash（35/40，86.43）、GLM-5.4（35/40，83.68）与 Step-5（35/40，83.63）并列第 9。

**表 2　11 款大语言模型多维评测综合结果对比**

| 模型 | 综合得分 | 综合通过率/% | 算法 | 缺陷 | 工程 | 对抗 | 边界达标率/% | 性能达标率/% | 静态检查（条/文件） | 平均用时/s |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| GPT-6.3 Astra | 98.06 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 6.20/1.45/0.10 | 20.75 |
| gemini helium | 93.58 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 8.68/1.30/0.12 | 79.68 |
| Gemini 4 Neon | 97.85 | 97.5 | 100.0 | 90.0 | 100.0 | 100.0 | 100.0 | 97.5 | 7.35/1.18/0.00 | 15.72 |
| kimi-K3.2 flash | 90.47 | 95.0 | 80.0 | 100.0 | 100.0 | 100.0 | 100.0 | 97.5 | 9.35/3.02/0.00 | 48.04 |
| MiniMax-M4 | 89.51 | 95.0 | 100.0 | 90.0 | 90.0 | 100.0 | 97.5 | 97.5 | 8.78/1.90/0.00 | 69.47 |
| Kimi K3.1 Pro | 89.15 | 92.5 | 90.0 | 90.0 | 90.0 | 100.0 | 100.0 | 92.5 | 7.78/1.62/0.10 | 34.98 |
| Hunyuan 4 | 88.68 | 92.5 | 100.0 | 90.0 | 100.0 | 80.0 | 95.0 | 97.5 | 8.03/1.10/0.03 | 40.15 |
| DeepSeek-V4.1-Flash | 88.02 | 92.5 | 100.0 | 90.0 | 90.0 | 90.0 | 95.0 | 97.5 | 9.15/2.27/0.05 | 50.88 |
| hy4.1 flash | 86.43 | 87.5 | 100.0 | 90.0 | 80.0 | 80.0 | 92.5 | 95.0 | 7.78/1.52/0.03 | 24.30 |
| GLM-5.4 | 83.68 | 87.5 | 100.0 | 90.0 | 90.0 | 70.0 | 90.0 | 97.5 | 9.05/0.93/0.03 | 51.70 |
| Step-5 | 83.63 | 87.5 | 90.0 | 100.0 | 70.0 | 90.0 | 92.5 | 97.5 | 14.28/2.77/0.10 | 56.48 |

注：按完整通过率降序、同分按六维综合得分降序排列；四类题型列为该类 10 题完整通过率（%）；四阶段独立运行统计、不短路，表 3 仅按判分优先级归入首个触发失效阶段；静态检查依次为 Pylint/Mypy/Bandit 每文件平均问题数；平均用时为整轮计分总用时 ÷ 40 题（DeepSeek 为前 11 题直连外推估算值 2035.06 s，原始网关跨度 6300 s 保留追溯）。

同系列新旧模型的三组代际对比揭示了清晰的能力与效率权衡特征。第一组，**gemini helium 对比 Gemini 4 Neon**：完整通过率由 39/40（97.5%）提升至 40/40（100.0%），彻底攻克前代唯一失分的 BUG_08 性能红线，且 40 题代码压测中位耗时仅 0.0683 s 居全榜最快；代价是 40 题独立会话极高深度思考使整轮总用时由 629 s 增至 3187.245 s（单题均值 79.68 s），在含 8% 效率权重的六维综合分上反而低于前代（93.58 对 97.85），在不计用时时则以 100.00 分与 GPT-6.3 Astra 并列榜首。第二组，**kimi-K3.2 flash 对比 Kimi K3.1 Pro**：完整通过率由 37/40（92.5%）跃升至 38/40（95.0%），六维综合分由 89.15 升至 90.47，一举攻克前代在 BUG_08 与 ENG_09 的两处性能超时，实现缺陷修复、工程实践与对抗专题三类全部 10/10 满分，但算法推理仍留有 2 题失分（ALG_03 运行异常与 ALG_08 性能超时）。第三组，**hy4.1 flash 对比 Hunyuan 4**：作为轻量快响版本，整轮总用时由 1606 s（40.15 s/题）大幅压缩至 972.0 s（24.30 s/题，提速 39.5%，居全榜第 3 快），算法推理保持 10/10 满分，但完整通过率由 37/40（92.5%）降至 35/40（87.5%），除延续前代 BUG_08、ADV_07、ADV_09 三题短板外新增 ENG_02 与 ENG_08 两题工程失分；凭借速度优势，其六维综合分达 86.43，领先同为 35/40 的 GLM-5.4 与 Step-5 近 2.8 分。

分阶段与分题型看，全部 11 款模型语法正确率均为 100%（440/440），基础通过率 97.95%（431/440），边界通过率 96.59%（425/440），性能达标率 97.27%（428/440）。四类题型 11 模型均值分别为算法推理 96.36%、缺陷修复 93.64%、工程实践 91.82% 与对抗专题 91.82%（图 2）；困难题（93.75%）与极难题（93.18%）均值仅差 0.57 个百分点。图 3 的六维雷达清晰展现了第一梯队与其余梯队在吞吐效率、稳健性与对抗专题上的分化。静态扫描显示，GPT-6.3 Astra 的 Pylint 告警最低（6.20 条/文件），hy4.1 flash 与 Kimi K3.1 Pro 并列 7.78 条/文件，kimi-K3.2 flash、MiniMax-M4 与 Gemini 4 Neon 的 Bandit 安全告警均为 0。

<figure>
<img src="paper_figures/fig2_category_pass1.png" alt="图 2 11 款模型四类题型完整通过率对比">
<figcaption align="center">图 2　11 款模型四类题型完整通过率对比</figcaption>
</figure>

<figure>
<img src="paper_figures/fig3_radar_6dim.png" alt="图 3 11 款模型六维百分制综合能力对比">
<figcaption align="center">图 3　11 款模型六维百分制综合能力对比</figcaption>
</figure>

### 4.2 失败机理、新增模型错因剖析与 BUG_08 复杂度扩展

40 题中有 28 题被全部 11 款模型通过，12 题存在分歧，全部 440 份作答共产生 29 条未通过记录。按判分器首个触发失效阶段归因（图 4、表 3），依次为性能红线未达标 10 条（34.5%）、边界条件错误 7 条（24.1%）、运行时异常 6 条（20.7%）与基础断言失败 6 条（20.7%）。

重点剖析新增两款有错题模型的精确代码根因。其一，**kimi-K3.2 flash 的 2 题失分**：ALG_03（栈式解释器）在基础用例回滚或退栈边界触发 `IndexError: pop from empty list` 运行时异常；ALG_08（树形规划）基础与边界全过，但大规模压测耗时 2.3457 s 超过 2 s 性能上限，延续了 Kimi 系列在该题上的常数因子偏高问题。其二，**hy4.1 flash 的 5 题失分**（经 2 次独立复测结果 100% 一致）：BUG_08 基础与边界全对，但每时间步全量遍历节点与传播跳过状态，4000 节点压测耗时 2.3484 s（复测 2.3466～2.4908 s）超 0.7 s 红线；ENG_02（配置解析校验）处理嵌套节表头 `[db.primary]` 时路径指针偏移，误将键值挂载至顶层 `primary` 而非 `db.primary`，触发基础断言失败；ENG_08（配置模板求值）在 `default` 过滤器回退默认值后短路跳过后续 `quote` 管道过滤器，导致边界断言失配（同时成为 11 模型下新增的第 12 道分歧题）；ADV_07（归档路径穿越校验）在隐式目录与显式目录连续出现后误判已接收文件为悬空硬链接，导致基础、边界与性能断言均失败；ADV_09（弱引用事件总线）在对象被垃圾回收后提前清除令牌记录，导致首次退订返回 `False` 违背“已回收对象首次退订仍返回 `True`”的边界契约。图 5 直观展示了全部 12 道分歧题在 11 款模型上的通关矩阵。

**表 3　11 款模型失败用例四类错因分布统计**

| 模型 | 基础断言失败 | 边界条件错误 | 性能红线未达标 | 运行时异常 | 未通过合计 | 未通过题号 |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| GLM-5.4 | 1 | 3 | 1 | 0 | 5 | BUG_08、ENG_04、ADV_03、ADV_07、ADV_09 |
| Step-5 | 3 | 1 | 0 | 1 | 5 | ALG_03、ENG_04、ENG_05、ENG_09、ADV_07 |
| hy4.1 flash | 2 | 2 | 1 | 0 | 5 | BUG_08、ENG_02、ENG_08、ADV_07、ADV_09 |
| DeepSeek-V4.1-Flash | 0 | 0 | 1 | 2 | 3 | BUG_08、ENG_04、ADV_08 |
| Hunyuan 4 | 0 | 1 | 1 | 1 | 3 | BUG_08、ADV_07、ADV_09 |
| Kimi K3.1 Pro | 0 | 0 | 3 | 0 | 3 | ALG_08、BUG_08、ENG_09 |
| MiniMax-M4 | 0 | 0 | 1 | 1 | 2 | BUG_08、ENG_02 |
| kimi-K3.2 flash | 0 | 0 | 1 | 1 | 2 | ALG_03、ALG_08 |
| Gemini 4 Neon | 0 | 0 | 1 | 0 | 1 | BUG_08 |
| GPT-6.3 Astra | 0 | 0 | 0 | 0 | 0 | 无 |
| gemini helium | 0 | 0 | 0 | 0 | 0 | 无 |

注：每道未通过题按判分器优先级最高的首个失效阶段归入一类；全部 440 份作答共 29 条未通过记录。

<figure>
<img src="paper_figures/fig4_error_dist.png" alt="图 4 11 款模型失败用例错因分布">
<figcaption align="center">图 4　11 款模型失败用例错因分布（按未通过总数降序，标注占全部 29 条失败比例）</figcaption>
</figure>

<figure>
<img src="paper_figures/fig5_web_heatmap.png" alt="图 5 存在分歧的 12 道题 11 模型通关热力矩阵">
<figcaption align="center">图 5　存在分歧的 12 道题 11 模型通关热力矩阵（按错误类型分色标注）</figcaption>
</figure>

在 BUG_08 复杂度扩展实验（图 6）中，11 款模型呈现出泾渭分明的两极分化：通过该题的 4 款模型（GPT-6.3 Astra、gemini helium、kimi-K3.2 flash、Step-5）与参考解均采用优先队列/邻接表增量维护就绪任务，在 250～16000 节点规模下经验复杂度指数 p 为 1.07～1.24（参考解 1.22、GPT-6.3 Astra 1.24、gemini helium 1.15、kimi-K3.2 flash 1.23、Step-5 1.07），在 4000 节点仅耗时 0.0135～0.0247 s，在 16000 节点仍稳定在 0.0454～0.1019 s。其余 7 款未通过模型（原 6 款失败模型及新增 hy4.1 flash）因每时间步全量扫描任务与传播跳过状态，经验复杂度指数 p 高达 1.99～2.24（其中 hy4.1 flash 拟合 p=2.24，4000 节点扩展实测 4.736 s，8000 节点部分超时 16.65 s/>20 s，16000 节点 3 次均超 15 s 上限），全部呈典型 O(n²) 退化。内存方面，全部 11 款模型在 4000 节点 Python 分配峰值仅 0.52～3.03 MB（hy4.1 flash 为 2.90 MB），远低于 24 MB 红线，再次证实 BUG_08 的区分本质在于算法时间复杂度而非内存占用或功能正确性。

<figure>
<img src="paper_figures/fig6_bug08_scaling.png" alt="图 6 11 款模型在 BUG_08 250～16000 节点下的时间与内存扩展">
<figcaption align="center">图 6　11 款模型在 BUG_08 250～16000 节点下的时间与内存扩展曲线（中位数与超时截尾）</figcaption>
</figure>

### 4.3 统计显著性与排名稳健性

各模型 40 题完整通过率的威尔逊 95% 置信区间依然大幅重叠（图 7a）：40/40 的两款满分模型为 [91.24, 100.00]%，39/40 的 Gemini 4 Neon 为 [87.12, 99.56]%，38/40 的两款模型为 [83.50, 98.62]%，37/40 的三款模型为 [80.14, 97.42]%，35/40 的三款模型为 [73.89, 94.54]%。

配对总体差异检验方面，程序先对原 8 模型子矩阵复算验证得 Q=11.1481（df=7，卡方近似 p=0.1323），与 2026-12-20 核定基准完全一致。扩展至 11 模型（40 题区组、11 模型组别、自由度 10）后，**科克伦 Q = 17.5926，卡方近似 p = 0.0622，500,000 次题内置换检验 p = 0.0633（标准误 ±0.0003）**。可见扩容后组间差异呈现出比 8 模型更强的边缘趋势，但在 0.05 显著性水平下仍未达到总体显著，这不代表各模型能力等效，而主要受限于 40 题样本量及 28/40 题全员通过的天花板效应。进一步开展全部 **55 对**双侧精确麦克尼马尔检验：最小原始 p 值为 0.0625（出现在 40/40 模型对比 35/40 模型，不一致对 5/0），**连原始 p 均未低于 0.05，霍尔姆多重校正后 0 对显著（最小校正 p = 1.0000）**。

10,000 次配对题项自助重抽样进一步刻画了排名不确定性：按通过率口径，由于 GPT-6.3 Astra 与 gemini helium 均 40/40 全通，在任何重抽样下二者均 100% 并列头名（平均并列排名 1.89，95% 区间 [1.5, 3.0]），Gemini 4 Neon 有 36.8% 的概率在未抽中 BUG_08 时并列第 1；按六维综合得分口径，GPT-6.3 Astra 与 Gemini 4 Neon 的独占第 1 概率分别为 53.0% 与 47.0%，而 gemini helium 受整轮耗时拖累在综合分下排第 3 的概率居高（进前 3 概率 64.4%）。单题剔除分析表明，只要剔除 BUG_08 一题，Gemini 4 Neon 即与 GPT-6.3 Astra、gemini helium 三者同为 39/39 并列第 1，且在综合得分口径下反超至第 1。

6 种评分权重情景进一步凸显了效率权重对排名的重塑作用（图 7b）：在基准权重、强化稳健性与稳健 0.15 三种情景下，GPT-6.3 Astra 居第 1、Gemini 4 Neon 第 2、gemini helium 第 3；在六维等权情景（效率权重提高至 1/6）下，速度最快的 Gemini 4 Neon 以 98.12 分反超 GPT-6.3 Astra（95.96 分），且高速新模型 hy4.1 flash 名次由第 9 跃升至第 6；在不计用时与仅类别通过率两种情景下，**GPT-6.3 Astra 与 gemini helium 同以 100.00 分并列第 1**，Gemini 4 Neon 退居第 3。10,000 次局部与全局权重扰动模拟中，GPT-6.3 Astra 与 Gemini 4 Neon 夺得第 1 的概率分别为 60.2%/39.8%（局部）与 32.7%/67.3%（全局）。题项层面，11 模型样本下内部一致性 KR-20 由 8 模型时的 0.462 升至 0.496（奇偶折半相关 0.144，Spearman-Brown 0.252），ADV_07 的校正题总相关达 0.653 区分度最强，但整体仍提示需要保持多维梯队解读而非执着于微弱分差。

<figure>
<img src="paper_figures/fig7_robustness.png" alt="图 7 11 款模型通过率置信区间与评分权重情景下的名次变化">
<figcaption align="center">图 7　11 款模型通过率威尔逊 95% 区间与 6 种评分权重情景下的名次变化</figcaption>
</figure>

### 4.4 证据链、判分质量与复现边界

对 11×40=440 个评测单元格逐项核查确认无缺失文件、无重复统计，且网页端、论文成稿与仓库汇总三方数据逐项一致。离线重判与统计脚本均已开源并支持一键复现。证据链局限在于：原始 8 模型中仅 GPT-6.3 Astra 与 DeepSeek-V4.1-Flash 留存逐题接口日志与词元统计，其余 6 款原有模型仅有作答源码与整轮用时记录；新增 3 模型完整保留了 40 份源码与实测计时记录，但未统一经由同一官方接口计费网关采集，因此跨模型比较仍须注意采集通道差异。同时，判分隔离仍为进程级隔离而非容器安全沙箱，12 道弱性能断言题除 ALG_01 完成加固对照外其余 11 题留待后续版本升级。

### 4.5 词元预算、实测代码性能与工程选型

词元与成本方面，保留两款具备实测接口日志模型的参考基线：GPT-6.3 Astra 40 题输入 52,354、输出 122,612、合计 174,966 词元；DeepSeek-V4.1-Flash 40 题输入 52,043、输出 699,342、合计 751,385 词元。在 2/8 元每百万词元与 10/40 元每百万词元两种参数化情景（仅为量级估算，不是厂商报价）下，两模型 40 题参考成本分别约 1.09/5.70 元与 5.43/28.49 元；上述成本仅作工程预算辅助参考，不纳入六维能力评分。

为区分模型生成耗时与生成代码本身的运行效率，本文同时统计全部 440 份作答在性能压测阶段的实测耗时。全部 11 模型 40 题压测中位耗时范围为 0.0683～0.1361 s：其中新增 **gemini helium 以 0.0683 s 居全榜最快**，kimi-K3.2 flash（0.0799 s）与 GPT-6.3 Astra（0.0844 s）分列第 2、3 位，Gemini 4 Neon（0.0872 s）与 MiniMax-M4（0.0916 s）紧随其后；hy4.1 flash（0.1361 s）与 GLM-5.4（0.1231 s）生成代码的平均运行效率相对偏慢。这表明深度思考投入较长的模型（如 gemini helium）虽生成端耗时高，但往往能产出时间复杂度更优、运行更快的代码。

工程选型可按可靠性、生成时延与代码运行效率三维分层：追求零缺陷且兼顾合理吞吐时首选 **GPT-6.3 Astra**（40/40、20.75 s/题）；离线高可靠编译与极致代码运行性能场景可选 **gemini helium**（40/40、压测中位 0.0683 s 全榜最快），但须接受较长生成耗时；追求极速交互响应且对单题复杂度可配门禁时首选 **Gemini 4 Neon**（15.72 s/题、39/40）；国产接口模型中，**kimi-K3.2 flash** 在缺陷修复、工程与对抗三类全通（38/40），适合作为工程与重构主力并辅以算法复杂度审查，**MiniMax-M4**、**Kimi K3.1 Pro**、**Hunyuan 4** 与 **DeepSeek-V4.1-Flash** 适合按题型互补交叉复核，而 **hy4.1 flash**（24.30 s/题、算法满分）适合低时延算法辅助与快速原型生成，在工程解析与复杂边界场景建议接入自动测试门禁。

## 5 有效性威胁与工程建议

构建效度方面，单文件纯标准库题库仍不同于包含多模块依赖与工具调用的真实仓库工程；12 道弱性能断言题（仅 ALG_01 完成加固对照）可能高估大输入精确值正确性。内部效度方面，11 款模型涵盖 9 款接口调用与 2 款命令行工具调用，不同批次与通道在会话上下文与并发策略上存在差异，难以剥离纯模型权重与采样参数影响；进程级隔离也不能防御刻意对抗判分器的恶意输出。外部效度方面，40 题样本规模较小且 28 题全员通过，困难与极难两档通过率仅差 0.57 个百分点，结论局限于 2026 年 12 月快照与当前题集。统计结论效度方面，11 模型总体配对检验呈边缘趋势（p=0.0633）但未达 0.05 显著性阈值，55 对两两比较经霍尔姆校正后无一显著，且排名对效率权重敏感。

后续改进建议：第一，保持 40 题核心题集连续性，逐步补齐全部模型的统一官方接口日志与实测词元账单；第二，将判分隔离升级至容器级只读只算沙箱，并完成其余 11 道弱性能断言题的精确值校验加固；第三，引入针对复杂时间复杂度与边界状态机的多轮自调试评测，结合在线交互看板持续追踪新一代模型演进。

## 6 结语

本文构建了面向复杂 Python 编程任务的 40 题原创高难中文评测体系与四阶段隔离判分流程，并将实证样本同口径扩展至 11 款主流模型、440 份真实作答。整体完整通过率为 93.41%（411/440），功能通过率为 95.68%（421/440）；GPT-6.3 Astra 与新增命令行模型 gemini helium 以 40/40 并列榜首，Gemini 4 Neon（39/40）、kimi-K3.2 flash（38/40）与 MiniMax-M4（38/40）紧随其后，轻量快响模型 hy4.1 flash 以 35/40 取得全榜第 3 快的整轮效率与算法满分。250～16000 节点 BUG_08 扩展实验清晰分离出 4 款近线性实现与 7 款 O(n²) 退化模型。统计分析表明，11 模型总体配对检验统计量 Q=17.5926（50 万次题内置换 p=0.0633），55 对精确配对检验经霍尔姆校正后均不显著，且排名随效率权重与单题剔除发生显著变动。工程应用与学术评价应跳出单一总分排名，综合考察功能正确性、算法复杂度、边界稳健性与吞吐效率的多维权衡。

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
