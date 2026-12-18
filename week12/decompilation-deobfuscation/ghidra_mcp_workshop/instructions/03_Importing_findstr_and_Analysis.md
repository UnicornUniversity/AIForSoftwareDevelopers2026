# Importing findstr.exe and initial analysis

## 1. Locate the system file

In PowerShell:

```powershell
where.exe findstr.exe
Get-Item "$env:WINDIR\System32\findstr.exe" | Select-Object FullName,Length,LastWriteTime
Get-FileHash "$env:WINDIR\System32\findstr.exe" -Algorithm SHA256
```

On 64-bit Windows the expected path is usually `C:\Windows\System32\findstr.exe`. The script `scripts/Copy_findstr.ps1` copies it into the `samples` folder and does not modify the original.

## 2. Create a project and import

1. Start Ghidra.
2. Create a new **Non-Shared Project**.
3. Open the project.
4. Choose **File → Import File**.
5. Select the copy of `findstr.exe` from the training folder.
6. Verify that Ghidra recognized it as a Portable Executable (PE) with the expected architecture.
7. Click OK and open the file in CodeBrowser.

If Ghidra offers to analyze, accept **Auto Analyze** and keep the default settings for the first pass.

## 3. What to look at in the interface

- **Program Trees / Memory Map:** sections and memory regions.
- **Symbol Tree → Functions:** discovered functions.
- **Symbol Tree → Imports:** imported symbols and DLLs.
- **Symbol Tree → Strings:** discovered strings.
- **Listing:** disassembled instructions.
- **Decompiler:** C-like representation of a function.
- **Function Graph:** basic blocks and jumps (if available via the menu/panel).

Pick a few functions and compare their pseudocode with the assembly. Explain that names like `FUN_...` are assigned automatically by Ghidra, not original names from the source code.

## 4. What not to assume in advance

- Do not assume that all application functions will be recognized correctly.
- Do not assume that function or variable names have been preserved.
- Do not assume that the decompiler will recover original comments, classes or the exact source structure.
- Do not treat a single pseudocode fragment as sufficient evidence of a function's purpose.

For each conclusion, gather at least two kinds of evidence when possible: pseudocode + assembly, string + xref, import + calling function, or call graph + call context.
