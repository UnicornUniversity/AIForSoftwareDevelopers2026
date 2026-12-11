package com.aigamestudio.pong.game

import com.aigamestudio.pong.game.entities.Ball
import com.aigamestudio.pong.game.entities.Paddle
import com.aigamestudio.pong.game.entities.Scoreboard
import kotlin.math.abs
import kotlin.math.ceil
import kotlin.math.hypot
import kotlin.math.min

object GameEngine {

    fun newMatch(): GameState = GameState(
        phase = GamePhase.ROUND_DELAY,
        leftPaddle = Paddle(
            x = PADDLE_MARGIN.toFloat(),
            y = (FIELD_HEIGHT - PADDLE_HEIGHT) / 2f,
            width = PADDLE_WIDTH.toFloat(),
            height = PADDLE_HEIGHT.toFloat(),
        ),
        rightPaddle = Paddle(
            x = (FIELD_WIDTH - PADDLE_MARGIN - PADDLE_WIDTH).toFloat(),
            y = (FIELD_HEIGHT - PADDLE_HEIGHT) / 2f,
            width = PADDLE_WIDTH.toFloat(),
            height = PADDLE_HEIGHT.toFloat(),
        ),
        ball = centeredBall(),
        scoreboard = Scoreboard(0, 0),
        serveToward = Side.RIGHT,
        roundDelayRemaining = ROUND_DELAY_S,
        winner = null,
    )

    fun update(state: GameState, input: InputState, dt: Float): GameState {
        val delta = dt.coerceIn(0f, MAX_FRAME_DELTA_S)
        if (delta <= 0f || state.phase == GamePhase.GAME_OVER) return state

        val withPaddles = state.copy(
            leftPaddle = movePaddle(state.leftPaddle, input.leftUp, input.leftDown, delta),
            rightPaddle = movePaddle(state.rightPaddle, input.rightUp, input.rightDown, delta),
        )

        return when (withPaddles.phase) {
            GamePhase.ROUND_DELAY -> advanceDelay(withPaddles, delta)
            GamePhase.PLAYING -> advanceBall(withPaddles, delta)
            GamePhase.GAME_OVER -> withPaddles
        }
    }

    private fun movePaddle(paddle: Paddle, up: Boolean, down: Boolean, dt: Float): Paddle {
        val direction = (if (down) 1 else 0) - (if (up) 1 else 0)
        if (direction == 0) return paddle
        val y = (paddle.y + direction * PADDLE_SPEED * dt)
            .coerceIn(0f, (FIELD_HEIGHT - PADDLE_HEIGHT).toFloat())
        return paddle.copy(y = y)
    }

    private fun advanceDelay(state: GameState, dt: Float): GameState {
        val remaining = state.roundDelayRemaining - dt
        if (remaining > 0f) return state.copy(roundDelayRemaining = remaining)
        return state.copy(
            phase = GamePhase.PLAYING,
            roundDelayRemaining = 0f,
            ball = serveBall(state),
        )
    }

    private fun serveBall(state: GameState): Ball {
        val index = (state.scoreboard.left + state.scoreboard.right) % SERVE_ANGLES_DEG.size
        val angleRad = Math.toRadians(SERVE_ANGLES_DEG[index].toDouble())
        val horizontal = (BALL_START_SPEED * Math.cos(angleRad)).toFloat()
        val vertical = (BALL_START_SPEED * Math.sin(angleRad)).toFloat()
        val velocityX = if (state.serveToward == Side.RIGHT) horizontal else -horizontal
        return Ball(FIELD_WIDTH / 2f, FIELD_HEIGHT / 2f, BALL_RADIUS, velocityX, vertical)
    }

    private fun advanceBall(state: GameState, dt: Float): GameState {
        val initialSpeed = hypot(state.ball.velocityX, state.ball.velocityY)
        if (initialSpeed <= 0f) {
            return goalScorer(state.ball)?.let { awardPoint(state, it) } ?: state
        }

        val travel = initialSpeed * dt
        val substeps = ceil(travel / BALL_SUBSTEP_DISTANCE).toInt().coerceAtLeast(1)
        val stepDistance = travel / substeps

        var result = state
        repeat(substeps) {
            val ball = result.ball
            val speed = hypot(ball.velocityX, ball.velocityY)
            if (speed <= 0f) return result

            val moved = ball.copy(
                x = ball.x + ball.velocityX / speed * stepDistance,
                y = ball.y + ball.velocityY / speed * stepDistance,
            )
            val bounced = resolvePaddle(reflectOffWalls(moved), result.leftPaddle, result.rightPaddle)
            goalScorer(bounced)?.let { return awardPoint(result, it) }
            result = result.copy(ball = bounced)
        }
        return result
    }

