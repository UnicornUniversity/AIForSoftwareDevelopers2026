package com.aigamestudio.pong.game

import android.graphics.Canvas
import android.view.SurfaceHolder

class GameLoop(
    private val surfaceHolder: SurfaceHolder,
    private val onUpdate: (deltaSeconds: Float) -> Unit,
    private val onRender: (Canvas) -> Unit,
) : Thread() {
    @Volatile var running = false

    override fun run() {
        var lastNanos = System.nanoTime()
        while (running) {
            val now = System.nanoTime()
            val delta = ((now - lastNanos) / 1_000_000_000f).coerceAtMost(0.05f)
            lastNanos = now

            onUpdate(delta)

            val canvas = surfaceHolder.lockCanvas() ?: continue
            try { onRender(canvas) } finally { surfaceHolder.unlockCanvasAndPost(canvas) }
        }
    }
}
