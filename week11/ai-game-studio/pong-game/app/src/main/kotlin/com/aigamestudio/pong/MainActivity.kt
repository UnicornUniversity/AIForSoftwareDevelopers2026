package com.aigamestudio.pong

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.runtime.Composable
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavType
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.rememberNavController
import androidx.navigation.navArgument
import com.aigamestudio.pong.game.Side
import com.aigamestudio.pong.ui.GameOverScreen
import com.aigamestudio.pong.ui.GameScreen
import com.aigamestudio.pong.ui.MenuScreen
import com.aigamestudio.pong.ui.PongTheme
import com.aigamestudio.pong.viewmodel.GameViewModel

class MainActivity : ComponentActivity() {

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            PongTheme {
                PongNavHost()
            }
        }
    }
}

@Composable
private fun PongNavHost() {
    val navController = rememberNavController()

    NavHost(navController = navController, startDestination = "menu") {
        composable("menu") {
            MenuScreen(onPlay = { navController.navigate("game") })
        }

        composable("game") {
            val gameViewModel: GameViewModel = viewModel()
            GameScreen(
                viewModel = gameViewModel,
                onGameOver = { winner, left, right ->
                    navController.navigate("gameover/${winner.name}/$left/$right") {
                        popUpTo("game") { inclusive = true }
                    }
                },
                onExit = { navController.popBackStack("menu", inclusive = false) },
            )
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
                onPlayAgain = {
                    navController.navigate("game") {
                        popUpTo("menu")
                    }
                },
                onMenu = { navController.popBackStack("menu", inclusive = false) },
            )
        }
    }
}
