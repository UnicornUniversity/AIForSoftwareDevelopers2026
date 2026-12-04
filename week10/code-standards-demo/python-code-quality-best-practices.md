# Python Code Quality and Best Practices

> A language-agnostic baseline adapted for Python projects. Follow the
> existing project conventions and documented requirements when they
> differ. Prefer simple, readable, tested code over cleverness.

## 1. Core Principles

-   **Correctness first:** understand the requirement and expected
    behavior before editing code.
-   **Readability over cleverness:** write code that another developer
    can understand quickly.
-   **Simplicity:** choose the smallest design that solves the actual
    problem.
-   **Consistency:** follow established patterns in the repository; do
    not introduce a new style without a good reason.
-   **Explicitness:** make important behavior, assumptions, and failure
    modes clear.
-   **Maintainability:** optimize for safe changes, debugging, and
    future understanding---not just fewer lines.
-   **Proportionality:** avoid adding abstractions, dependencies,
    configuration, or frameworks without a concrete need.

## 2. Before Making Changes

1.  Inspect the repository structure, relevant modules, tests,
    configuration, and documentation.
2.  Identify the supported Python version and existing
    dependency/tooling choices.
3.  Understand the public interfaces and behavior that must remain
    compatible.
4.  Look for an existing helper or established pattern before creating
    another one.
5.  Make the smallest coherent change that meets the requirement.
6.  If requirements are ambiguous or a change could be destructive,
    state the uncertainty and ask before proceeding.

Do not rewrite unrelated code, reformat entire files unnecessarily, or
silently change public behavior.

## 3. Python Style and Formatting

-   Follow **PEP 8** and use the project's configured formatter and
    linter.
-   Prefer automated formatting with **Ruff format** or **Black**,
    depending on the repository.
-   Use **Ruff** or the project's existing linter; do not add competing
    tools without a reason.
-   Use four spaces for indentation; never mix tabs and spaces.
-   Keep lines reasonably short and readable. Follow the project's
    configured line-length limit.
-   Use blank lines to separate logical sections, not to decorate the
    file.
-   Use parentheses for readable multi-line expressions rather than
    awkward backslash continuations.
-   Avoid trailing whitespace and unused imports, variables, and
    unreachable code.
-   Keep import groups consistent: standard library, third-party
    packages, then local modules.

## 4. Naming

Use descriptive names that communicate intent:

-   `snake_case` for variables, functions, and modules.
-   `PascalCase` for classes and exceptions.
-   `UPPER_SNAKE_CASE` for module-level constants.
-   Leading underscores for internal implementation details when
    appropriate.
-   Meaningful names such as `retry_count` rather than `n`, except for
    conventional short scopes such as `i` in a small loop.

Avoid unexplained abbreviations, misleading names, and names that encode
incidental implementation details. Boolean names should usually read
naturally, such as `is_valid`, `has_access`, or `should_retry`.

## 5. Functions and Classes

-   Give each function one clear responsibility.
-   Keep functions focused; extract a helper when it improves clarity or
    enables reuse/testing.
-   Prefer early returns and guard clauses when they make control flow
    easier to follow.
-   Avoid deeply nested conditionals and unnecessarily long parameter
    lists.
-   Use keyword-only parameters for options when they improve call-site
    clarity.
-   Avoid mutable default arguments such as `items=[]` or `options={}`.
    Use `None` or an appropriate safe default and initialize inside the
    function.
-   Prefer composition and small functions over elaborate class
    hierarchies.
-   Create a class when it models meaningful state, behavior, or an
    established interface---not merely to group unrelated functions.
-   Avoid hidden side effects. Make file, network, database, and state
    changes apparent from the interface.
-   Do not introduce global mutable state unless there is a strong,
    documented reason.

## 6. Types and Data Models

-   Add type annotations to public functions and to non-obvious
    interfaces.
-   Use precise types; avoid `Any` unless dynamic typing is genuinely
    required.
-   Use `collections.abc` types such as `Sequence`, `Mapping`, and
    `Iterable` where suitable.
-   Use `dataclasses`, `TypedDict`, enums, or validated models when they
    make data structures clearer.
-   Represent optional values explicitly, for example `str | None` on
    supported Python versions.
-   Do not add annotations that claim guarantees the code does not
    actually enforce.
-   Keep runtime validation at trust boundaries even when type hints are
    present.
-   Use a type checker such as **mypy** or **Pyright** if the project
    already uses one or the benefit justifies adopting it.

## 7. Error Handling

-   Catch only exceptions you can handle meaningfully.
-   Prefer specific exceptions over broad `except Exception` or bare
    `except`.
