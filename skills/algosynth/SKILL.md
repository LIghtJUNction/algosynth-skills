---
name: algosynth
description: 使用 AlgoSynth 暴力搜索汇编算法、从输入输出样例合成程序、检查 Lean 等价证书及搜索数学证明。用于用户要求优化已有算法、程序合成、超级优化、形式化验证或有预算限制的 Lean 自动证明时。
---

# AlgoSynth

把用户的目标落实为可执行候选、明确范围的 Lean 证明和可复查的测量。使用配套引擎 [LIghtJUNction/algosynth](https://github.com/LIghtJUNction/algosynth)。

## 先确定输入契约

1. 找到现有引擎目录和 `bin/algosynth`，读取当前命令的 `--help`。复用现有环境；根据引擎 README 完成缺少的构建步骤。
2. 明确算法的输入、输出、位宽、溢出语义和可观察副作用。当前搜索候选实现纯函数 `uint64_t algorithm(uint64_t x, uint64_t y)`，运算按模 `2^64` 进行；x86-64 SysV 的输入是 `%rdi/%rsi`，输出是 `%rax`。
3. 按下表选择入口。复杂参考算法可通过可执行 oracle 或 Lean 定义进入搜索；候选仍来自当前汇编语法和给定预算。

| 已有材料 | 入口 | 要检查的范围 |
| --- | --- | --- |
| 支持的纯直线汇编函数 | `optimize FILE.s --format asm` | 解析出的完整函数返回值等价 |
| 可执行参考算法 | `optimize EXECUTABLE --format oracle` | oracle 样例；有 `--spec FILE.lean` 时再检查形式化契约 |
| Lean 参考定义 | `optimize FILE.lean --format lean` | 与 `reference` 定义的全输入等价 |
| 输入输出样例 | `synth EXAMPLES.json` | 所列样例全部成立 |
| Lean 命题 | `prove FILE.lean --goal Namespace.statement` | 指定命题的证明及公理依赖 |

对带内存、副作用、未建模指令或不同 ABI 的源码，保留原目标，选择准确的参考适配器或说明缺少的模型。不得忽略指令，也不得把未检查的源码称为已形式化验证。

## 验证样例后搜索

样例格式为非空数组，每项包含 `x`、`y`、`out`。使用 JSON 整数或十进制/十六进制整数字符串；大整数优先写字符串，避免其他工具的浮点转换。

使用本技能的脚本检查范围和相互矛盾的重复输入：

```sh
python3 /absolute/path/to/algosynth/scripts/validate_examples.py examples.json
```

需要统一格式时，增加 `--normalize`，将标准化的样例写到标准输出。保留真实样例；只有能从参考程序或规格得到准确结果时，才补充 `0`、`1`、`2^63`、`2^64−1` 和固定种子的随机输入。

在引擎根目录执行搜索，给输出选择独立目录：

```sh
./bin/algosynth synth examples.json --out build/synth \
  --max-length 3 --max-candidates 100000 --timeout 30

./bin/algosynth optimize reference.s --format asm --out build/optimized \
  --max-length 3 --max-candidates 100000 --timeout 30
```

先采用用户给定的预算。未指定预算时，使用命令中的有限预算作为第一轮。读取实际枚举数量和终止原因，再有依据地调整长度、常量池或候选数量；不要自动启动无上限搜索。

## 验证确切产物

```sh
./bin/algosynth verify build/optimized
```

1. 读取输出目录的 `report.json`、候选汇编、生成的 Lean 证书以及验证结果。检查证书使用的候选和参考实现就是本次产物。
2. 检查最终定理的公理依赖。拒绝 `sorryAx`、新引入的任意公理或只有 `#eval` 的伪证明。Lean 检查失败时继续修复或报告失败，保持证明状态真实。
3. 对支持的原生执行路径，比较同一组输入下的 Lean/解释器结果与实际汇编结果。输入至少覆盖零、最大值、符号位边界、移位边界及固定随机语料。
4. 修改候选、参考源码、规格、工具链或相关配置后，重新验证受影响的结果。不得沿用旧证书为新文件背书。

同时读取 `proof.trust` 和 `proof.axioms`。`lean_kernel` 表示本次证明依赖 Lean 内核检查；`lean_kernel_and_native_compiler` 表示 `bv_decide` 的本地求解路径还依赖原生编译器。保留引擎审计后的实际公理清单。样例证书使用 `decide +kernel`；数学证明的信任范围取决于实际命中的策略。

## 测量是否更快

使用引擎提供的实际基准结果，比较同一输入分布、相同调用方式、相同机器上的参考与候选。保留重复测量、迭代数和时间单位；检查波动与输出一致性。oracle 的进程及输入输出开销应与纯函数内核时间分开描述。

读取 `benchmark.mode`：`native_function_calls` 比较原始汇编和候选的函数调用；`end_to_end_stdio` 比较可执行 oracle 或原生编译的 Lean 参考程序与候选，并包含进程启动和文本输入输出。保留模式与实际测量数据，按对应范围解释加速比。

分别报告指令数变化、实测耗时变化和证明范围。只有重复测量支持加速时才写“更快”。搜索耗尽或预算结束时，报告指定空间和终止原因；候选更短、样例匹配或有限搜索未命中，都不能扩展为全局最优结论。

## 搜索数学证明

```sh
./bin/algosynth prove Statement.lean --goal Goal.statement --out build/proof \
  --max-depth 2 --max-attempts 100 --timeout 30
./bin/algosynth verify build/proof
```

固定原命题和假设，使用有限的 tactic 组合搜索，检查生成定理和公理依赖。遇到失败时核对错误、预算和输入命题；不得通过增加假设、把命题改为更弱版本或引入公理伪造成功。

## 交付

给出可运行命令、实际产物路径、候选汇编、证明范围与验证结果、搜索预算及终止原因。有可比基准时给出实测数据。发布源码前检查当前工作区与用户授权，只提交源码和必要文本样例，排除编译产物与临时输出。

需要完整的汇编、oracle、Lean 和样例调用示例时，读取 [references/workflows.md](references/workflows.md)。使用 [assets/xor.json](assets/xor.json)、[assets/affine.s](assets/affine.s) 和 [assets/Statement.lean](assets/Statement.lean) 进行初次演练。
