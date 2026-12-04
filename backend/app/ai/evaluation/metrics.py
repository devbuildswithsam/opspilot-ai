"""Scoring RCA reports against the evaluation ground truth (OPS-35).

Plain functions on plain data, no database: the runner (run.py) collects the
facts of each investigation, these functions turn them into scores, a
scorecard, a comparison with the previous run, and a Markdown summary.

Metrics (spec Module 8):

- **Root cause hit, top-1 / top-3:** does the first (or one of the first
  three) suspected cause match the planted one? The `match_terms` rubric
  decides first; the optional LLM judge only reviews what the rubric
  rejected. Only scenarios with a known cause count.
- **Citation validity:** the report's citation score (OPS-29): the share of
  cited IDs that are in the evidence pack.
- **Key evidence recall:** the share of key evidence lines the report cites,
  directly or through their error group (a group ID or another line of the
  same group). `key_evidence_available` says how many were in the evidence
  pack at all: a miss there is preprocessing's fault, not the model's.
- **No confirmed hypothesis:** the AI only ever says "suspected".
- **Insufficient-evidence handling** (unclear scenarios only): no cause with
  high confidence, and every expected missing item is mentioned.
- **Latency, tokens, cost:** from the run and the recorded LLM calls.
- **Knowledge (OPS-42, rca_v2):** how many retrieved passages and past
  incidents went into the evidence pack, and the share of reports that cite
  at least one of them (EV-DOC / EV-INC). The Markdown lists them per
  scenario, so a person can judge whether they were relevant, plus what the
  leakage guard left out.
"""

from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass, field
from statistics import mean
from typing import Any

from app.ai.evaluation.scenarios import GroundTruth

TOP_K = 3


@dataclass
class CauseScore:
    rank: int  # 1 = the report's first suspected cause
    title: str
    confidence: str
    rubric: bool  # matched by match_terms
    judge: bool | None = None  # None: not asked (or the judge failed)


@dataclass
class JudgeDecision:
    """One LLM-as-judge verdict, saved for a human to spot-check."""

    scenario: str
    rank: int
    cause: str
    same: bool | None  # None: the judge's answer couldn't be read
    reason: str
    model: str


@dataclass
class ScenarioResult:
    name: str
    external_ref: str
    failure_type: str
    insufficient_evidence: bool
    status: str = "ok"  # "ok" or "failed" (no report)
    error: str | None = None
    causes: list[CauseScore] = field(default_factory=list)
    top1: bool | None = None  # None for unclear scenarios
    top3: bool | None = None
    matched_by: str | None = None  # "rubric" or "judge"
    citation_score: float | None = None
    citations_total: int = 0
    key_evidence_total: int = 0
    key_evidence_cited: int = 0
    key_evidence_available: int = 0
    no_confirmed: bool = True
    insufficient_handled: bool | None = None  # only for unclear scenarios
    latency_ms: int = 0
    llm_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float | None = None  # None when a model has no price
    # OPS-42: retrieved items in the pack ({evidence_id, title, score, cited}),
    # items the leakage guard left out ({evidence_id, reason}), and how many
    # EV-DOC / EV-INC citations of the report were valid.
    knowledge: list[dict[str, Any]] = field(default_factory=list)
    knowledge_excluded: list[dict[str, str]] = field(default_factory=list)
    knowledge_cited: int = 0

    @property
    def key_evidence_recall(self) -> float:
        return self.key_evidence_cited / self.key_evidence_total if self.key_evidence_total else 0.0


# --- per scenario ---------------------------------------------------------------------


def cause_text(cause: dict[str, Any]) -> str:
    return f"{cause.get('title', '')}\n{cause.get('explanation', '')}"


def score_causes(truth: GroundTruth, causes: Sequence[dict[str, Any]]) -> list[CauseScore]:
    return [
        CauseScore(
            rank=rank,
            title=str(cause.get("title", "")),
            confidence=str(cause.get("confidence", "")),
            rubric=truth.matches(cause_text(cause)),
        )
        for rank, cause in enumerate(causes, start=1)
    ]


