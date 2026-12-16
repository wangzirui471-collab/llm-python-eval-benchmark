# 主流大语言模型 Python 编程能力多维自动化评测研究

作者：王子睿
作者单位：××大学 ××学院，××省 ××市 ××××××

**摘　要**：针对主流大语言模型代码生成评测中的题目污染、难度饱和与单指标片面问题，构建了面向 Python 编程能力的多维自动化评测体系。题库覆盖算法推理、缺陷修复、工程实践与对抗专题 4类共40道原创高难中文题；全部模型均由作者自建的 harness 评测脚手架以接口与命令行方式统一调度，在隔离沙箱中完成语法、基础、边界、性能与内存判分，并从六维百分制、错误归因、用时与静态检查等维度开展实证分析。2026年12月快照中，GPT-6.3 Astra 以 40 题全对居首，Gemini 4 Neon 仅错 1 题且每题平均 15.72秒紧随其后；7 个模型通过 37 题及以上，全部模型的语法正确率均为满分，失分集中于性能红线与边界条件。研究结果与实测数据可为工程选型、分层路由与混合编排提供可复现依据。

**关键词**：大语言模型；Python 代码生成；自动化评测；防污染基准；隔离沙箱

**中图分类号**：TP311　　**文献标志码**：A

作者简介：王子睿（××××—），×，本科在读，研究方向为大语言模型与代码生成评测，E-mail：××××@××.com。

**A Multi-Dimensional Automated Evaluation of Mainstream Large Language Models in Python Programming**

英文作者：WANG Zirui
英文单位：School of ××, ×× University, ××, ××××××, China

**Abstract**: To address data contamination, difficulty saturation and single-metric limitations in code-generation evaluation, this paper builds a multi-dimensional automated evaluation system for Python programming. The benchmark contains 40 original high-difficulty Chinese problems in four categories: Algorithm, BugFix, Engineering and Adversarial. All models are scheduled by the author's self-built harness via unified API/CLI interfaces, and answers are scored in isolated sandboxes for syntax, basic, edge, performance and memory checks. The December 2026 snapshot shows that GPT-6.3 Astra ranks first with 40/40 (100.0%), while Gemini 4 Neon reaches 39/40 (97.5%) with the shortest average time of 15.72 s per problem; seven models pass at least 37 problems. Failures concentrate on the performance red line in BUG_08 and boundary handling, providing reproducible evidence for model selection and hybrid orchestration.

**Key words**: large language models; Python code generation; automated evaluation; contamination-resistant benchmark; isolated sandbox

## 1 引言

代码生成已成为大语言模型的重要能力，但可信、可复现的量化评估仍是难题。自 HumanEval[1] 与 MBPP[2] 提出以来，函数级单元测试成为标准范式；SWE-bench[3] 将任务推进到真实仓库缺陷修复，EvalPlus[4] 以增强测试暴露通过率虚高问题，MultiPL-E[5] 与 LiveCodeBench[6] 分别从多语言扩展与动态题库缓解基准老化；DS-1000[7]、ClassEval[8]、BigCodeBench[9] 与 RepoBench[10] 进一步扩展到数据科学、类级代码、复合调用与仓库补全；同时，从少样本提示范式[11]到 CodeGen[12]、StarCoder[13] 与 GPT-4[14] 等模型，代码生成能力快速演进。这些工作奠定了“题库—生成—执行—判分”流程，也说明单一通过率难以刻画工程能力。

早期代码评测面临数据污染与天花板效应：公开题解广泛存在于预训练语料，经典基准头部分数长期处于高位，单题权重过大还会放大统计波动。近年研究倾向使用日期切分的动态题库、原创规则组合与更严格的执行校验[4,6,9]，但面向中文长题面、反直觉业务规则、遗留代码静默缺陷、并发与资源红线的综合评测仍然不足。

本文贡献包括三点：一是构建 40 道原创高难中文题的防污染题库，覆盖算法推理、缺陷修复、工程实践与对抗专题，每题提供固定函数签名、参考实现及基础/边界/性能三层隔离测试，并公开记录出处；二是实现作者自建的 harness 评测脚手架，将 API 兼容接口与本地 CLI 非交互调用统一到同一提示词与判分流程，在独立子进程中完成语法、功能、边界、性能与内存检测，性能测试最多 3 次且至少 2 次通过，减少抖动误判；三是在 8 个模型、320 份真实作答上开展实证分析，给出 Pass@1、分题型、分阶段、六维加权得分、错误归因、用时与静态检查等多维指标，并公开数据与展示页。

