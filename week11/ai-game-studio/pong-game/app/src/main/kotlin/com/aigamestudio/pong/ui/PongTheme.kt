package com.aigamestudio.pong.ui

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.res.colorResource
import com.aigamestudio.pong.R

@Composable
fun PongTheme(content: @Composable () -> Unit) {
    val colors = darkColorScheme(
        primary = colorResource(R.color.pong_foreground),
        onPrimary = colorResource(R.color.pong_background),
        background = colorResource(R.color.pong_background),
        onBackground = colorResource(R.color.pong_foreground),
        surface = colorResource(R.color.pong_background),
        onSurface = colorResource(R.color.pong_foreground),
    )
    MaterialTheme(colorScheme = colors, content = content)
}
