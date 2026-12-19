import pytest

from autogpt.utils import word_count


def test_empty_string_returns_zero():
    assert word_count("") == 0


def test_multiple_spaces_between_words():
    assert word_count("one two  three") == 3


def test_none_raises_type_error():
    with pytest.raises(TypeError):
        word_count(None)


def test_hyphenated_word_counts_as_one():
    assert word_count("well-known fact") == 2


@pytest.mark.parametrize("value", [123, 1.5, ["a"], b"abc"])
def test_wrong_type_raises_type_error(value):
    with pytest.raises(TypeError):
        word_count(value)


def test_whitespace_only_returns_zero():
    assert word_count("  \n\t ") == 0


def test_multiple_hyphens_in_one_word():
    assert word_count("mother-in-law visits") == 2


def test_dangling_hyphen_does_not_add_words():
    assert word_count("well- known -fact") == 3
