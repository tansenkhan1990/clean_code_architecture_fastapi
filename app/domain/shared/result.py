"""Success-or-expected-failure values.

Expected business failures are data. Unexpected faults stay exceptions and are
handled by infrastructure. This is the Python analogue of a Result type:
`Ok(value)` or `Err(error)`, never a raised domain exception.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Generic, Literal, TypeVar, Union

T = TypeVar("T")
E = TypeVar("E")


@dataclass(frozen=True, slots=True)
class Ok(Generic[T]):
    value: T

    @property
    def ok(self) -> Literal[True]:
        return True


@dataclass(frozen=True, slots=True)
class Err(Generic[E]):
    error: E

    @property
    def ok(self) -> Literal[False]:
        return False


Result = Union[Ok[T], Err[E]]


def ok(value: T) -> Ok[T]:
    return Ok(value)


def err(error: E) -> Err[E]:
    return Err(error)


def is_ok(result: Result[T, E]) -> bool:
    return isinstance(result, Ok)


def is_err(result: Result[T, E]) -> bool:
    return isinstance(result, Err)


def unwrap(result: Result[T, E]) -> T:
    """Return a value that a prior check guarantees exists."""
    if isinstance(result, Err):
        raise ValueError(f"Unwrapped an Err result: {result.error}")

    return result.value
