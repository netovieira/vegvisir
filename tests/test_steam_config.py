from vmms.steam_config import _set_launch_options_in_text


def test_updates_existing_launch_options():
    text = '"apps"{"892970"{"LaunchOptions"		"old %command%" "other" "x"}}'
    new, changed = _set_launch_options_in_text(text, "892970", '"/opt/vmms" steam-intercept %command%')
    assert changed
    assert 'steam-intercept %command%' in new
    assert '"other" "x"' in new
    assert new.count('"892970"') == 1


def test_inserts_launch_options_into_existing_app():
    text = '"apps"{"892970"{"LastPlayed" "123"}}'
    new, changed = _set_launch_options_in_text(text, "892970", "X %command%")
    assert changed
    assert '"LaunchOptions"' in new
    assert "X %command%" in new


def test_inserts_app_block_when_missing():
    text = '"apps"{"440"{"LaunchOptions" ""}}'
    new, changed = _set_launch_options_in_text(text, "892970", "X %command%")
    assert changed
    assert '"892970"' in new
    assert "X %command%" in new
