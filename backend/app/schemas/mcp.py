"""API shapes for external MCP servers and tool calls (OPS-70)."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class McpToolStatus(BaseModel):
    name: str
    description: str  # the server's own words: untrusted, for engineers only
    read_only_hint: bool | None
    access: Literal["read", "write", "not_allowed"]
    warning: str | None
    offered: bool  # False: listed in MCP_SERVERS, but the server doesn't have it


class McpServerStatus(BaseModel):
    name: str
    transport: Literal["http", "stdio"]
    target: str
    reachable: bool
    error: str | None
    tools: list[McpToolStatus]


class McpToolCallCreate(BaseModel):
    server: str = Field(min_length=1, max_length=100)
    tool: str = Field(min_length=1, max_length=200)
    arguments: dict[str, Any] = Field(default_factory=dict)


class McpToolCallRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    evidence_id: str
    created_at: datetime
    server: str
    tool: str
    access: str
    arguments: dict[str, Any]
    status: Literal["succeeded", "failed", "refused"]
    error: str | None
    result: str | None  # redacted, shortened
    truncated: bool
    duration_ms: int
    actor: str
    investigation_id: int | None
    action_id: int | None
