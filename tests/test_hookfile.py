import json

import pytest

from hub.adapters import _hookfile
from hub.setup import SetupError

OURS = '"/py/python" "/e/hub.py" hook x pre-tool'
GROUP = {"hooks": [{"type": "command", "command": OURS}]}


def test_empty_groups_we_did_not_touch_stay(tmp_path):
    f = tmp_path / "h.json"
    foreign = {"type": "command", "command": "other"}
    f.write_text(json.dumps({"hooks": {"Stop": [{"hooks": []}, {"matcher": "A", "hooks": [{"type": "command", "command": OURS}]}, {"hooks": [foreign]}]}}), encoding="utf-8")
    _hookfile.merge_hooks(f, {})
    stop = json.loads(f.read_text(encoding="utf-8"))["hooks"]["Stop"]
    assert stop == [{"hooks": []}, {"hooks": [foreign]}]


def test_merge_is_idempotent_and_reports_change(tmp_path):
    f = tmp_path / "h.json"
    assert _hookfile.merge_hooks(f, {"PreToolUse": [GROUP]}) is True
    assert _hookfile.merge_hooks(f, {"PreToolUse": [GROUP]}) is False
    assert len(json.loads(f.read_text(encoding="utf-8"))["hooks"]["PreToolUse"]) == 1


@pytest.mark.parametrize("hooks", [[], "x", {"A": None}, {"A": [None, 5, "s", {"hooks": None}, {"hooks": [None, 3, {"command": 7}]}]}, {"A": {"hooks": []}}])
def test_has_commands_never_raises_on_odd_json(tmp_path, hooks):
    f = tmp_path / "h.json"
    f.write_text(json.dumps({"hooks": hooks}), encoding="utf-8")
    assert _hookfile.has_commands(f, ["hook x pre-tool"]) is False


def test_has_commands_missing_invalid_and_non_object(tmp_path):
    f = tmp_path / "h.json"
    assert _hookfile.has_commands(f, ["a"]) is False
    f.write_text("{kaputt", encoding="utf-8")
    assert _hookfile.has_commands(f, ["a"]) is False
    f.write_text("[1]", encoding="utf-8")
    assert _hookfile.has_commands(f, ["a"]) is False
    with pytest.raises(SetupError):
        _hookfile.merge_hooks(f, {})


def test_has_commands_true_when_present(tmp_path):
    f = tmp_path / "h.json"
    _hookfile.merge_hooks(f, {"PreToolUse": [GROUP]})
    assert _hookfile.has_commands(f, ["hook x pre-tool"]) is True
    assert _hookfile.has_commands(f, ["hook x post-tool"]) is False
