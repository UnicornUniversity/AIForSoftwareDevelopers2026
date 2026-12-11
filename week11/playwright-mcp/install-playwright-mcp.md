# Task: Install, Configure and Demonstrate Playwright MCP on Windows

## Role

Act as a senior Windows automation engineer and AI agent integration specialist.

Your task is to install and configure Microsoft's official Playwright MCP server and demonstrate browser automation through an AI agent.

Environment:
- OS: Windows 11
- Shell: PowerShell
- AI client: detect whether Claude Code or OpenAI Codex is available.
- Browser: Chromium managed by Playwright MCP.
- Test application: https://demo.playwright.dev/todomvc

## CRITICAL EXECUTION RULES

1. Do not modify the system before presenting an implementation plan.
2. First inspect the existing environment.
3. Show me:
    - What is already installed.
    - What needs to be installed.
    - Every command you intend to execute.
    - Every configuration file you intend to modify.
    - Any permissions required.
4. Wait for my explicit approval before making changes.
5. Do not install global npm packages unnecessarily.
6. Do not modify unrelated MCP configurations.
7. Do not overwrite existing configurations.
8. Back up any configuration file before modifying it.
9. Do not enable unrestricted execution or bypass security approvals.
10. If a step requires an interactive installer or user decision, stop and ask me to perform or approve it.

## PHASE 0 — Environment inspection

Inspect:

- Windows version.
- PowerShell version.
- Node.js version.
- npm version.
- npx availability.
- Claude Code availability.
- Codex CLI availability.
- Existing MCP configuration.
- Existing Playwright installations, if any.

Use read-only commands first.

Check Node.js compatibility. Playwright MCP requires Node.js 20 or newer.

Determine which AI client is actually available.

If both are installed, ask which one I want to use.

Do not assume that an MCP server is already configured just because its configuration file exists.

## PHASE 1 — Present implementation plan

Present a concise report with:

1. Environment inventory.
2. Missing dependencies.
3. Proposed installation commands.
4. Proposed MCP configuration.
5. Verification procedure.
6. Potential conflicts with existing tools.

For Claude Code, the official installation command is:

`claude mcp add playwright npx @playwright/mcp@latest`

For other clients, consult their current official MCP configuration instructions.

For Codex, inspect the installed CLI's MCP help and determine the correct registration command or configuration procedure. Do not guess.

Wait for my explicit approval.

## PHASE 2 — Install and configure

After approval:

1. Install missing prerequisites only if necessary.
2. Register the official Playwright MCP server.
3. Preserve all existing MCP servers.
4. Use the official package:

`@playwright/mcp@latest`

5. Do not install unrelated browser automation frameworks.
6. Do not add unnecessary project dependencies.

If browser binaries need to be downloaded, explain this before proceeding.

## PHASE 3 — Verify MCP connection

Verify:

- The MCP server is registered.
- The AI client recognizes the server.
- The Playwright browser tools are available.
- A browser can actually be launched.
- A page can be opened.

Do not treat successful configuration-file editing as proof of successful MCP connectivity.

Report any errors precisely.

## PHASE 4 — Browser automation demonstration

Use the actual Playwright MCP tools.

Open:

https://demo.playwright.dev/todomvc

Perform these actions:

1. Inspect the page using its accessibility snapshot.
2. Add three tasks:
    - Study LangChain
    - Explore Playwright MCP
    - Test ego(lite)
3. Mark "Study LangChain" as completed.
4. Rename "Explore Playwright MCP" to "Explore browser automation".
5. Delete "Test ego(lite)".
6. Inspect the resulting page.
7. Take a screenshot.

Important:
- Use browser tools provided by Playwright MCP.
- Do not substitute direct HTTP requests.
- Do not use Python, Selenium, or another browser automation framework.
- Do not infer that an action succeeded without checking the resulting page.

## PHASE 5 — Final report

Provide:

1. Installed software and versions.
2. MCP server configuration location.
3. MCP connection status.
4. List of Playwright tools used.
5. Sequence of browser actions.
6. Final TodoMVC state.
7. Screenshot location.
8. Any outstanding limitations.

## Expected final TodoMVC state

Exactly two tasks should remain:

- Study LangChain — completed.
- Explore browser automation — active.

The task "Test ego(lite)" must no longer exist.

## Educational objective

Explain briefly:

- What MCP is.
- What role the Playwright MCP server plays.
- How the LLM discovers available browser tools.
- How accessibility snapshots provide structured information about the page.
- How the agent uses observations to decide its next browser action.

The demonstration must use the actual browser and actual MCP tools, not a simulated workflow.