package com.aigamestudio.pong.game

import android.content.Context
import android.graphics.Canvas
import android.graphics.Paint
import com.aigamestudio.pong.R
import com.aigamestudio.pong.game.entities.Paddle
import com.aigamestudio.pong.game.entities.Scoreboard
import kotlin.math.min

object RenderColors {
    @Volatile var background: Int = 0xFF000000.toInt()
    @Volatile var letterbox: Int = 0xFF000000.toInt()
    @Volatile var foreground: Int = 0xFFFFFFFF.toInt()
    @Volatile var centerLine: Int = 0xFF444444.toInt()

    @Volatile private var loaded = false

    fun load(context: Context) {
        if (loaded) return
        background = context.getColor(R.color.pong_background)
        letterbox = context.getColor(R.color.pong_letterbox)
        foreground = context.getColor(R.color.pong_foreground)
        centerLine = context.getColor(R.color.pong_center_line)
        loaded = true
    }
}

object GameRenderer {

    private const val SEGMENT_A = 1
    private const val SEGMENT_B = 1 shl 1
    private const val SEGMENT_C = 1 shl 2
    private const val SEGMENT_D = 1 shl 3
    private const val SEGMENT_E = 1 shl 4
    private const val SEGMENT_F = 1 shl 5
    private const val SEGMENT_G = 1 shl 6

    private val backgroundPaint: Paint by lazy(LazyThreadSafetyMode.NONE) {
        Paint().apply {
            style = Paint.Style.FILL
            isAntiAlias = false
        }
    }

    private val foregroundPaint: Paint by lazy(LazyThreadSafetyMode.NONE) {
        Paint().apply {
            style = Paint.Style.FILL
            isAntiAlias = true
        }
    }

    private val centerLinePaint: Paint by lazy(LazyThreadSafetyMode.NONE) {
        Paint().apply {
            style = Paint.Style.FILL
            isAntiAlias = false
        }
    }

    fun render(canvas: Canvas, state: GameState, canvasWidth: Int, canvasHeight: Int) {
        canvas.drawColor(RenderColors.letterbox)
        if (canvasWidth <= 0 || canvasHeight <= 0) return

        val scale = min(
            canvasWidth / FIELD_WIDTH.toFloat(),
            canvasHeight / FIELD_HEIGHT.toFloat(),
        )
        if (scale <= 0f) return
        val offsetX = (canvasWidth - FIELD_WIDTH * scale) / 2f
        val offsetY = (canvasHeight - FIELD_HEIGHT * scale) / 2f

        backgroundPaint.color = RenderColors.background
        foregroundPaint.color = RenderColors.foreground
        centerLinePaint.color = RenderColors.centerLine

        canvas.save()
        try {
            canvas.translate(offsetX, offsetY)
            canvas.scale(scale, scale)
            canvas.clipRect(0f, 0f, FIELD_WIDTH.toFloat(), FIELD_HEIGHT.toFloat())
            canvas.drawRect(0f, 0f, FIELD_WIDTH.toFloat(), FIELD_HEIGHT.toFloat(), backgroundPaint)
            drawCenterLine(canvas)
            drawScoreboard(canvas, state.scoreboard)
            drawPaddle(canvas, state.leftPaddle)
            drawPaddle(canvas, state.rightPaddle)
            canvas.drawCircle(state.ball.x, state.ball.y, state.ball.radius, foregroundPaint)
        } finally {
            canvas.restore()
        }
    }

    /**
     * Bit mask of the seven segments lit by [digit], in order a, b, c, d, e, f, g
     * for bits 0..6. Returns 0 for values outside 0..9.
     */
    internal fun digitMask(digit: Int): Int = when (digit) {
        0 -> SEGMENT_A or SEGMENT_B or SEGMENT_C or SEGMENT_D or SEGMENT_E or SEGMENT_F
        1 -> SEGMENT_B or SEGMENT_C
        2 -> SEGMENT_A or SEGMENT_B or SEGMENT_G or SEGMENT_E or SEGMENT_D
        3 -> SEGMENT_A or SEGMENT_B or SEGMENT_G or SEGMENT_C or SEGMENT_D
        4 -> SEGMENT_F or SEGMENT_G or SEGMENT_B or SEGMENT_C
        5 -> SEGMENT_A or SEGMENT_F or SEGMENT_G or SEGMENT_C or SEGMENT_D
        6 -> SEGMENT_A or SEGMENT_F or SEGMENT_G or SEGMENT_E or SEGMENT_C or SEGMENT_D
        7 -> SEGMENT_A or SEGMENT_B or SEGMENT_C
        8 -> SEGMENT_A or SEGMENT_B or SEGMENT_C or SEGMENT_D or SEGMENT_E or SEGMENT_F or SEGMENT_G
        9 -> SEGMENT_A or SEGMENT_B or SEGMENT_C or SEGMENT_D or SEGMENT_F or SEGMENT_G
        else -> 0
    }

