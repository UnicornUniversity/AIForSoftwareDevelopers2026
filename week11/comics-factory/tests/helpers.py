from __future__ import annotations

from comic_factory.llm.client import FakeLLM


def sequence_llm(*answers):
    """FakeLLM that returns each answer in turn, then repeats the last."""
    state = {"index": 0}

    def responder(stage, key, user):
        index = min(state["index"], len(answers) - 1)
        state["index"] += 1
        return answers[index]

    return FakeLLM(responder=responder)