    private fun reflectOffWalls(ball: Ball): Ball = when {
        ball.y - ball.radius < 0f -> ball.copy(y = ball.radius, velocityY = abs(ball.velocityY))
        ball.y + ball.radius > FIELD_HEIGHT.toFloat() ->
            ball.copy(y = FIELD_HEIGHT - ball.radius, velocityY = -abs(ball.velocityY))
        else -> ball
    }

    private fun resolvePaddle(ball: Ball, leftPaddle: Paddle, rightPaddle: Paddle): Ball {
        val leftHit = ball.velocityX < 0f &&
            ball.x > leftPaddle.x + leftPaddle.width / 2f &&
            overlaps(ball, leftPaddle)
        if (leftHit) return bounce(ball, leftPaddle, Side.LEFT)

        val rightHit = ball.velocityX > 0f &&
            ball.x < rightPaddle.x + rightPaddle.width / 2f &&
            overlaps(ball, rightPaddle)
        if (rightHit) return bounce(ball, rightPaddle, Side.RIGHT)

        return ball
    }

    private fun overlaps(ball: Ball, paddle: Paddle): Boolean {
        val nearestX = ball.x.coerceIn(paddle.x, paddle.x + paddle.width)
        val nearestY = ball.y.coerceIn(paddle.y, paddle.y + paddle.height)
        val dx = ball.x - nearestX
        val dy = ball.y - nearestY
        return dx * dx + dy * dy <= ball.radius * ball.radius
    }

    private fun bounce(ball: Ball, paddle: Paddle, side: Side): Ball {
        val offset = ((ball.y - (paddle.y + paddle.height / 2f)) / (paddle.height / 2f))
            .coerceIn(-1f, 1f)
        val angleRad = Math.toRadians((offset * MAX_BOUNCE_ANGLE_DEG).toDouble())
        val incomingSpeed = hypot(ball.velocityX, ball.velocityY)
        val speed = min(incomingSpeed * BALL_SPEEDUP_PER_HIT, BALL_MAX_SPEED)
        val cosine = Math.cos(angleRad).toFloat()
        val sine = Math.sin(angleRad).toFloat()
        return when (side) {
            Side.LEFT -> ball.copy(
                x = paddle.x + paddle.width + ball.radius,
                velocityX = speed * cosine,
                velocityY = speed * sine,
            )
            Side.RIGHT -> ball.copy(
                x = paddle.x - ball.radius,
                velocityX = -speed * cosine,
                velocityY = speed * sine,
            )
        }
    }

    private fun goalScorer(ball: Ball): Side? = when {
        ball.x + ball.radius < 0f -> Side.RIGHT
        ball.x - ball.radius > FIELD_WIDTH.toFloat() -> Side.LEFT
        else -> null
    }

    private fun awardPoint(state: GameState, scorer: Side): GameState {
        val left = state.scoreboard.left + (if (scorer == Side.LEFT) 1 else 0)
        val right = state.scoreboard.right + (if (scorer == Side.RIGHT) 1 else 0)
        val scoreboard = Scoreboard(left, right)
        return if (left >= SCORE_TO_WIN || right >= SCORE_TO_WIN) {
            state.copy(
                ball = centeredBall(),
                scoreboard = scoreboard,
                phase = GamePhase.GAME_OVER,
                roundDelayRemaining = 0f,
                winner = scorer,
            )
        } else {
            state.copy(
                ball = centeredBall(),
                scoreboard = scoreboard,
                phase = GamePhase.ROUND_DELAY,
                roundDelayRemaining = ROUND_DELAY_S,
                serveToward = opposite(scorer),
            )
        }
    }

    private fun opposite(side: Side): Side = if (side == Side.LEFT) Side.RIGHT else Side.LEFT

    private fun centeredBall(): Ball = Ball(
        x = FIELD_WIDTH / 2f,
        y = FIELD_HEIGHT / 2f,
        radius = BALL_RADIUS,
        velocityX = 0f,
        velocityY = 0f,
    )
}
