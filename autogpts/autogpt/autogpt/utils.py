import yaml
from colorama import Fore


def validate_yaml_file(file: str):
    try:
        with open(file, encoding="utf-8") as fp:
            yaml.load(fp.read(), Loader=yaml.FullLoader)
    except FileNotFoundError:
        return (False, f"The file {Fore.CYAN}`{file}`{Fore.RESET} wasn't found")
    except yaml.YAMLError as e:
        return (
            False,
            f"There was an issue while trying to read with your AI Settings file: {e}",
        )

    return (True, f"Successfully validated {Fore.CYAN}`{file}`{Fore.RESET}!")


def is_blank(text: str) -> bool:
    """Return True if `text` is empty or contains only whitespace.

    Raises:
        TypeError: If `text` is not a str (for example None).
    """
    if not isinstance(text, str):
        raise TypeError(f"is_blank() expects a str, got {type(text).__name__}")
    return not text.strip()
