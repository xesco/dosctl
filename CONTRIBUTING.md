# Contributing to dosctl

## ⚠️ Important Disclaimer

**No Warranty**: This software is provided "as is" without warranty of any kind, express or implied. Use at your own risk.

**User Responsibility**: You are solely responsible for your actions when using this tool. The author(s) are not liable for any damages, legal issues, or consequences arising from the use of this software.

**Content Disclaimer**: This tool does not host, distribute, or provide any games or software. It is merely a management interface for content you legally obtain elsewhere. The author(s) are not responsible for:
- Any copyright infringement you may cause
- The legality of content you choose to manage with this tool
- Ensuring you have proper licenses for software you use

**Use Responsibly**: Ensure you have proper legal rights to any games or software you manage with this tool. Respect copyright laws and software licenses.

---

## Development Setup

This project uses [uv](https://docs.astral.sh/uv/) for dependency and environment management.

```bash
git clone https://github.com/xesco/dosctl.git
cd dosctl
uv sync
```

Run tests and linting before opening a pull request:

```bash
uv run pytest
uv run ruff check .
```

---

## Commit Message Format

This project uses [Conventional Commits](https://www.conventionalcommits.org/) for automated semantic releases.

### Format

```
<type>[optional scope]: <description>

[optional body]

[optional footer(s)]
```

### Types

Only types that change shipped behavior trigger a release (using semantic-release's default Angular rules):

- **feat**: A new feature (minor version bump)
- **fix**: A bug fix (patch version bump)
- **perf**: Performance improvement (patch version bump)
- **revert**: Reverting a previous commit (patch version bump)
- **docs**: Documentation changes (no version bump)
- **style**: Formatting and code style changes (no version bump)
- **refactor**: Code refactoring without behavior change (no version bump)
- **test**: Adding or updating tests (no version bump)
- **build**: Build system or dependency changes (no version bump)
- **ci**: CI/CD workflow changes (no version bump)
- **chore**: Maintenance tasks (no version bump)

### Breaking Changes

Add `BREAKING CHANGE:` in the footer or use `!` after the type to trigger a major version bump:

```
feat!: remove deprecated API
```

or

```
feat: add new API

BREAKING CHANGE: removes the old API endpoint
```

### Examples

- `feat: add version flag to CLI` → `0.1.0` → `0.2.0`
- `fix: resolve integration test failures` → `0.2.0` → `0.2.1`
- `feat!: redesign command structure` → `0.2.1` → `1.0.0`
- `docs: update README with new examples` → no version change
- `chore: update dependencies` → no version change

### Automatic Process

When you push to `main`:
1. Semantic-release analyzes commit messages since last release
2. Determines version bump based on commit types
3. Updates version in `pyproject.toml` and `__init__.py`
4. Prepends the release notes to `CHANGELOG.md`
5. Creates GitHub release with the same notes
6. Publishes to PyPI automatically
7. Commits `CHANGELOG.md` and the version updates back to repo
