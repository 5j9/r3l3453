from tomlkit import parse

PYPROJECT = parse(
    """
[project]
name = "example-project"
"""
)
PROJECT_NAME: str = PYPROJECT['project']['name']
PROJECT_NAME_BYTES = PROJECT_NAME.encode()
