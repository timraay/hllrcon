# mypy: disable-error-code="prop-decorator"

from abc import ABC, abstractmethod
from collections.abc import Sequence
from functools import cached_property
from typing import Annotated, Generic, Self, TypeAlias, TypeVar

from pydantic import BaseModel, Field, computed_field

from hllrcon.data._utils import model_serializer
from hllrcon.data.game_modes import HLLGameMode, HLLVGameMode, _GameMode
from hllrcon.data.maps import CardinalDirection, HLLMap, HLLVMap, Orientation, _Map
from hllrcon.data.teams import HLLTeam, HLLVTeam, _Team

MapT = TypeVar("MapT", bound=_Map)
GameModeT = TypeVar("GameModeT", bound=_GameMode)
TeamT = TypeVar("TeamT", bound=_Team)
ShapeT = TypeVar("ShapeT", bound="Shape")

Pos2D = tuple[float, float]
Pos3D = tuple[float, float, float]


def make_2d(value: Pos2D | Pos3D) -> Pos2D:  # pragma: no cover
    if len(value) > 2:
        return (value[0], value[1])
    return value


class Grid(BaseModel, frozen=True):
    """A grid of cells.

    Grids are centered around the origin.

    For non-Skirmish modes, a grid is usually 5x3 or 3x5 in size depending on the map
    orientation, with each cell being roughly 40,000cm x 40,000cm in size.
    """

    size: tuple[int, int]
    """The size of the grid in cells."""
    cell_size_cm: Pos2D
    """The size of each cell in centimeters."""
    offset_cm: Pos2D
    """The center position of the grid in centimeters.

    An offset of (0, 0) means the grid is centered around the origin.
    """

    @classmethod
    def large(
        cls,
        orientation: Orientation,
        *,
        sector_width: int = 3,
        cell_size_cm: Pos2D = (40000.0, 40000.0),
        offset_cm: Pos2D = (0.0, 0.0),
    ) -> "Grid":
        if orientation == Orientation.HORIZONTAL:
            size = (5, sector_width)
        else:
            size = (sector_width, 5)

        return cls(
            size=size,
            cell_size_cm=cell_size_cm,
            offset_cm=offset_cm,
        )

    @classmethod
    def small(
        cls,
        orientation: Orientation,
        *,
        cell_size_cm: Pos2D = (27852.8, 27852.8),
        offset_cm: Pos2D = (0.0, 0.0),
    ) -> "Grid":
        return cls(
            size=(5, 4) if orientation == Orientation.HORIZONTAL else (4, 5),
            cell_size_cm=cell_size_cm,
            offset_cm=offset_cm,
        )

    def world_to_grid_space(self, position_cm: Pos2D | Pos3D) -> Pos2D:
        """Convert a position in world space (centimeters) to grid space (cells).

        Parameters
        ----------
        position_cm : Pos2D | Pos3D
            The position in world space.

        Returns
        -------
        Pos2D
            The position in grid space.

        """
        x, y = make_2d(position_cm)
        ox, oy = self.offset_cm
        return (
            (x - ox) / self.cell_size_cm[0],
            (y - oy) / self.cell_size_cm[1],
        )

    def grid_to_world_space(self, position: Pos2D) -> Pos2D:
        """Convert a position in grid space (cells) to world space (centimeters).

        Parameters
        ----------
        position : Pos2D
            The position in grid space.

        Returns
        -------
        Pos2D
            The position in world space.

        """
        gx, gy = position
        ox, oy = self.offset_cm
        return (
            gx * self.cell_size_cm[0] + ox,
            gy * self.cell_size_cm[1] + oy,
        )

    @computed_field  # type: ignore[misc]
    @cached_property
    def size_cm(self) -> Pos2D:
        """The size of the grid in centimeters."""
        return (
            self.size[0] * self.cell_size_cm[0],
            self.size[1] * self.cell_size_cm[1],
        )

    @computed_field  # type: ignore[misc]
    @cached_property
    def offset(self) -> Pos2D:
        """The center position of the grid in cells.

        An offset of (0, 0) means the grid is centered around the origin.
        """
        return (
            self.offset_cm[0] / self.cell_size_cm[0],
            self.offset_cm[1] / self.cell_size_cm[1],
        )


class Shape(BaseModel, ABC, frozen=True):
    grid: Annotated[Grid, Field(exclude=True)]
    position_cm: Pos2D | Pos3D
    """The position of the shape in world space (centimeters)."""

    @computed_field  # type: ignore[misc]
    @cached_property
    def position(self) -> Pos2D:
        """The position of the shape in grid space (cells)."""
        return self.grid.world_to_grid_space(self.position_cm)

    @abstractmethod
    def is_inside(self, position_cm: Pos2D | Pos3D) -> bool:
        """Check if a position in world space (centimeters) is contained by this shape.

        Parameters
        ----------
        position_cm : Pos2D | Pos3D
            The position in world space.

        Returns
        -------
        bool
            True if the position is inside the shape, False otherwise.

        """


def get_bounds(position: Pos2D, size: Pos2D) -> tuple[Pos2D, Pos2D]:
    x, y = position
    w, h = size
    w2 = w / 2
    h2 = h / 2
    return ((x - w2, y - h2), (x + w2, y + h2))


class Rectangle(Shape, frozen=True):
    position_cm: Pos2D
    size_cm: Pos2D
    """The dimensions of the rectangle in world space (centimeters)."""

    @computed_field  # type: ignore[misc]
    @cached_property
    def size(self) -> Pos2D:
        """The dimensions of the rectangle in grid space (cells)."""
        return (
            self.size_cm[0] / self.grid.cell_size_cm[0],
            self.size_cm[1] / self.grid.cell_size_cm[1],
        )

    @computed_field  # type: ignore[misc]
    @cached_property
    def bounds_cm(self) -> tuple[Pos2D, Pos2D]:
        """The bounds of the rectangle in world space (centimeters).

        Returns a tuple containing the lowest and highest coordinates of the rectangle.
        """
        return get_bounds(self.position_cm, self.size_cm)

    @computed_field  # type: ignore[misc]
    @cached_property
    def bounds(self) -> tuple[Pos2D, Pos2D]:
        """The bounds of the rectangle in grid space (cells).

        Returns a tuple containing the lowest and highest coordinates of the rectangle.
        """
        return get_bounds(self.position, self.size)

    def is_inside(self, position_cm: Pos2D | Pos3D) -> bool:
        x, y = position_cm[0], position_cm[1]
        sx, sy = self.position_cm
        w, h = self.size_cm
        w2, h2 = w / 2, h / 2
        return sx - w2 <= x <= sx + w2 and sy - h2 <= y <= sy + h2


class Sphere(Shape, frozen=True):
    position_cm: Pos3D
    radius_cm: float
    """The radius of the sphere in world space (centimeters)."""

    @computed_field  # type: ignore[misc]
    @cached_property
    def radius(self) -> float:
        """The radius of the sphere in grid space (cells)."""
        return self.radius_cm / max(self.grid.cell_size_cm)

    def is_inside(self, position_cm: Pos2D | Pos3D) -> bool:
        if len(position_cm) >= 3:
            x, y, z = position_cm[0], position_cm[1], position_cm[2]
        else:
            x, y, z = position_cm[0], position_cm[1], self.position_cm[2]

        sx, sy, sz = self.position_cm
        return (x - sx) ** 2 + (y - sy) ** 2 + (z - sz) ** 2 <= self.radius_cm**2


class CaptureZone(BaseModel, Generic[ShapeT], frozen=True):
    shape: ShapeT

    def is_inside(self, position_cm: Pos2D | Pos3D) -> bool:
        """Check if a position is inside of this capture zone.

        Parameters
        ----------
        position_cm : Pos2D | Pos3D
            The position in world space.

        Returns
        -------
        bool
            True if the position is inside the capture zone, False otherwise.

        """
        return self.shape.is_inside(position_cm)


SoftCaptureZone = CaptureZone[Rectangle]
HardCaptureZone = CaptureZone[Sphere]


class Objective(BaseModel, frozen=True):
    """An objective.

    An objective is a point of interest on the map that, when active, can be controlled.
    Teams capture objectives by establishing a presence in the objective's hard and soft
    capture zones.
    """

    id: str
    """The ID of the objective."""
    name: str
    """A name for the objective."""
    soft_capture_zone: SoftCaptureZone
    """The soft capture zone of the objective."""
    hard_capture_zone: HardCaptureZone
    """The hard capture zone, or strongpoint, of the objective."""


class Sector(Rectangle, Generic[TeamT], frozen=True):
    """A sector.

    A sector is a row or column on the map. Sectors usually contain one or more possible
    objectives, and help establish boundaries of larger controllable territories.

    On Warfare and Offensive maps, teams need to capture an objective in a sector before
    they can progress to the next sector.
    """

    objectives: list[Objective]
    initially_controlled_by: Annotated[
        TeamT | None,
        model_serializer(int, optional=True),
    ] = None


def _assert_valid_grid_size(
    grid: Grid,
    num_sectors: int,
    num_objs_per_sector: float,
    map_: _Map,
) -> None:
    msg = "Grid does not match sector amount and size"
    exc = ValueError(msg)

    if num_objs_per_sector != int(num_objs_per_sector):  # pragma: no cover
        raise exc

    num_objs_per_sector = int(num_objs_per_sector)

    if map_.orientation == Orientation.HORIZONTAL:
        w, h = num_sectors, num_objs_per_sector
    else:
        w, h = num_objs_per_sector, num_sectors

    if grid.size != (w, h):  # pragma: no cover
        raise exc


def _with_offset(
    hard_cap: HardCaptureZone,
    grid: Grid,
) -> HardCaptureZone:
    return hard_cap.model_copy(
        update={
            "shape": hard_cap.shape.model_copy(
                update={
                    "position_cm": (
                        hard_cap.shape.position_cm[0] + grid.offset_cm[0],
                        hard_cap.shape.position_cm[1] + grid.offset_cm[1],
                        hard_cap.shape.position_cm[2],
                    ),
                },
            ),
        },
    )


class _Layout(Rectangle, Generic[MapT, GameModeT, TeamT], frozen=True):
    """The general layout of a map.

    The layout defines the size and position of the map, as well as the locations and
    boundaries of sectors and objectives.
    """

    grid: Annotated[Grid, Field(exclude=False)]
    map: Annotated[MapT, model_serializer(str)]
    game_mode: Annotated[GameModeT, model_serializer(str)]
    sectors: Sequence[Sector[TeamT]]
    """A list of sectors. Sectors are ordered from left to right or top to bottom
    depending on the map orientation."""

    @classmethod
    def create_warfare_layout(  # noqa: C901
        cls,
        map_: MapT,
        game_mode: GameModeT,
        grid: Grid,
        sector_matrix: Sequence[Sequence[list[tuple[str, str, HardCaptureZone]]]],
        *,
        do_matrix_row_half_step: bool = False,
        custom_initially_controlled_by: TeamT | None = None,
    ) -> Self:
        num_sectors = len(sector_matrix)
        if num_sectors != 5:  # pragma: no cover
            msg = "Must have exactly 5 sectors"
            raise ValueError(msg)

        num_steps_per_sector = len(sector_matrix[0])
        num_objs_per_sector = (
            ((num_steps_per_sector + 1) / 2)
            if do_matrix_row_half_step
            else num_steps_per_sector
        )
        if not all(
            len(sector) == num_steps_per_sector for sector in sector_matrix
        ):  # pragma: no cover
            msg = "All sectors must have the same number of objective arrays"
            raise ValueError(msg)

        _assert_valid_grid_size(grid, num_sectors, num_objs_per_sector, map_)

        obj_size_cm = grid.cell_size_cm
        mirror_teams = map_.allies_direction in (
            CardinalDirection.BOTTOM_TO_TOP,
            CardinalDirection.RIGHT_TO_LEFT,
        )

        # Compute center of top-left grid cell in world space
        grid_corner_cm = grid.grid_to_world_space(
            (
                (grid.size[0] - 1) / -2,
                (grid.size[1] - 1) / -2,
            ),
        )
        obj_step_size_cm = (
            (grid.cell_size_cm[0] / 2, grid.cell_size_cm[1] / 2)
            if do_matrix_row_half_step
            else grid.cell_size_cm
        )

        sectors: list[Sector[TeamT]] = []
        for sector_idx, sector_data in enumerate(sector_matrix):
            objectives: list[Objective] = []

            # Construct objectives for the sector
            for row_idx, obj_hard_caps in enumerate(sector_data):
                # Compute objective position
                if map_.orientation == Orientation.HORIZONTAL:
                    obj_position_cm = (
                        grid_corner_cm[0] + sector_idx * grid.cell_size_cm[0],
                        grid_corner_cm[1] + row_idx * obj_step_size_cm[1],
                    )
                else:
                    obj_position_cm = (
                        grid.offset_cm[0] + row_idx * obj_step_size_cm[0],
                        grid_corner_cm[1] + sector_idx * grid.cell_size_cm[1],
                    )

                # Create an objective for each hard capture zone in the sector
                for obj_id, obj_name, obj_hard_cap in obj_hard_caps:
                    objective = Objective(
                        id=obj_id,
                        name=obj_name,
                        hard_capture_zone=_with_offset(obj_hard_cap, grid),
                        soft_capture_zone=SoftCaptureZone(
                            shape=Rectangle(
                                grid=grid,
                                position_cm=obj_position_cm,
                                size_cm=obj_size_cm,
                            ),
                        ),
                    )
                    objectives.append(objective)

            # Compute sector position and size
            if map_.orientation == Orientation.HORIZONTAL:
                sector_position_cm = (
                    grid_corner_cm[0] + sector_idx * grid.cell_size_cm[0],
                    grid.offset_cm[1],
                )
                sector_size_cm = (grid.cell_size_cm[0], grid.size_cm[1])
            else:
                sector_position_cm = (
                    grid.offset_cm[0],
                    grid_corner_cm[1] + sector_idx * grid.cell_size_cm[1],
                )
                sector_size_cm = (grid.size_cm[0], grid.cell_size_cm[1])

            # Determine which team initially controls the sector
            initially_contolled_by: TeamT | None = None
            if custom_initially_controlled_by is not None:  # pragma: no cover
                initially_contolled_by = custom_initially_controlled_by
            elif sector_idx < 2:
                initially_contolled_by = (
                    map_.axis.team if mirror_teams else map_.allies.team
                )
            elif sector_idx > 2:
                initially_contolled_by = (
                    map_.allies.team if mirror_teams else map_.axis.team
                )

            sector: Sector[TeamT] = Sector(
                grid=grid,
                position_cm=sector_position_cm,
                size_cm=sector_size_cm,
                objectives=objectives,
                initially_controlled_by=initially_contolled_by,
            )
            sectors.append(sector)

        return cls(
            grid=grid,
            position_cm=grid.offset_cm,
            size_cm=grid.size_cm,
            map=map_,
            game_mode=game_mode,
            sectors=sectors,
        )

    # TODO: Test this method
    """
    @classmethod
    def create_offensive_layout(
        cls,
        map_: MapT,
        game_mode: GameModeT,
        grid: Grid,
        sector_matrix: Sequence[Sequence[list[tuple[str, str, HardCaptureZone]]]],
        attacking_team: TeamT,
        *,
        do_matrix_row_half_step: bool = False,
    ) -> Self:
        return cls.create_warfare_layout(
            map_,
            game_mode,
            grid,
            sector_matrix,
            do_matrix_row_half_step=do_matrix_row_half_step,
            custom_initially_controlled_by=attacking_team,
        )
    """

    @classmethod
    def create_skirmish_layout(
        cls,
        map_: MapT,
        game_mode: GameModeT,
        grid: Grid,
        obj_data: tuple[str, str, HardCaptureZone],
    ) -> Self:
        num_sectors = 5
        num_objs_per_sector = 4

        _assert_valid_grid_size(grid, num_sectors, num_objs_per_sector, map_)

        obj_size_cm = grid.cell_size_cm
        mirror_teams = map_.allies_direction in (
            CardinalDirection.TOP_TO_BOTTOM,
            CardinalDirection.LEFT_TO_RIGHT,
        )

        # Compute center of top-left grid cell in world space
        grid_corner_cm = grid.grid_to_world_space(
            (
                (grid.size[0] - 1) / -2,
                (grid.size[1] - 1) / -2,
            ),
        )

        # Construct objective
        obj_id, obj_name, obj_hard_cap = obj_data
        objective = Objective(
            id=obj_id,
            name=obj_name,
            hard_capture_zone=_with_offset(obj_hard_cap, grid),
            soft_capture_zone=SoftCaptureZone(
                shape=Rectangle(
                    grid=grid,
                    position_cm=grid.offset_cm,
                    size_cm=obj_size_cm,
                ),
            ),
        )

        sectors: list[Sector[TeamT]] = []
        for sector_idx in range(5):
            objectives: list[Objective] = [objective] if sector_idx == 2 else []

            # Compute sector position and size
            if map_.orientation == Orientation.HORIZONTAL:
                sector_position_cm = (
                    grid_corner_cm[0] + sector_idx * grid.cell_size_cm[0],
                    grid.offset_cm[1],
                )
                sector_size_cm = (grid.cell_size_cm[0], grid.size_cm[1])
            else:
                sector_position_cm = (
                    grid.offset_cm[0],
                    grid_corner_cm[1] + sector_idx * grid.cell_size_cm[1],
                )
                sector_size_cm = (grid.size_cm[0], grid.cell_size_cm[1])

            # Determine which team initially controls the sector
            initially_contolled_by: TeamT | None = None
            if sector_idx < 2:
                initially_contolled_by = (
                    map_.axis.team if mirror_teams else map_.allies.team
                )
            elif sector_idx > 2:
                initially_contolled_by = (
                    map_.allies.team if mirror_teams else map_.axis.team
                )

            sector: Sector[TeamT] = Sector(
                grid=grid,
                position_cm=sector_position_cm,
                size_cm=sector_size_cm,
                objectives=objectives,
                initially_controlled_by=initially_contolled_by,
            )
            sectors.append(sector)

        return cls(
            grid=grid,
            position_cm=grid.offset_cm,
            size_cm=grid.size_cm,
            map=map_,
            game_mode=game_mode,
            sectors=sectors,
        )

    # TODO: Test this method
    """
    @classmethod
    def create_conquest_layout(
        cls,
        map_: MapT,
        game_mode: GameModeT,
        grid: Grid,
        sector2_obj_data: tuple[str, str, HardCaptureZone],
        sector3_objs_data: Sequence[tuple[str, str, HardCaptureZone]],
        sector4_obj_data: tuple[str, str, HardCaptureZone],
    ) -> Self:
        num_sectors = 5
        num_objs_per_sector = len(sector3_objs_data)

        _assert_valid_grid_size(grid, num_sectors, num_objs_per_sector, map_)

        obj_size_cm = grid.cell_size_cm
        mirror_teams = map_.allies_direction in (
            CardinalDirection.TOP_TO_BOTTOM,
            CardinalDirection.LEFT_TO_RIGHT,
        )

        # Compute center of top-left grid cell in world space
        grid_corner_cm = grid.grid_to_world_space(
            (
                (grid.size[0] - 1) / -2,
                (grid.size[1] - 1) / -2,
            ),
        )

        def obj_data_to_objective(
            obj_data: tuple[str, str, HardCaptureZone],
        ) -> Objective:
            obj_id, obj_name, obj_hard_cap = obj_data

            # Find cell position of the objective
            hard_cap_position = grid.world_to_grid_space(obj_hard_cap.shape.position_cm)
            soft_cap_position = (
                math.floor(hard_cap_position[0]) + 0.5,
                math.floor(hard_cap_position[1]) + 0.5,
            )
            soft_cap_position_cm = grid.grid_to_world_space(soft_cap_position)

            return Objective(
                id=obj_id,
                name=obj_name,
                hard_capture_zone=_with_offset(obj_hard_cap, grid),
                soft_capture_zone=SoftCaptureZone(
                    shape=Rectangle(
                        grid=grid,
                        position_cm=soft_cap_position_cm,
                        size_cm=obj_size_cm,
                    ),
                ),
            )

        sectors: list[Sector[TeamT]] = []
        for sector_idx in range(5):
            objectives: list[Objective] = []

            if sector_idx == 1:
                objective = obj_data_to_objective(sector2_obj_data)
                objectives = [objective]
            elif sector_idx == 2:
                objectives = [
                    obj_data_to_objective(obj_data) for obj_data in sector3_objs_data
                ]
            elif sector_idx == 3:
                objective = obj_data_to_objective(sector4_obj_data)
                objectives = [objective]

            # Compute sector position and size
            if map_.orientation == Orientation.HORIZONTAL:
                sector_position_cm = (
                    grid_corner_cm[0] + sector_idx * grid.cell_size_cm[0],
                    grid.offset_cm[1],
                )
                sector_size_cm = (grid.cell_size_cm[0], grid.size_cm[1])
            else:
                sector_position_cm = (
                    grid.offset_cm[0],
                    grid_corner_cm[1] + sector_idx * grid.cell_size_cm[1],
                )
                sector_size_cm = (grid.size_cm[0], grid.cell_size_cm[1])

            # Determine which team initially controls the sector
            initially_contolled_by: TeamT | None = None
            if sector_idx < 2:
                initially_contolled_by = (
                    map_.axis.team if mirror_teams else map_.allies.team
                )
            elif sector_idx > 2:
                initially_contolled_by = (
                    map_.allies.team if mirror_teams else map_.axis.team
                )

            sector: Sector[TeamT] = Sector(
                grid=grid,
                position_cm=sector_position_cm,
                size_cm=sector_size_cm,
                objectives=objectives,
                initially_controlled_by=initially_contolled_by,
            )
            sectors.append(sector)

        return cls(
            grid=grid,
            position_cm=grid.offset_cm,
            size_cm=grid.size_cm,
            map=map_,
            game_mode=game_mode,
            sectors=sectors,
        )
    """

    @classmethod
    def convert_warfare_layout_to_offensive(
        cls,
        warfare_layout: "_Layout[MapT, GameModeT, TeamT]",
        game_mode: GameModeT,
        attacking_team: TeamT,
    ) -> Self:
        l = warfare_layout  # noqa: E741

        return cls(
            grid=l.grid,
            position_cm=l.position_cm,
            size_cm=l.size_cm,
            map=l.map,
            game_mode=game_mode,  # Overridden!
            sectors=[
                Sector(
                    grid=sector.grid,
                    position_cm=sector.position_cm,
                    size_cm=sector.size_cm,
                    objectives=sector.objectives,
                    initially_controlled_by=attacking_team,  # Overridden!
                )
                for sector in l.sectors
            ],
        )

    @classmethod
    def convert_warfare_layout_to_conquest(
        cls,
        warfare_layout: "_Layout[MapT, GameModeT, TeamT]",
        game_mode: GameModeT,
    ) -> Self:
        l = warfare_layout  # noqa: E741

        return cls(
            grid=l.grid,
            position_cm=l.position_cm,
            size_cm=l.size_cm,
            map=l.map,
            game_mode=game_mode,  # Overridden!
            sectors=[
                l.sectors[0].model_copy(update={"objectives": []}),
                l.sectors[1].model_copy(
                    update={"objectives": [l.sectors[1].objectives[1]]},
                ),
                l.sectors[2],
                l.sectors[3].model_copy(
                    update={"objectives": [l.sectors[3].objectives[1]]},
                ),
                l.sectors[4].model_copy(update={"objectives": []}),
            ],
        )


