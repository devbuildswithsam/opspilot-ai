"""Log scenarios for the evaluation set in evaluation/scenarios/ (OPS-34).

Each evaluation incident (INC-900NN) gets its logs from one `Scenario`:

- eleven reuse a sample incident's planted failure (same story, but other
  random noise, because the scenario code is part of the random seed);
- five are new: a queue backlog, a date-format change, an expired refresh
  token, and two cases where the logs are not enough to name one cause.

Everything here is fictional. The generator writes the files with
`python -m app.scripts.generate_eval_logs`; `ground_truth.yaml` in each
scenario folder is written by hand.
"""

from dataclasses import replace

from app.sample_logs.generator import LogBuilder, LogFile, java_stack, python_traceback
from app.sample_logs.scenarios import SCENARIOS, Scenario

# evaluation incident -> sample incident whose planted failure it reuses
REUSED = {
    "INC-90001": "INC-10001",  # disk full
    "INC-90002": "INC-10003",  # bad configuration change
    "INC-90003": "INC-10006",  # out of memory
    "INC-90004": "INC-10008",  # migration dropped an index
    "INC-90005": "INC-10011",  # database connection pool exhausted
    "INC-90006": "INC-10013",  # SSO signing key cached too long
    "INC-90007": "INC-10015",  # expired certificate
    "INC-90008": "INC-10019",  # third-party rate limit
    "INC-90009": "INC-10021",  # DNS failures
    "INC-90010": "INC-10022",  # bad deployment
    "INC-90011": "INC-10025",  # downstream timeouts
}


# --- INC-90012: consumer group stuck rebalancing, queue backlog grows ------------


def _queue_backlog(b: LogBuilder) -> None:
    consumer, broker = "fulfilment-consumer.jsonl", "broker-01-syslog.log"
    b.add(consumer, -20, "INFO",
          "Consumer config loaded: max.poll.records=2000 (was 100), "
          "max.poll.interval.ms=300000", key=True, logger="ConsumerConfig")  # fmt: skip
    b.repeat(
        consumer, 0, 75, 14, "WARN",
        lambda fk, i: f"Poll loop took {fk.rng.randint(320, 480)}s for 2000 records, more than "
        "max.poll.interval.ms=300000; consumer left group fulfilment-workers",
        logger="PollLoop",
    )  # fmt: skip
    b.repeat(
        broker, 1, 76, 14, "INFO",
        lambda fk, i: f"[GroupCoordinator 1]: Preparing to rebalance group fulfilment-workers "
        f"in state PreparingRebalance with old generation {212 + i} (reason: member left)",
        program="kafka",
    )  # fmt: skip
    b.repeat(
        broker, 5, 76, 10, "WARN",
        lambda fk, i: f"Consumer lag for group fulfilment-workers on orders.created is "
        f"{4800 * (i + 1)} messages",
        program="lag-exporter",
    )  # fmt: skip
    b.repeat(
        consumer, 2, 76, 12, "ERROR",
        "Commit failed: CommitFailedException (group has already rebalanced); "
        "batch will be processed again",
        logger="OffsetCommitter",
    )  # fmt: skip


# --- INC-90013: supplier feed switched its date format -----------------------------


def _date_format_change(b: LogBuilder) -> None:
    f = "price-import.log"
    b.add(f, -1, "INFO", "Downloaded supplier feed prices-2026-11-30.csv (4812 rows)",
          logger="FeedDownloader")  # fmt: skip
    b.add(f, -1, "WARN",
          "Feed header changed since last import: format_version 2 -> 3 "
          "(effective_date now written as dd/MM/yyyy)",
          key=True, logger="FeedInspector")  # fmt: skip
    b.repeat(
        f, 0, 3, 20, "ERROR",
        lambda fk, i: f"Row {2 + i * 240}: cannot parse effective_date '30/11/2026' "
        "(expected yyyy-MM-dd)",
        logger="PriceRowParser",
        stack=java_stack(
            "java.time.format.DateTimeParseException: Text '30/11/2026' could not be parsed "
            "at index 2",
            [
                "java.base/java.time.format.DateTimeFormatter.parseResolved0"
                "(DateTimeFormatter.java:2108)",
                "java.base/java.time.LocalDate.parse(LocalDate.java:430)",
                "com.abctech.pricing.feed.PriceRowParser.parse(PriceRowParser.java:61)",
            ],
        ),
        stack_every=5,
    )  # fmt: skip
    b.add(f, 4, "ERROR", "Price import finished: 0 of 4812 rows loaded, 4812 rejected",
          key=True, logger="PriceImportJob")  # fmt: skip
    b.repeat(
        f, 20, 80, 6, "WARN",
        lambda fk, i: f"Store {fk.store()} requested today's price list: none available, "
        "serving yesterday's prices",
        key_first=False, logger="PriceListApi",
    )  # fmt: skip


# --- INC-90014: partner API refresh token expired ------------------------------------


