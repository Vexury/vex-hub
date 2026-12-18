import json

import pytest

from hub.adapters import _hookfile
from hub.setup import SetupError

OURS = '"/py/python" "/e/hub.py" hook x pre-tool'
GROUP = {"hooks": [{"type": "command", "command": OURS}]}
HOOKS = (("PreToolUse", None, "pre-tool"),)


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
def test_missing_never_raises_on_odd_json(tmp_path, hooks):
    f = tmp_path / "h.json"
    f.write_text(json.dumps({"hooks": hooks}), encoding="utf-8")
    assert _hookfile.missing(f, "x", HOOKS) == ["PreToolUse"]


def test_missing_invalid_and_non_object(tmp_path):
    f = tmp_path / "h.json"
    assert _hookfile.missing(f, "x", HOOKS) == ["PreToolUse"]
    f.write_text("{kaputt", encoding="utf-8")
    assert _hookfile.missing(f, "x", HOOKS) == ["PreToolUse"]
    f.write_text("[1]", encoding="utf-8")
    assert _hookfile.missing(f, "x", HOOKS) == ["PreToolUse"]
    with pytest.raises(SetupError):
        _hookfile.merge_hooks(f, {})


def test_missing_checks_per_event(tmp_path):
    f = tmp_path / "h.json"
    _hookfile.merge_hooks(f, {"PreToolUse": [GROUP]})
    assert _hookfile.missing(f, "x", HOOKS) == []
    assert _hookfile.missing(f, "x", HOOKS + (("PostToolUse", None, "pre-tool"),)) == ["PostToolUse"]


def test_prefix_and_interpreter():
    assert _hookfile.prefix_of(OURS) == '"/py/python" "/e/hub.py"'
    assert _hookfile.interpreter(OURS) == "/py/python"
    assert _hookfile.interpreter("& " + OURS) == "/py/python"
    assert _hookfile.interpreter("/usr/bin/python3 /e/hub.py hook x pre-tool") == "/usr/bin/python3"
    assert _hookfile.prefix_of("/usr/bin/python3 /e/hub.py hook x pre-tool") == "/usr/bin/python3 /e/hub.py"
