import pytest

from r3l3453.changelog import link_issues
from tests.changelog import PROJECT_NAME_BYTES


def link(number: int) -> bytes:
    return b'[#%d](https://github.com/5j9/example-project/issues/%d)' % (
        number,
        number,
    )


def test_link_issues() -> None:
    changelog = (
        b'Fixed issue (#171).\n'
        b'Fixed another issue (#168).\n'
        b'Also fixed (#171).\n'
    )

    modified, result = link_issues(PROJECT_NAME_BYTES, changelog)

    assert modified
    assert result == (
        b'Fixed issue (%b).\nFixed another issue (%b).\nAlso fixed (%b).\n'
    ) % (link(171), link(168), link(171))


def test_link_issues_mixed_linked_and_unlinked() -> None:
    changelog = b'Old (%b).\nNew (#170).\n' % link(168)

    modified, result = link_issues(PROJECT_NAME_BYTES, changelog)

    assert modified
    assert result == b'Old (%b).\nNew (%b).\n' % (link(168), link(170))


@pytest.mark.parametrize(
    'changelog',
    [
        b'No issue references here.\n',
        b'Fixed issue (%b).\n' % link(168),
        b'See [the section](#123).\n',
    ],
    ids=['no-references', 'already-linked', 'anchor-link'],
)
def test_link_issues_unchanged(changelog: bytes) -> None:
    modified, result = link_issues(PROJECT_NAME_BYTES, changelog)

    assert not modified
    assert result == changelog
