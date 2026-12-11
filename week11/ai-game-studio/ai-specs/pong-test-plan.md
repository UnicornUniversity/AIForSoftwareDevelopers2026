# Pong — Manual Test Plan

Manual playtest for **Pong** (Android, package `com.aigamestudio.pong`), targeting
the acceptance criteria in `ai-specs/pong-spec.md` §8. Criteria AC-01 through AC-09
are automated by JUnit 5 / Robolectric / Compose tests; AC-10 and AC-11 are manual
and are specified below. Supplemental exploratory cases follow them.

## Environments

- **Primary:** Pixel 5 emulator, API 37, landscape (`sensorLandscape` lock).
- **Secondary:** physical Android device running API 26+ (Android 8+), any screen
  size/shape, landscape.

## Setup

1. From `pong-game/`, build and install the debug app:
   ```bash
   ./gradlew installDebug
   ```
2. Launch **Pong** from the home screen / app drawer.
3. Have two people available for the two-player cases. The device is held in
   landscape; Player 1 owns the left half of the screen and Player 2 the right half.

## Test cases

### M-01 — First launch (cold start)
Steps: cold-launch the app.
Expected: the `MenuScreen` appears within 2 seconds, showing the title `PONG`, the
two-player control hint, and exactly one actionable item, `PLAY`. No crash and no
logcat `FATAL EXCEPTION`.

### M-02 — Full match to game over, then PLAY AGAIN and MENU
Steps: `PLAY` → play until one player reaches 11 points → on `GameOverScreen`, press
`PLAY AGAIN`; repeat a match and this time press `MENU`.
Expected: the live score increments as points are scored; at 11 the game stops and
`GameScreen` navigates to `GameOverScreen` within one frame. The screen shows
`PLAYER 1 WINS` / `PLAYER 2 WINS` and `Final score <left> - <right>` (e.g. `11 - 9`).
`PLAY AGAIN` starts a fresh 0–0 match; `MENU` returns to `MenuScreen`. System back on
`GameOverScreen` behaves as `MENU`; system back on `GameScreen` returns to the menu.

### M-03 — Two players track simultaneously (touch feel)
Steps: both players hold a direction at the same time; release one finger while the
other stays down; place a second finger on the same half of the screen.
Expected: each paddle responds only to its own half; releasing one player's finger
stops only that paddle; the highest pointer id on a half wins when two fingers share
it (no jump to the older finger). Paddles clamp cleanly at the top and bottom and do
not stick or overshoot.

### M-04 — Frame rate (AC-10)
Steps: start a rally that lasts at least 10 seconds (deliberately return the ball a
few times), and observe the motion.
Expected: gameplay holds at least **55 FPS** over the 10-second rally on the Pixel 5
emulator API 37 (or a physical device on API 26+). Motion is smooth, with no visible
stutter, tearing, or frame-time spikes as the ball speeds up. If a profiler is
available, the average frame time stays under ~18 ms.

### M-05 — Pause and resume (AC-11)
Steps: mid-rally, send the app to the background (Home / Recents), wait several
seconds, then bring it back to the foreground. Repeat by rotating the device through
both landscape orientations if the build permits.
Expected: backgrounding stops the game loop (no CPU spin, no progress while hidden);
foregrounding resumes without a crash. No single update applies a step larger than
`MAX_FRAME_DELTA_S` (0.05 s), so the ball does not teleport across the field. Paddle
positions, ball position, and score are unchanged across the pause.

### M-06 — D-pad selection and key repeat on GameOverScreen (AC-09 repeat branch)
Steps: on `GameOverScreen`, use a D-pad / keyboard (or `adb shell input keyevent`):
press DOWN once, then hold DOWN for several seconds (auto-repeat), then press ENTER;
repeat once more after holding DOWN.
Expected: the first DOWN moves the highlight from `PLAY AGAIN` to `MENU`; the held
DOWN does not keep changing the selection and never leaves the bottom item (selection
is clamped 0..1). One ENTER invokes the highlighted action exactly once — no double
navigation. Holding UP similarly clamps at `PLAY AGAIN`.

> Rationale: the Compose key-injection API cannot synthesise a `KeyEvent` with
> `repeatCount > 0`, so this branch of AC-09 is verified here. The DOWN/ENTER and
> clamp behaviour is also covered by the instrumented `GameOverScreenTest`.

