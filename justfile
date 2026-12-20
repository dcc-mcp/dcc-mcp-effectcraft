test:
    uv run --python 3.12 --extra dev --extra native-test --with dcc-mcp-core==0.22.2 pytest -p no:cacheprovider

lint:
    uv run --python 3.12 --extra dev ruff check src tests scripts
    uv run --python 3.12 --extra dev ruff format --check src tests scripts

package:
    uv run --python 3.12 --extra dev --with hatchling==1.32.0 python -m build --no-isolation
    uv run --python 3.12 --extra dev python -m twine check dist/*
