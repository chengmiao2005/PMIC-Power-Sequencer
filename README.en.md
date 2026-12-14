# Dual-rail power sequencer

[简体中文](README.md) · **[Interactive demo](https://chengmiao2005.github.io/PMIC-Power-Sequencer/)** · [Offline HTML](docs/index.html) · [SystemVerilog RTL](rtl/pmic_sequencer.sv)

The controller enables rail B once rail A’s power-good signal qualifies. It keeps monitoring A while B starts. A startup timeout or sustained loss of power-good disables both rails and latches the first fault until reset or disable.

[![Rail B qualifies on clock 8 if PG_B rises on clock 6. A rise on clock 7 triggers a timeout.](docs/deadline.svg)](https://chengmiao2005.github.io/PMIC-Power-Sequencer/)

## How much startup margin does the filter cost?

Clock 0 enables B. By default, B needs three consecutive high samples within eight clocks. This rejects pulses up to two clocks wide and leaves **clock 6** as the latest possible start. If `pg_b` rises on clock 7 and stays high, extending the deadline to clock 9 lets the same input qualify.

What if `pg_a` goes low just as B qualifies? By default, `ready` still rises. A second consecutive low shuts down both rails one clock later. To catch that second sample, the controller preserves A’s low count across the transition from `WAIT_B` to `RUN`.

## Verification

- The [Python model](tests/scenarios.py) uses event timestamps to predict outputs independently of the RTL counters. The [baseline regression](docs/results.json) passed **608 cases across 23,097 clock edges**, including a [256-case pulse sweep](docs/pulse_sweep.csv).
- A separate [648-case sweep](tests/handoff.py) varies the timing and duration of A’s power-good dropout around B’s deadline. It checks the exact `ready` interval and which fault wins a tie.
- The tests caught all three [deliberate RTL mutations](tests/experiments.py), including one that cleared A’s low count when B qualified.

## Reproduce

Use Python 3.10+ and Icarus Verilog with `iverilog` and `vvp` on your path. No third-party Python packages are required.

```sh
python run.py --check
python run.py --margin
python run.py --trace carry_a_low
```

`--check` reruns both suites, checks the baseline against the committed results and writes `build/handoff.csv`. The other commands export VCD waveforms under `build/`.

The interactive demo holds rail A high. With Node.js 20+ also on your path, run `python -m tests.check_demo` to compare every displayed signal against Icarus Verilog across all 3,600 selectable settings. This cross-check overlaps the baseline pulse sweep.

**Scope.** All results come from digital simulation with synchronized inputs. Analog rail dynamics, clock-domain crossings, hardware measurements and timing sign-off are outside the scope of this project.
