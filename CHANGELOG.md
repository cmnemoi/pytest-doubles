# CHANGELOG

<!-- version list -->

## v0.2.6 (2026-12-30)

### Bug Fixes

- Never run the code of the class that a dummy stands for
  ([`3e85ab4`](https://github.com/cmnemoi/pytest-doubles/commit/3e85ab423205aed7ef1c4bc0ec62023cbc474f12))


## v0.2.5 (2026-12-30)

### Performance Improvements

- Look once at the classes that a test file imports
  ([`29e2e60`](https://github.com/cmnemoi/pytest-doubles/commit/29e2e6011397888d9cb46032f9b92000216fa3fc))


## v0.2.4 (2026-12-30)

### Bug Fixes

- Do not take a protocol or a metaclass for a double
  ([`3756c0e`](https://github.com/cmnemoi/pytest-doubles/commit/3756c0e3b13e30230c13a8740a536e21c84881b7))

- Ignore a file of the tests that Python cannot import
  ([`74b9dc2`](https://github.com/cmnemoi/pytest-doubles/commit/74b9dc2e42ac83e992739786abebd2ca909ecf8f))

- Leave the lazy objects of a test file asleep
  ([`7eccba5`](https://github.com/cmnemoi/pytest-doubles/commit/7eccba5b3bdec55a5695659a7e495a4f4ba7e704))

- Read the annotations and constructors of real projects
  ([`0d85136`](https://github.com/cmnemoi/pytest-doubles/commit/0d8513614fa95cf5596d22e846156a1382a53a1c))


## v0.2.3 (2026-12-30)

### Bug Fixes

- Ask to choose between doubles only when the code uses one
  ([`3018a18`](https://github.com/cmnemoi/pytest-doubles/commit/3018a189b490ed8c2f1802d6c842bd5496eb2ef7))


## v0.2.2 (2026-12-30)

### Bug Fixes

- Ignore the test files that Python cannot read
  ([`f7c8a19`](https://github.com/cmnemoi/pytest-doubles/commit/f7c8a19e938d144565b9d3a70ea1317c04846ea2))

### Performance Improvements

- Find the doubles once per session, without parsing the whole test suite
  ([`c2acbfc`](https://github.com/cmnemoi/pytest-doubles/commit/c2acbfc1198bd476239caf015783f85514b547e5))


## v0.2.1 (2026-12-30)

### Bug Fixes

- Let a dummy keep the classes written inside a port
  ([`0ab3d9e`](https://github.com/cmnemoi/pytest-doubles/commit/0ab3d9e0e5cd0252ed6f8e021e44e0e28fdbed1a))


## v0.2.0 (2026-12-30)

### Bug Fixes

- Give the object of the test signature instead of a default value
  ([`d3180a8`](https://github.com/cmnemoi/pytest-doubles/commit/d3180a8cd3c30a0fc52b38795803e9a8d37017b6))

### Features

- Accept an object that lacks a value as long as the test does not use it
  ([`c198ecd`](https://github.com/cmnemoi/pytest-doubles/commit/c198ecdf7a68c6c54b711ef267c82475ee09ce0e))

- Replace a dependency with a mock when the test asks for one
  ([`957af89`](https://github.com/cmnemoi/pytest-doubles/commit/957af89eab545faafaec4a1fa085601a3bb4e800))

- Speak of test doubles rather than fakes
  ([`41faa0d`](https://github.com/cmnemoi/pytest-doubles/commit/41faa0dc52884801bc2e4db851cc0b0189a873ab))

### Breaking Changes

- MissingFake is now MissingDouble, AmbiguousFake is now AmbiguousDouble, and the option
  doubles_fakes is now doubles_paths.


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
