# Contributing

Bug reports and pull requests are welcome. Before you write a new feature,
[open an issue](https://github.com/cmnemoi/pytest-doubles/issues/new/choose) so
that we agree on it first.

## Set up

Install [mise](https://mise.jdx.dev/getting-started.html), fork the repository,
clone your fork, then run the tests:

```console
mise trust
mise run install
mise run test
```

mise installs Python and [uv](https://docs.astral.sh/uv/), and uv installs the
Python packages. `mise tasks` lists the other commands.

## Make a change

Start with a test that fails, then write the code that makes it pass. Write tests
as functions named `test_should_...`, without classes.

| File | What it tests |
|---|---|
| `tests/test_usage.py` | the plugin on the small application of `examples/shop` |
| `tests/test_plugin.py` | error messages, reports, and life with other fixtures |
| `tests/test_protocols.py` | doubles that do not inherit from their `Protocol` |
| `tests/test_mocks.py` | tests that ask for a mock |
| `tests/test_properties.py` | the rules that hold for any application, on applications written by [Hypothesis](https://hypothesis.works/) |
| `tests/test_documentation.py` | the projects shown on the website |

## Before you push

CI requires these checks to pass, with 100% coverage:

```console
mise run format
mise run check
```

Coverage tells which lines the tests run, not whether they would notice a bug. To
find out, let [mutmut](https://mutmut.readthedocs.io/) break the code in a
thousand ways. `mutmut show` prints a change that no test noticed:

```console
mise run test:mutation
uv run --group mutation mutmut show <name>
```

Some of these changes make no difference, so the goal is not zero. CI runs it each
week, and fails when more than 10% survive.

`mise run install` also sets up git hooks. When you commit, they format the code
and check the spelling, the configuration files and the workflows. When you push,
they run these checks.

## Change the documentation

The pages are in `docs/`. This command serves the website on your machine and
reloads it when you save:

```console
mise run docs
```

The tests run each code block that has a `title`.

The image of the README comes from `docs/assets/example.diff`. After you change
this file, draw the image again:

```console
mise run docs:example
```

## Name your pull request

Write what you want on your branch. The title of your pull request becomes the
commit on `main`, so it has to follow
[Conventional Commits](https://www.conventionalcommits.org/). Its type decides
what happens next:

| Type | Effect |
|---|---|
| `fix:` | releases a patch version |
| `feat:` | releases a minor version |
| `docs:`, `test:`, `refactor:`, `ci:`, `chore:` | no release |

## Open a pull request

Keep one change per pull request, and say what it fixes or adds. The version
number and the changelog update themselves at release time.