def _refresh_token_expiry(b: LogBuilder) -> None:
    f = "partner-bridge.jsonl"
    b.add(f, -40, "INFO",
          "Partner OAuth client: refresh token issued 2026-09-02, lifetime 90 days",
          key=True, logger="partner_bridge.auth")  # fmt: skip
    b.add(f, 0, "ERROR",
          "Token refresh failed: 400 invalid_grant (refresh token expired)",
          key=True, logger="partner_bridge.auth",
          stack=python_traceback(
              [
                  ("/app/partner_bridge/auth.py", 57, "refresh",
                   "response.raise_for_status()"),
              ],
              "partner_bridge.auth.OAuthError: invalid_grant: refresh token expired",
          ))  # fmt: skip
    b.repeat(
        f, 0.5, 70, 30, "WARN",
        lambda fk, i: f"Partner API returned 401 Unauthorized for points batch "
        f"PB-{fk.rng.randint(10000, 99999)}; will retry",
        logger="partner_bridge.client",
    )  # fmt: skip
    b.repeat(
        f, 10, 70, 6, "WARN",
        lambda fk, i: f"{120 * (i + 1)} partner purchases waiting for points credit",
        logger="partner_bridge.queue",
    )  # fmt: skip


# --- INC-90015: slow checkout with several weak signals (ambiguous) -------------------


def _ambiguous_latency(b: LogBuilder) -> None:
    f = "checkout-web.log"
    b.repeat(
        f, -10, 40, 8, "WARN",
        lambda fk, i: f"GC pause (G1 Evacuation Pause) {fk.rng.randint(450, 900)}ms",
        logger="GcMonitor",
    )  # fmt: skip
    b.repeat(
        f, 0, 40, 10, "WARN",
        lambda fk, i: f"Call to pricing-service took {fk.rng.randint(2100, 3400)}ms "
        "(timeout 5000ms)",
        logger="PricingClient",
    )  # fmt: skip
    b.repeat(
        f, 0, 40, 5, "WARN",
        "Session cache read failed: Connection reset by peer; falling back to database",
        logger="SessionCache",
    )  # fmt: skip
    b.repeat(
        f, 0, 40, 12, "WARN",
        lambda fk, i: f"Slow request /api/v1/checkout took {fk.rng.randint(4200, 7900)}ms",
        logger="RequestLogger",
    )  # fmt: skip


# --- INC-90016: only the edge proxy's logs are available (insufficient) ---------------


def _missing_upstream_logs(b: LogBuilder) -> None:
    f = "edge-proxy.log"
    b.repeat(
        f, 0, 45, 40, "ERROR",
        lambda fk, i: "upstream order-api prematurely closed connection while reading "
        f"response header (request /api/v1/orders/{fk.rng.randint(100000, 999999)}), "
        "returned 502",
        logger="UpstreamProxy",
    )  # fmt: skip
    b.repeat(
        f, 5, 45, 6, "WARN",
        "Upstream order-api marked unhealthy for 10s (3 failed requests)",
        logger="HealthTracker",
    )  # fmt: skip


NEW = (
    Scenario(
        "INC-90012",
        "max.poll.records was raised from 100 to 2000, so a batch takes longer than "
        "max.poll.interval.ms; consumers keep leaving the group, it rebalances in a loop "
        "and the orders.created backlog grows.",
        "max.poll.interval.ms",
        (
            LogFile("fulfilment-consumer.jsonl", "jsonl", "fulfilment-consumer",
                    ("ful-wrk-01", "ful-wrk-02"), "worker", logger="c.a.fulfilment",
                    thread="consumer-{n}", topic="orders.created"),
            LogFile("broker-01-syslog.log", "syslog", "event-broker", ("broker-01",), "infra"),
        ),
        _queue_backlog,
    ),
    Scenario(
        "INC-90013",
        "The supplier's price feed changed effective_date from yyyy-MM-dd to dd/MM/yyyy "
        "(format version 3), so the import rejected every row.",
        "cannot parse effective_date",
        (
            LogFile("price-import.log", "text", "price-import", ("price-batch-01",), "worker",
                    logger="c.a.pricing", thread="import-{n}", topic="prices"),
        ),
        _date_format_change,
    ),
    Scenario(
        "INC-90014",
        "The partner API's 90-day OAuth refresh token expired, so token refresh fails "
        "(invalid_grant) and every points call gets 401 Unauthorized.",
        "invalid_grant",
        (
            LogFile("partner-bridge.jsonl", "jsonl", "partner-bridge", ("ptn-bridge-01",),
                    "worker", logger="partner_bridge", thread="MainThread",
                    topic="partner.purchases"),
        ),
        _refresh_token_expiry,
    ),
    Scenario(
        "INC-90015",
        "Not determinable from these logs: GC pauses, slow pricing-service calls and "
        "session-cache resets all appear, and none clearly explains the slowdown.",
        "GC pause",
        (
            LogFile("checkout-web.log", "text", "checkout-web", ("chk-web-01", "chk-web-02"),
                    "web", logger="c.a.checkout", paths=("/api/v1/checkout", "/health")),
        ),
        _ambiguous_latency,
    ),
    Scenario(
        "INC-90016",
        "Not determinable from these logs: the edge proxy only shows that order-api closed "
        "connections (502); order-api's own logs are needed to find out why.",
        "prematurely closed connection",
        (
            LogFile("edge-proxy.log", "text", "edge-proxy", ("edge-01", "edge-02"), "web",
                    logger="c.a.edge", paths=("/api/v1/orders", "/health")),
        ),
        _missing_upstream_logs,
    ),
)  # fmt: skip

EVAL_SCENARIOS: dict[str, Scenario] = {
    **{code: replace(SCENARIOS[sample], code=code) for code, sample in REUSED.items()},
    **{scenario.code: scenario for scenario in NEW},
}