### M-07 — Landscape lock and letterboxing
Steps: launch, rotate the device, and (if possible) run on a tablet or in a
multi-window/freeform window.
Expected: the activity stays in landscape (on devices where the OS honours the lock;
Android 16+ large screens may ignore it). On any viewport aspect ratio the 1000×600
field stays fully visible and centred, with black letterbox bars and no stretched or
clipped paddles, ball, score digits, or centre line.

### M-08 — No sound, ads, or network
Steps: play a full match with device audio on and network off.
Expected: the game is complete and fully playable with no network. There are no
sounds, music, ads, permissions prompts, or analytics traffic. All feedback is
visual.

## Automated test inventory

Run with:
```bash
cd pong-game
./gradlew test lint                              # JVM / Robolectric suite
./gradlew :app:compileDebugAndroidTestKotlin     # instrumented tests compile
# Instrumented tests need a device/emulator:
./gradlew connectedDebugAndroidTest
```

| Suite | Location | Notes |
|---|---|---|
| `GameEngineTest` (17) | `app/src/test/.../GameEngineTest.kt` | Deterministic fixed-`dt` engine tests: AC-01, AC-03, AC-04, AC-05, AC-06, AC-07, new-match invariants. |
| `InputMapperTest` (7) | `app/src/test/.../InputMapperTest.kt` | AC-02: pointer zones, release, highest-id-wins, Float/Int overloads. |
| `GameRendererDigitMaskTest` (11) | `app/src/test/.../GameRendererDigitMaskTest.kt` | AC-08 support: seven-segment masks for 0–9 and out-of-range. |
| `GameRendererRenderTest` (3) | `app/src/test/.../GameRendererRenderTest.kt` | AC-08: renders to a `Bitmap`-backed `Canvas` under Robolectric `@GraphicsMode(NATIVE)`, `@Config(sdk=[34])`; checks paddle/ball/field/centre-line/segment pixels and one-vs-two-digit rendering. |
| `GameOverScreenTest` (5) | `app/src/androidTest/.../GameOverScreenTest.kt` | AC-09: item order, winner/final score, DOWN/ENTER selection, clamp, click. |
| `MenuScreenTest` (3) | `app/src/androidTest/.../MenuScreenTest.kt` | AC-09: single PLAY item, vertical keys do nothing, one activation. |
| `PongNavigationTest` (3) | `app/src/androidTest/.../PongNavigationTest.kt` | Menu → Game, GameOver → PLAY AGAIN, GameOver → MENU. Gameplay is stubbed; engine behaviour is unit-tested. |

## Acceptance-criterion → test mapping

