from contextlib import nullcontext
from io import BytesIO
from typing import Never

import pytest
from tomlkit import parse

from r3l3453.changelog import prepare_for_release

PYPROJECT = parse(
    """
[project]
name = "example-project"
"""
)


def run_prepare_for_release(
    monkeypatch: pytest.MonkeyPatch,
    changelog: bytes,
    *,
    simulation: bool = False,
    release_version: str = '1.2.3',
    ignore_changelog_version: bool = False,
) -> tuple[bool, bytes]:
    file = BytesIO(changelog)

    def fake_open(file_path: str, mode: str) -> nullcontext[BytesIO]:
        assert file_path == 'CHANGELOG.rst'
        assert mode == 'rb+'
        return nullcontext(file)

    monkeypatch.setattr('builtins.open', fake_open)

    result = prepare_for_release(
        release_version,
        ignore_changelog_version,
        simulation,
        PYPROJECT,
    )
    return result, file.getvalue()


def test_prepare_for_release_both_changes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    changelog = b'Unreleased\n----------\n* Fixed something (#123)\n'

    result, actual = run_prepare_for_release(monkeypatch, changelog)

    assert result
    assert actual.startswith(b'v1.2.3 (')
    assert b'(#123_)' in actual
    assert (
        b'.. _123: https://github.com/5j9/example-project/issues/123\n'
    ) in actual


def test_prepare_for_release_only_links_issues(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    changelog = b'v1.2.3\n------\n* Fixed something (#123)\n'

    result, actual = run_prepare_for_release(monkeypatch, changelog)

    assert result
    assert b'(#123_)' in actual
    assert b'.. _123:' in actual


def test_prepare_for_release_only_updates_version(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    changelog = b'Unreleased\n----------\n* Fixed something\n'

    result, actual = run_prepare_for_release(monkeypatch, changelog)

    assert result
    assert actual.startswith(b'v1.2.3 (')


def test_prepare_for_release_no_changes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    changelog = b'v1.2.3\n------\n* Nothing to do\n'

    result, actual = run_prepare_for_release(monkeypatch, changelog)

    assert result
    assert actual == changelog


def test_prepare_for_release_simulation(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    changelog = b'Unreleased\n----------\n* Fixed something (#123)\n'

    result, actual = run_prepare_for_release(
        monkeypatch, changelog, simulation=True
    )

    assert result
    assert actual == changelog
    assert 'replace the "Unreleased" section' in caplog.text


def test_prepare_for_release_version_mismatch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    changelog = b'v1.2.2\n------\n* Something\n'

    with pytest.raises(SystemExit, match='does not match release_version'):
        run_prepare_for_release(monkeypatch, changelog, simulation=True)


def test_prepare_for_release_ignored_version_mismatch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    changelog = b'v1.2.2\n------\n* Something\n'

    result, actual = run_prepare_for_release(
        monkeypatch,
        changelog,
        ignore_changelog_version=True,
    )

    assert result
    assert actual == changelog


def test_prepare_for_release_missing_changelog(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_open(file_path: str, mode: str) -> Never:
        raise FileNotFoundError

    monkeypatch.setattr('builtins.open', fake_open)

    assert not prepare_for_release(
        '1.2.3',
        False,
        False,
        PYPROJECT,
    )
