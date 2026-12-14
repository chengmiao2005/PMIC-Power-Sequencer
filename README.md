# 双路电源上电时序与 Power Good 验证

[![RTL regression](https://github.com/chengmiao2005/PMIC-Power-Sequencer/actions/workflows/rtl.yml/badge.svg?branch=main)](https://github.com/chengmiao2005/PMIC-Power-Sequencer/actions/workflows/rtl.yml)　**[在线演示](https://chengmiao2005.github.io/PMIC-Power-Sequencer/)** · [English](README.en.md) · [RTL 源码](rtl/pmic_sequencer.sv) · [验证笔记](docs/verification.md)

**最后一拍同时满足就绪和超时条件，谁优先？** 这个双路控制器要求 B 路在使能后的 8 拍内，连续 3 拍采到高电平。第 6 拍开始拉高，刚好能在第 8 拍就绪。只晚一拍，控制器就会关断两路并锁存故障码 2。

[![同一段高电平推迟一拍，启动结果由就绪变为超时](docs/deadline.svg)](https://chengmiao2005.github.io/PMIC-Power-Sequencer/)

第 0 拍是 B 路使能的时刻。图中的第 8 拍，对应[逐拍记录](docs/boundary.csv)的第 13 个时钟沿。每一列显示当拍采样的输入和更新后的输出。

**对比波形**　[第 7 拍拉高，启动超时](https://chengmiao2005.github.io/PMIC-Power-Sequencer/#rise=7&good=3&limit=8&width=0) · [时限延至 9 拍，启动成功](https://chengmiao2005.github.io/PMIC-Power-Sequencer/#rise=7&good=3&limit=9&width=0) · [两拍毛刺被滤除](https://chengmiao2005.github.io/PMIC-Power-Sequencer/#rise=3&good=3&limit=8&width=2)

演示固定 A 路有效，用 JavaScript 计算时序。可复制地址分享当前参数，也可下载 [HTML 文件](docs/index.html) 在本地打开。

## 滤掉两拍毛刺，要留多少启动时间？

B 路启动窗口固定为 8 拍。每个门限下，分别改变脉冲的起始拍和宽度，两者都取 1 至 8 拍。若高电平持续足够久，**最晚起始拍 = 启动时限 − 连续确认门限 + 1**。

| 连续有效门限 | 可滤除的短高脉冲 | 最晚可接受的首个高采样 | 曾拉高 READY 的组合 |
| ---: | ---: | ---: | ---: |
| 1 拍 | 无 | 第 8 拍 | 64 / 64 |
| 2 拍 | 1 拍 | 第 7 拍 | 49 / 64 |
| **3 拍** | **1–2 拍** | **第 6 拍** | **36 / 64** |
| 4 拍 | 1–3 拍 | 第 5 拍 | 25 / 64 |

门限从 2 拍增加到 3 拍时，控制器可以拒绝两拍毛刺，但留给电源稳定的时间也少了一拍。[256 组扫描](docs/pulse_sweep.csv)用的都是有限脉冲，表中统计的是曾经就绪的组合。之后若连续两拍采到低电平，两路仍会关断。

## 如果 A 路恰好在 B 路就绪时掉电

A 路先启动，稳定后才使能 B 路。等待 B 路时，控制器仍监测 A 路。假设 B 路在第 8 拍满足门限，A 路连续两个低采样就触发保护。

| A 路低电平出现在哪两拍 | 第 8 拍 | 第 9 拍 |
| --- | --- | --- |
| 第 7、8 拍 | A 路失效优先，直接关断 | 故障码 3 保持 |
| 第 8、9 拍 | B 路就绪，保留 A 路第一个低采样 | A 路失效，关断并锁存故障码 3 |

这两条波形能检查进入运行状态时有没有误清计数器。[交接测试](tests/handoff.py)改变 A 路掉电起点、持续时间、保护门限和 B 路启动时刻，共验证 **648 组**。结果中 99 组无故障，154 组为 B 路启动超时，395 组为 A 路失效。这项扫描单独计数。

## 本地复现

安装 Python 3.10+ 和 [Icarus Verilog](https://steveicarus.github.io/iverilog/usage/installation.html)，确保终端可调用 `iverilog` 和 `vvp`。Python 仅用标准库。以下命令在仓库根目录执行。

```bash
python run.py --check
python run.py --margin
python run.py --trace carry_a_low
```

| 命令 | 检查内容和输出 |
| --- | --- |
| `--check` | 重新运行仿真，核对仓库内的图表、CSV 和[回归结果](docs/results.json)，另生成 `build/handoff.csv` |
| `--margin` | 保持第 7 拍拉高，比较 8 拍和 9 拍的时限。用 GTKWave 打开 `build/limit_8.vcd` 和 `build/limit_9.vcd` |
| `--trace carry_a_low` | 生成 `build/carry_a_low.vcd`，检查跨状态的低电平计数。也可换成 `deadline_pass` 或 `deadline_miss` |

单跑交接测试用 `python run.py --handoff`。确认设计变化后用 `python run.py --update` 更新结果。可选用 Node.js 20+ 运行 `node --test tests/demo.test.cjs`，将演示与全部 256 组脉冲结果逐项对照。

还可以安装 Node.js 20+ 后运行 `python -m tests.check_demo`。脚本用 Icarus Verilog 逐拍核对演示的全部 **3,600 种设置**，包括 10 种起始拍、4 种确认门限、10 种启动时限和 9 种脉冲宽度选项（含持续有效）。这项检查与脉冲扫描有重合，单独报告。

## 怎样发现时序错误

[RTL](rtl/pmic_sequencer.sv) 用状态机和计数器做判决，[Python 参考模型](tests/scenarios.py) 则记录事件发生的时间。[测试平台](tests/tb.sv) 在每个上升沿后检查未知值，再逐拍核对使能、就绪和故障码。

- 基础回归覆盖 4 套参数，每套含 24 个定向场景和 64 条固定种子的随机序列。加上 256 组扫描，共 **608 次执行、23,097 个时钟沿**。按参数和完整输入序列去重后为 598 组。
- [故障注入](tests/experiments.py)分别改错截止拍优先级、跨状态计数和双路失效优先级。三个错误都由预设场景检出，详见[失败波形与首次偏差](docs/verification.md)。

## 适用范围

本项目是个人数字逻辑练习。电源依次使能、启动超时、持续监测和输入滤波的应用背景可参阅 [Analog Devices ADM1186 数据手册第 14 页](https://www.analog.com/media/en/technical-documentation/data-sheets/ADM1186.pdf#page=14)。这里使用自定义的双路时序、滤波门限、故障码及复位规则，未实现该器件的完整功能。

输入是已同步的数字信号。项目没有模拟稳压器、负载、比较器、电压斜率或异步跨时钟域行为。测试平台使用 10 ns 仿真时钟便于查看波形，所有结论按拍数给出。项目未做板级实测、芯片测试或时序签核。
