import functools
import sys
from collections.abc import Iterable
from pathlib import Path
from types import ModuleType
from typing import Any, TypeVar

from pytest_doubles._dependency import Dependency, file_of, resolved
from pytest_doubles._errors import AmbiguousDouble
from pytest_doubles._protocols import is_port, is_protocol, members_of, names_of
from pytest_doubles._sources import holds_tests, import_heirs_of, import_lookalikes_of

Instance = TypeVar("Instance")


class DoubleFolders:
    """The doubles of a test session. Each search runs once, because no test file is loaded after the collection."""

    def __init__(self, roots: tuple[Path, ...]):
        self._roots = roots
        self._failed_imports: dict[Dependency, dict[Path, str]] = {}
        self.heirs_of = functools.cache(self._heirs_of)
        self.lookalikes_of = functools.cache(self._lookalikes_of)
        self.holds = functools.cache(self._holds)
        self._holds_doubles = functools.cache(self._is_double_file)
        self._classes_in = functools.cache(classes_in)
        self.seen_from = functools.cache(self._seen_from)

    def _seen_from(self, test_module: ModuleType) -> "Doubles":
        return Doubles(self, test_module)

    def _heirs_of(self, wanted: Dependency) -> list[Dependency]:
        import_heirs_of(wanted.cls.__name__, self._roots)
        return implementations_among(_all_heirs_of(wanted.cls), wanted)

    def _lookalikes_of(self, wanted: Dependency) -> list[Dependency]:
        """Those of the files made for doubles. Each test file also sees its own."""
        members = members_of(wanted.cls)
        self._failed_imports[wanted] = import_lookalikes_of(members, self._roots)
        modules = [module for module in list(sys.modules.values()) if self._holds_doubles(_file_of_module(module))]
        classes = [cls for module in modules for cls in self._classes_in(module)]
        # Comparing names is fast, and leaves few signatures to compare.
        return implementations_among([cls for cls in classes if names_of(cls).issuperset(members)], wanted)

    def failed_imports_for(self, wanted: Dependency) -> dict[Path, str]:
        """The files that may hold a double, with the reason why Python cannot import them."""
        return self._failed_imports.get(wanted, {})

    def _is_double_file(self, file: str | None) -> bool:
        if file is None or not self.holds(resolved(file)):
            return False
        return Path(file).name == "conftest.py" or not holds_tests(resolved(file))

    def _holds(self, file: Path) -> bool:
        return any(file.is_relative_to(root) for root in self._roots)


class Doubles:
    """The doubles one test can see: classes of the tests that inherit from what is asked, or fit its `Protocol`."""

    def __init__(self, folders: DoubleFolders, test_module: ModuleType):
        self.folders = folders
        self.test_module = test_module
        self.test_file = resolved(str(test_module.__file__))
        self.find = functools.cache(self._find)

    def _find(self, wanted: Dependency) -> Dependency | None:
        """The double to use for a dependency, or None. A double asked by its own class is itself."""
        if self._is_test_code(wanted.cls) and not wanted.is_port:
            return wanted
        candidates = self._visible_among(self.folders.heirs_of(wanted))
        if not candidates and is_protocol(wanted.cls):
            shared = self._visible_among(self.folders.lookalikes_of(wanted))
            candidates = [*shared, *implementations_among(self._visible_in_test_module, wanted)]
        candidates = list(dict.fromkeys(candidates))
        written_in_test_file = [double for double in candidates if file_of(double.cls) == self.test_file]
        closest = _main_doubles_among(written_in_test_file or candidates)
        if len(closest) > 1:
            names = ", ".join(sorted(str(double) for double in closest))
            raise AmbiguousDouble(
                f"{wanted} has several test doubles ({names}). Ask for one of them in the test signature, "
                "or let the others inherit from the one to use by default."
            )
        return closest[0] if closest else None

    @functools.cached_property
    def _visible_in_test_module(self) -> list[type]:
        """A test file mostly imports real code: leave it out once, not for each `Protocol`."""
        return [cls for cls in classes_in(self.test_module) if self._is_visible(cls)]

    def _visible_among(self, doubles: list[Dependency]) -> list[Dependency]:
        return [double for double in doubles if self._is_visible(double.cls)]

    def _is_test_code(self, cls: type) -> bool:
        file = file_of(cls)
        return file is not None and self._is_test_file(file)

    def _is_test_file(self, file: Path) -> bool:
        return file == self.test_file or self.folders.holds(file)

    def _is_visible(self, cls: type) -> bool:
        file = file_of(cls)
        if file is None or not self._is_test_file(file) or "<locals>" in cls.__qualname__ or is_port(cls):
            return False
        if file.name == "conftest.py":
            return self.test_file.is_relative_to(file.parent)
        return file == self.test_file or not holds_tests(file)


def implementations_among(classes: list[type], wanted: Dependency) -> list[Dependency]:
    return [double for cls in classes if (double := wanted.implemented_by(cls))]


def classes_in(module: ModuleType) -> list[type]:
    return instances_among(vars(module).values(), type)


def instances_among(values: Iterable[Any], cls: type[Instance]) -> list[Instance]:
    """`isinstance` would wake up the lazy objects, such as the settings of Django."""
    return [value for value in values if issubclass(type(value), cls)]


def _file_of_module(module: ModuleType) -> str | None:
    return getattr(module, "__file__", None)


def _main_doubles_among(candidates: list[Dependency]) -> list[Dependency]:
    """A variant usually inherits from the main double, which is then the default."""
    ancestors = [double for double in candidates if all(issubclass(other.cls, double.cls) for other in candidates)]
    return ancestors or candidates


def _all_heirs_of(cls: type) -> list[type]:
    # `cls.__subclasses__()` fails if an heir is a metaclass.
    subclasses: list[type] = type.__subclasses__(cls)
    heirs = dict.fromkeys(heir for child in subclasses for heir in (child, *_all_heirs_of(child)))
    # `@dataclass(slots=True)` creates a second class: keep the one its module exposes.
    return [heir for heir in heirs if getattr(sys.modules.get(heir.__module__), heir.__name__, heir) is heir]
