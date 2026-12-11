# Pong — Technical Specification

| Field | Value |
|---|---|
| Game slug | `pong` |
| Package | `com.aigamestudio.pong` |
| Project root | `pong-game/` |
| Platform | **android** |
| Studio context | `role-cards/PROJECT_CONTEXT_ANDROID.md` |
| Spec version | 1.0 |
| Date | 2026-12-11 |

> This document is the implementation contract. Constants, paths, screen names,
> and behaviors are fixed. Deviations are recorded in section 10.

---

## 1. Executive summary

Pong is a local two-player paddle-and-ball arcade game. Two players share one
Android device in landscape: Player 1 controls the left paddle with the left half
of the touch screen; Player 2 controls the right paddle with the right half. One
ball serves from the center, reflects off the top and bottom walls and the
paddles, and scores when it passes a paddle. First to 11 points wins. All graphics
are colored rectangles and circles drawn with Canvas; there are no bitmap assets
and no sound.

- **Genre:** arcade / paddle-and-ball / local two-player.
- **Target session length:** 90–180 seconds per match (about 10–15 seconds per point).
- **Win/lose:** first to `SCORE_TO_WIN` (11 points); the opponent reaching 11 loses.
- **Platform:** android.
- **Mode:** one mode only — two local players on one device, landscape.

---

## 2. Core gameplay loop

1. **Match start.** `GameEngine.newMatch()` creates a 0–0 match, centers paddles
   and ball, sets `phase = ROUND_DELAY`, `roundDelayRemaining = ROUND_DELAY_S`,
   and `serveToward = RIGHT`.
2. **Input.** Each frame `GameView` maps active pointers to an `InputState`;
   holding the upper or lower half of a player's screen half moves that paddle.
3. **Round start.** When the delay expires, the ball serves from center at
   `BALL_START_SPEED` toward `serveToward` using the next `SERVE_ANGLES_DEG`
   angle; `phase = PLAYING`, and integration starts on the next tick.
4. **Ball update.** Integration uses `BALL_SUBSTEP_DISTANCE` substeps; the ball
   reflects off top/bottom walls and paddles. A paddle hit multiplies speed by
   `BALL_SPEEDUP_PER_HIT` (capped at `BALL_MAX_SPEED`) and sets the outgoing
   angle from the hit offset.
5. **Scoring.** A ball fully past a left/right edge scores for the opposite
   player; `phase = ROUND_DELAY`, the ball re-centers with zero velocity, and
   `serveToward` becomes the conceding player.
6. **Game over.** A point reaching 11 sets `phase = GAME_OVER` and `winner`; the
   engine stops changing state, and `GameScreen` navigates to `GameOverScreen`.
7. **Feedback and restart.** Feedback is visual only (no audio, haptics, or
   vibration). `PLAY AGAIN` creates a new `GameViewModel` and match.

---

## 3. Screens / scenes & navigation

The app has three screens and no settings screen.

| Screen | Kind | Purpose | Entered from | Exits to |
|---|---|---|---|---|
| `MenuScreen` | Compose screen | Title, control hint, one `PLAY` item | App launch; `GameOverScreen` → `MENU` | `GameScreen` on `PLAY` |
| `GameScreen` | Compose host containing `GameView` (`SurfaceView` + `Canvas`) | Live field, paddles, ball, scoreboard | `MenuScreen` → `PLAY`; `GameOverScreen` → `PLAY AGAIN` | `GameOverScreen` on `GAME_OVER`; `MenuScreen` on system back |
| `GameOverScreen` | Compose screen | Winner, final score, `PLAY AGAIN`, `MENU` | `GameScreen` on `GAME_OVER` | `GameScreen` on `PLAY AGAIN`; `MenuScreen` on `MENU` or back |

Routes (`androidx.navigation:navigation-compose`):

- `menu` — start destination.
- `game` — fresh `GameViewModel` scoped to the `game` back-stack entry.
- `gameover/{winner}/{left}/{right}` — `winner` is `LEFT` or `RIGHT`; scores are integers.

Transitions: `PLAY` → `navigate("game")`; game over →
`navigate("gameover/...") { popUpTo("game") { inclusive = true } }`; `PLAY AGAIN`
→ `navigate("game") { popUpTo("menu") }`; `MENU` or system back →
`popBackStack("menu")`.

