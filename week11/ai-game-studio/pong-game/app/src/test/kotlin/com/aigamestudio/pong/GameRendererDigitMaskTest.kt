package com.aigamestudio.pong

import com.aigamestudio.pong.game.GameRenderer
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Test

/**
 * AC-08 support: the seven-segment mask is pure and can be exercised without a
 * Canvas. Bits follow the segment order a, b, c, d, e, f, g for bits 0..6.
 */
class GameRendererDigitMaskTest {

    private val a = 1
    private val b = 1 shl 1
    private val c = 1 shl 2
    private val d = 1 shl 3
    private val e = 1 shl 4
    private val f = 1 shl 5
    private val g = 1 shl 6

    @Test
    fun `0 lights a b c d e f`() = assertEquals(a or b or c or d or e or f, GameRenderer.digitMask(0))

    @Test
    fun `1 lights b c`() = assertEquals(b or c, GameRenderer.digitMask(1))

    @Test
    fun `2 lights a b g e d`() = assertEquals(a or b or g or e or d, GameRenderer.digitMask(2))

    @Test
    fun `3 lights a b g c d`() = assertEquals(a or b or g or c or d, GameRenderer.digitMask(3))

    @Test
    fun `4 lights f g b c`() = assertEquals(f or g or b or c, GameRenderer.digitMask(4))

    @Test
    fun `5 lights a f g c d`() = assertEquals(a or f or g or c or d, GameRenderer.digitMask(5))

    @Test
    fun `6 lights a f g e c d`() = assertEquals(a or f or g or e or c or d, GameRenderer.digitMask(6))

    @Test
    fun `7 lights a b c`() = assertEquals(a or b or c, GameRenderer.digitMask(7))

    @Test
    fun `8 lights every segment`() =
        assertEquals(a or b or c or d or e or f or g, GameRenderer.digitMask(8))

    @Test
    fun `9 lights a b c d f g`() = assertEquals(a or b or c or d or f or g, GameRenderer.digitMask(9))

    @Test
    fun `out-of-range digits light nothing`() {
        assertEquals(0, GameRenderer.digitMask(-1))
        assertEquals(0, GameRenderer.digitMask(10))
        assertEquals(0, GameRenderer.digitMask(99))
    }
}
