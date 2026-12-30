# How arguments are resolved

The plugin handles the arguments of tests and fixtures whose type is a class of your project. It then does the same for each parameter of the constructors it calls.

## Order

For each type, the plugin takes the first match:

1. **An argument of the test** with a compatible type, whether it comes from a fixture, from `parametrize` or from the plugin.
2. **A class of your test folders** that inherits from the type, usually a fake.
3. **The class itself**, if it is a concrete class of your project.
4. **A dummy** that fails the test as soon as the code uses it.

One test gets one instance per class. The next test gets new ones.

If a fixture already has the name of an argument, pytest uses your fixture. Adding the plugin to an existing suite changes nothing there.

## Dummies

You do not declare the dependencies that a test never uses. The plugin fills them with dummies, which have the right type and refuse to do anything. It makes one for:

- an abstract class, a `Protocol` or a class of a library, when your tests have no double for it;
- a class of your project whose constructor needs a plain value, such as `host: str`. If the test asks for this class itself, you get [`MissingValue`](api.md#pytest_doubles.MissingValue) at once.

A dummy never invents an answer. If the code calls it, the test fails and names the method.

It does not run the code of its class either: the operators, the private methods and the methods that a client makes up with `__getattr__` fail too. You can still print a dummy, compare it, and read the constants of its class, such as `CURRENCY = "EUR"`. One exception: if the class has a metaclass, Python runs it to create the dummy.

## Mocks

`mailer: Mock` stands for the class of the parameter named `mailer`, in the constructors that the test needs. The mock then counts as an argument of the test with that class.

- `MagicMock`, `AsyncMock` and the `MockType` of pytest-mock work too. A mock made by the plugin has async methods where the class has some.
- If two parameters named `mailer` have different classes, you get [`AmbiguousDouble`](api.md#pytest_doubles.AmbiguousDouble).
- If the test builds its class with `wire`, the plugin cannot know the parameters in advance. Return the mock from a fixture, or pass it to `wire`.
- The arguments that `mock.patch` adds to a test stay as they are.

## Several doubles for one type

The plugin takes the doubles written in the test file before the others. If several remain and one of them is the parent of all the others, it takes the parent. This is how you choose the default: let the variants inherit from it.

```python
class FakeClock(Clock): ...  # used by default


class BrokenClock(FakeClock): ...  # used by the tests that ask for it
```

Otherwise the plugin does not choose. A test that never uses the dependency still passes. If the code uses it, the test fails with [`AmbiguousDouble`](api.md#pytest_doubles.AmbiguousDouble), and you name the one you want in the test signature.

## Where test doubles live

- In the folders of `testpaths`, or in `tests` if you did not set it. To choose other folders, set `doubles_paths` in your pytest configuration.
- A double in a test file is visible in that file. A double in a `conftest.py` is visible in its folder.

## Protocols

If the type is a `Protocol`, a double can skip the inheritance. It needs the same members, and signatures with compatible types. A double that does inherit comes first.

## Default values

| Parameter | Without a test double |
|---|---|
| `clock: Clock = SystemClock()`, `Clock` is abstract | Dummy: the real clock is never used |
| `policy: Policy = Policy()`, `Policy` is concrete | The default value |
| `now: Callable[[], datetime] = datetime.now` | The default value, listed in failure reports |
| `retries: int = 3` | The default value |

If the test gives an object of the right type, it replaces all of these except the last two.

A parameter with a plain type and no default raises [`MissingValue`](api.md#pytest_doubles.MissingValue). Pass it with [`wire`](change-a-double.md#pass-a-plain-value-or-call-a-function).

## Known limits

- **Objects created inside a class.** If a constructor runs `self.client = OpenAI()`, the plugin has no parameter to fill and the real client is created. Turn it into a parameter.
- **Direct calls.** `open()` or `datetime.now()` in your code run for real.
- **Hypothesis.** All the examples of one test share the same test doubles.
- **Wide fixtures.** The objects live for one test, so a fixture with a `module` or `session` scope cannot ask for them. Pytest reports a `ScopeMismatch`.
