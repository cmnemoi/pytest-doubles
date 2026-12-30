# Compared with the other solutions

You can test a class that receives its dependencies in several ways. This page compares them on the same example: `CancelOrder`, which needs five objects.

| | pytest-doubles | Constructor called by hand | Pytest fixtures | `mock.patch` | Injection container |
|---|---|---|---|---|---|
| **You add a dependency to the class** | ✅ Nothing to change | ❌ Each test that builds the class breaks | ⚠️ You change the fixture of the class | ❌ The new one runs for real until you patch it | ⚠️ You add a provider for the tests |
| **The test does not use a dependency** | ✅ You do not mention it | ❌ You build it and pass it | ⚠️ You write a fixture for it once | ⚠️ You patch it, or the real one runs | ⚠️ You write a provider for it once |
| **You forgot a double** | ⚠️ The test fails and names the method, but [a concrete class of your project runs for real](#what-the-plugin-does-not-solve) | ✅ Python refuses to build the class | ✅ Pytest names the missing fixture | ❌ The real code runs | ⚠️ The real code runs if the container knows it |
| **What the test shows** | ✅ The dependencies that matter | ❌ All the dependencies | ✅ The fixtures it asks for | ❌ Import paths, as strings | ⚠️ The container and its overrides |
| **You rename or move a class** | ✅ Your editor updates the tests | ✅ Your editor updates the tests | ⚠️ Fixtures are linked by name | ❌ The strings break | ✅ Your editor updates the tests |
| **Change in your application** | ✅ None | ✅ None | ✅ None | ✅ None | ❌ It must use the container |
| **Two objects need the same clock** | ✅ Automatic | ⚠️ You pass it twice | ✅ Automatic | ⚠️ You patch both modules | ✅ Automatic |
| **Fakes** | ✅ | ✅ | ✅ | ⚠️ Possible, with `new=` | ✅ |
| **Mocks** | ✅ `mailer: Mock` | ✅ | ✅ | ✅ | ✅ |
| **A dependency created inside the class** | ❌ | ❌ | ❌ | ✅ | ❌ |
| **A plain value, such as `batch_size: int`** | ⚠️ You call [`wire`](change-a-double.md#pass-a-plain-value-or-call-a-function) | ✅ | ✅ | ✅ | ⚠️ You give it its own type |
| **Objects kept for several tests** | ❌ One test | ✅ | ✅ `scope="session"` | ✅ | ✅ |
| **What a new colleague must learn** | ⚠️ [Where the objects come from](resolution.md) | ✅ Nothing | ⚠️ Where the fixtures are | ⚠️ Which path to patch | ❌ The container |

## Constructors called by hand

This is where most projects start, and it needs no tool:

```python
def test_cancels_an_order_once():
    orders = InMemoryOrders()
    cancel_order = CancelOrder(
        orders,
        FakePayments(),
        FakeCarrier(),
        FakeMailer(),
        RefundPolicy(FakeClock()),
    )
```

**Choose it** when your classes have one or two dependencies that rarely change. You see everything, and a debugger holds no surprise.

**It hurts** when the application grows. A sixth parameter breaks each test that builds the class, and you repair them one by one with an object they do not care about. Teams often write a `build_cancel_order()` helper to avoid it, then one helper per class. The plugin replaces those helpers.

## Pytest fixtures

Fixtures can do all of this. You write one per class, and each one repeats the constructor:

```python
@pytest.fixture
def cancel_order(orders, payments, carrier, mailer, refund_policy):
    return CancelOrder(orders, payments, carrier, mailer, refund_policy)
```

**Choose them** when an object takes several steps to prepare, or must live longer than a test, such as a database container.

**They hurt** when you maintain one for each class of your application, only to repeat what its constructor says. The plugin reads the constructor, and leaves you the fixtures that prepare something. [Both work together](change-a-double.md#prepare-a-double).

## `unittest.mock`

`mock.patch` replaces a name in a module while the test runs. A mock records the calls it receives, and the test checks them.

**Choose `mock.patch`** for code that creates its own dependencies and that you cannot change: it is the only solution of this page that works there.

**It hurts** when you reorganise your code. The test knows the path of each import and the calls between your classes, so it breaks although the behaviour is the same. A patch on the wrong path does nothing, and the real code runs.

If you like mocks but not `patch`, [ask for a `Mock` in the signature](change-a-double.md#use-a-mock). We still recommend fakes: a fake is a small working implementation, so your tests check a result, such as a refund of 90, rather than a list of calls.

## Injection containers

[dishka](https://github.com/reagento/dishka), [wireup](https://github.com/maldoinc/wireup) and [svcs](https://github.com/hynek/svcs) build your objects in production, and let you replace some of them in tests.

**Choose one** if building your application has become a problem in production too. pytest-doubles only runs in tests, and works on the classes that a container builds.

**It hurts** to add one only for the tests: your application then depends on it.

## Nullables

James Shore's [Testing Without Mocks](https://www.jamesshore.com/v2/projects/nullables/testing-without-mocks) has the same goal as this plugin: run your real code and check the result. It puts the off switch in the production classes. Here, test doubles stay in the tests and production code does not change.

## When you do not need pytest-doubles

- Your classes have one or two dependencies, and your tests build them in one line.
- Your classes create their dependencies themselves, and you do not plan to change that.
- Your constructors have no type annotations.

## What the plugin does not solve

- **A concrete client runs for real.** If `CancelOrder` asks for your own `StripeClient` class, and neither a fake nor the test replaces it, the plugin builds the real one and your test can call Stripe. Nothing tells it apart from a business rule. Put an abstract class or a `Protocol` in front of each class that leaves your process: a forgotten double then makes the test fail.
- **A fake can be wrong.** A `FakePayments` that accepts what the real provider refuses gives you a passing test and a broken application. Run the same tests against the fake and the real implementation to catch that. The plugin does not help you with it yet.
- **Someone must write the fakes.** One fake serves many tests, but it is code to maintain.
- **The project is young.** The API can change between 0.x versions.
