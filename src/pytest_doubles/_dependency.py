"""What a constructor asks for: a class, and its type arguments if it is generic."""

import enum
import functools
import sys
import sysconfig
import types
import typing
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pytest_doubles._annotations import CLASSES_KEPT, written
from pytest_doubles._protocols import is_port, is_protocol, satisfies


@dataclass(frozen=True)
class Dependency:
    cls: type
    arguments: tuple[Any, ...] = ()

    def __str__(self) -> str:
        if not self.arguments:
            return self.cls.__name__
        arguments = ", ".join(map(written, self.arguments))
        return f"{self.cls.__name__}[{arguments}]"

    @classmethod
    def of(cls, annotation: Any) -> "Dependency | None":
        """The dependency behind an annotation, or None for a plain value (`int`, `Path`, `list[str]`...)."""
        origin = typing.get_origin(annotation)
        if origin is typing.Annotated:
            return cls.of(typing.get_args(annotation)[0])
        if origin in (typing.Union, types.UnionType):
            options = [option for option in typing.get_args(annotation) if option is not types.NoneType]
            return cls.of(options[0]) if len(options) == 1 else None
        wanted = origin or annotation
        if not isinstance(wanted, type) or _is_plain_value(wanted):
            return None
        return cls(wanted, typing.get_args(annotation))

    @property
    def is_port(self) -> bool:
        return is_port(self.cls)

    @property
    def is_first_party(self) -> bool:
        file = file_of(self.cls)
        return file is not None and not _is_installed(file)

    @property
    def is_real_code(self) -> bool:
        """A concrete class of the project: tests run it for real."""
        return self.is_first_party and not self.is_port

    def specialize(self, annotation: Any) -> Any:
        """Replace the type variables of a generic class: `Repository[T]` in `Service[User]` is `Repository[User]`."""
        values = dict(zip(_type_variables(self.cls), self.arguments, strict=False))
        if annotation in values:
            return values[annotation]
        variables = annotation.__parameters__ if typing.get_origin(annotation) else ()
        return annotation[tuple(values.get(variable, variable) for variable in variables)] if variables else annotation

    def implemented_by(self, candidate: type) -> "Dependency | None":
        """The candidate as an answer to this dependency, or None if its type arguments are different ones."""
        return _implementation_of(self, candidate)

    def _implemented_by(self, candidate: type) -> "Dependency | None":
        offered = _arguments_for(candidate, self.cls)
        if offered is None:
            looks_right = is_protocol(self.cls) and satisfies(candidate, self.cls, self.specialize)
            return Dependency(candidate) if looks_right else None
        values: dict[Any, Any] = {}
        for wanted, given in zip(self.arguments, offered, strict=False):
            if not isinstance(given, typing.TypeVar) and given != wanted:
                return None
            values[given] = wanted
        return Dependency(
            candidate, tuple(values[variable] for variable in _type_variables(candidate) if variable in values)
        )

    def accepts(self, other: "Dependency") -> bool:
        implementation = self.implemented_by(other.cls)
        return implementation is not None and (not other.arguments or implementation.arguments in ((), other.arguments))


@functools.lru_cache(maxsize=CLASSES_KEPT)
def _implementation_of(wanted: Dependency, candidate: type) -> Dependency | None:
    return wanted._implemented_by(candidate)


_INSTALLED = {Path(sysconfig.get_path(kind)).resolve() for kind in ("purelib", "platlib", "stdlib")}
# An environment may have several of these folders, for example with `uv run --with`.
_LIBRARY_FOLDERS = {"site-packages", "dist-packages"}


@functools.cache
def _is_installed(file: Path) -> bool:
    return not _LIBRARY_FOLDERS.isdisjoint(file.parts) or any(file.is_relative_to(folder) for folder in _INSTALLED)


def file_of(cls: type) -> Path | None:
    file = getattr(sys.modules.get(cls.__module__), "__file__", None)
    return resolved(file) if file else None


@functools.cache
def resolved(file: str | Path) -> Path:
    return Path(file).resolve()


def _is_plain_value(cls: type) -> bool:
    is_standard = cls.__module__.split(".")[0] in sys.stdlib_module_names
    return is_standard or issubclass(cls, enum.Enum | type) or typing.is_typeddict(cls)


def _type_variables(cls: type) -> tuple[Any, ...]:
    return getattr(cls, "__parameters__", ())


def _arguments_for(cls: type, ancestor: type) -> tuple[Any, ...] | None:
    """The type arguments that a class gives to one of its ancestors, or None if it does not inherit from it."""
    if cls is ancestor:
        return _type_variables(cls)
    for base in cls.__dict__.get("__orig_bases__", cls.__bases__):
        parent = typing.get_origin(base) or base
        if isinstance(parent, type) and ancestor in parent.__mro__:
            values = dict(zip(_type_variables(parent), typing.get_args(base), strict=False))
            return tuple(values.get(argument, argument) for argument in _arguments_for(parent, ancestor) or ())
    return None
