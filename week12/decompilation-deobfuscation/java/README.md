# Java Demo Application

A deliberately small console application used in the compilation → obfuscation → decompilation laboratory. It has three classes in the default package and uses only the Java standard library.

## Files

- `Person.java` — stores a person's name and age, exposes them through getters.
- `GreetingService.java` — builds a greeting string from a `Person`.
- `Main.java` — entry point: creates a `Person` and a `GreetingService`, then prints the greeting.
- `build.xml` — Ant build: compile → jar → obfuscate with yGuard → run.
- `YGUARD.md` — full yGuard procedure: setup, configuration, mapping, decompilation, experiments, troubleshooting.

All class, method, and field names are intentionally descriptive so that the effects of obfuscation are easy to see.

## Requirements

- A modern JDK (tested with JDK 21).
- The application is compiled with `--release 8`, so it produces Java 8 bytecode and runs on any Java 8+ runtime.

## Compile and run (Windows PowerShell)

Run these commands from this `java` directory:

```powershell
New-Item -ItemType Directory -Force out | Out-Null
javac --release 8 -g -d out *.java
jar --create --file demo.jar --main-class Main -C out .
java -jar demo.jar
```

Expected output:

```text
Hello, Alice! You are 30 years old.
```

`-g` keeps debug information (line numbers and local variable names), which makes the decompiled code easier to read. The modern-JDK warning about source/target value 8 being obsolete is expected and harmless.

## Obfuscate with yGuard

yGuard is an Ant task, so the whole pipeline is in `build.xml`. With Apache Ant and yGuard installed (see `YGUARD.md`):

```powershell
& "C:\Tools\Ant\bin\ant.bat" clean obfuscate
java -jar .\obfuscated\demo.jar
```

The obfuscated jar is written to `obfuscated\demo.jar`; the rename map to `obfuscated\yguard-mapping.xml`. See `YGUARD.md` for the step-by-step procedure.

## Notes for the laboratory

- The resulting `demo.jar` is ready for ProGuard or yGuard. `Main` and its `public static void main(String[])` method must be kept as the entry point (`mainclass="Main"` in yGuard); the other classes, methods, and fields can be renamed.
- The code uses no reflection, annotations, serialization, or dynamically loaded classes, so obfuscation does not change behavior.

## Clean up

```powershell
Remove-Item -Recurse -Force out, demo.jar
```
