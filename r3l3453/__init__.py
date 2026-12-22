from typing import Never, Self

from packaging.specifiers import SpecifierSet

__version__ = '0.62.3.dev1'
from datetime import UTC, datetime
from enum import Enum
from os import chdir, getenv, listdir, remove
from pathlib import Path
from re import IGNORECASE, Match, match, search
from shutil import rmtree
from subprocess import (
    PIPE,
    CalledProcessError,
    TimeoutExpired,
    check_call,
    check_output,
    run,
)
from time import sleep
from typing import Annotated, Any

from applog import logger
from cyclopts import App, Parameter
from packaging.requirements import Requirement
from packaging.version import Version
from tomlkit import TOMLDocument, parse
from tomlkit.container import Container

pyproject: Any


class ReleaseType(Enum):
    DEV = 'dev'
    PATCH = 'patch'
    MINOR = 'minor'
    MAJOR = 'major'


simulation = False

warning = logger.warning
info = logger.info
debug = logger.debug


project_entries: set[str]


class VersionManager:
    __slots__ = '_init_file', '_offset', '_trail', '_version'

    def __init__(self) -> None:
        # relative path assuming cwd is root
        path = f'{pyproject["tool"]["uv"]["build-backend"]["module-name"]}/__init__.py'
        file = self._init_file = open(
            path, 'r+', newline='\n', encoding='utf8'
        )
        text = file.read()
        if simulation is True:
            info(f'reading {path}')
            from io import StringIO

            self._init_file = StringIO(text)
        match: Match = search(r'\b__version__\s*=\s*([\'"])(.*?)\1', text)  # type: ignore
        self._offset, end = match.span(2)
        self._trail = text[end:]
        self._version: str = match[2]

    @property
    def init_version(self) -> str:
        return self._version

    @init_version.setter
    def init_version(self, version: str) -> None:
        if simulation:
            info(f'changing init version from {self._version} to {version}')
        else:
            (file := self._init_file).seek(self._offset)
            file.write(version + self._trail)
            file.truncate()
        self._version = version

    def close(self) -> None:
        self._init_file.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        if simulation:  # restore pyproject version
            write_pyproject(pyproject.as_string().encode())
        self.close()

    def _uv_bump(self, *bumps: str) -> str:
        args = ['uv', 'version']

        if pyproject['project']['name'] == 'r3l3453':
            # syncing will fail while r3l3453 is running
            args.append('--no-sync')

        for bump in bumps:
            args += ['--bump', bump]

        # --dry-run fials to report correct version bumps during simulation
        # if simulation:
        #     args.append('--dry-run')

        logger.debug(args)
        cp = run(args, stdout=PIPE, check=True)
        out = cp.stdout.decode().rstrip()
        logger.info(out)
        new_version = out.partition(' => ')[2]
        self.init_version = new_version
        return new_version

    def bump(self, release_type: ReleaseType | None) -> str:
        if release_type is ReleaseType.DEV:
            if '.dev' in self.init_version:
                return self._uv_bump('dev')
            # stable version
            return self._uv_bump('patch', 'dev')

        if release_type is None:
            release_type = get_release_type(self.init_version)
            if simulation is True:
                info(f'{release_type = }')

        # bumping to major/minor/patch will remove pre-release parts
        if release_type is ReleaseType.PATCH:
            try:
                return self._uv_bump('stable')
            except CalledProcessError:  # already on stable version
                return self._uv_bump('patch')
        if release_type is ReleaseType.MINOR:
            return self._uv_bump('minor')
        return self._uv_bump('major')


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


def check_no_old_conf(ignore_dist: bool) -> None:
    entries = project_entries
    if 'r3l3453.json' in entries:
        warning(
            'Removed r3l3453.json as it is not needed anymore.\n'
            'Version path should be specified in pyproject.toml.'
        )
        remove('r3l3453.json')

    if 'setup.py' in entries:
        raise SystemExit(
            '\nsetup.py was found\nTry `setuptools-py2cfg` to '
            'convert setup.py to setup.cfg and '
            'then convert setup.cfg to pyproject.toml using `ini2toml`'
        )

    if 'setup.cfg' in entries:
        check_setup_cfg()

    if 'MANIFEST.in' in entries:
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

    if 'pytest.ini' in entries:
        warning(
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
        ignore_dist is False
        and 'dist' in entries
        and (dist_entries := listdir('./dist'))
    ):
        raise SystemExit(
            '`dist` directory exists and is not empty. Entries:\n'
            f'{dist_entries}\n'
            'Clear it or use `--ignore-dist` option.'
        )