-   Never silently swallow an exception. If recovery is intentional, log
    or otherwise expose enough context.
-   Preserve the original exception when re-raising, using exception
    chaining where appropriate.
-   Raise errors with actionable messages that explain what failed and,
    when useful, how to correct it.
-   Do not use exceptions for ordinary branching when a clear condition
    is available.
-   Validate external input at boundaries; avoid repeating the same
    validation in every internal function.
-   Do not expose secrets, credentials, personal data, or sensitive
    payloads in error messages and logs.

## 8. Resource and State Management

-   Use context managers (`with`) for files, locks, database
    transactions, and other managed resources.
-   Ensure resources are closed and temporary state is cleaned up on
    both success and failure.
-   Use `pathlib.Path` for filesystem paths in new code unless project
    conventions require otherwise.
-   Be deliberate about file encodings; use UTF-8 explicitly where
    appropriate.
-   Avoid hard-coded machine-specific paths, credentials, and
    environment assumptions.
-   Read configuration from the project's established configuration
    mechanism or environment variables.
-   Do not mutate caller-owned collections or objects unless that
    behavior is part of the documented contract.
-   Prefer immutable values and local state where practical.

## 9. Security and Privacy

-   Treat user input, files, API responses, environment variables, and
    database content as untrusted.
-   Never hard-code secrets, API keys, tokens, or passwords. Use an
    approved secret store or environment-based configuration.
-   Do not commit secrets or real personal data in source code, tests,
    logs, or fixtures.
-   Use parameterized SQL queries; never build SQL by interpolating
    untrusted strings.
-   Avoid unsafe deserialization, shell execution, dynamic evaluation,
    and insecure temporary-file patterns.
-   When invoking subprocesses, prefer argument lists over shell strings
    and validate inputs.
-   Apply least privilege and avoid unnecessary permissions.
-   Keep dependencies up to date according to project policy;
    investigate security advisories for relevant packages.
-   Do not disable certificate verification or security checks merely to
    make a failing request pass.

## 10. Performance

-   Prefer clear, correct code before optimizing.
-   Avoid repeated expensive work inside loops when it can safely be
    reused.
-   Choose appropriate data structures and algorithms for the workload.
-   Consider memory use when processing large files or datasets; stream
    or iterate when appropriate.
-   Avoid premature caching and micro-optimizations.
-   Measure performance with representative workloads before making
    complex optimizations.
-   Document meaningful performance trade-offs and constraints.

## 11. Logging and Observability

-   Use the standard `logging` module or the project's established
    logging system instead of `print` for production diagnostics.
-   Use appropriate log levels and include useful context.
-   Prefer parameterized logging, for example
    `logger.info("Loaded %s records", count)`.
-   Avoid logging secrets, credentials, authentication headers, or
    unnecessary personal data.
-   Do not log the same exception repeatedly at multiple layers without
    a reason.
-   Keep logs useful, concise, and actionable.

## 12. Testing

-   Add or update tests for every behavior change and bug fix.
-   Test observable behavior, not private implementation details, unless
    there is a compelling reason.
-   Include normal cases, boundary cases, invalid input, and failure
    paths where relevant.
-   Make tests deterministic, isolated, and independent of execution
    order.
-   Avoid tests that depend on live external services, current time,
    random values, or network access unless explicitly designed as
    integration tests.
-   Mock external boundaries, not every internal function.
-   Use descriptive test names that explain the scenario and expected
    outcome.
-   Follow existing conventions; **pytest** is a good default for new
    projects when no test framework has been selected.
-   A bug fix should ideally include a regression test that fails before
    the fix and passes afterward.
-   Do not weaken or delete a valid test just to make the suite pass.

## 13. Dependencies and Project Structure

-   Prefer the Python standard library when it is sufficient.
-   Add a dependency only when it provides meaningful value over a
    small, maintainable implementation.
-   Pin or constrain dependencies according to the project's release and
    reproducibility policy.
-   Use the repository's existing packaging and environment workflow,
    such as `pyproject.toml` and its chosen package manager.
-   Keep modules cohesive and avoid circular imports.
-   Separate domain logic from I/O, user interfaces, and infrastructure
    when doing so reduces coupling.
-   Avoid unnecessary abstractions, generic frameworks, and speculative
    extensibility.
-   Update dependency manifests and lockfiles consistently when
    dependencies change.

## 14. Documentation and Comments

-   Document public APIs, non-obvious behavior, important constraints,
    and examples where useful.
-   Write docstrings that explain purpose, arguments, return values,
    raised exceptions, and side effects when these are not obvious.
