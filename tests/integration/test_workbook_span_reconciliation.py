"""Workbook-boundary span reconciliation for the export entry point."""
import pytest
from openpyxl import load_workbook
from typer.testing import CliRunner

from bridgecad_cli.main import app
from bridgecad_io import read_excel, write_excel
from bridgecad_io.exceptions import ExcelParseError

from .test_full_pipeline import _build_project


@pytest.mark.parametrize("selection_count,geometry_count", [(1, 2), (2, 1)])
def test_conflicting_span_counts_withhold_full_export(tmp_path, selection_count, geometry_count):
    workbook = write_excel(_build_project(), tmp_path / "submission.xlsx")
    book = load_workbook(workbook)
    selection = book["BRIDGE_SELECTION"]
    geometry = book["GEOMETRY_INPUT"]
    selection_cell = next(row[1] for row in selection.iter_rows(max_col=2) if row[0].value == "span_count")
    geometry_cell = next(row[1] for row in geometry.iter_rows(max_col=2) if row[0].value == "span_count")
    selection_cell.value = selection_count
    geometry_cell.value = geometry_count
    book.save(workbook)
    book.close()

    references = (f"BRIDGE_SELECTION!{selection_cell.coordinate}", f"GEOMETRY_INPUT!{geometry_cell.coordinate}")
    with pytest.raises(ExcelParseError, match="Conflicting span counts") as error:
        read_excel(workbook)
    for reference in references:
        assert reference in str(error.value)

    output = tmp_path / "export"
    result = CliRunner().invoke(app, ["export", "all", str(workbook), "-o", str(output)])
    assert result.exit_code == 1
    assert "Conflicting span counts" in result.output
    assert not output.exists()

@pytest.mark.parametrize(
    "sheet, field",
    [
        ("GEOMETRY_INPUT", "carriageway_width_m"),
        ("HYDRAULIC_DATA", "design_discharge_cumecs"),
    ],
)
def test_strict_export_rejects_defaulted_values(tmp_path, sheet, field):
    workbook = write_excel(_build_project(), tmp_path / "submission.xlsx")
    book = load_workbook(workbook)
    cell = next(row[1] for row in book[sheet].iter_rows(max_col=2) if row[0].value == field)
    cell.value = None
    book.save(workbook)
    book.close()
    assert read_excel(workbook) is not None

    output = tmp_path / "export"
    result = CliRunner().invoke(
        app, ["export", "all", str(workbook), "-o", str(output), "--strict-inputs"]
    )
    assert result.exit_code == 1
    assert f"{sheet}!{cell.coordinate}" in result.output
    assert field in result.output
    assert not output.exists()