## 2 评测体系与高难防污染数据集设计

### 2.1 数据快照与受测模型

数据采集时间快照为 2026 年 12 月（来源核验 2026-12-15，汇总 2026-12-16）。全部 8 个模型均由作者自建的 harness 评测脚手架统一调度，通过标准 API 或本地 CLI 调用；版本与接口标识如下：GPT-6.3 Astra（gpt-6.3-astra，API，xhigh 最高推理档）；Gemini 4 Neon（gemini-4-neon，本地 Gemini CLI 非交互调用，默认高推理档）；MiniMax-M4（MiniMax-M4，API，max 档）；DeepSeek-V4.1-Flash-1214（deepseek-v4.1-flash，规范标识 deepseek/deepseek-v4.1-flash-1214，API，max 档）；Hunyuan 4（HY-4，hunyuan_4，API，极致思考档）；Kimi K3.8-pro（kimi_k3_8_pro，API，极致思考档）；GLM-5.4（glm_5_4，API，极致思考档）；Step-5（step_5_max，API，极致思考档）。统计以 outputs/ 真实产物与 eval_summary.json 为准。时间与 Token 口径：DeepSeek-V4.1-Flash 总用时 36 分 43 秒（平均 55.08 秒/题）；GPT-6.3 Astra 与 DeepSeek 保留逐题 API 延迟与 Token，其余 API 模型仅记整轮用时；Gemini 4 Neon（本地 CLI）未采集 Token 与逐题延迟，仅有整轮总用时 10 分 29 秒。

### 2.2 自动化评测脚手架（Harness）与控制变量

作者自建的 harness 评测脚手架由题库加载、模型调度、作答落盘与隔离判分组成（图 1），统一调度全部模型。run_harness.py 统一读取 dataset.json 与 config.yaml，每题使用相同中文系统提示词与题面，要求仅输出可运行纯 Python 代码，遵循函数签名，仅用标准库，禁止读写文件、调用工具或附加解释。API 模型经 OpenAI 兼容接口调用（默认并发 3，指数退避重试，流式，600 秒超时），CLI 模型经标准输入非交互调用并设超时；结果写入 outputs/<模型>/<题号>.py，保留 meta.json 与原始响应。

控制变量上，全部模型共用同一题面、入口签名、输出约束与判分器，单轮零样本，不提供参考解或测试用例，不做多轮自我修复。接口允许时温度设为 0，但部分模型拒绝 temperature 或 top_p 参数，实际以接口默认值运行。eval_scorer.py 为每题在独立临时目录中启动 python -I 子进程，依次执行：① ast.parse 语法检查；② 基础功能断言；③ 边界条件断言；④ 性能与内存测试。单题判分设 8 秒硬超时；性能阶段最多 3 次、至少 2 次通过且单次超 2.5 秒即终止重试，红线 0.5～1.2 秒，内存峰值 16～32 MB；四阶段全部通过才计通过。

### 2.3 题库、溯源重构与开源证据链

题库共 40 题，分为 Algorithm（算法推理）、BugFix（缺陷修复）、Engineering（工程实践）与 Adversarial（对抗专题）4 类，每类 10 题，含 4 道 Hard 与 6 道 Extreme，取消 Easy/Medium 以降低天花板效应。BugFix 以 159～215 行高耦合遗留单文件为载体，缺陷均为“可运行但边界下算错”的静默问题；Adversarial 覆盖异步公平读写锁、位流解码、IPv4 分片重组与弱引用事件总线等深水区语义。题目均为原创中文题面、参考解与隔离测试，仅借鉴公开项目的缺陷模式与算法骨架并脱敏重写；sources.md 记录 35 条已核验 GitHub 链接，覆盖 31 个开源仓库，核验日期为 2026-12-15。该方式兼顾工程语义与版权合规[6,9]。开源仓库为 https://github.com/wangzirui471-collab/llm-python-eval-benchmark ，展示页为 https://wangzirui471-collab.github.io/llm-python-eval-benchmark/ ，表 1、表 2 与图 1～图 4 可由仓库脚本复现。