-   Explain **why** a non-obvious decision exists, not what each line
    literally does.
-   Keep comments and docstrings synchronized with behavior.
-   Remove stale, redundant, or misleading comments.
-   Use `TODO` or `FIXME` sparingly and include enough context to make
    follow-up work actionable.
-   Update relevant README files and configuration examples when setup
    or usage changes.

## 15. Async, Concurrency, and External I/O

-   Use `async`/`await` when the relevant libraries and workload benefit
    from asynchronous I/O.
-   Do not block the event loop with synchronous, slow I/O inside async
    functions.
-   Do not introduce concurrency without understanding shared state,
    cancellation, timeouts, and failure behavior.
-   Set sensible timeouts for network calls and other potentially
    unbounded operations.
-   Define retry policies carefully; retry only transient failures and
    avoid retry storms.
-   Make retries bounded and use backoff where appropriate.
-   Ensure tasks, threads, connections, and subprocesses are cleaned up
    correctly.
-   Test cancellation and partial-failure behavior when they matter to
    correctness.

## 16. API and Compatibility

-   Keep public interfaces stable unless a breaking change is explicitly
    required.
-   Validate arguments and return predictable results.
-   Avoid ambiguous return types and surprising side effects.
-   Make units, time zones, and boundary conventions explicit.
-   Use UTC internally for timestamps when appropriate, and preserve
    time-zone information at system boundaries.
-   Version APIs and data formats according to project policy.
-   When changing a public interface, update callers, tests, and
    documentation together.

## 17. Recommended Quality Checks

Use the tools already configured in the project. A typical Python
project may use:

-   **Tests:** `pytest`
-   **Linting:** `ruff check .`
-   **Formatting check:** `ruff format --check .` or the project's
    formatter
-   **Type checking:** `mypy .` or `pyright`
-   **Coverage:** `coverage` or `pytest-cov`
-   **Security/dependency checks:** the project's approved tools

Do not assume every command exists. Inspect `pyproject.toml`, CI
configuration, and project documentation first. Run relevant checks and
report any checks that could not be run.

## 18. Git and Change Hygiene

-   Keep changes focused and reviewable.
-   Do not overwrite user changes or discard unrelated modifications.
-   Do not commit generated files, local environment files, caches, or
    secrets unless the repository explicitly requires them.
-   Avoid unrelated formatting churn.
-   Explain important behavior changes, migration needs, and remaining
    risks.
-   Never claim a test, command, or verification passed unless it was
    actually run and its result observed.

## 19. Working as an AI Coding Assistant

When modifying a codebase:

1.  Inspect relevant files before editing.
2.  Summarize the intended approach for complex or risky changes.
3.  Follow the repository's existing architecture and conventions.
4.  Make the smallest complete change; do not perform unrelated
    refactoring.
5.  Add or update tests and documentation as needed.
6.  Run the most relevant available checks.
7.  Review the diff for correctness, unintended changes, security
    issues, and missing edge cases.
8.  Report what changed, what was tested, the results, and any
    limitations.

Never: - invent files, APIs, dependencies, command output, or test
results; - replace working code with placeholders or unexplained
stubs; - remove behavior merely because it is inconvenient to test; -
make broad architectural changes without a clear need; - hide
uncertainty or claim that unverified code is production-ready.

If a requirement conflicts with these guidelines, prioritize explicit
project requirements, compatibility, security, and correctness. Explain
significant trade-offs rather than following a rule mechanically.

## 20. Definition of Done

Before considering a change complete, check that:

-   [ ] The requested behavior is implemented.
-   [ ] Existing behavior and interfaces are preserved unless
    intentionally changed.
-   [ ] The code is readable and consistent with the project.
-   [ ] Inputs and failure modes are handled appropriately.
-   [ ] Security and privacy risks have been considered.
-   [ ] Tests cover the important behavior and edge cases.
-   [ ] Relevant tests, linters, formatters, and type checks were run
    when available.
-   [ ] Documentation and configuration were updated where needed.
-   [ ] The diff contains no unrelated edits, secrets, or accidental
    generated files.
-   [ ] The final report accurately states changes, checks, and
    remaining limitations.

------------------------------------------------------------------------

## Short Instruction for the AI

Treat this file as the default coding standard for the project. Inspect
and follow local conventions first. Prefer clear, idiomatic, secure,
well-tested Python. Make focused changes, avoid unnecessary complexity,
and never claim to have run checks that you did not run. If a
project-specific requirement conflicts with this guide, follow the
explicit requirement and explain any important trade-off.
