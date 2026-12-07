---
name: algosynth
description: 使用 AlgoSynth 进行 GPU 优先的程序枚举、标量汇编与数组循环优化、从样例合成算法、自定义 Lean 类型搜索、有限多项式指数三角函数族的积分解法搜索、数学证明与可恢复的搜索器策略优化。用于用户要求暴力搜索、超级优化、形式化验证、积分求解、归纳证明、实测加速或让搜索器继续改进自身时。
---

# AlgoSynth

把目标落实为可执行候选、范围明确的 Lean 证明和可复查的实际测量。配套引擎是 [LIghtJUNction/algosynth](https://github.com/LIghtJUNction/algosynth)；本技能包含流程、输入检查和文本样例。

## 选择准确的模型和入口

1. 找到现有引擎目录与 `bin/algosynth`，阅读当前命令的 `--help`，按引擎 README 补齐构建。复用已存在的环境和用户指定的预算。
2. 明确输入/输出类型、位宽、溢出、状态、数组访问和可观察副作用。保留原问题，使用能准确表达它的模型。
3. 按下表选择入口；需要完整示例时读 [references/workflows.md](references/workflows.md)。

| 材料和目标 | 入口 | 实际候选/证明范围 |
| --- | --- | --- |
| 两个 uint64 的输入输出样例 | `synth EXAMPLES.json` | 31 操作码累加器程序；证明有限样例 |
| 受支持的纯标量汇编 | `optimize FILE.s --format asm` | 解析的完整函数返回值等价 |
| 任意语言的可执行参考算法 | `optimize EXECUTABLE --format oracle` | 适配为两个十进制 uint64 输入、一个输出；可加 `--spec` |
| Lean 标量参考函数 | `optimize FILE.lean --format lean` | 顶层 `reference (x y : BitVec 64) : BitVec 64` |
| 数组循环样例 | `synth-loop PROBLEM.json` | 显式 foreach 模板与有限操作池，模板 `body` 为空 |
| 显式 foreach 参考循环 | `optimize-loop PROBLEM.json` | 完整状态转移等价，再归纳至所有有限数组 |
| 自定义 Lean 输入/输出/候选类型 | `search-lean PROBLEM.lean` | 用户定义的有限 `Grammar.layer` 与求值器 |
| 任意 Lean 命题 | `prove FILE.lean --goal Namespace.statement` | 有限 tactic 组合，可扩展归纳与命名引理 |
| 受支持实函数族的积分题目 | `solve-calculus INPUT.json` | 有限基底和有界有理系数的原函数；认证需 Mathlib v4.36.0 |
| 表达式字符串或文本文件中的原函数题目 | `solve-math EXPRESSION` 或 `solve-math FILE --file` | 有理系数多项式，可乘 `exp(a*x+b)`；独立 SymPy 求导检查 |
| 搜索器继续改进自身 | `self-search --out DIR` 或 `--resume DIR` | 有限标量 CUDA 执行策略；测量合格后保存最佳计划并继续 |

标量 ABI 是纯函数 `uint64_t(uint64_t,uint64_t)`，模 `2^64` 算术；支持的汇编严格解析。foreach 使用 1..32 个状态字、0..32 个标量参数、一个只读数组和 17 种操作，包括比较与 `select`。未建模的内存、指令或副作用需要准确适配，不能忽略。任意程序接入仍需要输入契约；任意 Lean 类型接入仍需要有限候选语法与规格。

## 优先 GPU 并核对实际后端

标量与 foreach 使用 `--backend auto`，可用时优先 CUDA。读取 `report.json` 的 `search.backend_selection`，记录实际设备或 CPU 回退原因。用户要求必须用 GPU 时显式使用 `--backend cuda`；失败就处理实际错误，不能把 CPU 结果报告成 GPU 运行。

微积分的整数系数搜索也支持 `auto/cuda/cpu`，实际后端记录在 `search.backend_info`。Lean/Mathlib 认证另行执行；GPU 命中不构成实数定理。

`search-lean` 当前在原生 Lean/C CPU 后端运行，可表达列表、数组与递归类型；不会把任意 Lean 定义自动转换为 CUDA。若任务可以准确表达为 foreach，可采用该模型进行 GPU 枚举；否则保留原契约，说明通用路径的实际后端。GPU 搜索吞吐量与最终候选运行速度分别报告。

## 先验证输入，再执行有限搜索

使用随技能提供的独立脚本检查标量样例、foreach 问题或受支持的微积分输入，无需安装引擎或第三方 Python 包：

```sh
python3 /absolute/path/to/algosynth/scripts/validate_examples.py problem.json
```

默认自动识别输入，也可用 `--format scalar|loop|calculus`。脚本检查精确字段、整数或有理数范围、索引、参数数量、操作数个数和矛盾重复输入；微积分同类项合并并消去零项。`--normalize` 向 stdout 输出标准化 JSON，保留原文件。格式通过不保证搜索空间包含解，也不构成语义证明。

标量样例是非空 `[{"x":...,"y":...,"out":...}]`；foreach 问题含 `machine/grammar/examples`，每条样例含 `values/parameters/output`。空数组是合法输入，空样例集不合法。大 uint64 使用十进制字符串。只有能从参考程序或规格获得准确输出时，才补充零、最大字、符号位、移位边界、不同数组长度与固定随机语料。

在引擎根目录执行，为每次运行选择新的或空的输出目录：

```sh
./bin/algosynth synth examples.json --backend auto --out build/synth \
  --max-length 3 --max-candidates 100000 --timeout 30
./bin/algosynth optimize-loop loop.json --backend auto --out build/loop \
  --max-length 3 --max-candidates 100000 --timeout 30
./bin/algosynth search-lean Problem.lean --out build/generic \
  --max-size 3 --max-candidates 100000 --timeout 30
```

未指定预算时用上述有限预算作为第一轮。读取实际枚举数、命中、证明次数与终止原因，再有依据地调整候选长度、语法、常量或预算；不要自动启动无上限枚举。`exhausted` 仅表示给定有限空间走完，其他终止原因表示对应预算先结束。

foreach 计数要区分 `tested/launched_candidates`、`completed_candidates`、`unfinished_candidates` 和按顺序采用的 `consumed`。不要把已提交但未完成的候选计成完成吞吐量。其搜索时间与超时排除 `setup_ms`，原生解析/初始化和搜索合计见 `total_elapsed_ms`；不同模式按各自字段解释。

## 搜索搜索器，并继续迭代

```sh
./bin/algosynth self-search --out build/self-search \
  --rounds 1 --max-trials 8 --timeout 300 --runs 3 \
  --candidates 100000000 --proof-timeout 30
./bin/algosynth self-search --resume build/self-search \
  --rounds 1 --max-trials 8 --timeout 300
```

当前自搜索枚举标量 CUDA 的批大小、线程数、短路/全部样例检查及样例原序/逆序，不改变候选语法和语义。固定训练任务比较改进，大规模与小规模冷启动保留任务检查回退；只有配对测量和保留任务共同支持时晋级。继续搜索使用已保存最佳计划，预算结束保留 checkpoint，不把有限试验解释为全局最优。

检查 `suite.json`、`history.jsonl`、`checkpoint.json`、`best-plan.json`、`report.json` 和策略证明日志。恢复时沿用保存的任务与测量协议，不能用更少工作量或更容易输入制造加速。说明实际尝试数量、晋级/拒绝原因、当前最佳策略和终止原因；没有改进也是有效结果。

恢复时保持初始 `--candidates/--runs`，核对源码、设备与运行配置指纹。读取 `measured_improvement/no_measured_improvement`，不要把退出码 `1` 的“本次没有晋级”误报成认证错误。计时覆盖公开搜索调用的实际开销；勿替换成纯 kernel 耗时或沿用旧计数口径的吞吐数字。

采用策略前先独立检查 schema：

```sh
python3 /absolute/path/to/algosynth/scripts/validate_search_plan.py build/self-search/best-plan.json
./bin/algosynth synth examples.json --backend cuda \
  --search-plan build/self-search/best-plan.json --out build/with-plan
```

`--search-plan` 仅用于标量 `synth/optimize`，显式策略要求 CUDA，CPU 不得忽略它。独立校验器只检查五字段计划格式，不确认 GPU 可用或策略更快。Lean 策略定理证明检查方式/样例逆序保持谓词与固定候选前缀中的命中顺序；CUDA 实现仍需要差分检查。不能声称自搜索任意修改源码或给 CUDA 编译器提供了形式化证明。

## 认证确切候选

对 Lean 路径按以下步骤复查。`solve-math` 的独立符号检查与 CPU 搜索重放见数学工作流，报告其实际 `lean_checked: false`。

```sh
./bin/algosynth verify build/loop
```

1. 读取 `report.json`、候选、参考输入、`Certificate.lean` 与 `proof.log`；核对复查命令成功，并确认报告与证书属于本次确切产物。
2. 区分样例约束、标量全输入等价、所有有限数组的循环等价，以及通用 Lean 类型域中的正确性。外部 oracle 与 Lean 规格的样例一致不能扩大成外部程序的全输入证明。
3. 检查 `proof.trust` 和 `proof.axioms`。拒绝 `sorryAx`、任意新增公理、只运行 `#eval` 或未检查的新声明。`lean_kernel_and_native_compiler` 表示 `bv_decide` 反射检查另依赖原生编译工具链；保留实际审计清单。
4. 检查该模式的原生证据。`verify` 对标量/foreach 复跑原生样例，对通用 Lean 重新编译并逐字节核对汇编；通用路径不会在复查时重新测量性能。修改候选、规格、参考实现或相关模型后重新验证。

foreach 自动证明要求所有输入状态的一步**完整状态转移**相同，这是覆盖任意长度数组的充分条件。它可能拒绝仅在可达状态或最终返回值上等价的算法。通用 `foldlSimulation` 可表达状态关系，但不会自动发现所有不变量。

通用 Lean 候选还要核对语法层与索引的成员证明。其 `Candidate.lean` 和经 Lean→C 编译产生的 `candidate.s` 使用 Lean 运行时 ABI；标量/foreach 的手写 lowering 使用各自明确的原生 ABI。机器码和模型之间有原生交叉检查，当前没有完整形式化编译器证明。

## 只根据实际测量描述加速

在相同机器、调用方式和输入分布上比较参考与候选，保留预热、交替测量、逐轮结果、迭代数和单位。读取报告中的模式：

| `benchmark.mode` | 解释范围 |
| --- | --- |
| `native_function_calls` | 原始标量汇编与候选的原生函数调用 |
| `native_structured_function_calls` | 同一数组分布下的原生 foreach 函数 |
| `end_to_end_stdio` | oracle 或编译后的标量 Lean 参考程序，含进程启动与文本 I/O |
| `native_generic_evaluators` | 原生 Lean 求值器，含相同的输入选择与结果比较循环 |

候选指令更少、搜索更快和候选运行更快是独立结果。只有实际测量支持时才描述加速；报告保留 `measured_faster` 与各轮数据。没有参考、禁用基准或测量失败时，不编造速度结论。

## 归纳与数学证明搜索

```sh
./bin/algosynth prove Statement.lean --goal Goal.statement --out build/proof \
  --max-depth 2 --max-attempts 100 --timeout 30
```

需要归纳时，`--tactics FILE.json` 提供 tactic 字符串列表；重复的 `--lemma Namespace.theorem` 增加命名引理的 `exact/apply/simp` 形式。参考 [归纳示例](assets/proofs/Induction.lean) 与 [策略列表](assets/proofs/induction-tactics.json)。固定原命题和假设，不通过弱化目标或新公理制造成功。预算结束只说明本轮未找到证明。

## 搜索并认证微积分解法

先选择所需证据。`solve-math` 接受表达式字符串或 `--file` 文本，支持一个有理系数多项式及可选 `exp(a*x+b)` 因子；依赖 SymPy，搜索有理系数后独立求导并规范化残差。其 `verified_candidate` 和 `scope: all_real_inputs` 属于 SymPy 检查结果，`proof.lean_checked` 始终为 `false`，不能写成 Lean 已证明。需要受审计的实数定理时，使用下面的 `solve-calculus` 流程。独立 JSON 校验器只检查该 JSON 入口，不解析 `solve-math` 表达式文本。

先确认题目能准确表示为有限和 `c*x^n*exp(k*x)`，可再乘 `sin(m*x)` 或 `cos(m*x)`。当前输入次数 `0..8`，指数系数 `-16..16`，三角频率 `1..16`；系数与定积分上下限为精确有理数。超出该族时保留原题并说明缺少的表示能力，不将任意高数题改写成更弱任务。

```sh
./bin/algosynth solve-calculus problem.json --backend auto \
  --numerator-bound 2 --denominator 1 --max-candidates 10000 \
  --timeout 30 --proof-timeout 240 --lean-project math --out build/calculus
./bin/algosynth verify build/calculus --lean-project math --proof-timeout 240
```

按引擎的 `math/README.md` 准备可选 Mathlib v4.36.0 项目，或复用已有未修改的兼容 checkout。根据题目设置次数、共同分母和分子范围；这些参数定义有限候选空间，不应填入已知解来伪装搜索。参考 [定积分题目](assets/calculus/x_exp_definite.json)、[指数三角原函数题目](assets/calculus/exp_sin_antiderivative.json) 和 [完整工作流](references/workflows.md#搜索微积分解法)。后者的示例使用 `--denominator 2`。

初始化 Mathlib 时运行 `MATHLIB_NO_CACHE_ON_UPDATE=1 lake update`，再按环境文档获取所需七个模块的缓存；否则更新钩子会自动下载全部缓存。`--lean-project` 证明检查默认 4 个 Lean 工作线程，使用 `ALGOSYNTH_LEAN_THREADS` 的 `1..64` 整数值按机器和并发任务数调整。

分别报告候选和认证状态。没有 Mathlib 时可用 `--search-only`，之后运行 `certify-calculus DIR --lean-project PATH`；此时 `candidate_unverified` 只代表精确系数筛选命中，成功退出也不能称为证明。仅在 `candidate_correct` 与 `solution_correct` 均通过审计后报告 `proved`：前者证明所有实数点的导数，后者证明任意积分常数或确切定积分值。交付 `solution.txt`、确切证书、公理清单及复查结果；`unknown` 不表示数学无解。

核对 `verify` 使用原记录的证明环境身份。微积分复查会重建题目、系数系统与两条定理，不重跑搜索、不独立复现历史耗时。求导恒等式证明不等于枚举器或 CUDA 编译器正确性的证明；搜索速度与求解结果的数学正确性分别解释。

## 交付与设计来源

交付可运行命令、实际后端、完整预算与终止原因、确切候选、证明范围和公理审计、复查结果及可比的基准数据。失败时保留具体原因与下一步可验证的调整；发布仅包含源码和必要文本样例，排除编译产物。

用户询问设计来源时，读引擎的 [docs/design.md](https://github.com/LIghtJUNction/algosynth/blob/main/docs/design.md)。说明 asmr-opt 的显式状态、候选/证明绑定、GPU 筛选后 Lean 认证和局部等价组合如何影响本项目；同时明确完整 x86 状态、源窗口重写与符号签名检查未被完整迁移。
