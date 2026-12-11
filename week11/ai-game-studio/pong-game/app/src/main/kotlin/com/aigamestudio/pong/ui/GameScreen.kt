package com.aigamestudio.pong.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.viewinterop.AndroidView
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.aigamestudio.pong.game.GamePhase
import com.aigamestudio.pong.game.GameView
import com.aigamestudio.pong.game.Side
import com.aigamestudio.pong.viewmodel.GameViewModel
import kotlinx.coroutines.flow.collect
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map

private class GameViewRef {
    var view: GameView? = null
}

@Composable
fun GameScreen(
    viewModel: GameViewModel,
    onGameOver: (Side, Int, Int) -> Unit,
    onExit: () -> Unit,
    modifier: Modifier = Modifier,
) {
    BackHandler { onExit() }

    val lifecycleOwner = LocalLifecycleOwner.current
    val gameViewRef = remember { GameViewRef() }

    LaunchedEffect(viewModel) {
        viewModel.state
            .map { it.phase }
            .distinctUntilChanged()
            .collect { phase ->
                if (phase == GamePhase.GAME_OVER) {
                    val finalState = viewModel.state.value
                    val winner = finalState.winner
                    if (winner != null) {
                        onGameOver(winner, finalState.scoreboard.left, finalState.scoreboard.right)
                    }
                }
            }
    }

    DisposableEffect(lifecycleOwner) {
        val observer = LifecycleEventObserver { _, event ->
            when (event) {
                Lifecycle.Event.ON_RESUME -> gameViewRef.view?.resume()
                Lifecycle.Event.ON_PAUSE -> gameViewRef.view?.pause()
                else -> Unit
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose {
            lifecycleOwner.lifecycle.removeObserver(observer)
            gameViewRef.view?.pause()
        }
    }

    AndroidView(
        factory = { context ->
            GameView(context).also { view ->
                view.bind(viewModel)
                gameViewRef.view = view
            }
        },
        modifier = modifier.fillMaxSize(),
    )
}