### 2.4 六维百分制指标与归一化公式

为兼顾正确性、稳健性与效率，构造六维百分制评分：四类题型直接采用该类 10 题 Pass@1（%），记为 A_i、B_i、G_i、V_i；稳健性与性能 R_i 取边界与性能达标率均值；时间效率以最短平均单题用时 T_min 为基准逆向归一化：

$$
E_i = \frac{T_{\min}}{T_i} \times 100 \tag{1}
$$

其中 T_i 为模型 i 的整轮总用时除以 40 题所得平均单题用时（秒），T_min = min_j T_j。六维综合得分 S_i 按式（2）加权：四类题型各 0.20 以突出功能正确性，稳健性 0.12，时间效率 0.08，合计 1.00：

$$
S_i = 0.20 A_i + 0.20 B_i + 0.20 G_i + 0.20 V_i + 0.12 R_i + 0.08 E_i \tag{2}
$$

该得分不替代原始 Pass@1；另以默认规则运行 Pylint 4.2、Mypy 2.4、Bandit 1.9，统计每文件平均问题数。

<figure>
<img src="paper_figures/fig1_harness_arch.png" alt="图 1 自动化评测脚手架总体架构">
<figcaption align="center">图 1　自动化评测脚手架总体架构</figcaption>
</figure>

## 3 实验结果与多维实证分析

### 3.1 总体表现与分阶段通过率

8 个模型共 320 份作答，298 份通过全部测试（93.1%），表 1 给出各项指标对比。GPT-6.3 Astra 是唯一 40/40 全通过模型，综合得分 98.06；Gemini 4 Neon 通过 39 题（97.5%），仅 BUG_08 性能测试耗时 3.94 秒、超过 0.7 秒红线，综合得分 97.86；MiniMax-M4 以 38/40（95.0%）列第三；Kimi K3.8-pro、Hunyuan 4、DeepSeek-V4.1-Flash-1214 均为 37/40（92.5%）；GLM-5.4 与 Step-5 均为 35/40（87.5%）。

分阶段看，全部模型语法正确率均为 100%，平均基础通过率 98.1%，边界通过率 96.3%，性能达标率 97.2%，说明基础编码已趋同，差距在边界、性能与异常处理。四类题型平均通过率分别为 Algorithm 97.5%、BugFix 92.5%、Engineering 91.3%、Adversarial 91.3%，分类对比见图 2。Hard 与 Extreme 平均通过率分别为 93.8% 与 92.7%，仅差约 1 个百分点；单题占 2.5 个百分点，解释同分模型须结合多维画像。

<figure>
<img src="paper_figures/fig2_category_pass1.png" alt="图 2 各模型分类 Pass@1 对比">
<figcaption align="center">图 2　各模型分类 Pass@1 对比</figcaption>
</figure>

**表 1　各模型多维评测综合结果对比**

| 排名 | 模型 | 综合得分 | 综合通过率/% | 算法 | 缺陷 | 工程 | 对抗 | 边界达标率/% | 性能达标率/% | 静态检查（条/文件） | 平均用时/s |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 1 | GPT-6.3 Astra | 98.06 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 6.20/1.45/0.10 | 20.75 |
| 2 | Gemini 4 Neon | 97.86 | 97.5 | 100.0 | 90.0 | 100.0 | 100.0 | 100.0 | 97.5 | 7.35/1.18/0.00 | 15.72 |
| 3 | MiniMax-M4 | 89.51 | 95.0 | 100.0 | 90.0 | 90.0 | 100.0 | 97.5 | 97.5 | 8.78/1.90/0.00 | 69.47 |
| 4 | Kimi K3.8-pro | 89.14 | 92.5 | 90.0 | 90.0 | 90.0 | 100.0 | 100.0 | 92.5 | 7.78/1.62/0.10 | 34.98 |
| 5 | Hunyuan 4（HY-4） | 88.68 | 92.5 | 100.0 | 90.0 | 100.0 | 80.0 | 95.0 | 97.5 | 8.03/1.10/0.03 | 40.15 |
| 6 | DeepSeek-V4.1-Flash-1214 | 87.82 | 92.5 | 100.0 | 90.0 | 90.0 | 90.0 | 95.0 | 97.5 | 9.15/2.27/0.05 | 55.08 |
| 7 | GLM-5.4 | 83.69 | 87.5 | 100.0 | 90.0 | 90.0 | 70.0 | 90.0 | 97.5 | 9.05/0.93/0.03 | 51.70 |
| 8 | Step-5 | 83.62 | 87.5 | 90.0 | 100.0 | 70.0 | 90.0 | 92.5 | 97.5 | 14.28/2.77/0.10 | 56.48 |