Rules: the activity is locked to `sensorLandscape`. `MenuScreen` has exactly one
actionable item, `PLAY`; `GameOverScreen` has exactly two in fixed order, `PLAY
AGAIN` then `MENU`, with clamped D-pad selection that ignores key-repeat events.
`GameViewModel` owns state and `GameRenderer` draws a read-only snapshot; a new
`GameScreen` entry starts a new match. No `SettingsScreen` (section 9), and no
state survives process death or back-stack removal.

---

## 4. Entities & data model

### Coordinate system

World units, independent of pixels. Field is `FIELD_WIDTH = 1000` by
`FIELD_HEIGHT = 600`; origin is top-left, `x` right, `y` down. One world unit is
`scale = min(canvasWidth / FIELD_WIDTH, canvasHeight / FIELD_HEIGHT)` pixels, and
the field is centered with letterbox bars. Player 1 is left, Player 2 is right.

### Paddle

Two instances: `leftPaddle` (Player 1), `rightPaddle` (Player 2). Fields `x`, `y`,
`width`, `height` — `Float`, top-left origin, world units. Spawn: left
`Paddle(32f, 250f, 16f, 100f)`; right `Paddle(952f, 250f, 16f, 100f)`. Update:
`d = (down ? 1 : 0) - (up ? 1 : 0)`; `y += d * PADDLE_SPEED * dt`; clamp `y` to
`0f..(FIELD_HEIGHT - PADDLE_HEIGHT)`; if `up` and `down` are both true, `d = 0`.
No collision beyond the clamp; ball contact is resolved by the ball. Player 1
reads `leftUp`/`leftDown`; Player 2 reads `rightUp`/`rightDown`.

### Ball

Fields `x`, `y` (center), `radius`, `velocityX`, `velocityY` — `Float`, world
units and units/s. Spawn at `(500f, 300f)` with `radius = BALL_RADIUS` and zero
velocity during `ROUND_DELAY`/`GAME_OVER`. Update only during `PLAYING`, in
substeps of at most `BALL_SUBSTEP_DISTANCE`; each substep moves, resolves
top/bottom reflection, resolves paddle contact, then checks the goal lines.
Collisions: top `y - radius < 0` → `y = radius`, `velocityY = abs(velocityY)`;
bottom `y + radius > FIELD_HEIGHT` → `y = FIELD_HEIGHT - radius`,
`velocityY = -abs(velocityY)`. Left paddle only when `velocityX < 0`, the ball
center is right of the paddle center, and the circle overlaps it: set
`x = paddle.x + paddle.width + radius` and apply the bounce formula. Right paddle
mirrors this with `velocityX > 0`, `x = paddle.x - radius`. A ball with
`x + radius < 0` gives Player 2 a point; `x - radius > FIELD_WIDTH` gives Player 1
a point. Left and right edges are goal lines, not reflective walls.

### Paddle bounce formula

`offset = ((ball.y - (paddle.y + PADDLE_HEIGHT / 2f)) / (PADDLE_HEIGHT / 2f)).coerceIn(-1f, 1f)`;
`angleRad = offset * MAX_BOUNCE_ANGLE_DEG.toRadians()`;
`speed = min(hypot(ball.velocityX, ball.velocityY) * BALL_SPEEDUP_PER_HIT, BALL_MAX_SPEED)`.
Left: `velocityX = speed * cos(angleRad)`, `velocityY = speed * sin(angleRad)`;
right: `velocityX = -speed * cos(angleRad)`, `velocityY = speed * sin(angleRad)`.
Incoming vertical velocity is discarded; the outgoing angle depends only on the
hit offset. A positive offset (ball below paddle center) gives positive
(downward) `velocityY`.

### Scoreboard

Fields `left`, `right` — `Int`, `0..11`. Spawn `Scoreboard(0, 0)`. Increment the
scorer's field by 1 on a point; never decrement. No collision. Rendered as two
seven-segment digit groups; 10 and 11 use two digits.

### GameState shape

`GameState` is immutable, has no Android imports, and is constructible in JVM tests.

