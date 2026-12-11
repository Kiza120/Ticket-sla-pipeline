"""Read and validate the optional priority SLA rules configuration."""

import json
from dataclasses import dataclass

PRIORITIES = ("P1", "P2", "P3", "P4")
MAX_TARGET_MINUTES = 525600


@dataclass(frozen=True)
class SlaRules:
    targets: tuple[int, int, int, int]
    warning_percent: int

    def metadata(self):
        return {
            "targets": dict(zip(PRIORITIES, self.targets)),
            "warning_percent": self.warning_percent,
        }

    def sql_rows(self):
        return (
            (priority, target, self.warning_percent)
            for priority, target in zip(PRIORITIES, self.targets)
        )


DEFAULT_RULES = SlaRules((60, 240, 1440, 2880), 80)


def _unique_object(pairs):
    mapping = {}
    for key, value in pairs:
        if key in mapping:
            raise ValueError(f"duplicate JSON key {key!r}; keep only one definition")
        mapping[key] = value
    return mapping


def _check_keys(value, expected, location):
    if not isinstance(value, dict):
        raise ValueError(f"{location} must be a JSON object")
    missing, extra = set(expected) - value.keys(), value.keys() - set(expected)
    if missing or extra:
        issues = []
        if missing:
            issues.append("missing " + ", ".join(sorted(missing)))
        if extra:
            issues.append("unexpected " + ", ".join(repr(key) for key in sorted(extra)))
        raise ValueError(f"{location}: {'; '.join(issues)}")


def _check_integer(value, maximum, location):
    # JSON booleans are not numbers, despite bool inheriting from int in Python.
    if type(value) is not int or not 1 <= value <= maximum:
        raise ValueError(f"{location} must be an integer from 1 to {maximum}")
    return value


def load_rules(path):
    """Require all four target values and an integer warning percentage."""
    try:
        try:
            raw = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique_object)
        except json.JSONDecodeError as error:
            raise ValueError(f"invalid JSON at line {error.lineno}, column {error.colno}: "
                             f"{error.msg}") from error
        except UnicodeDecodeError as error:
            raise ValueError("save the JSON file as UTF-8") from error
        except RecursionError as error:
            raise ValueError("JSON nesting is too deep; check the configuration structure") from error
        _check_keys(raw, ("targets", "warning_percent"), "configuration")
        _check_keys(raw["targets"], PRIORITIES, "targets")
        targets = tuple(_check_integer(raw["targets"][priority], MAX_TARGET_MINUTES,
                                       f"targets.{priority}") for priority in PRIORITIES)
        warning = _check_integer(raw["warning_percent"], 100, "warning_percent")
        return SlaRules(targets, warning)
    except (ValueError, OSError) as error:
        raise ValueError(f"SLA rules file {path}: {error}") from error
