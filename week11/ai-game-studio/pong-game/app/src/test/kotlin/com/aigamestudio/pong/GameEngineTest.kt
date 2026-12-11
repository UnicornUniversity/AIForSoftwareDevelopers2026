package com.aigamestudio.pong

import com.aigamestudio.pong.game.BALL_MAX_SPEED
import com.aigamestudio.pong.game.BALL_RADIUS
import com.aigamestudio.pong.game.BALL_START_SPEED
import com.aigamestudio.pong.game.FIELD_HEIGHT
import com.aigamestudio.pong.game.FIELD_WIDTH
import com.aigamestudio.pong.game.GameEngine
import com.aigamestudio.pong.game.GamePhase
import com.aigamestudio.pong.game.GameState
import com.aigamestudio.pong.game.InputState
import com.aigamestudio.pong.game.PADDLE_HEIGHT
import com.aigamestudio.pong.game.PADDLE_SPEED
import com.aigamestudio.pong.game.ROUND_DELAY_S
import com.aigamestudio.pong.game.SCORE_TO_WIN
import com.aigamestudio.pong.game.Side
import com.aigamestudio.pong.game.entities.Ball
import com.aigamestudio.pong.game.entities.Scoreboard
import kotlin.math.atan2
import kotlin.math.hypot
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertNotEquals
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test

/**
 * Engine-level acceptance tests for the Pong specification (section 8).
 *
 * Every tick uses a fixed `dt`; nothing here reads the clock, so the suite is
 * deterministic. World-state fixtures are built directly from spec section 4
 * rather than through a rendered view.
 */
class GameEngineTest {

    private fun playing(
        ball: Ball,
        scoreboard: Scoreboard = Scoreboard(0, 0),
        serveToward: Side = Side.RIGHT,
    ): GameState = GameEngine.newMatch().copy(
        phase = GamePhase.PLAYING,
        ball = ball,
        scoreboard = scoreboard,
        serveToward = serveToward,
        roundDelayRemaining = 0f,
    )

    // ---------------------------------------------------------------- AC-01

    @Test
    fun `AC-01 two ticks of leftUp move the left paddle up exactly 52 units`() {
        val start = GameEngine.newMatch()
        var state = start
        repeat(2) { state = GameEngine.update(state, InputState(leftUp = true), 0.05f) }

        assertEquals(52f, PADDLE_SPEED * 0.1f, 1e-6f)
        assertEquals(start.leftPaddle.y - 52f, state.leftPaddle.y, 0.001f)
        assertEquals(start.rightPaddle.y, state.rightPaddle.y, 0.001f)
    }

    @Test
    fun `AC-01 rightDown moves only the right paddle down`() {
        val start = GameEngine.newMatch()
        var state = start
        repeat(2) { state = GameEngine.update(state, InputState(rightDown = true), 0.05f) }

        assertEquals(start.rightPaddle.y + 52f, state.rightPaddle.y, 0.001f)
        assertEquals(start.leftPaddle.y, state.leftPaddle.y, 0.001f)
    }

    @Test
    fun `AC-01 holding up for two seconds clamps exactly at y zero`() {
        var state = GameEngine.newMatch()
        repeat(40) { state = GameEngine.update(state, InputState(leftUp = true), 0.05f) }

        assertEquals(0f, state.leftPaddle.y, 0f)
    }

    @Test
    fun `AC-01 holding down for two seconds clamps exactly at y five hundred`() {
        var state = GameEngine.newMatch()
        repeat(40) { state = GameEngine.update(state, InputState(rightDown = true), 0.05f) }

        assertEquals((FIELD_HEIGHT - PADDLE_HEIGHT).toFloat(), state.rightPaddle.y, 0f)
    }

    @Test
    fun `AC-01 up and down held together produce no movement`() {
        val start = GameEngine.newMatch()
        val state = GameEngine.update(
            start,
            InputState(leftUp = true, leftDown = true),
            0.05f,
        )

        assertEquals(start.leftPaddle.y, state.leftPaddle.y, 0f)
    }

    // ---------------------------------------------------------------- AC-03

    @Test
    fun `AC-03 ball reflects off the top wall and keeps its horizontal velocity`() {
        val state = playing(Ball(x = 500f, y = 11f, radius = BALL_RADIUS, velocityX = 120f, velocityY = -300f))

        val result = GameEngine.update(state, InputState(), 0.05f)

        assertTrue(result.ball.y >= BALL_RADIUS, "ball.y=${result.ball.y} should be at or below the radius")
        assertTrue(result.ball.velocityY > 0f, "vertical velocity must point down after a top bounce")
        assertEquals(120f, result.ball.velocityX, 0f)
    }

