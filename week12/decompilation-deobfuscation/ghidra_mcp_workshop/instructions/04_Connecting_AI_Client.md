# Connecting GhidraMCP to the AI client

## Architecture

The AI client launches a local MCP bridge over **stdio**. The bridge talks to the Ghidra extension running in CodeBrowser, which exposes a local HTTP endpoint (by default `127.0.0.1:8089`).

Flow:

`AI client ⇄ stdio ⇄ bridge-mcp-ghidra ⇄ HTTP localhost:8089 ⇄ GhidraMCP plugin ⇄ Ghidra CodeBrowser`

First start Ghidra, open the file to analyze and start the GhidraMCP server. Then configure the AI client.

## Starting the bridge

Verify that the command is available:

```powershell
Get-Command bridge-mcp-ghidra
```

Manual start for diagnostics:

```powershell
bridge-mcp-ghidra
```

Stop a manual process with `Ctrl+C`. For continuous operation, the MCP client launches the bridge itself as a child process and exchanges messages with it over stdin/stdout.

## Claude Desktop configuration example

Add an MCP server to the Claude Desktop configuration file. Example JSON (confirm the executable path with `Get-Command bridge-mcp-ghidra`):

```json
{
  "mcpServers": {
    "ghidra": {
      "command": "bridge-mcp-ghidra",
      "args": []
    }
  }
}
```

If Claude Desktop cannot find the command in PATH, specify the full path to `bridge-mcp-ghidra.exe` in `command`. Do not insert comments into the JSON.

## Codex CLI example

If you use the Codex CLI, add a local stdio server with the command:

```powershell
codex mcp add ghidra -- bridge-mcp-ghidra
codex mcp list
```

Check the syntax for your installed Codex CLI version in its current documentation. If you use a different AI client, find the MCP servers / stdio transport section in its documentation and set the command to `bridge-mcp-ghidra` with no arguments.

## Verification with the AI client

After restarting/refreshing the client, ask it:

> List the Ghidra MCP tools available to you. Then use the connection and program metadata tools to confirm which binary is currently open in Ghidra. Do not modify the Ghidra project.

Success means the client sees the set of Ghidra MCP tools, retrieves metadata for the current program and does not report a transport error.

## Important note

GhidraMCP has a wide range of operations, including changing names, types and comments, and running scripts. For the first demonstration, use read-only analysis only. Do not let the agent rename functions, change types, create/delete objects or run scripts until you have explicitly asked for it.
