import inspect
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

from pytest_doubles._dependency import Dependency, file_of
from pytest_doubles._errors import AmbiguousDouble
from pytest_doubles._protocols import is_protocol, members_of
from pytest_doubles._sources import holds_tests, import_heirs_of, import_lookalikes_of


@dataclass(frozen=True)
class Doubles:
    """The doubles one test can see: classes of the tests that inherit from what is asked, or fit its `Protocol`."""

    roots: tuple[Path, ...]
    test_file: Path

    def find(self, wanted: Dependency) -> Dependency | None:
        """The double to use for a dependency, or None. A double asked by its own class is itself."""
        if self._is_test_code(wanted.cls) and not wanted.is_port:
            return wanted
        candidates = self._heirs_of(wanted) or self._lookalikes_of(wanted)
        written_in_test_file = [double for double in candidates if file_of(double.cls) == self.test_file]
        closest = _main_doubles_among(written_in_test_file or candidates)
        if len(closest) > 1:
            names = ", ".join(sorted(str(double) for double in closest))
            raise AmbiguousDouble(
                f"{wanted} has several test doubles ({names}). Ask for one of them in the test signature."
            )
        return closest[0] if closest else None

    def _heirs_of(self, wanted: Dependency) -> list[Dependency]:
        import_heirs_of(wanted.cls.__name__, self.roots)
        return self._visible_among(_all_heirs_of(wanted.cls), wanted)

    def _lookalikes_of(self, wanted: Dependency) -> list[Dependency]:
        if not is_protocol(wanted.cls):
            return []
        import_lookalikes_of(members_of(wanted.cls), self.roots)
        return self._visible_among(self._test_classes(), wanted)

    def _visible_among(self, classes: list[type], wanted: Dependency) -> list[Dependency]:
        return [double for cls in classes if self._is_visible(cls) if (double := wanted.implemented_by(cls))]

    def _test_classes(self) -> list[type]:
        modules = list(sys.modules.values())
        values = [value for module in modules if self._is_test_module(module) for value in vars(module).values()]
        return list(dict.fromkeys(value for value in values if isinstance(value, type)))

    def _is_test_module(self, module: ModuleType) -> bool:
        file = getattr(module, "__file__", None)
        return file is not None and self._is_test_file(Path(file).resolve())

    def _is_test_code(self, cls: type) -> bool:
        file = file_of(cls)
        return file is not None and self._is_test_file(file)

    def _is_test_file(self, file: Path) -> bool:
        return file == self.test_file or any(file.is_relative_to(root) for root in self.roots)

    def _is_visible(self, cls: type) -> bool:
        file = file_of(cls)
        if file is None or not self._is_test_code(cls) or "<locals>" in cls.__qualname__ or inspect.isabstract(cls):
            return False
        if file.name == "conftest.py":
            return self.test_file.is_relative_to(file.parent)
        return file == self.test_file or not holds_tests(file)


def _main_doubles_among(candidates: list[Dependency]) -> list[Dependency]:
    """A variant usually inherits from the main double, which is then the default."""
    ancestors = [double for double in candidates if all(issubclass(other.cls, double.cls) for other in candidates)]
    return ancestors or candidates


def _all_heirs_of(cls: type) -> list[type]:
    subclasses: Callable[[], list[type]] = cls.__subclasses__
    heirs = dict.fromkeys(heir for child in subclasses() for heir in (child, *_all_heirs_of(child)))
    # `@dataclass(slots=True)` creates a second class: keep the one its module exposes.
    return [heir for heir in heirs if getattr(sys.modules.get(heir.__module__), heir.__name__, heir) is heir]
