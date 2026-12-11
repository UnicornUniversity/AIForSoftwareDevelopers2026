package com.aigamestudio.pong.game

import android.content.Context
import android.util.AttributeSet
import android.view.MotionEvent
import android.view.SurfaceHolder
import android.view.SurfaceView
import com.aigamestudio.pong.viewmodel.GameViewModel

class GameView @JvmOverloads constructor(
    context: Context,
    attrs: AttributeSet? = null,
    defStyleAttr: Int = 0,
) : SurfaceView(context, attrs, defStyleAttr), SurfaceHolder.Callback {

    private var gameViewModel: GameViewModel? = null
    private var gameLoop: GameLoop? = null
    private var surfaceReady = false
    private var hostResumed = true

    init {
        RenderColors.load(context)
        holder.addCallback(this)
    }

    fun bind(viewModel: GameViewModel) {
        gameViewModel = viewModel
        startLoopIfReady()
    }

    fun resume() {
        hostResumed = true
        startLoopIfReady()
    }

    fun pause() {
        hostResumed = false
        stopLoop()
    }

    override fun surfaceCreated(holder: SurfaceHolder) {
        surfaceReady = true
        startLoopIfReady()
    }

    override fun surfaceChanged(holder: SurfaceHolder, format: Int, width: Int, height: Int) = Unit

    override fun surfaceDestroyed(holder: SurfaceHolder) {
        surfaceReady = false
        stopLoop()
    }

    override fun onDetachedFromWindow() {
        stopLoop()
        super.onDetachedFromWindow()
    }

    override fun onTouchEvent(event: MotionEvent): Boolean {
        val samples = ArrayList<PointerSample>(event.pointerCount)
        val action = event.actionMasked
        if (action != MotionEvent.ACTION_UP && action != MotionEvent.ACTION_CANCEL) {
            val liftingIndex = if (action == MotionEvent.ACTION_POINTER_UP) event.actionIndex else -1
            for (index in 0 until event.pointerCount) {
                if (index == liftingIndex) continue
                samples.add(
                    PointerSample(
                        id = event.getPointerId(index),
                        x = event.getX(index),
                        y = event.getY(index),
                    ),
                )
            }
        }
        gameViewModel?.setInput(InputMapper.map(samples, width.toFloat(), height.toFloat()))
        return true
    }

    override fun performClick(): Boolean {
        super.performClick()
        return true
    }

    private fun startLoopIfReady() {
        if (!surfaceReady || !hostResumed || gameLoop != null) return
        val viewModel = gameViewModel ?: return
        val loop = GameLoop(
            surfaceHolder = holder,
            onUpdate = { deltaSeconds -> viewModel.tick(deltaSeconds) },
            onRender = { canvas ->
                GameRenderer.render(canvas, viewModel.state.value, canvas.width, canvas.height)
            },
        )
        loop.running = true
        gameLoop = loop
        loop.start()
    }

    private fun stopLoop() {
        val loop = gameLoop ?: return
        gameLoop = null
        loop.running = false
        try {
            loop.join(LOOP_JOIN_TIMEOUT_MS)
        } catch (_: InterruptedException) {
            Thread.currentThread().interrupt()
        }
    }

    private companion object {
        const val LOOP_JOIN_TIMEOUT_MS = 1_000L
    }
}
