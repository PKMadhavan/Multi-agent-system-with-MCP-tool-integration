import pytest

from magent.agents.data_agent import ExpressionNotFoundError, extract_expression


@pytest.mark.parametrize(
    "query,expected",
    [
        ("What is 1200 * 0.35 - 40?", "1200 * 0.35 - 40"),
        ("Calculate sqrt(144) + 10", "sqrt(144) + 10"),
        ("Compute (100 + 50) / 3", "(100 + 50) / 3"),
        ("What is 250 * 4 - 100?", "250 * 4 - 100"),
    ],
)
def test_extract_expression(query, expected):
    assert extract_expression(query) == expected


def test_extract_expression_raises_on_word_problem():
    with pytest.raises(ExpressionNotFoundError):
        extract_expression("Calculate the sum of forty-five and fifty-five")


def test_extract_expression_does_not_grab_trailing_letters_of_words():
    # "Calculate" ends in "e" and "Compute" ends in "e" -- regression test
    # for a bug where the identifier-aware regex swallowed those trailing
    # letters as the math constant `e`.
    result = extract_expression("Calculate sqrt(144) + 10")
    assert not result.startswith("e ")
