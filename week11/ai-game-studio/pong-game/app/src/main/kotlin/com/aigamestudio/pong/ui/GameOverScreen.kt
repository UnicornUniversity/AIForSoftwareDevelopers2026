package com.aigamestudio.pong.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.focusable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.key.Key
import androidx.compose.ui.input.key.KeyEventType
import androidx.compose.ui.input.key.key
import androidx.compose.ui.input.key.onPreviewKeyEvent
import androidx.compose.ui.input.key.type
import androidx.compose.ui.res.colorResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.aigamestudio.pong.R
import com.aigamestudio.pong.game.Side

@Composable
fun GameOverScreen(
    winner: Side,
    leftScore: Int,
    rightScore: Int,
    onPlayAgain: () -> Unit,
    onMenu: () -> Unit,
    modifier: Modifier = Modifier,
) {
    BackHandler { onMenu() }

    var selected by remember { mutableIntStateOf(0) }
    val focusRequester = remember { FocusRequester() }
    val playAgainState = rememberUpdatedState(onPlayAgain)
    val menuState = rememberUpdatedState(onMenu)

    LaunchedEffect(Unit) {
        withFrameNanos { }
        focusRequester.requestFocus()
    }

    Box(
        modifier = modifier
            .fillMaxSize()
            .background(colorResource(R.color.pong_background))
            .padding(24.dp)
            .focusRequester(focusRequester)
            .focusable()
            .onPreviewKeyEvent { event ->
                if (event.type != KeyEventType.KeyDown || event.nativeKeyEvent.repeatCount > 0) {
                    false
                } else {
                    when (event.key) {
                        Key.DirectionUp -> {
                            selected = (selected - 1).coerceAtLeast(0)
                            true
                        }

                        Key.DirectionDown -> {
                            selected = (selected + 1).coerceAtMost(1)
                            true
                        }

                        Key.Enter, Key.DirectionCenter, Key.NumPadEnter -> {
                            if (selected == 0) playAgainState.value() else menuState.value()
                            true
                        }

                        else -> false
                    }
                }
            },
        contentAlignment = Alignment.Center,
    ) {
        Column(
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.Center,
        ) {
            Text(
                text = stringResource(
                    if (winner == Side.LEFT) R.string.winner_left else R.string.winner_right,
                ),
                color = colorResource(R.color.pong_foreground),
                style = MaterialTheme.typography.displayMedium,
                textAlign = TextAlign.Center,
            )
            Spacer(Modifier.height(16.dp))
            Text(
                text = stringResource(R.string.final_score, leftScore, rightScore),
                color = colorResource(R.color.pong_foreground),
                style = MaterialTheme.typography.headlineSmall,
                textAlign = TextAlign.Center,
            )
            Spacer(Modifier.height(32.dp))
            GameOverItem(
                label = stringResource(R.string.play_again),
                selected = selected == 0,
                onClick = onPlayAgain,
            )
            Spacer(Modifier.height(12.dp))
            GameOverItem(
                label = stringResource(R.string.menu),
                selected = selected == 1,
                onClick = onMenu,
            )
        }
    }
}

@Composable
private fun GameOverItem(label: String, selected: Boolean, onClick: () -> Unit) {
    val background = if (selected) colorResource(R.color.pong_foreground) else Color.Transparent
    val content = if (selected) colorResource(R.color.pong_background) else colorResource(R.color.pong_foreground)
    Text(
        text = label,
        color = content,
        style = MaterialTheme.typography.headlineMedium,
        modifier = Modifier
            .background(background)
            .clickable(onClick = onClick)
            .padding(horizontal = 24.dp, vertical = 8.dp),
    )
}
