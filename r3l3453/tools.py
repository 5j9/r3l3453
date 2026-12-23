from subprocess import check_output, run

from applog import logger
from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.version import Version
from tomlkit import TOMLDocument
from tomlkit.container import Container

from r3l3453.legacy import check_flit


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


def check_pyrefly(tool: Container, cc_pyproject: TOMLDocument) -> None:
    tool.pop('pyright', None)
    pyrefly = tool.get('pyrefly')
    cc_pyrefly = cc_pyproject['tool']['pyrefly']
    if pyrefly is None:
        tool['pyrefly'] = cc_pyrefly
        return
    pyrefly |= cc_pyrefly


def _merge_ruff_config(tool: Container, cc_pyproject: TOMLDocument) -> None:
    """Merge template into tool with special rules for sub-tables."""
    tool.setdefault('ruff', {})

    for key, value in cc_pyproject['tool']['ruff'].items():
        if key == 'lint':
            tool['ruff'].setdefault('lint', {})
            tool['ruff']['lint'] |= value  # only add/override from template
        else:
            tool['ruff'][key] = value  # full override for everything else


def check_ruff(tool: Container, cc_pyproject: TOMLDocument) -> None:
    if 'isort' in tool:
        del tool['isort']
        logger.warning('[isort] was removed from pyproject; use ruff instead.')
    _merge_ruff_config(tool, cc_pyproject)

    format_output = check_output(['uvx', 'ruff', 'format', '.'])
    if b' reformatted' in format_output:
        raise SystemExit('ruff reformatted files')
    elif b' left unchanged' not in format_output:
        raise SystemExit('Unexpected ruff format output.')

    # ruff may add a unified command for linting and formatting.
    # Waiting for https://github.com/astral-sh/ruff/issues/8232 .
    if run(['uvx', 'ruff', 'check', '--fix']).returncode != 0:
        raise SystemExit('ruff check --fix returned non-zero')


def check_uv(
    tool: Container, pyproject: TOMLDocument, module_name: str | None = None
) -> None:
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


def check_pytest(
    tool: Container,
    cc_pyproject: TOMLDocument,
    project_entries: set[str],
    pyproject: TOMLDocument,
) -> None:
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

    cc_pytest = cc_pyproject['tool']['pytest']
    pytest |= cc_pytest
    dep_groups = pyproject.get('dependency-groups')
    if dep_groups is None:
        return
    dev: list[str] | None = dep_groups.get('dev')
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


def check_tool(
    pyproject: TOMLDocument,
    cc_pyproject: TOMLDocument,
    project_entries: set[str],
) -> None:
    try:
        tool: Container = pyproject['tool']
    except KeyError:
        pyproject['tool'] = cc_pyproject['tool']
        return

    module_name = check_flit(tool)
    check_uv(tool, pyproject, module_name)
    check_pyrefly(tool, cc_pyproject)
    check_ruff(tool, cc_pyproject)
    check_pytest(tool, cc_pyproject, project_entries, pyproject)
    if tool.get('setuptools') is not None:
        logger.warning('Removing setuptools from pyproject; use uv instead.')
        del tool['setuptools']
