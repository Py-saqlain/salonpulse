"""Value-free debug-setting provenance; safe even when Settings cannot import."""
import os
from pathlib import Path

from dotenv import dotenv_values

DEBUG_NAMES = ("SALONPULSE_DEBUG", "DEBUG")
BOOLEAN_TEXT = {"0", "1", "off", "on", "f", "t", "false", "true", "n", "no", "y", "yes"}


def debug_source_summary(environ=None, env_file=None):
    """Mirror case-insensitive environment > dotenv precedence, without values.

    Never dump source mappings, exception messages, paths or arbitrary key names.
    A child process can identify only its effective environment, not whether a
    hosting dashboard, environment group or parent shell originally supplied it.
    """
    environ = os.environ if environ is None else environ
    selected = None
    collision = False
    legacy_present = any(key.upper() == "DEBUG" and value for key, value in environ.items())
    for source, mapping in (("process", environ), ("dotenv", None)):
        if mapping is None:
            try:
                path = env_file if env_file is not None else Path(__file__).resolve().parents[2] / ".env"
                mapping = dotenv_values(path)
            except (OSError, UnicodeError):
                return "debug_source=dotenv-unreadable"
        for name in DEBUG_NAMES:
            matches = [(key, value) for key, value in mapping.items()
                       if key.upper() == name and value not in (None, "")]
            if matches:
                collision = len({value for _, value in matches}) > 1
                selected = (source, name, matches[-1][1])
                break
        if selected:
            break
    if selected:
        source, name, value = selected
        classification = "boolean" if isinstance(value, str) and value.lower() in BOOLEAN_TEXT else "invalid"
        origin = source + ":" + name
        whitespace = isinstance(value, str) and value != value.strip()
        quoted = isinstance(value, str) and value[:1] in {"'", '"'}
    else:
        classification, origin = "boolean", "default"
        whitespace = quoted = False
    return ("debug_source=" + origin + "; debug_parse=" + classification
            + "; legacy_process_present=" + str(bool(legacy_present)).lower()
            + "; case_collision=" + str(collision).lower()
            + "; surrounding_whitespace=" + str(whitespace).lower()
            + "; leading_quote=" + str(quoted).lower())
