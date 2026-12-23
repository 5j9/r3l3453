from tomlkit import parse

from r3l3453.changelog import link_issues

PYPROJECT = parse(
    """
[project]
name = "wikitextparser"
"""
)

PROJECT_NAME = PYPROJECT['project']['name'].encode()


def test_link_issues() -> None:
    changelog = (
        b'Fixed issue (#171).\n'
        b'Fixed another issue (#168).\n'
        b'Also fixed (#171).\n'
    )

    modified, result = link_issues(PROJECT_NAME, changelog)

    assert modified
    assert result == (
        b'Fixed issue (#171_).\n'
        b'Fixed another issue (#168_).\n'
        b'Also fixed (#171_).\n'
        b'\n\n'
        b'.. _168: https://github.com/5j9/wikitextparser/issues/168\n'
        b'.. _171: https://github.com/5j9/wikitextparser/issues/171\n'
    )


def test_link_issues_existing_definition() -> None:
    changelog = (
        b'Fixed issue (#168).\n'
        b'\n'
        b'.. _168: https://github.com/5j9/wikitextparser/issues/168\n'
    )

    modified, result = link_issues(PROJECT_NAME, changelog)

    assert modified
    assert result == (
        b'Fixed issue (#168_).\n'
        b'\n'
        b'.. _168: https://github.com/5j9/wikitextparser/issues/168\n'
    )


def test_link_issues_already_linked() -> None:
    changelog = (
        b'Fixed issue (#168_).\n'
        b'\n'
        b'.. _168: https://github.com/5j9/wikitextparser/issues/168\n'
    )

    modified, result = link_issues(PROJECT_NAME, changelog)

    assert not modified
    assert result == changelog


def test_link_issues_missing_existing_link_definition() -> None:
    changelog = b'Fixed issue (#168_).\n'

    modified, result = link_issues(PROJECT_NAME, changelog)

    assert modified
    assert result == (
        b'Fixed issue (#168_).\n'
        b'\n\n'
        b'.. _168: https://github.com/5j9/wikitextparser/issues/168\n'
    )


def test_link_issues_no_references() -> None:
    changelog = b'No issue references here.\n'

    modified, result = link_issues(PROJECT_NAME, changelog)

    assert not modified
    assert result == changelog
