"""--like-last keeps working after every run folder has been deleted."""
from types import SimpleNamespace

import pytest

import job_bot


def _args(root):
    return SimpleNamespace(out_root=str(root), role=None, experience=None, countries=None,
                           resume="cv.pdf", hours=None, sources=None)


def test_settings_survive_without_run_folders(tmp_path):
    job_bot.save_settings({"roles": ["sde"], "experience_label": "0-2", "countries": ["IN", "DE"],
                           "hours": 12, "platforms_asked": []}, str(tmp_path))
    args = job_bot.apply_like_last(_args(tmp_path), lambda _m: None)
    assert (args.role, args.experience, args.countries, args.hours) == (["sde"], "0-2", "IN,DE", 12)


def test_no_run_and_no_settings_still_says_so(tmp_path):
    with pytest.raises(SystemExit, match="no earlier run found"):
        job_bot.apply_like_last(_args(tmp_path), lambda _m: None)
