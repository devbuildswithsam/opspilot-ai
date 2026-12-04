"""Versioned prompt templates (OPS-28).

Each prompt is a module named after its version (`rca_v1`). A new version is a
new module, never an edit of an old one, so every stored report can say
exactly which prompt produced it.
"""

from app.ai.prompts import kb_answer_v1, rca_v1

CURRENT_RCA_PROMPT = rca_v1
CURRENT_KB_PROMPT = kb_answer_v1  # knowledge base questions (OPS-40)

__all__ = ["CURRENT_KB_PROMPT", "CURRENT_RCA_PROMPT", "kb_answer_v1", "rca_v1"]
