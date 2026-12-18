# Prompt 05 — Build a functional map of the executable

Build a high-level functional map of the currently loaded `findstr.exe` using Ghidra MCP.

1. Identify important functions and their addresses.
2. Examine cross-references and call relationships.
3. Trace the likely execution flow from the entry point, as far as the available analysis permits.
4. Group functions into logical areas where evidence supports doing so, such as:
   - Initialization
   - Command-line processing
   - File input
   - Text processing
   - Search and matching
   - Output and error handling
5. Produce a Mermaid flowchart of the inferred architecture.

Support every important relationship with Ghidra evidence. Mark uncertain relationships explicitly. Do not invent function names or call edges.

Do not modify the program.