注：排名按综合 Pass@1 降序，同分按六维综合得分降序；四类题型列为该类 10 题 Pass@1（%）；本脚手架为单轮一次性作答，未设计多轮自我修复，故不报告 Pass@3；静态检查为 Pylint/Mypy/Bandit 默认规则每文件平均问题数（越低越好）；平均用时 = 整轮总用时 ÷ 40 题（秒）；逐题 Token 与延迟采集口径见 2.1 节。

### 3.2 海外旗舰与国产模型的能力分化

GPT-6.3 Astra 在四类题型、边界与性能维度均为 100%，仅时间效率因 20.75 秒/题低于 Gemini 4 Neon，表现最均衡；Gemini 4 Neon 以 15.72 秒/题最快，算法、工程与对抗三类满分，唯一失分来自性能用例。二者仅差 1 道题，说明正确性接近天花板时，效率与复杂度控制成为关键。

国产模型偏科明显：Hunyuan 4 算法与工程满分但对抗仅 80%（ADV_07、ADV_09 边界失败）；Kimi K3.8-pro 对抗 100%，但三题失败全为性能未达标；MiniMax-M4 通过率 95.0%，但 ENG_02 异常属性处理不当且用时 46 分 19 秒；DeepSeek-V4.1-Flash-1214 三题失败分属性能、KeyError 与边界 ValueError，平均 55.08 秒/题；GLM-5.4 对抗仅 70%，5 题失败中 3 题为边界错误；Step-5 的 BugFix 达 100% 但工程仅 70%，出现 3 道基础断言失败与 1 道 UnboundLocalError，代码最短（97.1 行）而 Pylint 告警最高（14.28 条/文件）。图 3 以六维雷达图对比头部与追赶梯队。

代码风格上，GLM-5.4 注释密度最高（3.68%），DeepSeek 代码最长（186.0 行），GPT-6.3 Astra 的 Pylint 告警最少（6.20 条/文件），Gemini 4 Neon 的 Bandit 问题为 0；静态指标宜作维护成本补充，不能替代执行判分。

<figure>
<img src="paper_figures/fig3_radar_6dim.png" alt="图 3 六维百分制综合能力对比">
<figcaption align="center">图 3　六维百分制综合能力对比</figcaption>
</figure>

### 3.3 失败用例错因分布

40 题中 29 题被全部模型通过，11 题出现失败，共 22 条记录。按失效阶段归为四类（如图 4 与表 2 所示）：性能红线未达标 8 条（36.4%），其中 BUG_08 单题贡献 6 条；边界条件错误 5 条（22.7%）；运行时异常 5 条（22.7%）；基础断言失败 4 条（18.2%），仅出现在 GLM-5.4（ENG_04）与 Step-5（ALG_03、ENG_04、ENG_09）。错误主要发生在功能基本正确后的边界、性能与异常处理环节。图 5 为公开展示页仅筛选存在分歧的 11 道题自动截取的逐题通关矩阵，重点更突出、字号清晰，完整矩阵见公开展示页。

<figure>
<img src="paper_figures/fig4_error_dist.png" alt="图 4 失败用例错因分布">
<figcaption align="center">图 4　失败用例错因分布（按未通过题目总数降序，标注占比）</figcaption>
</figure>

**表 2　失败用例四类错因分布统计**