class HLLLayout(_Layout[HLLMap, HLLGameMode, HLLTeam], frozen=True):
    pass


class HLLVLayout(_Layout[HLLVMap, HLLVGameMode, HLLVTeam], frozen=True):
    pass


AnyLayout: TypeAlias = HLLLayout | HLLVLayout


def _obj_data(
    id_: str,
    name: str,
    grid: Grid,
    position_cm: Pos3D,
    radius_cm: float,
) -> tuple[str, str, HardCaptureZone]:
    return (
        id_,
        name,
        HardCaptureZone(
            shape=Sphere(
                grid=grid,
                position_cm=position_cm,
                radius_cm=radius_cm,
            ),
        ),
    )


_grid = Grid.large(HLLMap.CARENTAN.orientation, cell_size_cm=(40320, 40320))
LAYOUT_CARENTAN_WARFARE = HLLLayout.create_warfare_layout(
    map_=HLLMap.CARENTAN,
    game_mode=HLLGameMode.WARFARE,
    grid=_grid,
    sector_matrix=(
        (
            [
                _obj_data(
                    "BLACTOT",
                    "Blactot",
                    grid=_grid,
                    position_cm=(-65543.41, -39731.965, 1359.9531),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "502ND START",
                    "502nd Start",
                    grid=_grid,
                    position_cm=(-67076.41, 4670.035, 123.953125),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "FARM RUINS",
                    "Farm Ruins",
                    grid=_grid,
                    position_cm=(-68814.41, 37720.035, 365.95312),
                    radius_cm=5000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "PUMPING STATION",
                    "Pumping Station",
                    grid=_grid,
                    position_cm=(-36748.406, -29821.965, 146.95312),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "RUINS",
                    "Ruins",
                    grid=_grid,
                    position_cm=(-26183.406, 2343.0352, 101.953125),
                    radius_cm=3000.0,
                ),
            ],
            [
                _obj_data(
                    "DERAILED TRAIN",
                    "Derailed Train",
                    grid=_grid,
                    position_cm=(-39381.406, 28975.035, 279.95312),
                    radius_cm=5000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "CANAL CROSSING",
                    "Canal Crossing",
                    grid=_grid,
                    position_cm=(5892.5938, -39387.965, 279.95312),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "TOWN CENTER",
                    "Town Center",
                    grid=_grid,
                    position_cm=(1021.59375, -1021.96484, 104.953125),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "TRAIN STATION",
                    "Train Station",
                    grid=_grid,
                    position_cm=(246.59375, 27698.035, 176.95312),
                    radius_cm=5000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "CUSTOMS",
                    "Customs",
                    grid=_grid,
                    position_cm=(40816.594, -34224.965, 279.95312),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "RAIL CROSSING",
                    "Rail Crossing",
                    grid=_grid,
                    position_cm=(44171.594, -6296.965, 279.95312),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "MONT HALAIS",
                    "Mount Halais",
                    grid=_grid,
                    position_cm=(33828.594, 51343.035, 2518.9531),
                    radius_cm=3973.6313,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "CANAL LOCKS",
                    "Canal Locks",
                    grid=_grid,
                    position_cm=(66826.59, -26456.965, 279.95312),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "RAIL CAUSEWAY",
                    "Rail Causeway",
                    grid=_grid,
                    position_cm=(75611.59, 5968.035, 279.95312),
                    radius_cm=5495.63,
                ),
            ],
            [
                _obj_data(
                    "LA MAISON DES ORMES",
                    "La Maison Des Ormes",
                    grid=_grid,
                    position_cm=(72222.59, 38476.035, 103.53516),
                    radius_cm=5000.0,
                ),
            ],
        ),
    ),
)
LAYOUT_CARENTAN_OFFENSIVE_ALLIES = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_CARENTAN_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.ALLIES,
)
LAYOUT_CARENTAN_OFFENSIVE_AXIS = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_CARENTAN_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.AXIS,
)
LAYOUT_CARENTAN_CONQUEST = HLLLayout.convert_warfare_layout_to_conquest(
    LAYOUT_CARENTAN_WARFARE,
    game_mode=HLLGameMode.CONQUEST,
)
_grid = Grid.small(HLLMap.CARENTAN.orientation, offset_cm=(150.0, -110.0))
LAYOUT_CARENTAN_SKIRMISH = HLLLayout.create_skirmish_layout(
    map_=HLLMap.CARENTAN,
    game_mode=HLLGameMode.SKIRMISH,
    grid=_grid,
    obj_data=_obj_data(
        "Town Center",
        "Town Center",
        grid=_grid,
        position_cm=(60.0, 160.0, -850.0),
        radius_cm=8000.0,
    ),
)

_grid = Grid.large(HLLMap.DRIEL.orientation, cell_size_cm=(39680, 39680))
LAYOUT_DRIEL_WARFARE = HLLLayout.create_warfare_layout(
    map_=HLLMap.DRIEL,
    game_mode=HLLGameMode.WARFARE,
    grid=_grid,
    sector_matrix=(
        (
            [
                _obj_data(
                    "OOSTERBEEK APPROACH",
                    "Oosterbeek Approach",
                    grid=_grid,
                    position_cm=(-36028.543, -79955.25, -412.13928),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "ROSANDER POLDER",
                    "Rosander Polder",
                    grid=_grid,
                    position_cm=(2809.0745, -78795.875, -159.22235),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "KASTEEL ROSANDE",
                    "Kasteel Rosande",
                    grid=_grid,
                    position_cm=(38371.14, -76418.7, 86.83746),
                    radius_cm=7000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "BOATYARD",
                    "Boatyard",
                    grid=_grid,
                    position_cm=(-38518.715, -33980.625, -205.24878),
                    radius_cm=7000.0,
                ),
            ],
            [
                _obj_data(
                    "BRIDGEWAY",
                    "Bridgeway",
                    grid=_grid,
                    position_cm=(3880.9673, -39449.43, -249.79703),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "RIJN BANKS",
                    "Rijn Banks",
                    grid=_grid,
                    position_cm=(39177.535, -42960.49, -309.9341),
                    radius_cm=7000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "BRICK FACTORY",
                    "Brick Factory",
                    grid=_grid,
                    position_cm=(-39703.027, 6122.7656, -205.24878),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "RAILWAY BRIDGE",
                    "Railway Bridge",
                    grid=_grid,
                    position_cm=(2882.3755, -3877.2988, -205.24878),
                    radius_cm=9000.0,
                ),
            ],
            [
                _obj_data(
                    "GUN EMPLACEMENTS",
                    "Gun Emplacements",
                    grid=_grid,
                    position_cm=(43301.99, -2530.0012, -205.24878),
                    radius_cm=5500.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "RIETVELD",
                    "Rietveld",
                    grid=_grid,
                    position_cm=(-40615.844, 40909.707, -375.4043),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "SOUTH RAILWAY",
                    "South Railway",
                    grid=_grid,
                    position_cm=(3826.8418, 42206.754, -429.63922),
                    radius_cm=8000.0,
                ),
            ],
            [
                _obj_data(
                    "MIDDEL ROAD",
                    "Middel Road",
                    grid=_grid,
                    position_cm=(41461.46, 38457.824, -205.24878),
                    radius_cm=6000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "ORCHARDS",
                    "Orchards",
                    grid=_grid,
                    position_cm=(-39533.195, 77266.98, -329.62988),
                    radius_cm=8000.0,
                ),
            ],
            [
                _obj_data(
                    "SCHADUWWOLKEN FARM",
                    "Schaduwwolken Farm",
                    grid=_grid,
                    position_cm=(-2113.1738, 75816.06, -357.01),
                    radius_cm=6500.0,
                ),
            ],
            [
                _obj_data(
                    "FIELDS",
                    "Fields",
                    grid=_grid,
                    position_cm=(41461.46, 75453.516, -205.25464),
                    radius_cm=6000.0,
                ),
            ],
        ),
    ),
)
LAYOUT_DRIEL_OFFENSIVE_ALLIES = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_DRIEL_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.ALLIES,
)
LAYOUT_DRIEL_OFFENSIVE_AXIS = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_DRIEL_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.AXIS,
)
_grid = Grid.small(HLLMap.DRIEL.orientation, offset_cm=(-7500.0, 0.0))
LAYOUT_DRIEL_SKIRMISH = HLLLayout.create_skirmish_layout(
    map_=HLLMap.DRIEL,
    game_mode=HLLGameMode.SKIRMISH,
    grid=_grid,
    obj_data=_obj_data(
        "UNDERPASS",
        "Underpass",
        grid=_grid,
        position_cm=(2600.0, -750.0, 450.0),
        radius_cm=8000.0,
    ),
)

_grid = Grid.large(HLLMap.EL_ALAMEIN.orientation, cell_size_cm=(39680, 39680))
LAYOUT_ELALAMEIN_WARFARE = HLLLayout.create_warfare_layout(
    map_=HLLMap.EL_ALAMEIN,
    game_mode=HLLGameMode.WARFARE,
    grid=_grid,
    sector_matrix=(
        (
            [
                _obj_data(
                    "VEHICLE DEPOT",
                    "Vehicle Depot",
                    grid=_grid,
                    position_cm=(-68233.38, -37264.52, 968.23914),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "ARTILLERY GUNS",
                    "Artillery Guns",
                    grid=_grid,
                    position_cm=(-71609.83, -8175.4565, -228.91907),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "MITEIRIYA RIDGE",
                    "Miteiriya Ridge",
                    grid=_grid,
                    position_cm=(-79261.695, 36680.625, 1629.1664),
                    radius_cm=6000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "HAMLET RUINS",
                    "Hamlet Ruins",
                    grid=_grid,
                    position_cm=(-37466.633, -37732.38, -1402.2225),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "EL MREIR",
                    "El Mreir",
                    grid=_grid,
                    position_cm=(-37776.816, -2887.5278, -1248.4254),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "WATCHTOWER",
                    "Watchtower",
                    grid=_grid,
                    position_cm=(-40818.59, 37838.586, 648.23755),
                    radius_cm=6000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "DESERT RAT TRENCHES",
                    "Desert Rat Trenches",
                    grid=_grid,
                    position_cm=(4880.006, -40988.05, 831.8468),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "OASIS",
                    "Oasis",
                    grid=_grid,
                    position_cm=(-2900.921, -851.27783, -1248.4254),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "VALLEY",
                    "Valley",
                    grid=_grid,
                    position_cm=(1970.4421, 35186.074, -787.2982),
                    radius_cm=8190.72,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "FUEL DEPOT",
                    "Fuel Depot",
                    grid=_grid,
                    position_cm=(43333.848, -35426.484, -1862.4927),
                    radius_cm=7000.0,
                ),
            ],
            [
                _obj_data(
                    "AIRFIELD COMMAND",
                    "Airfield Command",
                    grid=_grid,
                    position_cm=(38495.92, -4155.8906, -1057.3627),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "AIRFIELD HANGARS",
                    "Airfield Hangars",
                    grid=_grid,
                    position_cm=(41085.367, 32927.33, -1248.4176),
                    radius_cm=8000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "CLIFFSIDE VILLAGE",
                    "Cliffside Village",
                    grid=_grid,
                    position_cm=(68942.24, -39028.402, 550.42114),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "AMBUSHED CONVOY",
                    "Ambushed Convoy",
                    grid=_grid,
                    position_cm=(72480.45, -2526.4434, -1248.4176),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "QUARRY",
                    "Quarry",
                    grid=_grid,
                    position_cm=(78760.73, 41540.4, -69.86389),
                    radius_cm=6000.0,
                ),
            ],
        ),
    ),
)
LAYOUT_ELALAMEIN_OFFENSIVE_ALLIES = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_ELALAMEIN_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.ALLIES,
)
LAYOUT_ELALAMEIN_OFFENSIVE_AXIS = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_ELALAMEIN_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.AXIS,
)
_grid = Grid.small(HLLMap.EL_ALAMEIN.orientation, offset_cm=(-20.0, 28190.0))
LAYOUT_ELALAMEIN_SKIRMISH = HLLLayout.create_skirmish_layout(
    map_=HLLMap.EL_ALAMEIN,
    game_mode=HLLGameMode.SKIRMISH,
    grid=_grid,
    obj_data=_obj_data(
        "OASIS",
        "Oasis",
        grid=_grid,
        position_cm=(-171.79688, -4065.439, -850.0),
        radius_cm=6000.0,
    ),
)

