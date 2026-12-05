"""The common interface every integration adapter implements (ADR 0016).

An adapter answers **reads** only. It names its operations ("search_issues",
"query_metrics", ...) and answers `read(operation, arguments)` with plain
JSON-able data. The caller (`IntegrationService`) records each call, redacts
the answer and makes it citable evidence; the adapter knows nothing about
that. Writes are not part of this interface: they go through an executor that
takes an `ApprovedAction` (Jira: OPS-77).

Adding a connector = one class with `name`, `mode`, `operations`, `check()`
and `read()`, registered in `registry.py`. The investigation engine doesn't
change.
"""

from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class Operation:
    name: str
    description: str  # shown on System status


class IntegrationAdapter(Protocol):
    name: str  # "jira", "grafana", "crm"
    mode: str  # "mock" or "real"
    operations: tuple[Operation, ...]

    def check(self) -> str:
        """Can it be reached? Return a short detail ("signed in as …");
        raise IntegrationUnavailable / IntegrationError otherwise."""
        ...

    def read(self, operation: str, arguments: dict[str, Any]) -> Any:
        """Answer a read. Raise IntegrationError if the system says no."""
        ...
