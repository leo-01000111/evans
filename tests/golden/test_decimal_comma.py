"""A decimal comma in a list of coefficients is refused, not read as two."""

import pytest

from evans.core.tf_utils import parse_coefficients
from evans.ui import start_page
from evans.ui.apps.designer_app import _parse


@pytest.mark.parametrize("text", ["1 0,5", "0,5", "1 -2,5 3", "-0,5"])
def test_a_decimal_comma_is_refused(text):
    for read in (parse_coefficients, _parse,
                 lambda t: start_page.parse_coefficients(t, "Numerator")):
        with pytest.raises(ValueError, match="use a point for decimals"):
            read(text)


@pytest.mark.parametrize("text, values", [
    ("1,2,4", [1, 2, 4]), ("1, 2, 4", [1, 2, 4]), ("1,0,5", [1, 0, 5]),
    ("1, 0, 5", [1, 0, 5]), ("0,1,2", [0, 1, 2]), ("2,5", [2, 5]),
    ("0.5, 1", [0.5, 1]), ("0, 5", [0, 5]), ("1.0,5", [1, 5])])
def test_lists_with_commas_still_work(text, values):
    assert parse_coefficients(text) == values
    assert start_page.parse_coefficients(text, "Numerator") == values
    assert _parse(text) == values
