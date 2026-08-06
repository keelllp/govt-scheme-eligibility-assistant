import pytest

from scheme_assistant.engine.operators import OPERATORS
from scheme_assistant.engine.ternary import Ternary


def test_ternary_has_three_members():
    assert {t.name for t in Ternary} == {"TRUE", "FALSE", "UNKNOWN"}


@pytest.mark.parametrize(
    ("op", "left", "right", "expected"),
    [
        ("==", 5, 5, True),
        ("==", 5, 6, False),
        ("!=", 5, 6, True),
        ("!=", 5, 5, False),
        ("<", 1, 2, True),
        ("<", 2, 1, False),
        ("<=", 2, 2, True),
        (">", 3, 2, True),
        (">", 2, 3, False),
        (">=", 2, 2, True),
        (">=", 1, 2, False),
        ("in", "farmer", ["farmer", "student"], True),
        ("in", "salaried", ["farmer", "student"], False),
        ("not_in", "salaried", ["farmer", "student"], True),
        ("not_in", "farmer", ["farmer", "student"], False),
    ],
)
def test_operator_results(op, left, right, expected):
    assert OPERATORS[op](left, right) is expected


def test_all_eight_operators_present():
    assert set(OPERATORS) == {"==", "!=", "<", "<=", ">", ">=", "in", "not_in"}
