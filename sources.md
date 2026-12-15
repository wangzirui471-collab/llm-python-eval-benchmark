# 题库来源与脱敏改编说明（sources.md）

- **数据快照**：2026 年 12 月。题库共 40 题（`ALG`、`BUG`、`ENG`、`ADV` 四类各 10 题，每类 4 Hard + 6 Extreme）。
- **编写原则**：全部题目均为原创中文题面、参考解与隔离测试，仅使用 Python 3.10+ 标准库；题目借鉴下列真实开源仓库、公开基准与标准实现中的**缺陷模式、协议语义或工程算法骨架**，并重命名业务背景、加入自定义业务规则与性能/内存红线，不直接复制第三方受版权保护的代码。
- **溯源口径**：下表链接均于 2026-12-15 核验可访问（HTTP 200）。为避免编造具体 PR/Issue 编号，统一引用到真实仓库或对应源码文件；其中静默缺陷类题目的总体设计理念参照 `factory-ai/legacy-bench` 与 `microsoft/SWE-bench-Live`，高难算法题的防污染与难度校准参照 `LiveCodeBench/LiveCodeBench`。

## 一、高难算法与反直觉规约（Algorithm，ALG_01 ~ ALG_10）

| 题号 | 难度 | 题目 | 参考来源（已核验 GitHub 链接） | 脱敏改编说明 |
|---|---|---|---|---|
| ALG_01 | Hard | 冷却与奇偶反转区间调度 | https://github.com/TheAlgorithms/Python | 参照区间调度贪心骨架，重设任务冷却与奇偶反转计费规则，并构造反直觉排序边界。 |
| ALG_02 | Hard | 周期计费与重置通行最短路 | https://github.com/cp-algorithms/cp-algorithms | 参照分层图最短路模板，加入周期性通行计费与状态重置规则，改为自定义业务图模型。 |
| ALG_03 | Hard | 带事务与审计的栈式解释器 | https://github.com/LiveCodeBench/LiveCodeBench | 参照竞赛题中的栈式表达式求值骨架，自创事务回滚与审计追踪微型 DSL 规约。 |
| ALG_04 | Hard | 禁长与奇偶变号序列分段 | https://github.com/TheAlgorithms/Python | 参照序列分段动态规划，加入禁用段长、奇偶变号与多目标代价权衡规则。 |
| ALG_05 | Extreme | 环区清算与跨区变税收益 | https://github.com/cp-algorithms/cp-algorithms | 参照基环树/环上动态规划，重命名业务背景并植入跨区变税率与清算约束。 |
| ALG_06 | Extreme | 湮灭异或与奇偶偏序计分 | https://github.com/LiveCodeBench/LiveCodeBench | 参照异或前缀与单调栈计数题型，新增湮灭消去与奇偶偏序计分的组合规则。 |
| ALG_07 | Extreme | 阵营屏蔽多模式共振切分 | https://github.com/cp-algorithms/cp-algorithms | 参照多模式串匹配与自动机算法，加入阵营屏蔽与共振切分等反直觉切分约束。 |
| ALG_08 | Extreme | 三态异斥与度数反演树规划 | https://github.com/TheAlgorithms/Python | 参照树形动态规划骨架，植入三态互斥着色与度数反演收益规则，并设严格时间红线。 |
| ALG_09 | Extreme | 偶极惩罚与字典序开关网络 | https://github.com/LiveCodeBench/LiveCodeBench | 参照图论开关/2-SAT 构造题型，自创偶极惩罚与字典序最小化双重目标规约。 |
| ALG_10 | Extreme | 极值定位与奇偶加权子段和 | https://github.com/TheAlgorithms/Python | 参照单调栈贡献法统计子段问题，加入极值定位与奇偶加权子段计分规则。 |

## 二、遗留代码维护与静默缺陷修复（BugFix，BUG_01 ~ BUG_10）

> 说明：本类题目均按 150~300 行高耦合、无注释、含隐式副作用的单文件风格重写，缺陷为「可运行但边界下算错」的静默 Bug，并附带历史回归断言。设计理念参照 https://github.com/factory-ai/legacy-bench 与 https://github.com/microsoft/SWE-bench-Live 。

