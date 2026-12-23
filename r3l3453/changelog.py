from datetime import UTC, datetime
from re import MULTILINE, compile as rc, findall, match

from applog import logger
from tomlkit import TOMLDocument


def _unreleased_to_version(
    changelog: bytes,
    release_version: str,
    ignore_changelog_version: bool,
    simulation: bool,
) -> tuple[bool, bytes]:
    unreleased = match(rb'[Uu]nreleased\n-+\n', changelog)
    if unreleased is None:
        v_match = match(rb'v([\d.]+\w+)\n', changelog)
        if v_match is None:
            raise SystemExit(
                'CHANGELOG.rst does not start with a version or "Unreleased"'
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
            'Use --ignore-changelog-version ignore this error.'
        )

    title = f'v{release_version} ({datetime.now(UTC):%Y-%m-%d})'

    if simulation:
        logger.info(
            f'replace the "Unreleased" section of "CHANGELOG.rst" with "{title}"'
        )
        return False, changelog

    return True, b'%b\n%b\n%b' % (
        title.encode(),
        b'-' * len(title),
        changelog[unreleased.end() :],
    )


def link_issues(project_name: bytes, changelog: bytes) -> tuple[bool, bytes]:
    pattern = rc(rb'\(#(\d+)_?\)')
    issues = set[bytes](pattern.findall(changelog))

    if not issues:
        return False, changelog

    linked_changelog = pattern.sub(rb'(#\1_)', changelog)
    modified = linked_changelog != changelog
    changelog = linked_changelog

    definitions = set[bytes](findall(rb'^\.\. _(\d+):', changelog, MULTILINE))

    missing = sorted(issues - definitions, key=int)

    if missing:
        changelog = (
            changelog.rstrip()
            + b'\n\n\n'
            + b''.join(
                b'.. _%(number)s: https://github.com/5j9/%(project_name)s/issues/%(number)s\n'
                % {b'number': number, b'project_name': project_name}
                for number in missing
            )
        )
        modified = True

    return modified, changelog


def prepare_for_release(
    release_version: str,
    ignore_changelog_version: bool,
    simulation: bool,
    pyproject: TOMLDocument,
) -> bool:
    """Prepare CHANGELOG.rst for a release.

    Return False if changelog does not exist, True otherwise.

    "Unreleased" and "CHANGELOG" are the recommendations of
        https://keepachangelog.com/ .
    """
    try:
        with open('CHANGELOG.rst', 'rb+') as f:
            changelog = f.read()
            issues_modified, changelog = link_issues(
                pyproject['project']['name'].encode(), changelog
            )
            release_modified, changelog = _unreleased_to_version(
                changelog,
                release_version,
                ignore_changelog_version,
                simulation,
            )
            if simulation or not (issues_modified or release_modified):
                return True
            f.seek(0)
            f.write(changelog)
            f.truncate()
    except FileNotFoundError:
        if simulation:
            logger.info('CHANGELOG.rst not found')
        return False
    return True


def changelog_add_unreleased(simulation: bool) -> None:
    if simulation:
        logger.info('adding Unreleased section to CHANGELOG.rst')
        return
    with open('CHANGELOG.rst', 'rb+') as f:
        changelog = f.read()
        f.seek(0)
        f.write(b'Unreleased\n----------\n* \n\n' + changelog)
