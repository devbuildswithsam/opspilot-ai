"""Tests for evidence IDs, the timeline and the summary builders (OPS-22). No database."""

import re
from datetime import UTC, datetime, timedelta

import pytest

from app.evidence.ids import (
    GroupEvidence,
    InvalidEvidenceId,
    LogEvidence,
    MarkerEvidence,
    find_evidence_ids,
    group_evidence_id,
    log_evidence_id,
    marker_evidence_id,
    parse_evidence_id,
)
from app.evidence.summary import GroupWithSamples, IncidentFacts, SampleLine, build_summary
from app.evidence.timeline import (
    ChangeMarker,
    GroupFacts,
    IncidentTimes,
    ManualMarker,
    TimelineEvent,
    build_timeline,
    is_change,
)
from app.preprocessing.grouping import fingerprint
from app.preprocessing.redaction import Redactor

# --- IDs ------------------------------------------------------------------------------------


def test_format_and_parse_round_trip():
    assert log_evidence_id(12, 47) == "EV-LOG-12:47"
    assert parse_evidence_id("EV-LOG-12:47") == LogEvidence(12, 47)
    assert group_evidence_id(7, "3f2a9c01b4de") == "EV-GRP-7-3f2a9c01b4de"
    assert parse_evidence_id(" EV-GRP-7-3f2a9c01b4de ") == GroupEvidence(7, "3f2a9c01b4de")
    assert marker_evidence_id(5) == "EV-MRK-5"
    assert parse_evidence_id("EV-MRK-5") == MarkerEvidence(5)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "EV-LOG-12",
        "EV-LOG-12:",
        "EV-LOG-012:47",  # leading zero: every ID has exactly one spelling
        "EV-LOG-0:1",
        "ev-log-12:47",
        "EV-LOG-12:47 extra",
        "EV-GRP-7-3F2A9C01B4DE",  # fingerprints are lowercase hex
        "EV-GRP-7-3f2a9c01b4d",  # 11 characters
        "EV-GRP-7-3f2a9c01b4dex",
        "EV-MRK-0",
        "EV-MRK-05",
        "EV-MRK-5:1",
        "EV-MRK-99999999999",
        "EV-DOC-1",  # later stories
        "EV-LOG-99999999999:1",  # beyond the database's integer range
    ],
)
def test_invalid_ids(text):
    with pytest.raises(InvalidEvidenceId):
        parse_evidence_id(text)


def test_find_evidence_ids_in_text():
    text = (
        "Disk full [EV-LOG-2:53, EV-GRP-7-3f2a9c01b4de]. See EV-LOG-2:53 again; "
        "not EV-LOG-2:53:9 or xEV-LOG-1:1 or EV-LOG-012:4. Deployed [EV-MRK-3]."
    )
    assert find_evidence_ids(text) == ["EV-LOG-2:53", "EV-GRP-7-3f2a9c01b4de", "EV-MRK-3"]


def test_fingerprint_is_stable_and_distinct():
    first = fingerprint("Card <NUM> timed out", "pos", "ERROR")
    assert first == fingerprint("Card <NUM> timed out", "pos", "ERROR")
    assert re.fullmatch(r"[0-9a-f]{12}", first)
    assert first != fingerprint("Card <NUM> timed out", "pos", "WARN")
    assert first != fingerprint("Card <NUM> timed out", None, "ERROR")
    # The separator keeps fields apart: "a"+"bc" is not "ab"+"c".
    assert fingerprint("a", "bc", None) != fingerprint("ab", "c", None)


# --- Timeline --------------------------------------------------------------------------------

T0 = datetime(2026, 10, 2, 3, 10, tzinfo=UTC)
TIMES = IncidentTimes(T0, T0 + timedelta(minutes=15), T0 + timedelta(hours=2, minutes=30))


def make_group(**changes) -> GroupFacts:
    values = {
        "evidence_id": "EV-GRP-1-aaaaaaaaaaaa",
        "template": "ERROR: could not extend file <STR>: No space left on device",
        "service": "postgres",
        "level": "ERROR",
        "count": 12,
        "count_during": 12,
        "first_seen": T0 + timedelta(minutes=4),
        "last_seen": T0 + timedelta(minutes=24),
        "is_spike": True,
        "first_entry_id": "EV-LOG-2:53",
        "last_entry_id": "EV-LOG-2:88",
    }
    return GroupFacts(**{**values, **changes})


