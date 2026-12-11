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
import com.aigamestudio.pong.game.Side
import com.aigamestudio.pong.ui.GameOverScreen
import com.aigamestudio.pong.ui.PongTheme
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/**
 * AC-09 (instrumented): the GameOverScreen exposes two items in fixed order and
 * advances by exactly one per D-pad press, ignoring key-repeat events.
 *
 * These are instrumented tests; `./gradlew test` compiles but does not run them.
 */
@RunWith(AndroidJUnit4::class)
class GameOverScreenTest {

    @get:Rule
    val compose = createComposeRule()

    private var playAgainCount = 0
    private var menuCount = 0

    private fun showScreen() {
        playAgainCount = 0
        menuCount = 0
        compose.setContent {
            PongTheme {
                GameOverScreen(
                    winner = Side.LEFT,
                    leftScore = 11,
                    rightScore = 9,
                    onPlayAgain = { playAgainCount++ },
                    onMenu = { menuCount++ },
                )
            }
        }
        compose.waitForIdle()
    }

    @Test
    fun showsWinnerFinalScoreAndBothItemsInOrder() {
        compose.setContent {
            PongTheme {
                GameOverScreen(Side.LEFT, 11, 9, onPlayAgain = {}, onMenu = {})
            }
        }

        compose.onNodeWithText("PLAYER 1 WINS").assertIsDisplayed()
        compose.onNodeWithText("Final score 11 - 9").assertIsDisplayed()
        compose.onNodeWithText("PLAY AGAIN").assertIsDisplayed()
        compose.onNodeWithText("MENU").assertIsDisplayed()
    }

    @Test
    fun enterWithoutMovingInvokesPlayAgainExactlyOnce() {
        showScreen()

        compose.onRoot().performKeyInput { pressKey(Key.Enter) }
        compose.waitForIdle()

        assertEquals(1, playAgainCount)
        assertEquals(0, menuCount)
    }

    @Test
    fun oneDownThenEnterInvokesMenuExactlyOnce() {
        showScreen()

        compose.onRoot().performKeyInput { pressKey(Key.DirectionDown) }
        compose.onRoot().performKeyInput { pressKey(Key.Enter) }
        compose.waitForIdle()

        assertEquals(0, playAgainCount)
        assertEquals(1, menuCount)
    }

    @Test
    fun aSecondDownKeepsSelectionClampedOnMenu() {
        showScreen()

        compose.onRoot().performKeyInput { pressKey(Key.DirectionDown) }
        compose.onRoot().performKeyInput { pressKey(Key.DirectionDown) }
        compose.onRoot().performKeyInput { pressKey(Key.DirectionDown) }
        compose.onRoot().performKeyInput { pressKey(Key.Enter) }
        compose.waitForIdle()

        assertEquals(0, playAgainCount)
        assertEquals(1, menuCount)
    }

    @Test
    fun clickingMenuInvokesTheMenuCallback() {
        showScreen()

        compose.onNodeWithText("MENU").performClick()
        compose.waitForIdle()

        assertEquals(0, playAgainCount)
        assertEquals(1, menuCount)
    }
}
