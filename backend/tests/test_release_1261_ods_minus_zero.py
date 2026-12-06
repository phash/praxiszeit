"""Release-Review 1.26.1 (E2): ODS zeigt eine Differenz von −0,001 als 0.00."""
from app.services.ods_export_service import _float_cell


def _texts(cell):
    return str(cell.getAttribute("value")), "".join(str(n) for n in cell.childNodes)


def test_tiny_negative_is_shown_as_zero():
    value, text = _texts(_float_cell(-0.001))
    assert text == "0.00" and value == "0.0"


def test_normal_values_unchanged():
    assert _texts(_float_cell(4.083333)) == ("4.08", "4.08")
    assert _texts(_float_cell(-1.5))[1] == "-1.50"