def get_release_type(base_version: str) -> ReleaseType:
    """Return release type by analyzing git commits.

    According to https://www.conventionalcommits.org/en/v1.0.0/ .
    """
    try:
        last_version_tag: str = check_output(
            ('git', 'describe', '--match', 'v[0-9]*', '--abbrev=0')
        )[:-1].decode()
        if simulation is True:
            info(f'{last_version_tag=}')
        # -z: Separate the commits with NULs instead of newlines.
        log = check_output(
            ('git', 'log', '--format=%B', '-z', f'{last_version_tag}..@')
        )
    except CalledProcessError:  # there are no version tags
        warning('No version tags found. Checking all commits...')
        log = check_output(('git', 'log', '--format=%B'))

    if search(rb'(?:\A|\0).*?!:|\nBREAKING CHANGE:', log):
        if base_version.startswith('0.'):
            # Do not bump an early development version to a major release.
            # That type of change should be explicit.
            logger.debug('Ignoring major change in initial development phase.')
            return ReleaseType.MINOR
        return ReleaseType.MAJOR
    if search(rb'(?:\A|\0)feat[(:]', log, IGNORECASE):
        return ReleaseType.MINOR
    return ReleaseType.PATCH


def commit(message: str) -> None:
    args = ('git', 'commit', '--all', f'--message={message}')
    if simulation is True:
        info(' '.join(args))
        return
    check_call(args)


def commit_and_tag(release_version: str) -> None:
    commit(f'release: v{release_version}')
    git_tag = ('git', 'tag', '-a', f'v{release_version}', '-m', '')
    if simulation is True:
        info(' '.join(git_tag))
        return
    check_call(git_tag)


def get_pypi_token() -> str:
    token = getenv('UV_PUBLISH_TOKEN')
    if token is not None:
        return token

    # uv does not support reading .pypirc file.
    # https://github.com/astral-sh/uv/issues/7676
    pypirc = Path.home() / Path('.pypirc')

    from configparser import ConfigParser, Error

    config = ConfigParser()

    try:
        config.read_string(pypirc.read_bytes().decode())
    except FileNotFoundError:
        raise SystemExit(f"Error: .pypirc file not found at '{pypirc}'")
    except Error as e:
        raise SystemExit(f'Error parsing .pypirc file: {e!r}')

    try:
        return config['pypi']['password']
    except KeyError as e:
        raise SystemExit(f"config['pypi']['password'] raised {e!r}")


def upload_to_pypi(timeout: int) -> None:
    # https://docs.astral.sh/uv/guides/package/#building-your-package
    build = ('uv', 'build')
    if simulation is True:
        info(build)
    else:
        check_call(build)

    token = get_pypi_token()
    # https://docs.astral.sh/uv/guides/package/#publishing-your-package
    publish = ['uv', 'publish', '--token']
    if simulation is True:
        # do not print token
        publish.append('<token>')
        info(publish)
        return
    publish.append(token)
    try:
        while True:
            try:
                check_call(publish, timeout=timeout)
            except TimeoutExpired:
                timeout += 30
                info(
                    # use \n to avoid printing at the end of previous line
                    f'\nTimeoutExpired: next timeout: {timeout};'
                    f' retrying until success.'
                )
                continue
            except CalledProcessError:
                info('Retrying CalledProcessError after 2s until success.')
                sleep(2.0)
                continue
            break
    finally:
        rmtree('dist', ignore_errors=True)


def _unreleased_to_version(
    changelog: bytes, release_version: str, ignore_changelog_version: bool
) -> bytes | bool:
    unreleased = match(rb'[Uu]nreleased\n-+\n', changelog)
    if unreleased is None:
        v_match = match(rb'v([\d.]+\w+)\n', changelog)
        if v_match is None:
            raise SystemExit(
                'CHANGELOG.rst does not start with a version or "Unreleased"'
            )
        changelog_version = v_match[1].decode()
        if changelog_version == release_version:
            info("CHANGELOG's version matches release_version")
            return True
        if ignore_changelog_version is not False:
            info('ignoring non-matching CHANGELOG version')
            return True
        raise SystemExit(
            f"CHANGELOG's version ({changelog_version}) does not "
            f'match release_version ({release_version}). '
            'Use --ignore-changelog-version ignore this error.'
        )

    title = f'v{release_version} ({datetime.now(UTC):%Y-%m-%d})'

    if simulation is True:
        info(
            f'replace the "Unreleased" section of "CHANGELOG.rst" with "{title}"'
        )
        return True

    return b'%b\n%b\n%b' % (
        title.encode(),
        b'-' * len(title),
        changelog[unreleased.end() :],
    )


