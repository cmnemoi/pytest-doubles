# Security policy

## Supported versions

Only the latest version on [PyPI](https://pypi.org/project/pytest-doubles/)
receives fixes.

## Report a vulnerability

Do not open a public issue. Use the
[private form on GitHub](https://github.com/cmnemoi/pytest-doubles/security/advisories/new)
and include:

- the version of pytest-doubles
- a small example that shows the problem
- what an attacker gains from it

## What does not count

The plugin imports the Python files of your test folders, as pytest does. If you
run the tests of a project you do not trust, you run its code.
