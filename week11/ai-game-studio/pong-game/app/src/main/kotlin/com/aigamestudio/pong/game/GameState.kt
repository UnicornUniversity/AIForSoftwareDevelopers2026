package com.aigamestudio.pong.game

import com.aigamestudio.pong.game.entities.Ball
import com.aigamestudio.pong.game.entities.Paddle
import com.aigamestudio.pong.game.entities.Scoreboard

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
