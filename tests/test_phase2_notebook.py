import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks" / "phase2_colab.ipynb"


def test_phase2_notebook_code_cells_are_valid_python():
    notebook = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    assert notebook["nbformat"] == 4
    code_cells = [cell for cell in notebook["cells"] if cell.get("cell_type") == "code"]
    assert code_cells

    compiled = 0
    for index, cell in enumerate(code_cells):
        source = "".join(cell.get("source", []))
        if not source.strip():
            continue
        # The dependency cell uses IPython %pip magics and is validated by Colab.
        if any(line.lstrip().startswith(("%", "!")) for line in source.splitlines()):
            continue
        compile(source, f"{NOTEBOOK.name}:cell-{index}", "exec")
        compiled += 1

    assert compiled >= 4