```kotlin
data class GameState(
    val phase: GamePhase,
    val leftPaddle: Paddle,
    val rightPaddle: Paddle,
    val ball: Ball,
    val scoreboard: Scoreboard,
    val serveToward: Side,
    val roundDelayRemaining: Float,
    val winner: Side?,
)
enum class GamePhase { ROUND_DELAY, PLAYING, GAME_OVER }
enum class Side { LEFT, RIGHT }
data class InputState(
    val leftUp: Boolean = false,
    val leftDown: Boolean = false,
    val rightUp: Boolean = false,
    val rightDown: Boolean = false,
)
data class Paddle(val x: Float, val y: Float, val width: Float, val height: Float)
data class Ball(val x: Float, val y: Float, val radius: Float, val velocityX: Float, val velocityY: Float)
data class Scoreboard(val left: Int, val right: Int)
```

### Match and round rules

**New match:** `phase = ROUND_DELAY`, `roundDelayRemaining = ROUND_DELAY_S`,
`serveToward = RIGHT`, scores `0–0`, pads at spawn `y`, ball centered with zero
velocity, `winner = null`. **Round delay:** paddles remain movable and the ball
is frozen; the tick that reaches `0` serves and returns, and integration starts
on the next tick. **Serve:** speed `BALL_START_SPEED`; angle index
`(left + right) % SERVE_ANGLES_DEG.size`; `velocityX` positive toward `RIGHT`,
negative toward `LEFT`; `velocityY = speed * sin(angle)`. **Point:** increment the
scorer; at `SCORE_TO_WIN` set `phase = GAME_OVER`, `winner = scorer`, center the
ball with zero velocity, and stop; otherwise set `phase = ROUND_DELAY`, reset the
delay, center the ball, and set `serveToward` to the conceding player. **Engine
update:** clamp `dt` to `0f..MAX_FRAME_DELTA_S`; if `dt <= 0` or `phase ==
GAME_OVER`, return the state unchanged; paddles update before the ball and
scoring terminates the substep loop. **Determinism:** no randomness; serve angles
come only from `SERVE_ANGLES_DEG`.

### Invariants

Scores are always in `0..11`; `winner != null` iff `phase == GAME_OVER`; the ball
has zero velocity iff `phase != PLAYING`; paddle `y` is always in
`0f..(FIELD_HEIGHT - PADDLE_HEIGHT)`.

---

## 5. Module & file layout

Every file the Developer must create, rooted at `pong-game/`:

