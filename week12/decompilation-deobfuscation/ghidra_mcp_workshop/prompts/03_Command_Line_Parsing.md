# 3. Finding command-line argument handling

Apply the general rules in `00_Analysis_Rules.md`.

Find candidate functions involved in command-line argument processing for the currently loaded executable.

Approach:
1. Inspect imports and strings for clues related to command-line parsing, usage/help output, and option names.
2. Follow cross-references from relevant strings and imported APIs.
3. Inspect callers/callees and decompile only the strongest candidate functions.
4. Determine whether arguments are processed by application-specific code, a runtime/library helper, or a combination.
5. Explain the evidence and confidence level.

Do not assume that a function with a particular name exists. If the analysis cannot isolate a dedicated parser, explain the limitation and show the closest evidence-backed path. Include function names and addresses. Do not rename anything.