def changelog_unreleased_to_version(
    release_version: str, ignore_changelog_version: bool
) -> bool:
    """Change the title of initial "Unreleased" section to the new version.

    Return False if changelog does not exist, True otherwise.

    "Unreleased" and "CHANGELOG" are the recommendations of
        https://keepachangelog.com/ .
    """
    try:
        with open('CHANGELOG.rst', 'rb+') as f:
            changelog = f.read()
            new_changelog = _unreleased_to_version(
                changelog, release_version, ignore_changelog_version
            )
            if new_changelog is True:
                return True
            f.seek(0)
            f.write(new_changelog)  # type: ignore
            f.truncate()
    except FileNotFoundError:
        if simulation is True:
            info('CHANGELOG.rst not found')
        return False
    return True


def changelog_add_unreleased() -> None:
    if simulation is True:
        info('adding Unreleased section to CHANGELOG.rst')
        return
    with open('CHANGELOG.rst', 'rb+') as f:
        changelog = f.read()
        f.seek(0)
        f.write(b'Unreleased\n----------\n* \n\n' + changelog)


this_dir = Path(__file__).parent
cc_pyproject_content = (
    this_dir
    / 'cookiecutter/{{cookiecutter.project_name}}/pyproject_template.toml'
).read_bytes()
cc_pyproject: TOMLDocument = parse(cc_pyproject_content)


def check_build_system(rewrite: bool) -> None:
    """Update build-system settings from the cookiecutter template.

    Project structure must be flat. (src is not supported yet).
    Namespace packages are not currently supported.

    See:
    https://docs.astral.sh/uv/concepts/build-backend/#namespace-packages
    https://docs.astral.sh/uv/reference/settings/#build-backend_module-name
    """
    if rewrite:
        pyproject['build-system'] = cc_pyproject['build-system']
        return

    try:
        build_system = pyproject['build-system']
    except KeyError:
        info('[build-system] not found. Use --rewrite-build-system to add.')
        return
    build_system |= cc_pyproject['build-system']


def check_pyrefly(tool: Container) -> None:
    tool.pop('pyright', None)
    pyrefly = tool.get('pyrefly')
    cc_pyrefly: Any = cc_pyproject['tool']['pyrefly']
    if pyrefly is None:
        tool['pyrefly'] = cc_pyrefly
        return
    pyrefly |= cc_pyrefly


def _merge_ruff_config(tool: dict) -> None:
    """Merge template into tool with special rules for sub-tables."""
    tool.setdefault('ruff', {})

    for key, value in cc_pyproject['tool']['ruff'].items():
        if key == 'lint':
            tool['ruff'].setdefault('lint', {})
            tool['ruff']['lint'] |= value  # only add/override from template
        else:
            tool['ruff'][key] = value  # full override for everything else


def check_ruff(tool: Container) -> None:
    if 'isort' in tool:
        del tool['isort']
        warning('[isort] was removed from pyproject; use ruff instead.')
    _merge_ruff_config(tool)

    format_output = check_output(['uvx', 'ruff', 'format', '.'])
    if b' reformatted' in format_output:
        raise SystemExit('ruff reformatted files')
    elif b' left unchanged' not in format_output:
        raise SystemExit('Unexpected ruff format output.')

    # ruff may add a unified command for linting and formatting.
    # Waiting for https://github.com/astral-sh/ruff/issues/8232 .
    if run(['uvx', 'ruff', 'check', '--fix']).returncode != 0:
        raise SystemExit('ruff check --fix returned non-zero')


def set_min_ver(req: Requirement, min_version: str) -> None:
    existing = max(
        (
            Version(s.version)
            for s in req.specifier
            if s.operator in ('>=', '>')
        ),
        default=None,
    )
    if existing is not None and existing >= Version(min_version):
        return

    req.specifier = (
        SpecifierSet(s for s in req.specifier if s.operator not in ('>=', '>'))
        & f'>={min_version}'
    )


