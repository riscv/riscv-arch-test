# Contributing to RISC-V Architectural Certification Tests

Your inputs are welcome and greatly appreciated! We want to make contributing to this project as easy and transparent as possible, whether it's:

- Reporting a bug
- Discussing the current state of the code
- Submitting a fix
- Proposing new tests or coverpoints
- Becoming a maintainer

## Development Setup

Before contributing, make sure you have the development environment set up. Refer to the [README](./README.md#getting-started) for full installation and setup instructions.

In addition to the runtime prerequisites, contributors should set up the following development tools:

### Pre-commit Hooks

This project uses [`prek`](https://prek.j178.dev/) (a fast, drop-in replacement for [`pre-commit`](https://pre-commit.com/)) to run automated checks before each commit, including linting, formatting, type checking, and spell checking. `prek` is pinned in [`.mise.toml`](./.mise.toml) and installed automatically by `mise`. Install the Git hooks with:

```bash
mise run prek-install
```

Once installed, the hooks will run automatically on `git commit`. You can also run them manually on all files with:

```bash
mise run prek
```

(`mise run` works whether or not `mise` is activated in your shell; the underlying commands are `prek install` and `prek run --all-files`.)

### Code Quality Tools

All Python code must pass the following checks:

- **[Ruff](https://docs.astral.sh/ruff/)** for linting and formatting
- **[Pyright](https://github.com/microsoft/pyright)** for type checking

These tools are run automatically by the prek hooks, but can also be run manually:

```bash
# Lint and type check
make lint

# Auto-fix lint issues
make lint-fix

# Format code
make format
```

All Python code should include type hints. Configuration for Ruff and Pyright is in [`pyproject.toml`](./pyproject.toml).

## Pull Requests

Pull requests are the best way to propose changes to the codebase. We actively welcome your pull requests:

1. Open an issue first, or comment on an existing one, and wait for a maintainer to agree that the change is wanted. PRs without an agreed issue may be closed without review.
2. Fork the repo and create your branch from `act4`.
3. Set up prek hooks and ensure all checks pass (see [Development Setup](#development-setup)).
4. If you have added or modified tests, ensure they compile and pass by running `make` with an appropriate [DUT configuration](./README.md#configuration). A good choice for testing is `make spike`. To also verify coverage, run `make coverage`.
5. If you have added or modified coverpoints or test generators, refer to the [Developer's Guide](./docs/DeveloperGuide.md) for the expected workflow.
6. If you have updated the docs, ensure that they render correctly in the respective format.
7. Include a comment with the SPDX license identifier in all source files, for example:

```
// SPDX-License-Identifier: Apache-2.0
```

8. Sign off every commit (see [Developer Certificate of Origin (DCO)](#developer-certificate-of-origin-dco))
9. Cryptographically sign every commit (see [Commit signing](#commit-signing))
10. Issue the pull request with a clear description of why the change is needed, how you tested it, and whether you used AI tools (see [AI-assisted contributions](#ai-assisted-contributions)).

## AI-assisted contributions

AI tools are welcome, but the human who opens a PR is responsible for it. Maintainer review time is limited, so PRs that do not follow these rules may be closed without review:

- Start with an issue. Do not open a PR until a maintainer agrees on the issue that the change is wanted and how to do it. The issue states the problem, the specification text or normative rule involved, and the observed failure or coverage gap.
- Each PR addresses one agreed issue and links it with `Fixes #<n>`. Do not duplicate an open or recently closed PR. If a maintainer closed a similar PR, read why before you try again.
- State why the change is needed. Cite the specification section or normative rule for any change to expected behavior.
- Test changes must regenerate `tests/` and `coverpoints/`, build, and pass on Sail and at least one other model, for example `EXTENSIONS=<suite> make sail spike`. If you can run coverage, show that the intended bins are hit. Framework changes need a test or example that fails before the change and passes after it. A test that was never run is not ready for review.
- Documentation changes must come from real use of ACT, not restate code or existing text.
- Say which AI tool you used. You must understand every line and answer review questions without relaying them to the tool.

## Licensing

When you submit code changes, your submissions are understood to be under the permissive open source licenses that cover the project. In general:

- Code is licensed under the [BSD 3-Clause License](./COPYING.BSD) or the [Apache License 2.0](./COPYING.APACHE).
- Documentation is licensed under the [Creative Commons Attribution 4.0 International License](./COPYING.CC).

Please include an appropriate SPDX license identifier in all source files. Feel free to contact the maintainers if licensing is a concern.

## Reporting Bugs

We use GitHub issues to track bugs. Report a bug by [opening a new issue](https://github.com/riscv/riscv-arch-test/issues/new/choose) using the appropriate issue template.

**Great bug reports** tend to have:

- A quick summary and/or background
- Steps to reproduce
  - Be specific!
  - Give sample code if you can.
- What you expected would happen
- What actually happens
- Notes (possibly including why you think this might be happening, or stuff you tried that didn't work)

## Developer Certificate of Origin (DCO)

`riscv-arch-test` uses the [Developer Certificate of Origin (DCO)](https://developercertificate.org/) to confirm that contributors have the right to submit their work under the project's license. The DCO is a short statement, not a separate agreement to sign. By adding a `Signed-off-by` line to a commit, you certify that you wrote the contribution or otherwise have the right to submit it under the project's license.

Every commit in a Pull Request must carry a `Signed-off-by` line, in this form:

```
Signed-off-by: Jane Developer <jane@example.com>
```

The name and email must be your real name and the email address configured in git.

### Adding the sign-off

Git adds the line for you when you pass `-s` (`--signoff`):

```bash
git config --global user.name "Jane Developer"
git config --global user.email "jane@example.com"

git commit -s -m "Add tests for Zmmul extension"
```

> [!NOTE]
>
> The DCO sign-off (`Signed-off-by`) is a line of text in the commit message. It is different from a cryptographic signature (see [Commit signing](#commit-signing)). Both are required.

## Commit signing

All commits must be cryptographically signed so that GitHub shows them as _Verified_. You can sign with an SSH key or a GPG key; see GitHub's documentation on [managing commit signature verification](https://docs.github.com/en/authentication/managing-commit-signature-verification) for how to set one up. The email address on your commits (`git config user.email`) must match a verified email address on your GitHub account. To sign a commit, pass `-S` to `git commit` (or set `commit.gpgsign` to `true`), and check the result with `git log --show-signature -1`.
