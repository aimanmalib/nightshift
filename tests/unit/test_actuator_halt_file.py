"""The actuator's halt file fails closed: missing = not halted, unreadable or garbled = halted (red team, 30 Nov)."""

import pytest
from actuator.state import State


@pytest.mark.parametrize("body,halted", [
    (None, False),                       # no file yet: a fresh box is not halted
    ('{"halted": false}', False),        # what resume writes
    ('{"halted": true}', True),          # what halt writes
    ("{garbled", True),                  # cannot be parsed: fail closed
    ("[1, 2]", True),                    # valid JSON of the wrong shape: fail closed
])
def test_halt_file_states(tmp_path, body, halted):
    state = State(folder=tmp_path, ttl_s=120)
    if body is not None:
        state.halt_file.write_text(body)
    assert state.halted() is halted


def test_halt_file_that_is_a_folder_counts_as_halted(tmp_path):
    state = State(folder=tmp_path, ttl_s=120)
    state.halt_file.mkdir()              # IsADirectoryError is an OSError, not "missing"
    assert state.halted() is True


def test_halt_then_resume_round_trip(tmp_path):
    state = State(folder=tmp_path, ttl_s=120)
    state.halt("test")
    assert state.halted() is True
    state.resume("test")
    assert state.halted() is False
