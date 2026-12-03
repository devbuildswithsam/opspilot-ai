"""The incident timeline: what happened when, each event with its evidence IDs.

Built from facts we already have (no AI involved):

- the incident's own times: started, detected, resolved
- for each top error group: when it first appeared (marked as a spike if it
  is one) and, for spikes, when it was last seen (the errors stopped)
- change markers found in the logs: deployments, restarts, config changes,
  schema changes...
- markers engineers added (deployments, config changes that may not be in the
  logs at all), each with its own evidence ID (EV-MRK-<id>)

Events are sorted by time. Each one lists the IDs that prove it, so nothing
in the timeline has to be taken on trust.
"""

import re
from dataclasses import dataclass, field
from datetime import datetime

# Log messages that suggest something was changed. Checked on every entry,
# whatever its level ("Deployment finished" is usually INFO).
CHANGE_WORDS = re.compile(
    # Not plain "deploy": on servers that's often a user name ("User deploy").
    r"\b(?:deploy(?:ed|ments?|ing)|rollout|rolled (?:out|back)|roll(?:ing)? back|rollback"
    r"|released?|restart(?:ed|ing)?|reboot(?:ed|ing)?"
    r"|config(?:uration)? (?:change[ds]?|reload(?:ed)?|updated?)"
    r"|upgrade[ds]?|migration|schema change|feature flag|failover"
    r"|(?:ALTER|DROP|CREATE) (?:TABLE|INDEX)|disabled|enabled)\b",
    re.IGNORECASE,
)
# The SQL pre-filter: cheap "contains" checks before the regex above.
CHANGE_KEYWORDS = (
    "deployed", "deploying", "deployment", "rollout", "rolled", "rollback", "roll back",
    "release", "restart", "reboot", "config", "upgrade", "migration", "schema",
    "feature flag", "failover",
    "alter ", "drop ", "create ", "disabled", "enabled",
)  # fmt: skip
MAX_CHANGE_MARKERS = 20
MAX_TITLE_LENGTH = 200

# Order of events that happen at the same moment.
KIND_ORDER = {
    "incident_started": 0,
    "incident_detected": 1,
    "marker": 2,
    "change": 3,
    "error_first_seen": 4,
    "error_last_seen": 5,
    "incident_resolved": 6,
}
MARKER_LABELS = {"deployment": "Deployment", "config_change": "Config change", "other": "Change"}


@dataclass(frozen=True)
class TimelineEvent:
    time: datetime
    kind: str  # one of KIND_ORDER
    title: str
    evidence_ids: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class IncidentTimes:
    started_at: datetime | None
    detected_at: datetime | None
    resolved_at: datetime | None


@dataclass(frozen=True)
class GroupFacts:
    """The parts of an error group the timeline needs."""

    evidence_id: str
    template: str
    service: str | None
    level: str | None
    count: int
    count_during: int
    first_seen: datetime | None
    last_seen: datetime | None
    is_spike: bool
    first_entry_id: str | None  # EV-LOG-... of the first sample entry
    last_entry_id: str | None = None


@dataclass(frozen=True)
class ChangeMarker:
    evidence_id: str  # EV-LOG-...
    time: datetime
    message: str
    service: str | None = None


@dataclass(frozen=True)
class ManualMarker:
    """A change an engineer added (a timeline_markers row)."""

    evidence_id: str  # EV-MRK-...
    time: datetime
    kind: str  # deployment, config_change or other
    title: str
    details: str | None
    created_by: str


def is_change(message: str) -> bool:
    return CHANGE_WORDS.search(message) is not None


def _short(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= MAX_TITLE_LENGTH else text[: MAX_TITLE_LENGTH - 1] + "…"


def _where(group: GroupFacts) -> str:
    parts = [part for part in (group.level, group.service) if part]
    return f" ({', '.join(parts)})" if parts else ""


def build_timeline(
    incident: IncidentTimes,
    groups: list[GroupFacts],
    changes: list[ChangeMarker],
    markers: list[ManualMarker] | None = None,
) -> list[TimelineEvent]:
    """All events, sorted by time (then by KIND_ORDER)."""
    events: list[TimelineEvent] = []
    for kind, time, title in (
        ("incident_started", incident.started_at, "Incident started"),
        ("incident_detected", incident.detected_at, "Incident detected"),
        ("incident_resolved", incident.resolved_at, "Incident resolved"),
    ):
        if time is not None:
            events.append(TimelineEvent(time, kind, title))

    for group in groups:
        ids = [group.evidence_id, *([group.first_entry_id] if group.first_entry_id else [])]
        if group.first_seen is not None:
            spike = f", spike: {group.count_during} during the incident" if group.is_spike else ""
            title = f"First: {group.template}{_where(group)} [{group.count}x{spike}]"
            events.append(TimelineEvent(group.first_seen, "error_first_seen", _short(title), ids))
        # For spikes, when they stopped is part of the story (recovery).
        if group.is_spike and group.last_seen is not None and group.last_seen != group.first_seen:
            last_ids = [group.evidence_id, *([group.last_entry_id] if group.last_entry_id else [])]
            title = f"Last: {group.template}{_where(group)}"
            events.append(
                TimelineEvent(group.last_seen, "error_last_seen", _short(title), last_ids)
            )

    for change in changes[:MAX_CHANGE_MARKERS]:
        where = f" ({change.service})" if change.service else ""
        title = f"Change: {change.message}{where}"
        events.append(TimelineEvent(change.time, "change", _short(title), [change.evidence_id]))

    for marker in markers or []:
        label = MARKER_LABELS.get(marker.kind, "Change")
        details = f" - {marker.details}" if marker.details else ""
        title = f"{label}: {marker.title}{details} (added by {marker.created_by})"
        events.append(TimelineEvent(marker.time, "marker", _short(title), [marker.evidence_id]))

    return sorted(events, key=lambda event: (event.time, KIND_ORDER[event.kind]))