| File | Purpose |
|---|---|
| `pong-game/settings.gradle.kts` | Root project name, includes `:app`, declares Google/Maven Central/plugin repositories. |
| `pong-game/build.gradle.kts` | Root plugins: `com.android.application` 9.3.3 and `org.jetbrains.kotlin.plugin.compose` 2.2.10, both `apply false`. |
| `pong-game/gradle.properties` | AndroidX, non-transitive R class, UTF-8, Gradle JVM arguments. |
| `pong-game/gradle/wrapper/gradle-wrapper.properties` | Pins the Gradle 9.9.1 distribution. |
| `pong-game/gradle/wrapper/gradle-wrapper.jar` | Wrapper bootstrap JAR generated by the wrapper task; do not hand-author. |
| `pong-game/gradlew` | Generated Unix wrapper script. |
| `pong-game/gradlew.bat` | Generated Windows wrapper script. |
| `pong-game/local.properties` | Local `sdk.dir`; gitignored, never committed. |
| `pong-game/.gitignore` | Excludes `.gradle/`, `build/`, `local.properties`, `.idea/`, `*.iml`, `captures/`, APK/AAB. |
| `pong-game/app/build.gradle.kts` | App module: namespace, SDK levels, Compose, dependencies, JUnit Platform, lint. |
| `pong-game/app/proguard-rules.pro` | Release keep-rules placeholder; minification stays disabled. |
| `pong-game/app/src/main/AndroidManifest.xml` | Application and `MainActivity`, landscape lock, no permissions. |
| `pong-game/app/src/main/kotlin/com/aigamestudio/pong/MainActivity.kt` | `ComponentActivity`, edge-to-edge, `PongTheme`, `NavHost`. |
| `pong-game/app/src/main/kotlin/com/aigamestudio/pong/ui/PongTheme.kt` | Material 3 dark color scheme from `colors.xml`. |
| `pong-game/app/src/main/kotlin/com/aigamestudio/pong/ui/MenuScreen.kt` | Title, control hint, single `PLAY` item. |
| `pong-game/app/src/main/kotlin/com/aigamestudio/pong/ui/GameScreen.kt` | Compose host for `GameView`, lifecycle pause/resume, back handling, game-over navigation. |
| `pong-game/app/src/main/kotlin/com/aigamestudio/pong/ui/GameOverScreen.kt` | Winner, final score, `PLAY AGAIN` and `MENU`, discrete D-pad selection. |
| `pong-game/app/src/main/kotlin/com/aigamestudio/pong/game/GameView.kt` | `SurfaceView` subclass, `SurfaceHolder.Callback`, touch collection, loop lifecycle. |
| `pong-game/app/src/main/kotlin/com/aigamestudio/pong/game/GameLoop.kt` | Dedicated game-loop thread using the `PROJECT_CONTEXT_ANDROID.md` §5 skeleton. |
| `pong-game/app/src/main/kotlin/com/aigamestudio/pong/game/GameState.kt` | `GameState`, `GamePhase`, `Side`, `InputState`; pure Kotlin. |
| `pong-game/app/src/main/kotlin/com/aigamestudio/pong/game/GameEngine.kt` | Pure `newMatch()` and `update(state, input, dt)`: paddles, substeps, collisions, scoring, rounds. |
| `pong-game/app/src/main/kotlin/com/aigamestudio/pong/game/GameRenderer.kt` | Canvas rendering: viewport, background, center line, paddles, ball, seven-segment score. |
| `pong-game/app/src/main/kotlin/com/aigamestudio/pong/game/InputMapper.kt` | Pure `PointerSample` → `InputState` mapping; highest pointer ID per side wins. |
| `pong-game/app/src/main/kotlin/com/aigamestudio/pong/game/Balancing.kt` | Every tunable constant from section 7; the only source of gameplay numbers. |
| `pong-game/app/src/main/kotlin/com/aigamestudio/pong/game/entities/Paddle.kt` | `Paddle` data class. |
| `pong-game/app/src/main/kotlin/com/aigamestudio/pong/game/entities/Ball.kt` | `Ball` data class. |
| `pong-game/app/src/main/kotlin/com/aigamestudio/pong/game/entities/Scoreboard.kt` | `Scoreboard` data class. |
| `pong-game/app/src/main/kotlin/com/aigamestudio/pong/viewmodel/GameViewModel.kt` | `MutableStateFlow<GameState>` initialized by `newMatch()`, `StateFlow`, `setInput`, `tick`. |
| `pong-game/app/src/main/res/values/strings.xml` | All user-facing strings. |
| `pong-game/app/src/main/res/values/colors.xml` | Background, foreground, center-line, letterbox colors. |
| `pong-game/app/src/main/res/values/themes.xml` | `Theme.Pong`: black window and system bars, no action bar. |

Unit tests live at `pong-game/app/src/test/kotlin/com/aigamestudio/pong/`;
instrumented Compose tests at
`pong-game/app/src/androidTest/kotlin/com/aigamestudio/pong/`. Both are
Tester-owned. Intentionally omitted: `ui/SettingsScreen.kt`,
`data/ScoreRepository.kt`, `data/SettingsRepository.kt`,
`audio/SoundManager.kt`, and all `res/drawable/`, `res/raw/`, and
`res/mipmap-*/` assets (section 9). `GameView` wires the loop so `onUpdate` calls
`GameViewModel.tick(dt)` and `onRender` passes `GameViewModel.state.value` to
`GameRenderer.render(canvas, state, canvas.width, canvas.height)`.

**Libraries:** Compose BOM 2026.09.00 (`ui`, `ui-tooling-preview`, `material3`;
debug `ui-tooling`, `ui-test-manifest`; androidTest `ui-test-junit4`),
activity-compose 1.13.0, navigation-compose 2.10.2, lifecycle compose 2.11.1,
core-ktx 1.19.1, coroutines 1.11.0; JUnit Jupiter/Vintage 5.14.5, Platform
1.14.5, kotlin-test-junit5 2.2.10, MockK 1.14.13, Robolectric 4.18.1, test.ext:junit
1.3.0, runner 1.7.0, Espresso 3.7.0. No ads, Room, or DataStore.