    private fun drawCenterLine(canvas: Canvas) {
        val centerX = FIELD_WIDTH / 2f
        val halfWidth = CENTER_LINE_WIDTH / 2f
        var dashTop = 0f
        while (dashTop < FIELD_HEIGHT) {
            val dashBottom = min(dashTop + CENTER_LINE_DASH, FIELD_HEIGHT.toFloat())
            canvas.drawRect(centerX - halfWidth, dashTop, centerX + halfWidth, dashBottom, centerLinePaint)
            dashTop += CENTER_LINE_DASH + CENTER_LINE_GAP
        }
    }

    private fun drawScoreboard(canvas: Canvas, scoreboard: Scoreboard) {
        drawNumber(canvas, scoreboard.left, rightAligned = true)
        drawNumber(canvas, scoreboard.right, rightAligned = false)
    }

    private fun drawNumber(canvas: Canvas, value: Int, rightAligned: Boolean) {
        val top = SCORE_TOP_MARGIN.toFloat()
        if (rightAligned) {
            var rightEdge = FIELD_WIDTH / 2f - SCORE_CENTER_GAP / 2f
            var remaining = value
            repeat(if (value >= 10) 2 else 1) {
                drawDigit(canvas, remaining % 10, rightEdge - SCORE_DIGIT_W, top)
                remaining /= 10
                rightEdge -= SCORE_DIGIT_W + SCORE_DIGIT_GAP
            }
        } else {
            var leftEdge = FIELD_WIDTH / 2f + SCORE_CENTER_GAP / 2f
            if (value >= 10) {
                drawDigit(canvas, value / 10, leftEdge, top)
                leftEdge += SCORE_DIGIT_W + SCORE_DIGIT_GAP
            }
            drawDigit(canvas, value % 10, leftEdge, top)
        }
    }

    private fun drawDigit(canvas: Canvas, digit: Int, left: Float, top: Float) {
        val mask = digitMask(digit)
        if (mask == 0) return

        val thickness = SCORE_SEGMENT_THICKNESS.toFloat()
        val right = left + SCORE_DIGIT_W
        val bottom = top + SCORE_DIGIT_H
        val middleTop = top + (SCORE_DIGIT_H - SCORE_SEGMENT_THICKNESS) / 2f
        val middleBottom = top + (SCORE_DIGIT_H + SCORE_SEGMENT_THICKNESS) / 2f

        if (mask and SEGMENT_A != 0) {
            canvas.drawRect(left + thickness, top, right - thickness, top + thickness, foregroundPaint)
        }
        if (mask and SEGMENT_B != 0) {
            canvas.drawRect(right - thickness, top + thickness, right, middleTop, foregroundPaint)
        }
        if (mask and SEGMENT_C != 0) {
            canvas.drawRect(right - thickness, middleBottom, right, bottom - thickness, foregroundPaint)
        }
        if (mask and SEGMENT_D != 0) {
            canvas.drawRect(left + thickness, bottom - thickness, right - thickness, bottom, foregroundPaint)
        }
        if (mask and SEGMENT_E != 0) {
            canvas.drawRect(left, middleBottom, left + thickness, bottom - thickness, foregroundPaint)
        }
        if (mask and SEGMENT_F != 0) {
            canvas.drawRect(left, top + thickness, left + thickness, middleTop, foregroundPaint)
        }
        if (mask and SEGMENT_G != 0) {
            canvas.drawRect(left + thickness, middleTop, right - thickness, middleBottom, foregroundPaint)
        }
    }

    private fun drawPaddle(canvas: Canvas, paddle: Paddle) {
        canvas.drawRect(
            paddle.x,
            paddle.y,
            paddle.x + paddle.width,
            paddle.y + paddle.height,
            foregroundPaint,
        )
    }
}
