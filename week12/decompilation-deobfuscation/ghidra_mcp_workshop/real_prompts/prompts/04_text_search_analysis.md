# Prompt 04 — Text-search implementation analysis

Investigate how the loaded `findstr.exe` appears to search for text patterns.

1. Identify functions related to pattern matching or text searching.
2. Find references to relevant string-processing functions and constants.
3. Decompile the most relevant functions.
4. Explain how the program appears to decide whether an input line matches a search pattern.
5. Determine whether the implementation appears to call standard library or Windows functions, or uses its own matching logic.
6. If multiple search modes are present, identify them only when supported by evidence.

Show the relevant pseudocode and explain it step by step.

Distinguish confirmed findings from hypotheses. If Ghidra's analysis is insufficient to establish the algorithm, say what additional evidence would be needed.

Do not modify the program.