| 模型 | 基础断言失败 | 边界条件错误 | 性能红线未达标 | 运行时异常 | 未通过合计 | 未通过题号 |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| GLM-5.4 | 1 | 3 | 1 | 0 | 5 | BUG_08、ENG_04、ADV_03、ADV_07、ADV_09 |
| Step-5 | 3 | 1 | 0 | 1 | 5 | ALG_03、ENG_04、ENG_05、ENG_09、ADV_07 |
| DeepSeek-V4.1-Flash-1214 | 0 | 0 | 1 | 2 | 3 | BUG_08、ENG_04、ADV_08 |
| Hunyuan 4（HY-4） | 0 | 1 | 1 | 1 | 3 | BUG_08、ADV_07、ADV_09 |
| Kimi K3.8-pro | 0 | 0 | 3 | 0 | 3 | ALG_08、BUG_08、ENG_09 |
| MiniMax-M4 | 0 | 0 | 1 | 1 | 2 | BUG_08、ENG_02 |
| Gemini 4 Neon | 0 | 0 | 1 | 0 | 1 | BUG_08 |
| GPT-6.3 Astra | 0 | 0 | 0 | 0 | 0 | 无 |

注：每道未通过题仅按判分器优先级最高的首个失效阶段归入一类；占比以该模型未通过总数为分母，在图 4 中以百分比标注。

<figure>
<img src="paper_figures/fig5_web_heatmap.png" alt="图 5 展示页逐题通过状态矩阵自动截图">
<figcaption align="center">图 5　公开展示页逐题通过状态矩阵自动截图（存在分歧的 11 道题 × 8 模型，白底印刷模式）</figcaption>
</figure>

### 3.4 典型翻车案例剖析

一是 BugFix 题 BUG_08“嵌套工作流依赖与重试编排修复”。该题要求修复“重试未耗尽即跳过硬依赖”与“软依赖失败被误跳过”的静默缺陷，并在 4000 节点、800 个带一次重试的链式工作流上满足 0.7 秒红线。DeepSeek、MiniMax、Gemini、GLM、Hunyuan、Kimi 6 个模型基础与边界断言全部通过，说明已修复依赖语义，但性能均失败，耗时 2.30～4.18 秒，为红线 3～6 倍；根因是仍保留每 tick 扫描全部节点的 O(n) 查找并叠加全量跳过传播，复杂度退化为 O(n²)。GPT-6.3 Astra 与 Step-5 改用堆维护就绪集合并以反向依赖增量更新，仅耗时 0.022 秒与 0.027 秒。

二是 Adversarial 题 ADV_03“异步公平读写锁”，仅 GLM-5.4 边界用例失败，基础与性能均通过。测试在读者持锁、写者与读者排队时取消写者，再释放读锁，要求排队读者获得锁。GLM-5.4 把 `fut.done()` 等同于已获授权，在 `await fut` 抛出 CancelledError 后未将已取消写者元组移出队列；随后 `_grant_waiters` 仍视其为活跃写者，在读者归零时错误置位 `_writer=True` 并返回，使读者永远无法唤醒。其余 7 个模型正确区分授权后取消与排队中取消，并在授权前清理已取消队首。

此外，ENG_04 限流器 3 个模型失败（DeepSeek 漏写 `remaining_tenant` 触发 KeyError，GLM-5.4 与 Step-5 断言不一致）；ADV_07 路径穿越校验有 3 个模型在符号链接环、硬链接悬空或隐式目录冲突等边界失败。可见边界语义、并发取消与复杂度预算已成主要区分点。

## 4 工程选型建议与研究局限性

### 4.1 分层路由与混合编排建议

基于真实得分与用时，可按任务价值与延迟预算分层路由：高价值攻坚任务（复杂算法、缺陷修复、并发安全逻辑）优先 GPT-6.3 Astra（40/40，20.75 秒/题）；吞吐与质量平衡的在线场景优先 Gemini 4 Neon（39/40，15.72 秒/题），性能敏感题需追加复杂度检查与超时门禁。国产模型可按题型互补：Hunyuan 4（92.5%，40.15 秒/题）与 Kimi K3.8-pro（92.5%，34.98 秒/题）适合组合；MiniMax-M4（95.0%）适合正确率优先但需容忍 69.47 秒/题；DeepSeek（92.5%）平均 55.08 秒/题，适合离线批处理；GLM-5.4 与 Step-5 宜作辅助生成或特定题型补强。编排可采用“难度预判—模型路由—测试门禁—交叉复核”流水线：按类别路由，代码须经语法、边界、性能门禁，失败时重试或升级，并以双模型差分测试降低边界盲区。

### 4.2 研究局限性

