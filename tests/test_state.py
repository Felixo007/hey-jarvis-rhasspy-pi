import unittest

from jarvis.state import AssistantState, AssistantStateMachine


class StateTests(unittest.TestCase):
    def test_valid_transition_sequence(self) -> None:
        machine = AssistantStateMachine()
        machine.transition(AssistantState.WAKE_DETECTED)
        machine.transition(AssistantState.LISTENING)
        machine.transition(AssistantState.TRANSCRIBING)
        machine.transition(AssistantState.GENERATING)
        machine.transition(AssistantState.SPEAKING)
        machine.transition(AssistantState.GENERATING)
        machine.reset()
        self.assertEqual(machine.state, AssistantState.IDLE)

    def test_invalid_transition_raises(self) -> None:
        machine = AssistantStateMachine()
        with self.assertRaises(ValueError):
            machine.transition(AssistantState.SPEAKING)
