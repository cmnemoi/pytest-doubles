# pytest-doubles

A pytest plugin that builds the object you want to test and passes it your test doubles.

```diff
-def test_cancels_an_order_once():
-    orders = InMemoryOrders()
-    cancel_order = CancelOrder(
-        orders, FakePayments(), FakeCarrier(), FakeMailer(), RefundPolicy(FakeClock())
-    )
-
+def test_cancels_an_order_once(cancel_order: CancelOrder, orders: InMemoryOrders):
     orders.save(Order("A-42", "ada", 90, date(2024, 1, 1), is_cancelled=True))

     with pytest.raises(AlreadyCancelled):
         cancel_order.execute("A-42")
```

`CancelOrder` needs five objects, and this test is about one of them. The plugin reads the constructor, uses the `InMemoryOrders` you wrote, and takes care of the others.

```console
uv add --dev pytest-doubles
```

You need Python 3.11 and pytest 9.1, or newer versions.

## What you get

- **You add a dependency, and your tests stay as they are.** The constructor changes in one place: your application.
- **You only mention what the test is about.** If the test never uses a dependency, you do not declare it or write a double for it: the plugin passes a dummy.
- **A forgotten double makes the test fail**, when the dependency is an abstract class, a `Protocol` or a class of a library. The message names the method that the code called, even if a `try`/`except` hid the problem:

    ```text
    Carrier.stop_delivery was used, but Carrier has no test double.
    Write a class that inherits from Carrier in your tests, or give one with a fixture.
    ```

- **Your application does not know the plugin.** It has no decorator to add, no container to configure and nothing to import.
- **Fakes or mocks.** We recommend fakes, but `unittest.mock` works too. Write `mailer: Mock` in the signature, and the code receives a mock of `Mailer`.

[See each advantage with an example](why.md).

## Where to go

- New here? [Get started](get-started.md) takes you from an empty folder to a passing test.
- One test needs a different setup? [Change a test double for one test](change-a-double.md).
- Surprised by what you received? [How arguments are resolved](resolution.md).
- Hesitating with another tool? [Compared with the other solutions](comparison.md).