_grid = Grid.large(HLLMap.ELSENBORN_RIDGE.orientation)
LAYOUT_ELSENBORNRIDGE_WARFARE = HLLLayout.create_warfare_layout(
    map_=HLLMap.ELSENBORN_RIDGE,
    game_mode=HLLGameMode.WARFARE,
    grid=_grid,
    sector_matrix=(
        (
            [
                _obj_data(
                    "99TH COMMAND CENTRE",
                    "99th Command Centre",
                    grid=_grid,
                    position_cm=(-39637.496, -67610.96, 5383.203),
                    radius_cm=7500.0,
                ),
            ],
            [
                _obj_data(
                    "GUN BATTERY",
                    "Gun Battery",
                    grid=_grid,
                    position_cm=(420.0, -69376.0, 6308.203),
                    radius_cm=8000.0,
                ),
            ],
            [
                _obj_data(
                    "U.S. CAMP",
                    "U.S. Camp",
                    grid=_grid,
                    position_cm=(50979.016, -67675.0, 6308.203),
                    radius_cm=7000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "ELSENBORN RIDGE",
                    "Elsenborn Ridge",
                    grid=_grid,
                    position_cm=(-30950.0, -41967.96, 6858.203),
                    radius_cm=7000.0,
                ),
            ],
            [
                _obj_data(
                    "FARAHILDE FARM",
                    "Farahilde Farm",
                    grid=_grid,
                    position_cm=(10158.0, -30210.0, 5808.203),
                    radius_cm=8000.0,
                ),
            ],
            [
                _obj_data(
                    "JENSIT PILLBOXES",
                    "Jensit Pillboxes",
                    grid=_grid,
                    position_cm=(49674.99, -28085.947, 5108.2026),
                    radius_cm=7000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "ROAD TO ELSENBORN RIDGE",
                    "Road To Elsenborn Ridge",
                    grid=_grid,
                    position_cm=(-40964.0, 3317.0, 6608.203),
                    radius_cm=8000.0,
                ),
            ],
            [
                _obj_data(
                    "DUGOUT TANKS",
                    "Dug Out Tank",
                    grid=_grid,
                    position_cm=(-9124.0, 2404.0, 5608.203),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "CHECKPOINT",
                    "Checkpoint",
                    grid=_grid,
                    position_cm=(40444.914, 6529.1445, 1716.1997),
                    radius_cm=5000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "ERELSDELL FARMHOUSE",
                    "Erelsdell Farmhouse",
                    grid=_grid,
                    position_cm=(-41672.0, 38246.0, 3633.2031),
                    radius_cm=8000.0,
                ),
            ],
            [
                _obj_data(
                    "AA BATTERY",
                    "AA Battery",
                    grid=_grid,
                    position_cm=(8607.678, 33127.07, 2796.5845),
                    radius_cm=7000.0,
                ),
            ],
            [
                _obj_data(
                    "HINTERBERG",
                    "Hinterburg",
                    grid=_grid,
                    position_cm=(39637.227, 39888.688, 3225.2002),
                    radius_cm=8000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "SUPPLY CACHE",
                    "Supply Cache",
                    grid=_grid,
                    position_cm=(-25666.0, 66300.0, 2862.2031),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "FOXHOLES",
                    "Foxholes",
                    grid=_grid,
                    position_cm=(12223.855, 67172.27, -364.80078),
                    radius_cm=7000.0,
                ),
            ],
            [
                _obj_data(
                    "FUEL DEPOT",
                    "Fuel Depot",
                    grid=_grid,
                    position_cm=(38049.76, 70408.04, 2951.984),
                    radius_cm=7000.0,
                ),
            ],
        ),
    ),
)
LAYOUT_ELSENBORNRIDGE_OFFENSIVE_ALLIES = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_ELSENBORNRIDGE_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.ALLIES,
)
LAYOUT_ELSENBORNRIDGE_OFFENSIVE_AXIS = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_ELSENBORNRIDGE_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.AXIS,
)
_grid = Grid.small(HLLMap.ELSENBORN_RIDGE.orientation)
LAYOUT_ELSENBORNRIDGE_SKIRMISH = HLLLayout.create_skirmish_layout(
    map_=HLLMap.ELSENBORN_RIDGE,
    game_mode=HLLGameMode.SKIRMISH,
    grid=_grid,
    obj_data=_obj_data(
        "DUG OUT TANK",
        "Dug Out Tank",
        grid=_grid,
        position_cm=(-8510.0, 1410.0, -279.18115),
        radius_cm=5000.0,
    ),
)

_grid = Grid.large(HLLMap.FOY.orientation, cell_size_cm=(39680, 39680))
LAYOUT_FOY_WARFARE = HLLLayout.create_warfare_layout(
    map_=HLLMap.FOY,
    game_mode=HLLGameMode.WARFARE,
    grid=_grid,
    sector_matrix=(
        (
            [
                _obj_data(
                    "ROAD TO RECOGNE",
                    "Road To Recogne",
                    grid=_grid,
                    position_cm=(-49755.0, -74340.0, -211.0),
                    radius_cm=2750.0,
                ),
            ],
            [
                _obj_data(
                    "COBRU APPROACH",
                    "Cobru Approach",
                    grid=_grid,
                    position_cm=(9952.0, -74787.0, -243.0),
                    radius_cm=3500.0,
                ),
            ],
            [
                _obj_data(
                    "ROAD TO NOVILLE",
                    "Road To Noville",
                    grid=_grid,
                    position_cm=(38286.176, -76947.95, -243.0),
                    radius_cm=5343.75,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "COBRU FACTORY",
                    "Cobru Factory",
                    grid=_grid,
                    position_cm=(-29988.0, -44676.0, -890.0),
                    radius_cm=5500.0,
                ),
            ],
            [
                _obj_data(
                    "FOY",
                    "Foy",
                    grid=_grid,
                    position_cm=(-9586.0, -34052.0, -551.0),
                    radius_cm=3250.0,
                ),
            ],
            [
                _obj_data(
                    "FLAK BATTERY",
                    "Flak Battery",
                    grid=_grid,
                    position_cm=(45241.0, -39594.0, -964.0),
                    radius_cm=4000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "WEST BEND",
                    "West Bend",
                    grid=_grid,
                    position_cm=(-53153.0, -12966.0, -634.0),
                    radius_cm=5500.0,
                ),
            ],
            [
                _obj_data(
                    "SOUTHERN EDGE",
                    "Southern Edge",
                    grid=_grid,
                    position_cm=(-1114.0, 589.0, -102.0),
                    radius_cm=4738.37,
                ),
            ],
            [
                _obj_data(
                    "DUGOUT BARN",
                    "Dugout Barn",
                    grid=_grid,
                    position_cm=(46085.04, -4721.094, -1008.08936),
                    radius_cm=4139.884,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "N30 HIGHWAY",
                    "N30 Highway",
                    grid=_grid,
                    position_cm=(-38407.0, 31775.0, -142.0),
                    radius_cm=6250.0,
                ),
            ],
            [
                _obj_data(
                    "BIZORY-FOY ROAD",
                    "Bizory-Foy Road",
                    grid=_grid,
                    position_cm=(10035.0, 39390.0, -545.0),
                    radius_cm=3500.0,
                ),
            ],
            [
                _obj_data(
                    "EASTERN OURTHE",
                    "Eastern Ourthe",
                    grid=_grid,
                    position_cm=(45845.0, 27822.0, -771.0),
                    radius_cm=4531.25,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "ROAD TO BASTOGNE",
                    "Road To Bastogne",
                    grid=_grid,
                    position_cm=(-52862.0, 63773.0, 112.0),
                    radius_cm=4000.0,
                ),
            ],
            [
                _obj_data(
                    "BOIS JACQUES",
                    "Bois Jacques",
                    grid=_grid,
                    position_cm=(-5582.0, 68237.0, 1106.0),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "FOREST OUTSKIRTS",
                    "Forest Outskirts",
                    grid=_grid,
                    position_cm=(46279.0, 67141.0, 512.0),
                    radius_cm=5000.0,
                ),
            ],
        ),
    ),
)
LAYOUT_FOY_OFFENSIVE_ALLIES = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_FOY_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.ALLIES,
)
LAYOUT_FOY_OFFENSIVE_AXIS = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_FOY_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.AXIS,
)
LAYOUT_FOY_CONQUEST = HLLLayout.convert_warfare_layout_to_conquest(
    LAYOUT_FOY_WARFARE,
    game_mode=HLLGameMode.CONQUEST,
)

_grid = Grid.large(HLLMap.HILL_400.orientation, cell_size_cm=(39680, 39680))
LAYOUT_HILL400_WARFARE = HLLLayout.create_warfare_layout(
    map_=HLLMap.HILL_400,
    game_mode=HLLGameMode.WARFARE,
    grid=_grid,
    sector_matrix=(
        (
            [
                _obj_data(
                    "CONVOY AMBUSH",
                    "Convoy Ambush",
                    grid=_grid,
                    position_cm=(-65875.18, -36966.816, 6207.824),
                    radius_cm=3000.0,
                ),
            ],
            [
                _obj_data(
                    "FEDERHECKE JUNCTION",
                    "Federchecke Junction",
                    grid=_grid,
                    position_cm=(-65367.926, 2874.167, 10826.176),
                    radius_cm=4250.0,
                ),
            ],
            [
                _obj_data(
                    "STUCKCHEN FARM",
                    "Stuckchen Farm",
                    grid=_grid,
                    position_cm=(-63938.484, 42413.004, 8142.296),
                    radius_cm=3000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "ROER RIVER HOUSE",
                    "Roer River House",
                    grid=_grid,
                    position_cm=(-38405.066, -43380.766, -342.3706),
                    radius_cm=3000.0,
                ),
            ],
            [
                _obj_data(
                    "BERGSTEIN CHURCH",
                    "Bergstein Church",
                    grid=_grid,
                    position_cm=(-30580.357, 8420.501, 11575.116),
                    radius_cm=3000.0,
                ),
            ],
            [
                _obj_data(
                    "KIRCHWEG",
                    "Kirchweg",
                    grid=_grid,
                    position_cm=(-41257.29, 31282.14, 8949.19),
                    radius_cm=3000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "FLAK PITS",
                    "Flak Pits",
                    grid=_grid,
                    position_cm=(1384.4886, -33584.805, 8937.715),
                    radius_cm=3000.0,
                ),
            ],
            [
                _obj_data(
                    "HILL 400",
                    "Hill 400",
                    grid=_grid,
                    position_cm=(-1408.8995, 4698.0444, 17213.738),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "SOUTHERN APPROACH",
                    "Southern Approach",
                    grid=_grid,
                    position_cm=(948.21277, 25170.994, 12086.199),
                    radius_cm=3000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "ESELSWEG JUNCTION",
                    "Eselsweg Junction",
                    grid=_grid,
                    position_cm=(26549.63, -41028.504, 7713.7764),
                    radius_cm=3000.0,
                ),
            ],
            [
                _obj_data(
                    "EASTERN SLOPE",
                    "Eastern Slope",
                    grid=_grid,
                    position_cm=(29662.375, -3406.8445, 8725.453),
                    radius_cm=3000.0,
                ),
            ],
            [
                _obj_data(
                    "TRAIN WRECK",
                    "Trainwreck",
                    grid=_grid,
                    position_cm=(32129.537, 43600.098, 994.9547),
                    radius_cm=3000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "ROER RIVER CROSSING",
                    "Roer River Crossing",
                    grid=_grid,
                    position_cm=(64685.836, -33321.977, -2164.823),
                    radius_cm=3000.0,
                ),
            ],
            [
                _obj_data(
                    "ZERKALL",
                    "Zerkall",
                    grid=_grid,
                    position_cm=(78823.555, -9569.677, -2095.891),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "PAPER MILL",
                    "Paper Mill",
                    grid=_grid,
                    position_cm=(69319.79, 39032.61, -2095.891),
                    radius_cm=3000.0,
                ),
            ],
        ),
    ),
)
LAYOUT_HILL400_OFFENSIVE_ALLIES = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_HILL400_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.ALLIES,
)
LAYOUT_HILL400_OFFENSIVE_AXIS = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_HILL400_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.AXIS,
)
LAYOUT_HILL400_CONQUEST = HLLLayout.convert_warfare_layout_to_conquest(
    LAYOUT_HILL400_WARFARE,
    game_mode=HLLGameMode.CONQUEST,
)
_grid = Grid.small(HLLMap.HILL_400.orientation)
LAYOUT_HILL400_SKIRMISH = HLLLayout.create_skirmish_layout(
    map_=HLLMap.HILL_400,
    game_mode=HLLGameMode.SKIRMISH,
    grid=_grid,
    obj_data=_obj_data(
        "HILL 400",
        "Hill 400",
        grid=_grid,
        position_cm=(0.0, 1015.0, -519.0),
        radius_cm=8000.0,
    ),
)

_grid = Grid.large(HLLMap.HURTGEN_FOREST.orientation, cell_size_cm=(39680, 39680))
LAYOUT_HURTGENFOREST_WARFARE = HLLLayout.create_warfare_layout(
    map_=HLLMap.HURTGEN_FOREST,
    game_mode=HLLGameMode.WARFARE,
    grid=_grid,
    sector_matrix=(
        (
            [
                _obj_data(
                    "MAUSBACH APPROACH",
                    "The Masbauch Approach",
                    grid=_grid,
                    position_cm=(-74423.0, -46733.0, 4336.0),
                    radius_cm=4625.0,
                ),
            ],
            [
                _obj_data(
                    "RESERVE STATION",
                    "Reserve Station",
                    grid=_grid,
                    position_cm=(-78776.0, 2238.0, 3895.0),
                    radius_cm=4500.0,
                ),
            ],
            [
                _obj_data(
                    "LUMBER YARD",
                    "Lumber Yard",
                    grid=_grid,
                    position_cm=(-77356.0, 36029.0, 4122.0),
                    radius_cm=4000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "WEHEBACH OVERLOOK",
                    "Wehebach Overlook",
                    grid=_grid,
                    position_cm=(-38278.0, -34416.0, 6683.0),
                    radius_cm=5031.25,
                ),
            ],
            [
                _obj_data(
                    "KALL TRAIL",
                    "Kall Trail",
                    grid=_grid,
                    position_cm=(-35755.0, 2459.0, 4007.0),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "THE RUIN",
                    "The Ruin",
                    grid=_grid,
                    position_cm=(-42793.0, 26141.0, 3879.0),
                    radius_cm=4400.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "NORTH PASS",
                    "North Pass",
                    grid=_grid,
                    position_cm=(6540.0, -49329.0, 215.0),
                    radius_cm=4347.4674749999995,
                ),
            ],
            [
                _obj_data(
                    "THE SCAR",
                    "The Scar",
                    grid=_grid,
                    position_cm=(-6935.0, 3328.0, 1327.0),
                    radius_cm=3015.2502,
                ),
            ],
            [
                _obj_data(
                    "THE SIEGFRIED LINE",
                    "The Siegfried Line",
                    grid=_grid,
                    position_cm=(-3711.0, 42305.0, 2603.0),
                    radius_cm=4500.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "HILL 15",
                    "Hill 15",
                    grid=_grid,
                    position_cm=(45628.0, -34330.0, 4504.0),
                    radius_cm=-4500.0,
                ),
            ],
            [
                _obj_data(
                    "JACOB'S BARN",
                    "Jacob's Barn",
                    grid=_grid,
                    position_cm=(37658.0, 8531.0, 6550.0),
                    radius_cm=3500.0,
                ),
            ],
            [
                _obj_data(
                    "SALIENT 42",
                    "Salient 42",
                    grid=_grid,
                    position_cm=(40632.0, 50244.0, 6895.0),
                    radius_cm=3250.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "GROSSHAU APPROACH",
                    "Grosshau Approach",
                    grid=_grid,
                    position_cm=(73663.0, -38895.0, 5297.0),
                    radius_cm=3750.0,
                ),
            ],
            [
                _obj_data(
                    "HURTGEN APPROACH",
                    "Hürtgen Approach",
                    grid=_grid,
                    position_cm=(67776.0, 6558.0, 6600.0),
                    radius_cm=3500.0,
                ),
            ],
            [
                _obj_data(
                    "LOGGING CAMP",
                    "Logging Camp",
                    grid=_grid,
                    position_cm=(64477.0, 51502.0, 6495.0),
                    radius_cm=3750.0,
                ),
            ],
        ),
    ),
)
LAYOUT_HURTGENFOREST_OFFENSIVE_ALLIES = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_HURTGENFOREST_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.ALLIES,
)
LAYOUT_HURTGENFOREST_OFFENSIVE_AXIS = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_HURTGENFOREST_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.AXIS,
)

