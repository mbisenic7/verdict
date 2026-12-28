"""A small, typed policy language with first-match semantics."""

import operator
import re
from functools import lru_cache
from dataclasses import dataclass
from pydantic import BaseModel, Field, ConfigDict
from typing import Literal

DEFAULT = """decline burst when prior_5m >= 6
decline ceiling when cents >= 200000
review unusual when foreign == true and cents >= 20000
review high_value when cents >= 80000
approve otherwise"""


class Transaction(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")
    account: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,40}$")
    merchant: str = Field(min_length=1, max_length=50)
    cents: int = Field(ge=1, le=100_000_000)
    foreign: bool
    channel: Literal["web", "store", "mobile"]


OPS = {
    "<": operator.lt,
    "<=": operator.le,
    "==": operator.eq,
    ">": operator.gt,
    ">=": operator.ge,
    "!=": operator.ne,
}


@dataclass(frozen=True)
class Rule:
    outcome: str
    reason: str
    checks: tuple

    def matches(self, facts):
        return all(
            OPS[op](facts[field], expected) for field, op, expected in self.checks
        )


def parse_check(expr):
    m = re.fullmatch(
        r"(cents|prior_5m|foreign|channel)\s*(==|!=|>=|<=|>|<)\s*(\w+)", expr.strip()
    )
    if not m:
        raise ValueError("expected a field, operator and value")
    field, op, value = m.groups()
    if field in ("cents", "prior_5m"):
        if not re.fullmatch(r"[0-9]{1,10}", value):
            raise ValueError("use unsigned integers")
        value = int(value)
    elif op not in ("==", "!="):
        raise ValueError("use == or != for channel and foreign")
    elif field == "foreign":
        if value not in ("true", "false"):
            raise ValueError("expected true or false")
        value = value == "true"
    elif value not in ("web", "mobile", "store"):
        raise ValueError("unknown channel")
    return field, op, value


@lru_cache(maxsize=64)
def compile_policy(source):
    if len(source) > 4096:
        raise ValueError("policy exceeds 4096 characters")
    rules = []
    for i, line in enumerate(source.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            if rules and not rules[-1].checks:
                raise ValueError("otherwise must come last")
            m = re.fullmatch(
                r"(approve|review|decline) ([a-z_][a-z0-9_]{0,31})(?: when (.+))?", line
            )
            if not m:
                raise ValueError("expected action name when condition")
            action, name, conds = m.groups()
            if (name == "otherwise") != (conds is None):
                raise ValueError("use 'action otherwise' for the fallback")
            if any(r.reason == name for r in rules):
                raise ValueError("duplicate rule name")
            checks = (
                tuple(parse_check(s) for s in conds.split(" and ")) if conds else ()
            )
            rules.append(Rule(action, name, checks))
        except ValueError as e:
            raise ValueError(f"line {i}: {e}") from e
    if not rules or rules[-1].checks:
        raise ValueError("end with an otherwise rule")
    return tuple(rules)


def evaluate(source, facts):
    r = next(rule for rule in compile_policy(source) if rule.matches(facts))
    return r.outcome, r.reason
