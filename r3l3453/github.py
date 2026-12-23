from pathlib import Path
from re import MULTILINE, Match, compile as rc, search

from applog import logger
from tomlkit import TOMLDocument

this_dir = Path(__file__).parent


def update_release_workflow(pyproject: TOMLDocument) -> None:
    release_path = Path('.github/workflows/release.yml')
    source = (
        this_dir
        / 'cookiecutter/{{cookiecutter.project_name}}/.github/workflows/release.yml'
    ).read_bytes()

    try:
        different = release_path.read_bytes() != source
    except FileNotFoundError:
        release_path.parent.mkdir(parents=True, exist_ok=True)
        different = True
        logger.warning(
            '`release.yml` will be created. '
            'You must configure GitHub as a trusted publisher on PyPI:\n'
            f'https://pypi.org/manage/project/{pyproject["project"]["name"]}/settings/publishing/\n'
            'Use `pypi` as the environment name.'
        )

    if different:
        release_path.write_bytes(source)


def update_github_actions() -> None:
    """Replace pinned GitHub Action references with @main."""
    workflows = Path('.github/workflows')
    if not workflows.is_dir():
        return

    pattern = rc(
        r"""^([ \t]*(?:-[ \t]+)?uses:[ \t]*)(['"]?)([^'"\s#]+)@([^'"\s#]+)\2([ \t]+#.*)?(\r?\n|$)""",
        MULTILINE,
    )

    for path in workflows.iterdir():
        if path.suffix not in ('.yml', '.yaml'):
            continue

        with path.open(encoding='utf8', newline='') as f:
            content = f.read()

        def replace(m: Match) -> str:
            target = m[3]
            # Ignore local actions and Docker images.
            if target.startswith(('./', 'docker://')):
                return m[0]

            if m[4] == 'main':
                return m[0]

            # Discard obsolete version comments.
            comment = m[5] or ''
            if search(r'#\s*v?\d', comment):
                comment = ''

            return f'{m[1]}{m[2]}{target}@main{m[2]}{comment}{m[6]}'

        updated = pattern.sub(replace, content)

        if updated != content:
            logger.info(f'updating GitHub Actions in {path}')
            with path.open('w', encoding='utf8', newline='') as f:
                f.write(updated)