**Gradle:** `settings.gradle.kts` uses `google()`, `mavenCentral()`, and
`gradlePluginPortal()` with `FAIL_ON_PROJECT_REPOS`; `app/build.gradle.kts` sets
namespace/applicationId `com.aigamestudio.pong`, `compileSdk = 37`,
`minSdk = 26`, `targetSdk = 37`, `buildToolsVersion = "36.0.0"`, Compose enabled,
and Java 17 compatibility. JVM tests use `useJUnitPlatform()` and
`isIncludeAndroidResources = true`; do not add the Mannodermaus plugin.
`gradle.properties` sets AndroidX, non-transitive R, official Kotlin style, and
`-Xmx2048m`; `local.properties` sets the SDK path. No permissions are declared.

---

## 6. Assets required

- **No bitmap assets.** No PNG, WebP, JPG, or vector sprite files; every visual
  is a colored rectangle or circle on `Canvas`.
- **No sounds.** No `res/raw/`, `SoundPool`, `MediaPlayer`, or `SoundManager`.
- **No fonts.** Compose uses the platform sans-serif; the scoreboard uses
  seven-segment rectangles, not text.
- **No custom launcher icon.** Use `@android:drawable/sym_def_app_icon`; no
  `mipmap` assets.

Colors (`res/values/colors.xml`):

| Resource | ARGB | Used by |
|---|---|---|
| `pong_background` | `#FF000000` | Field and Compose screen background. |
| `pong_letterbox` | `#FF000000` | Bars outside the scaled field. |
| `pong_foreground` | `#FFFFFFFF` | Paddles, ball, score digits, Compose text/buttons. |
| `pong_center_line` | `#FF444444` | Dashed center line. |

### Render contract (mandatory)

Every section 4 entity has exactly one row. A missing row is a spec bug; a row
whose pixels do not appear is a Developer bug.

| Entity | Canvas draw call | Constants read |
|---|---|---|
| Paddle (left and right) | `canvas.drawRect(left, top, right, bottom, foregroundPaint)` for `(paddle.x, paddle.y, paddle.x + paddle.width, paddle.y + paddle.height)`, viewport-transformed | `PADDLE_WIDTH`, `PADDLE_HEIGHT`, `PADDLE_MARGIN`; `GameState.leftPaddle` / `rightPaddle` |
| Ball | `canvas.drawCircle(ball.x, ball.y, ball.radius, foregroundPaint)`, viewport-transformed | `BALL_RADIUS`; `GameState.ball` |
| Scoreboard | `canvas.drawRect(...)` once per lit segment of each digit, `foregroundPaint` | `SCORE_DIGIT_W`, `SCORE_DIGIT_H`, `SCORE_SEGMENT_THICKNESS`, `SCORE_DIGIT_GAP`, `SCORE_TOP_MARGIN`, `SCORE_CENTER_GAP` |

Static decoration, not part of T-RENDER: fill the canvas with `pong_letterbox`;
fill the field with `pong_background`; draw a dashed vertical center line at
`x = FIELD_WIDTH / 2` using `CENTER_LINE_WIDTH`, `CENTER_LINE_DASH`, and
`CENTER_LINE_GAP`.

### Viewport and painting

`GameRenderer.render(canvas, state, canvasWidth, canvasHeight)` fills the canvas
with `pong_letterbox`, computes
`scale = min(canvasWidth / FIELD_WIDTH, canvasHeight / FIELD_HEIGHT)` and the
centering offsets, then `save()`/`translate()`/`scale()`/`clipRect()` draws
background, center line, scoreboard, paddles, and ball before `restore()`. It
reuses `Paint` objects and allocates no `Paint`, `Bitmap`, or per-frame
collections inside `render`. `RenderColors` is populated once from `colors.xml`.

### Seven-segment score digits

Each cell is `SCORE_DIGIT_W` by `SCORE_DIGIT_H`, drawn from the standard segments
(a top, b upper-right, c lower-right, d bottom, e lower-left, f upper-left, g
middle) as filled rectangles of `SCORE_SEGMENT_THICKNESS`.

| Digit | Segments | Digit | Segments |
|---|---|---|---|
| 0 | a, b, c, d, e, f | 5 | a, f, g, c, d |
| 1 | b, c | 6 | a, f, g, e, c, d |
| 2 | a, b, g, e, d | 7 | a, b, c |
| 3 | a, b, g, c, d | 8 | a, b, c, d, e, f, g |
| 4 | f, g, b, c | 9 | a, b, c, d, f, g |

