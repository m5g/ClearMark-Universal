# Contributing to ClearMark

Thanks for helping improve ClearMark. This guide covers how to set up a development environment, the standards we follow, and how changes are reviewed.

## Ways to contribute

- **Report a bug.** Open an issue using the *Bug report* template. Include your OS, Python version, ClearMark version or commit, and the processing workflow. Do not upload copyrighted or private media.
- **Suggest a feature.** Open an issue using the *Feature request* template and describe the problem it solves.
- **Submit code.** Fixes, performance work, tests, and documentation improvements are welcome. For larger changes, open an issue first so the approach can be discussed.

## Development setup

```bash
git clone https://github.com/m5g/ClearMark-Universal.git
cd ClearMark-Universal
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt pytest
python -m pytest
```

Run the desktop application with `python app.py` and inspect CLI options with `python cli.py --help`. On Windows, `run.bat` can create the virtual environment, install runtime dependencies, and launch the app.

## Coding standards

- Python 3.10+; prefer the standard library where practical. Add a dependency only when it provides clear value.
- Match the surrounding style: type hints on public functions, concise docstrings that explain *why*, and descriptive names.
- Keep the UI responsive. Long-running work belongs in the application's worker/job flow.
- Keep processing code independent of Tkinter so it remains usable from the CLI and tests.
- Never modify a user's input file. Exports must preserve the source and only replace the destination after successful completion.

## Tests

- Add or update tests for behaviour changes and bug fixes.
- Run `python -m pytest` before submitting a pull request.
- CI currently runs on Windows x64 with Python 3.12 for every pull request to `main`.

## Pull requests

1. Create a focused branch from `main` (for example, `feature/<short-name>` or `fix/<short-name>`).
2. Explain what changed, why it is needed, and how it was tested.
3. Make sure the relevant tests pass locally and review the CI result.
4. Update the README, roadmap, or changelog when the change affects user-visible behaviour, project direction, or release content.
5. Respond to review feedback and keep the pull request focused.

## Commit messages

Use an imperative summary line, for example `Add DirectML provider for AI fill`. Explain the reasoning in the body when it is not obvious.

## Responsible use

Contributions that exist mainly to strip attribution from other people's content, or to defeat provenance and disclosure systems, will not be accepted. See the *Responsible use* section of the README.

## License

By contributing, you agree that your contributions are licensed under the [MIT License](LICENSE).