def test_timeline_events_in_order_with_evidence():
    change = ChangeMarker(
        "EV-LOG-2:9", T0 - timedelta(minutes=38), "rotation disabled", "logrotate"
    )
    events = build_timeline(TIMES, [make_group()], [change])

    assert [(e.kind, e.time - T0) for e in events] == [
        ("change", timedelta(minutes=-38)),
        ("incident_started", timedelta(0)),
        ("error_first_seen", timedelta(minutes=4)),
        ("incident_detected", timedelta(minutes=15)),
        ("error_last_seen", timedelta(minutes=24)),
        ("incident_resolved", timedelta(hours=2, minutes=30)),
    ]
    first = events[2]
    assert first.title.startswith("First: ERROR: could not extend file")
    assert "spike: 12 during the incident" in first.title
    assert first.evidence_ids == ["EV-GRP-1-aaaaaaaaaaaa", "EV-LOG-2:53"]
    assert events[4].evidence_ids == ["EV-GRP-1-aaaaaaaaaaaa", "EV-LOG-2:88"]
    assert events[0].title == "Change: rotation disabled (logrotate)"


def test_no_last_seen_event_for_non_spikes():
    events = build_timeline(IncidentTimes(None, None, None), [make_group(is_spike=False)], [])
    assert [e.kind for e in events] == ["error_first_seen"]


def test_same_time_ordering_start_before_errors():
    group = make_group(first_seen=T0, is_spike=False)
    events = build_timeline(TIMES, [group], [])
    assert [e.kind for e in events][:2] == ["incident_started", "error_first_seen"]


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("Deployment 2026.11.28-1 finished", True),
        ("deployed version 4.2 to prod", True),
        ("Configuration reloaded from staging-config@4e1c9a2", True),
        ("LOG: statement: DROP INDEX IF EXISTS idx_x;", True),
        ("Applied migration 2026_10_20_0848_cleanup", True),
        ("job cert-renew-internal is disabled; skipping", True),
        ("Service restarted by systemd", True),
        ("Started Session 4 of User deploy.", False),  # "deploy" is a user name here
        ("(deploy) CMD (/opt/scripts/push-metrics.sh)", False),
        ("Accepted publickey for deploy from 203.0.113.9", False),
        ("Health check OK", False),
    ],
)
def test_is_change(message, expected):
    assert is_change(message) is expected


# --- Summary ------------------------------------------------------------------------------

INCIDENT = IncidentFacts(
    id=1,
    title="Disk full on rpt-db-02, reported by li.gupta9@example.com",
    description="Exports failed. Card 4111111111111111 seen in a support note.",
    priority="P2",
    status="Resolved",
    category="infrastructure",
    affected_system="Reporting server",
    environment="production",
    times=TIMES,
)


def groups_with_samples(how_many: int) -> list[GroupWithSamples]:
    items = []
    for n in range(1, how_many + 1):
        group = make_group(evidence_id=f"EV-GRP-1-{n:012x}", template=f"Problem number {n} " * 5)
        samples = [
            SampleLine(
                f"EV-LOG-2:{n * 10 + i}",
                T0,
                "ERROR",
                "pos",
                f"Payment for li.gupta9@example.com failed card=4111111111111111 try {i}",
                "java.io.IOException: boom" if i == 0 else None,
            )
            for i in range(3)
        ]
        items.append(GroupWithSamples(group, samples))
    return items


def summary(groups=3, max_chars=12_000, changes=()):
    timeline = build_timeline(TIMES, [g.group for g in groups_with_samples(groups)], list(changes))
    return build_summary(INCIDENT, timeline, groups_with_samples(groups), Redactor(), max_chars)


def test_summary_content_and_ids():
    result = summary()

    assert result.text.startswith("INCIDENT 1: Disk full on rpt-db-02, reported by <EMAIL_1>")
    assert "TIMELINE (UTC)" in result.text and "TOP ERROR GROUPS" in result.text
    assert "#1 [EV-GRP-1-000000000001] ERROR postgres x12 SPIKE" in result.text
    assert "- [EV-LOG-2:10]" in result.text
    assert "exception: java.io.IOException: boom" in result.text
    assert (result.groups_included, result.groups_omitted, result.truncated) == (3, 0, False)
    assert result.data["error_groups"][0]["samples"][0]["evidence_id"] == "EV-LOG-2:10"
    assert result.data["incident"]["title"].endswith("<EMAIL_1>")


