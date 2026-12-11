package com.aigamestudio.pong

import androidx.compose.foundation.layout.Column
import androidx.compose.material3.Button
import androidx.compose.material3.Text
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.navigation.NavType
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.rememberNavController
import androidx.navigation.navArgument
import androidx.test.ext.junit.runners.AndroidJUnit4
import com.aigamestudio.pong.game.Side
import com.aigamestudio.pong.ui.GameOverScreen
import com.aigamestudio.pong.ui.MenuScreen
import com.aigamestudio.pong.ui.PongTheme
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/**
 * Navigation flows between the three Pong screens, exercising the same route
 * contract as `MainActivity`: PLAY -> game, PLAY AGAIN -> game, MENU -> menu.
 *
 * The `game` destination is stubbed because gameplay itself is covered by the
 * JVM engine tests; these tests assert the screen wiring only.
 */
@RunWith(AndroidJUnit4::class)
class PongNavigationTest {

    @get:Rule
    val compose = createComposeRule()

    private fun setNavigationContent() {
        compose.setContent {
            PongTheme {
                val nav = rememberNavController()
                NavHost(navController = nav, startDestination = "menu") {
                    composable("menu") {
                        Column {
                            MenuScreen(onPlay = { nav.navigate("game") })
                            Button(onClick = { nav.navigate("gameover/LEFT/11/9") }) {
                                Text("GO GAMEOVER")
                            }
                        }
                    }

                    composable("game") {
                        Text("GAME STUB")
                    }

                    composable(
                        route = "gameover/{winner}/{left}/{right}",
                        arguments = listOf(
                            navArgument("winner") { type = NavType.StringType },
                            navArgument("left") { type = NavType.IntType },
                            navArgument("right") { type = NavType.IntType },
                        ),
                    ) { entry ->
                        val winnerName = entry.arguments?.getString("winner").orEmpty()
                        val winner = Side.entries.firstOrNull { it.name == winnerName } ?: Side.LEFT
                        val left = entry.arguments?.getInt("left") ?: 0
                        val right = entry.arguments?.getInt("right") ?: 0
                        GameOverScreen(
                            winner = winner,
                            leftScore = left,
                            rightScore = right,
                            onPlayAgain = { nav.navigate("game") { popUpTo("menu") } },
                            onMenu = { nav.popBackStack("menu", inclusive = false) },
                        )
                    }
                }
            }
        }
        compose.waitForIdle()
    }

    @Test
    fun playOpensTheGameScreen() {
        setNavigationContent()

        compose.onNodeWithText("PLAY").performClick()

        compose.onNodeWithText("GAME STUB").assertIsDisplayed()
    }

    @Test
    fun playAgainOpensTheGameScreen() {
        setNavigationContent()
        compose.onNodeWithText("GO GAMEOVER").performClick()
        compose.waitForIdle()

        compose.onNodeWithText("PLAY AGAIN").performClick()
        compose.waitForIdle()

        compose.onNodeWithText("GAME STUB").assertIsDisplayed()
    }

    @Test
    fun menuReturnsToTheMenuScreen() {
        setNavigationContent()
        compose.onNodeWithText("GO GAMEOVER").performClick()
        compose.waitForIdle()

        compose.onNodeWithText("MENU").performClick()
        compose.waitForIdle()

        compose.onNodeWithText("GO GAMEOVER").assertIsDisplayed()
    }
}
