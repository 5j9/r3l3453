from datetime import UTC, datetime
from re import MULTILINE, compile as rc, findall, match, search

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


def link_issues(project_name: bytes, changelog: bytes) -> tuple[bool, bytes]:
    # (#12) -> ([#12]), skipping link targets such as [text](#12)
    pattern = rc(rb'(?<!\])\(#(\d+)\)')
    issues = set[bytes](pattern.findall(changelog))

    if not issues:
        return False, changelog

    changelog = pattern.sub(rb'([#\1])', changelog)

    definitions = set[bytes](findall(rb'^\[#(\d+)\]:', changelog, MULTILINE))

    missing = sorted(issues - definitions, key=int)

    if missing:
        changelog = changelog.rstrip()
        separator = (
            b'\n' if search(rb'\n\[#\d+\]: [^\n]*\Z', changelog) else b'\n\n'
        )
        changelog += separator + b''.join(
            b'[#%(number)s]: https://github.com/5j9/%(project_name)s/issues/%(number)s\n'
            % {b'number': number, b'project_name': project_name}
            for number in missing
        )

    return True, changelog


def prepare_for_release(
    release_version: str,
    ignore_changelog_version: bool,
    project_name: str,
) -> None:
    """Prepare CHANGELOG.md for a release.

    "Unreleased" and "CHANGELOG" are the recommendations of
        https://keepachangelog.com/ .
    """
    with open('CHANGELOG.md', 'rb+') as f:
        changelog = f.read()
        issues_modified, changelog = link_issues(
            project_name.encode(), changelog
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
