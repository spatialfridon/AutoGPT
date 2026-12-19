import re

ELLIPSIS = "..."


def remove_color_codes(s: str) -> str:
    return re.sub(r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])", "", s)


def shorten_text(text: str, max_length: int) -> str:
    """Shorten text for display to at most `max_length` characters.

    Text at or under the limit is returned unchanged. Longer text is cut on a word
    boundary and ends with "...", which counts inside the limit. If the first word
    alone does not fit, it is cut at the limit.

    Raises:
        TypeError: if `text` is None or not a string.
        ValueError: if `max_length` is too small to hold the "..." ending.
    """
    if text is None:
        raise TypeError("shorten_text() needs a string to shorten, got None")
    if not isinstance(text, str):
        raise TypeError(
            f"shorten_text() needs a string to shorten, got {type(text).__name__}"
        )
    if max_length < len(ELLIPSIS):
        raise ValueError(
            f"max_length must be at least {len(ELLIPSIS)}, got {max_length}"
        )

    if len(text) <= max_length:
        return text

    budget = max_length - len(ELLIPSIS)
    cut = budget
    # Unless the cut falls exactly before a space, move back to the last space
    if not text[budget].isspace():
        while cut > 0 and not text[cut - 1].isspace():
            cut -= 1

    shortened = text[:cut].rstrip()
    if not shortened:
        # A single word is longer than the limit: cut it at the limit
        shortened = text[:budget]
    return shortened + ELLIPSIS
