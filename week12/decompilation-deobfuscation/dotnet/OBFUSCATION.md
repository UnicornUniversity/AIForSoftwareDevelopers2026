# Obfuscating the .NET Demo with Obfuscar

This document is the step-by-step procedure for the .NET half of the decompilation laboratory: build the demo, obfuscate it with Obfuscar, run the obfuscated build, and compare both assemblies in ILSpy.

The Java half uses yGuard — see `../java/README.md`.

## What you will observe

| Stage | `Person` | `GreetingService` | `Program.Main` |
| --- | --- | --- | --- |
| Source / decompiled original | `Person` | `GreetingService` | `Main` |
| After obfuscation | `A.a` | `A.A` | `Main` (kept on purpose) |

The obfuscated program prints exactly the same output. Only the metadata names change — behavior is preserved.

## 1. Prerequisites

| Tool | Version | Verify with |
| --- | --- | --- |
| .NET SDK | 10.0 | `dotnet --version` |
| Obfuscar global tool | 3.0.2 | `dotnet tool list --global` |
| ILSpy | any recent | open `C:\Tools\ILSpy\ILSpy.exe` |

Install or update Obfuscar:

```powershell
dotnet tool install --global Obfuscar.GlobalTool --version 3.0.2
# if already installed:
dotnet tool update --global Obfuscar.GlobalTool --version 3.0.2
```

The command exposed by the package is `obfuscar.console`.

