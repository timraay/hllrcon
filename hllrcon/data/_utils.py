# mypy: disable-error-code="prop-decorator"


import functools
from collections.abc import Callable, Hashable, Iterable
from typing import (
    TYPE_CHECKING,
    Annotated,
    Any,
    ClassVar,
    Generic,
    Never,
    Protocol,
    Self,
    cast,
)

from pydantic import (
    BaseModel,
    ConfigDict,
    PlainSerializer,
    PrivateAttr,
    computed_field,
)
from pydantic.alias_generators import to_snake
from typing_extensions import TypeVar


class IndexedBaseModelKey(Protocol, Hashable):
    def __lt__(self, other: Any) -> bool: ...  # noqa: ANN401


T = TypeVar("T")
if TYPE_CHECKING:
    H = TypeVar("H", bound=IndexedBaseModelKey)
else:
    H = TypeVar("H", bound=Hashable)
R = TypeVar("R", default=Never)


class class_cached_property(Generic[T]):  # noqa: N801
    def __init__(self, func: Callable[[Any], T]) -> None:
        if TYPE_CHECKING or not isinstance(func, classmethod):  # pragma: no cover
            self.func = func
        else:
            self.func = func.__func__
        self.resolved: bool = False
        self.value: T | None = None

    def __get__(self, instance: T | None, owner: type) -> T:
        if not self.resolved:
            self.resolve(owner)
        return self.value  # type: ignore[return-value]

    def resolve(self, cls: type) -> None:
        self.value = self.func(cls)
        self.resolved = True


class IndexedBaseModel(BaseModel, Generic[H, R]):
    model_config = ConfigDict(
        ignored_types=(class_cached_property,),
        frozen=True,
    )
    _lookup_map: ClassVar[dict[Any, "IndexedBaseModel[Any, Any]"]]

    if TYPE_CHECKING:
        id: H = PrivateAttr()

    @classmethod
    def __pydantic_init_subclass__(cls, **kwargs: Any) -> None:  # noqa: ANN401
        if cls.model_fields:
            for base in cls.__mro__:
                if not issubclass(base, IndexedBaseModel):
                    continue

                if (
                    "id" in base.model_fields
                    or "id" in base.model_computed_fields
                    or "id" in base.__dict__
                ):
                    break
            else:
                msg = f"{cls.__name__} must define an 'id' field."
                raise TypeError(msg)

        cls._lookup_map = {}

        for value in cls.__dict__.values():
            if isinstance(value, class_cached_property):
                value.resolve(cls)

    @classmethod
    def _lookup_register(cls, id_: H, instance: Self) -> None:
        if id_ in cls._lookup_map:
            msg = f"{cls.__name__} with ID {id_} already exists."
            raise ValueError(msg)

        cls._lookup_map[id_] = instance

    @classmethod
    def _lookup_fallback(cls, id_: H) -> Self | R:
        msg = f"{cls.__name__} with ID {id_} not found."
        raise ValueError(msg)

    def model_post_init(self, context: Any) -> None:  # noqa: ANN401, ARG002
        self._lookup_register(self.id, self)

    def __eq__(self, other: object) -> bool:
        if type(other) is type(self):
            return self.id == cast("IndexedBaseModel[H, R]", other).id
        if isinstance(other, (int, str)):
            return self.id == other
        return NotImplemented

    def __hash__(self) -> int:
        return hash(self.id)

    def __str__(self) -> str:
        return self.__repr__()

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(id={self.id!r})"

    @classmethod
    def by_id(cls, id_: H) -> Self | R:
        """Look up a model by its identifier.

        Parameters
        ----------
        id_ : H
            The identifier of the model to look up.

        Returns
        -------
        Self | R
            The model instance with the given identifier.

        Raises
        ------
        ValueError
            If no model with the given identifier exists.

        """
        if instance := cls._lookup_map.get(id_):
            return cast("Self", instance)

        return cls._lookup_fallback(id_)

    @classmethod
    def all(cls) -> list[Self]:
        """Return all known instances of the model.

        Returns
        -------
        list[Self]
            A list of all model instances.

        """
        return list(cast("Iterable[Self]", cls._lookup_map.values()))


class CaseInsensitiveIndexedBaseModel(IndexedBaseModel[str, R]):
    id: str

    def __eq__(self, other: object) -> bool:
        if type(other) is type(self):
            return self.id == cast("IndexedBaseModel[str, R]", other).id
        if isinstance(other, str):
            return self.id.lower() == other.lower()
        return NotImplemented

    def __hash__(self) -> int:
        return hash(self.id.lower())

    @classmethod
    def by_id(cls, id_: str) -> Self | R:
        return super().by_id(id_.lower())

    @classmethod
    def _lookup_register(cls, id_: str, instance: Self) -> None:  # ty:ignore[invalid-method-override]
        return super()._lookup_register(id_.lower(), instance)


@functools.total_ordering
class IndexedBaseModelProxy(BaseModel, Generic[H]):
    type: Annotated[
        str,
        PlainSerializer(
            lambda x: to_snake(x).removeprefix("hll_").removeprefix("hllv_"),
            return_type=str,
        ),
    ]
    id: H

    @computed_field(return_type=str)
    @property
    def key(self) -> str:
        return str(self.id)

    def __lt__(self, other: "IndexedBaseModelProxy[H]") -> bool:
        if not isinstance(other, IndexedBaseModelProxy):
            return NotImplemented  # pragma: no cover

        if self.type != other.type:
            return self.type < other.type

        return self.id < other.id

    @classmethod
    def from_model(cls, model: IndexedBaseModel[H, Any]) -> "IndexedBaseModelProxy[H]":
        return cls(type=model.__class__.__name__, id=model.id)


def serialize_model(
    model: IndexedBaseModel[H, Any] | None,
) -> IndexedBaseModelProxy[H] | None:
    if model is None:
        return None
    return IndexedBaseModelProxy.from_model(model)


def serialize_model_sequence(
    models: set[IndexedBaseModel[H, Any]] | list[IndexedBaseModel[H, Any]] | None,
) -> list[IndexedBaseModelProxy[H]] | None:
    if models is None:
        return None
    proxies = [IndexedBaseModelProxy.from_model(model) for model in models]
    if isinstance(models, set):
        proxies.sort()
    return proxies


def model_serializer(hash_type: Hashable, *, optional: bool = False) -> PlainSerializer:
    return_type = list[IndexedBaseModelProxy[hash_type]]  # type: ignore[valid-type] # ty:ignore[invalid-type-form]
    if optional:
        return_type = return_type | None  # type: ignore[misc, assignment]

    return PlainSerializer(
        lambda x: serialize_model(x),  # noqa: PLW0108
        when_used="json",
    )


def model_sequence_serializer(
    hash_type: Hashable,
    *,
    optional: bool = False,
) -> PlainSerializer:
    return_type = list[IndexedBaseModelProxy[hash_type]]  # type: ignore[valid-type] # ty:ignore[invalid-type-form]
    if optional:
        return_type = return_type | None  # type: ignore[misc, assignment]

    return PlainSerializer(
        serialize_model_sequence,
        return_type=return_type,
        when_used="json",
    )
