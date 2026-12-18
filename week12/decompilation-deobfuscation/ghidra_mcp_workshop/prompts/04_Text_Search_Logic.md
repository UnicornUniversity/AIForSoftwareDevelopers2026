# 4. Investigating text-search logic

Apply the general rules in `00_Analysis_Rules.md`.

The target utility is documented by Microsoft as a command-line tool that searches for text patterns in files. Investigate whether the loaded binary contains identifiable logic related to pattern matching or line scanning.

Tasks:
1. Identify candidate functions using strings, imports, references, callers/callees, and control flow.
2. Decompile the best candidates.
3. Describe the observable algorithmic steps: input acquisition, line/buffer handling, pattern matching, option-dependent behavior, and output — only where supported by evidence.
4. If feasible, distinguish literal matching from regular-expression handling. Do not assume both paths are implemented in a single function.
5. Compare the binary evidence with the documented command behavior, but do not treat documentation as proof of the internal implementation.

For each conclusion, provide function/address evidence and confidence (high/medium/low). If no reliable candidate can be found, say so rather than guessing. Do not modify the project.
