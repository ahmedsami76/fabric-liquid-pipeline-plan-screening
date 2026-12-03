"""Plain text tables for a notebook cell, so that every step of a job shows what it did.

Nothing here needs a display library, a Spark session or a network: a table is printed as text. The same calls work in
a Fabric notebook, in any other notebook and on a terminal.
"""
from __future__ import annotations


def _cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float):
        if value != value:                  # NaN
            return ""
        size = abs(value)
        if 0 < size < 0.001:
            return f"{value:.3g}"
        return f"{value:,.0f}" if size >= 1000 else f"{value:.1f}" if size >= 100 else f"{value:.2f}" if size >= 1 else f"{value:.3f}"
    if isinstance(value, int):
        return f"{value:,}"
    return str(value)


def rows_of(columns: dict) -> list:
    """Rows from a table kept as columns, as the store keeps them."""
    names = list(columns)
    return [dict(zip(names, values)) for values in zip(*(columns[name] for name in names))] if names else []


def text(rows: list, title: str = "", columns: list | None = None, limit: int = 40, width: int = 60) -> str:
    """The rows as a text table. `columns` chooses and orders them; a long cell is cut at `width` characters."""
    rows = list(rows)
    names = list(columns) if columns else (list(rows[0]) if rows else [])
    shown = [[_cell(row.get(name))[:width] for name in names] for row in rows[:limit]]
    sizes = [max([len(name)] + [len(line[place]) for line in shown]) for place, name in enumerate(names)]
    numeric = [bool(rows) and all(isinstance(row.get(name), (int, float)) and not isinstance(row.get(name), bool) for row in rows[:limit] if row.get(name) is not None)
               and any(row.get(name) is not None for row in rows[:limit]) for name in names]

    def line(cells) -> str:
        return "  ".join(cell.rjust(size) if right else cell.ljust(size) for cell, size, right in zip(cells, sizes, numeric)).rstrip()

    out = ([title] if title else []) + ([line(names), line(["-" * size for size in sizes])] if names else []) + [line(cells) for cells in shown]
    if not rows:
        out.append("(no rows)")
    elif len(rows) > limit:
        out.append(f"... {len(rows) - limit} more rows")
    return "\n".join(out)


def show(rows: list, title: str = "", columns: list | None = None, limit: int = 40) -> None:
    print(text(rows, title, columns, limit))
    print()
