from contextlib import nullcontext
from types import SimpleNamespace

import tomlkit
from pytest import LogCaptureFixture, MonkeyPatch

import r3l3453


def test_check_build_system_updates_template_values(
    monkeypatch: MonkeyPatch,
) -> None:
    project = tomlkit.parse("""
[build-system]
requires = ["uv_build>=0.8.3,<0.9.0"]
build-backend = "uv_build"
custom-key = "keep me"
""")
    template = tomlkit.parse("""
[build-system]
requires = ["uv_build>=0.14.0"]
build-backend = "uv_build"
""")

    monkeypatch.setattr(r3l3453, 'cc_pyproject', template)
    monkeypatch.setattr(r3l3453, 'pyproject', project, raising=False)

    r3l3453.check_build_system(rewrite=False)

    build_system = project['build-system']
    assert build_system['requires'] == ['uv_build>=0.14.0']
    assert build_system['build-backend'] == 'uv_build'
    assert build_system['custom-key'] == 'keep me'


def test_check_build_system_rewrite_replaces_table(
    monkeypatch: MonkeyPatch,
) -> None:
    project = tomlkit.parse("""
[build-system]
requires = ["old requirement"]
custom-key = "remove me"
""")
    template = tomlkit.parse("""
[build-system]
requires = ["uv_build>=0.14.0"]
build-backend = "uv_build"
""")

    monkeypatch.setattr(r3l3453, 'cc_pyproject', template)
    monkeypatch.setattr(r3l3453, 'pyproject', project, raising=False)

    r3l3453.check_build_system(rewrite=True)

    build_system = project['build-system']
    assert build_system['requires'] == ['uv_build>=0.14.0']
    assert build_system['build-backend'] == 'uv_build'
    assert 'custom-key' not in build_system


def test_check_build_system_missing_table(
    monkeypatch: MonkeyPatch, caplog: LogCaptureFixture
) -> None:
    project = tomlkit.parse('name = "example"\n')
    template = tomlkit.parse("""
[build-system]
requires = ["uv_build>=0.14.0"]
build-backend = "uv_build"
""")

    monkeypatch.setattr(r3l3453, 'cc_pyproject', template)
    monkeypatch.setattr(r3l3453, 'pyproject', project, raising=False)

    r3l3453.check_build_system(rewrite=False)

    assert 'build-system' not in project
    assert '--rewrite-build-system' in caplog.text


def test_main_updates_markdown_changelog(monkeypatch: MonkeyPatch) -> None:
    calls = []

    def stub(*_: object, **__: object) -> None:
        pass

    for name in (
        'update_pyproject_toml',
        'update_release_workflow',
        'update_github_actions',
        'check_git_status',
        'commit_and_tag',
        'commit',
    ):
        monkeypatch.setattr(r3l3453, name, stub)

    version_manager = SimpleNamespace(bump=lambda _: '1.2.3')
    monkeypatch.setattr(
        r3l3453, 'VersionManager', lambda: nullcontext(version_manager)
    )
    monkeypatch.setattr(r3l3453, 'listdir', lambda _: ['CHANGELOG.md'])
    monkeypatch.setattr(
        r3l3453,
        'pyproject',
        {'build-system': {}, 'project': {'urls': {'github': 'url'}}},
        raising=False,
    )
    # main() assigns these globals; register them so they get restored
    monkeypatch.setattr(r3l3453, 'simulation', False)
    monkeypatch.setattr(r3l3453, 'project_entries', set(), raising=False)
    monkeypatch.setattr(
        r3l3453, 'prepare_for_release', lambda **_: calls.append('prepare')
    )
    monkeypatch.setattr(
        r3l3453, 'changelog_add_unreleased', lambda _: calls.append('add')
    )

    r3l3453.main(release_as_is=True, push=False)

    assert calls == ['prepare', 'add']
