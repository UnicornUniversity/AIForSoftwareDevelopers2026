# Ghidra MCP — Quick Prompt Pack

A set of six standalone prompts for demonstrating analysis of `findstr.exe` in Ghidra via MCP.

## Running order

1. `01_check_mcp_connection.md` — check the connection and available tools.
2. `02_initial_executable_survey.md` — get an initial map of the executable.
3. `03_command_line_analysis.md` — investigate argument handling.
4. `04_text_search_analysis.md` — investigate text searching.
5. `05_program_architecture_map.md` — build a functional map.
6. `06_reverse_engineering_report.md` — assemble the results into a report.

The prompts assume that `findstr.exe` is already open in Ghidra and the MCP server is running.

## Important

- If an MCP tool or the required data is unavailable, ask the agent to report that explicitly.
- Do not treat decompiler pseudocode as the original source code.
- Verify the agent's conclusions against addresses, references and disassembled instructions in Ghidra.
- The prompts instruct the agent not to modify the program under investigation.
