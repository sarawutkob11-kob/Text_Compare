"""Next/Previous Difference: Previous with nothing selected goes to the last group. Synthetic data only."""


def prepared(app, n):
    app.diff_blocks = [(i * 10 + 1, i * 10 + 2) for i in range(n)]
    app.current_diff_index = -1
    seen = []
    app._highlight_current_diff = lambda: seen.append(app.current_diff_index)
    return seen


def test_prev_from_nothing_selected_goes_to_last(app):
    seen = prepared(app, 4)
    app._goto_prev_diff()
    assert seen == [3]


def test_prev_wraps_from_first_to_last(app):
    seen = prepared(app, 4)
    app.current_diff_index = 0
    app._goto_prev_diff()
    assert seen == [3]


def test_prev_steps_back(app):
    seen = prepared(app, 4)
    app.current_diff_index = 2
    app._goto_prev_diff()
    assert seen == [1]


def test_next_from_nothing_selected_goes_to_first_and_wraps(app):
    seen = prepared(app, 3)
    app._goto_next_diff()
    app._goto_next_diff()
    app._goto_next_diff()
    app._goto_next_diff()
    assert seen == [0, 1, 2, 0]


def test_single_group_and_no_groups(app):
    seen = prepared(app, 1)
    app._goto_prev_diff()
    assert seen == [0]
    seen = prepared(app, 0)
    app._goto_prev_diff()
    app._goto_next_diff()
    assert seen == [] and app.current_diff_index == -1
