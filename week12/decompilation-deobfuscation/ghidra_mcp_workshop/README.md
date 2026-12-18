# Workshop: Ghidra + GhidraMCP + AI

Materials for an educational demonstration of reverse engineering the standard Windows utility `findstr.exe`.

## Contents

- `instructions/02_Installing_Ghidra_and_MCP.md` — Windows setup, installing Ghidra and MCP.
- `instructions/03_Importing_findstr_and_Analysis.md` — loading the PE file, Auto Analyze and manual exploration.
- `instructions/04_Connecting_AI_Client.md` — connecting the stdio MCP bridge and verifying it.
- `prompts/` — individual prompts to run in order.
- `scripts/Check_Environment.ps1` — checks Java, Python, uv, Ghidra and locates `findstr.exe`.
- `scripts/Copy_findstr.ps1` — copies the system `findstr.exe` into the samples folder.

## Important note about versions

The instructions were prepared for the **Ghidra 12.2 + GhidraMCP 7.1.0 + JDK 25 x64** combination, based on the published GhidraMCP 7.1.0 release. Before the lesson, check the current requirements in the official releases: the versions of the GhidraMCP extension and Ghidra must be compatible.

GhidraMCP ships two separate components: a ZIP extension for Ghidra and a Python wheel with the MCP bridge. Do not confuse them, and do not install the wheel as a Ghidra extension.

## Quick start

1. Extract the archive, for example to `C:\ReverseEngineering\Workshop`.
2. Install JDK 25 x64, Python 3 and `uv`.
3. Download the official Ghidra 12.2 archive and extract it, for example to `C:\ReverseEngineering\ghidra_12.2_PUBLIC`.
4. Download both artifacts from the GhidraMCP 7.1.0 release: `GhidraMCP-7.1.0.zip` and `ghidra_mcp_bridge-7.1.0-py3-none-any.whl`.
5. Install the ZIP through Ghidra: **File → Install Extensions → +**; restart Ghidra and enable the plugin in **File → Configure → Configure All Plugins**.
6. Install the wheel with the command from the instructions and start the bridge.
7. In Ghidra, open CodeBrowser with `findstr.exe`, run Auto Analyze and start the MCP server.
8. Connect the MCP bridge to the AI client over stdio; use the prompts from the `prompts` folder.

Start with `instructions/02_Installing_Ghidra_and_MCP.md`, then follow the file numbering.