`GameRenderer` exposes a pure `internal fun digitMask(digit: Int): Int` for
`0..9`, testable without a `Canvas`. The left score is right-aligned ending at
`FIELD_WIDTH / 2 - SCORE_CENTER_GAP / 2`; the right score is left-aligned starting
at `FIELD_WIDTH / 2 + SCORE_CENTER_GAP / 2`. A two-digit score adds a cell
separated by `SCORE_DIGIT_GAP`; digit tops sit `SCORE_TOP_MARGIN` below the field
top.

---

## 7. Balancing parameters

All values are `const val` (or a `val` for the angle array) in `Balancing.kt`;
no magic numbers may appear in the engine or renderer.

| Constant | Value | Unit | Notes |
|---|---|---|---|
| `FIELD_WIDTH` | 1000 | world units | Playfield width. |
| `FIELD_HEIGHT` | 600 | world units | Playfield height. |
| `TARGET_FPS` | 60 | frames/s | Design target; `lockCanvas` paces the loop. |
| `MAX_FRAME_DELTA_S` | 0.05 | seconds | Cap applied by the loop and engine. |
| `BALL_SUBSTEP_DISTANCE` | 5 | world units | Maximum ball travel per substep. |
| `ROUND_DELAY_S` | 0.8 | seconds | Match-start and post-point pause. |
| `SCORE_TO_WIN` | 11 | points | First to 11; no win-by-two. |
| `PADDLE_WIDTH` | 16 | world units | Paddle thickness. |
| `PADDLE_HEIGHT` | 100 | world units | Paddle length. |
| `PADDLE_MARGIN` | 32 | world units | Side wall to paddle's outer edge. |
| `PADDLE_SPEED` | 520 | world units/s | Speed while a direction is held. |
| `BALL_RADIUS` | 10 | world units | Drawn diameter 20. |
| `BALL_START_SPEED` | 420 | world units/s | Serve and initial speed. |
| `BALL_SPEEDUP_PER_HIT` | 1.05 | multiplier | Applied on every paddle hit. |
| `BALL_MAX_SPEED` | 900 | world units/s | Hard cap. |
| `MAX_BOUNCE_ANGLE_DEG` | 50 | degrees | Maximum outgoing angle from horizontal. |
| `SERVE_ANGLES_DEG` | `[0, -20, +20, -10, +10]` | degrees | Deterministic serve table. |
| `SCORE_DIGIT_W` | 40 | world units | Digit cell width. |
| `SCORE_DIGIT_H` | 72 | world units | Digit cell height. |
| `SCORE_SEGMENT_THICKNESS` | 8 | world units | Segment thickness. |
| `SCORE_DIGIT_GAP` | 12 | world units | Gap between the two digits. |
| `SCORE_TOP_MARGIN` | 40 | world units | Field top to digit tops. |
| `SCORE_CENTER_GAP` | 60 | world units | Gap between the two score blocks. |
| `CENTER_LINE_WIDTH` | 4 | world units | Center-line width. |
| `CENTER_LINE_DASH` | 18 | world units | Dash length. |
| `CENTER_LINE_GAP` | 18 | world units | Gap between dashes. |

Derived positions: left paddle `x = 32`, right `x = 952`, both spawn at
`y = 250`, clamp `0..500`. Serve index is
`(scoreboard.left + scoreboard.right) % 5`; a positive angle points downward and
the horizontal sign comes from `serveToward`.

---

## 8. Acceptance criteria

AC-01 through AC-09 are automatable; AC-10 and AC-11 are manual.

1. **AC-01 — Two-player hold-up/down input.** In a fresh match, two `0.05 s`
   ticks with `InputState(leftUp = true)` move `leftPaddle.y` up by
   `PADDLE_SPEED * 0.1 = 52` units (clamped at 0) and leave `rightPaddle.y`
   unchanged. `InputState(rightDown = true)` moves only the right paddle down.
   Holding a direction for 2 s stops exactly at `y = 0` or `y = 500`; both
   directions true produces zero movement.
2. **AC-02 — Touch-to-input mapping.** On a 1000×600 view, pointers at
   `(100, 100)` and `(900, 500)` map to
   `InputState(leftUp = true, leftDown = false, rightUp = false, rightDown = true)`.
   Releasing the first pointer clears the left direction and leaves the right
   active; `(100, 500)` moves only the left paddle down. The highest pointer ID
   on a side wins when multiple pointers are on that side.
