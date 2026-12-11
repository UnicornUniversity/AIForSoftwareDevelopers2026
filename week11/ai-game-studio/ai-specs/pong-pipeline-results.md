# Pipeline Results: pong (android)

**Concept:** Classic two-player Pong — two paddles, one ball, first to 11; minimal shape-only graphics, no extra modes.
**Platform:** android
**Context file:** `role-cards/PROJECT_CONTEXT_ANDROID.md`
**Project root:** `pong-game/`

## Steps

| Step | Agent          | Status | Primary artifact |
|------|----------------|--------|------------------|
| 1    | ArchitectAgent | ✅     | `ai-specs/pong-spec.md` (10 sections, 11 ACs) |
| 2    | DeveloperAgent | ✅     | `pong-game/app/src/main/kotlin/com/aigamestudio/pong/` (16 Kotlin sources + resources) |
| 3    | TesterAgent    | ✅     | `pong-game/app/src/test/` (38 JVM tests), `pong-game/app/src/androidTest/` (11 Compose tests), `ai-specs/pong-test-plan.md` |

## Quality gates

- Build/Import: ✅ `./gradlew clean assembleDebug` — BUILD SUCCESSFUL; APK `pong-game/app/build/outputs/apk/debug/app-debug.apk` (12,028,694 bytes)
- Tests: ✅ `./gradlew test lint` force-rerun — 38 tests, 0 failures, 0 errors, 0 skipped
- Instrumented tests: ✅ `./gradlew :app:compileDebugAndroidTestKotlin` — compiles (not run; needs device/emulator)
- Lint (Android only): ⚠ 8 warnings, 0 errors

Lint warnings (none blocking): Gradle 9.9.4 available; newer JUnit artifacts available; fixed-orientation ignored on Android 16+; `allowBackup` deprecated; `Canvas.withSave` KTX suggestion; `performClick` accessibility hint.

## Package / toolchain

`com.aigamestudio.pong` · minSdk 26 · compileSdk/targetSdk 37 (installed `android-37.0`; the studio context's API 34 is not installed — deviation recorded in spec §10) · build-tools 36.0.0 · AGP 9.3.3 (built-in Kotlin) · Kotlin 2.2.10 · Gradle 9.9.1 · JDK 21.

## Acceptance criteria coverage

| AC | Statement (abridged) | Coverage |
|----|----------------------|----------|
| AC-01 | Two-player hold-up/down input; clamping; both directions cancel | `GameEngineTest` (5 tests) |
| AC-02 | Touch-to-input mapping; release behavior; highest pointer ID wins | `InputMapperTest` (7 tests) |
| AC-03 | Top and bottom wall bounce preserves horizontal velocity | `GameEngineTest` (2 tests) |
| AC-04 | Paddle bounce without tunneling; 1.05× speed-up; 900 cap | `GameEngineTest` (3 tests) |
| AC-05 | Scoring past a paddle; ball recentered; one point per update | `GameEngineTest` (3 tests) |
| AC-06 | New round serves from center after exactly 16 ticks; deterministic angle | `GameEngineTest` (2 tests) |
| AC-07 | Game over at 11; winner set in the same update; UI shows final score | `GameEngineTest` (1), `GameOverScreenTest`, `PongNavigationTest` |
| AC-08 | Render contract: every entity visible; 1- vs 2-digit scores | `GameRendererRenderTest` (3, Robolectric NATIVE pixels), `GameRendererDigitMaskTest` (11) |
| AC-09 | One item per key press; clamped selection; repeat events ignored | `GameOverScreenTest` (5), `MenuScreenTest` (3); repeat-count sub-case also manual M-06 |
| AC-10 | ≥ 55 FPS over a 10-second rally | Manual **M-04** |
| AC-11 | Pause/resume without crash or large step; state unchanged | Manual **M-05** |

## How to run

```bash
cd week11/ai-game-studio/pong-game

./gradlew assembleDebug          # build the APK
./gradlew installDebug           # install on a connected emulator/device
./gradlew test lint              # JVM test + lint gate
./gradlew connectedDebugAndroidTest   # Compose UI tests (device required)
```

Launch **Pong** from the app drawer, hold the device in landscape: Player 1 uses the left half of the screen (upper half = up, lower half = down), Player 2 the right half. First to 11 wins.

## Notes

- No ads, no `INTERNET` permission, no persistence, no bitmap or audio assets — shape-only Canvas rendering, as specified.
- Engine is pure and deterministic (`GameEngine.update(state, input, dt)`), so all gameplay acceptance criteria are JVM-testable without a device.
- Manual test plan: `ai-specs/pong-test-plan.md`.
