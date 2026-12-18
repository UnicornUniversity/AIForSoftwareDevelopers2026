# 2. Imports and strings

Apply the general rules in `00_Analysis_Rules.md`.

Investigate imported APIs and embedded strings in the currently loaded program.

Tasks:
1. Enumerate imported DLLs and imported functions. Group them by likely purpose (process startup/runtime, file I/O, console I/O, memory, string handling, error handling), but label groupings as interpretations.
2. Extract a useful sample of printable strings. Search for usage/help text, option names, error messages, and file-related messages.
3. For selected strings, find cross-references and identify functions that reference them.
4. Explain what can and cannot be inferred from these artifacts alone.

Include addresses and exact symbol/string evidence. Do not assume every string is reachable or used. Do not change labels or comments.
