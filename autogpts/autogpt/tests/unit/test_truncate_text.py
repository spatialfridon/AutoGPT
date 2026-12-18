import pytest

from autogpt.utils import truncate_text


@pytest.mark.parametrize("text,n", [("hello", 5), ("hello", 10), ("", 0), ("", 3)])
def test_short_text_unchanged(text, n):
    assert truncate_text(text, n) == text


def test_long_text_cut_to_exact_length_with_suffix():
    result = truncate_text("hello world", 8)
    assert len(result) == 8
    assert result.endswith("...")
    assert result == "hello..."


def test_custom_suffix():
    result = truncate_text("abcdefghij", 6, suffix="~")
    assert result == "abcde~"
    assert len(result) == 6


def test_max_length_just_above_suffix():
    assert truncate_text("abcdefgh", 4) == "a..."


@pytest.mark.parametrize("n,expected", [(3, "..."), (2, ".."), (1, "."), (0, "")])
def test_max_length_not_longer_than_suffix(n, expected):
    assert truncate_text("abcdefgh", n) == expected


def test_empty_suffix():
    assert truncate_text("abcdef", 3, suffix="") == "abc"


def test_negative_max_length_raises():
    with pytest.raises(ValueError):
        truncate_text("hello", -1)


def test_negative_max_length_raises_for_empty_text():
    with pytest.raises(ValueError):
        truncate_text("", -5)
