# CHANGELOG

<!-- version list -->

## v0.1.0 (2026-12-30)

First release. The plugin builds the class that a test asks for by its type, and
passes it the fakes of your test folders. It needs Python 3.11 and pytest 9.1, or
newer versions.

- A class without a fake is built for real, with its own constructor.
- A fake replaces the abstract class it inherits from, or the `Protocol` it fits.
- A test fails when the code needs a dependency that has no fake.
- A test can change a fake with a fixture or a parameter.
