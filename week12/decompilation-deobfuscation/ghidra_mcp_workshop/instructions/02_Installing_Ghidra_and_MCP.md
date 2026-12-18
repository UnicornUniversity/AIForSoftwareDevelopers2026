# Installing Ghidra and GhidraMCP on Windows

## Fixed training stack

At the time this package was prepared, the reference versions are **Ghidra 12.2, JDK 25 x64, GhidraMCP 7.1.0**. Check compatibility in the release before downloading: do not mix an extension built for a different Ghidra version with your current installation.

Official sources:

- Ghidra releases: https://github.com/NationalSecurityAgency/ghidra/releases
- Ghidra getting started: https://github.com/NationalSecurityAgency/ghidra/blob/master/GhidraDocs/GettingStarted.md
- GhidraMCP releases: https://github.com/bethington/ghidra-mcp/releases
- GhidraMCP README: https://github.com/bethington/ghidra-mcp
- Microsoft documentation on findstr: https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/findstr

## 1. Install JDK 25 x64

Install a 64-bit JDK 25 (for example Temurin or Amazon Corretto) from the vendor's official website. Then open a new PowerShell window:

```powershell
java -version
where.exe java
```

Verify that Java 25 and a 64-bit runtime are in use. If the system has several JDKs, configure `JAVA_HOME` and `PATH`, or set `JAVA_HOME_OVERRIDE` in the Ghidra installation's `support/launch.properties` according to the official guide.

## 2. Install Ghidra

1. Download the ready-made multi-platform release ZIP from the Releases section. Do not download `Source code.zip`.
2. Extract it, for example to `C:\ReverseEngineering\ghidra_12.2_PUBLIC`.
3. Run `ghidraRun.bat`.
4. Create a test project and make sure CodeBrowser starts.

Check:

```powershell
Test-Path 'C:\ReverseEngineering\ghidra_12.2_PUBLIC\ghidraRun.bat'
```

Replace the path with the actual one.

## 3. Download GhidraMCP 7.1.0

On the release page, download two different files:

- `GhidraMCP-7.1.0.zip` — the extension installed into Ghidra;
- `ghidra_mcp_bridge-7.1.0-py3-none-any.whl` — the Python MCP bridge.

Do not unpack the wheel and do not try to import it through Install Extensions.

## 4. Install the Ghidra extension

1. Open Ghidra.
2. Choose **File → Install Extensions**.
3. Click `+` and select `GhidraMCP-7.1.0.zip`.
4. Confirm the installation and restart Ghidra.
5. Open **File → Configure → Configure All Plugins** and enable `GhidraMCP` if it is not enabled.
6. Open CodeBrowser.

Menu item names may differ slightly depending on the Ghidra version.

## 5. Install the Python bridge

Install Python 3 and `uv` (official instructions: https://docs.astral.sh/uv/getting-started/installation/). Open a new PowerShell window and check:

```powershell
python --version
uv --version
```

Switch to the folder where the wheel was downloaded and run:

```powershell
uv tool install .\ghidra_mcp_bridge-7.1.0-py3-none-any.whl
```

If the bridge command is not found immediately, open a new terminal window. An alternative is to install via `pip`, as described in the release notes.

## 6. Start the server in Ghidra

In the open CodeBrowser:

1. Make sure a program is loaded.
2. Enable Auto Analyze and wait for it to finish.
3. Choose **Tools → GhidraMCP → Start MCP Server**.
4. By default the server listens on `127.0.0.1:8089`.

Check from PowerShell:

```powershell
Invoke-RestMethod http://127.0.0.1:8089/check_connection
Invoke-RestMethod http://127.0.0.1:8089/get_version
```

The first request should report that the plugin is connected and name the open program.

## 7. Run the bridge manually to verify

In a separate terminal:

```powershell
bridge-mcp-ghidra
```

This is a stdio MCP server: it usually does not print an interactive web interface to the terminal. The fact that the command starts does not yet mean the AI client is connected; the bridge must be registered in the client configuration.

See `04_Connecting_AI_Client.md`.
