"""The mock provider: answers instantly, offline, with a valid RCA report.

It's the default (LLM_PROVIDER=mock), so the app, the tests, CI and the
evaluation runner work without any key or network. It doesn't analyse
anything: it cites the first evidence IDs it finds in the prompt and says
plainly that it is a mock. Tests can pass their own `responder` to script
any answer, including broken ones.
"""

import json
from collections.abc import Callable

from app.ai.providers.base import LLMResponse, StructuredRequest
from app.evidence.ids import find_evidence_ids

MOCK_MODEL = "mock-rca-1"


def mock_rca_answer(request: StructuredRequest) -> str:
    """A valid RcaReport (as JSON text) citing evidence IDs from the user messages.

    Asked for an evaluation verdict (schema "match_verdict", OPS-35) it answers
    "not the same", so `--judge` runs offline too.
    """
    if request.schema_name == "match_verdict":
        return json.dumps({"same": False, "reason": "Mock judge: no language model was called."})
    prompt = "\n".join(m.content for m in request.messages if m.role == "user")
    ids = find_evidence_ids(prompt)
    report = {
        "summary": (
            f"Mock analysis: no language model was called. The evidence contains "
            f"{len(ids)} evidence IDs. Configure LLM_PROVIDER for a real analysis."
        ),
        "findings": [
            {
                "statement": f"Evidence {evidence_id} is part of the incident's evidence (mock).",
                "evidence_ids": [evidence_id],
            }
            for evidence_id in ids[:3]
        ],
        "suspected_causes": (
            [
                {
                    "title": "Mock suspected cause",
                    "explanation": "Placeholder from the mock provider. Not an analysis.",
                    "confidence": "low",
                    "evidence_ids": ids[:2],
                }
            ]
            if ids
            else []
        ),
        "missing_evidence": [
            {
                "description": "A real analysis by a language model.",
                "how_to_get": "Set LLM_PROVIDER, LLM_BASE_URL and LLM_MODEL in .env.",
            }
        ],
        "recommended_checks": [
            {"action": "Review the error groups and the timeline by hand.", "evidence_ids": ids[:1]}
        ],
    }
    return json.dumps(report)


class MockProvider:
    def __init__(self, responder: Callable[[StructuredRequest], str] = mock_rca_answer) -> None:
        self._responder = responder
        self.requests: list[StructuredRequest] = []  # what was asked, for tests

    @property
    def name(self) -> str:
        return "mock"

    @property
    def model(self) -> str:
        return MOCK_MODEL

    def generate_structured(self, request: StructuredRequest) -> LLMResponse:
        self.requests.append(request)
        text = self._responder(request)
        prompt_chars = sum(len(m.content) for m in request.messages)
        # About 4 characters per token, like real tokenizers on English text.
        return LLMResponse(
            text=text,
            model=MOCK_MODEL,
            input_tokens=prompt_chars // 4,
            output_tokens=len(text) // 4,
        )