3. **AC-03 — Top and bottom wall bounce.** A ball at `(500, 11)`, `radius = 10`,
   `velocityX = 120`, `velocityY = -300`, advanced by `0.05 s`, ends with
   `ball.y >= 10`, `velocityY > 0`, and `velocityX = 120`. The mirrored case at
   `y = 589`, `velocityY = +300` ends with `ball.y <= 590`, `velocityY < 0`, and
   unchanged `velocityX`.
4. **AC-04 — Paddle bounce without tunneling.** A ball moving left at 420 units/s
   hitting the left paddle at normalized offset `+0.5` leaves with
   `velocityX > 0`, speed `441` units/s (within 0.01), angle `+25°` from
   horizontal, and center at least `paddle.right + BALL_RADIUS`. A hit that would
   exceed `BALL_MAX_SPEED` gives exactly 900 units/s. A ball at 900 units/s
   advanced by `0.05 s` still contacts the paddle and never appears behind it.
5. **AC-05 — Scoring when the ball passes a paddle.** A ball with
   `ball.x - BALL_RADIUS > FIELD_WIDTH` increments `scoreboard.left` by 1, centers
   the ball at `(500, 300)` with zero velocity, sets `phase = ROUND_DELAY`, and
   sets `serveToward = RIGHT`. The mirrored left-edge case increments
   `scoreboard.right` and sets `serveToward = LEFT`. One update scores at most one
   point.
6. **AC-06 — New round starts from center.** After a point, sixteen `0.05 s`
   ticks (`0.8 s` total) set `phase = PLAYING`, place the ball at `(500, 300)`
   with speed `420`, and send it toward the conceding player at
   `SERVE_ANGLES_DEG[(left + right) % 5]`. Exactly one serve occurs; later ticks
   integrate the ball.
7. **AC-07 — Game over at SCORE_TO_WIN.** From 10–9, a Player 1 point sets
   `scoreboard.left = 11`, `phase = GAME_OVER`, and `winner = LEFT` in the same
   update; no later update changes score or phase. `GameScreen` navigates to
   `GameOverScreen` within one frame, which shows the winner and final `11–9`
   score.
8. **AC-08 — Render contract: every entity visible.** Rendering paddles at spawn,
   the ball at center, and an `11–7` scoreboard to a 1000×600 `Bitmap` through
   `GameRenderer` yields `pong_foreground` pixels at both paddle interiors, the
   ball center, and every lit score segment; the field is `pong_background` and
   the center line is `pong_center_line`. Every section 4 entity has visible
   pixels; 0–9 render one digit, 10–11 render two.
9. **AC-09 — Menu advances by exactly one item per press.** `GameOverScreen`
   has two items in order `PLAY AGAIN`, `MENU`. One D-pad DOWN event moves
   selection 0→1; a second DOWN keeps it at 1; an event with
   `nativeKeyEvent.repeatCount > 0` does not move it; one ENTER invokes the
   selected action exactly once. `MenuScreen` has one item, `PLAY`; UP/DOWN never
   change it, and one activation starts exactly one game.
10. **AC-10 — Frame rate.** On a Pixel 5 emulator running API 37, or a physical
    device running API 26+, gameplay holds at least 55 FPS over a 10-second
    rally, verified by the manual playtest plan.
11. **AC-11 — Pause and resume.** Backgrounding stops the game loop;
    foregrounding resumes without a crash and without applying a step larger
    than `MAX_FRAME_DELTA_S`. Paddles, ball, and score are unchanged across the
    pause, verified by the manual plan.

---

## 9. Non-goals

- **No network, online multiplayer, or AI opponent.** Only two local human
  players on one device.
- **No ads, in-app purchases, analytics, or tracking.** No Google Mobile Ads SDK,
  no `INTERNET` permission, no advertising ID.
- **No settings screen.** `SettingsScreen.kt`, `SettingsRepository.kt`, and any
  settings route are omitted; difficulty, sound toggles, and remapping are out of
  scope.
- **No sound or music.** No `SoundPool`, `MediaPlayer`, `SoundManager`, or
  `res/raw/`; SFX are an explicit non-goal.
- **No bitmap assets, sprites, or custom fonts.** All visuals are Canvas
  rectangles, circles, and seven-segment digits; no launcher icon assets.
