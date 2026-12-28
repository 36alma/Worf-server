# Contributing to Worf

Thank you for helping out. Bug reports, fixes, tests and documentation are all welcome, in English or Hungarian.

Security problems are the exception: report them privately, as described in [SECURITY.md](SECURITY.md).

## Before you start

- For a bug, open an issue with the steps to reproduce it, what you expected and what happened. Remove secrets and personal data from logs.
- For a larger change, open an issue first, so the approach can be agreed on before you spend time on it.

## Development setup

The setup is described in the [README](readme.md#development). In short:

```bash
cp .example_env .env          # fill in the secrets listed in the README
pip install -r app/requirements-dev.txt
pip install pytest pytest-cov httpx flake8 bandit mypy pyright
```

## Checks

Run these from the repository root before you open a pull request:

```bash
flake8 . --max-complexity=10
bandit -r app -ll -ii
pytest tests/unit/
pytest tests/integration/
```

The unit tests need no running services. Integration tests that use PostgreSQL or Redis are skipped when those are not reachable. To run them all, start Redis on port 6379 and PostgreSQL on port 5432 with the user, password and database from `.github/workflows/test.yml`; the user must be allowed to create databases.

CI runs the same checks plus `pip-audit`, and requires at least 65% test coverage. `mypy` and `pyright` also run, but only for information until the existing errors are fixed. Please do not add new ones.

## Pull requests

- Branch from `master` and keep each pull request to one topic.
- Add or update tests for every change in behavior.
- Use commit messages in the form `type(scope): summary`, for example `fix(files): reject expired links`. The scope is optional. Common types are `feat`, `fix`, `docs`, `test`, `refactor` and `chore`.
- When you change a model, add an Alembic migration. Read the generated file before you commit it, and remove changes that do not belong to yours.
- When you add a setting, read it in `app/core/config.py` and document it in `.example_env`.
- Never write secrets or readable personal data to the logs. Use the helpers in `app/core/logger.py` (`pii`, `user_alias`, `redact`).

## License

Worf is licensed under `LGPL-3.0-only`. By submitting a contribution you confirm that you have the right to do so, and you agree that it is published under the same license.