def check_pytest(tool: Container) -> None:
    pytest = tool.get('pytest')

    if pytest is None:
        if 'tests' not in project_entries:
            return
        tool['pytest'] = cc_pyproject['tool']['pytest']
        return

    if ini_options := pytest.get('ini_options'):
        logger.warning('migrate pytest ini_options to pytest')
        pytest |= ini_options
        del pytest['ini_options']

    cc_pytest: Any = cc_pyproject['tool']['pytest']
    pytest |= cc_pytest
    dep_groups = pyproject.get('dependency-groups')
    if dep_groups is None:
        return
    dev: list | None = dep_groups.get('dev')
    if dev is None:
        return
    dev_reqs = [Requirement(r) for r in dev]

    for i, req in enumerate(dev_reqs):
        name = req.name
        if name == 'pytest':
            set_min_ver(req, '9.2.0')
            dev[i] = str(req)
        if name == 'pytest-asyncio':
            pytest['asyncio_mode'] = 'auto'
            pytest['asyncio_default_test_loop_scope'] = 'session'
            pytest['asyncio_default_fixture_loop_scope'] = 'session'
        if name == 'pytest-aiohutils':
            set_min_ver(req, '0.23.2')
            dev[i] = str(req)


def check_uv(tool: Container, module_name: str | None = None) -> None:
    uv_template = {
        'build-backend': {
            'module-root': '',
            'module-name': module_name
            or pyproject['project']['name']
            .replace('.', '_')
            .replace('-', '_'),
        }
    }
    uv = tool.setdefault('uv', uv_template)
    if uv is uv_template:
        return
    # if some other uv setting like [tool.uv.sources] exists
    uv.setdefault('build-backend', uv_template['build-backend'])


def check_flit(tool: Container) -> str | None:
    flit = tool.get('flit')
    if flit is None:
        return
    warning(
        '[tool.flit] settings found. Need to migrate the build-backend from flit to uv.\n'
        'https://docs.astral.sh/uv/concepts/build-backend/#choosing-a-build-backend'
    )
    del tool['flit']
    try:
        return flit['module']['name']
    except KeyError:
        pass


def check_tool() -> None:
    try:
        tool: Container = pyproject['tool']
    except KeyError:
        pyproject['tool'] = cc_pyproject['tool']
        return

    module_name = check_flit(tool)
    check_uv(tool, module_name)
    check_pyrefly(tool)
    check_ruff(tool)
    check_pytest(tool)
    if tool.get('setuptools') is not None:
        warning('Removing setuptools from pyproject; use uv instead.')
        del tool['setuptools']


def check_version(project: TOMLDocument) -> None:
    if 'version' not in project:
        info('copying __init__ version to project.version')
        project['version'] = VersionManager().init_version

    # uv does not support dynamic version
    dynamic: list[str] | None = project.get('dynamic')
    if dynamic is None:
        return
    if 'version' in dynamic:
        info('removing version from project.dynamic')
        if len(dynamic) == 1:
            del project['dynamic']
        else:
            dynamic.remove('version')


def check_project() -> None:
    project = pyproject.get('project')
    if project is None:
        pyproject['project'] = cc_pyproject['project']
        raise SystemExit(
            'pyproject.toml did not have a [project] section. '
            '`requires-python` field is required.'
        )
    check_version(project)
    if project.get('requires-python') is None:
        required_python = input(
            'What is the minimum required python version for this project? (e.g. 3.12)\n'
        )
        project['requires-python'] = required_python
    if project.get('urls') is None:
        if (name := project.get('name')) is not None:
            warning('adding GitHub link to project urls')
            project['urls'] = {'GitHub': f'https://github.com/5j9/{name}'}


# @cache
# def fill_cookiecutter_template(match: Match):
#     return input(f'Enter the replacement value for {match[0]}:\n')


def write_pyproject(content: bytes) -> None:
    debug('writing to pyproject.toml')
    with open('pyproject.toml', 'wb') as f:
        f.write(content)


def update_release_workflow() -> None:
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


