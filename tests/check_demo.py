"""Compare every selectable demo waveform with a fresh Icarus RTL simulation."""

import json
import subprocess
from itertools import product
from pathlib import Path

from run import BUILD, simulate, verify


def stimulus(rise, good, limit, width):
    # Reset, enable A, then keep PG_A high. The last prefix edge enables B.
    prefix = [(0, 0, 0, 0), (1, 1, 0, 0)] + [(1, 1, 1, 0)] * good
    # Include both low samples after a finite pulse. Width zero means held high.
    end = max(11, limit + 2, rise + width + 1)
    return prefix + [
        (1, 1, 1, int(t >= rise and (width == 0 or t < rise + width)))
        for t in range(1, end + 1)
    ]


def compare(case, trace, demo):
    # Clock zero on the page is the rising edge of EN_B, including that sample.
    start = next(i for i, row in enumerate(trace) if row[5])
    rtl = trace[start:]
    if len(rtl) != len(demo["rows"]):
        raise AssertionError(f"{case}: expected {len(rtl)} demo clocks, got {len(demo['rows'])}")
    for t, (row, sample) in enumerate(zip(rtl, demo["rows"], strict=True)):
        expected = row[3], row[5], row[6], row[7]
        actual = sample["pg"], sample["en"], sample["ready"], sample["code"]
        if expected != actual:
            raise AssertionError(f"{case} clock {t}: PG_B/EN_B/READY/FAULT "
                                 f"RTL={expected} demo={actual}")
    ready = next((t for t, row in enumerate(rtl) if row[6]), 0)
    trip = next((t for t, row in enumerate(rtl) if row[7]), 0)
    expected = ready, trip, rtl[-1][7]
    actual = demo["readyAt"], demo["tripAt"], demo["code"]
    if expected != actual:
        raise AssertionError(f"{case}: readyAt/tripAt/code RTL={expected} demo={actual}")
    return len(rtl)


def main():
    BUILD.mkdir(exist_ok=True)
    configs = list(product(range(1, 5), range(4, 14)))
    pulses = list(product(range(1, 11), range(9)))
    cases = [(r, g, limit, w) for g, limit in configs for r, w in pulses]
    model = Path(__file__).with_name("demo_model.cjs")
    result = subprocess.run(["node", str(model)], input=json.dumps(cases), text=True,
                            stdout=subprocess.PIPE, check=True, timeout=30)
    demos = dict(zip(cases, json.loads(result.stdout), strict=True))
    if len(demos) != 3600:
        raise AssertionError(f"Expected 3600 distinct demo cases, got {len(demos)}")

    clocks = 0
    for good, limit in configs:
        config = (good, 2, limit)
        batch = [(r, good, limit, w) for r, w in pulses]
        traces = simulate(config, {case: stimulus(*case) for case in batch})
        verify(traces, config)
        for case in batch:
            clocks += compare(case, traces[case], demos[case])
    print(f"PASS  demo vs RTL  {len(demos)} cases  {clocks} displayed clocks")


if __name__ == "__main__":
    main()
