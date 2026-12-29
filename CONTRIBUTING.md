# Contributing to RunSense

Thanks for helping. Issues and pull requests are welcome.

## Good first contributions

- A failure message that landed in "Unclassified" or in the wrong category: open an issue with
  the message (remove names, hosts, tokens and customer data) and the category you expected.
- A result format variant that does not parse: attach a small, anonymised sample file.
- Docs fixes, and parser support for more tools.

## Working on the code

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
.venv/bin/python -m pytest -q
```

- Keep the suite offline: no network calls in tests (the LLM tests use a fake client).
- Add a test with every rule, parser or fix. New fixtures go under `fixtures/` and must be made
  up; never commit real test output, keys or personal data.
- If the analysis changes, regenerate `examples/` and the demo site as described in
  [TESTING.md](TESTING.md).
- The upload page (`src/runsense/static/`) must keep working without JavaScript (template
  mode) and must never log, store or put in a URL the visitor's Claude key.

## Pull requests

Keep them small and focused, describe what changed and how you tested it, and make sure
`pytest` passes. By contributing you agree that your work is released under the
[MIT licence](LICENSE).