def test_summary_is_redacted_with_consistent_placeholders():
    result = summary()
    assert "example.com" not in result.text
    assert "4111111111111111" not in result.text
    # The same email is <EMAIL_1> in the title and in every sample line.
    assert "<EMAIL_2>" not in result.text
    assert result.text.count("<EMAIL_1>") == 1 + 3 * 3
    assert result.redaction_counts["email"] >= 10
    assert result.redaction_counts["card"] >= 10


@pytest.mark.parametrize("max_chars", [2_000, 2_500, 3_000, 4_000])
def test_summary_never_exceeds_the_limit_and_never_breaks_an_id(max_chars):
    result = summary(groups=30, max_chars=max_chars)

    assert result.size_chars <= max_chars
    assert result.truncated
    assert 0 < result.groups_included < 30  # the timeline never crowds out the groups
    assert result.groups_included + result.groups_omitted == 30
    # Every "EV-" in the text is the start of a complete, valid ID.
    assert result.text.count("EV-") == len(
        re.findall(r"EV-(?:LOG-\d+:\d+|GRP-\d+-[0-9a-f]{12})", result.text)
    )
    # The data holds exactly what the text holds.
    assert len(result.data["error_groups"]) == result.groups_included


def test_summary_mentions_left_out_groups():
    result = summary(groups=30, max_chars=4_000)
    assert f"({result.groups_omitted} more groups left out" in result.text


def test_summary_without_errors():
    result = build_summary(INCIDENT, build_timeline(TIMES, [], []), [], Redactor(), 12_000)
    assert "- (no errors found in the uploaded logs)" in result.text
    assert not result.truncated


# --- Engineer markers ------------------------------------------------------------------------


def marker(n: int, minutes: int, **changes) -> ManualMarker:
    values = {
        "evidence_id": f"EV-MRK-{n}",
        "time": T0 + timedelta(minutes=minutes),
        "kind": "deployment",
        "title": f"Deployed checkout v2.{n}",
        "details": None,
        "created_by": "local-engineer",
    }
    return ManualMarker(**{**values, **changes})


def test_markers_appear_in_the_timeline_with_their_id():
    events = build_timeline(
        TIMES,
        [],
        [],
        [
            marker(1, -5, details="Pipeline #812, canary skipped"),
            marker(2, 0, kind="config_change", title="DB pool 50 -> 10"),
        ],
    )
    assert (events[0].kind, events[0].title, events[0].evidence_ids) == (
        "marker",
        "Deployment: Deployed checkout v2.1 - Pipeline #812, canary skipped "
        "(added by local-engineer)",
        ["EV-MRK-1"],
    )
    # At the same moment: the incident start, then the marker.
    assert [e.kind for e in events[1:3]] == ["incident_started", "marker"]
    assert events[2].title.startswith("Config change: DB pool 50 -> 10")


def test_summary_keeps_markers_when_events_must_be_left_out():
    # 60 log-found changes before the incident (more than the summary's 40
    # events), and one engineer marker after all of them.
    changes = [
        TimelineEvent(
            T0 - timedelta(minutes=60 - n), "change", f"Change: reload {n}", [f"EV-LOG-3:{n}"]
        )
        for n in range(1, 61)
    ]
    timeline = sorted(
        build_timeline(TIMES, [], [], [marker(9, 30)]) + changes, key=lambda event: event.time
    )
    result = build_summary(INCIDENT, timeline, [], Redactor(), 12_000)

    assert result.truncated
    assert "EV-MRK-9" in result.text  # kept, although it is one of the newest events
    kinds = [event["kind"] for event in result.data["timeline"]]
    assert {"incident_started", "incident_detected", "incident_resolved", "marker"} <= set(kinds)
    # Still shown in time order.
    times = [datetime.fromisoformat(event["time"]) for event in result.data["timeline"]]
    assert times == sorted(times)
    # The other places went to the oldest log-found changes.
    assert "[EV-LOG-3:1]" in result.text
    assert "[EV-LOG-3:40]" not in result.text


def test_marker_text_is_redacted_in_the_summary():
    timeline = build_timeline(
        TIMES, [], [], [marker(4, 10, details="Approved by li.gupta9@example.com")]
    )
    result = build_summary(INCIDENT, timeline, [], Redactor(), 12_000)
    assert "example.com" not in result.text
    assert "Approved by <EMAIL_1>" in result.text  # same person as in the title