_grid = Grid.large(HLLMap.JUNO_BEACH.orientation)
LAYOUT_JUNOBEACH_WARFARE = HLLLayout.create_warfare_layout(
    map_=HLLMap.JUNO_BEACH,
    game_mode=HLLGameMode.WARFARE,
    grid=_grid,
    sector_matrix=(
        (
            [
                _obj_data(
                    "REGINA LANDING",
                    "Regina Landing",
                    grid=_grid,
                    position_cm=(-39610.0, -68715.0, -4463.0),
                    radius_cm=8000.0,
                ),
            ],
            [
                _obj_data(
                    "BUNKER R612",
                    "Bunker R612",
                    grid=_grid,
                    position_cm=(-10.0, -68715.0, -4388.0),
                    radius_cm=8000.0,
                ),
            ],
            [
                _obj_data(
                    "WN29",
                    "WN29",
                    grid=_grid,
                    position_cm=(39765.0, -69319.0, -4388.0),
                    radius_cm=7000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "LA PLATINE",
                    "La Platine",
                    grid=_grid,
                    position_cm=(-39610.0, -40340.0, -4388.0),
                    radius_cm=8000.0,
                ),
            ],
            [
                _obj_data(
                    "LA MARINA",
                    "La Marina",
                    grid=_grid,
                    position_cm=(-10.0, -40340.0, -4388.0),
                    radius_cm=8000.0,
                ),
            ],
            [
                _obj_data(
                    "HÉROULT HOUSE",
                    "Héroult House",
                    grid=_grid,
                    position_cm=(50583.223, -44190.965, -4388.0),
                    radius_cm=8000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "GRAYE-SUR-MER",
                    "Graye-sur-Mer",
                    grid=_grid,
                    position_cm=(-39610.0, 4660.0, -4388.0),
                    radius_cm=8000.0,
                ),
            ],
            [
                _obj_data(
                    "LA SEULLES RIVER",
                    "La Seulles River",
                    grid=_grid,
                    position_cm=(-10.0, 4660.0, -4388.0),
                    radius_cm=8000.0,
                ),
            ],
            [
                _obj_data(
                    "MARKET SQUARE",
                    "Market Square",
                    grid=_grid,
                    position_cm=(39765.0, 4660.0, -4388.0),
                    radius_cm=8000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "WEAPONS FACTORY",
                    "Weapons Factory",
                    grid=_grid,
                    position_cm=(-39610.0, 41685.0, -3988.0),
                    radius_cm=8000.0,
                ),
            ],
            [
                _obj_data(
                    "LE SENTIER SUELLES",
                    "Le Sentier Seulles",
                    grid=_grid,
                    position_cm=(-10.0, 41685.0, -4388.0),
                    radius_cm=8000.0,
                ),
            ],
            [
                _obj_data(
                    "ROAD TO BÉNY-SUR-MER",
                    "Road to Bény-sur-Mer",
                    grid=_grid,
                    position_cm=(39765.0, 41685.0, -3913.0),
                    radius_cm=8000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "GRAYE-SUR-MER OUTSKIRTS",
                    "Graye-sur-Mer Outskirts",
                    grid=_grid,
                    position_cm=(-39670.0, 69078.0, -4708.0),
                    radius_cm=5500.0,
                ),
            ],
            [
                _obj_data(
                    "RADAR STATION",
                    "Radar Station",
                    grid=_grid,
                    position_cm=(-2611.0, 67760.0, -4388.0),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "CHEM DE LA LAMPE",
                    "Chem de la Lampe",
                    grid=_grid,
                    position_cm=(39765.0, 70210.0, -3938.0),
                    radius_cm=8000.0,
                ),
            ],
        ),
    ),
)
LAYOUT_JUNOBEACH_OFFENSIVE_ALLIES = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_JUNOBEACH_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.ALLIES,
)
LAYOUT_JUNOBEACH_OFFENSIVE_AXIS = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_JUNOBEACH_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.AXIS,
)
LAYOUT_JUNOBEACH_CONQUEST = HLLLayout.convert_warfare_layout_to_conquest(
    LAYOUT_JUNOBEACH_WARFARE,
    game_mode=HLLGameMode.CONQUEST,
)
_grid = Grid.small(HLLMap.JUNO_BEACH.orientation)
LAYOUT_JUNOBEACH_SKIRMISH = HLLLayout.create_skirmish_layout(
    map_=HLLMap.JUNO_BEACH,
    game_mode=HLLGameMode.SKIRMISH,
    grid=_grid,
    obj_data=_obj_data(
        "LA SEULLES RIVER",
        "La Seulles River",
        grid=_grid,
        position_cm=(-2850.0, -50.0, 250.0),
        radius_cm=5000.0,
    ),
)

_grid = Grid.large(HLLMap.KHARKOV.orientation, cell_size_cm=(39680, 39680))
LAYOUT_KHARKOV_WARFARE = HLLLayout.create_warfare_layout(
    map_=HLLMap.KHARKOV,
    game_mode=HLLGameMode.WARFARE,
    grid=_grid,
    sector_matrix=(
        (
            [
                _obj_data(
                    "MARSH TOWN",
                    "Marsh Town",
                    grid=_grid,
                    position_cm=(-36517.52, -70661.75, -2300.2422),
                    radius_cm=3750.0,
                ),
            ],
            [
                _obj_data(
                    "SOVIET VANTAGE POINT",
                    "Soviet Vantage Point",
                    grid=_grid,
                    position_cm=(8032.91, -70714.63, 402.14062),
                    radius_cm=3750.0,
                ),
            ],
            [
                _obj_data(
                    "GERMAN FUEL DUMP",
                    "German Fuel Dump",
                    grid=_grid,
                    position_cm=(41168.312, -70231.15, 3192.4492),
                    radius_cm=3750.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "BITTER SPRING",
                    "Bitter Spring",
                    grid=_grid,
                    position_cm=(-37433.285, -38891.406, -2293.7441),
                    radius_cm=8000.0,
                ),
            ],
            [
                _obj_data(
                    "LUMBER WORKS",
                    "Lumber Works",
                    grid=_grid,
                    position_cm=(7916.1367, -39814.156, 279.73047),
                    radius_cm=3750.0,
                ),
            ],
            [
                _obj_data(
                    "WINDMILL HILLSIDE",
                    "Windmill Hillside",
                    grid=_grid,
                    position_cm=(46877.23, -41370.87, 2556.1875),
                    radius_cm=3750.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "WATER MILL",
                    "Water Mill",
                    grid=_grid,
                    position_cm=(-36761.05, -3563.8867, -2120.2441),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "ST MARY",
                    "St Mary",
                    grid=_grid,
                    position_cm=(6074.9873, -633.23, 911.6289),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "DISTILLERY",
                    "Distillery",
                    grid=_grid,
                    position_cm=(44449.215, -4542.487, 2724.1992),
                    radius_cm=3750.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "RIVER CROSSING",
                    "River Crossing",
                    grid=_grid,
                    position_cm=(-27116.355, 40003.023, -890.95703),
                    radius_cm=3750.0,
                ),
            ],
            [
                _obj_data(
                    "BELGOROD OUTSKIRTS",
                    "Belgorod Outskirts",
                    grid=_grid,
                    position_cm=(8105.9688, 38673.008, 221.38281),
                    radius_cm=9000.0,
                ),
            ],
            [
                _obj_data(
                    "LUMBERYARD",
                    "Lumberyard",
                    grid=_grid,
                    position_cm=(46774.79, 37490.91, 2052.8438),
                    radius_cm=3750.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "WEHRMACHT OUTLOOK",
                    "Wehrmacht Overlook",
                    grid=_grid,
                    position_cm=(-37313.91, 72972.37, -661.0508),
                    radius_cm=3750.0,
                ),
            ],
            [
                _obj_data(
                    "HAY STORAGE",
                    "Hay Storage",
                    grid=_grid,
                    position_cm=(4240.6523, 71736.38, -1926.957),
                    radius_cm=3750.0,
                ),
            ],
            [
                _obj_data(
                    "OVERPASS",
                    "Overpass",
                    grid=_grid,
                    position_cm=(41180.39, 70416.95, -41.4375),
                    radius_cm=3750.0,
                ),
            ],
        ),
    ),
)
LAYOUT_KHARKOV_OFFENSIVE_ALLIES = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_KHARKOV_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.ALLIES,
)
LAYOUT_KHARKOV_OFFENSIVE_AXIS = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_KHARKOV_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.AXIS,
)
LAYOUT_KHARKOV_CONQUEST = HLLLayout.convert_warfare_layout_to_conquest(
    LAYOUT_KHARKOV_WARFARE,
    game_mode=HLLGameMode.CONQUEST,
)

_grid = Grid.large(HLLMap.KURSK.orientation, cell_size_cm=(39680, 39680))
LAYOUT_KURSK_WARFARE = HLLLayout.create_warfare_layout(
    map_=HLLMap.KURSK,
    game_mode=HLLGameMode.WARFARE,
    grid=_grid,
    sector_matrix=(
        (
            [
                _obj_data(
                    "ARTILLERY POSITION",
                    "Artillery Position",
                    grid=_grid,
                    position_cm=(-35117.0, -68921.0, 9323.0),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "GRUSHKI",
                    "Grushki",
                    grid=_grid,
                    position_cm=(7070.0, -68141.0, 7093.0),
                    radius_cm=4960.5308,
                ),
            ],
            [
                _obj_data(
                    "GRUSHKI FLANK",
                    "Grushki Flank",
                    grid=_grid,
                    position_cm=(47151.0, -67169.0, 5786.0),
                    radius_cm=4500.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "PANZER'S END",
                    "Panzer's End",
                    grid=_grid,
                    position_cm=(-35117.0, -31958.0, 8935.0),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "DEFENCE IN DEPTH",
                    "Defence In Depth",
                    grid=_grid,
                    position_cm=(1604.0, -34906.0, 7647.0),
                    radius_cm=7022.2216,
                ),
            ],
            [
                _obj_data(
                    "LISTENING POST",
                    "Listening Post",
                    grid=_grid,
                    position_cm=(40413.0, -36000.0, 5889.0),
                    radius_cm=7673.426,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "THE WINDMILLS",
                    "The Windmills",
                    grid=_grid,
                    position_cm=(-26712.39, -4842.251, 9948.998),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "YAMKI",
                    "Yamki",
                    grid=_grid,
                    position_cm=(9609.0, 3974.0, 8754.0),
                    radius_cm=6973.061,
                ),
            ],
            [
                _obj_data(
                    "OLEG'S HOUSE",
                    "Oleg's House",
                    grid=_grid,
                    position_cm=(39754.0, 7774.0, 6623.0),
                    radius_cm=4500.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "RUDNO",
                    "Rudno",
                    grid=_grid,
                    position_cm=(-27089.0, 40069.0, 9949.0),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "DESTROYED BATTERY",
                    "Destroyed Battery",
                    grid=_grid,
                    position_cm=(-990.0, 39981.0, 10190.0),
                    radius_cm=4500.0,
                ),
            ],
            [
                _obj_data(
                    "THE MUDDY CHURN",
                    "The Muddy Churn",
                    grid=_grid,
                    position_cm=(41089.0, 42772.0, 7983.0),
                    radius_cm=4500.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "ROAD TO KURSK",
                    "Road To Kursk",
                    grid=_grid,
                    position_cm=(-31287.0, 68120.0, 9949.0),
                    radius_cm=4500.0,
                ),
            ],
            [
                _obj_data(
                    "AMMO DUMP",
                    "Ammo Dump",
                    grid=_grid,
                    position_cm=(-1729.0, 66294.0, 9632.0),
                    radius_cm=5446.865,
                ),
            ],
            [
                _obj_data(
                    "EASTERN POSITION",
                    "Eastern Position",
                    grid=_grid,
                    position_cm=(36100.0, 65758.0, 8227.0),
                    radius_cm=6000.0,
                ),
            ],
        ),
    ),
)
LAYOUT_KURSK_OFFENSIVE_ALLIES = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_KURSK_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.ALLIES,
)
LAYOUT_KURSK_OFFENSIVE_AXIS = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_KURSK_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.AXIS,
)

_grid = Grid.large(HLLMap.LAKE_BALATON.orientation)
LAYOUT_LAKEBALATON_WARFARE = HLLLayout.create_warfare_layout(
    map_=HLLMap.LAKE_BALATON,
    game_mode=HLLGameMode.WARFARE,
    grid=_grid,
    sector_matrix=(
        (
            [
                _obj_data(
                    "COMMAND POST",
                    "Command Post",
                    grid=_grid,
                    position_cm=(-40500.0, -69500.0, -20500.0),
                    radius_cm=7000.0,
                ),
            ],
            [
                _obj_data(
                    "BALATONAKARATTYA",
                    "Balatonakarattya",
                    grid=_grid,
                    position_cm=(1000.0, -70000.0, -14000.0),
                    radius_cm=8000.0,
                ),
            ],
            [
                _obj_data(
                    "STAGING GROUND",
                    "Staging Ground",
                    grid=_grid,
                    position_cm=(42500.0, -70500.0, -14000.0),
                    radius_cm=6000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "LAKESIDE HOMESTEAD",
                    "Lakeside Homestead",
                    grid=_grid,
                    position_cm=(-32520.0, -41000.0, -20500.0),
                    radius_cm=8000.0,
                ),
            ],
            [
                _obj_data(
                    "EMBEDDED TANKS",
                    "Embedded Tanks",
                    grid=_grid,
                    position_cm=(500.0, -41000.0, -14000.0),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "SARVIZ CANAL CROSSING",
                    "Sarviz Canal Crossing",
                    grid=_grid,
                    position_cm=(43500.0, -41500.0, -14000.0),
                    radius_cm=8000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "LAKE BALATON",
                    "Lake Balaton",
                    grid=_grid,
                    position_cm=(-32250.0, -2000.0, -20500.0),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "THE INGRESS",
                    "The Ingress",
                    grid=_grid,
                    position_cm=(0.0, -2000.0, -16000.0),
                    radius_cm=8000.0,
                ),
            ],
            [
                _obj_data(
                    "ANTI TANK ZONE",
                    "Anti-Tank Zone",
                    grid=_grid,
                    position_cm=(42000.0, -2000.0, -15500.0),
                    radius_cm=7000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "GUMIRADLI STRAND",
                    "Gumiradli Strand",
                    grid=_grid,
                    position_cm=(-27450.0, 34000.0, -20000.0),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "FORTIFIED TREE LINE",
                    "Fortified Tree Line",
                    grid=_grid,
                    position_cm=(2000.0, 35000.0, -16500.0),
                    radius_cm=7000.0,
                ),
            ],
            [
                _obj_data(
                    "ARANY TANYA",
                    "Arany Tanya",
                    grid=_grid,
                    position_cm=(40000.0, 37000.0, -16500.0),
                    radius_cm=6000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "BALATON DOCKS",
                    "Balaton Docks",
                    grid=_grid,
                    position_cm=(-37650.0, 68500.0, -20500.0),
                    radius_cm=7000.0,
                ),
            ],
            [
                _obj_data(
                    "BALATONALIGA",
                    "Balatonaliga",
                    grid=_grid,
                    position_cm=(-1500.0, 71000.0, -16500.0),
                    radius_cm=7000.0,
                ),
            ],
            [
                _obj_data(
                    "3RD UKRAINIAN FRONT HEADQUARTERS",
                    "3rd Ukrainian Front Headquarters",
                    grid=_grid,
                    position_cm=(42000.0, 69500.0, -16000.0),
                    radius_cm=8000.0,
                ),
            ],
        ),
    ),
)
LAYOUT_LAKEBALATON_OFFENSIVE_ALLIES = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_LAKEBALATON_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.ALLIES,
)
LAYOUT_LAKEBALATON_OFFENSIVE_AXIS = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_LAKEBALATON_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.AXIS,
)
LAYOUT_LAKEBALATON_CONQUEST = HLLLayout.convert_warfare_layout_to_conquest(
    LAYOUT_LAKEBALATON_WARFARE,
    game_mode=HLLGameMode.CONQUEST,
)
_grid = Grid.small(HLLMap.LAKE_BALATON.orientation)
LAYOUT_LAKEBALATON_SKIRMISH = HLLLayout.create_skirmish_layout(
    map_=HLLMap.LAKE_BALATON,
    game_mode=HLLGameMode.SKIRMISH,
    grid=_grid,
    obj_data=_obj_data(
        "THE INGRESS",
        "The Ingress",
        grid=_grid,
        position_cm=(-350.0, -500.0, 600.0),
        radius_cm=5000.0,
    ),
)

_grid = Grid.large(HLLMap.MORTAIN.orientation)
LAYOUT_MORTAIN_WARFARE = HLLLayout.create_warfare_layout(
    map_=HLLMap.MORTAIN,
    game_mode=HLLGameMode.WARFARE,
    grid=_grid,
    sector_matrix=(
        (
            [
                _obj_data(
                    "HOTEL DE LA POSTE",
                    "Hotel De La Poste",
                    grid=_grid,
                    position_cm=(-71664.03, -47217.445, -480.30115),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "FORWARD BATTERY",
                    "Forward Battery",
                    grid=_grid,
                    position_cm=(-67949.4, 6438.873, -978.4287),
                    radius_cm=6500.0,
                ),
            ],
            [
                _obj_data(
                    "SOUTHERN APPROACH",
                    "Southern Approach",
                    grid=_grid,
                    position_cm=(-70344.09, 46402.33, -5391.659),
                    radius_cm=7500.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "MORTAIN OUTSKIRTS",
                    "Mortain Outskirts",
                    grid=_grid,
                    position_cm=(-49136.977, -39819.566, 1842.5009),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "FORWARD MEDICAL AID STATION",
                    "Forward Medical Aid Station",
                    grid=_grid,
                    position_cm=(-35275.574, -2194.1567, 2411.5898),
                    radius_cm=7000.0,
                ),
            ],
            [
                _obj_data(
                    "MORTAIN APPROACH",
                    "Mortain Approach",
                    grid=_grid,
                    position_cm=(-42775.5, 33050.027, -1580.7439),
                    radius_cm=7000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "HILL 314",
                    "Hill 314",
                    grid=_grid,
                    position_cm=(-2425.1055, -38259.5, 5891.1714),
                    radius_cm=7000.0,
                ),
            ],
            [
                _obj_data(
                    "LA PETITE CHAPELLE SAINT-MICHEL",
                    "La Petite Chapelle Saint-Michel",
                    grid=_grid,
                    position_cm=(1725.2772, 5918.17, 5670.377),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "U.S. SOUTHERN ROADBLOCK",
                    "U.S. Southern Roadblock",
                    grid=_grid,
                    position_cm=(-11254.05, 49076.438, -3064.87),
                    radius_cm=7000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "DESTROYED GERMAN CONVOY",
                    "Destroyed German Convoy",
                    grid=_grid,
                    position_cm=(35469.836, -42255.99, 6050.5566),
                    radius_cm=8000.0,
                ),
            ],
            [
                _obj_data(
                    "GERMAN RECON CAMP",
                    "German Recon Camp",
                    grid=_grid,
                    position_cm=(40439.145, -2510.7285, 4398.437),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "LES AUBRILS FARM",
                    "Les Aubrils Farm",
                    grid=_grid,
                    position_cm=(48018.547, 26619.574, 1071.811),
                    radius_cm=6000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "ABANDONED GERMAN CHECKPOINT",
                    "Abandoned German Checkpoint",
                    grid=_grid,
                    position_cm=(68651.26, -40271.47, 6068.428),
                    radius_cm=6500.0,
                ),
            ],
            [
                _obj_data(
                    "GERMAN DEFENSIVE CAMP",
                    "German Defensive Camp",
                    grid=_grid,
                    position_cm=(68294.46, 1986.8845, 3941.4448),
                    radius_cm=7000.0,
                ),
            ],
            [
                _obj_data(
                    "LE FERME DU DESCHAMPS",
                    "Le Ferme Du Deschamps",
                    grid=_grid,
                    position_cm=(71327.67, 36841.695, 1896.9764),
                    radius_cm=7000.0,
                ),
            ],
        ),
    ),
)
LAYOUT_MORTAIN_OFFENSIVE_ALLIES = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_MORTAIN_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.ALLIES,
)
LAYOUT_MORTAIN_OFFENSIVE_AXIS = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_MORTAIN_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.AXIS,
)
_grid = Grid.small(HLLMap.MORTAIN.orientation, offset_cm=(100.0, 0.0))
LAYOUT_MORTAIN_SKIRMISH = HLLLayout.create_skirmish_layout(
    map_=HLLMap.MORTAIN,
    game_mode=HLLGameMode.SKIRMISH,
    grid=_grid,
    obj_data=_obj_data(
        "LA PETITE CHAPELLE SAINT-MICHEL",
        "La Petite Chapelle Saint-Michel",
        grid=_grid,
        position_cm=(1000.0, 5500.0, -1000.0),
        radius_cm=6000.0,
    ),
)

