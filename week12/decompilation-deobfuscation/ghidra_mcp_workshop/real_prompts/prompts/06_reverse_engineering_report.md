# Prompt 06 — Produce a reverse-engineering report

Prepare a concise, evidence-based reverse-engineering report for the currently loaded `findstr.exe`.

Include:

1. File and architecture overview.
2. Entry point and high-level execution flow.
3. Important functions, with names and addresses.
4. Command-line processing.
5. Text-search and matching logic, to the extent established by evidence.
6. Relevant imports, strings, and external dependencies.
7. A Mermaid diagram of the inferred functional architecture.
8. Limitations, uncertainties, and questions that remain unanswered.

Use Ghidra MCP to retrieve evidence. For each significant conclusion, identify the function/address and the relevant decompiled pseudocode, references, or imported API.

Clearly separate:
- Confirmed observations
- Reasonable interpretations
- Unverified hypotheses

Do not claim to have recovered the original source code. Decompiled pseudocode is a reconstruction.

Do not modify the program.
