# PROJECT_CONTEXT_ANDROID — AI Game Studio (Android target)

Shared knowledge base for every agent when the pipeline targets **Android**.
Read this **first**, before your role card. This document defines the studio's
Android tech stack, conventions, and standard project layout so that every
agent produces consistent code.

> The Python-desktop counterpart lives in `PROJECT_CONTEXT_PYTHON.md`. The
> pipeline command chooses one context per run.

---

## 1. Studio profile

- **Product:** 2D casual Android games (arcade, puzzle, endless runner, simple simulation).
- **Business model:** free with rewarded ads; no in-app purchases for the MVP.
- **Team size:** small — one Architect, one Developer, one Tester (mimicked by three agents).
- **Delivery target:** an installable debug APK produced by `./gradlew assembleDebug`.

---

## 2. Tech stack

| Layer            | Choice                                                              |
|------------------|---------------------------------------------------------------------|
| Language         | Kotlin 1.9+                                                         |
| Platform         | Android SDK, `minSdk = 26`, `targetSdk = 34`, `compileSdk = 34`     |
| Build            | Gradle 8.x with Kotlin DSL (`.gradle.kts`)                          |
| UI (menus)       | Jetpack Compose (Material 3)                                        |
| UI (gameplay)    | `SurfaceView` + `Canvas` rendered from a dedicated game-loop thread |
| Architecture     | MVVM — `ViewModel` + `StateFlow`                                    |
| Concurrency      | Kotlin coroutines (`Dispatchers.Default` for game logic)            |
| Persistence      | `SharedPreferences` for high scores/settings; Room only if required |
| Sound            | `SoundPool` for SFX, `MediaPlayer` for music                        |
| Ads              | Google Mobile Ads SDK (rewarded video only)                         |
| Logging          | `android.util.Log` with a per-class `TAG` constant                  |
| Testing (unit)   | JUnit 5 + Kotlin Test + MockK                                       |
| Testing (Android)| Robolectric (JVM-side Android tests)                                |
| Testing (UI)     | Espresso for Compose (`androidx.compose.ui.test.junit4`)            |

**Forbidden:** Java (Kotlin only), RxJava, Flutter/React Native, LibGDX, Unity,
older `AsyncTask`, `findViewById` in new code (use Compose or ViewBinding).

---

## 3. Standard project layout

Every game the studio ships uses this layout under the app module `app/`:

```
app/
├── build.gradle.kts
├── src/
│   ├── main/
│   │   ├── AndroidManifest.xml
│   │   ├── kotlin/com/aigamestudio/<gameslug>/
│   │   │   ├── MainActivity.kt              # Compose host, navigates to menu/game/settings
│   │   │   ├── ui/                          # Compose screens (menu, settings, gameover)
│   │   │   │   ├── MenuScreen.kt
│   │   │   │   ├── SettingsScreen.kt
│   │   │   │   └── GameOverScreen.kt
│   │   │   ├── game/                        # Gameplay engine
│   │   │   │   ├── GameView.kt              # SurfaceView subclass
│   │   │   │   ├── GameLoop.kt              # Thread running update() + render()
│   │   │   │   ├── GameState.kt             # Immutable data class of world state
│   │   │   │   └── entities/                # Player, enemies, pickups, obstacles
│   │   │   ├── viewmodel/
│   │   │   │   └── GameViewModel.kt
│   │   │   ├── data/
│   │   │   │   ├── ScoreRepository.kt       # SharedPreferences-backed
│   │   │   │   └── SettingsRepository.kt
│   │   │   └── audio/
│   │   │       └── SoundManager.kt
│   │   └── res/
│   │       ├── drawable/                    # Sprites (PNG, WebP)
│   │       ├── raw/                         # SFX (.ogg) and music
│   │       ├── values/strings.xml
│   │       └── values/themes.xml
│   ├── test/                                # JUnit 5 / Robolectric
│   └── androidTest/                         # Espresso instrumented tests
└── proguard-rules.pro
```

### Package convention

`com.aigamestudio.<gameslug>` — `<gameslug>` is lowercase, no hyphens
(e.g. `pong`, `blockpuzzle`).

---

## 4. Coding conventions

- **Kotlin style:** official Kotlin coding conventions (4-space indent, trailing
  commas on multi-line arg lists).
- **Immutability:** prefer `val`; game state is a `data class`, updated by copy.
- **Nullability:** no `!!` in production code. Use `?.let { }` or `requireNotNull`.
- **Coroutines:** never `runBlocking` on the main thread; use `viewModelScope`.
- **Logging TAG:** `private const val TAG = "ClassName"` at the top of the file.
- **Strings:** all user-facing strings go in `res/values/strings.xml`.
- **Colors & dimens:** all magic numbers for layout go in `res/values/`.
- **Game loop target:** 60 FPS; frame time budget = 16 ms.

---

## 5. Standard gameplay loop pattern

Every game uses the same skeleton (agents should not reinvent it):

```kotlin
class GameLoop(
    private val surfaceHolder: SurfaceHolder,
    private val onUpdate: (deltaSeconds: Float) -> Unit,
    private val onRender: (Canvas) -> Unit,
) : Thread() {
    @Volatile var running = false

    override fun run() {
        var lastNanos = System.nanoTime()
        while (running) {
            val now = System.nanoTime()
            val delta = ((now - lastNanos) / 1_000_000_000f).coerceAtMost(0.05f)
            lastNanos = now

            onUpdate(delta)

            val canvas = surfaceHolder.lockCanvas() ?: continue
            try { onRender(canvas) } finally { surfaceHolder.unlockCanvasAndPost(canvas) }
        }
    }
}
```

The Developer implements the game-specific `onUpdate` and `onRender`; the loop
skeleton stays the same across games.

---

## 6. Common pitfalls (review checklist)

1. Rendering or heavy work on the **UI thread** — must be off-thread.
2. Not stopping `GameLoop` in `SurfaceHolder.Callback.surfaceDestroyed` → leak.
3. Holding an `Activity` reference in a long-lived object → leak.
4. Mutable global game state instead of `StateFlow` in the ViewModel.
5. Hard-coded pixel sizes instead of `dp` / density scaling.
6. Missing `<uses-permission>` for internet (ads) or vibration.
7. Sprites loaded per-frame instead of once in `init` / `onSurfaceCreated`.
8. `Log.d` calls left in release builds — strip via ProGuard rules.
9. Missing `savedInstanceState` handling for pause/resume of gameplay.
10. Compose screens re-recomposing on every frame due to non-remembered state.

---

## 7. Deliverable locations

- Architect writes the spec to `ai-specs/<gameslug>-spec.md`.
- Developer writes code to `app/src/main/kotlin/com/aigamestudio/<gameslug>/`.
- Tester writes tests to `app/src/test/` and `app/src/androidTest/`,
  and a manual playtest plan to `ai-specs/<gameslug>-test-plan.md`.
- Final pipeline summary goes to `ai-specs/<gameslug>-pipeline-results.md`.

---

## 8. Quality gates

| Gate       | Command                                     | When              |
|------------|---------------------------------------------|-------------------|
| Compile    | `./gradlew assembleDebug`                   | After Developer   |
| Unit tests | `./gradlew test`                            | After Tester      |
| Lint       | `./gradlew lint`                            | After Tester      |
| Full build | `./gradlew clean assembleDebug test lint`   | Final review      |

If any gate fails, the pipeline **stops** and reports the failure. Do not
proceed to the next stage until the previous gate passes.
