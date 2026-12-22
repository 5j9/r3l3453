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
