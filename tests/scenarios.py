"""Clock-edge stimuli and an independent, timestamp-based power sequencer oracle."""

from collections.abc import Iterable

Inputs = tuple[int, int, int, int]   # rst_n, enable, pg_a, pg_b
Outputs = tuple[int, int, int, int]  # en_a, en_b, ready, fault_code


def _validate(good: int, bad: int, timeout: int) -> None:
    if not (1 <= good <= timeout and bad >= 1):
        raise ValueError("require 1 <= good <= timeout and bad >= 1")


def scenarios(good: int, bad: int, timeout: int) -> dict[str, list[Inputs]]:
    """Each case starts with synchronous reset. One tuple represents one edge."""
    _validate(good, bad, timeout)
    reset = [(0, 0, 0, 0)]
    disable = [(1, 0, 0, 0)]
    # With reset released and enable asserted, name samples by their PG values.
    low = [(1, 1, 0, 0)]
    a_only = [(1, 1, 1, 0)]
    b_only = [(1, 1, 0, 1)]
    high = [(1, 1, 1, 1)]

    wait_a = reset + low
    wait_b = wait_a + a_only * good
    run = wait_b + high * good
    hold = high * 2
    slack = timeout - good
    short_a = b_only * (bad - 1)
    short_b = a_only * (bad - 1)
    return {
        "startup": run + hold,
        # Compare the same B ramp shifted by exactly one clock.
        "deadline_pass": wait_b + a_only * slack + high * good + hold,
        "deadline_miss": wait_b + a_only * (slack + 1) + high * good + hold,
        "a_deadline_pass": wait_a + low * slack + a_only * good + high * good + hold,
        "a_deadline_miss": wait_a + low * (slack + 1) + a_only * good + hold,
        # Neither rail earns credit on the edge that first enables it.
        "preasserted_pg": reset + high * (1 + 2 * good) + hold,
        # Breaking a good streak restarts qualification but not the deadline.
        "a_interrupted": wait_a + a_only * (good - 1) + low + a_only * good + high * good,
        "b_interrupted": wait_b + high * (good - 1) + a_only + high * good + hold,
        "a_glitch": run + high + short_a + high + short_a + hold,
        "b_glitch": run + high + short_b + high + short_b + hold,
        "alternating_dips": run + short_a + short_b + short_a + hold,
        "a_loss": run + high + b_only * bad + hold,
        "b_loss": run + high + a_only * bad + hold,
        "simultaneous_loss": run + low * bad + hold,
        # A drops while waiting for B. For bad > timeout, B times out first.
        "a_loss_wait_b": wait_b + low * bad + hold,
        "a_loss_at_timeout": wait_b + a_only * max(0, timeout - bad) + low * bad + hold,
        # For bad <= timeout, A trips on exactly the edge that qualifies B.
        "a_loss_at_ready": (
            wait_b + low * max(0, bad - good) + high * max(0, good - bad)
            + b_only * min(bad, good) + hold
        ),
        # First low sample is on entry to RUN. The next samples must still count.
        "carry_a_low": wait_b + high * (good - 1) + b_only * bad + hold,
        "fault_hold": run + a_only * bad + low * (timeout + bad) + hold,
        "restart": wait_a + low * timeout + hold + disable + run[1:] + hold,
        "reset_fault": run + b_only * bad + hold + [(0, 1, 1, 1)] + run[1:] + hold,
        "disable_at_loss": run + low * (bad - 1) + disable + run[1:] + hold,
        "reset_at_timeout": wait_b + a_only * (timeout - 1) + [(0, 1, 1, 0)] + run[1:],
        "disable_at_ready": wait_b + high * (good - 1) + [(1, 0, 1, 1)] + run[1:],
    }


def predict(vectors: Iterable[Inputs], good: int, bad: int, timeout: int) -> list[Outputs]:
    """Return outputs *after* each sampled edge, using absolute event times.

    A rising enable marks time zero for that rail. The last opposite PG
    observation bounds the current streak. This needs no RTL-style counters,
    counter widths or access to the internal state of the implementation.
    """
    _validate(good, bad, timeout)
    a_on = b_on = ready_at = None
    last_a_low = last_b_low = last_a_high = last_b_high = -1
    fault = 0
    result = []
    for t, (rst_n, enable, pg_a, pg_b) in enumerate(vectors):
        if pg_a:
            last_a_high = t
        else:
            last_a_low = t
        if pg_b:
            last_b_high = t
        else:
            last_b_low = t

        if not rst_n or not enable:
            a_on = b_on = ready_at = None
            fault = 0
        elif not fault:
            if a_on is None:
                a_on = t
            elif b_on is not None and t - last_a_high >= bad:
                fault = 3
            elif ready_at is not None and t - last_b_high >= bad:
                fault = 4
            elif b_on is None:
                if t - max(a_on, last_a_low) >= good:
                    b_on = t
                elif t >= a_on + timeout:
                    fault = 1
            elif ready_at is None:
                if t - max(b_on, last_b_low) >= good:
                    ready_at = t
                elif t >= b_on + timeout:
                    fault = 2

        if fault:
            result.append((0, 0, 0, fault))
        else:
            result.append((int(a_on is not None), int(b_on is not None),
                           int(ready_at is not None), 0))
    return result
