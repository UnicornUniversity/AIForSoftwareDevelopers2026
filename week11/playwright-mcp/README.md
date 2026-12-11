# Playwright MCP — Browser Automation Lab

This lab demonstrates how an AI coding agent drives a real browser through Microsoft's Playwright MCP server, registered with Claude Code. The browser window stays visible, so every action can be observed as it happens.

## Files in this folder

| File | Purpose |
| --- | --- |
| `demo-app.md` | The shared test application: <https://demo.playwright.dev/todomvc> |
| `install-playwright-mcp.md` | Task prompt: install, configure, and demonstrate Playwright MCP |
| `README.md` | This file — tested setup, how to run, notes |
| `todomvc-final.png` | Final TodoMVC state captured through Playwright MCP |

## Tested with

| Item | Value |
| --- | --- |
| OS | Windows 11 Pro 10.0.26300 |
| Shell | Windows PowerShell 5.1 |
| AI client | Claude Code **2.1.345** |
| MCP server | `npx @playwright/mcp@latest` → **0.0.87**, scope **local** (private to the project), `√ Connected` |
| Browser | Headed **Google Chrome 158.0.8127.108** (system install `C:\Program Files\Google\Chrome\Application\chrome.exe`); page UA `Chrome/158.0.0.0` |

## Actions performed

1. `browser_navigate` → `https://demo.playwright.dev/todomvc` → title `React • TodoMVC`.
2. `browser_snapshot` → empty list, input `What needs to be done?` (fresh profile; a rerun keeps old todos — see *Before each run*).
3. `browser_type` ×3 (`submit: true`, targeting `input.new-todo`): *Study LangChain*, *Explore Playwright MCP*, *Test ego(lite)*.
4. `browser_click` on the first row's checkbox → completed.
5. `browser_click` with `doubleClick: true` on the second label → `browser_type` in the `Edit` textbox → *Explore browser automation* → Enter.
6. `browser_hover` on the third row → `browser_click` the `Delete` button that appears on hover.
7. `browser_evaluate` → final DOM state; `browser_take_screenshot` → `todomvc-final.png`.

### Final state (DOM ground truth)

```json
{ "url": "https://demo.playwright.dev/todomvc/#/", "itemsLeft": "1 item left",
  "items": [ { "text": "Study LangChain", "completed": true },
             { "text": "Explore browser automation", "completed": false } ] }
```

![Final TodoMVC state captured through Playwright MCP](todomvc-final.png)

### Console

One error only: `GET https://demo.playwright.dev/favicon.ico → 404`. Unrelated.

## How to run

Prerequisites: Node.js **20+**, Google Chrome (Playwright MCP uses the installed Chrome channel by default), Claude Code.

```powershell
# Register once (idempotent; skip if already listed)
claude mcp add playwright npx @playwright/mcp@latest

# Confirm the server is registered and connected
claude mcp list
claude mcp get playwright
```

Then open `install-playwright-mcp.md` and ask the agent to execute it, for example:

```
Execute the task in install-playwright-mcp.md
```

The agent should use only the Playwright MCP browser tools (not `curl`, Selenium, Puppeteer, or another browser integration), verify each step by re-reading the page, and finish with a screenshot.

### Before each run — clean the list

TodoMVC stores its todos in the browser profile, so a second run starts with the previous run's tasks. Reset right after navigation:

```js
// through the browser_evaluate tool
() => { localStorage.clear(); location.reload(); return 'cleared'; }
```

Otherwise the "mark the first task complete" click can *un*-complete an already-completed row and the next step waits for a state that never comes.

## What you should see

- A **real browser window** opens and stays visible for the whole demo.
- Each MCP tool call is one browser action; the chat shows the call and its result.
- The agent decides the next action from an **accessibility snapshot**, not from pixels.
- The final screenshot (`todomvc-final.png`) proves the result independently of the chat log.

## Playwright MCP vs. a browser-resident agent

| Aspect | Playwright MCP | ego-browser (browser-resident agent) |
| --- | --- | --- |
| Visibility | Headed browser window, always visible | Agent spaces are inspected in the browser UI; availability depends on the build |
| Interaction | One MCP tool call per action | One Node.js script per round, many actions |
| Browser state | Playwright's own profile, isolated from the user's Chrome tabs | ego profile and Spaces, can share the user's session |
| Best for | Repeatable demos and testing | Long multi-step work in the user's real browser |

## Troubleshooting

| Symptom | Check |
| --- | --- |
| No browser window appears | `claude mcp list` → server `Connected`; Playwright MCP launches headed by default |
| `npx` fails | Node.js ≥ 20 (`node --version`) |
| Tools missing in the session | Restart Claude Code after `claude mcp add` |
| TodoMVC starts with old tasks | Run the `localStorage.clear()` reset above |
| Screenshot location | Relative paths resolve against the repository root |
