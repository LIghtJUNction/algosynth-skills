# 可执行工作流

以下命令在 AlgoSynth 引擎根目录运行。先读取当前版本的 `--help`；把路径替换为实际文件。使用技能附带样例时，设置 `ALGOSYNTH_SKILL_DIR=/absolute/path/to/skills/algosynth`。

标量和 foreach 默认 `--backend auto`，优先可用 CUDA。要求 GPU 必须参与时使用 `--backend cuda`，并核对报告实际后端；CPU 回退有明确原因。通用 `search-lean` 目前使用原生 Lean/C CPU，不能通过添加 GPU 参数自动转换任意 Lean 类型。

- [从样例合成](#从样例合成)
- [优化汇编函数](#优化汇编函数)
- [通过 oracle 接入其他算法](#通过-oracle-接入其他算法)
- [直接使用 Lean 参考算法](#直接使用-lean-参考算法)
- [搜索数组循环与条件选择](#搜索数组循环与条件选择)
- [自定义 Lean 类型与候选语法](#自定义-lean-类型与候选语法)
- [搜索器自身的可恢复搜索](#搜索器自身的可恢复搜索)
- [搜索数学证明](#搜索数学证明)
- [搜索微积分解法](#搜索微积分解法)

## 从样例合成

样例是一组约束。下面四个点都符合异或；其他函数也可能满足这些点，输出应保留“样例证明”的范围。

```json
[
  {"x": "0", "y": "0", "out": "0"},
  {"x": "1", "y": "2", "out": "3"},
  {"x": "7", "y": "3", "out": "4"},
  {"x": "18446744073709551615", "y": "1", "out": "18446744073709551614"}
]
```

```sh
./bin/algosynth synth examples.json --out build/from-examples \
  --max-length 3 --max-candidates 100000 --timeout 30
./bin/algosynth verify build/from-examples
```

同一个 `(x, y)` 出现不同的 `out` 时，先修正输入来源。不得删除矛盾行来制造可解的样例集。

## 优化汇编函数

保存下列函数为 `reference.s`，搜索其等价实现。这里比较函数的返回值，算术标志属于调用方不可依赖的状态。

```asm
.text
.globl algorithm
.type algorithm, @function
algorithm:
    movq %rdi, %rax
    addq %rsi, %rax
    addq %rsi, %rax
    ret
.size algorithm, .-algorithm
.section .note.GNU-stack,"",@progbits
```

```sh
./bin/algosynth optimize reference.s --format asm --out build/affine \
  --max-length 3 --max-candidates 100000 --timeout 30
./bin/algosynth verify build/affine
```

检查实际命中，不预先承诺某条 LEA 一定最快。未支持的汇编应返回带位置的解析错误，随后为原程序提供准确适配器。

## 通过 oracle 接入其他算法

oracle 是持续读取文本行的可执行程序。每行输入两个十进制无符号 64 位整数 `x y`，每行输出一个十进制无符号 64 位整数。把诊断信息写到标准错误，保持标准输出只包含结果。下例展示协议，实际任务应调用用户提供的算法：

```python
#!/usr/bin/env python3
import sys

for line in sys.stdin:
    x, y = map(int, line.split())
    result = (x + 2 * y) & ((1 << 64) - 1)
    print(result, flush=True)
```

```sh
chmod +x reference-oracle.py
./bin/algosynth optimize ./reference-oracle.py --format oracle --out build/oracle \
  --max-length 3 --max-candidates 100000 --timeout 30
```

oracle 结果提供搜索约束。若需要全输入证明，提供描述原算法的 Lean 规格，并核对规格与实际算法的对应关系：

```lean
import Std

def reference (x y : BitVec 64) : BitVec 64 := x + y + y
```

```sh
./bin/algosynth optimize ./reference-oracle.py --format oracle \
  --spec Reference.lean --out build/oracle-with-spec \
  --max-length 3 --max-candidates 100000 --timeout 30
```

Lean 定理直接证明候选与形式化规格的关系。任意外部可执行程序与该规格的对应关系需要独立依据，不能从样本一致推成全输入等价。

## 直接使用 Lean 参考算法

```sh
./bin/algosynth optimize Reference.lean --format lean --out build/from-lean \
  --max-length 3 --max-candidates 100000 --timeout 30
./bin/algosynth verify build/from-lean
```

使用定义中的实际位宽与运算语义。含复杂递归或循环的定义可能超出当前证明搜索预算；保留具体失败信息和原命题。

## 搜索数组循环与条件选择

先验证问题文件，再选择样例合成或参考算法优化：

```sh
python3 "$ALGOSYNTH_SKILL_DIR/scripts/validate_examples.py" \
  "$ALGOSYNTH_SKILL_DIR/assets/loops/infer_conditional_count.json"
./bin/algosynth synth-loop "$ALGOSYNTH_SKILL_DIR/assets/loops/infer_conditional_count.json" \
  --backend auto --max-length 2 --max-candidates 100000 --timeout 30 \
  --out build/inferred-count
./bin/algosynth optimize-loop "$ALGOSYNTH_SKILL_DIR/assets/loops/sum_times_eight.json" \
  --backend auto --max-length 2 --max-candidates 100000 --timeout 30 \
  --out build/fold-times-eight
./bin/algosynth verify build/inferred-count
./bin/algosynth verify build/fold-times-eight
```

`infer_conditional_count.json` 只有模板和样例，目标输出是初值加上数组里等于参数值的元素数量；命中后只能报告样例成立。`sum_times_eight.json` 给出真实参考循环，目标是初值加上各元素的八倍，所有计算按模 `2^64` 进行；全输入证书需要证明完整状态转移相等。

另外两个文件展示 [conditional_count.json](../assets/loops/conditional_count.json) 的参考算法和 [conditional_sum.json](../assets/loops/conditional_sum.json) 的比较加 `select` 条件累加。它们可用于 `optimize-loop`；具体命中、证明及加速都以实际报告为准。

foreach 问题严格包含以下结构：

| 字段 | 契约 |
| --- | --- |
| `machine.kind` | `foreach-u64` |
| `machine.parameters` | 标量参数个数，0..32 |
| `machine.initial` | 1..32 个初始状态字，操作数只能是 `const/param/length` |
| `machine.body` | 参考指令列表；样例合成时必须为空 |
| `machine.result` | 返回的状态字索引 |
| `grammar` | 有限显式指令池；每条具有 `op/dst/args` |
| `examples` | 非空样例列表，每项有 `values/parameters/output` |

状态/参数索引使用 JSON 整数；uint64 常量可使用字符串；`{"item":true}`、`{"index":true}`、`{"length":true}` 表示当前元素、索引与长度。空输入数组是必要边界。独立检查器不执行参考循环，仍需引擎核对参考输出、证书和原生行为。

## 自定义 Lean 类型与候选语法

```sh
./bin/algosynth search-lean "$ALGOSYNTH_SKILL_DIR/assets/generic/ListMap.lean" \
  --max-size 3 --max-candidates 100000 --timeout 30 --out build/list-map
./bin/algosynth verify build/list-map
```

[ListMap.lean](../assets/generic/ListMap.lean) 使用 `List Nat` 作为输入和输出，候选是操作列表，展示从样例搜索；还包含 `ListMap.referenceTask` 和递归证明引理。默认 `--problem problem` 选择文件的样例任务。改用参考任务时，需同时准备能证明整个递归关系的策略，不能把样例任务的成功直接升级为全输入证明。

[ArrayFold.lean](../assets/generic/ArrayFold.lean) 将 `Array (BitVec 64)` 与初值组合成输入，展示参考函数模式和 `fold_correct` 组合引理。`--tactics FILE.json` 接受完整策略列表，作用于已生成的精确正确性命题；`--max-proofs` 在通用路径限制候选×策略的总尝试次数。

创建新问题时明确提供：

1. 可执行的 `Input/Output/Candidate : Type` 和 `evaluate : Candidate → Input → Output`。
2. `Grammar.layer size` 的 `count/candidateAt` 与可重建的 `render`；可使用 `Layer.sequences/product/map/append` 组合有限层。
3. `.examples` 或 `.reference` 规格、搜索时的输出比较函数和证明所需的声明名称。
4. 复杂循环或递归的归纳引理、不变量或有限策略列表。

成功产物的 `enumerated_candidate` 绑定实际层和索引，`specification_matches` 绑定样例/参考模式，`candidate_correct` 证明该 `Problem` 的 `Correct`。生成的 `Candidate.lean` 导出 `algosynth_synthesized`；`candidate.s` 来自 Lean→C→主机编译器，使用 Lean 运行时 ABI。`verify` 重做定理审计并重编译比较汇编，不重新计时。

## 搜索器自身的可恢复搜索

目标是让同一搜索任务更快完成。自搜索候选是标量 CUDA 执行计划，不能通过缩小语法、减少样例或跳过正确性检查获得“加速”。

```sh
./bin/algosynth self-search --out build/self-search \
  --rounds 1 --max-trials 8 --timeout 300 --runs 3 \
  --candidates 100000000 --proof-timeout 30
./bin/algosynth self-search --resume build/self-search \
  --rounds 1 --max-trials 8 --timeout 300
```

`--out` 与 `--resume` 二选一。轮数、trial 数和本次时间预算有限；`--runs` 决定重复测量轮次，`--candidates` 决定训练搜索的候选工作量。恢复时复用原有 suite 和协议，继续比较当前最佳计划；任务完成后读取实际报告，不从命令成功直接推断出现改进。

自定义过 `--runs` 或 `--candidates` 时，在恢复命令中重复传入原值。恢复过程核对源码、设备、CPU 亲和性和运行配置指纹；若不同则应建立新实验。完整配对轮次才参与晋级，受中断影响的不完整配对在恢复后重做。`measured_improvement` 和退出码 `0` 表示本次晋级；`no_measured_improvement` 和退出码 `1` 表示保留已有计划。

| 证据 | 应检查的内容 |
| --- | --- |
| `suite.json` | 两个固定训练任务、大规模保留任务与小规模冷启动保留任务 |
| `history.jsonl` | 各计划的配对轮次、正确性差分检查及晋级/拒绝依据 |
| `best-plan.json` | 被保留的计划；没有晋级时仍可保留原计划 |
| `checkpoint.json` | 下一轮恢复所需状态与已尝试范围 |
| `report.json` 与策略证明日志 | 实际预算、终止原因及正式检查结果 |

晋级需要重复配对结果支持至少 3% 耗时改善、多数轮次更快，并通过保留任务的防回退检查。训练任务单独更快不能代替保留任务证据。小任务应包含启动开销，避免只优化大批量 kernel 后让常用短任务明显变慢。

实际规则同时要求训练总耗时、训练加保留总耗时满足 3% 改善和多数配对获胜；保留总耗时最多回退 3%，单个保留任务最多回退 5%。计时覆盖公开搜索调用，包括设备探测、进程、准备、传输、搜索和结果解析；实验准备与预热另记 `setup_seconds`。按 `timing_scope` 解释原始数据，不把整次调用时间当作 kernel 时间。

五字段计划使用严格版本化格式：

```json
{
  "version": 1,
  "batch_size": 65536,
  "threads": 256,
  "check_mode": "early_exit",
  "sample_order": "original"
}
```

`batch_size` 是 `1..2^22` 内的二次幂，`threads` 是 `64/128/256/512`；`check_mode` 还可为 `full_samples`，`sample_order` 还可为 `reverse`。整数字段不接受布尔、浮点或数字字符串；额外字段也拒绝。[default-search-plan.json](../assets/default-search-plan.json) 是默认格式示例，不表示已经训练或证明更快。

```sh
python3 "$ALGOSYNTH_SKILL_DIR/scripts/validate_search_plan.py" build/self-search/best-plan.json
./bin/algosynth optimize reference.s --format asm --backend cuda \
  --search-plan build/self-search/best-plan.json --out build/optimized-with-plan
```

显式计划仅适用于标量 `synth/optimize`，需要 CUDA。检查搜索报告的 `selected_plan` 和实际后端与请求一致；CUDA 不可用时处理错误，不能隐式改用不支持计划的 CPU。

`SearchPolicy.lean` 证明纯样例谓词下短路与完整检查、样例逆序等价，以及固定候选前缀中命中列表及顺序不变。墙钟超时可能让不同策略走到不同前缀；定理不保证同秒数完成同样工作，也不证明设备线程或编译器正确。保留 CPU/CUDA 差分验证与实际测量证据。

循环搜索的报告还要区分 `tested/launched_candidates`、`completed_candidates`、`unfinished_candidates` 与 `consumed`。完成吞吐量使用确定完成的候选数；覆盖范围使用按序采用的前缀。`elapsed_ms` 与超时排除 `setup_ms`，合计见 `total_elapsed_ms`。不要把这套 foreach 计时边界自动套用到自搜索或端到端基准。

## 搜索数学证明

```lean
import Std

namespace Goal
def statement : Prop := ∀ x y : Nat, x + y = y + x
end Goal
```

```sh
./bin/algosynth prove Statement.lean --goal Goal.statement --out build/commutativity \
  --max-depth 2 --max-attempts 100 --timeout 30
./bin/algosynth verify build/commutativity
```

检查命中的 tactic 脚本、Lean 返回结果和定理的公理依赖。达到预算时报告搜索未找到证明，不把它写成命题为假。

归纳例子可直接使用附带文件：

```sh
./bin/algosynth prove "$ALGOSYNTH_SKILL_DIR/assets/proofs/Induction.lean" \
  --goal Recurrence.statement --tactics "$ALGOSYNTH_SKILL_DIR/assets/proofs/induction-tactics.json" \
  --max-depth 1 --max-attempts 10 --timeout 30 --out build/induction
./bin/algosynth verify build/induction
```

策略列表含 `intro n; induction n <;> simp_all [Recurrence.accumulate]`，针对给定递归定义使用归纳。其他命题需要适用的变量、定义或引理；重复的 `--lemma Namespace.theorem` 会把命名引理的 `exact/apply/simp` 形式加入策略池。

## 搜索微积分解法

### 字符串输入与符号检查

`solve-math` 接受表达式字符串，也可使用 `solve-math expression.txt --file`。当前支持一个有理系数多项式，可乘一个 `exp(a*x+b)`，需要 Python 环境安装 SymPy。示例不依赖仓库外的题目文件：

```sh
./bin/algosynth solve-math 'x**2 * exp(3*x)' --backend auto \
  --max-degree 2 --max-numerator 8 --max-denominator 32 \
  --max-candidates 10000 --timeout 30 --out build/symbolic-integral
./bin/algosynth verify build/symbolic-integral
```

读取 `candidate.json`、`solution.txt`、`search.jsonl` 和 `report.json`。候选经过精确有理约束复核与独立 SymPy 求导检查，成功为 `verified_candidate`；`proof.scope: all_real_inputs` 仍以 SymPy 为信任依据，`proof.lean_checked: false` 明确未做 Lean 认证。`verify` 重做符号检查并在 CPU 重放系数搜索。需要两条受审计的实数定理时，按下一节运行 `solve-calculus`，不将符号检查成功换称为 Lean 证明。

### JSON 输入与 Lean 实数证明

先验证精确题目格式，再搜索原函数的未知系数。复用引擎的可选 `math/` 项目或已有未修改的 Mathlib v4.36.0 checkout；具体准备步骤见引擎 [math/README.md](https://github.com/LIghtJUNction/algosynth/blob/main/math/README.md)。核心程序搜索不需要这个依赖。

首次更新使用 `MATHLIB_NO_CACHE_ON_UPDATE=1 lake update`，随后执行环境文档中的七模块 `lake exe cache get` 命令；这会跳过更新钩子的全量缓存下载，只获取所需模块及其依赖缓存。外部证明默认使用 4 个 Lean 工作线程，`ALGOSYNTH_LEAN_THREADS` 接受 `1..64` 的整数；并行运行多个认证任务时相应降低单进程线程数。

```sh
python3 "$ALGOSYNTH_SKILL_DIR/scripts/validate_examples.py" \
  "$ALGOSYNTH_SKILL_DIR/assets/calculus/x_exp_definite.json"
./bin/algosynth solve-calculus "$ALGOSYNTH_SKILL_DIR/assets/calculus/x_exp_definite.json" \
  --backend auto --numerator-bound 2 --denominator 1 \
  --max-candidates 10000 --max-matches 16 --timeout 30 \
  --max-proofs 16 --proof-timeout 240 --lean-project math --out build/calculus-x-exp
./bin/algosynth verify build/calculus-x-exp --lean-project math --proof-timeout 240

./bin/algosynth solve-calculus "$ALGOSYNTH_SKILL_DIR/assets/calculus/exp_sin_antiderivative.json" \
  --backend auto --numerator-bound 2 --denominator 2 \
  --max-candidates 10000 --timeout 30 --proof-timeout 240 \
  --lean-project math --out build/calculus-exp-sin
./bin/algosynth verify build/calculus-exp-sin --lean-project math --proof-timeout 240
```

第一个文件只描述题目 `∫₀¹ x exp(x) dx`，第二个只描述求 `exp(x) sin(x)` 的原函数。原函数不放入输入，搜索枚举每个未知系数的整数分子；`--denominator` 是固定共同分母。以记录的候选 rank 和实际报告判断结果，不预先承诺有限预算必定成功。

严格输入格式如下：

```json
{
  "kind": "definite-integral",
  "integrand": [
    {"coefficient": "1", "power": 1, "exp": 1, "trig": "none", "frequency": 0}
  ],
  "lower": "0",
  "upper": "1"
}
```

`kind: antiderivative` 仅含 `kind/integrand`。每项表达有理系数乘以 `x^power * exp(exp*x)`，可再乘三角函数；每项五字段必须齐全。`power` 为 `0..8`，`exp` 为 `-16..16`，`trig` 为 `none/sin/cos`；无三角项频率必须是 `0`，其余为 `1..16`。系数与上下限接受 JSON 整数或 `"-3/2"` 这样的精确字符串，约分后分子绝对值及分母不超过 `2^63-1`，拒绝浮点数。最多 64 个输入项；空数组表示零函数，反向上下限合法。

候选原函数的次数可用 `--max-degree 0..9` 设置。默认按输入族选择次数，纯多项式族增加一阶；最多 12 个未知系数和 64 条求导约束。候选的纯常数项固定为零，认证随后量化任意积分常数。分子界最多 65536，但还受精确整数累加的安全范围限制。输入校验通过不保证基底大小、搜索算术和预算也满足执行条件，更不保证一般高数题都能表示。

没有证明依赖的机器可先搜索再认证：

```sh
./bin/algosynth solve-calculus "$ALGOSYNTH_SKILL_DIR/assets/calculus/x_exp_definite.json" \
  --backend cpu --search-only --numerator-bound 2 --denominator 1 \
  --max-candidates 10000 --out build/calculus-staged
./bin/algosynth certify-calculus build/calculus-staged \
  --lean-project math --max-proofs 16 --proof-timeout 240
./bin/algosynth verify build/calculus-staged --lean-project math --proof-timeout 240
```

`--search-only` 找到候选时退出码为 `0`，报告仍是 `candidate_unverified`。CPU/CUDA 的精确系数恒等式筛选不替代 Lean 的全实数证明。只有两条受审计的确切定理通过后才能报告 `proved`：`candidate_correct` 证明每个实数点的导数，`solution_correct` 证明任意积分常数或微积分基本定理给出的确切端点差。

保留 `problem.json`、`system.json`、`candidates.json`、`report.json`；认证成功还产生 `Certificate.lean`、`proof.log` 和 `solution.txt`。检查 `proof.scope` 为本题对应的实数域，核对 `proof.trust/axioms` 和证明环境身份。`verify` 重建输入、系统、候选、答案和两条证书，不重跑历史枚举或测量。

读取 `search.backend_info`、实际计数和 `exhausted/budget/timeout/matches` 终止原因。`unknown` 表示当前有限基底、系数范围和预算内未得到认证结果，不表示数学上无解。此入口不提供解法运行速度基准；搜索吞吐量比较需要独立同工作量测量，不能从“GPU 找到解”推出“算法已加速”。
