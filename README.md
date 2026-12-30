# pytest-doubles

[![CI](https://github.com/cmnemoi/pytest-doubles/actions/workflows/ci-cd.yaml/badge.svg?branch=main)](https://github.com/cmnemoi/pytest-doubles/actions/workflows/ci-cd.yaml)
[![codecov](https://codecov.io/gh/cmnemoi/pytest-doubles/graph/badge.svg)](https://codecov.io/gh/cmnemoi/pytest-doubles)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![mypy](https://img.shields.io/badge/mypy-strict-blue)](https://mypy-lang.org/)
[![OpenSSF Best Practices](https://www.bestpractices.dev/projects/19057/badge)](https://www.bestpractices.dev/projects/19057)
[![Plumber Score](https://score.getplumber.io/github.com/cmnemoi/pytest-doubles.svg?style=flat)](https://score.getplumber.io/github.com/cmnemoi/pytest-doubles)
[![AI policy](https://img.shields.io/badge/AI_policy-human_responsible-blue)](https://ai-policy.dev/policies/human-responsible)

[![PyPI](https://img.shields.io/pypi/v/pytest-doubles)](https://pypi.org/project/pytest-doubles/)
[![Python](https://img.shields.io/pypi/pyversions/pytest-doubles)](https://pypi.org/project/pytest-doubles/)
[![Downloads](https://img.shields.io/pypi/dm/pytest-doubles)](https://pypistats.org/packages/pytest-doubles)
[![Documentation](https://img.shields.io/badge/docs-website-blue)](https://pytest-doubles.cmnemoi.com/)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue)](https://github.com/cmnemoi/pytest-doubles/blob/main/LICENSE)

A [pytest](https://docs.pytest.org/) plugin that builds the object you want to
test and passes it your test doubles.

![A test before and after the plugin. Before, it creates the orders, the payments, the carrier, the mailer, the clock and the refund policy by hand. After, it asks for the cancellation and the orders in its signature.](https://raw.githubusercontent.com/cmnemoi/pytest-doubles/main/docs/assets/example.svg?v=37bfc2a4)

- Add a dependency to `CancelOrder` tomorrow, and this test stays as it is.
- You only mention what the test is about. The plugin passes your fakes for the
  rest, or a dummy where you have none. A dummy makes the test fail if the code
  uses it.
- We recommend fakes, but `unittest.mock` works too: write `payments: Mock`, and
  the code receives a mock of `Payments`.

Install it, then [write your first test](https://pytest-doubles.cmnemoi.com/get-started/).
You need Python 3.11 and pytest 9.1, or newer versions.

```console
uv add --dev pytest-doubles
```

## Documentation

- [Why pytest-doubles](https://pytest-doubles.cmnemoi.com/why/), with an example of each advantage
- [Change a test double for one test](https://pytest-doubles.cmnemoi.com/change-a-double/), or use a mock
- [How arguments are resolved](https://pytest-doubles.cmnemoi.com/resolution/), and the known limits
- [Compared with fixtures, mocks and containers](https://pytest-doubles.cmnemoi.com/comparison/)

The project is young: the API can change between 0.x versions. The
[changelog](https://github.com/cmnemoi/pytest-doubles/blob/main/CHANGELOG.md)
lists each change.

## How to contribute

Install [mise](https://mise.jdx.dev/getting-started.html), fork the repository,
and run the tests:

```console
mise trust
mise run test
```

Make your change, add a test, and open a pull request.
[CONTRIBUTING.md](https://github.com/cmnemoi/pytest-doubles/blob/main/CONTRIBUTING.md)
lists the checks to run first. To report a vulnerability, read
[SECURITY.md](https://github.com/cmnemoi/pytest-doubles/blob/main/SECURITY.md).
