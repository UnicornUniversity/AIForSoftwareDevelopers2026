# .NET Demo Application

A deliberately small console application used in the compilation → obfuscation → decompilation laboratory. It has the same behavior as the Java application in `../java`.

## Files

- `Person.cs` — stores a person's name and age, exposed through public properties.
- `GreetingService.cs` — builds a greeting string from a `Person`.
- `Program.cs` — explicit `Main` entry point: creates a `Person` and a `GreetingService`, then prints the greeting.
- `DotNetDemo.csproj` — targets .NET 10 with no external packages.
- `Obfuscar.xml` — Obfuscar 3.0.2 configuration used to rename the compiled assembly.
- `OBFUSCATION.md` — full step-by-step procedure: build, obfuscate, compare in ILSpy, experiments, troubleshooting.

All class, property, and method names are intentionally descriptive so that the effects of obfuscation are easy to see. The code uses no reflection, serialization, or dynamic loading.

## Requirements

- .NET 10 SDK.
- Obfuscar.GlobalTool 3.0.2 (current stable release).
- ILSpy for the decompilation step.

## Build

Run these commands from this `dotnet` directory:

```powershell
dotnet build -c Release
```

The compiled assembly is `bin\Release\net10.0\DotNetDemo.dll`.

## Obfuscate

Install or update the global tool once, then run it with the configuration:

```powershell
dotnet tool install --global Obfuscar.GlobalTool --version 3.0.2
# if already installed:
dotnet tool update --global Obfuscar.GlobalTool --version 3.0.2

obfuscar.console Obfuscar.xml
```

Pass the file name **without** a `.\` prefix: Obfuscar 3 rejects a relative project path with `Project file directory must be an absolute path: '.'`.

Obfuscar 3 also removed `$(Variable)` substitution and requires **absolute paths** in `Obfuscar.xml`. The file is configured for this checkout; if the folder moves, rewrite the path prefix as described in [OBFUSCATION.md](OBFUSCATION.md#3-understand-obfuscarxml).

The obfuscated assembly is written to `obfuscated\DotNetDemo.dll`. The name mapping is written to `obfuscated\Mapping.txt`.

## Run

Run the original assembly:

```powershell
dotnet .\bin\Release\net10.0\DotNetDemo.dll
```

Obfuscar writes only the assembly, so copy the runtime configuration files next to it before running the obfuscated version:

```powershell
Copy-Item .\bin\Release\net10.0\*.json .\obfuscated\
dotnet .\obfuscated\DotNetDemo.dll
```

Both commands print:

```text
Hello, Alice! You are 30 years old.
```

## What the obfuscation does

- Renames `Person` and `GreetingService`, including their public members, to short meaningless names in a new namespace (`A.a`, `A.A`).
- Preserves `DotNetDemo.Program` and its `Main` method, so the application entry point stays readable (see `SkipType` in `Obfuscar.xml`).
- Disables string hiding and IL optimization so the laboratory focuses on renaming rather than string encryption or inlining.
- `Mapping.txt` records every original name and its obfuscated replacement, which is what makes deobfuscation possible.

Open the original and obfuscated DLLs side by side in ILSpy to compare the decompiled source. See [OBFUSCATION.md](OBFUSCATION.md) for the exact procedure and the expected decompiled output.