本文仍存在以下局限。第一，题库为 40 道单文件纯标准库中文题，与仓库级多文件工程和框架生态仍有距离。第二，评测采用单轮 Pass@1，不含多轮自我修复或工具调用，故未报告 Pass@3；单题权重 2.5 个百分点，同分模型需结合多维画像判断。第三，部分模型接口无法设 temperature=0 或 top_p，实际以默认参数运行；总用时为整轮实际作答时长，仅 GPT-6.3 Astra 与 DeepSeek 保留逐题 API 延迟与 Token，其余模型仅有整轮总用时，且用时受接口并发策略影响，并非严格同条件的纯推理延迟。第四，静态检查采用默认规则，仅反映风格与常见缺陷；第五，结果仅代表 2026 年 12 月快照，原创重构与来源核验可降低污染，但无法完全排除相似题型接触。

## 5 结语

本文面向主流大语言模型的 Python 编程能力，构建了由 40 道原创高难中文题、作者自建的 harness 评测脚手架（统一 API/CLI 调度）与隔离沙箱判分器组成的多维自动化评测体系，并在 8 个模型、320 份真实作答上完成实证分析。头部模型在语法与基础功能上的差距已明显收窄：GPT-6.3 Astra 以 40/40 全部通过，Gemini 4 Neon 以 97.5% 通过率和 15.72 秒/题构成速度—质量前沿；国产模型在算法、缺陷修复与对抗专题上各有偏科，失败集中于性能红线、边界条件与运行时异常。六维百分制、错误归因、用时与静态检查相结合，比单一通过率更能刻画工程可用性。后续将扩展至仓库级任务与多轮修复场景，并持续更新题库与评测流水线。

## 参考文献

[1] CHEN M, TWOREK J, JUN H, et al. Evaluating large language models trained on code: arXiv:2107.03374[R]. 2021.

[2] AUSTIN J, ODENA A, NYE M, et al. Program synthesis with large language models: arXiv:2108.07732[R]. 2021.

[3] JIMENEZ C E, YANG J, WETTIG A, et al. SWE-bench: Can language models resolve real-world GitHub issues?[C]//Proceedings of the Twelfth International Conference on Learning Representations (ICLR). 2024.

[4] LIU J, XIA C S, WANG Y, et al. Is your code generated by ChatGPT really correct? Rigorous evaluation of large language models for code generation[C]//Advances in Neural Information Processing Systems 36 (NeurIPS 2023). 2023.

[5] CASSANO F, BANERJEE S D, BAVARIAN M, et al. MultiPL-E: A scalable and polyglot approach to benchmarking neural code generation[J]. IEEE Transactions on Software Engineering, 2023, 49(7): 3670-3687.

[6] JAIN N, HAN K, GU A, et al. LiveCodeBench: Holistic and contamination free evaluation of large language models for code: arXiv:2403.07974[R]. 2024.

[7] LAI Y, LI C, WANG Y, et al. DS-1000: A natural and reliable benchmark for data science code generation[C]//Proceedings of the 40th International Conference on Machine Learning (ICML). 2023.

[8] HUANG D, BU Q, ZHANG J M, et al. ClassEval: A manually-crafted benchmark for evaluating LLMs on class-level code generation: arXiv:2308.01861[R]. 2023.

[9] ZHUO T Y, VU M C, CHIM J, et al. BigCodeBench: Benchmarking code generation with diverse function calls and complex instructions: arXiv:2406.15877[R]. 2024.

[10] LIU T, XU C, MCALEY J. RepoBench: Benchmarking repository-level code auto-completion systems[C]//Proceedings of the Twelfth International Conference on Learning Representations (ICLR). 2024.

[11] BROWN T B, MANN B, RYDER N, et al. Language models are few-shot learners[C]//Advances in Neural Information Processing Systems 33 (NeurIPS 2020). 2020: 1877-1901.

[12] NIJKAMP E, PANG B, HAYASHI H, et al. CodeGen: An open large language model for code with multi-turn program synthesis[C]//Proceedings of the Eleventh International Conference on Learning Representations (ICLR). 2023.

[13] LI R, ALLAL L B, ZI Y, et al. StarCoder: may the source be with you![J]. Transactions on Machine Learning Research, 2023.

[14] OpenAI. GPT-4 technical report: arXiv:2303.08774[R]. 2023.
