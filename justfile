# List available recipes
default:
    @just --list

# Lint
lint:
    uv run --with ruff==0.15.16 ruff check payday/ tests/

# Format code
format:
    uv run --with ruff==0.15.16 ruff format payday/ tests/

# Type check
typecheck:
    uv run --with pyright==1.1.410 pyright payday/

# Run tests
test:
    uv run python -m unittest discover -v -s tests

# Run payday (default config: payday.json)
run config="payday.json":
    uv run python -m payday --config {{config}}

# Run all checks
check: lint format typecheck test
    @echo "All checks passed."

# Remove caches
clean:
    find payday -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
    find payday -type d -name .ruff_cache -exec rm -rf {} + 2>/dev/null || true
    find tests -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
