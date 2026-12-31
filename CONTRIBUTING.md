# Contributing

Thanks for helping improve OpenBridge.

1. Open an issue describing the problem or proposed change.
2. Keep changes focused and add tests for new behavior.
3. Run `python -m compileall -q app tests`, `ruff check app tests`, and `pytest` before submitting.
4. Never commit API keys, GitHub tokens, `.env` files, private repository data, or generated credentials.
5. Review AI-generated changes like any other external contribution. Keep fixes small, add regression tests, and include CI evidence.
6. Do not add automatic repository-code execution. Any future execution feature must use an isolated, disposable sandbox with strict resource and network controls.

Pull requests should explain the motivation, implementation, test evidence, and limitations. OpenBridge-generated PRs must be reviewed by a human before merging.
