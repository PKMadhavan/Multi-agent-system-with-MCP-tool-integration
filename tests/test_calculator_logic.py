import pytest

from magent.mcp_tools.calculator_logic import CalculatorError, safe_calculate


@pytest.mark.parametrize(
    "expression,expected",
    [
        ("2 + 3 * 4", 14.0),
        ("(100 + 50) / 3", 50.0),
        ("sqrt(144) + 10", 22.0),
        ("1200 * 0.35", 420.0),
        ("45000 - 45000 * 0.22", 35100.0),
    ],
)
def test_safe_calculate_correct_results(expression, expected):
    assert safe_calculate(expression) == pytest.approx(expected)


def test_safe_calculate_rejects_empty():
    with pytest.raises(CalculatorError):
        safe_calculate("")


def test_safe_calculate_rejects_code_injection():
    with pytest.raises(CalculatorError):
        safe_calculate('__import__("os").system("echo hacked")')


def test_safe_calculate_rejects_division_by_zero():
    with pytest.raises(CalculatorError):
        safe_calculate("1/0")


def test_safe_calculate_rejects_oversized_expression():
    with pytest.raises(CalculatorError):
        safe_calculate("1+" * 200)
