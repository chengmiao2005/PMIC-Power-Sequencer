"""Sweep A brownouts across B's last chance to qualify.

All time coordinates below use the rising edge of EN_B as clock zero.
The analytical check uses fault times, independent of the general oracle.
"""

from itertools import product

GOOD, LIMIT = 3, 8
FILTERS = (1, 2, 3, 9)
END = 18  # A can drop on clock 9 for 9 clocks. Observe its recovery, too.


def handoff_cases():
    # A qualifies on the earliest possible edge. B stays high once asserted.
    prefix = [(0, 0, 0, 0), (1, 1, 0, 0)] + [(1, 1, 1, 0)] * GOOD
    return {
        (rise, drop, width): prefix + [
            (1, 1, int(not (drop <= t < drop + width)), int(t >= rise))
            for t in range(1, END + 1)
        ]
        for rise, drop, width in product((6, 7), range(1, 10), range(1, 10))
    }


def check_handoff(traces, bad):
    """Check the full READY and latched fault windows, including exact ties."""
    for (rise, drop, width), trace in traces.items():
        qualifies = rise + GOOD - 1
        # END + 1 means that the event does not happen in the observation window.
        a_lost = drop + bad - 1 if width >= bad else END + 1
        b_timeout = LIMIT if qualifies > LIMIT else END + 1
        trip = min(a_lost, b_timeout)
        code = 3 if a_lost <= b_timeout else 2
        ready_at = fault_at = ""
        window = trace[2 + GOOD:]
        if len(window) != END:
            raise AssertionError(f"Unexpected handoff trace length: {len(window)}")
        for t, row in enumerate(window, 1):
            ready, fault = row[6:]
            target = (int(qualifies <= t < trip), code if t >= trip else 0)
            if (ready, fault) != target:
                raise AssertionError(
                    f"Handoff {bad=} {rise=} {drop=} {width=} {t=}: "
                    f"expected {target}, observed {(ready, fault)}"
                )
            if ready and not ready_at:
                ready_at = t
            if fault and not fault_at:
                fault_at = t
        yield bad, rise, drop, width, ready_at, fault_at, window[-1][-1]
