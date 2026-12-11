package com.aigamestudio.pong.viewmodel

import androidx.lifecycle.ViewModel
import com.aigamestudio.pong.game.GameEngine
import com.aigamestudio.pong.game.GameState
import com.aigamestudio.pong.game.InputState
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

class GameViewModel : ViewModel() {

    private val _state = MutableStateFlow(GameEngine.newMatch())
    val state: StateFlow<GameState> = _state.asStateFlow()

    @Volatile
    private var input: InputState = InputState()

    fun setInput(value: InputState) {
        input = value
    }

    fun tick(dt: Float) {
        _state.value = GameEngine.update(_state.value, input, dt)
    }
}