> **Obfuscar 3 vs 2.x.** Version 3 removed `$(Variable)` substitution from configuration files and now **requires absolute paths** for `InPath`, `OutPath`, `LogFile` and `Module file`. A 2.x-style config that uses `$(InPath)` fails with `Variable substitution via $(...) is not supported in configuration`. Absolute paths are explained in [step 3](#3-understand-obfuscarxml).

## 2. Build the original assembly

Run from this `dotnet` directory:

```powershell
dotnet build -c Release
```

Output: `bin\Release\net10.0\DotNetDemo.dll`.

Confirm the baseline behavior before obfuscating:

```powershell
dotnet .\bin\Release\net10.0\DotNetDemo.dll
```

```text
Hello, Alice! You are 30 years old.
```

## 3. Understand `Obfuscar.xml`

The whole configuration is a handful of `<Var>` settings plus one `<Module>`:

```xml
<?xml version="1.0" encoding="utf-8"?>
<Obfuscator>
  <Var name="InPath" value="C:\Leonov\AIForSoftwareDevelopers2026\week12\decompilation-deobfuscation\dotnet\bin\Release\net10.0" />
  <Var name="OutPath" value="C:\Leonov\AIForSoftwareDevelopers2026\week12\decompilation-deobfuscation\dotnet\obfuscated" />

  <Var name="KeepPublicApi" value="false" />
  <Var name="HidePrivateApi" value="true" />
  <Var name="RenameProperties" value="true" />
  <Var name="RenameEvents" value="true" />
  <Var name="RenameFields" value="true" />

  <Var name="HideStrings" value="false" />
  <Var name="OptimizeMethods" value="false" />
  <Var name="SuppressIldasm" value="false" />
  <Var name="XmlMapping" value="false" />

  <Module file="C:\Leonov\AIForSoftwareDevelopers2026\week12\decompilation-deobfuscation\dotnet\bin\Release\net10.0\DotNetDemo.dll">
    <SkipType name="DotNetDemo.Program" skipMethods="true" />
  </Module>
</Obfuscator>
```

| Setting | Value here | Effect |
| --- | --- | --- |
| `InPath` | absolute `...\dotnet\bin\Release\net10.0` | Folder holding the assembly to obfuscate. |
| `OutPath` | absolute `...\dotnet\obfuscated` | Folder for the obfuscated assembly and `Mapping.txt`. Created automatically. |
| `KeepPublicApi` | `false` | Public types and members are renamed too. This is what makes the demo interesting. |
| `HidePrivateApi` | `true` | Private members (compiler-generated backing fields) are renamed. |
| `RenameProperties`, `RenameEvents`, `RenameFields` | `true` | All member kinds take part in renaming. |
| `HideStrings` | `false` | String literals stay readable, so the lesson focuses on renaming. |
| `OptimizeMethods` | `false` | No IL rewriting/inlining, so decompiled code stays close to the source. |
| `SuppressIldasm` | `false` | Does not add the `[module: SuppressIldasm]` attribute that hides the assembly from `ildasm`. |
| `XmlMapping` | `false` | Mapping is written as plain text (`Mapping.txt`) rather than XML. |
| `SkipType` | `DotNetDemo.Program` + `skipMethods="true"` | Keeps the entry-point type **and** its `Main` method unchanged. |

**Why `SkipType`?** The CLR entry point is a metadata token, so an obfuscated `Main` still runs — but you lose the readable starting point in ILSpy. Remove the `SkipType` line (see [experiments](#9-experiments)) and `Program` becomes `B`, `Main` becomes `A`, and the decompiled code no longer tells you where execution begins.

**Paths must be absolute.** Obfuscar 3 rejects `$(InPath)` and relative paths. The four paths in `Obfuscar.xml` are absolute and point at this repository:

```text
C:\Leonov\AIForSoftwareDevelopers2026\week12\decompilation-deobfuscation\dotnet
```

If you copy the lab to another folder, rewrite that prefix once:

```powershell
$old = 'C:\Leonov\AIForSoftwareDevelopers2026\week12\decompilation-deobfuscation\dotnet'
(Get-Content .\Obfuscar.xml -Raw) -replace [regex]::Escape($old), $PWD.Path |
    Set-Content .\Obfuscar.xml -Encoding utf8
```

## 4. Obfuscate

```powershell
obfuscar.console Obfuscar.xml
```

Pass the file name **without** a `.\` prefix. Obfuscar 3 resolves the project path itself and rejects a relative one with `Project file directory must be an absolute path: '.'`.

Expected output:

```text
info: Loading project Obfuscar.xml...
info: Processing assembly: DotNetDemo, Version=1.0.0.0, Culture=neutral, PublicKeyToken=null
info: Loading assemblies...
info: Project loaded successfully
info: Hiding strings...
info: Renaming:  fields...
info: Parameters...
info: Properties...
info: Events...
info: Methods...
info: Types...
info: Saving assemblies...
info: Completed in 0.27 seconds
```

The `obfuscated` folder now contains:

| File | Purpose |
| --- | --- |
| `DotNetDemo.dll` | The obfuscated assembly. |
| `Mapping.txt` | Original name → new name for every renamed member. |

## 5. Read the mapping

```powershell
Get-Content .\obfuscated\Mapping.txt
```

Excerpt:

```text
Renamed Types:

[DotNetDemo]DotNetDemo.Person -> [DotNetDemo]A.a
{
	[DotNetDemo]DotNetDemo.Person::get_Name[]( ) -> A
	[DotNetDemo]DotNetDemo.Person::get_Age[]( ) -> a

	System.String [DotNetDemo]System.String DotNetDemo.Person::<Name>k__BackingField -> A
	System.Int32 [DotNetDemo]System.Int32 DotNetDemo.Person::<Age>k__BackingField -> A
}

[DotNetDemo]DotNetDemo.GreetingService -> [DotNetDemo]A.A
{
	[DotNetDemo]DotNetDemo.GreetingService::CreateGreeting[DotNetDemo.Person]( DotNetDemo.Person ) -> A
}

Skipped Types:

[DotNetDemo]DotNetDemo.Program skipped:  type rule in configuration
{
	[DotNetDemo]DotNetDemo.Program::Main[System.String[]]( System.String[] ) skipped:  type rule in configuration
}
```

Read three things from it:

1. `Person` and `GreetingService` moved into a new, meaningless namespace `A`.
2. Methods were renamed to single letters — `CreateGreeting` is now `A`.
3. `Program` and `Main` were skipped because of the `SkipType` rule.

`Mapping.txt` is the deobfuscation key: anyone holding this file can map every renamed type, method, and field back to its original name. Ship it only when a stack trace must be symbolized — never next to the product.

## 6. Run the obfuscated assembly

Obfuscar writes only the assembly, so copy the runtime configuration next to it:

```powershell
Copy-Item .\bin\Release\net10.0\*.json .\obfuscated\
dotnet .\obfuscated\DotNetDemo.dll
```

```text
Hello, Alice! You are 30 years old.
```

Same output — obfuscation did not change behavior.

## 7. Decompile both assemblies in ILSpy

Open `C:\Tools\ILSpy\ILSpy.exe`, then **File → Open** and pick:

1. `bin\Release\net10.0\DotNetDemo.dll` — the original.
2. `obfuscated\DotNetDemo.dll` — the obfuscated build.

Keep two ILSpy windows (or two tabs) side by side and compare the tree: the original shows `Person`, `GreetingService`, `Program`; the obfuscated one shows `A`, `a`, `Program`.

Original:

```csharp
public class Person
{
	public string Name { get; }
	public int Age { get; }

	public Person(string name, int age) { Name = name; Age = age; }
}

public class GreetingService
{
	public string CreateGreeting(Person person)
	{
		return "Hello, " + person.Name + "! You are " + person.Age + " years old.";
	}
}
```

Obfuscated (ILSpy 11 decompiler output, verified):

```csharp
namespace A
{
	public class A
	{
		public string A(a P_0)
		{
			return "Hello, " + P_0.A() + "! You are " + P_0.a() + " years old.";
		}
	}

	public class a
	{
		[CompilerGenerated]
		private readonly string m_A;

		[CompilerGenerated]
		private readonly int m_A;

		[SpecialName]
		[CompilerGenerated]
		public string A() { return this.m_A; }

		[SpecialName]
		[CompilerGenerated]
		public int a() { return this.m_A; }

		public a(string P_0, int P_1)
		{
			this.m_A = P_0;
			this.m_A = P_1;
		}
	}
}

namespace DotNetDemo
{
	public class Program
	{
		public static void Main(string[] args)
		{
			a a2 = new a("Alice", 30);
			Console.WriteLine(new global::A.A().A(a2));
		}
	}
}
```

Observations worth discussing in class:

- `GreetingService.CreateGreeting(Person)` became `A.A(a)`; the call in `Main` shows how the reference is rewritten.
- `Person.Name` and `Person.Age` **no longer exist as properties** — only as getter methods `A()` and `a()`. Obfuscar renamed the accessors and dropped the property metadata, so ILSpy can no longer reconstruct `{ get; }` syntax. Some information is destroyed rather than renamed.
- Parameter names were rewritten too (`person` → `P_0`), because parameters are part of the renaming scope.
- `Program.Main` is untouched — that is the `SkipType` rule at work.
- String literals are still plain text, because `HideStrings` is `false`.

## 8. Deobfuscate with the mapping

There is no one-click "restore" in ILSpy, but the mapping is complete enough to reverse the work by hand:

1. Open `Mapping.txt` next to the ILSpy tree (or copy the decompiled code into an editor).
2. Substitute names one by one using the mapping — `A.A` → `GreetingService`, method `A` in it → `CreateGreeting`, `A.a` → `Person`, `A()`/`a()` → `get_Name()`/`get_Age()` — and watch the code become readable again.
3. Use `Main` as the entry point: `new global::A.A().A(a2)` maps to `new GreetingService().CreateGreeting(person)`.
4. Note that renamed private fields and generated accessors are the hardest to map back — a real attacker without `Mapping.txt` has to infer semantics from behavior.

This is the core lesson: renaming raises the cost of reverse engineering, but a leaked mapping file removes most of that protection.

## 9. Experiments

Each experiment is a one-line change in `Obfuscar.xml`. Re-run `obfuscar.console Obfuscar.xml` after each change and compare the mapping and the ILSpy output.

| Change | What you should see |
| --- | --- |
| Remove `<SkipType ... />` | `Program` → `B`, `Main` → `A`. The app **still runs** (the entry point is a token), but ILSpy no longer shows where execution starts. |
| `KeepPublicApi` → `true` | `Person`, `GreetingService`, `CreateGreeting` keep their names; only compiler-generated private backing fields are renamed. Compare the "skipped: KeepPublicApi option in configuration" lines. |
| `HideStrings` → `true` | String literals are replaced by calls into a helper class with a GUID name (e.g. `FC6DCE94-...`). ILSpy shows `return FC6DCE94....A() + P_0.A() + ...`. The output stays identical. |
| `OptimizeMethods` → `true` | IL optimization is enabled; methods may be inlined and rewritten, so the decompiled code can drift further from the source (on a demo this small the difference may be subtle). |
| `SuppressIldasm` → `true` | The assembly gets a `[module: SuppressIldasm]` attribute (visible in ILSpy at module level). |
| `XmlMapping` → `true` | The mapping is written as `Mapping.xml` instead of `Mapping.txt`. |

## 10. Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| `Variable substitution via $(...) is not supported in configuration` | 2.x-style config (`$(InPath)`) used with Obfuscar 3. | Replace every `$(...)` with an absolute path. |
| `Module file attribute must be an absolute path` | Relative `file` in `<Module>`. | Use the full path to the DLL. |
| `InPath must be an absolute path` / `OutPath must be an absolute path` | Relative folder names in `<Var>`. | Use full paths; re-run the rewrite snippet from [step 3](#3-understand-obfuscarxml). |
| `Unable to read specified project file` | Wrong file name or working directory. | Run from the `dotnet` directory: `obfuscar.console Obfuscar.xml`. |
| `Project file directory must be an absolute path: '.'` | The project file was passed with a `.\` prefix. | Drop the prefix: `obfuscar.console Obfuscar.xml`, or pass the full path. |
| `A fatal error was encountered. The library 'hostpolicy.dll' required to execute the application was not found` | Runtime configuration files were not copied next to the obfuscated DLL. | `Copy-Item .\bin\Release\net10.0\*.json .\obfuscated\`. |
| Obfuscation succeeds but the app crashes at startup | A member was renamed that is looked up by name (reflection, serialization, XAML). | Add `<SkipType>` / `<SkipMethod>` rules for those members. This demo has no reflection, so it does not happen — that is precisely why it is a good lab subject. |
| `Mapping.txt` missing | `LogFile` was set. In Obfuscar 3 it redirects the mapping file to that path. | Remove `LogFile`, or look at the configured path. |

## 11. Cleanup

```powershell
Remove-Item -Recurse -Force .\obfuscated
```

The `bin` and `obj` folders can be removed with `dotnet clean` or `Remove-Item -Recurse -Force .\bin, .\obj`.

## References

- Obfuscar documentation — https://docs.obfuscar.com/
- Obfuscar source (configuration parsing, renaming rules) — https://github.com/obfuscar/obfuscar
- ILSpy — https://github.com/icsharpcode/ilspy
