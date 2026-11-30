from tools.joyride_draw.completion import command_matches


def test_completes_a_unique_command_with_a_trailing_space():
    assert command_matches("d") == ["draw "]


def test_lists_every_command_for_empty_input():
    assert command_matches("") == ["calibrate ", "draw ", "mode ", "palette ", "quit ", "size "]


def test_unknown_prefix_has_no_matches():
    assert command_matches("x") == []