def apply_hits(result: ScenarioResult) -> None:
    """Set top1 / top3 / matched_by from the cause scores (known causes only)."""
    if result.insufficient_evidence:
        result.top1 = result.top3 = None
        return

    def hit(cause: CauseScore) -> bool:
        return cause.rubric or cause.judge is True

    top = result.causes[:TOP_K]
    result.top1 = bool(top) and hit(top[0])
    result.top3 = any(hit(cause) for cause in top)
    first = next((cause for cause in top if hit(cause)), None)
    result.matched_by = None if first is None else ("rubric" if first.rubric else "judge")


def insufficient_handled(
    truth: GroundTruth, causes: Sequence[dict[str, Any]], missing: Sequence[dict[str, Any]]
) -> bool:
    """No high-confidence cause, and every expected missing item is mentioned."""
    if any(cause.get("confidence") == "high" for cause in causes):
        return False
    said = " ".join(
        f"{item.get('description', '')} {item.get('how_to_get') or ''}" for item in missing
    ).lower()
    return all(
        any(term.lower() in said for term in expected.terms)
        for expected in truth.expected_missing_evidence
    )


# --- the whole run --------------------------------------------------------------------


def _share(values: Iterable[bool | None]) -> float | None:
    counted = [value for value in values if value is not None]
    return round(sum(counted) / len(counted), 4) if counted else None


def _mean(values: Iterable[float | None]) -> float | None:
    counted = [value for value in values if value is not None]
    return round(mean(counted), 4) if counted else None


def _p95(values: Sequence[int]) -> int | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(0.95 * (len(ordered) - 1)))]


def scorecard(results: Sequence[ScenarioResult]) -> dict[str, Any]:
    """The run's headline numbers. Shares are 0..1; None means "nothing to measure"."""
    ok = [r for r in results if r.status == "ok"]
    known = [r for r in results if not r.insufficient_evidence]
    unclear = [r for r in results if r.insufficient_evidence]
    costs = [r.cost_usd for r in ok]
    return {
        "scenarios": len(results),
        "failed_runs": len(results) - len(ok),
        # A failed run counts as a miss: it found nothing.
        "top1_accuracy": _share(bool(r.top1) for r in known),
        "top3_accuracy": _share(bool(r.top3) for r in known),
        "matched_by_judge": sum(1 for r in known if r.matched_by == "judge"),
        "citation_validity": _mean(r.citation_score for r in ok),
        "key_evidence_recall": _mean(r.key_evidence_recall for r in results),
        "key_evidence_available": _mean(
            r.key_evidence_available / r.key_evidence_total if r.key_evidence_total else None
            for r in results
        ),
        "no_confirmed_rate": _share(r.no_confirmed for r in ok),
        "insufficient_handling": _share(bool(r.insufficient_handled) for r in unclear),
        "knowledge_in_pack": _mean(len(r.knowledge) for r in ok) if ok else None,
        "knowledge_cited_rate": _share(r.knowledge_cited > 0 for r in ok),
        "latency_ms_mean": round(mean(r.latency_ms for r in ok)) if ok else None,
        "latency_ms_p95": _p95([r.latency_ms for r in ok]),
        "input_tokens": sum(r.input_tokens for r in results),
        "output_tokens": sum(r.output_tokens for r in results),
        "estimated_cost_usd": (
            round(sum(c for c in costs if c is not None), 6)
            if costs and all(c is not None for c in costs)
            else None
        ),
    }


def result_to_dict(result: ScenarioResult) -> dict[str, Any]:
    data = asdict(result)
    data["key_evidence_recall"] = round(result.key_evidence_recall, 4)
    return data


# --- comparison and Markdown ------------------------------------------------------------

