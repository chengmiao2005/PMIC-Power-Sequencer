"""Directed parameter sweep, reproducible stress inputs and negative controls."""

from random import Random

from .scenarios import Inputs


def stress(seed: int, count: int = 64, length: int = 64) -> dict[str, list[Inputs]]:
    """Reset each stream. Keep PG levels sticky to exercise qualification and loss."""
    rng = Random(seed)
    streams = {}
    for i in range(count):
        vectors = [(0, 0, 0, 0)]
        a = b = 0
        for _ in range(length - 1):
            if rng.random() < (0.16 if a else 0.36):
                a ^= 1
            if rng.random() < (0.19 if b else 0.31):
                b ^= 1
            vectors.append((int(rng.random() > 0.025), int(rng.random() > 0.07), a, b))
        streams[f"random_{i:02d}"] = vectors
    return streams


def pulse_sweep(good: int, timeout: int = 8) -> dict[str, list[Inputs]]:
    """Sweep first high sample and isolated B pulse width. A stays high."""
    prefix = [(0, 0, 0, 0), (1, 1, 0, 0)] + [(1, 1, 1, 0)] * good
    cases = {}
    for first in range(1, timeout + 1):
        for width in range(1, timeout + 1):
            # Leave two low samples even for a full-width pulse starting at timeout.
            samples = [(1, 1, 1, int(first <= t < first + width))
                       for t in range(1, 2 * timeout + 2)]
            cases[f"pulse_{first}_{width}"] = prefix + samples
    return cases


def check_pulses(traces, good: int, timeout: int = 8):
    """Compare actual READY windows to a closed-form prediction, not the oracle."""
    rows = []
    for name, trace in traces.items():
        _, first, width = name.split("_")
        first, width = int(first), int(width)
        window = trace[2 + good:]
        ready = [i for i, row in enumerate(window, 1) if row[6]]
        start = first + good - 1
        accepted = width >= good and start <= timeout
        # BAD=2. On the first low sample after qualification READY is still high.
        expected = list(range(start, first + width + 1)) if accepted else []
        code = window[-1][-1]
        if ready != expected or code != (4 if accepted else 2):
            raise AssertionError(f"Unexpected B pulse result: {good=} {first=} {width=}")
        rows.append((good, first, width, ready[0] if ready else "", code))
    return rows


# A single targeted edit per run, applied to a temporary copy of the design.
# Each specifies a witness that must fail. A compile error never counts as detection.
MUTATIONS = [
    ("timeout_beats_good", "waiting && last_tick && !qualified",
     "waiting && last_tick", "deadline_pass"),
    ("drop_a_history", "(watch_a && !pg_a) ?",
     "(watch_a && !pg_a && !(state == WAIT_B && qualified)) ?", "carry_a_low"),
    ("b_wins_tie", "lost_a ? A_LOST :", "(lost_a && !lost_b) ? A_LOST :",
     "simultaneous_loss"),
]
