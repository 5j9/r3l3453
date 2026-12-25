from r3l3453.changelog import link_issues
from tests.changelog import PROJECT_NAME_BYTES


def test_link_issues() -> None:
    changelog = (
        b'Fixed issue (#171).\n'
        b'Fixed another issue (#168).\n'
        b'Also fixed (#171).\n'
    )

    modified, result = link_issues(PROJECT_NAME_BYTES, changelog)

    assert modified
    assert result == (
        b'Fixed issue (`#171`_).\n'
        b'Fixed another issue (`#168`_).\n'
        b'Also fixed (`#171`_).\n'
        b'\n\n'
        b'.. _`#168`: https://github.com/5j9/example-project/issues/168\n'
        b'.. _`#171`: https://github.com/5j9/example-project/issues/171\n'
    )


def test_link_issues_existing_definition() -> None:
    changelog = (
        b'Fixed issue (#168).\n'
        b'\n'
        b'.. _`#168`: https://github.com/5j9/example-project/issues/168\n'
    )

    modified, result = link_issues(PROJECT_NAME_BYTES, changelog)

    assert modified
    assert result == (
        b'Fixed issue (`#168`_).\n'
        b'\n'
        b'.. _`#168`: https://github.com/5j9/example-project/issues/168\n'
    )


def test_link_issues_already_linked() -> None:
    changelog = (
        b'Fixed issue (`#168`_).\n'
        b'\n'
        b'.. _`#168`: https://github.com/5j9/example-project/issues/168\n'
    )

    modified, result = link_issues(PROJECT_NAME_BYTES, changelog)

    assert not modified
    assert result == changelog


def test_link_issues_missing_definition() -> None:
    changelog = b'Fixed issue (#168).\n'

    modified, result = link_issues(PROJECT_NAME_BYTES, changelog)

    assert modified
    assert result == (
        b'Fixed issue (`#168`_).\n'
        b'\n\n'
        b'.. _`#168`: https://github.com/5j9/example-project/issues/168\n'
    )


def test_link_issues_no_references() -> None:
    changelog = b'No issue references here.\n'

    modified, result = link_issues(PROJECT_NAME_BYTES, changelog)

    assert not modified
    assert result == changelog


def test_link_issues_append_to_existing_definitions() -> None:
    changelog = (
        b'Fixed issue (#170).\n'
        b'\n'
        b'.. _`#171`: https://github.com/5j9/example-project/issues/171\n'
    )

    modified, result = link_issues(PROJECT_NAME_BYTES, changelog)

    assert modified
    assert result == (
        b'Fixed issue (`#170`_).\n'
        b'\n'
        b'.. _`#171`: https://github.com/5j9/example-project/issues/171\n'
        b'.. _`#170`: https://github.com/5j9/example-project/issues/170\n'
    )


def test_link_issues_append_after_non_definition() -> None:
    changelog = (
        b'Fixed issue (#170).\n'
        b'\n'
        b'.. _`#171`: https://github.com/5j9/example-project/issues/171\n'
        b'\n'
        b'Some trailing content.\n'
    )

    modified, result = link_issues(PROJECT_NAME_BYTES, changelog)

    assert modified
    assert result == (
        b'Fixed issue (`#170`_).\n'
        b'\n'
        b'.. _`#171`: https://github.com/5j9/example-project/issues/171\n'
        b'\n'
        b'Some trailing content.\n'
        b'\n\n'
        b'.. _`#170`: https://github.com/5j9/example-project/issues/170\n'
    )