- **No persistence, high scores, or leaderboard.** The final score exists only in
  navigation arguments; process death discards the match, and `ScoreRepository`
  is omitted.
- **No extra modes, menus, or controls.** One mode (first to 11, no win-by-two);
  `MenuScreen` has one item, `GameOverScreen` has two; input is hold-up/hold-down
  zones only, not drag-to-position.
- **No localization beyond English, no process-death resume, no portrait mode.**
  Strings live in `strings.xml`, but only English is delivered; the activity is
  landscape-locked.

---

## 10. Risks & open questions

### Toolchain deviation from the studio context (must be recorded)

`PROJECT_CONTEXT_ANDROID.md` §2 says `compileSdk = 34` and `targetSdk = 34`. The
installed SDK is **API 37 (`android-37.0`, Android 17)**, not API 34; the API 34
platform is not installed. This spec mandates:

| Item | Studio context says | This run requires |
|---|---|---|
| Android SDK platform | API 34 | **API 37 (`android-37.0`, Android 17)** |
| `compileSdk` | 34 | **37** |
| `targetSdk` | 34 | **37** |
| `minSdk` | 26 | **26** |
| Build-tools | not specified | **36.0.0** (installed) |
| JDK | not specified | **21** (Temurin 21.0.13) |
| Gradle | 8.x | **9.9.1** |
| AGP | not specified | **9.3.3** |
| Kotlin | 1.9+ | **2.2.10** (AGP built-in Kotlin) |

Do not downgrade `compileSdk` or `targetSdk` to 34 and do not install API 34. If
AGP reports an unsupported compile SDK, stop and return to the Architect rather
than changing the values.

### Build decisions the Developer must apply

- **AGP 9 built-in Kotlin.** Apply only `com.android.application` and
  `org.jetbrains.kotlin.plugin.compose` (2.2.10). Do **not** apply
  `org.jetbrains.kotlin.android`; it conflicts with AGP's built-in `kotlin`
  extension. Do not use `android.kotlinOptions`; use `kotlin.compilerOptions` if
  needed and rely on `compileOptions` for the JVM target.
- **Gradle wrapper.** No `gradle` is on `PATH`. Generate the wrapper once with the
  cached Gradle 9.9.1 distribution under
  `~/.gradle/wrapper/dists/gradle-9.9.1-bin/`, then use `./gradlew`. Pin
  `distributionUrl` to `https\://services.gradle.org/distributions/gradle-9.9.1-bin.zip`.
- **SDK location.** `ANDROID_HOME` is empty. Create the gitignored
  `pong-game/local.properties` with
  `sdk.dir=C\:\\Users\\borim\\AppData\\Local\\Android\\Sdk`.
- **First-build network.** Gradle 9.9.1, AGP 9.3.3, and KGP 2.2.10 are cached;
  Compose and Navigation artifacts are not. The first `assembleDebug` downloads
  them. Network is available; if offline resolution fails, report it and do not
  substitute older versions silently.
- **Pin `buildToolsVersion = "36.0.0"`.** Do not let the build download another
  build-tools package.
- **JUnit Platform.** Use
  `tasks.withType<Test>().configureEach { useJUnitPlatform() }` with Jupiter
  5.14.5 and Vintage 5.14.5; do not add the Mannodermaus `android-junit5` plugin.
  Robolectric tests use `@RunWith(AndroidJUnit4::class)` and run through Vintage;
  use `@Config(sdk = [34])` (Robolectric supplies its own android-all jar).
- **No `INTERNET` permission.** Declare none; do not add ads or analytics.
- **Deterministic serves and testable rendering.** Select angles from
  `SERVE_ANGLES_DEG`, never `Random`. Keep `digitMask(digit: Int)` pure and expose
  `GameRenderer.render(canvas, state, width, height)` so the Tester can render to
  a `Bitmap`-backed `Canvas` and inspect pixels.
- **No `GameState` in navigation arguments.** Pass only `winner`
  (`LEFT`/`RIGHT`), `left`, and `right`; do not require `kotlin-parcelize`.
- **No persistence means no saved instance state.** Process death returns to
  `MenuScreen`; this is accepted. On large screens Android may ignore the
  orientation lock; the letterboxed field still renders correctly, and adaptive
  layout is out of scope.
