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

export interface McpServer {
  name: string
  transport: 'http' | 'stdio'
  target: string
  reachable: boolean
  error: string | null
  tools: McpTool[]
}