    @Test
    fun `AC-03 mirrored bottom wall bounce points upward and keeps horizontal velocity`() {
        val state = playing(Ball(x = 500f, y = 589f, radius = BALL_RADIUS, velocityX = 120f, velocityY = 300f))

        val result = GameEngine.update(state, InputState(), 0.05f)

        assertTrue(
            result.ball.y <= FIELD_HEIGHT - BALL_RADIUS,
            "ball.y=${result.ball.y} should stay above the bottom edge",
        )
        assertTrue(result.ball.velocityY < 0f, "vertical velocity must point up after a bottom bounce")
        assertEquals(120f, result.ball.velocityX, 0f)
    }

    // ---------------------------------------------------------------- AC-04

    @Test
    fun `AC-04 left paddle hit at offset plus zero point five leaves at 25 degrees and 441 speed`() {
        val state = playing(Ball(x = 55f, y = 325f, radius = BALL_RADIUS, velocityX = -420f, velocityY = 0f))

        val result = GameEngine.update(state, InputState(), 0.05f)
        val vx = result.ball.velocityX
        val vy = result.ball.velocityY
        val speed = hypot(vx, vy)

        assertTrue(vx > 0f, "the ball must travel right after hitting the left paddle")
        assertEquals(441f, speed, 0.01f)
        val angleDeg = Math.toDegrees(atan2(vy.toDouble(), vx.toDouble()))
        assertEquals(25.0, angleDeg, 0.01)

        val paddle = result.leftPaddle
        assertTrue(
            result.ball.x >= paddle.x + paddle.width + BALL_RADIUS - 0.001f,
            "ball center ${result.ball.x} must sit clear of paddle.right + radius",
        )
    }

    @Test
    fun `AC-04 a paddle hit never exceeds the maximum ball speed`() {
        val state = playing(Ball(x = 60f, y = 300f, radius = BALL_RADIUS, velocityX = -900f, velocityY = 0f))

        val result = GameEngine.update(state, InputState(), 0.05f)
        val speed = hypot(result.ball.velocityX, result.ball.velocityY)

        assertEquals(900f, BALL_MAX_SPEED, 0f)
        assertEquals(900f, speed, 0.001f)
    }

    @Test
    fun `AC-04 a max-speed ball still contacts the paddle instead of tunneling`() {
        val state = playing(Ball(x = 100f, y = 325f, radius = BALL_RADIUS, velocityX = -900f, velocityY = 0f))

        val result = GameEngine.update(state, InputState(), 0.05f)
        val paddle = result.leftPaddle
        val paddleRightEdge = paddle.x + paddle.width

        assertTrue(result.ball.velocityX > 0f, "the ball must have bounced off the left paddle")
        assertTrue(
            result.ball.x > paddleRightEdge,
            "ball centered at ${result.ball.x} must never appear behind the paddle edge $paddleRightEdge",
        )
        assertEquals(GamePhase.PLAYING, result.phase)
    }

    // ---------------------------------------------------------------- AC-05

    @Test
    fun `AC-05 ball past the right edge scores for player one and serves right`() {
        val state = playing(Ball(x = 1011f, y = 300f, radius = BALL_RADIUS, velocityX = 420f, velocityY = 0f))

        val result = GameEngine.update(state, InputState(), 0.05f)

        assertEquals(1, result.scoreboard.left)
        assertEquals(0, result.scoreboard.right)
        assertEquals(500f, result.ball.x, 0f)
        assertEquals(300f, result.ball.y, 0f)
        assertEquals(0f, result.ball.velocityX, 0f)
        assertEquals(0f, result.ball.velocityY, 0f)
        assertEquals(GamePhase.ROUND_DELAY, result.phase)
        assertEquals(Side.RIGHT, result.serveToward)
    }

    @Test
    fun `AC-05 mirrored ball past the left edge scores for player two and serves left`() {
        val state = playing(Ball(x = -11f, y = 300f, radius = BALL_RADIUS, velocityX = -420f, velocityY = 0f))

        val result = GameEngine.update(state, InputState(), 0.05f)

        assertEquals(0, result.scoreboard.left)
        assertEquals(1, result.scoreboard.right)
        assertEquals(GamePhase.ROUND_DELAY, result.phase)
        assertEquals(Side.LEFT, result.serveToward)
    }

