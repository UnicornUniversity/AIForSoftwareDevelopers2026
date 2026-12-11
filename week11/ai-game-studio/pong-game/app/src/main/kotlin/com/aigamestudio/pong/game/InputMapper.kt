package com.aigamestudio.pong.game

data class PointerSample(val id: Int, val x: Float, val y: Float) {
    val pointerId: Int get() = id
}

object InputMapper {

    fun map(points: List<PointerSample>, viewWidth: Float, viewHeight: Float): InputState {
        if (viewWidth <= 0f || viewHeight <= 0f) return InputState()

        val midpointX = viewWidth / 2f
        val midpointY = viewHeight / 2f
        var left: PointerSample? = null
        var right: PointerSample? = null

        for (point in points) {
            if (point.x < midpointX) {
                if (left == null || point.id > left.id) left = point
            } else {
                if (right == null || point.id > right.id) right = point
            }
        }

        return InputState(
            leftUp = left != null && left.y < midpointY,
            leftDown = left != null && left.y >= midpointY,
            rightUp = right != null && right.y < midpointY,
            rightDown = right != null && right.y >= midpointY,
        )
    }

    fun map(points: List<PointerSample>, viewWidth: Int, viewHeight: Int): InputState =
        map(points, viewWidth.toFloat(), viewHeight.toFloat())
}
