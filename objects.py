"""Values that come from the program itself: functions, classes, objects, modules."""

from dataclasses import dataclass, field


@dataclass(frozen=True, eq=False)
class Function:
    definition: object           # parser.FunctionDef
    closure: object              # interpreter.Environment
    origin: tuple[str, str]      # file it came from; ("", "") is the main program

    @property
    def name(self) -> str:
        return self.definition.name


@dataclass(frozen=True, eq=False)
class Class:
    name: str
    parent: "Class | None"
    methods: dict[str, Function]

    def find(self, name: str) -> Function | None:
        """Look in this class, then in the classes it builds on."""
        owner: Class | None = self
        while owner:
            if name in owner.methods:
                return owner.methods[name]
            owner = owner.parent
        return None


@dataclass(frozen=True, eq=False)
class Instance:
    cls: Class
    fields: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True, eq=False)
class BoundMethod:
    """A method together with the object it was taken from."""

    receiver: object
    function: object  # Function or library.Builtin

    @property
    def name(self) -> str:
        return self.function.name


@dataclass(frozen=True, eq=False)
class Shape:
    """Something drawn in a window."""

    item: int
    widget: object = None  # set for buttons and input boxes


@dataclass(frozen=True, eq=False)
class Module:
    name: str
    values: dict[str, object]
