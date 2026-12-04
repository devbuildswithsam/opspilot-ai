"""Knowledge base search and questions (OPS-40). All logic is in KnowledgeSearchService."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.ai.providers import create_provider
from app.core.config import get_settings
from app.db.session import get_db
from app.schemas.knowledge import AskRequest, AskResponse, SearchRequest, SearchResponse
from app.services.knowledge_search_service import KnowledgeSearchService

router = APIRouter(prefix="/knowledge", tags=["knowledge"])


def get_knowledge_service(db: Annotated[Session, Depends(get_db)]) -> KnowledgeSearchService:
    return KnowledgeSearchService(db, llm_provider=lambda: create_provider(get_settings()))


Service = Annotated[KnowledgeSearchService, Depends(get_knowledge_service)]
ERRORS: dict[int | str, dict[str, str]] = {
    503: {"description": "The embedding provider or the language model can't be reached"},
}


@router.post("/search", responses=ERRORS)
def search(body: SearchRequest, service: Service) -> SearchResponse:
    """The `top_k` chunks closest to the query (cosine similarity), best first, from the
    **active** embedding configuration only. Each result has its `score` and whether it
    is `relevant` enough to answer from (RAG_MIN_SCORE, RAG_MIN_KEYWORD_COVERAGE).
    The query is redacted before it is embedded."""
    return SearchResponse.from_outcome(service.search(body.query, body.top_k))


@router.post("/ask", responses={**ERRORS, 502: {"description": "The model's answer was invalid"}})
def ask(body: AskRequest, service: Service) -> AskResponse:
    """Answer a question from the knowledge base only, citing `EV-DOC-<doc>#c<n>` passages.

    `status`: `answered` (cited), `unsupported` (the model cited none of its passages:
    a warning), `insufficient_evidence` (nothing relevant found: no guessing) or
    `reindexing`. Only the redacted question and passages are sent to the model."""
    return AskResponse.from_outcome(service.ask(body.question, body.top_k))
