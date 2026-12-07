# 可执行工作流

以下命令在 AlgoSynth 引擎根目录运行。先读取当前版本的 `--help`；把路径替换为实际文件。

- [从样例合成](#从样例合成)
- [优化汇编函数](#优化汇编函数)
- [通过 oracle 接入其他算法](#通过-oracle-接入其他算法)
- [直接使用 Lean 参考算法](#直接使用-lean-参考算法)
- [搜索数学证明](#搜索数学证明)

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
