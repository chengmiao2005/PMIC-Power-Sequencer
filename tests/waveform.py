"""Draw the two default deadline traces without plotting dependencies."""

from xml.sax.saxutils import escape

Sample = tuple[int, int, int, int, int, int, int, int]


def deadline_svg(passed: list[Sample], missed: list[Sample]) -> str:
    """Draw post-edge values, aligned at the first rising edge of en_b."""
    ink, muted, grid = "#122D47", "#465F74", "#DAE4EB"
    left, step = 156, 76
    right = left + 11 * step
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="552" '
        'viewBox="0 0 1024 552" role="img" aria-labelledby="title desc">',
        '<title id="title">Rail B qualification at the startup deadline</title>',
        '<desc id="desc">PG_B high on clocks 6, 7 and 8 asserts READY. '
        'High on clocks 7 and 8 only shuts off rail B with fault code 2.</desc>',
        '<rect width="1024" height="552" fill="#FFFFFF"/>',
        '<g font-family="Segoe UI, Helvetica, Arial, sans-serif">',
    ]

    def label(x, y, value, size=16, color=ink, weight=500, anchor="start"):
        parts.append(
            f'<text x="{x}" y="{y}" fill="{color}" text-anchor="{anchor}" '
            f'font-size="{size}" font-weight="{weight}">{escape(str(value))}</text>'
        )

    def line(x1, y1, x2, y2, color=grid):
        parts.append(
            f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}"/>'
        )

    def panel(trace, y, first_high, color, tint, status):
        start = next((i for i, row in enumerate(trace) if row[5]), None)
        if start is None or len(trace) < start + 11:
            raise ValueError("expected EN_B followed by at least ten clock edges")
        rows = trace[start:start + 11]
        # Keep static captions specific to these two default regression cases.
        ok = first_high == 6
        for clock, row in enumerate(rows):
            ready = int(ok and clock >= 8)
            fault = 2 if not ok and clock >= 8 else 0
            if row[3] != int(clock >= first_high) or tuple(row[5:]) != (
                int(not fault), ready, fault
            ):
                raise ValueError(f"unexpected {status} trace at B clock {clock}")

        label(32, y, status, 18, color, 700)
        label(left, y, f"PG_B rises at clock {first_high}", 18, ink, 600)
        outcome = "3 highs  /  READY asserted" if ok else "2 highs  /  rail B shut down"
        label(right, y, outcome, 17, color, 600, "end")
        label(32, y + 32, "Clock", 15, muted, 600)
        top, bottom = y + 44, y + 192
        for i in range(11):
            x = left + i * step
            fill = "#F0F4F7" if i == 0 or i > 8 else "#FAFCFE"
            if first_high <= i <= 8:
                fill = tint
            parts.append(
                f'<rect x="{x}" y="{top}" width="{step}" height="{bottom - top}" fill="{fill}"/>'
            )
            line(x, top, x, bottom)
            label(x + step // 2, y + 32, i, 16, color if i == 8 else muted,
                  700 if i == 8 else 500, "middle")
        line(right, top, right, bottom)
        line(left, top, right, top)
        line(left, bottom, right, bottom)

        for lane, (name, index) in enumerate((("PG_B", 3), ("EN_B", 5), ("READY", 6))):
            mid = top + 22 + lane * 35
            label(32, mid + 5, name, 16, ink, 600)
            points = []
            for i, row in enumerate(rows):
                x = left + step * i
                height = mid - 9 if row[index] else mid + 9
                points.extend((f"{x},{height}", f"{x + step},{height}"))
            stroke = ink if index == 3 else color
            parts.append(
                f'<polyline points="{" ".join(points)}" fill="none" stroke="{stroke}" '
                'stroke-width="2.6" stroke-linejoin="round"/>'
            )
            if index == 3:
                for i in range(first_high, 9):
                    cx, cy = left + i * step + step // 2, mid - 9
                    parts.append(f'<circle cx="{cx}" cy="{cy}" r="11" fill="{color}"/>')
                    label(cx, cy + 5, i - first_high + 1, 14, "#FFFFFF", 700, "middle")

        # Each bus segment spans exactly the run of clocks with the same code.
        mid = top + 126
        label(32, mid + 5, "FAULT_CODE", 15, ink, 600)
        begin = 0
        for end in range(1, len(rows) + 1):
            code = rows[begin][7]
            if end < len(rows) and rows[end][7] == code:
                continue
            x0, x1 = left + begin * step, left + end * step
            stroke = color if code else muted
            parts.append(
                f'<path d="M{x0},{mid} L{x0 + 7},{mid - 11} H{x1 - 7} L{x1},{mid} '
                f'L{x1 - 7},{mid + 11} H{x0 + 7} Z" fill="{tint if code else "#FFFFFF"}" '
                f'stroke="{stroke}" stroke-width="1.5"/>'
            )
            label((x0 + x1) // 2, mid + 5, code, 16, stroke, 700, "middle")
            begin = end

    label(32, 34, "Rail B needs three consecutive highs by clock 8", 25, ink, 700)
    label(32, 60, "Clock 0 enables rail B. Numbered markers count consecutive PG_B "
          "highs up to the deadline.", 16, muted)
    line(32, 77, right, 77)
    panel(passed, 106, 6, "#007669", "#D8F3EB", "PASS")
    line(32, 316, right, 316)
    panel(missed, 342, 7, "#B7431D", "#FCE8DA", "TIMEOUT")
    parts.append("</g></svg>")
    return "\n".join(parts) + "\n"
