# Compared with mocks, fixtures and containers

pytest-doubles builds the class you test and passes it your test doubles: fakes you wrote, or mocks. If your tests already build their objects in one line, it brings you little.

## `unittest.mock`

A mock replaces an object and records the calls it receives. Your tests then describe which methods your code calls, and with which arguments. A fake is a small working implementation, so your tests check what happened: a mail is in the outbox.

You write and maintain fakes yourself. In exchange, one fake serves many tests.

The plugin accepts both. It uses your fakes by default, and [a mock when the test asks for one](change-a-double.md#use-a-mock). We recommend fakes: a test that lists the calls of your code breaks when you reorganise that code.

## Pytest fixtures

Fixtures can do all of this. You write one per class, and each one lists the dependencies of that class:

```python
@pytest.fixture
def sign_up(welcome, mailer):
    return SignUp(welcome, mailer)
```

The constructor already says the same thing. The plugin reads it, and leaves you the fixtures that prepare something.

## Dependency injection containers

[dishka](https://github.com/reagento/dishka), [wireup](https://github.com/maldoinc/wireup) and [svcs](https://github.com/hynek/svcs) build your objects in production, and let you override some of them in tests. pytest-doubles only runs in tests. You can use it with a container, or with constructors called by hand.

## Nullables

James Shore's [Testing Without Mocks](https://www.jamesshore.com/v2/projects/nullables/testing-without-mocks) has the same goal: run your real code and check the state. It puts the off switch in the production classes. Here, fakes stay in the tests and production code does not change.

## A fake can be wrong

A `FakeMailer` that accepts what the real server refuses gives you a passing test and a broken application. Run the same tests against the fake and the real implementation to catch that. The plugin does not help you with it yet.
