# Contributing

Bug reports and pull requests are welcome. Before you write a new feature,
[open an issue](https://github.com/cmnemoi/pytest-doubles/issues/new/choose) so
that we agree on it first.

Use the tools you like on your machine. What you submit must be yours: you wrote
it, you tested it and you can explain it. Read the [AI policy](AI_POLICY.md) before
you open an issue or a pull request.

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
| `tests/test_generics.py` | doubles of generic classes |
| `tests/test_mocks.py` | tests that ask for a mock |
| `tests/test_properties.py` | the rules that hold for any application, on applications written by [Hypothesis](https://hypothesis.works/) |
| `tests/test_performance.py` | searches that must not run again at each test |
| `tests/test_documentation.py` | the projects shown on the website |
| `tests/test_mutants.py` | the check of the mutation tests |
| `tests/test_try_projects.py` | the report on open source projects |

## Before you push

CI requires these checks to pass, with 100% coverage:

```console
mise run format
mise run check
```

Coverage tells which lines the tests run, not whether they would notice a bug. To
find out, let [mutmut](https://mutmut.readthedocs.io/) break the code in a
thousand ways:

```console
mise run test:mutation
```

It takes 5 minutes, so the git hooks do not run it. The CI does, and a release
waits for it. The command prints each change that no test notices. You have three
ways to answer:

- write a test that notices it;
- write simpler code, where this change cannot happen;
- if the change makes no difference, add it to `tests/accepted_mutants.toml` with
  the reason. The command also fails when an entry is no longer needed.

`mise run install` also sets up git hooks. When you commit, they format the code
and check the spelling, the configuration files and the workflows. When you push,
they run these checks.

## Try the plugin on real projects

Real code has shapes that no one thinks of in a test. After a change in the way
the plugin reads a project, try it on those of `tools/projects.toml`, from an
example of 1,500 lines to Home Assistant and its 4.8 million lines:

```console
mise run test:projects click httpx
```

The command runs the tests of each project with and without the plugin, which
must change nothing. It then asks the plugin for each class of the project: it
builds the class, or says why it cannot. Any other error is a bug to fix here.

This runs the code of these projects on your machine. The workflow *Open source
projects* does it on GitHub instead: start it from the *Actions* tab. No release
waits for it.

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
