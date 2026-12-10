"""Convert the py:percent spike script into a Jupyter notebook.

Notebook JSON is produced with the standard library only (``json``), so this
runs anywhere without ``nbformat`` or ``jupytext`` installed.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SCRIPT = ROOT / "notebooks" / "avero_spike.py"
DEFAULT_NOTEBOOK = ROOT / "notebooks" / "avero_spike.ipynb"


def script_to_cells(script: str) -> list[dict[str, object]]:
    """Split a py:percent script into code/markdown cells."""
    cells: list[dict[str, object]] = []
    current_type = "code"
    current_lines: list[str] = []
    started = False

    def flush() -> None:
        source = "".join(current_lines)
        if source.strip():
            cells.append({"cell_type": current_type, "source": current_lines.copy()})

    for line in script.splitlines(keepends=True):
        stripped = line.lstrip()
        if stripped.startswith("# %%"):
            if started:
                flush()
            started = True
            current_type = "markdown" if "[markdown]" in stripped else "code"
            current_lines = []
            continue
        if not started:
            started = True
            current_type = "code"
        current_lines.append(line)

    if started:
        flush()
    return cells


def build_notebook(cells: list[dict[str, object]]) -> dict[str, object]:
    """Build an nbformat-4 notebook dictionary from parsed cells."""
    notebook_cells: list[dict[str, object]] = []
    for cell in cells:
        cell_type = str(cell["cell_type"])
        source = list(cell["source"])  # type: ignore[arg-type]
        if cell_type == "markdown":
            notebook_cells.append(
                {
                    "cell_type": "markdown",
                    "metadata": {},
                    "source": source,
                }
            )
            continue
        notebook_cells.append(
            {
                "cell_type": "code",
                "execution_count": None,
                "metadata": {},
                "outputs": [],
                "source": source,
            }
        )

    return {
        "cells": notebook_cells,
        "metadata": {
            "kernelspec": {
                "display_name": "Python 3",
                "language": "python",
                "name": "python3",
            },
            "language_info": {"name": "python"},
        },
        "nbformat": 4,
        "nbformat_minor": 4,
    }


def convert(script_path: Path, notebook_path: Path) -> Path:
    """Read a py:percent script and write the matching notebook."""
    cells = script_to_cells(script_path.read_text(encoding="utf-8"))
    notebook = build_notebook(cells)
    notebook_path.parent.mkdir(parents=True, exist_ok=True)
    notebook_path.write_text(
        json.dumps(notebook, indent=1, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return notebook_path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("script", nargs="?", type=Path, default=DEFAULT_SCRIPT)
    parser.add_argument("notebook", nargs="?", type=Path, default=DEFAULT_NOTEBOOK)
    args = parser.parse_args()
    written = convert(args.script, args.notebook)
    print(f"wrote {written}")


if __name__ == "__main__":
    main()
