from __future__ import annotations

import json
from pathlib import Path

from scripts.make_notebook import (
    DEFAULT_SCRIPT,
    build_notebook,
    convert,
    script_to_cells,
)


def test_script_is_split_at_cell_markers() -> None:
    script = "# %%\nprint('one')\n\n# %%\nprint('two')\n"

    cells = script_to_cells(script)

    assert len(cells) == 2
    assert cells[0]["cell_type"] == "code"
    assert "".join(cells[0]["source"]).strip() == "print('one')"
    assert "".join(cells[1]["source"]).strip() == "print('two')"


def test_markdown_cells_are_recognised() -> None:
    script = "# %% [markdown]\n# Title\n\n# %%\nx = 1\n"

    cells = script_to_cells(script)

    assert [cell["cell_type"] for cell in cells] == ["markdown", "code"]


def test_leading_content_becomes_a_cell() -> None:
    script = "x = 1\n# %%\ny = 2\n"

    cells = script_to_cells(script)

    assert len(cells) == 2
    assert "".join(cells[0]["source"]).strip() == "x = 1"


def test_build_notebook_shape() -> None:
    notebook = build_notebook(
        [
            {"cell_type": "markdown", "source": ["# Hi\n"]},
            {"cell_type": "code", "source": ["print(1)\n"]},
        ]
    )

    assert notebook["nbformat"] == 4
    cells = notebook["cells"]
    assert cells[0]["cell_type"] == "markdown"
    assert "execution_count" not in cells[0]
    assert cells[1]["cell_type"] == "code"
    assert cells[1]["execution_count"] is None
    assert cells[1]["outputs"] == []


def test_convert_writes_valid_json(tmp_path: Path) -> None:
    script_path = tmp_path / "spike.py"
    script_path.write_text("# %%\nprint('hi')\n", encoding="utf-8")
    notebook_path = tmp_path / "spike.ipynb"

    written = convert(script_path, notebook_path)

    assert written == notebook_path
    data = json.loads(notebook_path.read_text(encoding="utf-8"))
    assert data["nbformat"] == 4
    assert len(data["cells"]) == 1


def test_real_spike_script_converts(tmp_path: Path) -> None:
    notebook_path = tmp_path / "avero_spike.ipynb"

    convert(DEFAULT_SCRIPT, notebook_path)

    data = json.loads(notebook_path.read_text(encoding="utf-8"))
    assert len(data["cells"]) >= 5
    assert all("cell_type" in cell and "source" in cell for cell in data["cells"])
