from os import listdir, remove
from subprocess import run
from typing import Never

from applog import logger
from tomlkit.container import Container


def check_setup_cfg() -> Never:
    setup_cfg = open('setup.cfg', encoding='utf8').read()
    if 'tests_require' in setup_cfg:
        raise SystemExit(
            '`tests_require` in setup.cfg is deprecated; '
            'use the following sample instead:'
            '\n```'
            '\n[options.extras_require]'
            '\ntests ='
            '\n    pytest'
            '\n    pytest-cov'
            '\n```'
        )
    if 'setup_requires' in setup_cfg:
        raise SystemExit('`setup_requires` is deprecated')
    raise SystemExit('convert setup.cfg to pyproject.toml using `ini2toml`')


def rst_to_md(project: dict, project_entries: set[str]) -> None:
    if project['readme'] != 'README.md':
        logger.warning('changed readme to README.md in pyproject.toml')
        project['readme'] = 'README.md'
    rst_found = False
    for entry in project_entries:
        if entry.endswith('.rst'):
            logger.warning('found %s', entry)
            rst_found = True
    if rst_found:
        raise SystemExit(
            'Migrate root doc files form .rst (reStructuredText) to .md (Markdown).'
        )


def check_no_old_conf(project_entries: set[str], ignore_dist: bool) -> None:
    if 'r3l3453.json' in project_entries:
        logger.warning(
            'Removed r3l3453.json as it is not needed anymore.\n'
            'Version path should be specified in pyproject.toml.'
        )
        remove('r3l3453.json')

    if 'setup.py' in project_entries:
        raise SystemExit(
            '\nsetup.py was found\nTry `setuptools-py2cfg` to '
            'convert setup.py to setup.cfg and '
            'then convert setup.cfg to pyproject.toml using `ini2toml`'
        )

    if 'setup.cfg' in project_entries:
        check_setup_cfg()

    if 'MANIFEST.in' in project_entries:
        raise SystemExit(
            'Use `source-exclude` in [tool.uv.build-backend] instead of `MANIFEST.in` file.'
            'For example:\n'
            '```\n'
            '[tool.uv.build-backend]\n'
            "source-include = ['doc/**']\n"
            "source-exclude = ['doc/*.html']\n"
            '```\n'
            'For more infor refer to:\n'
            'https://docs.astral.sh/uv/concepts/build-backend/#file-inclusion-and-exclusion'
        )

    if 'pytest.ini' in project_entries:
        logger.warning(
            'Removed pytest.ini; settings will be added to pyproject.toml.'
        )
        remove('pytest.ini')

    uv_rm = run(('git', 'rm', '--cached', 'uv.lock'), capture_output=True)
    if uv_rm.returncode == 0:
        raise SystemExit(
            'Removed uv.lock from git. This change needs to be committed. '
            'Assuming the file is already in global .gitignore else add it.'
        )

    if (
        not ignore_dist
        and 'dist' in project_entries
        and (dist_entries := listdir('./dist'))
    ):
        raise SystemExit(
            '`dist` directory exists and is not empty. Entries:\n'
            f'{dist_entries}\n'
            'Clear it or use `--ignore-dist` option.'
        )


def check_flit(tool: Container) -> str | None:
    flit = tool.get('flit')
    if flit is None:
        return
    logger.warning(
        '[tool.flit] settings found. Need to migrate the build-backend from flit to uv.\n'
        'https://docs.astral.sh/uv/concepts/build-backend/#choosing-a-build-backend'
    )
    del tool['flit']
    try:
        return flit['module']['name']
    except KeyError:
        pass
