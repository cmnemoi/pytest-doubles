# How arguments are resolved

The plugin handles the arguments of tests and fixtures whose type is a class of your project. It then does the same for each parameter of the constructors it calls.

## Order

For each type, the plugin takes the first match:

1. **An argument of the test** with a compatible type, whether it comes from a fixture, from `parametrize` or from the plugin.
2. **A fake**: a class of your test folders that inherits from the type.
3. **The class itself**, if it is a concrete class of your project.
4. **A stand-in** that fails the test as soon as the code uses it.

One test gets one instance per class. The next test gets new ones.

If a fixture already has the name of an argument, pytest uses your fixture. Adding the plugin to an existing suite changes nothing there.

## Several fakes for one type

The plugin takes the fakes written in the test file before the others. If several remain and one of them is the parent of all the others, it takes the parent. Otherwise it raises [`AmbiguousFake`](api.md#pytest_doubles.AmbiguousFake), and you name the one you want in the test signature.

## Where fakes live

- In the folders of `testpaths`, or in `tests` if you did not set it. To choose other folders, set `doubles_fakes` in your pytest configuration.
- A fake in a test file is visible in that file. A fake in a `conftest.py` is visible in its folder.

## Protocols

If the type is a `Protocol`, a fake can skip the inheritance. It needs the same members, and signatures with compatible types. A fake that does inherit comes first.

## Default values

| Parameter | Without a fake |
|---|---|
| `clock: Clock = SystemClock()`, `Clock` is abstract | Stand-in: the real clock is never used |
| `policy: Policy = Policy()`, `Policy` is concrete | The default value |
| `now: Callable[[], datetime] = datetime.now` | The default value, listed in failure reports |
| `retries: int = 3` | The default value |

A parameter with a plain type and no default raises [`MissingValue`](api.md#pytest_doubles.MissingValue). Pass it with [`wire`](change-a-fake.md#pass-a-plain-value-or-call-a-function).

## Known limits

- **Objects created inside a class.** If a constructor runs `self.client = OpenAI()`, the plugin has no parameter to fill and the real client is created. Turn it into a parameter.
- **Direct calls.** `open()` or `datetime.now()` in your code run for real.
- **Hypothesis.** All the examples of one test share the same fakes.
- **Wide fixtures.** The objects live for one test, so a fixture with a `module` or `session` scope cannot ask for them. Pytest reports a `ScopeMismatch`.
