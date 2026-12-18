# Obfuscating the Java Demo with yGuard

This document is the step-by-step procedure for obfuscating the Java demo with [yGuard](https://www.yworks.com/products/yguard) — the Ant-based, open-source alternative to ProGuard. It covers the build pipeline, the configuration, the mapping file, decompilation, experiments, and troubleshooting.

For the .NET half of the lab see `../dotnet/OBFUSCATION.md`.

yGuard ships as an **Ant task**, not a standalone command-line tool, so the pipeline (`compile → jar → obfuscate → run`) lives in `build.xml`.

## What you will observe

| Stage | `Person` | `GreetingService` | `Main` |
| --- | --- | --- | --- |
| Source / decompiled original | `Person` | `GreetingService` | `Main` |
| After obfuscation | `A` | `B` | `Main` (kept on purpose) |

Renamed along the way: fields `name` → `B`, `age` → `A`; methods `getName` → `B`, `getAge` → `A`, `createGreeting` → `A`.

The obfuscated jar prints exactly the same output as the original.

## 1. Prerequisites

| Tool | Version | Verify with |
| --- | --- | --- |
| JDK | 21 | `java -version` |
| Apache Ant | 1.10.18 | `& "C:\Tools\Ant\bin\ant.bat" -version` |
| yGuard | 5.0.0 | `Test-Path C:\Tools\yGuard\yguard-5.0.0.jar` |
| JD-GUI | 1.6.6 | open `C:\Tools\JD-GUI\jd-gui.exe` |

Install Ant and yGuard (no administrator rights needed):

```powershell
New-Item -ItemType Directory -Force C:\Tools\Ant, C:\Tools\yGuard | Out-Null

Invoke-WebRequest `
    -Uri "https://repo1.maven.org/maven2/com/yworks/yguard/5.0.0/yguard-5.0.0.jar" `
    -OutFile "C:\Tools\yGuard\yguard-5.0.0.jar"

Invoke-WebRequest `
    -Uri "https://dlcdn.apache.org/ant/binaries/apache-ant-1.10.18-bin.zip" `
    -OutFile "$env:TEMP\ant.zip"
Expand-Archive "$env:TEMP\ant.zip" -DestinationPath "$env:TEMP\ant"
Move-Item "$env:TEMP\ant\apache-ant-1.10.18\*" "C:\Tools\Ant\" -Force
Remove-Item "$env:TEMP\ant", "$env:TEMP\ant.zip" -Recurse -Force
```

Ant needs `java`/`javac` on `PATH` (or a `JAVA_HOME` variable). Run Ant by full path, or add `C:\Tools\Ant\bin` to `PATH` if you prefer plain `ant`.

## 2. The build file

`build.xml` drives the whole pipeline:

| Target | What it does | Output |
| --- | --- | --- |
| `clean` | Removes `build\` and `obfuscated\`. | — |
| `compile` | `javac --release 8 -g` over `*.java`. | `build\classes\*.class` |
| `jar` | Packages the classes with a `Main-Class` manifest. | `build\demo-unobfuscated.jar` |
| `obfuscate` | Runs the yGuard `rename` task (default target). | `obfuscated\demo.jar` |
| `run` | Runs the obfuscated jar. | console output |

The obfuscation step:

```xml
<taskdef name="yguard"
         classname="com.yworks.yguard.YGuardTask"
         classpath="C:/Tools/yGuard/yguard-5.0.0.jar" />

<yguard>
  <inoutpair in="${unobfuscated.jar}" out="${obfuscated.jar}" />

  <rename mainclass="Main"
          logfile="${obfuscated.dir}/yguard-mapping.xml" />
</yguard>
```

| Setting | Effect |
| --- | --- |
| `inoutpair` | Input jar → output jar. |
| `rename` | Turns on name obfuscation of packages, classes, methods, and fields. |
| `mainclass="Main"` | Shortcut: keeps the entry-point class **and** its `main(String[])` method. Without it, `java -jar` breaks — see [experiments](#9-experiments). |
| `logfile` | Where the rename map is written (`yguard-mapping.xml`). |

Ant properties at the top of `build.xml` (`build.dir`, `obfuscated.dir`, `main.class`, `yguard.jar`) keep the paths in one place. The yGuard jar location can be overridden on the command line:

```powershell
& "C:\Tools\Ant\bin\ant.bat" -Dyguard.jar=D:\tools\yguard-5.0.0.jar obfuscate
```

The Ant build compiles into `build\` and never touches the committed `demo.jar` / `out\` from the manual `javac`/`jar` workflow in `README.md`. Both workflows produce the same behavior.

## 3. Build the original jar

Either use the manual README flow (`javac`, `jar`) or let Ant do it:

```powershell
Set-Location C:\Leonov\AIForSoftwareDevelopers2026\week12\decompilation-deobfuscation\java
& "C:\Tools\Ant\bin\ant.bat" jar
```

Expected output (the Java 8 warnings are expected and harmless):

```text
compile:
    [javac] Compiling 3 source files to ...\build\classes
    [javac] warning: [options] source value 8 is obsolete and will be removed in a future release
    [javac] warning: [options] target value 8 is obsolete and will be removed in a future release
jar:
      [jar] Building jar: ...\build\demo-unobfuscated.jar
```

Confirm the baseline:

```powershell
java -jar .\build\demo-unobfuscated.jar
```

```text
Hello, Alice! You are 30 years old.
```

## 4. Obfuscate

```powershell
& "C:\Tools\Ant\bin\ant.bat" clean obfuscate
```

Expected yGuard output:

```text
obfuscate:
   [rename] yGuard Obfuscator v5.0.0 - https://www.yworks.com/products/yguard
Parsing jar ...\build\demo-unobfuscated.jar
Obfuscating Jar ...\build\demo-unobfuscated.jar to demo.jar
BUILD SUCCESSFUL
```

The `obfuscated` folder now contains:

| File | Purpose |
| --- | --- |
| `demo.jar` | The obfuscated jar. |
| `yguard-mapping.xml` | yGuard log: kept names (`<expose>`) and renames (`<map>`). |

The jar itself contains only `Main.class`, `A.class`, `B.class` and the manifest.

## 5. Read the mapping

```powershell
Get-Content .\obfuscated\yguard-mapping.xml
```

```xml
<expose>
  <class name="Main"/>
  <method class="Main" name="void main(java.lang.String[])"/>
</expose>
<map>
  <class name="Person" map="A"/>
  <field class="Person" name="age" map="A"/>
  <field class="Person" name="name" map="B"/>
  <method class="Person" name="int getAge()" map="A"/>
  <method class="Person" name="java.lang.String getName()" map="B"/>
  <class name="GreetingService" map="B"/>
  <method class="GreetingService" name="java.lang.String createGreeting(Person)" map="A"/>
</map>
```

- `<expose>` lists what was **not** renamed — here only `Main` and its `main`.
- `<map>` lists the renames, with the original name on the left and the obfuscated name on the right.
- Fields are renamed too (`name` → `B`, `age` → `A`), unlike the .NET demo where only compiler-generated backing fields were involved.

Keep this file out of anything you ship: it is the deobfuscation key.

## 6. Run the obfuscated jar

```powershell
java -jar .\obfuscated\demo.jar
```

```text
Hello, Alice! You are 30 years old.
```

yGuard rewrote the `Main-Class` manifest attribute consistently with the kept main class, and regenerated the jar manifest digests.

## 7. Decompile with JD-GUI

Open `C:\Tools\JD-GUI\jd-gui.exe`, then **File → Open File** and load:

1. `build\demo-unobfuscated.jar` — the original.
2. `obfuscated\demo.jar` — the obfuscated build.

Original:

```java
public class Person {
    private final String name;
    private final int age;

    public Person(String name, int age) {
        this.name = name;
        this.age = age;
    }

    public String getName() { return this.name; }
    public int getAge() { return this.age; }
}

public class GreetingService {
    public String createGreeting(Person person) {
        return "Hello, " + person.getName() + "! You are " + person.getAge() + " years old.";
    }
}
```

Obfuscated (verified with CFR 0.152; JD-GUI shows the same class and member names):

```java
public class A {
    private final String B;
    private final int A;

    public A(String string, int n) {
        this.B = string;
        this.A = n;
    }

    public String B() { return this.B; }
    public int A() { return this.A; }
}

public class B {
    public String A(A a) {
        return "Hello, " + a.B() + "! You are " + a.A() + " years old.";
    }
}

public class Main {
    public static void main(String[] stringArray) {
        A a = new A("Alice", 30);
        B b = new B();
        System.out.println(b.A(a));
    }
}
```

Observations worth discussing:

- `Person` became `A` and `GreetingService` became `B`; both stay in the default package because the source used no package.
- Getters lost their meaning: `getName()` is now `B()` and `getAge()` is now `A()` — and the two letters are assigned in reverse order, which is a deliberate trap for anyone guessing from behavior.
- Fields are renamed as well, so even field access gives no hint.
- `Main.main` is untouched — the `mainclass` attribute at work.
- String literals are still readable; yGuard's default rename step does not hide strings.
- **Debug information was removed.** The original classes carry `SourceFile`, `LineNumberTable`, and `LocalVariableTable` (compiled with `-g`); the obfuscated classes carry none of them. That is yGuard's default `keep` behavior, and it is why the decompiled code has no line numbers or original local-variable names.

## 8. Deobfuscate with the mapping

There is no automatic inverse in yGuard, but the mapping is complete enough to reverse by hand:

1. Open `yguard-mapping.xml` next to the decompiled code.
2. Substitute names: `A` → `Person`, `B` → `GreetingService`, `A()` in `B` → `createGreeting`, `A()`/`B()` in `A` → `getAge()`/`getName()`.
3. Use `Main.main` as the entry point: `b.A(a)` maps back to `greetingService.createGreeting(person)`.

The `<map>` log can also be replayed in a later run through yGuard's explicit `map` element, which lets you pin names deterministically instead of letting yGuard choose them.

## 9. Experiments

Each experiment is a small edit in the `<rename>` block of `build.xml`. Re-run `ant clean obfuscate` afterwards.

| Change | Verified result |
| --- | --- |
| Remove `mainclass="Main"` | `Main` is renamed (`B` in our run), but the jar's `Main-Class` attribute still says `Main` — `java -jar` fails with `Could not find or load main class Main`. Keep `mainclass`, or rewrite the manifest attribute to the new class name. |
| Add `<keep><class classes="public" methods="public" fields="public"/></keep>` | `Person`, `GreetingService`, and their methods keep their names; the **private fields are still renamed** (`name` → `B`, `age` → `A`). Public API retention does not protect internals. |
| Add `scramble="true"` | Names are pseudorandom on every run (`M`, `C`, …), yet the jar still runs. Good for demonstrating that the mapping, not the names, carries the meaning. |
| Add `<keep sourcefile="true" linenumbertable="true" localvariabletable="true"/>` | Debug attributes survive; `javap -v` shows `SourceFile`, `LineNumberTable`, and `LocalVariableTable` again. This makes the decompiled output easier to read — and leaks more to an attacker. |
| Add `<property name="naming-scheme" value="small"/>` | Accepted and the jar still runs. With only two renamed classes the names match the default (`A`, `B`), so compare the `map` log on larger code to see a difference. |

## 10. Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| `ant.bat : The term ... is not recognized` | `C:\Tools\Ant\bin` not on `PATH`. | Call Ant by full path: `& "C:\Tools\Ant\bin\ant.bat" ...`. |
| `taskdef class com.yworks.yguard.YGuardTask cannot be found` | Wrong `yguard.jar` path or version. | Check `Test-Path`; pass `-Dyguard.jar=...` explicitly. |
| `Unable to find a javac compiler` | Ant cannot see the JDK. | Ensure `javac` is on `PATH`, or set `$env:JAVA_HOME`. |
| `Could not find or load main class Main` | The jar's `Main-Class` no longer matches the class name (e.g. `mainclass` was removed). | Restore `mainclass="Main"` or update the manifest. |
| `javac` warnings `source value 8 is obsolete` | JDK 21 compiling Java 8 bytecode on purpose. | Expected; harmless. The demo targets Java 8 bytecode deliberately. |
| The obfuscated jar runs but `getAge()` returns something odd | You changed the bytecode or map by hand. | Re-run `ant clean obfuscate`; never hand-edit `demo.jar`. |
| `obfuscated\demo.jar` missing | `obfuscate` was not run, or `clean` deleted it. | `& "C:\Tools\Ant\bin\ant.bat" clean obfuscate`. |

## 11. Cleanup

```powershell
& "C:\Tools\Ant\bin\ant.bat" clean
```

This removes `build\` and `obfuscated\` but leaves the committed `demo.jar` and `out\` untouched.

## References

- yGuard product page and documentation — https://www.yworks.com/products/yguard
- yGuard task reference — https://yworks.github.io/yGuard/task_documentation.html
- yGuard source and examples — https://github.com/yWorks/yguard
- Apache Ant manual — https://ant.apache.org/manual/
- JD-GUI — https://github.com/java-decompiler/jd-gui
