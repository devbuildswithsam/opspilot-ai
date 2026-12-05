// External MCP servers OpsPilot may call (OPS-70). Mirrors backend/app/schemas/mcp.py.

export type McpAccess = 'read' | 'write' | 'not_allowed'

export interface McpTool {
  name: string
  /** The server's own words: untrusted text, shown as plain text only. */
  description: string
  read_only_hint: boolean | null
  access: McpAccess
  warning: string | null
  /** False: listed in MCP_SERVERS, but the server doesn't offer it. */
  offered: boolean
}

/** One call OpsPilot made (or refused) to an external tool (OPS-70). Evidence EV-TOOL-<id>. */
export interface McpToolCall {
  id: number
  evidence_id: string
  created_at: string
  server: string
  tool: string
  access: string
  arguments: Record<string, unknown>
  status: 'succeeded' | 'failed' | 'refused'
  error: string | null
  /** The tool's answer, redacted and shortened. Untrusted text: plain text only. */
  result: string | null
  truncated: boolean
  duration_ms: number
  actor: string
  investigation_id: number | null
  action_id: number | null
}

/** OPS-71: which tool results went into the evidence pack. */
export interface ToolEvidence {
  budget_chars: number
  used_chars: number
  in_pack: string[]
  left_out: string[]
}

export interface McpServer {
  name: string
  transport: 'http' | 'stdio'
  target: string
  reachable: boolean
  error: string | null
  tools: McpTool[]
}
