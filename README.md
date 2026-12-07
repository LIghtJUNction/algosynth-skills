# AlgoSynth Skills

让编码助手使用 [AlgoSynth](https://github.com/LIghtJUNction/algosynth) 搜索汇编算法、从输入输出样例合成程序，并用 Lean 检查结果。技能包含实际命令、样例检查脚本和可运行的输入文件。

## 安装

在需要使用技能的项目目录中执行：

```sh
npx skills add https://github.com/LIghtJUNction/algosynth-skills --skill algosynth
```

安装器会让你选择编码助手，默认安装到当前项目。需要跨项目使用时增加 `-g`。命令和目录发现规则见 [skills 官方说明](https://github.com/vercel-labs/skills)及[技能格式说明](https://github.com/vercel-labs/skills/blob/main/docs/creating-skills.md)。

也可以将本仓库的 `skills/algosynth/` 整个目录放入编码助手支持的技能目录。该技能依赖配套搜索引擎；按 [AlgoSynth README](https://github.com/LIghtJUNction/algosynth#readme) 构建引擎。

## 使用

向支持技能的编码助手发出具体任务：

> 使用 $algosynth 优化这个汇编函数。在 30 秒的搜索预算内找候选，用 Lean 检查等价性，并比较实际运行时间。

> 使用 $algosynth 根据 examples.json 搜索算法，输出汇编和样例证明，说明还缺少什么规格才能证明所有输入。

> 使用 $algosynth 为 Goal.statement 搜索 Lean 证明，最多尝试 100 个策略，保留生成的证明和公理依赖检查结果。

当前引擎的候选采用 Linux x86-64 下两个无符号 64 位输入、一个无符号 64 位输出的纯函数接口。参考程序可来自支持的汇编、可执行 oracle 或 Lean 定义；完整流程见 [SKILL.md](skills/algosynth/SKILL.md)。

## 样例检查

检查数据，无需安装第三方 Python 包：

```sh
python3 skills/algosynth/scripts/validate_examples.py skills/algosynth/assets/xor.json
python3 -m unittest discover -s tests -v
```

脚本检查非空数组、字段、64 位范围及同一输入对应不同输出的矛盾，拒绝布尔值、浮点数和重复 JSON 对象字段。`--normalize` 将数字标准化为十进制字符串并写到标准输出，原文件保持不变。

## 结果怎么读

| 结果 | 含义 |
| --- | --- |
| 样例证明通过 | 候选满足给出的有限输入输出约束 |
| 全输入等价证明通过 | 候选与检查过的 Lean 规格或已建模参考函数等价 |
| 原生基准显示加速 | 在记录的机器、输入和测量方法下观察到更短运行时间 |
| 搜索达到预算 | 本轮搜索结束，具体范围和终止原因记录在报告中 |

技能要求把这几项证据分别记录。少量样例允许多个算法，较短汇编也需要实测；外部 oracle 与 Lean 规格之间的对应关系须单独核实。

报告还保留实际公理依赖和证明的信任范围。使用 `bv_decide` 的本地求解路径时，信任范围包含 Lean 内核和原生编译器；样例证书使用 `decide +kernel`。查看本次报告的 `proof.trust` 和 `proof.axioms`，以实际生成的证明为准。

`benchmark.mode` 区分直接原生函数调用与 `end_to_end_stdio`。后者用于可执行 oracle 和编译后的 Lean 参考程序，会计入进程启动及文本输入输出；技能按实际测量范围解释加速比。

## 项目关系

[asmr-opt](https://github.com/asmrsh/asmr-opt) 提供了“搜索候选、检查证明、测量性能”的设计参考。本仓库维护 AlgoSynth 的使用流程和文本样例；算法搜索与验证实现位于独立的 [algosynth](https://github.com/LIghtJUNction/algosynth) 仓库。源码使用 [MIT License](LICENSE)。