_grid = Grid.large(HLLMap.OMAHA_BEACH.orientation, cell_size_cm=(39680, 39680))
LAYOUT_OMAHABEACH_WARFARE = HLLLayout.create_warfare_layout(
    map_=HLLMap.OMAHA_BEACH,
    game_mode=HLLGameMode.WARFARE,
    grid=_grid,
    sector_matrix=(
        (
            [
                _obj_data(
                    "BEAUMONT ROAD",
                    "Beaumont Road",
                    grid=_grid,
                    position_cm=(-66508.0, -34528.0, 1461.6543),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "CROSSROADS",
                    "Crossroads",
                    grid=_grid,
                    position_cm=(-63975.723, 2684.23, 1607.7931),
                    radius_cm=3713.8135,
                ),
            ],
            [
                _obj_data(
                    "LES ISLES",
                    "Les Isles",
                    grid=_grid,
                    position_cm=(-65785.0, 33673.0, 1949.5156),
                    radius_cm=5000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "REAR BATTERY",
                    "Rear Battery",
                    grid=_grid,
                    position_cm=(-40364.508, -47019.88, 1471.3027),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "CHURCH ROAD",
                    "Church Road",
                    grid=_grid,
                    position_cm=(-36692.0, -9308.0, 1471.3047),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "THE ORCHARDS",
                    "The Orchards",
                    grid=_grid,
                    position_cm=(-44319.355, 27163.912, 1705.2588),
                    radius_cm=4000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "WEST VIERVILLE",
                    "West Vierville",
                    grid=_grid,
                    position_cm=(4665.0, -40540.0, 1262.0),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "VIERVILLE SUR MER",
                    "Vierville Sur Mer",
                    grid=_grid,
                    position_cm=(-2661.8896, -2895.0942, 889.7754),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "ARTILLERY BATTERY",
                    "Artillery Battery",
                    grid=_grid,
                    position_cm=(2342.277, 31510.633, 1730.7812),
                    radius_cm=5000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "WN73",
                    "WN73",
                    grid=_grid,
                    position_cm=(54259.0, -44498.0, 164.8125),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "WN71",
                    "WN71",
                    grid=_grid,
                    position_cm=(55132.387, -5791.973, 1015.4961),
                    radius_cm=3750.0,
                ),
            ],
            [
                _obj_data(
                    "WN70",
                    "WN70",
                    grid=_grid,
                    position_cm=(46516.0, 30340.0, 1368.2734),
                    radius_cm=5000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "DOG GREEN",
                    "Dog Green",
                    grid=_grid,
                    position_cm=(67602.0, -31262.0, -3134.6387),
                    radius_cm=6250.0,
                ),
            ],
            [
                _obj_data(
                    "THE DRAW",
                    "The Draw",
                    grid=_grid,
                    position_cm=(71322.0, -7432.0, -2748.504),
                    radius_cm=3750.0,
                ),
            ],
            [
                _obj_data(
                    "DOG WHITE",
                    "Dog White",
                    grid=_grid,
                    position_cm=(71817.0, 30284.0, -3019.504),
                    radius_cm=5000.0,
                ),
            ],
        ),
    ),
)
LAYOUT_OMAHABEACH_OFFENSIVE_ALLIES = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_OMAHABEACH_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.ALLIES,
)
LAYOUT_OMAHABEACH_OFFENSIVE_AXIS = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_OMAHABEACH_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.AXIS,
)
LAYOUT_OMAHABEACH_CONQUEST = HLLLayout.convert_warfare_layout_to_conquest(
    LAYOUT_OMAHABEACH_WARFARE,
    game_mode=HLLGameMode.CONQUEST,
)

_grid = Grid.large(HLLMap.PURPLE_HEART_LANE.orientation, cell_size_cm=(39680, 39680))
LAYOUT_PURPLEHEARTLANE_WARFARE = HLLLayout.create_warfare_layout(
    map_=HLLMap.PURPLE_HEART_LANE,
    game_mode=HLLGameMode.WARFARE,
    grid=_grid,
    sector_matrix=(
        (
            [
                _obj_data(
                    "BLOODY BEND",
                    "Bloody Bend",
                    grid=_grid,
                    position_cm=(-53699.133, -68803.984, 6831.375),
                    radius_cm=2750.0,
                ),
            ],
            [
                _obj_data(
                    "DEAD MAN'S CORNER",
                    "Dead Man's Corner",
                    grid=_grid,
                    position_cm=(740.8672, -65433.984, 6831.375),
                    radius_cm=4000.0,
                ),
            ],
            [
                _obj_data(
                    "FORWARD BATTERY",
                    "Forward Battery",
                    grid=_grid,
                    position_cm=(33330.867, -66643.984, 6831.375),
                    radius_cm=4000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "JOURDAN CANAL",
                    "Jourdan Canal",
                    grid=_grid,
                    position_cm=(-41489.133, -38108.99, 6831.375),
                    radius_cm=2750.0,
                ),
            ],
            [
                _obj_data(
                    "DOUVE BRIDGE",
                    "Douve Bridge",
                    grid=_grid,
                    position_cm=(-1434.0474, -26826.268, 7010.586),
                    radius_cm=4250.0,
                ),
            ],
            [
                _obj_data(
                    "DOUVE RIVER BATTERY",
                    "Douve River Battery",
                    grid=_grid,
                    position_cm=(33572.38, -36601.72, 6840.3447),
                    radius_cm=3500.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "GROULT PILLBOX",
                    "Groult Pillbox",
                    grid=_grid,
                    position_cm=(-37607.4, -5672.991, 6730.6123),
                    radius_cm=5500.0,
                ),
            ],
            [
                _obj_data(
                    "CARENTAN CAUSEWAY",
                    "Carentan Causeway",
                    grid=_grid,
                    position_cm=(787.74744, 1346.289, 6969.521),
                    radius_cm=3500.0,
                ),
            ],
            [
                _obj_data(
                    "FLAK POSITION",
                    "Flak Position",
                    grid=_grid,
                    position_cm=(45592.906, -4116.6772, 6732.951),
                    radius_cm=-4750.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "MADELEINE FARM",
                    "Madeleine Farm",
                    grid=_grid,
                    position_cm=(-33264.676, 30204.594, 7391.552),
                    radius_cm=3250.0,
                ),
            ],
            [
                _obj_data(
                    "MADELEINE BRIDGE",
                    "Madeleine Bridge",
                    grid=_grid,
                    position_cm=(1928.2188, 39878.098, 6973.26),
                    radius_cm=3000.0,
                ),
            ],
            [
                _obj_data(
                    "AID STATION",
                    "Aid Station",
                    grid=_grid,
                    position_cm=(47043.207, 32172.8, 6753.122),
                    radius_cm=3250.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "INGOUF CROSSROADS",
                    "Ingouf Crossroads",
                    grid=_grid,
                    position_cm=(-36344.676, 66489.59, 7391.552),
                    radius_cm=3250.0,
                ),
            ],
            [
                _obj_data(
                    "ROAD TO CARENTAN",
                    "Road To Carentan",
                    grid=_grid,
                    position_cm=(2953.2188, 63908.098, 6973.26),
                    radius_cm=3000.0,
                ),
            ],
            [
                _obj_data(
                    "CABBAGE PATCH",
                    "Cabbage Patch",
                    grid=_grid,
                    position_cm=(46253.22, 62363.098, 6973.26),
                    radius_cm=2500.0,
                ),
            ],
        ),
    ),
)
LAYOUT_PURPLEHEARTLANE_OFFENSIVE_ALLIES = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_PURPLEHEARTLANE_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.ALLIES,
)
LAYOUT_PURPLEHEARTLANE_OFFENSIVE_AXIS = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_PURPLEHEARTLANE_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.AXIS,
)
_grid = Grid.small(HLLMap.PURPLE_HEART_LANE.orientation)
LAYOUT_PURPLEHEARTLANE_SKIRMISH = HLLLayout.create_skirmish_layout(
    map_=HLLMap.PURPLE_HEART_LANE,
    game_mode=HLLGameMode.SKIRMISH,
    grid=_grid,
    obj_data=_obj_data(
        "CARENTAN CAUSEWAY",
        "Carentan Causeway",
        grid=_grid,
        position_cm=(-960.0, 285.0, 46.0),
        radius_cm=8000.0,
    ),
)

_grid = Grid.large(HLLMap.REMAGEN.orientation, cell_size_cm=(39680, 39680))
LAYOUT_REMAGEN_WARFARE = HLLLayout.create_warfare_layout(
    map_=HLLMap.REMAGEN,
    game_mode=HLLGameMode.WARFARE,
    grid=_grid,
    sector_matrix=(
        (
            [
                _obj_data(
                    "ALTE LIEBE BARSCH",
                    "Alte Liebe Barsch",
                    grid=_grid,
                    position_cm=(-41114.0, -69583.0, 6515.0),
                    radius_cm=4000.0,
                ),
            ],
            [
                _obj_data(
                    "BEWALDET KREUZUNG",
                    "Bewaldet Kreuzung",
                    grid=_grid,
                    position_cm=(-891.0, -69550.0, 12708.0),
                    radius_cm=4000.0,
                ),
            ],
            [
                _obj_data(
                    "DAN RADART 512",
                    "Dan Radart 512",
                    grid=_grid,
                    position_cm=(41625.0, -69063.0, 16150.0),
                    radius_cm=4000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "ERPEL",
                    "Erpel",
                    grid=_grid,
                    position_cm=(-39275.0, -40853.0, 1774.0),
                    radius_cm=4000.0,
                ),
            ],
            [
                _obj_data(
                    "ERPELER LEY",
                    "Erpeler Ley",
                    grid=_grid,
                    position_cm=(9697.0, -42679.0, 13960.0),
                    radius_cm=4000.0,
                ),
            ],
            [
                _obj_data(
                    "KASBACH OUTLOOK",
                    "Kasbach Outlook",
                    grid=_grid,
                    position_cm=(38436.418, -41098.23, 9033.0),
                    radius_cm=4000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "ST. SEVERIN CHAPEL",
                    "St Severin Chapel",
                    grid=_grid,
                    position_cm=(-39275.0, -12967.0, 766.0),
                    radius_cm=4000.0,
                ),
            ],
            [
                _obj_data(
                    "LUDENDORFF BRIDGE",
                    "Ludendorff Bridge",
                    grid=_grid,
                    position_cm=(3032.2412, 7.0210953, 1261.005),
                    radius_cm=8000.0,
                ),
            ],
            [
                _obj_data(
                    "BAUERNHOF AM RHEIN",
                    "Bauernhof Am Rhein",
                    grid=_grid,
                    position_cm=(38817.02, 15613.944, 104.0),
                    radius_cm=4000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "REMAGEN",
                    "Remagen",
                    grid=_grid,
                    position_cm=(-35925.75, 39434.0, -27.363525),
                    radius_cm=4000.0,
                ),
            ],
            [
                _obj_data(
                    "MÖBELFABRIK",
                    "Möbelfabrik",
                    grid=_grid,
                    position_cm=(-1000.0, 40824.0, -35.674072),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "SCHLIEFFEN AUSWEG",
                    "Schlieffen Ausweg",
                    grid=_grid,
                    position_cm=(39053.0, 38264.0, 104.0),
                    radius_cm=4000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "WALDBURG",
                    "Waldburg",
                    grid=_grid,
                    position_cm=(-40954.977, 80279.71, -125.40869),
                    radius_cm=4000.0,
                ),
            ],
            [
                _obj_data(
                    "MÜHLENWEG",
                    "Mühlenweg",
                    grid=_grid,
                    position_cm=(3742.6152, 72094.91, -121.5036),
                    radius_cm=4000.0,
                ),
            ],
            [
                _obj_data(
                    "HAGELKREUZ",
                    "Hagelkreuz",
                    grid=_grid,
                    position_cm=(37607.746, 68933.32, 104.0),
                    radius_cm=4000.0,
                ),
            ],
        ),
    ),
)
LAYOUT_REMAGEN_OFFENSIVE_ALLIES = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_REMAGEN_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.ALLIES,
)
LAYOUT_REMAGEN_OFFENSIVE_AXIS = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_REMAGEN_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.AXIS,
)
_grid = Grid.small(HLLMap.REMAGEN.orientation)
LAYOUT_REMAGEN_SKIRMISH = HLLLayout.create_skirmish_layout(
    map_=HLLMap.REMAGEN,
    game_mode=HLLGameMode.SKIRMISH,
    grid=_grid,
    obj_data=_obj_data(
        "LUDENDORFF BRIDGE",
        "LUDENDORFF BRIDGE",
        grid=_grid,
        position_cm=(3228.9722, -570.1361, -315.0),
        radius_cm=6000.0,
    ),
)

_grid = Grid.large(HLLMap.SMOLENSK.orientation)
LAYOUT_SMOLENSK_WARFARE = HLLLayout.create_warfare_layout(
    map_=HLLMap.SMOLENSK,
    game_mode=HLLGameMode.WARFARE,
    grid=_grid,
    sector_matrix=(
        (
            [
                _obj_data(
                    "PANZER LOADING STATION",
                    "Panzer Loading Station",
                    grid=_grid,
                    position_cm=(-68850.08, -40044.953, 512.03125),
                    radius_cm=7000.0,
                ),
            ],
            [
                _obj_data(
                    "TRAM DEPOT",
                    "Tram Depot",
                    grid=_grid,
                    position_cm=(-67850.08, -5084.953, 512.03125),
                    radius_cm=7000.0,
                ),
            ],
            [
                _obj_data(
                    "SMOLENSK OUTSKIRTS",
                    "Smolensk Outskirts",
                    grid=_grid,
                    position_cm=(-68850.08, 40680.047, 512.03125),
                    radius_cm=6500.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "SMOLENSK HAUPTBAHNHOF",
                    "Smolensk Hauptbahnhof",
                    grid=_grid,
                    position_cm=(-38450.08, -40044.953, 512.03125),
                    radius_cm=7000.0,
                ),
            ],
            [
                _obj_data(
                    "LUMBER YARD",
                    "Lumber Yard",
                    grid=_grid,
                    position_cm=(-36050.08, 8915.047, 512.03125),
                    radius_cm=9000.0,
                ),
            ],
            [
                _obj_data(
                    "DNIEPER WEST CROSSING",
                    "Dnieper West Crossing",
                    grid=_grid,
                    position_cm=(-40450.08, 39680.047, 512.03125),
                    radius_cm=7000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "PYATNITSKII OVERPASS",
                    "Pyatnitskii Overpass",
                    grid=_grid,
                    position_cm=(1000.0, -38544.953, 512.03125),
                    radius_cm=6500.0,
                ),
            ],
            [
                _obj_data(
                    "ZHELYABOVA SQUARE",
                    "Zhelyabova Square",
                    grid=_grid,
                    position_cm=(1000.0, 0.0, 0.0),
                    radius_cm=6500.0,
                ),
            ],
            [
                _obj_data(
                    "84TH BATTALION BRIDGE",
                    "84th Battalion Bridge",
                    grid=_grid,
                    position_cm=(1000.0, 40680.047, 512.03125),
                    radius_cm=6000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "ZADNEPROVIE DISTRICT",
                    "Zadneprovie District",
                    grid=_grid,
                    position_cm=(39264.92, -40444.953, 512.03125),
                    radius_cm=6500.0,
                ),
            ],
            [
                _obj_data(
                    "MOSKOVSKAYA STREET",
                    "Moskovskaya Street",
                    grid=_grid,
                    position_cm=(39764.92, -1084.9531, 512.03125),
                    radius_cm=6500.0,
                ),
            ],
            [
                _obj_data(
                    "SMOLENSK CITADEL",
                    "Smolensk Citadel",
                    grid=_grid,
                    position_cm=(39264.92, 40680.047, 512.03125),
                    radius_cm=7000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "RAILYARD STORAGE",
                    "Railyard Storage",
                    grid=_grid,
                    position_cm=(68709.92, -40044.953, 512.03125),
                    radius_cm=7000.0,
                ),
            ],
            [
                _obj_data(
                    "APARTMENT BLOCK",
                    "Apartment Block",
                    grid=_grid,
                    position_cm=(69209.92, -1084.9531, 512.03125),
                    radius_cm=7000.0,
                ),
            ],
            [
                _obj_data(
                    "BOMBARDED RIVERFRONT",
                    "Bombarded Riverfront",
                    grid=_grid,
                    position_cm=(69209.92, 40080.047, 512.03125),
                    radius_cm=7000.0,
                ),
            ],
        ),
    ),
)
LAYOUT_SMOLENSK_OFFENSIVE_ALLIES = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_SMOLENSK_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.ALLIES,
)
LAYOUT_SMOLENSK_OFFENSIVE_AXIS = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_SMOLENSK_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.AXIS,
)
LAYOUT_SMOLENSK_CONQUEST = HLLLayout.convert_warfare_layout_to_conquest(
    LAYOUT_SMOLENSK_WARFARE,
    game_mode=HLLGameMode.CONQUEST,
)
_grid = Grid.small(HLLMap.SMOLENSK.orientation)
LAYOUT_SMOLENSK_SKIRMISH = HLLLayout.create_skirmish_layout(
    map_=HLLMap.SMOLENSK,
    game_mode=HLLGameMode.SKIRMISH,
    grid=_grid,
    obj_data=_obj_data(
        "ZHELYABOVA SQUARE",
        "Zhelyabova Square",
        grid=_grid,
        position_cm=(1770.0, 0.0, -1735.0),
        radius_cm=8000.0,
    ),
)