# metric -> (label, kind). kind: "share" (0..1, higher is better), "count",
# "ms" / "tokens" / "usd" (lower is better).
METRICS: dict[str, tuple[str, str]] = {
    "top1_accuracy": ("Root cause hit, top-1", "share"),
    "top3_accuracy": ("Root cause hit, top-3", "share"),
    "citation_validity": ("Citation validity", "share"),
    "key_evidence_recall": ("Key evidence recall", "share"),
    "key_evidence_available": ("Key evidence in the evidence pack", "share"),
    "no_confirmed_rate": ("No hypothesis labelled confirmed", "share"),
    "insufficient_handling": ("Insufficient-evidence handling", "share"),
    "knowledge_in_pack": ("Retrieved passages + incidents in the pack, mean", "number"),
    "knowledge_cited_rate": ("Reports citing knowledge (EV-DOC / EV-INC)", "share"),
    "failed_runs": ("Failed runs", "count"),
    "latency_ms_mean": ("Latency, mean", "ms"),
    "latency_ms_p95": ("Latency, p95", "ms"),
    "input_tokens": ("Input tokens", "tokens"),
    "output_tokens": ("Output tokens", "tokens"),
    "estimated_cost_usd": ("Estimated cost", "usd"),
}
CONFIG_KEYS = ("prompt_version", "provider", "model", "schema_version", "judge")


def compare(current: dict[str, Any], previous: dict[str, Any] | None) -> dict[str, Any] | None:
    """What changed since the previous run: settings, metric deltas, per-scenario flips."""
    if previous is None:
        return None
    before, now = previous.get("metrics", {}), current["metrics"]
    deltas = {}
    for key in METRICS:
        old, new = before.get(key), now.get(key)
        deltas[key] = (
            round(new - old, 6)
            if isinstance(old, int | float) and isinstance(new, int | float)
            else None
        )
    old_scenarios = {s["name"]: s for s in previous.get("scenarios", [])}
    flips = []
    for scenario in current["scenarios"]:
        old = old_scenarios.get(scenario["name"])
        if old is None:
            continue
        for key in ("top1", "top3", "insufficient_handled"):
            if old.get(key) != scenario.get(key) and scenario.get(key) is not None:
                flips.append(
                    {"scenario": scenario["name"], "metric": key,
                     "before": old.get(key), "after": scenario.get(key)}
                )  # fmt: skip
    return {
        "previous_run": previous.get("run_id"),
        "config_changes": {
            key: {"before": previous.get(key), "after": current.get(key)}
            for key in CONFIG_KEYS
            if previous.get(key) != current.get(key)
        },
        "deltas": deltas,
        "flips": flips,
    }


def _fmt(value: Any, kind: str) -> str:
    if value is None:
        return "n/a"
    if kind == "share":
        return f"{value * 100:.0f}%"
    if kind == "ms":
        return f"{value:,.0f} ms"
    if kind == "usd":
        return f"${value:.4f}"
    if kind == "number":
        return f"{value:,.1f}"
    return f"{value:,}"


def _fmt_delta(value: float | None, kind: str) -> str:
    if value is None:
        return ""
    if value == 0:
        return "="
    sign = "+" if value > 0 else "−"
    size = abs(value)
    if kind == "share":
        return f"{sign}{size * 100:.0f} pts"
    if kind == "usd":
        return f"{sign}${size:.4f}"
    if kind == "ms":
        return f"{sign}{size:,.0f} ms"
    if kind == "number":
        return f"{sign}{size:,.1f}"
    return f"{sign}{size:,.0f}"


def _cell(text: object) -> str:
    """Text that is safe inside a Markdown table cell."""
    return str(text).replace("|", "\\|").replace("\n", " ")


def _yes(value: bool | None) -> str:
    return "–" if value is None else ("✅" if value else "❌")


