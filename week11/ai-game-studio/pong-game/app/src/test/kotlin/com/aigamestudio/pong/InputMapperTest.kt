package com.aigamestudio.pong

import com.aigamestudio.pong.game.InputMapper
import com.aigamestudio.pong.game.InputState
import com.aigamestudio.pong.game.PointerSample
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Test

/**
 * AC-02: pointer samples become the four directional flags. The mapper is pure,
 * so these tests call it directly with a fixed 1000x600 view.
 */
class InputMapperTest {

    @Test
    fun `AC-02 pointers at top-left and bottom-right map to leftUp and rightDown`() {
        val input = InputMapper.map(
            listOf(
                PointerSample(id = 0, x = 100f, y = 100f),
                PointerSample(id = 1, x = 900f, y = 500f),
            ),
            viewWidth = 1000f,
            viewHeight = 600f,
        )

        assertEquals(
            InputState(leftUp = true, leftDown = false, rightUp = false, rightDown = true),
            input,
        )
    }

    @Test
    fun `AC-02 releasing the left pointer clears the left direction and keeps the right active`() {
        val input = InputMapper.map(
            listOf(PointerSample(id = 1, x = 900f, y = 500f)),
            viewWidth = 1000f,
            viewHeight = 600f,
        )

        assertEquals(
            InputState(leftUp = false, leftDown = false, rightUp = false, rightDown = true),
            input,
        )
    }

    @Test
    fun `AC-02 a single pointer at bottom-left maps to leftDown only`() {
        val input = InputMapper.map(
            listOf(PointerSample(id = 0, x = 100f, y = 500f)),
            viewWidth = 1000f,
            viewHeight = 600f,
        )

        assertEquals(
            InputState(leftUp = false, leftDown = true, rightUp = false, rightDown = false),
            input,
        )
    }

    @Test
    fun `AC-02 the highest pointer id on the left half wins`() {
        val input = InputMapper.map(
            listOf(
                PointerSample(id = 2, x = 100f, y = 100f),
                PointerSample(id = 5, x = 100f, y = 500f),
                PointerSample(id = 3, x = 100f, y = 200f),
            ),
            viewWidth = 1000f,
            viewHeight = 600f,
        )

        assertEquals(true, input.leftDown)
        assertEquals(false, input.leftUp)
    }

    @Test
    fun `AC-02 the highest pointer id on the right half wins`() {
        val input = InputMapper.map(
            listOf(
                PointerSample(id = 7, x = 900f, y = 500f),
                PointerSample(id = 9, x = 900f, y = 100f),
                PointerSample(id = 8, x = 900f, y = 500f),
            ),
            viewWidth = 1000f,
            viewHeight = 600f,
        )

        assertEquals(true, input.rightUp)
        assertEquals(false, input.rightDown)
    }

    @Test
    fun `AC-02 the int and float overloads agree`() {
        val points = listOf(
            PointerSample(id = 0, x = 100f, y = 100f),
            PointerSample(id = 1, x = 900f, y = 500f),
        )

        assertEquals(
            InputMapper.map(points, 1000f, 600f),
            InputMapper.map(points, 1000, 600),
        )
    }

    @Test
    fun `AC-02 no pointers or an empty view yields no input`() {
        assertEquals(InputState(), InputMapper.map(emptyList(), 1000f, 600f))
        assertEquals(InputState(), InputMapper.map(listOf(PointerSample(0, 1f, 1f)), 0f, 600f))
        assertEquals(InputState(), InputMapper.map(listOf(PointerSample(0, 1f, 1f)), 1000f, 0f))
    }
}