    @Test
    fun `AC-05 one update scores at most one point`() {
        val state = playing(Ball(x = 1200f, y = 300f, radius = BALL_RADIUS, velocityX = 900f, velocityY = 0f))

        val result = GameEngine.update(state, InputState(), 0.05f)

        assertEquals(1, result.scoreboard.left)
        assertEquals(0, result.scoreboard.right)
    }

    // ---------------------------------------------------------------- AC-06

    @Test
    fun `AC-06 exactly sixteen ticks after a point serve from center toward the conceding player`() {
        // A 1-0 score with the ball waiting to serve toward the right (conceding) player.
        var state = GameEngine.newMatch().copy(
            scoreboard = Scoreboard(1, 0),
            serveToward = Side.RIGHT,
        )

        repeat(15) { state = GameEngine.update(state, InputState(), 0.05f) }
        assertEquals(GamePhase.ROUND_DELAY, state.phase, "the delay must not expire before tick sixteen")

        state = GameEngine.update(state, InputState(), 0.05f)
        assertEquals(GamePhase.PLAYING, state.phase)
        assertEquals(500f, state.ball.x, 0f)
        assertEquals(300f, state.ball.y, 0f)

        val speed = hypot(state.ball.velocityX, state.ball.velocityY)
        assertEquals(BALL_START_SPEED, speed, 0.01f)
        val angleDeg = Math.toDegrees(atan2(state.ball.velocityY.toDouble(), state.ball.velocityX.toDouble()))
        // score (1 + 0) % 5 == 1 -> SERVE_ANGLES_DEG[1] == -20 degrees, positive X toward RIGHT.
        assertEquals(-20.0, angleDeg, 0.01)
        assertTrue(state.ball.velocityX > 0f, "serve must head toward the conceding right player")
    }

    @Test
    fun `AC-06 exactly one serve occurs and the next tick integrates the ball`() {
        var state = GameEngine.newMatch().copy(scoreboard = Scoreboard(1, 0), serveToward = Side.RIGHT)
        repeat(16) { state = GameEngine.update(state, InputState(), 0.05f) }
        assertEquals(GamePhase.PLAYING, state.phase)

        val after = GameEngine.update(state, InputState(), 0.05f)

        assertEquals(GamePhase.PLAYING, after.phase)
        assertNotEquals(500f, after.ball.x, "the served ball must move on the following tick")
        assertEquals(BALL_START_SPEED, hypot(after.ball.velocityX, after.ball.velocityY), 0.01f)
    }

    // ---------------------------------------------------------------- AC-07

    @Test
    fun `AC-07 a point at ten nine wins the match in the same update and freezes the game`() {
        val state = playing(
            ball = Ball(x = 1011f, y = 300f, radius = BALL_RADIUS, velocityX = 420f, velocityY = 0f),
            scoreboard = Scoreboard(10, 9),
        )

        val result = GameEngine.update(state, InputState(), 0.05f)

        assertEquals(SCORE_TO_WIN, result.scoreboard.left)
        assertEquals(9, result.scoreboard.right)
        assertEquals(GamePhase.GAME_OVER, result.phase)
        assertEquals(Side.LEFT, result.winner)

        val frozen = GameEngine.update(result, InputState(rightDown = true), 0.05f)
        assertEquals(result, frozen, "a game-over state must not change on later updates")
        assertEquals(GamePhase.GAME_OVER, frozen.phase)
        assertEquals(11, frozen.scoreboard.left)
        assertEquals(Side.LEFT, frozen.winner)
    }

    // ------------------------------------------------------- match invariants

    @Test
    fun `a new match starts zero zero in the round delay with a frozen centered ball`() {
        val state = GameEngine.newMatch()

        assertEquals(GamePhase.ROUND_DELAY, state.phase)
        assertEquals(ROUND_DELAY_S, state.roundDelayRemaining, 0f)
        assertEquals(Scoreboard(0, 0), state.scoreboard)
        assertEquals(Side.RIGHT, state.serveToward)
        assertNull(state.winner)
        assertEquals(500f, state.ball.x, 0f)
        assertEquals(300f, state.ball.y, 0f)
        assertEquals(0f, state.ball.velocityX, 0f)
        assertEquals(0f, state.ball.velocityY, 0f)
        assertEquals(32f, state.leftPaddle.x, 0f)
        assertEquals(952f, state.rightPaddle.x, 0f)
        assertEquals(250f, state.leftPaddle.y, 0f)
        assertEquals(250f, state.rightPaddle.y, 0f)
    }
}
