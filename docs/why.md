# Why pytest-doubles

Passing dependencies to a constructor makes code easy to test. It also gives your tests a job that has nothing to do with what they check: building the object, with all its dependencies, in the right order. The plugin does that job.

The examples use the shop of [Get started](get-started.md), where `CancelOrder` needs a database, a payment provider, a carrier, a mail server and a refund policy.

## A new dependency does not break your tests

The shop must now write each cancellation in an audit log. You add one parameter to `CancelOrder`:

```diff
         mailer: Mailer,
         refund_policy: RefundPolicy,
+        audit_log: AuditLog,
     ):
```

When tests call the constructor themselves, all of them fail with the same error, including those that say nothing about the log:

```text
TypeError: CancelOrder.__init__() missing 1 required positional argument: 'audit_log'
```

With the plugin, the tests that never reach the log still pass. For the others, you write one `FakeAuditLog`, and you do not open their files.

## You only mention what the test is about

This test checks that an order is cancelled once. It needs orders, so it asks for orders:

```python
def test_cancels_an_order_once(cancel_order: CancelOrder, orders: InMemoryOrders):
    orders.save(Order("A-42", "ada", 90, date(2024, 1, 1), is_cancelled=True))

    with pytest.raises(AlreadyCancelled):
        cancel_order.execute("A-42")
```

The other dependencies are not in the test, and you do not need to have a double for them. The plugin fills the missing ones with **dummies**: objects of the right type, which make the test fail as soon as the code uses them. You can start with one double and write the others the day a test needs them.

The signature then documents the test. A reader sees which dependencies matter.

## A forgotten double is an error, and the error says what to do

A mock answers any call with another mock, and a test can pass with a value that makes no sense. A dummy never answers:

```text
Carrier.stop_delivery was used, but Carrier has no test double.
Write a class that inherits from Carrier in your tests, or give one with a fixture.
```

The test fails even if your code catches the exception. A payment provider that you forgot to replace does not go unnoticed behind an `except Exception`.

This works for abstract classes, `Protocol`s and the classes of your libraries. The concrete classes of your project [run for real](comparison.md#what-the-plugin-does-not-solve).

The same rule protects you from default values. With `clock: Clock = SystemClock()` in a constructor, the plugin does not let the real clock into a test unless the test asks for it.

## Your real classes work together

`RefundPolicy` is a class of your application without side effects, so the plugin builds the real one. Your tests cover the rules of the refund and the cancellation together, and you replace what lies outside: the database, the network, the clock.

You can then split `CancelOrder` in two, or move a rule to another class. The tests keep passing as long as the behaviour is the same.

## Everyone shares the same objects

The clock is inside `RefundPolicy`, which is inside `CancelOrder`. To change the date, ask for the clock:

```python
def test_refunds_half_of_the_price_after_14_days(
    cancel_order: CancelOrder, orders: InMemoryOrders, payments: FakePayments, clock: FakeClock
):
    clock.date = date(2024, 1, 16)
```

The test and all the classes it builds have the same `FakeClock`. The next test starts with new objects.

## Your application stays as it is

The plugin reads the type annotations of your constructors. Your code has no decorator to add, no container to configure, and does not import `pytest_doubles`. If you remove the plugin, you only have tests to change.

## It adapts to your habits

- **Fakes, mocks, or both.** Your fakes are used by default, and a test that prefers a mock writes [`mailer: Mock`](change-a-double.md#use-a-mock).
- **An existing test suite.** Your fixtures come first, so you can adopt the plugin one test at a time.
- **Your editor and your type checker.** The arguments have real types: completion, renaming and "go to definition" work.
- **`Protocol` and generics.** A double fits a `Protocol` without inheriting from it, and `Repository[User]` does not receive the double of `Repository[Order]`.

The plugin also has limits. The [comparison](comparison.md) lists them next to those of the other solutions.