def update_pyproject_toml(
    rewrite_build_system: bool, skip_checks: bool = False
) -> TOMLDocument:
    # https://packaging.python.org/tutorials/packaging-projects/
    global pyproject
    try:
        with open('pyproject.toml', 'rb') as f:
            pyproject_content = f.read()
    except FileNotFoundError:
        write_pyproject(cc_pyproject_content)
        raise SystemExit('pyproject.toml did not exist. Template was created.')

    pyproject = parse(pyproject_content)

    if skip_checks:
        return pyproject

    try:
        check_tool()
        check_build_system(rewrite_build_system)
        check_project()
    finally:
        new_pyproject_content = pyproject.as_string().encode()
        if new_pyproject_content != pyproject_content:
            write_pyproject(new_pyproject_content)

    return pyproject


def check_git_status(ignore_git_status: bool) -> None:
    status = check_output(('git', 'status', '--porcelain'))
    if status:
        if ignore_git_status:
            info(f'ignoring git status:\n{status.decode()}')
        else:
            raise SystemExit(
                'git status is not clean. Use --ignore-git-status to ignore this error.'
            )
    branch = (
        check_output(('git', 'branch', '--show-current')).rstrip().decode()
    )
    if branch not in ('master', 'main'):
        if ignore_git_status:
            info(f'ignoring git branch ({branch} not being main or master.')
        else:
            raise SystemExit(
                f'git is on {branch} branch (not main or master). '
                'Use --ignore-git-status to ignore this error.'
            )


def reset_and_delete_tag(release_version: str) -> None:
    info('reset_and_delete_tag')
    check_call(['git', 'reset', '@^'])
    check_call(['git', 'tag', '--delete', f'v{release_version}'])


app = App(version=__version__)


@app.default
def main(
    *,
    release_type: ReleaseType | None = None,
    local_upload: bool = False,
    push: bool = True,
    simulate: Annotated[bool, Parameter(('--simulate', '-s'))] = False,
    path: str | None = None,
    ignore_changelog_version: bool = False,
    ignore_git_status: Annotated[
        bool, Parameter(('--ignore-git-status', '-i'))
    ] = False,
    ignore_dist: bool = False,
    timeout: int = 90,
    rewrite_build_system: bool = False,
    release_as_is: bool = False,
) -> None:
    global simulation, project_entries
    simulation = simulate
    info(f'r3l3453 v{__version__}')
    if path is not None:
        chdir(path)

    project_entries = set(listdir('.'))
    if not release_as_is:
        check_no_old_conf(ignore_dist)
    update_pyproject_toml(rewrite_build_system, skip_checks=release_as_is)

    if 'build-system' not in pyproject:
        return

    if not local_upload:
        update_release_workflow()
    check_git_status(ignore_git_status)

    with VersionManager() as version_manager:
        release_version = version_manager.bump(release_type)
        changelog_exists = changelog_unreleased_to_version(
            release_version, ignore_changelog_version
        )
        commit_and_tag(release_version)

        if local_upload:
            try:
                upload_to_pypi(timeout)
            except BaseException as e:
                reset_and_delete_tag(release_version)
                if isinstance(e, KeyboardInterrupt):
                    info('KeyboardInterrupt')
                    return
                raise

        # prepare next dev0
        new_dev_version = version_manager.bump(ReleaseType.DEV)
        if changelog_exists:
            changelog_add_unreleased()
        commit(f'chore(__version__): bump to {new_dev_version}')

    if push is False:
        return

    if simulation is True:
        info('git push')
        return

    while True:
        try:
            run(
                ('git', 'push', '--follow-tags'),
                capture_output=True,
                check=True,
            )
        except CalledProcessError as err:
            if err.stderr.startswith(
                b'fatal: No configured push destination.'
            ):
                raise SystemExit(
                    'No configured push destination. Try:\n'
                    'git remote add origin https://github.com/your-username/your-repo-name.git'
                )
            print(err.stdout.decode())
            print(err.stderr.decode())
            warning(
                'CalledProcessError on git push. Will retry after 5s until success.'
            )
            sleep(5)
            continue
        break


@app.command
def init() -> None:
    try:
        from cookiecutter.main import cookiecutter
    except ImportError:
        raise SystemExit(
            'Install r3l3453 with the [init] extra to use this command.'
        ) from None

    cookiecutter_dir = this_dir / 'cookiecutter'
    cookiecutter(str(cookiecutter_dir))
