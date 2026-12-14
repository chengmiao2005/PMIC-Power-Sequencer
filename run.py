#!/usr/bin/env python3
"""Run real Icarus RTL simulations. No third-party Python packages required."""

import argparse
import csv
import io
import json
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from tests import handoff
from tests.experiments import MUTATIONS, check_pulses, pulse_sweep, stress
from tests.scenarios import predict, scenarios
from tests.waveform import deadline_svg

ROOT = Path(__file__).resolve().parent
RTL = ROOT / "rtl/pmic_sequencer.sv"
BUILD = ROOT / "build"
DEFAULT = (3, 2, 8)
CONFIGS = (DEFAULT, (1, 1, 1), (2, 3, 5), (4, 4, 4))
SEED = 20261214


def invoke(command, cwd):
    result = subprocess.run(command, cwd=cwd, input=b"", capture_output=True, timeout=60)
    log = (result.stdout + result.stderr).decode(errors="replace")
    if result.returncode or "error:" in log.lower() or "failed to open" in log.lower():
        raise RuntimeError(f"{command[0]} exited {result.returncode}\n{log}")
    if result.stderr:
        print(result.stderr.decode(errors="replace"), file=sys.stderr)


def simulate(config, cases, *, rtl=None, vcd=None):
    """Run one compiled DUT per batch. Cases are concatenated with reset boundaries."""
    good, bad, limit = config
    with TemporaryDirectory(dir=BUILD) as tmp:
        work = Path(tmp)
        (work / "dut.sv").write_text(rtl if rtl is not None else RTL.read_text(encoding="utf-8"),
                                     encoding="utf-8")
        shutil.copyfile(ROOT / "tests/tb.sv", work / "tb.sv")
        with (work / "stim.txt").open("w", encoding="ascii") as f:
            for values in cases.values():
                if not values or values[0][0]:
                    raise ValueError("Every case must start with synchronous reset")
                for vector in values:
                    f.write("".join(map(str, vector)) + "\n")
        invoke(["iverilog", "-g2012", "-Wall", "-s", "tb", f"-Ptb.GOOD={good}",
                f"-Ptb.BAD={bad}", f"-Ptb.LIMIT={limit}", "-o", "dut.vvp",
                "dut.sv", "tb.sv"], work)
        invoke(["vvp", "dut.vvp"] + (["+trace"] if vcd else []), work)
        lines = (work / "observed.txt").read_text(encoding="ascii").splitlines()
        if len(lines) != sum(map(len, cases.values())):
            raise RuntimeError("Simulation ended before all edges were checked")
        if vcd:
            shutil.copyfile(work / "trace.vcd", vcd)
    outputs = iter(lines)
    traces = {}
    for name, values in cases.items():
        traces[name] = [v + tuple(map(int, next(outputs).strip())) for v in values]
    return traces


def first_failure(trace, config):
    expected = predict((row[:4] for row in trace), *config)
    for edge, (row, target) in enumerate(zip(trace, expected, strict=True), 1):
        if row[4:] != target:
            return {"edge": edge, "inputs": row[:4], "expected": target, "observed": row[4:]}
    return None


def verify(traces, config):
    for name, trace in traces.items():
        failure = first_failure(trace, config)
        if failure:
            raise AssertionError(f"config={config} case={name} {failure}")
        for edge, row in enumerate(trace, 1):
            rst_n, enable, _, _, a, b, ready, fault = row
            if (not (ready <= b <= a) or (fault and a) or fault not in range(5)
                    or (not (rst_n and enable) and (a or fault))):
                raise AssertionError(f"Output invariant failed: {config} {name} {edge} {row}")


def mutation_checks():
    source = RTL.read_text(encoding="utf-8")
    witnesses = scenarios(*DEFAULT)
    detected = []
    for name, original, mutant, case in MUTATIONS:
        if source.count(original) != 1:
            raise ValueError(f"Check mutation anchor for {name} after RTL refactor")
        traces = simulate(DEFAULT, {case: witnesses[case]}, rtl=source.replace(original, mutant))
        failure = first_failure(traces[case], DEFAULT)
        if not failure:
            raise AssertionError(f"{name} survived witness {case}")
        detected.append({"mutation": name, "case": case, **failure})
        print(f"DETECTED  {name}  {case}  edge {failure['edge']}")
    return detected


def as_csv(rows):
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerows(rows)
    return buf.getvalue()


def check_handoff():
    """Measure the power-good handoff separately from the baseline regression."""
    cases = handoff.handoff_cases()
    rows = []
    for bad in handoff.FILTERS:
        config = (handoff.GOOD, bad, handoff.LIMIT)
        traces = simulate(config, cases)
        verify(traces, config)
        rows.extend(handoff.check_handoff(traces, bad))
    if len(rows) != 648:
        raise AssertionError(f"Expected 648 handoff cases, got {len(rows)}")
    path = BUILD / "handoff.csv"
    header = ("bad", "b_first_high", "a_first_low", "a_low_width",
              "first_ready", "first_fault", "final_fault")
    path.write_text(as_csv([header, *rows]), encoding="utf-8", newline="\n")
    print(f"HANDOFF  {len(rows)} additional cases  build/{path.name}")


