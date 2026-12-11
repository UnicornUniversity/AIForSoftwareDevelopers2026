package com.aigamestudio.pong

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import com.aigamestudio.pong.game.FIELD_HEIGHT
import com.aigamestudio.pong.game.FIELD_WIDTH
import com.aigamestudio.pong.game.GameEngine
import com.aigamestudio.pong.game.GameRenderer
import com.aigamestudio.pong.game.GameState
import com.aigamestudio.pong.game.RenderColors
import com.aigamestudio.pong.game.SCORE_DIGIT_H
import com.aigamestudio.pong.game.SCORE_DIGIT_W
import com.aigamestudio.pong.game.SCORE_SEGMENT_THICKNESS
import com.aigamestudio.pong.game.SCORE_TOP_MARGIN
import com.aigamestudio.pong.game.entities.Scoreboard
import org.junit.Assert.assertEquals
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

/**
 * AC-08: every section 4 entity has visible pixels in the render contract.
 *
 * The renderer is driven into a [Bitmap]-backed [Canvas] exactly as `GameView`
 * drives it (state snapshot, 1000x600 viewport). Native graphics mode is
 * required; the default Robolectric graphics mode produced all-zero pixels.
 */
@RunWith(AndroidJUnit4::class)
@Config(sdk = [34])
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class GameRendererRenderTest {

    private lateinit var context: Context
    private var background: Int = 0
    private var foreground: Int = 0
    private var centerLine: Int = 0

    private val segmentA = 1
    private val segmentB = 1 shl 1
    private val segmentC = 1 shl 2
    private val segmentD = 1 shl 3
    private val segmentE = 1 shl 4
    private val segmentF = 1 shl 5
    private val segmentG = 1 shl 6

    @Before
    fun setUp() {
        context = ApplicationProvider.getApplicationContext()
        RenderColors.load(context)
        background = context.getColor(R.color.pong_background)
        foreground = context.getColor(R.color.pong_foreground)
        centerLine = context.getColor(R.color.pong_center_line)
    }

    private fun render(scoreboard: Scoreboard): Bitmap {
        val state: GameState = GameEngine.newMatch().copy(scoreboard = scoreboard)
        val bitmap = Bitmap.createBitmap(FIELD_WIDTH, FIELD_HEIGHT, Bitmap.Config.ARGB_8888)
        GameRenderer.render(Canvas(bitmap), state, FIELD_WIDTH, FIELD_HEIGHT)
        return bitmap
    }

    @Test
    fun `AC-08 paddles ball field and center line are drawn with their resource colors`() {
        val bitmap = render(Scoreboard(11, 7))

        // Left paddle interior (spawn x 32..48, y 250..350).
        assertEquals("left paddle interior", foreground, bitmap.getPixel(40, 300))
        assertEquals("left paddle top", foreground, bitmap.getPixel(40, 255))
        assertEquals("left paddle bottom", foreground, bitmap.getPixel(40, 345))

        // Right paddle interior (spawn x 952..968, y 250..350).
        assertEquals("right paddle interior", foreground, bitmap.getPixel(960, 300))

        // Ball center (500, 300) radius 10.
        assertEquals("ball center", foreground, bitmap.getPixel(500, 300))
        assertEquals("ball left of center", foreground, bitmap.getPixel(492, 300))

        // Field background away from every entity.
        assertEquals("field background", background, bitmap.getPixel(200, 400))

        // Dashed centre line at x = 500, first dash y 0..18.
        assertEquals("centre line", centerLine, bitmap.getPixel(500, 5))
    }

    @Test
    fun `AC-08 every lit segment of an 11 and a 7 score is foreground`() {
        val bitmap = render(Scoreboard(11, 7))

        // Left score 11 is right-aligned: ones cell then tens cell.
        val onesCell = ScoreCell(left = 430f, top = SCORE_TOP_MARGIN.toFloat())
        val tensCell = ScoreCell(left = 378f, top = SCORE_TOP_MARGIN.toFloat())
        assertDigitSegments(bitmap, digit = 1, cell = onesCell)
        assertDigitSegments(bitmap, digit = 1, cell = tensCell)

        // Right score 7 is left-aligned starting at x = 530.
        val sevenCell = ScoreCell(left = 530f, top = SCORE_TOP_MARGIN.toFloat())
        assertDigitSegments(bitmap, digit = 7, cell = sevenCell)
    }

    @Test
    fun `AC-08 scores below ten draw one digit while eleven draws two`() {
        val single = render(Scoreboard(7, 7))
        // With one digit per side the second-digit zones stay at the background colour.
        assertEquals(
            "left tens zone must be empty for a single digit",
            background,
            single.getPixel(414, 60),
        )
        assertEquals(
            "right second-digit zone must be empty for a single digit",
            background,
            single.getPixel(618, 60),
        )

        val double = render(Scoreboard(11, 7))
        // The left score 11 lights the tens digit's upper-right segment at x 410..418.
        assertEquals(
            "left tens digit must be lit for eleven",
            foreground,
            double.getPixel(414, 60),
        )
    }

    // ------------------------------------------------------------- helpers

    private data class ScoreCell(val left: Float, val top: Float)

    private fun digitSegments(digit: Int): List<Int> = when (digit) {
        0 -> listOf(segmentA, segmentB, segmentC, segmentD, segmentE, segmentF)
        1 -> listOf(segmentB, segmentC)
        2 -> listOf(segmentA, segmentB, segmentG, segmentE, segmentD)
        3 -> listOf(segmentA, segmentB, segmentG, segmentC, segmentD)
        4 -> listOf(segmentF, segmentG, segmentB, segmentC)
        5 -> listOf(segmentA, segmentF, segmentG, segmentC, segmentD)
        6 -> listOf(segmentA, segmentF, segmentG, segmentE, segmentC, segmentD)
        7 -> listOf(segmentA, segmentB, segmentC)
        8 -> listOf(segmentA, segmentB, segmentC, segmentD, segmentE, segmentF, segmentG)
        9 -> listOf(segmentA, segmentB, segmentC, segmentD, segmentF, segmentG)
        else -> emptyList()
    }

    private fun assertDigitSegments(bitmap: Bitmap, digit: Int, cell: ScoreCell) {
        for (segment in digitSegments(digit)) {
            val (x, y) = segmentCenter(segment, cell)
            assertEquals(
                "digit $digit segment $segment at ($x,$y)",
                foreground,
                bitmap.getPixel(x, y),
            )
        }
    }

    private fun segmentCenter(segment: Int, cell: ScoreCell): Pair<Int, Int> {
        val left = cell.left
        val top = cell.top
        val thickness = SCORE_SEGMENT_THICKNESS.toFloat()
        val right = left + SCORE_DIGIT_W
        val bottom = top + SCORE_DIGIT_H
        val middleTop = top + (SCORE_DIGIT_H - SCORE_SEGMENT_THICKNESS) / 2f
        val middleBottom = top + (SCORE_DIGIT_H + SCORE_SEGMENT_THICKNESS) / 2f
        val rect = when (segment) {
            segmentA -> floatArrayOf(left + thickness, top, right - thickness, top + thickness)
            segmentB -> floatArrayOf(right - thickness, top + thickness, right, middleTop)
            segmentC -> floatArrayOf(right - thickness, middleBottom, right, bottom - thickness)
            segmentD -> floatArrayOf(left + thickness, bottom - thickness, right - thickness, bottom)
            segmentE -> floatArrayOf(left, middleBottom, left + thickness, bottom - thickness)
            segmentF -> floatArrayOf(left, top + thickness, left + thickness, middleTop)
            segmentG -> floatArrayOf(left + thickness, middleTop, right - thickness, middleBottom)
            else -> error("unknown segment $segment")
        }
        return Pair(((rect[0] + rect[2]) / 2f).toInt(), ((rect[1] + rect[3]) / 2f).toInt())
    }
}
