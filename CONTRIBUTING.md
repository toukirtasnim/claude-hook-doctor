# Contributing

Issues and pull requests welcome. Please:

- Run `python3 -m unittest discover -s tests` before opening a PR; all tests
  must pass, including from a copy with executable bits stripped (tests invoke
  wrappers through the Python interpreter for exactly this reason).
- Keep the tool standard-library only and offline. Examples must stay fictional — no real settings, secrets, or employer data. If you change output wording, update the README example output to match exactly.
