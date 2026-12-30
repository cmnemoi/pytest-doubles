# CHANGELOG

<!-- version list -->

## v0.1.1 (2026-12-30)

### Bug Fixes

- Build a generic class with wire, and show the whole type of a missing value
  ([`bae2359`](https://github.com/cmnemoi/pytest-doubles/commit/bae2359527fd4babfb2bccbf088666e850f148ef))

- Give the fake of the test signature to the code, whatever the order of the arguments
  ([`94b3f48`](https://github.com/cmnemoi/pytest-doubles/commit/94b3f48ef042d18d45f7fa89524f06d12c7472a2))


## v0.1.0 (2026-12-30)

First release. The plugin builds the class that a test asks for by its type, and
passes it the fakes of your test folders. It needs Python 3.11 and pytest 9.1, or
newer versions.

- A class without a fake is built for real, with its own constructor.
- A fake replaces the abstract class it inherits from, or the `Protocol` it fits.
- A test fails when the code needs a dependency that has no fake.
- A test can change a fake with a fixture or a parameter.
