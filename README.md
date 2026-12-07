# AlgoSynth Skills

让编码助手使用 [AlgoSynth](https://github.com/LIghtJUNction/algosynth) v0.2.0 进行 GPU 优先的程序枚举、数组循环优化、自定义 Lean 类型搜索、有界微积分解法搜索、数学证明与搜索器自身的策略搜索。技能包含实际命令、独立输入/策略检查和文本样例，要求分别报告候选、证明范围与真实运行时间。

## 安装

在需要使用技能的项目目录中执行：

```sh
npx skills add https://github.com/LIghtJUNction/algosynth-skills --skill algosynth
```

安装器会让你选择编码助手，默认安装到当前项目。需要跨项目使用时增加 `-g`。命令和目录发现规则见 [skills 官方说明](https://github.com/vercel-labs/skills)及[技能格式说明](https://github.com/vercel-labs/skills/blob/main/docs/creating-skills.md)。

也可以将本仓库的 `skills/algosynth/` 整个目录放入编码助手支持的技能目录。该技能依赖配套搜索引擎；按 [AlgoSynth README](https://github.com/LIghtJUNction/algosynth#readme) 构建引擎。

## 使用

向支持技能的编码助手发出具体任务：

> 使用 $algosynth 优化这个汇编函数。优先使用 GPU，在 30 秒预算内找候选，用 Lean 检查等价性，并比较实际运行时间。

> 使用 $algosynth 根据 examples.json 搜索算法，输出汇编和样例证明，说明还缺少什么规格才能证明所有输入。

> 使用 $algosynth 为 Goal.statement 搜索 Lean 证明，最多尝试 100 个策略，保留生成的证明和公理依赖检查结果。

> 使用 $algosynth 搜索数组条件计数的循环体，证明所有有限数组上的等价性，记录实际使用的 GPU 和原生函数基准。

> 使用 $algosynth 搜索搜索器自己的 CUDA 策略，找到可靠改进后保留最佳计划继续迭代；每次运行的策略搜索预算为 300 秒，环境准备与预热另计，并保存可以恢复的状态。

> 使用 $algosynth 从这个被积函数搜索原函数的未知有理系数，再用 Lean/Mathlib 证明导数恒等式与确切定积分值。说明基底范围和搜索预算，保存题目、候选及证书。

| 入口 | 输入契约 | 搜索后端 |
| --- | --- | --- |
| 标量合成/优化 | 两个 uint64 输入，一个 uint64 返回值；汇编、oracle 或 Lean 参考 | CUDA 优先，可明确选择 CPU |
| foreach 合成/优化 | 一个只读数组、1..32 个状态字、0..32 个参数、显式操作池 | CUDA 优先，可明确选择 CPU |
| 通用 Lean 搜索 | 自定义运行时类型、有限层语法、求值器和样例/参考函数 | 原生 Lean/C CPU |
| Lean 数学证明 | 原命题、有限 tactic 组合，可加入归纳和命名引理 | Lean 证明检查 |
| 有界微积分解法 | 多项式、指数和正弦/余弦乘积的有限和，有理上下限 | CPU/CUDA 精确系数枚举；Mathlib v4.36.0 认证 |
| 字符串原函数题目 | 有理系数多项式，可乘 `exp(a*x+b)`；字符串或 `--file` 文本 | CPU/CUDA 系数筛选与独立 SymPy 求导检查 |
| 搜索器自身的策略搜索 | 固定训练/保留任务，有限版本化执行计划，可恢复继续 | 标量 CUDA 与配对测量 |

`--backend auto` 会记录实际设备或 CPU 回退原因；强制 GPU 使用 `--backend cuda`。任意 Lean 定义不会自动转换成 CUDA，任意外部程序仍需准确的输入适配。完整流程见 [SKILL.md](skills/algosynth/SKILL.md)。

## 样例检查

检查数据，无需安装第三方 Python 包：

```sh
python3 skills/algosynth/scripts/validate_examples.py skills/algosynth/assets/xor.json
python3 skills/algosynth/scripts/validate_examples.py skills/algosynth/assets/loops/infer_conditional_count.json
python3 skills/algosynth/scripts/validate_examples.py skills/algosynth/assets/calculus/x_exp_definite.json
python3 skills/algosynth/scripts/validate_search_plan.py skills/algosynth/assets/default-search-plan.json
python3 -m unittest discover -s tests -v
```

脚本自动识别标量样例数组、foreach 问题和受支持的微积分输入，也可指定 `--format scalar|loop|calculus`。它检查精确字段、整数或有理数范围、状态/参数索引、17 种操作的参数数量，以及同一输入对应不同输出的矛盾。布尔值、浮点数和重复 JSON 字段被拒绝。`--normalize` 将 uint64 和精确有理数写成标准字符串，结构索引仍为整数；微积分合并同类项并删除零项。结果写到 stdout，原文件保持不变；格式检查不替代语义证明。

随技能提供的 [assets](skills/algosynth/assets) 包含标量异或/汇编、四个数组循环问题、ListMap/ArrayFold 类型化任务、归纳命题与策略文件，以及只给题目的两个微积分输入。命令及契约见 [工作流参考](skills/algosynth/references/workflows.md)。

搜索计划检查器单独验证 `version/batch_size/threads/check_mode/sample_order` 五字段，拒绝额外字段和错误类型。默认计划样例仅展示格式；策略是否更快要通过 `self-search` 的训练任务、保留任务和实际配对测量确认。

## 继续改进搜索器

```sh
./bin/algosynth self-search --out build/self-search --rounds 1 --max-trials 8 \
  --timeout 300 --runs 3 --candidates 100000000 --proof-timeout 30
./bin/algosynth self-search --resume build/self-search --rounds 1 --max-trials 8 --timeout 300
```

以上命令在引擎目录运行。自搜索只调整当前支持的标量 CUDA 执行策略，保持候选语法和筛选语义。训练测量与保留任务共同通过后才晋级，保存 `best-plan.json`、checkpoint、suite、逐次历史、报告和策略证明日志；达到预算可恢复继续，没有改进则保留已有最佳计划。

恢复时保持初始 `--runs/--candidates` 及源码、设备和实验配置身份。`measured_improvement` 表示本次有晋级，`no_measured_improvement` 表示没有新晋级，后者退出码 `1` 是正常结果。计时覆盖公开搜索调用，包含启动、准备与传输，不能与纯 kernel 时间混用。

将 `best-plan.json` 传给标量 `synth/optimize --search-plan FILE`，显式计划要求 CUDA。有限自搜索不保证全局最优；策略的 Lean 证明覆盖检查方式与顺序，CUDA 代码仍需差分验证。具体命令与证据检查见[可恢复自搜索工作流](skills/algosynth/references/workflows.md#搜索器自身的可恢复搜索)。

## 搜索积分解法

`solve-math 'x**2 * exp(3*x)' --out DIR` 提供字符串入口，也支持 `--file` 文本文件。它搜索有理系数并用 SymPy 独立求导检查，成功为 `verified_candidate`，同时记录 `proof.lean_checked: false`。需要 Lean/Mathlib 的受审计实数定理时，采用下面的 `solve-calculus` JSON 流程；两个入口的输入契约与信任依据分别记录。

微积分入口支持 `c*x^n*exp(k*x)`，可再乘 `sin(m*x)` 或 `cos(m*x)`，并对这些项的有限和搜索原函数。次数、频率、系数分母和分子范围均有限；当前能力不覆盖任意高等数学问题。输入给出被积函数与可选上下限，不包含解答。

在引擎目录准备 [可选 Mathlib 环境](https://github.com/LIghtJUNction/algosynth/blob/main/math/README.md) 后运行：

```sh
./bin/algosynth solve-calculus examples/calculus/x_exp_definite.json \
  --backend auto --numerator-bound 2 --denominator 1 --max-candidates 10000 \
  --lean-project math --out build/calculus
./bin/algosynth verify build/calculus --lean-project math --proof-timeout 240
```

只有未知系数的精确筛选和两条 Lean 定理审计都完成，报告才是 `proved`。两条定理分别给出所有实数点的导数关系，以及任意积分常数或确切定积分值。尚未准备 Mathlib 时可用 `--search-only` 搜索，再用 `certify-calculus DIR --lean-project PATH` 认证；搜索成功仍是 `candidate_unverified`。完整过程与指数三角函数示例见 [微积分工作流](skills/algosynth/references/workflows.md#搜索微积分解法)。

## 结果怎么读

| 结果 | 含义 |
| --- | --- |
| 样例证明通过 | 候选满足给出的有限输入输出约束 |
| 全输入等价证明通过 | 候选与检查过的 Lean 规格或已建模参考函数等价 |
| 微积分 `proved` | 题目对应的全实数导数关系和原函数/定积分结论已通过审计 |
| `solve-math` 的 `verified_candidate` | 独立 SymPy 求导检查通过；`lean_checked: false`，未做 Lean 认证 |
| `candidate_unverified` | 精确系数筛选命中，尚不能报告 Lean 已证明 |
| 原生基准显示加速 | 在记录的机器、输入和测量方法下观察到更短运行时间 |
| 搜索达到预算 | 本轮搜索结束，具体范围和终止原因记录在报告中 |

技能要求把这几项证据分别记录。少量样例允许多个算法，较短汇编也需要实测；外部 oracle 与 Lean 规格之间的对应关系须单独核实。

Lean 证明报告还保留实际公理依赖和信任范围。使用 `bv_decide` 的本地求解路径时，信任范围包含 Lean 内核和原生编译器；标量与 foreach 的固定样例证书使用 `decide +kernel`，`search-lean` 使用记录的 tactic。查看本次报告的 `proof.trust` 和 `proof.axioms`，以实际审计为准。

`benchmark.mode` 区分标量/foreach 原生函数调用、`end_to_end_stdio` 和 `native_generic_evaluators`。端到端协议包含进程启动与文本 I/O，通用 Lean 模式包含求值器和双方相同的输入选择/结果比较循环；不同模式的加速比应按各自范围解释。GPU 枚举速度与最终算法速度分别记录。

foreach 的全输入证书要求完整状态转移等价，是覆盖任意有限数组长度的充分条件；它不自动发现任意循环不变量。通用候选汇编由 Lean→C 编译产生，依赖 Lean 运行时 ABI。模型与机器码之间有原生交叉检查，当前没有完整形式化编译器证明。

## 项目关系

[asmr-opt](https://github.com/asmrsh/asmr-opt) 提供显式状态、候选与证明绑定、GPU 筛选后 Lean 认证及局部等价组合的设计参考；完整 x86 状态与源窗口重写并未全部迁移。逐项源码映射见引擎的 [设计说明](https://github.com/LIghtJUNction/algosynth/blob/main/docs/design.md)。本仓库维护使用流程和文本样例；算法搜索与验证实现位于独立的 [algosynth](https://github.com/LIghtJUNction/algosynth)。源码使用 [MIT License](LICENSE)。