_grid = Grid.large(HLLMap.STALINGRAD.orientation, cell_size_cm=(39680, 39680))
LAYOUT_STALINGRAD_WARFARE = HLLLayout.create_warfare_layout(
    map_=HLLMap.STALINGRAD,
    game_mode=HLLGameMode.WARFARE,
    grid=_grid,
    sector_matrix=(
        (
            [
                _obj_data(
                    "MAMAYEV APPROACH",
                    "Mamayev Approach",
                    grid=_grid,
                    position_cm=(-69500.0, -47966.0, 5684.0),
                    radius_cm=7000.0,
                ),
            ],
            [
                _obj_data(
                    "NAIL FACTORY",
                    "Nail Factory",
                    grid=_grid,
                    position_cm=(-71016.0, 11068.0, 7295.0),
                    radius_cm=8000.0,
                ),
            ],
            [
                _obj_data(
                    "CITY OVERLOOK",
                    "City Overlook",
                    grid=_grid,
                    position_cm=(-69346.0, 48417.0, 7445.0),
                    radius_cm=8000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "DOLGIY RAVINE",
                    "Dolgiy Ravine",
                    grid=_grid,
                    position_cm=(-39681.0, -48845.0, 4095.0),
                    radius_cm=7500.0,
                ),
            ],
            [
                _obj_data(
                    "YELLOW HOUSE",
                    "Yellow House",
                    grid=_grid,
                    position_cm=(-39693.438, -1.544678, 7515.0),
                    radius_cm=8000.0,
                ),
            ],
            [
                _obj_data(
                    "KOMSOMOL HQ",
                    "Komsomol HQ",
                    grid=_grid,
                    position_cm=(-39683.0, 39676.0, 7310.0),
                    radius_cm=8000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "RAILWAY CROSSING",
                    "Railway Crossing",
                    grid=_grid,
                    position_cm=(7.0, -39673.0, 4505.0),
                    radius_cm=8000.0,
                ),
            ],
            [
                _obj_data(
                    "CARRIAGE DEPOT",
                    "Carriage Depot",
                    grid=_grid,
                    position_cm=(-15.0, 13.0, 4961.0),
                    radius_cm=8500.0,
                ),
            ],
            [
                _obj_data(
                    "TRAIN STATION",
                    "Train Station",
                    grid=_grid,
                    position_cm=(6.0, 39678.0, 4942.0),
                    radius_cm=8000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "HOUSE OF THE WORKERS",
                    "House Of The Workers",
                    grid=_grid,
                    position_cm=(36591.0, -40602.0, 4355.0),
                    radius_cm=8000.0,
                ),
            ],
            [
                _obj_data(
                    "PAVLOV'S HOUSE",
                    "Pavlov's House",
                    grid=_grid,
                    position_cm=(48586.0, 1452.0, 4035.0),
                    radius_cm=8000.0,
                ),
            ],
            [
                _obj_data(
                    "THE BREWERY",
                    "The Brewery",
                    grid=_grid,
                    position_cm=(39674.0, 41970.0, 4077.0),
                    radius_cm=8000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "L-SHAPED HOUSE",
                    "L-Shaped House",
                    grid=_grid,
                    position_cm=(68875.0, -35043.0, 4195.0),
                    radius_cm=8000.0,
                ),
            ],
            [
                _obj_data(
                    "GRUDININ'S MILL",
                    "Grudinin's Mill",
                    grid=_grid,
                    position_cm=(70063.0, -32.0, 3965.0),
                    radius_cm=8000.0,
                ),
            ],
            [
                _obj_data(
                    "VOLGA BANKS",
                    "Volga Banks",
                    grid=_grid,
                    position_cm=(70121.0, 43351.0, 3965.0),
                    radius_cm=8000.0,
                ),
            ],
        ),
    ),
)
LAYOUT_STALINGRAD_OFFENSIVE_ALLIES = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_STALINGRAD_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.ALLIES,
)
LAYOUT_STALINGRAD_OFFENSIVE_AXIS = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_STALINGRAD_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.AXIS,
)
_grid = Grid.small(HLLMap.STALINGRAD.orientation, offset_cm=(150.0, -110.0))
LAYOUT_STALINGRAD_SKIRMISH = HLLLayout.create_skirmish_layout(
    map_=HLLMap.STALINGRAD,
    game_mode=HLLGameMode.SKIRMISH,
    grid=_grid,
    obj_data=_obj_data(
        "CARRIAGE DEPOT",
        "Carriage Depot",
        grid=_grid,
        position_cm=(0.0, 0.0, -1388.4307),
        radius_cm=6000.0,
    ),
)

_grid = Grid.large(HLLMap.ST_MARIE_DU_MONT.orientation, cell_size_cm=(39680, 39680))
LAYOUT_STMARIEDUMONT_WARFARE = HLLLayout.create_warfare_layout(
    map_=HLLMap.ST_MARIE_DU_MONT,
    game_mode=HLLGameMode.WARFARE,
    grid=_grid,
    sector_matrix=(
        (
            [
                _obj_data(
                    "WINTERS LANDING",
                    "Winters Landing",
                    grid=_grid,
                    position_cm=(-39503.258, -78343.03, 809.0),
                    radius_cm=5754.7485,
                ),
            ],
            [
                _obj_data(
                    "LE GRAND CHEMIN",
                    "Le Grand Chemin",
                    grid=_grid,
                    position_cm=(-367.0, -76667.0, 809.0),
                    radius_cm=4500.0,
                ),
            ],
            [
                _obj_data(
                    "THE BARN",
                    "The Barn",
                    grid=_grid,
                    position_cm=(44896.0, -73822.0, -89.0),
                    radius_cm=5691.033,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "BRECOURT BATTERY",
                    "Brecourt Battery",
                    grid=_grid,
                    position_cm=(-39380.0, -39702.0, 809.0),
                    radius_cm=6078.6405,
                ),
            ],
            [
                _obj_data(
                    "CATTLESHEDS",
                    "Cattlesheds",
                    grid=_grid,
                    position_cm=(2961.319, -41557.402, 809.0),
                    radius_cm=5400.8775,
                ),
            ],
            [
                _obj_data(
                    "RUE DE LA GARE",
                    "Rue De La Gare",
                    grid=_grid,
                    position_cm=(35565.562, -39370.594, 809.0),
                    radius_cm=5892.7635,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "THE DUGOUT",
                    "The Dugout",
                    grid=_grid,
                    position_cm=(-37170.906, -151.18701, 460.30884),
                    radius_cm=5814.819,
                ),
            ],
            [
                _obj_data(
                    "AA NETWORK",
                    "AA Network",
                    grid=_grid,
                    position_cm=(1716.0, 2530.0, 422.64746),
                    radius_cm=6530.8635,
                ),
            ],
            [
                _obj_data(
                    "PIERRE'S FARM",
                    "Pierre's Farm",
                    grid=_grid,
                    position_cm=(37508.1, 1336.6963, 438.40137),
                    radius_cm=5207.283,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "HUGO'S FARM",
                    "Hugo's Farm",
                    grid=_grid,
                    position_cm=(-38001.0, 38089.0, 809.0),
                    radius_cm=6046.29,
                ),
            ],
            [
                _obj_data(
                    "THE HAMLET",
                    "The Hamlet",
                    grid=_grid,
                    position_cm=(-2158.7668, 42649.312, 597.02246),
                    radius_cm=4500.0,
                ),
            ],
            [
                _obj_data(
                    "STE MARIE DU MONT",
                    "Ste Marie Du Mont",
                    grid=_grid,
                    position_cm=(47022.125, 50258.56, 1336.7599),
                    radius_cm=6000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "THE CORNER",
                    "The Corner",
                    grid=_grid,
                    position_cm=(-34620.76, 69152.766, 809.0),
                    radius_cm=5105.9565,
                ),
            ],
            [
                _obj_data(
                    "HILL 6",
                    "Hill 6",
                    grid=_grid,
                    position_cm=(142.14453, 76822.93, 467.88086),
                    radius_cm=4500.0,
                ),
            ],
            [
                _obj_data(
                    "THE FIELDS",
                    "The Fields",
                    grid=_grid,
                    position_cm=(39750.15, 78234.78, 1152.4478),
                    radius_cm=4500.0,
                ),
            ],
        ),
    ),
)
LAYOUT_STMARIEDUMONT_OFFENSIVE_ALLIES = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_STMARIEDUMONT_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.ALLIES,
)
LAYOUT_STMARIEDUMONT_OFFENSIVE_AXIS = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_STMARIEDUMONT_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.AXIS,
)
LAYOUT_STMARIEDUMONT_CONQUEST = HLLLayout.convert_warfare_layout_to_conquest(
    LAYOUT_STMARIEDUMONT_WARFARE,
    game_mode=HLLGameMode.CONQUEST,
)
_grid = Grid.small(HLLMap.ST_MARIE_DU_MONT.orientation, offset_cm=(0.0, -27852.8))
LAYOUT_STMARIEDUMONT_SKIRMISH = HLLLayout.create_skirmish_layout(
    map_=HLLMap.ST_MARIE_DU_MONT,
    game_mode=HLLGameMode.SKIRMISH,
    grid=_grid,
    obj_data=_obj_data(
        "CATTLESHEDS",
        "Cattlesheds",
        grid=_grid,
        position_cm=(3670.0, -2995.0, 125.0),
        radius_cm=10000.0,
    ),
)

_grid = Grid.large(HLLMap.ST_MERE_EGLISE.orientation, cell_size_cm=(39680, 39680))
LAYOUT_STMEREEGLISE_WARFARE = HLLLayout.create_warfare_layout(
    map_=HLLMap.ST_MERE_EGLISE,
    game_mode=HLLGameMode.WARFARE,
    grid=_grid,
    sector_matrix=(
        (
            [
                _obj_data(
                    "FLAK POSITION",
                    "Flak Position",
                    grid=_grid,
                    position_cm=(-69311.0, -40772.0, -81.0),
                    radius_cm=4000.0,
                ),
            ],
            [
                _obj_data(
                    "VAULAVILLE",
                    "Vaulaville",
                    grid=_grid,
                    position_cm=(-62223.0, -3146.0, -1163.0),
                    radius_cm=2507.38,
                ),
            ],
            [
                _obj_data(
                    "LA PRAIRIE",
                    "La Prairie",
                    grid=_grid,
                    position_cm=(-67517.0, 35037.0, 1050.0),
                    radius_cm=4000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "ROUTE DU HARAS",
                    "Route Du Haras",
                    grid=_grid,
                    position_cm=(-40886.0, -37779.0, -688.63086),
                    radius_cm=4000.0,
                ),
            ],
            [
                _obj_data(
                    "WESTERN APPROACH",
                    "Western Approach",
                    grid=_grid,
                    position_cm=(-32652.0, -14761.0, -400.0),
                    radius_cm=4000.0,
                ),
            ],
            [
                _obj_data(
                    "RUE DE GAMBOSVILLE",
                    "Rue De Gambosville",
                    grid=_grid,
                    position_cm=(-34553.0, 41733.0, -699.0),
                    radius_cm=4000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "HOSPICE",
                    "Hospice",
                    grid=_grid,
                    position_cm=(-1100.0, -46000.0, -400.0),
                    radius_cm=4000.0,
                ),
            ],
            [
                _obj_data(
                    "SAINTE-MÈRE-ÉGLISE",
                    "Sainte-Mère-Église",
                    grid=_grid,
                    position_cm=(5949.0, -7436.0, -718.7539),
                    radius_cm=4741.136,
                ),
            ],
            [
                _obj_data(
                    "CHECKPOINT",
                    "Checkpoint",
                    grid=_grid,
                    position_cm=(467.0, 32490.0, -1330.0),
                    radius_cm=4000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "ARTILLERY BATTERY",
                    "Artillery Battery",
                    grid=_grid,
                    position_cm=(39652.0, -34374.0, -400.0),
                    radius_cm=4000.0,
                ),
            ],
            [
                _obj_data(
                    "THE CEMETERY",
                    "The Cemetery",
                    grid=_grid,
                    position_cm=(28858.0, 5593.0, -742.64844),
                    radius_cm=4000.0,
                ),
            ],
            [
                _obj_data(
                    "MAISON DU CRIQUE",
                    "Maison Du Crique",
                    grid=_grid,
                    position_cm=(25884.0, 30530.0, -400.0),
                    radius_cm=4000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "LES VIEUX VERGERS",
                    "Les Vieux Vergers",
                    grid=_grid,
                    position_cm=(70168.0, -28861.0, -743.6719),
                    radius_cm=4000.0,
                ),
            ],
            [
                _obj_data(
                    "CROSS ROADS",
                    "Cross Roads",
                    grid=_grid,
                    position_cm=(72279.0, 1393.0, -676.0),
                    radius_cm=4000.0,
                ),
            ],
            [
                _obj_data(
                    "RUISSEAU DE FERME",
                    "Russeau De Ferme",
                    grid=_grid,
                    position_cm=(72138.0, 38912.0, -1125.0),
                    radius_cm=4000.0,
                ),
            ],
        ),
    ),
)
LAYOUT_STMEREEGLISE_OFFENSIVE_ALLIES = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_STMEREEGLISE_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.ALLIES,
)
LAYOUT_STMEREEGLISE_OFFENSIVE_AXIS = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_STMEREEGLISE_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.AXIS,
)
LAYOUT_STMEREEGLISE_CONQUEST = HLLLayout.convert_warfare_layout_to_conquest(
    LAYOUT_STMEREEGLISE_WARFARE,
    game_mode=HLLGameMode.CONQUEST,
)
_grid = Grid.small(HLLMap.ST_MERE_EGLISE.orientation)
LAYOUT_STMEREEGLISE_SKIRMISH = HLLLayout.create_skirmish_layout(
    map_=HLLMap.ST_MERE_EGLISE,
    game_mode=HLLGameMode.SKIRMISH,
    grid=_grid,
    obj_data=_obj_data(
        "SAINTE-MÈRE-ÉGLISE",
        "Sainte-Mère-Église",
        grid=_grid,
        position_cm=(165.0, -113.0, -76.0),
        radius_cm=8000.0,
    ),
)

_grid = Grid.large(HLLMap.TOBRUK.orientation)
LAYOUT_TOBRUK_WARFARE = HLLLayout.create_warfare_layout(
    map_=HLLMap.TOBRUK,
    game_mode=HLLGameMode.WARFARE,
    grid=_grid,
    sector_matrix=(
        (
            [
                _obj_data(
                    "GUARD ROOM",
                    "Guard Room",
                    grid=_grid,
                    position_cm=(-68855.0, -27530.0, -6107.8867),
                    radius_cm=7000.0,
                ),
            ],
            [
                _obj_data(
                    "TANK GRAVEYARD",
                    "Tank Graveyard",
                    grid=_grid,
                    position_cm=(-69405.0, -2075.0, -7493.6714),
                    radius_cm=8000.0,
                ),
            ],
            [
                _obj_data(
                    "DIVISION HEADQUARTERS",
                    "Division Headquarters",
                    grid=_grid,
                    position_cm=(-69835.0, 45005.0, -8821.878),
                    radius_cm=7000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "WEST CREEK",
                    "West Creek",
                    grid=_grid,
                    position_cm=(-40077.0, -44015.0, -5846.329),
                    radius_cm=8000.0,
                ),
            ],
            [
                _obj_data(
                    "ALBERGO RISTORANTE MODERNO",
                    "Albergo Ristorante Moderno",
                    grid=_grid,
                    position_cm=(-29536.549, 2241.0, -7323.1304),
                    radius_cm=7000.0,
                ),
            ],
            [
                _obj_data(
                    "KING SQUARE",
                    "King Square",
                    grid=_grid,
                    position_cm=(-29485.152, 39744.316, -7213.4697),
                    radius_cm=8000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "DESERT RAT CAVES",
                    "Desert Rat Caves",
                    grid=_grid,
                    position_cm=(31.221313, -39665.25, -5381.714),
                    radius_cm=8000.0,
                ),
            ],
            [
                _obj_data(
                    "CHURCH GROUNDS",
                    "Church Grounds",
                    grid=_grid,
                    position_cm=(59.92363, 11770.049, -7002.9688),
                    radius_cm=7000.0,
                ),
            ],
            [
                _obj_data(
                    "ADMIRALTY HOUSE",
                    "Admiralty House",
                    grid=_grid,
                    position_cm=(7919.4326, 48901.832, -7326.4785),
                    radius_cm=9000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "ABANDONED AMMO CACHE",
                    "Abandoned Ammo Cache",
                    grid=_grid,
                    position_cm=(39687.508, -39659.996, -4662.4526),
                    radius_cm=8000.0,
                ),
            ],
            [
                _obj_data(
                    "8TH ARMY MEDICAL HOSPITAL",
                    "8th Army Medical Hospital",
                    grid=_grid,
                    position_cm=(40124.035, -2845.0, -7074.448),
                    radius_cm=9000.0,
                ),
            ],
            [
                _obj_data(
                    "SUPPLY DUMP",
                    "Supply Dump",
                    grid=_grid,
                    position_cm=(39820.547, 43918.36, -7314.533),
                    radius_cm=9000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "ROAD TO SENUSSI MINE",
                    "Road To Senussi Mine",
                    grid=_grid,
                    position_cm=(69522.8, -40790.0, -4568.7607),
                    radius_cm=7000.0,
                ),
            ],
            [
                _obj_data(
                    "MAKESHIFT AID STATION",
                    "Makeshift Aid Station",
                    grid=_grid,
                    position_cm=(69380.0, 25.0, -6849.7656),
                    radius_cm=9000.0,
                ),
            ],
            [
                _obj_data(
                    "CARGO WAREHOUSES",
                    "Cargo Warehouses",
                    grid=_grid,
                    position_cm=(70047.33, 41171.96, -7616.6694),
                    radius_cm=8000.0,
                ),
            ],
        ),
    ),
)
LAYOUT_TOBRUK_OFFENSIVE_ALLIES = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_TOBRUK_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.ALLIES,
)
LAYOUT_TOBRUK_OFFENSIVE_AXIS = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_TOBRUK_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.AXIS,
)
LAYOUT_TOBRUK_CONQUEST = HLLLayout.convert_warfare_layout_to_conquest(
    LAYOUT_TOBRUK_WARFARE,
    game_mode=HLLGameMode.CONQUEST,
)
_grid = Grid.small(HLLMap.TOBRUK.orientation)
LAYOUT_TOBRUK_SKIRMISH = HLLLayout.create_skirmish_layout(
    map_=HLLMap.TOBRUK,
    game_mode=HLLGameMode.SKIRMISH,
    grid=_grid,
    obj_data=_obj_data(
        "CHURCH GROUNDS",
        "Church Grounds",
        grid=_grid,
        position_cm=(0.0, 7625.0, -844.0),
        radius_cm=6000.0,
    ),
)

