from datetime import UTC, datetime
from re import compile as rc, match

from applog import logger


def _unreleased_to_version(
    changelog: bytes,
    release_version: str,
    ignore_changelog_version: bool,
) -> tuple[bool, bytes]:
    unreleased = match(rb'# [Uu]nreleased[ \t]*(?=\r?\n)', changelog)
    if unreleased is None:
        v_match = match(rb'# v([\d.]+\w*)', changelog)
        if v_match is None:
            raise SystemExit(
                'CHANGELOG.md does not start with a version or "Unreleased"'
            )
        changelog_version = v_match[1].decode()
        if changelog_version == release_version:
            logger.info("CHANGELOG's version matches release_version")
            return False, changelog
        if ignore_changelog_version is not False:
            logger.info('ignoring non-matching CHANGELOG version')
            return False, changelog
        raise SystemExit(
            f"CHANGELOG's version ({changelog_version}) does not "
            f'match release_version ({release_version}). '
            'Use --ignore-changelog-version to ignore this error.'
        )

    title = f'# v{release_version} ({datetime.now(UTC):%Y-%m-%d})'

    return True, title.encode() + changelog[unreleased.end() :]


def link_issues(github_url: bytes, changelog: bytes) -> tuple[bool, bytes]:
    changelog, count = rc(rb'(?<!\])\(#(\d+)\)').subn(
        rb'([#\1](%b/issues/\1))' % github_url,
        changelog,
    )
    return count > 0, changelog


def prepare_for_release(
    *,
    release_version: str,
    ignore_changelog_version: bool,
    github_url: str,
) -> None:
    """Prepare CHANGELOG.md for a release.

    "Unreleased" and "CHANGELOG" are the recommendations of
        https://keepachangelog.com/ .
    """
    with open('CHANGELOG.md', 'rb+') as f:
        changelog = f.read()
        issues_modified, changelog = link_issues(
            github_url.removesuffix('/').removesuffix('.git').encode(),
            changelog,
        )
        release_modified, changelog = _unreleased_to_version(
            changelog,
            release_version,
            ignore_changelog_version,
        )
        if not (issues_modified or release_modified):
            return
        f.seek(0)
        f.write(changelog)
        f.truncate()


def changelog_add_unreleased(simulation: bool) -> None:
    if simulation:
        logger.info('adding Unreleased section to CHANGELOG.md')
        return
    with open('CHANGELOG.md', 'rb+') as f:
        changelog = f.read()
        f.seek(0)
        f.write(b'# Unreleased\n\n- \n\n' + changelog)
