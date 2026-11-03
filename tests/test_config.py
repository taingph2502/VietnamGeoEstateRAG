from datetime import date
from pathlib import Path

import pytest
from pydantic import ValidationError

from geoestate.config import Settings

EXAMPLE = Path(__file__).parents[1] / ".env.example"


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)


def test_example_file_is_complete_and_matches_the_defaults():
    declared = {
        line.split("=")[0].lower()
        for line in EXAMPLE.read_text(encoding="utf-8").splitlines()
        if line and not line.startswith("#")
    }
    assert declared == set(Settings.model_fields)

    settings = Settings(_env_file=EXAMPLE)
    for name, field in Settings.model_fields.items():
        if not field.is_required():
            assert getattr(settings, name) == field.default, name
    assert settings.data_date == date(2026, 10, 4)


def test_passwords_are_required_and_hidden():
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
    assert "geoestate-local" not in repr(Settings(_env_file=EXAMPLE))
