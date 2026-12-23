from pathlib import Path

import pytest

from r3l3453.github import update_github_actions


@pytest.fixture
def workflows_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    workflows = tmp_path / '.github' / 'workflows'
    workflows.mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    return workflows


@pytest.mark.parametrize(
    ('source', 'expected'),
    [
        (
            'uses: actions/checkout@v4\n',
            'uses: actions/checkout@main\n',
        ),
        (
            'uses: actions/checkout@abc123 # v4\n',
            'uses: actions/checkout@main\n',
        ),
        (
            'uses: actions/checkout@main\n',
            'uses: actions/checkout@main\n',
        ),
        (
            'uses: ./local-action\n',
            'uses: ./local-action\n',
        ),
        (
            'uses: docker://alpine:3\n',
            'uses: docker://alpine:3\n',
        ),
        (
            'uses: actions/checkout@v4 # Keep this comment\n',
            'uses: actions/checkout@main # Keep this comment\n',
        ),
        (
            "uses: 'actions/checkout@v4'\n",
            "uses: 'actions/checkout@main'\n",
        ),
        (
            'uses: "actions/checkout@v4"\n',
            'uses: "actions/checkout@main"\n',
        ),
    ],
)
def test_update_github_actions(
    workflows_dir: Path, source: str, expected: str
) -> None:
    workflow = workflows_dir / 'test.yml'
    workflow.write_text(source, encoding='utf8')

    update_github_actions()

    assert workflow.read_text(encoding='utf8') == expected


def test_update_multiple_actions(workflows_dir: Path) -> None:
    workflow = workflows_dir / 'test.yml'
    workflow.write_text(
        'name: Test\n'
        'jobs:\n'
        '  test:\n'
        '    steps:\n'
        '      - uses: actions/checkout@v4\n'
        '      - uses: actions/setup-python@v5\n'
        '      - run: echo "hello"\n',
        encoding='utf8',
    )

    update_github_actions()

    assert workflow.read_text(encoding='utf8') == (
        'name: Test\n'
        'jobs:\n'
        '  test:\n'
        '    steps:\n'
        '      - uses: actions/checkout@main\n'
        '      - uses: actions/setup-python@main\n'
        '      - run: echo "hello"\n'
    )


def test_update_yaml_files_only(workflows_dir: Path) -> None:
    workflow = workflows_dir / 'test.yml'
    workflow.write_text('uses: actions/checkout@v4\n', encoding='utf8')

    yaml_workflow = workflows_dir / 'test.yaml'
    yaml_workflow.write_text(
        'uses: actions/setup-python@v5\n', encoding='utf8'
    )

    other_file = workflows_dir / 'README.md'
    other_file.write_text('uses: actions/checkout@v4\n', encoding='utf8')

    update_github_actions()

    assert (
        workflow.read_text(encoding='utf8') == 'uses: actions/checkout@main\n'
    )
    assert (
        yaml_workflow.read_text(encoding='utf8')
        == 'uses: actions/setup-python@main\n'
    )
    assert (
        other_file.read_text(encoding='utf8') == 'uses: actions/checkout@v4\n'
    )


def test_update_github_actions_without_workflows_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)

    update_github_actions()
