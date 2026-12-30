"""Builds the objects of one test. Knows nothing about pytest."""

from collections.abc import Callable, Iterable, Iterator
from inspect import Parameter
from typing import Any, NoReturn, Protocol, TypeVar

from pytest_doubles._annotations import parameters_of, written
from pytest_doubles._dependency import Dependency
from pytest_doubles._doubles import Doubles
from pytest_doubles._dummies import dummy_of
from pytest_doubles._errors import AmbiguousDouble, DoublesError, MissingDouble, MissingValue
from pytest_doubles._protocols import is_protocol, members_of

Built = TypeVar("Built")


class Wire(Protocol):
    """Type of the `wire` fixture, which builds what a signature cannot ask for."""

    def __call__(self, factory: Callable[..., Built], /, **values: Any) -> Built:
        """Call a class or a function, and find its dependencies.

        Parameters
        ----------
        factory
            The class or function to call.
        **values
            Arguments to pass as they are, such as plain values.

        Returns
        -------
        Built
            What the factory returns. Its dependencies are shared with the rest of the test.

        Raises
        ------
        MissingValue
            If a plain value has no default and is not in `values`.
        AmbiguousDouble
            If several doubles fit a dependency.
        """
        ...


class Wiring:
    """The object graph of one test: one instance per class."""

    def __init__(self, doubles: Doubles, given: Callable[[Dependency], list[Any]]):
        self.refused_uses: list[str] = []
        self.kept_defaults: list[str] = []
        self.instances: dict[Dependency, Any] = {}
        self._doubles = doubles
        self._given = given
        self._being_built: list[Any] = []

    def get(self, wanted: Dependency) -> Any:
        """What the test provides, else a double, else the real class of the project, else a dummy.

        The test asks for it by name: it is an error if it cannot be built.
        """
        return self._find(wanted, self._make)

    def _find(self, wanted: Dependency, make: Callable[[Dependency], Any]) -> Any:
        given = self._given(wanted)
        if len({id(instance) for instance in given}) > 1:
            names = ", ".join(type(instance).__name__ for instance in given)
            raise AmbiguousDouble(f"The test provides several {wanted} ({names}). Keep one of them.")
        return given[0] if given else make(wanted)

    def _make(self, wanted: Dependency) -> Any:
        return self._instance_of(self._code_for(wanted), wanted, self._build_code)

    def _make_dependency(self, wanted: Dependency) -> Any:
        """The test may never use it: having to choose between several doubles is a problem only if it does."""
        try:
            code = self._code_for(wanted)
        except AmbiguousDouble as choice:
            return self.instances.setdefault(wanted, self._dummy_of(wanted, choice))
        return self._instance_of(code, wanted, self._build_or_make_dummy)

    def _instance_of(self, code: Dependency | None, wanted: Dependency, build: Callable[[Dependency], Any]) -> Any:
        chosen = code or wanted
        if chosen not in self.instances:
            self.instances[chosen] = build(code) if code else self._dummy_of(wanted, self._no_double_for(wanted))
        return self.instances[chosen]

    def _build_code(self, code: Dependency) -> Any:
        return self._build(code, code.cls, {})

    def _build_or_make_dummy(self, code: Dependency) -> Any:
        """The test may never use an object that needs a missing value."""
        try:
            return self._build_code(code)
        except MissingValue as missing:
            return self._dummy_of(code, missing)

    def build(self, factory: Callable[..., Built], /, **values: Any) -> Built:
        built: Built = self._build(Dependency.of(factory), factory, values)
        return built

    def types_named(self, name: str, factories: Iterable[Callable[..., Any] | Dependency]) -> set[Dependency]:
        """The types of the parameters with this name, in all the constructors that these factories need."""
        types: set[Dependency] = set()
        seen: set[Dependency] = set()
        waiting = [*factories]
        while waiting:
            for parameter, dependency in self._dependencies_of(waiting.pop()):
                if parameter == name:
                    types.add(dependency)
                elif dependency not in seen:
                    seen.add(dependency)
                    waiting.append(dependency)
        return types

    def _dependencies_of(self, factory: Callable[..., Any] | Dependency) -> Iterator[tuple[str, Dependency]]:
        if isinstance(factory, Dependency):
            try:
                wanted = self._code_for(factory)
            except AmbiguousDouble:
                return
            if wanted is None:
                return
            factory = wanted.cls
        else:
            wanted = Dependency.of(factory)
        for name, parameter in parameters_of(factory).items():
            if dependency := Dependency.of(_annotation_in(wanted, parameter)):
                yield name, dependency

    def _code_for(self, wanted: Dependency) -> Dependency | None:
        """The class to build for a type, or None if the tests have no double for it."""
        return self._doubles.find(wanted) or (wanted if wanted.is_real_code else None)

    def _build(self, wanted: Dependency | None, factory: Callable[..., Any], values: dict[str, Any]) -> Any:
        step = wanted or factory
        if step in self._being_built:
            path = " -> ".join(getattr(built, "__name__", str(built)) for built in [*self._being_built, step])
            raise DoublesError(f"Circular dependency: {path}")
        self._being_built.append(step)
        try:
            return factory(**self._arguments_of(wanted, factory, values))
        finally:
            self._being_built.pop()

    def _arguments_of(
        self, wanted: Dependency | None, factory: Callable[..., Any], values: dict[str, Any]
    ) -> dict[str, Any]:
        arguments = dict(values)
        for name, parameter in parameters_of(factory).items():
            if name in values:
                continue
            annotation = _annotation_in(wanted, parameter)
            dependency = Dependency.of(annotation)
            if dependency and self._must_replace_default(dependency, parameter):
                arguments[name] = self._find(dependency, self._make_dependency)
            elif parameter.default is Parameter.empty:
                raise MissingValue(_missing_value_message(factory, name, annotation))
            elif callable(parameter.default):
                default = getattr(parameter.default, "__qualname__", repr(parameter.default))
                self.kept_defaults.append(f"{factory.__name__}.{name} = {default}")
        return arguments

    def _must_replace_default(self, dependency: Dependency, parameter: Parameter) -> bool:
        """A default value is often the real implementation: only the project's own concrete classes keep it."""
        if parameter.default is Parameter.empty or not dependency.is_real_code:
            return True
        return bool(self._given(dependency)) or self._has_double(dependency)

    def _has_double(self, dependency: Dependency) -> bool:
        try:
            return self._doubles.find(dependency) is not None
        except AmbiguousDouble:
            return True

    def _no_double_for(self, wanted: Dependency) -> MissingDouble:
        failed = self._doubles.folders.failed_imports_for(wanted)
        return MissingDouble(
            f"{wanted} has no test double. {_how_to_write_double_of(wanted)} in your tests, or give one with a fixture."
            + "".join(f"\n{file} may hold one, but its import fails: {reason}" for file, reason in failed.items())
        )

    def _dummy_of(self, wanted: Dependency, reason: DoublesError) -> Any:
        def refuse(member: str) -> NoReturn:
            message = f"{wanted.cls.__name__}.{member} was used, but {reason}"
            self.refused_uses.append(message)
            raise type(reason)(message)

        return dummy_of(wanted.cls, refuse)


def _annotation_in(owner: Dependency | None, parameter: Parameter) -> Any:
    return owner.specialize(parameter.annotation) if owner else parameter.annotation


def _how_to_write_double_of(wanted: Dependency) -> str:
    if not is_protocol(wanted.cls):
        return f"Write a class that inherits from {wanted}"
    members = ", ".join(sorted(members_of(wanted.cls)))
    return f"Write a class that inherits from {wanted}, or has the same members ({members}),"


def _missing_value_message(factory: Callable[..., Any], name: str, annotation: Any) -> str:
    kind = "" if annotation is Parameter.empty else f": {written(annotation)}"
    # Python keeps the text of an annotation that it cannot read.
    reason = f", because nothing defines `{annotation}`" if isinstance(annotation, str) else ""
    return (
        f"{factory.__name__}({name}{kind}) needs a value{reason}. "
        f"Pass it with `wire({factory.__name__}, {name}=...)`, or give the whole object with a fixture."
    )
