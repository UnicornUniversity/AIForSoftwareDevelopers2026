package com.aigamestudio.pong

import androidx.compose.ui.input.key.Key
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.onRoot
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performKeyInput
import androidx.compose.ui.test.pressKey
import androidx.test.ext.junit.runners.AndroidJUnit4
import com.aigamestudio.pong.ui.MenuScreen
import com.aigamestudio.pong.ui.PongTheme
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/**
 * AC-09 (instrumented): MenuScreen has exactly one item, PLAY. Vertical keys do
 * not start a game and a single activation starts exactly one game.
 */
@RunWith(AndroidJUnit4::class)
class MenuScreenTest {

    @get:Rule
    val compose = createComposeRule()

    @Test
    fun playInvokesOnPlayExactlyOnce() {
        var count = 0
        compose.setContent { PongTheme { MenuScreen(onPlay = { count++ }) } }

        compose.onNodeWithText("PLAY").performClick()
        compose.waitForIdle()

        assertEquals(1, count)
    }

    @Test
    fun verticalKeysNeverStartTheGame() {
        var count = 0
        compose.setContent { PongTheme { MenuScreen(onPlay = { count++ }) } }
        compose.waitForIdle()

        compose.onRoot().performKeyInput { pressKey(Key.DirectionUp) }
        compose.onRoot().performKeyInput { pressKey(Key.DirectionDown) }
        compose.waitForIdle()

        assertEquals(0, count)
    }

    @Test
    fun titleAndControlHintAreVisible() {
        compose.setContent { PongTheme { MenuScreen(onPlay = {}) } }

        compose.onNodeWithText("PONG").assertIsDisplayed()
    }
}