| AC # | Statement | Coverage |
|---|---|---|
| AC-01 | Two-player hold-up/down input. In a fresh match, two `0.05 s` ticks with `InputState(leftUp = true)` move `leftPaddle.y` up by `PADDLE_SPEED * 0.1 = 52` units (clamped at 0) and leave `rightPaddle.y` unchanged. `InputState(rightDown = true)` moves only the right paddle down. Holding a direction for 2 s stops exactly at `y = 0` or `y = 500`; both directions true produces zero movement. | `GameEngineTest.AC-01 two ticks of leftUp...`, `...rightDown...`, `...holding up for two seconds...`, `...holding down for two seconds...`, `...up and down held together...` |
| AC-02 | Touch-to-input mapping. On a 1000×600 view, pointers at `(100, 100)` and `(900, 500)` map to `InputState(leftUp = true, leftDown = false, rightUp = false, rightDown = true)`. Releasing the first pointer clears the left direction and leaves the right active; `(100, 500)` moves only the left paddle down. The highest pointer ID on a side wins when multiple pointers are on that side. | `InputMapperTest` (7 tests: zones, release, left-down, highest-id left/right, Float/Int overloads, empty) |
| AC-03 | Top and bottom wall bounce. A ball at `(500, 11)`, `radius = 10`, `velocityX = 120`, `velocityY = -300`, advanced by `0.05 s`, ends with `ball.y >= 10`, `velocityY > 0`, and `velocityX = 120`. The mirrored case at `y = 589`, `velocityY = +300` ends with `ball.y <= 590`, `velocityY < 0`, and unchanged `velocityX`. | `GameEngineTest.AC-03 ball reflects off the top wall...`, `...mirrored bottom wall bounce...` |
| AC-04 | Paddle bounce without tunneling. A ball moving left at 420 units/s hitting the left paddle at normalized offset `+0.5` leaves with `velocityX > 0`, speed `441` units/s (within 0.01), angle `+25°` from horizontal, and center at least `paddle.right + BALL_RADIUS`. A hit that would exceed `BALL_MAX_SPEED` gives exactly 900 units/s. A ball at 900 units/s advanced by `0.05 s` still contacts the paddle and never appears behind it. | `GameEngineTest.AC-04 left paddle hit at offset plus zero point five...`, `...never exceeds the maximum ball speed`, `...max-speed ball still contacts the paddle...` |
| AC-05 | Scoring when the ball passes a paddle. A ball with `ball.x - BALL_RADIUS > FIELD_WIDTH` increments `scoreboard.left` by 1, centers the ball at `(500, 300)` with zero velocity, sets `phase = ROUND_DELAY`, and sets `serveToward = RIGHT`. The mirrored left-edge case increments `scoreboard.right` and sets `serveToward = LEFT`. One update scores at most one point. | `GameEngineTest.AC-05 ball past the right edge...`, `...mirrored ball past the left edge...`, `...one update scores at most one point` |
| AC-06 | New round starts from center. After a point, sixteen `0.05 s` ticks (`0.8 s` total) set `phase = PLAYING`, place the ball at `(500, 300)` with speed `420`, and send it toward the conceding player at `SERVE_ANGLES_DEG[(left + right) % 5]`. Exactly one serve occurs; later ticks integrate the ball. | `GameEngineTest.AC-06 exactly sixteen ticks after a point...`, `AC-06 exactly one serve occurs...` |
| AC-07 | Game over at SCORE_TO_WIN. From 10–9, a Player 1 point sets `scoreboard.left = 11`, `phase = GAME_OVER`, and `winner = LEFT` in the same update; no later update changes score or phase. `GameScreen` navigates to `GameOverScreen` within one frame, which shows the winner and final `11–9` score. | Engine: `GameEngineTest.AC-07 a point at ten nine wins...`. UI: `GameOverScreenTest.showsWinnerFinalScoreAndBothItemsInOrder` (winner + `Final score 11 - 9`), `PongNavigationTest.playAgainOpensTheGameScreen` (GameOver navigation). |
| AC-08 | Render contract: every entity visible. Rendering paddles at spawn, the ball at center, and an `11–7` scoreboard to a 1000×600 `Bitmap` through `GameRenderer` yields `pong_foreground` pixels at both paddle interiors, the ball center, and every lit score segment; the field is `pong_background` and the center line is `pong_center_line`. Every section 4 entity has visible pixels; 0–9 render one digit, 10–11 render two. | `GameRendererRenderTest` (3 tests: paddle/ball/field/centre-line colours; every lit segment of 11 and 7; one digit vs two digits) + `GameRendererDigitMaskTest` (11 tests) |
| AC-09 | Menu advances by exactly one item per press. `GameOverScreen` has two items in order `PLAY AGAIN`, `MENU`. One D-pad DOWN event moves selection 0→1; a second DOWN keeps it at 1; an event with `nativeKeyEvent.repeatCount > 0` does not move it; one ENTER invokes the selected action exactly once. `MenuScreen` has one item, `PLAY`; UP/DOWN never change it, and one activation starts exactly one game. | `GameOverScreenTest` (5) and `MenuScreenTest` (3); the `repeatCount > 0` branch is additionally verified by **M-06** because Compose key injection cannot set a repeat count. |
| AC-10 | Frame rate. On a Pixel 5 emulator running API 37, or a physical device running API 26+, gameplay holds at least 55 FPS over a 10-second rally, verified by the manual playtest plan. | **M-04** (manual) |
| AC-11 | Pause and resume. Backgrounding stops the game loop; foregrounding resumes without a crash and without applying a step larger than `MAX_FRAME_DELTA_S`. Paddles, ball, and score are unchanged across the pause, verified by the manual plan. | **M-05** (manual) |

**Coverage:** 11 of 11 acceptance criteria mapped. Automated: AC-01 through AC-09.
Manual: AC-10 and AC-11 (plus the AC-09 key-repeat sub-check in M-06). Supplemental
exploratory: M-01, M-02, M-03, M-07, M-08.
