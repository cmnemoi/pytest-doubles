"""What must hold for any application: Hypothesis writes applications, and looks for one that breaks the rule."""

from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pytest_doubles import AmbiguousDouble, DoublesError, MissingDouble
from pytest_doubles._dependency import Dependency
from pytest_doubles._doubles import Doubles
from pytest_doubles._protocols import satisfies
from pytest_doubles._wiring import Wiring


class Animal: ...


class Dog(Animal): ...


class Puppy(Dog): ...


class Cat(Animal): ...


Graph = list[list[int]]
animals = st.lists(st.sampled_from([Animal, Dog, Puppy, Cat]), min_size=1, unique=True)


def declare(source: str) -> dict[str, Any]:
    """The classes of a source code, as if they were written in this file."""
    scope: dict[str, Any] = {**globals()}
    exec(f"from abc import ABC, abstractmethod\nfrom typing import Protocol\n{source}", scope)
    return scope


def application(graph: Graph) -> list[type]:
    """One class for each item of the graph, whose constructor asks for the classes at the given positions."""
    source = ""
    for position, asked in enumerate(graph):
        parameters = ", ".join(["self", *(f"service_{other}: 'Service{other}'" for other in asked)])
        source += f"class Service{position}:\n    def __init__({parameters}): self.received = {{**locals()}}\n"
    scope = declare(source)
    return [scope[f"Service{position}"] for position in range(len(graph))]


def new_wiring() -> Wiring:
    return Wiring(Doubles(roots=(), test_file=Path(__file__).resolve()), given=lambda _: [])


@st.composite
def graphs_without_cycle(draw: st.DrawFn) -> Graph:
    size = draw(st.integers(min_value=1, max_value=7))
    earlier = [
        st.lists(st.sampled_from(range(position)), unique=True) if position else st.just([]) for position in range(size)
    ]
    return [draw(asked) for asked in earlier]


@given(graphs_without_cycle())
def test_should_build_each_class_once_in_any_graph(graph: Graph) -> None:
    services = application(graph)
    wiring = new_wiring()

    built = [wiring.get(Dependency(cls)) for cls in reversed(services)][::-1]

    assert [type(instance) for instance in built] == services
    for instance, asked in zip(built, graph, strict=True):
        assert instance.received == {"self": instance, **{f"service_{other}": built[other] for other in asked}}


@given(length=st.integers(min_value=1, max_value=6))
def test_should_explain_a_cycle_of_any_length(length: int) -> None:
    services = application([[(position + 1) % length] for position in range(length)])
    path = " -> ".join([*(cls.__name__ for cls in services), "Service0"])

    with pytest.raises(DoublesError, match=f"^Circular dependency: {path}$"):
        new_wiring().get(Dependency(services[0]))


@given(parents=st.lists(st.integers(min_value=0), min_size=1, max_size=6))
def test_should_choose_the_ancestor_of_all_the_fakes_or_ask(parents: list[int]) -> None:
    """Each fake inherits from the port, `Fake0`, or from a fake written before."""
    source = "class Fake0(ABC):\n    @abstractmethod\n    def call(self): ...\n"
    inherited = [parent % position for position, parent in enumerate(parents, start=1)]
    for position, parent in enumerate(inherited, start=1):
        source += f"class Fake{position}(Fake{parent}):\n    def call(self): ...\n"
    port = Dependency(declare(source)["Fake0"])

    if inherited.count(0) == 1:
        assert type(new_wiring().get(port)).__name__ == "Fake1"
    else:
        with pytest.raises(AmbiguousDouble):
            new_wiring().get(port)


@given(port_returns=animals, fake_returns=animals, port_takes=animals, fake_takes=animals)
def test_should_only_accept_a_fake_that_takes_as_much_and_returns_no_more(
    port_returns: list[type], fake_returns: list[type], port_takes: list[type], fake_takes: list[type]
) -> None:
    scope = declare(
        f"class Port(Protocol):\n    def call(self, animal: {written(port_takes)}) -> {written(port_returns)}: ...\n"
        f"class Fake:\n    def call(self, animal: {written(fake_takes)}) -> {written(fake_returns)}: ...\n"
    )

    is_accepted = satisfies(scope["Fake"], scope["Port"], specialize=lambda hint: hint)

    assert is_accepted == (covers(port_returns, fake_returns) and covers(fake_takes, port_takes))


def written(union: list[type]) -> str:
    return " | ".join(cls.__name__ for cls in union)


def covers(wide: list[type], narrow: list[type]) -> bool:
    return all(issubclass(cls, tuple(wide)) for cls in narrow)


MEMBERS = {
    "def {name}(self): ...": "{port}.{name}()",
    "async def {name}(self): ...": "{port}.{name}()",
    "{name}: int": "{port}.{name}",
    "@property\n    def {name}(self): ...": "{port}.{name}",
    "@classmethod\n    def {name}(cls): ...": "{port}.{name}()",
    "@staticmethod\n    def {name}(): ...": "{port}.{name}()",
}


@given(
    kinds=st.lists(st.sampled_from(sorted(MEMBERS)), min_size=1, max_size=6),
    parent=st.sampled_from(["ABC", "Protocol"]),
)
def test_should_name_the_member_of_a_missing_fake(kinds: list[str], parent: str) -> None:
    body = "\n".join(f"    {kind.format(name=f'member_{position}')}" for position, kind in enumerate(kinds))
    hidden = "    @abstractmethod\n    def _hidden(self): ..."
    source = f"class Port({parent}):\n    LIMIT = 3\n{body}\n{hidden}\n"
    port = new_wiring().get(Dependency(declare(source)["Port"]))

    assert port.LIMIT == 3
    for position, kind in enumerate(kinds):
        with pytest.raises(MissingDouble, match=rf"^Port\.member_{position} was used"):
            eval(MEMBERS[kind].format(port="port", name=f"member_{position}"))
    with pytest.raises(MissingDouble, match=r"^Port\._hidden was used"):
        port._hidden()