_grid = Grid.large(HLLMap.UTAH_BEACH.orientation, cell_size_cm=(39680, 39680))
LAYOUT_UTAHBEACH_WARFARE = HLLLayout.create_warfare_layout(
    map_=HLLMap.UTAH_BEACH,
    game_mode=HLLGameMode.WARFARE,
    grid=_grid,
    sector_matrix=(
        (
            [
                _obj_data(
                    "MAMMUT RADAR",
                    "Mammut Radar",
                    grid=_grid,
                    position_cm=(-65158.0, -51522.0, -2401.0),
                    radius_cm=3000.0,
                ),
            ],
            [
                _obj_data(
                    "FLOODED HOUSE",
                    "Flooded House",
                    grid=_grid,
                    position_cm=(-66464.0, -2944.0, -2388.0),
                    radius_cm=3000.0,
                ),
            ],
            [
                _obj_data(
                    "SAINTE MARIE APPROACH",
                    "Sainte Marie Approach",
                    grid=_grid,
                    position_cm=(-64837.0, 52705.0, -2157.0),
                    radius_cm=3000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "SUNKEN BRIDGE",
                    "Sunken Bridge",
                    grid=_grid,
                    position_cm=(-30810.0, -47853.0, -2157.0),
                    radius_cm=3000.0,
                ),
            ],
            [
                _obj_data(
                    "LA GRANDE CRIQUE",
                    "La Grande Crique",
                    grid=_grid,
                    position_cm=(-28986.0, 508.0, -2388.0),
                    radius_cm=3294.095,
                ),
            ],
            [
                _obj_data(
                    "DROWNED FIELDS",
                    "Drowned Fields",
                    grid=_grid,
                    position_cm=(-36400.0, 43928.0, -2157.0),
                    radius_cm=3000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "WN4",
                    "WN4",
                    grid=_grid,
                    position_cm=(5359.0, -42267.0, -2283.0),
                    radius_cm=3742.354,
                ),
            ],
            [
                _obj_data(
                    "THE CHAPEL",
                    "The Chapel",
                    grid=_grid,
                    position_cm=(10650.0, -7786.0, -2157.0),
                    radius_cm=3000.0,
                ),
            ],
            [
                _obj_data(
                    "WN7",
                    "WN7",
                    grid=_grid,
                    position_cm=(727.0, 50408.0, -2157.0),
                    radius_cm=5000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "AA BATTERY",
                    "AA Battery",
                    grid=_grid,
                    position_cm=(35101.0, -43589.0, -2389.0),
                    radius_cm=3941.9941,
                ),
            ],
            [
                _obj_data(
                    "HILL 5",
                    "Hill 5",
                    grid=_grid,
                    position_cm=(36131.0, -1838.0, -2157.0),
                    radius_cm=3000.0,
                ),
            ],
            [
                _obj_data(
                    "WN5",
                    "WN5",
                    grid=_grid,
                    position_cm=(48763.0, 44080.0, -2247.0),
                    radius_cm=3194.091,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "TARE GREEN",
                    "Tare Green",
                    grid=_grid,
                    position_cm=(63845.0, -46581.0, -2284.0),
                    radius_cm=3000.0,
                ),
            ],
            [
                _obj_data(
                    "RED ROOF HOUSE",
                    "Red Roof House",
                    grid=_grid,
                    position_cm=(64923.67, 3144.1865, -2206.6382),
                    radius_cm=3250.0,
                ),
            ],
            [
                _obj_data(
                    "UNCLE RED",
                    "Uncle Red",
                    grid=_grid,
                    position_cm=(66675.0, 45162.0, -2157.0),
                    radius_cm=2823.963,
                ),
            ],
        ),
    ),
)
LAYOUT_UTAHBEACH_OFFENSIVE_ALLIES = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_UTAHBEACH_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.ALLIES,
)
LAYOUT_UTAHBEACH_OFFENSIVE_AXIS = HLLLayout.convert_warfare_layout_to_offensive(
    LAYOUT_UTAHBEACH_WARFARE,
    game_mode=HLLGameMode.OFFENSIVE,
    attacking_team=HLLTeam.AXIS,
)
LAYOUT_UTAHBEACH_CONQUEST = HLLLayout.convert_warfare_layout_to_conquest(
    LAYOUT_UTAHBEACH_WARFARE,
    game_mode=HLLGameMode.CONQUEST,
)


_grid = Grid.large(HLLVMap.CAM_RANH_PORT.orientation)
LAYOUT_CAM_RANH_PORT_WARFARE = HLLVLayout.create_warfare_layout(
    map_=HLLVMap.CAM_RANH_PORT,
    game_mode=HLLVGameMode.WARFARE,
    grid=_grid,
    sector_matrix=(
        (
            [
                _obj_data(
                    "POL STORAGE",
                    "Pol Storage",
                    grid=_grid,
                    position_cm=(-68955.44, -41138.812, 2731.9807),
                    radius_cm=6500.0,
                ),
            ],
            [
                _obj_data(
                    "SIGNAL SITE",
                    "Signal Site",
                    grid=_grid,
                    position_cm=(-68564.58, -469.19083, 2731.9807),
                    radius_cm=6500.0,
                ),
            ],
            [
                _obj_data(
                    "POL JETTY",
                    "Pol Jetty",
                    grid=_grid,
                    position_cm=(-66300.125, 33459.895, 2731.9807),
                    radius_cm=6500.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "ROADSIDE CAMP",
                    "Roadside Camp",
                    grid=_grid,
                    position_cm=(-39200.086, -33173.61, 2731.9807),
                    radius_cm=6500.0,
                ),
            ],
            [
                _obj_data(
                    "CHECKPOINT",
                    "Checkpoint",
                    grid=_grid,
                    position_cm=(-39936.457, 9226.8545, 2731.9807),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "AMMO PIER",
                    "Ammo Pier",
                    grid=_grid,
                    position_cm=(-34615.266, 33250.04, 2731.9807),
                    radius_cm=6500.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "CANTONMENT OUTSKIRTS",
                    "Cantonment Outskirts",
                    grid=_grid,
                    position_cm=(5e-06, -38470.695, 2731.9807),
                    radius_cm=6500.0,
                ),
            ],
            [
                _obj_data(
                    "BASE CAMP",
                    "Base Camp",
                    grid=_grid,
                    position_cm=(2e-06, 1550.5201, 2731.9807),
                    radius_cm=6500.0,
                ),
            ],
            [
                _obj_data(
                    "DELONG PIERS",
                    "Delong Piers",
                    grid=_grid,
                    position_cm=(-2213.7146, 35050.367, 2731.9807),
                    radius_cm=6500.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "DESERT JUNGLE CROSSING",
                    "Desert Jungle Crossing",
                    grid=_grid,
                    position_cm=(39985.31, -44108.18, 2731.9807),
                    radius_cm=6500.0,
                ),
            ],
            [
                _obj_data(
                    "DRY CREEK BED",
                    "Dry Creek Bed",
                    grid=_grid,
                    position_cm=(42964.87, 1670.5325, 2731.9807),
                    radius_cm=5500.0,
                ),
            ],
            [
                _obj_data(
                    "STORAGE YARD",
                    "Storage Yard",
                    grid=_grid,
                    position_cm=(39340.758, 38701.41, 2731.9807),
                    radius_cm=6500.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "JUNGLE HILL",
                    "Jungle Hill",
                    grid=_grid,
                    position_cm=(69594.766, -48480.51, 2731.9807),
                    radius_cm=6500.0,
                ),
            ],
            [
                _obj_data(
                    "MAINTENANCE MARKET",
                    "Maintenance Market",
                    grid=_grid,
                    position_cm=(71295.555, -1296.847, 1503.977),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "COMMUNICATIONS CENTRE",
                    "Communications Center",
                    grid=_grid,
                    position_cm=(71160.66, 31242.719, 2731.9807),
                    radius_cm=6500.0,
                ),
            ],
        ),
    ),
)
LAYOUT_CAM_RANH_PORT_OFFENSIVE_ALLIES = HLLVLayout.convert_warfare_layout_to_offensive(
    LAYOUT_CAM_RANH_PORT_WARFARE,
    game_mode=HLLVGameMode.OFFENSIVE,
    attacking_team=HLLVTeam.ALLIES,
)
LAYOUT_CAM_RANH_PORT_OFFENSIVE_AXIS = HLLVLayout.convert_warfare_layout_to_offensive(
    LAYOUT_CAM_RANH_PORT_WARFARE,
    game_mode=HLLVGameMode.OFFENSIVE,
    attacking_team=HLLVTeam.AXIS,
)
LAYOUT_CAM_RANH_PORT_CONQUEST = HLLVLayout.convert_warfare_layout_to_conquest(
    LAYOUT_CAM_RANH_PORT_WARFARE,
    game_mode=HLLVGameMode.CONQUEST,
)
LAYOUT_CAM_RANH_PORT_DOMINATION = LAYOUT_CAM_RANH_PORT_WARFARE

_grid = Grid.large(HLLVMap.DAK_TO_AIRFIELD.orientation)
LAYOUT_DAK_TO_AIRFIELD_WARFARE = HLLVLayout.create_warfare_layout(
    map_=HLLVMap.DAK_TO_AIRFIELD,
    game_mode=HLLVGameMode.WARFARE,
    grid=_grid,
    sector_matrix=(
        (
            [
                _obj_data(
                    "ROUTE TO ARVN BASE",
                    "Route To ARVN Base",
                    grid=_grid,
                    position_cm=(-68043.22, -39128.582, 1392.4828),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "US RADIO RELAY",
                    "US Radio Relay",
                    grid=_grid,
                    position_cm=(-70020.0, -1705.0, 1026.4702),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "FORTIFIED BRIDGE",
                    "Fortified Bridge",
                    grid=_grid,
                    position_cm=(-71775.0, 32670.0, -173.39989),
                    radius_cm=6000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "AIRBORNE CAMP",
                    "Airborne Camp",
                    grid=_grid,
                    position_cm=(-40310.0, -43110.0, 1803.5828),
                    radius_cm=6500.0,
                ),
            ],
            [
                _obj_data(
                    "MED EVAC STATION",
                    "Med Evac Station",
                    grid=_grid,
                    position_cm=(-39905.0, -3540.0, 503.11826),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "DESERTED FARMLAND",
                    "Deserted Farmland",
                    grid=_grid,
                    position_cm=(-38830.0, 38805.0, 21.162066),
                    radius_cm=6000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "SHOOTING RANGE",
                    "Shooting Range",
                    grid=_grid,
                    position_cm=(-100.0, -44230.0, 377.497),
                    radius_cm=7000.0,
                ),
            ],
            [
                _obj_data(
                    "SPECIAL FORCES CAMP",
                    "Special Forces Camp",
                    grid=_grid,
                    position_cm=(335.0, -1875.0, 298.74045),
                    radius_cm=7000.0,
                ),
            ],
            [
                _obj_data(
                    "PATROL BOAT DOCKS",
                    "Patrol Boat Docks",
                    grid=_grid,
                    position_cm=(945.0, 32910.0, -244.6939),
                    radius_cm=7000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "C130 WRECKAGE",
                    "C130 Wreckage",
                    grid=_grid,
                    position_cm=(41746.785, -30439.621, 854.2748),
                    radius_cm=7000.0,
                ),
            ],
            [
                _obj_data(
                    "AMMO DUMP",
                    "Ammo Dump",
                    grid=_grid,
                    position_cm=(41205.0, -2090.0, -129.77422),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "RIVER LOOKOUT",
                    "River Lookout",
                    grid=_grid,
                    position_cm=(40025.0, 34350.0, -682.5037),
                    radius_cm=6000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "TERMINAL",
                    "Terminal",
                    grid=_grid,
                    position_cm=(69745.0, -29805.0, 1177.6472),
                    radius_cm=5500.0,
                ),
            ],
            [
                _obj_data(
                    "ABANDONED DWELLING",
                    "Abandoned Dwelling",
                    grid=_grid,
                    position_cm=(70690.0, -735.0, 145.62274),
                    radius_cm=5500.0,
                ),
            ],
            [
                _obj_data(
                    "NVA BOAT LANDING",
                    "NVA Boat Landing",
                    grid=_grid,
                    position_cm=(67865.0, 33595.0, -237.5059),
                    radius_cm=5500.0,
                ),
            ],
        ),
    ),
)
LAYOUT_DAK_TO_AIRFIELD_OFFENSIVE_ALLIES = (
    HLLVLayout.convert_warfare_layout_to_offensive(
        LAYOUT_DAK_TO_AIRFIELD_WARFARE,
        game_mode=HLLVGameMode.OFFENSIVE,
        attacking_team=HLLVTeam.ALLIES,
    )
)
LAYOUT_DAK_TO_AIRFIELD_OFFENSIVE_AXIS = HLLVLayout.convert_warfare_layout_to_offensive(
    LAYOUT_DAK_TO_AIRFIELD_WARFARE,
    game_mode=HLLVGameMode.OFFENSIVE,
    attacking_team=HLLVTeam.AXIS,
)
LAYOUT_DAK_TO_AIRFIELD_CONQUEST = HLLVLayout.convert_warfare_layout_to_conquest(
    LAYOUT_DAK_TO_AIRFIELD_WARFARE,
    game_mode=HLLVGameMode.CONQUEST,
)
LAYOUT_DAK_TO_AIRFIELD_DOMINATION = LAYOUT_DAK_TO_AIRFIELD_WARFARE

_grid = Grid.large(HLLVMap.HUE_OUTSKIRTS.orientation)
LAYOUT_HUE_OUTSKIRTS_WARFARE = HLLVLayout.create_warfare_layout(
    map_=HLLVMap.HUE_OUTSKIRTS,
    game_mode=HLLVGameMode.WARFARE,
    grid=_grid,
    sector_matrix=(
        (
            [
                _obj_data(
                    "MARKET TOWN",
                    "Market Town",
                    grid=_grid,
                    position_cm=(-44045.25, -70795.02, -2493.6252),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "RIVERSIDE PLANTATION",
                    "Riverside Plantation",
                    grid=_grid,
                    position_cm=(4739.715, -72345.07, -2577.558),
                    radius_cm=5500.0,
                ),
            ],
            [
                _obj_data(
                    "HIDDEN ENCAMPMENT",
                    "Hidden Encampment",
                    grid=_grid,
                    position_cm=(40029.78, -70600.23, -1915.336),
                    radius_cm=5000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "LOST CONVOY",
                    "Lost Convoy",
                    grid=_grid,
                    position_cm=(-42080.21, -28839.957, -2195.9065),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "FACTORY CHECKPOINT",
                    "Factory Checkpoint",
                    grid=_grid,
                    position_cm=(6674.82, -34215.1, -1889.8204),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "SOUTHERN CLIMB",
                    "Southern Climb",
                    grid=_grid,
                    position_cm=(42154.984, -29130.148, -416.5244),
                    radius_cm=5000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "US OVERLOOK",
                    "US Overlook",
                    grid=_grid,
                    position_cm=(-39710.062, -114.86133, -390.75015),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "INDUSTRIAL ZONE",
                    "Industrial Zone",
                    grid=_grid,
                    position_cm=(10955.0, -1429.9995, -1477.9219),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "HILLTOP PASS",
                    "Hilltop Pass",
                    grid=_grid,
                    position_cm=(43400.035, -535.13257, 100.0),
                    radius_cm=5000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "MOUNTAIN BASE CAMP",
                    "Mountain Base Camp",
                    grid=_grid,
                    position_cm=(-39309.965, 34930.152, -1797.8595),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "ARMOURED CHECKPOINT",
                    "Armoured Checkpoint",
                    grid=_grid,
                    position_cm=(170.17212, 38865.094, -2134.422),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "US CHECKPOINT",
                    "US Checkpoint",
                    grid=_grid,
                    position_cm=(43680.203, 39954.99, -2212.0627),
                    radius_cm=6000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "SOUTHERN HAMLET",
                    "Southern Hamlet",
                    grid=_grid,
                    position_cm=(-39169.855, 70160.26, -1888.8536),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "RANSACKED FARM",
                    "Ransacked Farm",
                    grid=_grid,
                    position_cm=(-109.71973, 71380.07, -2479.055),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "US FOB",
                    "US FOB",
                    grid=_grid,
                    position_cm=(49115.246, 71104.96, -2130.8752),
                    radius_cm=5000.0,
                ),
            ],
        ),
    ),
)
LAYOUT_HUE_OUTSKIRTS_OFFENSIVE_ALLIES = HLLVLayout.convert_warfare_layout_to_offensive(
    LAYOUT_HUE_OUTSKIRTS_WARFARE,
    game_mode=HLLVGameMode.OFFENSIVE,
    attacking_team=HLLVTeam.ALLIES,
)
LAYOUT_HUE_OUTSKIRTS_OFFENSIVE_AXIS = HLLVLayout.convert_warfare_layout_to_offensive(
    LAYOUT_HUE_OUTSKIRTS_WARFARE,
    game_mode=HLLVGameMode.OFFENSIVE,
    attacking_team=HLLVTeam.AXIS,
)
LAYOUT_HUE_OUTSKIRTS_CONQUEST = HLLVLayout.convert_warfare_layout_to_conquest(
    LAYOUT_HUE_OUTSKIRTS_WARFARE,
    game_mode=HLLVGameMode.CONQUEST,
)
LAYOUT_HUE_OUTSKIRTS_DOMINATION = LAYOUT_HUE_OUTSKIRTS_WARFARE