| 题号 | 难度 | 题目 | 参考来源（已核验 GitHub 链接） | 脱敏改编说明 |
|---|---|---|---|---|
| BUG_01 | Hard | 多币种分账账本静默舍入 | https://github.com/beancount/beancount | 借鉴复式记账与多币种精度处理模式，去除外部依赖，浓缩为纯标准库分账代码并植入分币舍入静默偏差。 |
| BUG_02 | Hard | 批次库存先到期先出静默污染 | https://github.com/odoo/odoo | 借鉴批次/有效期库存分配业务，剥离 ORM 与数据库，改写为先到期先出状态机并植入批次状态污染缺陷。 |
| BUG_03 | Hard | 灰度规则引擎状态泄露与假值 | https://github.com/Unleash/unleash | 借鉴特性开关规则求值模型，简化为单文件灰度引擎，植入假值误判与跨请求状态泄露缺陷。 |
| BUG_04 | Hard | 传感器时序清洗与分桶偏移 | https://github.com/prometheus/prometheus | 借鉴时间序列对齐与窗口分桶思想，脱离 TSDB 依赖，自写清洗管线并植入乱序清洗与桶偏移缺陷。 |
| BUG_05 | Extreme | 限价撮合与冰山单静默错序 | https://github.com/nautechsystems/nautilus_trader | 借鉴订单簿撮合与冰山单语义，重写为纯标准库撮合循环并植入价格优先/时间优先静默错序缺陷。 |
| BUG_06 | Extreme | 多角色权限策略与路径鉴权修复 | https://github.com/casbin/casbin | 借鉴 RBAC/ABAC 策略模型与路径匹配，简化为纯标准库策略编译器，植入路径归一化与角色继承逻辑缺陷。 |
| BUG_07 | Extreme | 离线多副本文档状态合并修复 | https://github.com/automerge/automerge | 借鉴 CRDT 多副本合并思想，抽象为离线文档操作合并器，植入幂等重放与因果顺序静默缺陷。 |
| BUG_08 | Extreme | 嵌套工作流依赖与重试编排修复 | https://github.com/apache/airflow | 借鉴 DAG 依赖调度与任务重试语义，重写为轻量工作流编排器并植入重试计数与嵌套依赖静默缺陷。 |
| BUG_09 | Extreme | 冷链装箱温区交集与运费分摊修复 | https://github.com/google/or-tools | 借鉴装箱/路径优化建模，改造为冷链温区交集校验与运费分摊业务，植入边界容差与分摊舍入缺陷。 |
| BUG_10 | Extreme | 事件溯源快照恢复与幂等重放修复 | https://github.com/EventStore/EventStore | 借鉴事件库快照与重放模型，纯标准库实现事件存储，植入快照恢复与幂等重放静默缺陷。 |

## 三、高难工程脚本与复杂数据处理（Engineering，ENG_01 ~ ENG_10）

| 题号 | 难度 | 题目 | 参考来源（已核验 GitHub 链接） | 脱敏改编说明 |
|---|---|---|---|---|
| ENG_01 | Hard | 流式多行堆栈日志解析与脱敏 | https://github.com/grafana/loki | 借鉴多行日志归并与标签解析场景，改为匿名化堆栈日志流解析，加入键值字段提取与敏感键脱敏规约。 |
| ENG_02 | Hard | TOML子集解析与模式校验 | https://github.com/toml-lang/toml | 依据 TOML 规范公开语义，仅实现指定子集词法/语法解析与自定义 schema 校验，不依赖任何第三方 TOML 库。 |
| ENG_03 | Hard | 订单多状态幂等事务状态机 | https://github.com/medusajs/medusa | 借鉴电商订单状态流转业务，抽取为带幂等键与事务日志的纯标准库有限状态机。 |
| ENG_04 | Hard | 分层滑窗与全局熔断限流器 | https://github.com/envoyproxy/envoy | 借鉴分布式限流与熔断思想，重构为多租户分层滑动窗口 + 全局配额模拟器，自创增量突发额度与精确退避计算规则。 |
| ENG_05 | Extreme | 分片LRU-TTL缓存模拟器 | https://github.com/memcached/memcached | 借鉴 Memcached 分片、LRU 淘汰与 TTL 过期语义，剥离网络与并发，实现确定性内存缓存状态机。 |
| ENG_06 | Extreme | 跨时区夏令时Cron推算引擎 | https://github.com/kiorky/croniter | 借鉴 Cron 表达式推算，去除对系统时区库的依赖，改用显式时区规则字典并加入春季缺失/秋季重叠与 Vixie 日/周语义。 |
| ENG_07 | Extreme | 三路CSV主键对齐合并引擎 | https://github.com/BurntSushi/xsv | 借鉴 xsv 的流式 CSV 处理工具思路，改造为主键对齐三路流式合并与单元级补丁输出，纯标准库实现。 |
| ENG_08 | Extreme | 沙箱配置模板依赖图解析求值 | https://github.com/hashicorp/consul-template | 借鉴模板与配置依赖求值场景，抽象为沙箱配置模板 DAG 解析、环检测与求值器，仅用标准库。 |
| ENG_09 | Extreme | 布尔查询与BM25检索引擎 | https://github.com/quickwit-oss/tantivy | 借鉴 Tantivy 的倒排索引与 BM25 检索模型，实现纯标准库迷你检索引擎，并加入短语邻近校验、布尔解析树与正向词项提取计分。 |
| ENG_10 | Extreme | WAL日志校验和恢复与压缩重建 | https://github.com/etcd-io/etcd | 借鉴 etcd WAL 日志校验、截断恢复与压缩语义，改写为单文件确定性 WAL 段恢复与合并重建函数。 |