def compare_deadlines():
    """Replay exactly the same late PG_B edge under two different limits."""
    scenario = "deadline_miss"
    inputs = {scenario: scenarios(*DEFAULT)[scenario]}
    print("PG_B first high at B clock 7, GOOD=3, BAD=2")
    for limit in (8, 9):
        config = (3, 2, limit)
        path = BUILD / f"limit_{limit}.vcd"
        traces = simulate(config, inputs, vcd=path)
        verify(traces, config)
        rows = traces[scenario]
        start = next(i for i, row in enumerate(rows) if row[5])
        verdict = next(i for i, row in enumerate(rows) if row[6] or row[7])
        ready, fault = rows[verdict][6:]
        expected = (0, 2) if limit == 8 else (1, 0)
        if verdict - start != limit or (ready, fault) != expected:
            raise AssertionError(f"Unexpected decision with timeout={limit}")
        print(f"limit={limit}  decision={verdict - start}  ready={ready}"
              f"  fault={fault}  build/{path.name}")


def regression():
    metrics, sweep, boundary = [], [], []
    unique_inputs = set()
    sweep_edges = 0
    default_traces = None
    for i, config in enumerate(CONFIGS):
        directed = scenarios(*config)
        random_cases = stress(SEED + i)
        cases = {**directed, **random_cases}
        unique_inputs.update((config, tuple(values)) for values in cases.values())
        traces = simulate(config, cases)
        verify(traces, config)
        if config == DEFAULT:
            default_traces = traces
        faults = Counter(trace[-1][-1] for trace in traces.values())
        record = dict(parameters=config, directed=len(directed), random=len(random_cases),
                      seed=SEED + i, edges=sum(map(len, traces.values())),
                      final_fault_counts=dict(sorted(faults.items())))
        metrics.append(record)
        print(f"PASS  {config}  {len(cases)} cases  {record['edges']} edges")

    for good in range(1, 5):
        config = (good, 2, 8)
        cases = pulse_sweep(good)
        unique_inputs.update((config, tuple(values)) for values in cases.values())
        traces = simulate(config, cases)
        verify(traces, config)
        measurements = check_pulses(traces, good)
        sweep.extend(measurements)
        sweep_edges += sum(map(len, traces.values()))
        accepted = [r for r in measurements if r[3] != ""]
        print(f"SWEEP  GOOD={good}  {len(accepted)}/{len(measurements)} pulses assert READY")

    mutations = mutation_checks()
    for case in ("deadline_pass", "deadline_miss", "carry_a_low"):
        for i, row in enumerate(default_traces[case], 1):
            boundary.append((case, i, *row))
    report = dict(regression=metrics, sweep_cases=len(sweep), sweep_edges=sweep_edges,
                  passing_cases=sum(x["directed"] + x["random"] for x in metrics) + len(sweep),
                  unique_parameter_stimulus_pairs=len(unique_inputs),
                  checked_edges=sum(x["edges"] for x in metrics) + sweep_edges,
                  detected_mutations=mutations)
    print(f"PASS  {report['passing_cases']} cases  {report['checked_edges']} edges"
          f"  {len(mutations)} negative controls detected separately")
    return {
        "results.json": json.dumps(report, indent=2) + "\n",
        "boundary.csv": as_csv([("case", "edge", "rst_n", "enable", "pg_a", "pg_b",
                                 "en_a", "en_b", "ready", "fault_code"), *boundary]),
        "pulse_sweep.csv": as_csv([("good", "first_high", "width", "first_ready", "final_fault"),
                                   *sweep]),
        "deadline.svg": deadline_svg(default_traces["deadline_pass"], default_traces["deadline_miss"]),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--update", action="store_true", help="refresh docs after all checks pass")
    modes.add_argument("--check", action="store_true", help="fail on stale committed evidence")
    modes.add_argument("--margin", action="store_true", help="compare identical pulses at limits 8 and 9")
    modes.add_argument("--handoff", action="store_true", help="sweep A loss at B startup and export CSV")
    modes.add_argument("--trace", choices=list(scenarios(*DEFAULT)), help="dump one default-case VCD")
    args = parser.parse_args()
    for program in ("iverilog", "vvp"):
        if not shutil.which(program):
            parser.error(f"Install Icarus Verilog and put {program} on PATH")
    BUILD.mkdir(exist_ok=True)
    if args.handoff:
        check_handoff()
        return
    if args.margin:
        compare_deadlines()
        return
    if args.trace:
        path = BUILD / f"{args.trace}.vcd"
        cases = {args.trace: scenarios(*DEFAULT)[args.trace]}
        verify(simulate(DEFAULT, cases, vcd=path), DEFAULT)
        print(f"PASS  {args.trace}  build/{path.name}")
        return
    evidence = regression()
    check_handoff()
    out = ROOT / "docs" if args.update or args.check else BUILD
    out.mkdir(exist_ok=True)
    for filename, content in evidence.items():
        path = out / filename
        if args.check:
            if not path.exists() or path.read_text(encoding="utf-8") != content:
                raise SystemExit(f"Stale docs/{filename}. Inspect the change and rerun with --update.")
        else:
            path.write_text(content, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