_grid = Grid.large(HLLVMap.QUANG_NGAI.orientation)
LAYOUT_QUANG_NGAI_WARFARE = HLLVLayout.create_warfare_layout(
    map_=HLLVMap.QUANG_NGAI,
    game_mode=HLLVGameMode.WARFARE,
    grid=_grid,
    sector_matrix=(
        (
            [
                _obj_data(
                    "LZ OAK",
                    "LZ Oak",
                    grid=_grid,
                    position_cm=(-65048.215, -39128.582, 7831.36),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "U.S RECON CAMP",
                    "US Recon Camp",
                    grid=_grid,
                    position_cm=(-72850.0, 1500.0, 2586.1255),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "RIVERSIDE FARM",
                    "Riverside Farm",
                    grid=_grid,
                    position_cm=(-67635.0, 44790.0, 2783.9817),
                    radius_cm=5000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "JUNGLE HILLSIDE",
                    "Jungle Hillside",
                    grid=_grid,
                    position_cm=(-31475.0, -28860.0, 4625.3574),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "FISHING VILLAGE",
                    "Fishing Village",
                    grid=_grid,
                    position_cm=(-40000.0, 1650.0, 2589.0952),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "JUNGLE CROSSROADS",
                    "Jungle Crossroads",
                    grid=_grid,
                    position_cm=(-36045.0, 37825.0, 3127.0012),
                    radius_cm=6000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "LIMESTONE CAVE",
                    "Limestone Cave",
                    grid=_grid,
                    position_cm=(1030.0, -43225.0, 4333.2437),
                    radius_cm=7000.0,
                ),
            ],
            [
                _obj_data(
                    "FLOODED VILLAGE",
                    "Flooded Village",
                    grid=_grid,
                    position_cm=(4.8e-05, 13945.0, 2756.1313),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "SCISSOR CROSSING",
                    "Scissor Crossing",
                    grid=_grid,
                    position_cm=(-1e-06, 40000.0, 2952.038),
                    radius_cm=5000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "HIDDEN NVA CAMP",
                    "Hidden NVA Camp",
                    grid=_grid,
                    position_cm=(36555.0, -38050.0, 5607.1333),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "JUNGLE FARMSTEAD",
                    "Jungle Farmstead",
                    grid=_grid,
                    position_cm=(40000.0, 0.0, 2611.4915),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "ABANDONED HAMLET",
                    "Abandoned Hamlet",
                    grid=_grid,
                    position_cm=(36880.0, 41115.0, 2591.7256),
                    radius_cm=6000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "NVA SUPPLY CACHE",
                    "NVA Supply Cache",
                    grid=_grid,
                    position_cm=(73270.0, -42575.0, 5451.235),
                    radius_cm=5500.0,
                ),
            ],
            [
                _obj_data(
                    "EASTERN BANK",
                    "Eastern Bank",
                    grid=_grid,
                    position_cm=(68765.0, 1985.0, 2672.5764),
                    radius_cm=5500.0,
                ),
            ],
            [
                _obj_data(
                    "TWIN ISLANDS",
                    "Twin Islands",
                    grid=_grid,
                    position_cm=(71730.0, 40000.0, 2848.408),
                    radius_cm=6500.0,
                ),
            ],
        ),
    ),
)
LAYOUT_QUANG_NGAI_OFFENSIVE_ALLIES = HLLVLayout.convert_warfare_layout_to_offensive(
    LAYOUT_QUANG_NGAI_WARFARE,
    game_mode=HLLVGameMode.OFFENSIVE,
    attacking_team=HLLVTeam.ALLIES,
)
LAYOUT_QUANG_NGAI_OFFENSIVE_AXIS = HLLVLayout.convert_warfare_layout_to_offensive(
    LAYOUT_QUANG_NGAI_WARFARE,
    game_mode=HLLVGameMode.OFFENSIVE,
    attacking_team=HLLVTeam.AXIS,
)
LAYOUT_QUANG_NGAI_CONQUEST = HLLVLayout.convert_warfare_layout_to_conquest(
    LAYOUT_QUANG_NGAI_WARFARE,
    game_mode=HLLVGameMode.CONQUEST,
)
LAYOUT_QUANG_NGAI_DOMINATION = LAYOUT_QUANG_NGAI_WARFARE

_grid = Grid.large(HLLVMap.THANH_HOA_BRIDGE.orientation)
LAYOUT_THANH_HOA_BRIDGE_WARFARE = HLLVLayout.create_warfare_layout(
    map_=HLLVMap.THANH_HOA_BRIDGE,
    game_mode=HLLVGameMode.WARFARE,
    grid=_grid,
    sector_matrix=(
        (
            [
                _obj_data(
                    "BOATYARD",
                    "Boatyard",
                    grid=_grid,
                    position_cm=(-26711.188, -66974.23, 368.7799),
                    radius_cm=6500.0,
                ),
            ],
            [
                _obj_data(
                    "RAILWAY CHECKPOINT",
                    "Railway Checkpoint",
                    grid=_grid,
                    position_cm=(301.89554, -66974.23, 368.7799),
                    radius_cm=6500.0,
                ),
            ],
            [
                _obj_data(
                    "AN CHƯƠNG FARM",
                    "An Chương Farm",
                    grid=_grid,
                    position_cm=(40268.223, -68976.58, 1031.0018),
                    radius_cm=6500.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "ĐƯỜNG TÂY",
                    "Đường Tây",
                    grid=_grid,
                    position_cm=(-34861.426, -38548.562, 6874.606),
                    radius_cm=6500.0,
                ),
            ],
            [
                _obj_data(
                    "NAM MÃ RIVER",
                    "Nam Mã River",
                    grid=_grid,
                    position_cm=(188.59703, -39094.87, 1998.1714),
                    radius_cm=6500.0,
                ),
            ],
            [
                _obj_data(
                    "YÊN TRUNG VILLAGE",
                    "Yên Trung Village",
                    grid=_grid,
                    position_cm=(39839.543, -39842.816, 1125.4146),
                    radius_cm=6500.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "FORTIFIED TRAIN STATION",
                    "Fortified Train Station",
                    grid=_grid,
                    position_cm=(-39710.062, -114.86133, 2555.588),
                    radius_cm=6500.0,
                ),
            ],
            [
                _obj_data(
                    "DRAGON'S JAW",
                    "Dragon's Jaw",
                    grid=_grid,
                    position_cm=(82.95596, 28.122723, 1034.0825),
                    radius_cm=6500.0,
                ),
            ],
            [
                _obj_data(
                    "TRAINYARD",
                    "Trainyard",
                    grid=_grid,
                    position_cm=(43745.086, 793.2927, 1415.1827),
                    radius_cm=6500.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "RAILWAY VILLAGE",
                    "Railway Village",
                    grid=_grid,
                    position_cm=(-39434.08, 39536.87, 1148.4784),
                    radius_cm=6500.0,
                ),
            ],
            [
                _obj_data(
                    "NVA RIVER CHECKPOINT",
                    "NVA River Checkpoint",
                    grid=_grid,
                    position_cm=(5141.5293, 38865.094, 811.91583),
                    radius_cm=5500.0,
                ),
            ],
            [
                _obj_data(
                    "HÀM RỒNG APPROACH",
                    "Hàm Rồng Approach",
                    grid=_grid,
                    position_cm=(38966.496, 37232.004, 1200.2751),
                    radius_cm=6500.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "US ENCAMPMENT",
                    "US Encampment",
                    grid=_grid,
                    position_cm=(-40381.227, 67607.44, 1057.4843),
                    radius_cm=6500.0,
                ),
            ],
            [
                _obj_data(
                    "US PBR CAMP",
                    "US PBR Camp",
                    grid=_grid,
                    position_cm=(-1533.2261, 67225.56, 467.283),
                    radius_cm=5500.0,
                ),
            ],
            [
                _obj_data(
                    "HOÀNG LONG LZ",
                    "Hoàng Long LZ",
                    grid=_grid,
                    position_cm=(40538.805, 66755.37, 815.4627),
                    radius_cm=6500.0,
                ),
            ],
        ),
    ),
)
LAYOUT_THANH_HOA_BRIDGE_OFFENSIVE_ALLIES = (
    HLLVLayout.convert_warfare_layout_to_offensive(
        LAYOUT_THANH_HOA_BRIDGE_WARFARE,
        game_mode=HLLVGameMode.OFFENSIVE,
        attacking_team=HLLVTeam.ALLIES,
    )
)
LAYOUT_THANH_HOA_BRIDGE_OFFENSIVE_AXIS = HLLVLayout.convert_warfare_layout_to_offensive(
    LAYOUT_THANH_HOA_BRIDGE_WARFARE,
    game_mode=HLLVGameMode.OFFENSIVE,
    attacking_team=HLLVTeam.AXIS,
)
LAYOUT_THANH_HOA_BRIDGE_CONQUEST = HLLVLayout.convert_warfare_layout_to_conquest(
    LAYOUT_THANH_HOA_BRIDGE_WARFARE,
    game_mode=HLLVGameMode.CONQUEST,
)
LAYOUT_THANH_HOA_BRIDGE_DOMINATION = LAYOUT_THANH_HOA_BRIDGE_WARFARE

_grid = Grid.large(HLLVMap.VAN_TUONG.orientation)
LAYOUT_VAN_TUONG_WARFARE = HLLVLayout.create_warfare_layout(
    map_=HLLVMap.VAN_TUONG,
    game_mode=HLLVGameMode.WARFARE,
    grid=_grid,
    sector_matrix=(
        (
            [
                _obj_data(
                    "AN CUỜNG (2)",
                    "An Cuờng (2)",
                    grid=_grid,
                    position_cm=(-72004.0, -45785.0, -259.04706),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "LZ BLUE PERIMETER",
                    "LZ Blue Perimeter",
                    grid=_grid,
                    position_cm=(-69240.0, -1535.0, 99.999756),
                    radius_cm=8000.0,
                ),
            ],
            [
                _obj_data(
                    "ROUTE TO NAM YÊN",
                    "Route To Nam Yên",
                    grid=_grid,
                    position_cm=(-70425.0, 37510.0, 99.999756),
                    radius_cm=8000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "RIVER CHECKPOINT",
                    "River Checkpoint",
                    grid=_grid,
                    position_cm=(-40000.0, -43460.0, -427.51587),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "LAGOON OVERLOOK",
                    "Lagoon Overlook",
                    grid=_grid,
                    position_cm=(-40042.0, 235.0, -372.57834),
                    radius_cm=8000.0,
                ),
            ],
            [
                _obj_data(
                    "JUNGLE CLEARING CAMP",
                    "Jungle Clearing Camp",
                    grid=_grid,
                    position_cm=(-40000.0, 35155.0, 99.999756),
                    radius_cm=5000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "JUNGLE OUTPOST",
                    "Jungle Outpost",
                    grid=_grid,
                    position_cm=(0.0, -35565.0, 99.999756),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "FORTIFIED AN CƯỜNG",
                    "Fortified An Cường",
                    grid=_grid,
                    position_cm=(0.0, 520.0, -255.00024),
                    radius_cm=7000.0,
                ),
            ],
            [
                _obj_data(
                    "RIVERSIDE VILLAGE",
                    "Riverside Village",
                    grid=_grid,
                    position_cm=(-2335.0, 38855.0, 686.1443),
                    radius_cm=7000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "AN CƯỜNG OUTSKIRTS",
                    "An Cường Outskirts",
                    grid=_grid,
                    position_cm=(41925.0, -41560.0, -830.344),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "NVA RELAY STATION",
                    "NVA Relay Station",
                    grid=_grid,
                    position_cm=(39190.0, 1275.0, -1227.0782),
                    radius_cm=5000.0,
                ),
            ],
            [
                _obj_data(
                    "CẦU BÀU CHIẾU",
                    "Cầu Bàu Chiếu",
                    grid=_grid,
                    position_cm=(31645.0, 33800.0, -435.59326),
                    radius_cm=5000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "PHASE LINE APPLE",
                    "Phase Line Apple",
                    grid=_grid,
                    position_cm=(70575.0, -43615.0, -1487.6879),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "AN CƯỜNG (1)",
                    "An Cường (1)",
                    grid=_grid,
                    position_cm=(69735.0, 1920.0, -1279.5627),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "RIVER'S END",
                    "River's End",
                    grid=_grid,
                    position_cm=(70350.0, 40950.0, -501.7067),
                    radius_cm=6000.0,
                ),
            ],
        ),
    ),
)
LAYOUT_VAN_TUONG_OFFENSIVE_ALLIES = HLLVLayout.convert_warfare_layout_to_offensive(
    LAYOUT_VAN_TUONG_WARFARE,
    game_mode=HLLVGameMode.OFFENSIVE,
    attacking_team=HLLVTeam.ALLIES,
)
LAYOUT_VAN_TUONG_OFFENSIVE_AXIS = HLLVLayout.convert_warfare_layout_to_offensive(
    LAYOUT_VAN_TUONG_WARFARE,
    game_mode=HLLVGameMode.OFFENSIVE,
    attacking_team=HLLVTeam.AXIS,
)
LAYOUT_VAN_TUONG_CONQUEST = HLLVLayout.convert_warfare_layout_to_conquest(
    LAYOUT_VAN_TUONG_WARFARE,
    game_mode=HLLVGameMode.CONQUEST,
)
LAYOUT_VAN_TUONG_DOMINATION = LAYOUT_VAN_TUONG_WARFARE

_grid = Grid.large(HLLVMap.KHE_SANH.orientation, sector_width=2)
LAYOUT_KHE_SANH_WARFARE = HLLVLayout.create_warfare_layout(
    map_=HLLVMap.KHE_SANH,
    game_mode=HLLVGameMode.WARFARE,
    grid=_grid,
    sector_matrix=(
        (
            [],
            [],
            [
                _obj_data(
                    "DROP ZONE",
                    "Drop Zone",
                    grid=_grid,
                    position_cm=(-68585.0, 9825.0, 2240.0),
                    radius_cm=5000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "BURNT FOREST CLEARING",
                    "Burnt Forest Clearing",
                    grid=_grid,
                    position_cm=(-38530.0, -19535.0, -210.0),
                    radius_cm=7000.0,
                ),
            ],
            [],
            [
                _obj_data(
                    "COMBAT OPERATIONS CENTRE",
                    "Combat Operations Center",
                    grid=_grid,
                    position_cm=(-33965.0, 24175.0, 1190.0),
                    radius_cm=7000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "TRENCHWAY HIGHWAY",
                    "Trenchway Highway",
                    grid=_grid,
                    position_cm=(15.0, -20860.0, 790.0),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "C130 HANGAR",
                    "C130 Hangar",
                    grid=_grid,
                    position_cm=(-7143.0, -4269.0, 891.0),
                    radius_cm=7000.0,
                ),
                _obj_data(
                    "KHE SANH POST OFFICE",
                    "Khe Sanh Post Office",
                    grid=_grid,
                    position_cm=(9742.0, -5340.0, 891.0),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "LOGISTICS SUPPORT",
                    "Logistics Support",
                    grid=_grid,
                    position_cm=(500.0, 14175.0, 645.0),
                    radius_cm=7000.0,
                ),
            ],
        ),
        (
            [
                _obj_data(
                    "VEHICLE GRAVEYARD",
                    "Vehicle Graveyard",
                    grid=_grid,
                    position_cm=(37100.0, -19070.0, 680.0),
                    radius_cm=6000.0,
                ),
            ],
            [
                _obj_data(
                    "US MORTAR LINE",
                    "US Mortar Line",
                    grid=_grid,
                    position_cm=(38475.0, -3945.0, 855.0),
                    radius_cm=5000.0,
                ),
            ],
            [],
        ),
        (
            [
                _obj_data(
                    "NVA MORTAR LINE",
                    "NVA Mortar Line",
                    grid=_grid,
                    position_cm=(68910.0, -7630.0, 3835.0),
                    radius_cm=6000.0,
                ),
            ],
            [],
            [],
        ),
    ),
    do_matrix_row_half_step=True,
)
LAYOUT_KHE_SANH_OFFENSIVE_ALLIES = HLLVLayout.convert_warfare_layout_to_offensive(
    LAYOUT_KHE_SANH_WARFARE,
    game_mode=HLLVGameMode.OFFENSIVE,
    attacking_team=HLLVTeam.ALLIES,
)
LAYOUT_KHE_SANH_OFFENSIVE_AXIS = HLLVLayout.convert_warfare_layout_to_offensive(
    LAYOUT_KHE_SANH_WARFARE,
    game_mode=HLLVGameMode.OFFENSIVE,
    attacking_team=HLLVTeam.AXIS,
)
LAYOUT_KHE_SANH_DOMINATION = LAYOUT_KHE_SANH_WARFARE