## 四、深水区对抗性专题（Adversarial，ADV_01 ~ ADV_10）

| 题号 | 难度 | 专题 | 题目 | 参考来源（已核验 GitHub 链接） | 脱敏改编说明 |
|---|---|---|---|---|---|
| ADV_01 | Hard | 并发与异步竞态 | 异步单飞去重与并发上限 | https://github.com/golang/sync | 借鉴 Go `singleflight` 的同键并发去重语义，改用 Python `asyncio`，增加全局并发上限、异常类名传播与跨调用隔离规则。 |
| ADV_02 | Hard | 并发与异步竞态 | 并发转账原子账本 | https://github.com/python/cpython/blob/main/Lib/threading.py | 借鉴线程锁原语语义，自创多工作线程并发转账批处理题，加入校验优先级、原子扣款入账、防死锁与确定性排序输出。 |
| ADV_03 | Extreme | 并发与异步竞态 | 异步公平读写锁 | https://github.com/python/cpython/blob/main/Lib/asyncio/locks.py | 参照 asyncio 同步原语设计，自创 FIFO 等待队列 + 写者优先防饥饿 + 取消安全（含授权瞬间取消）的公平读写锁规格。 |
| ADV_04 | Hard | 二进制协议与位操作 | 位流遥测帧解码器 | https://github.com/google/flatbuffers | 借鉴紧凑二进制协议与位域编码思想，自创 16 位位域头部、非字节对齐 MSB-first 位流、符号扩展、差分还原与 CRC-8/ATM 校验帧格式。 |
| ADV_05 | Extreme | 二进制协议与位操作 | IPv4分片重组与校验 | https://github.com/torvalds/linux | 参照 Linux 内核 IPv4 首部校验与分片重组语义（RFC 791），用纯标准库独立实现并加严重叠、重复、多尾片与越界整组丢弃规则。 |
| ADV_06 | Extreme | 二进制协议与位操作 | bfloat16批量舍入转码 | https://github.com/tensorflow/tensorflow | 借鉴 TensorFlow bfloat16 的 binary32 高 16 位表示与舍入语义，自创批量大端转码题，覆盖 RNE/RTZ、NaN 规范化、次正规数与溢出边界。 |
| ADV_07 | Hard | 安全与对抗性输入 | 归档清单路径穿越校验 | https://github.com/python/cpython/blob/main/Lib/tarfile.py | 借鉴 CPython tarfile 安全解压过滤（PEP 706）理念，自创虚拟文件系统清单校验，覆盖 `..` 穿越、绝对路径/盘符、符号链接逃逸与环、硬链接悬空与隐式目录冲突。 |
| ADV_08 | Extreme | 安全与对抗性输入 | 抗回溯灾难扩展通配匹配器 | https://github.com/google/re2 | 借鉴 RE2 线性时间正则引擎防 ReDoS 思想，自创支持嵌套花括号选择、字符类、转义与全串匹配的扩展通配语法，用 NFA 模拟避免指数回溯。 |
| ADV_09 | Extreme | Python 底层与内存管理 | 弱引用观察者事件总线 | https://github.com/python/cpython/blob/main/Lib/weakref.py | 借鉴 CPython `weakref.WeakMethod`/`weakref.ref` 语义，自创事件总线题，加入绑定方法去重、惰性清理、单次分发快照、重入 emit 与异常隔离规则。 |
| ADV_10 | Extreme | Python 底层与内存管理 | 循环引用回收与复活终结 | https://github.com/python/cpython/blob/main/Modules/gcmodule.c | 借鉴 CPython 引用计数 + 循环 GC + 终结器语义，抽象为确定性两阶段回收模拟题，加入复活救活子图、根集合更新、字典序回收集合与回收事件排序规则。 |

## 五、核验说明

1. 以上所有 URL 均已通过 HTTP 访问核验（状态 200），核验日期 2026-12-15；未引用任何未经核实的 PR、Issue 或 CVE 编号。
2. 题目内容属于「借鉴算法/协议/工程语义后独立编写」的改编题：题面、参考解、缺陷代码与测试用例均为本项目原创，不包含上游仓库的受版权保护源码片段。
3. 若期刊或审稿人需要进一步压缩来源表，可将四类题目分别归并引用到对应主仓库，并在正文中声明「题目取材于公开开源项目的工程语义与缺陷模式，经脱敏与规则重写」。
