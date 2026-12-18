# 1. Initial survey of the program

Apply the general rules in `00_Analysis_Rules.md`.

Inspect the program currently open in Ghidra. Use the appropriate MCP tools to retrieve:

1. Program name, file format, architecture, endianness, image/base address if available.
2. Entry points.
3. Total discovered function count.
4. Imported libraries and a representative list of imported symbols.
5. Exported symbols, if any.
6. Memory segments/sections.

Return a concise structural overview. For every important statement, include the evidence source and address where applicable. Do not infer the purpose of the whole application from its filename alone. Do not modify the project.