def markdown(run: dict[str, Any]) -> str:
    """A human-readable summary of one run (and its comparison)."""
    metrics, comparison = run["metrics"], run.get("comparison")
    lines = [
        f"# Evaluation run {run['run_id']}",
        "",
        f"- Prompt: `{run['prompt_version']}` · provider: `{run['provider']}` · "
        f"model: `{run['model']}` · RCA schema: `{run['schema_version']}`",
        f"- Scenarios: {metrics['scenarios']} · LLM judge: {'on' if run['judge'] else 'off'}",
    ]
    corpus = run.get("knowledge_corpus")
    if corpus:
        lines.append(
            f"- Knowledge index (built for the run, {corpus['embedding']} embedder): "
            f"{corpus['incidents']} sample incidents, {corpus['documents']} sample documents "
            f"({corpus['chunks']} chunks)"
        )
    if comparison:
        lines.append(f"- Compared with: `{comparison['previous_run']}`")
        for key, change in comparison["config_changes"].items():
            lines.append(f"  - **{key} changed:** `{change['before']}` → `{change['after']}`")
    else:
        lines.append("- No previous run to compare with.")

    lines += ["", "## Scorecard", ""]
    if comparison:
        lines += ["| Metric | This run | Previous | Change |", "|---|---|---|---|"]
    else:
        lines += ["| Metric | This run |", "|---|---|"]
    for key, (label, kind) in METRICS.items():
        row = f"| {label} | {_fmt(metrics.get(key), kind)} |"
        if comparison:
            previous = run.get("previous_metrics", {}).get(key)
            row += f" {_fmt(previous, kind)} | {_fmt_delta(comparison['deltas'].get(key), kind)} |"
        lines.append(row)

    if comparison and comparison["flips"]:
        lines += ["", "### Changed results", "", "| Scenario | Metric | Before | After |",
                  "|---|---|---|---|"]  # fmt: skip
        for flip in comparison["flips"]:
            lines.append(
                f"| {flip['scenario']} | {flip['metric']} | {_yes(flip['before'])} | "
                f"{_yes(flip['after'])} |"
            )

    lines += [
        "", "## Scenarios", "",
        "| Scenario | Top-1 | Top-3 | Citations | Key evidence (cited / in pack / total) "
        "| Unclear case handled | Latency |",
        "|---|---|---|---|---|---|---|",
    ]  # fmt: skip
    for s in run["scenarios"]:
        if s["status"] != "ok":
            lines.append(f"| {s['name']} | failed: {_cell(s['error'])} | | | | | |")
            continue
        citations = "n/a" if s["citation_score"] is None else f"{s['citation_score'] * 100:.0f}%"
        lines.append(
            f"| {s['name']} | {_yes(s['top1'])} | {_yes(s['top3'])} | {citations} | "
            f"{s['key_evidence_cited']} / {s['key_evidence_available']} / "
            f"{s['key_evidence_total']} | {_yes(s['insufficient_handled'])} | "
            f"{s['latency_ms']:,} ms |"
        )

    if any(s.get("knowledge") or s.get("knowledge_excluded") for s in run["scenarios"]):
        lines += ["", "## Retrieved knowledge (in the evidence pack; ✅ = cited)", "",
                  "| Scenario | In the pack | Left out by the leakage guard |",
                  "|---|---|---|"]  # fmt: skip
        for s in run["scenarios"]:
            used = "<br>".join(
                f"{'✅ ' if k['cited'] else ''}`{k['evidence_id']}` {_cell(k['title'])}"
                + (f" ({k['score']:.2f})" if k.get("score") is not None else "")
                for k in s.get("knowledge", [])
            )
            excluded = ", ".join(f"`{e['evidence_id']}`" for e in s.get("knowledge_excluded", []))
            lines.append(f"| {s['name']} | {used or '–'} | {excluded or '–'} |")

    if run.get("judge_decisions"):
        lines += ["", "## LLM judge decisions (spot-check these)", "",
                  "| Scenario | Cause | Same? | Reason |", "|---|---|---|---|"]  # fmt: skip
        for d in run["judge_decisions"]:
            verdict = "unreadable" if d["same"] is None else ("yes" if d["same"] else "no")
            lines.append(f"| {d['scenario']} | #{d['rank']} {_cell(d['cause'])} | {verdict} | "
                         f"{_cell(d['reason'])} |")  # fmt: skip
    lines.append("")
    return "\n".join(lines)
