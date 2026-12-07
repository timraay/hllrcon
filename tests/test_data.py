import itertools
import json
from collections.abc import Generator
from typing import Annotated, NamedTuple

import pytest
from hllrcon.data import (
    GameModeScale,
    Grid,
    HLLFaction,
    HLLGameMode,
    HLLLayer,
    HLLLoadout,
    HLLLoadoutId,
    HLLMap,
    HLLRole,
    HLLTeam,
    HLLVehicle,
    HLLWeapon,
    TimeOfDay,
    Weather,
)
from hllrcon.data._utils import (
    IndexedBaseModel,
    IndexedBaseModelProxy,
    class_cached_property,
    model_sequence_serializer,
    model_serializer,
)
from hllrcon.data.factions import AnyFaction, HLLVFaction
from hllrcon.data.layouts import HLLLayout, Rectangle, Sphere
from hllrcon.data.loadouts import HLLVLoadoutItem
from hllrcon.data.maps import CardinalDirection, Orientation
from hllrcon.data.roles import AnyRole, HLLVRole
from hllrcon.data.weapons import AnyWeapon, HLLVWeapon
from pydantic import BaseModel


@pytest.fixture(autouse=True)
def reset_lookup_maps() -> Generator[None]:
    layer_lookup_map = HLLLayer._lookup_map.copy()
    map_lookup_map = HLLMap._lookup_map.copy()

    yield

    HLLLayer._lookup_map = layer_lookup_map
    HLLMap._lookup_map = map_lookup_map


class TestDataUtils:
    def test_indexed_model(self) -> None:
        class MyModel(IndexedBaseModel[int]):
            id: int
            name: str

        foo = MyModel(id=1, name="Foo")
        bar = MyModel(id=2, name="Bar")

        with pytest.raises(ValueError, match="already exists"):
            MyModel(id=2, name="Baz")

        assert MyModel.by_id(1) == foo
        assert MyModel.by_id(2) == bar

        with pytest.raises(ValueError, match="not found"):
            MyModel.by_id(3)

        assert MyModel.all() == [foo, bar]

    def test_indexed_model_str_and_repr(self) -> None:
        class MyModel(IndexedBaseModel[str]):
            id: str
            foo: str

        foo = MyModel(id="bar", foo="baz")

        expected = "MyModel(id='bar')"
        assert str(foo) == expected
        assert repr(foo) == expected

    def test_indexed_model_equality(self) -> None:
        class MyModel(IndexedBaseModel[int]):
            id: int
            name: str

        foo = MyModel(id=1, name="Foo")
        bar = MyModel(id=2, name="Bar")

        assert foo == foo  # noqa: PLR0124
        assert foo == 1
        assert foo != bar
        assert foo != 2
        assert foo != "Some other type"

    def test_indexed_model_hashable(self) -> None:
        class MyModel(IndexedBaseModel[int]):
            id: int
            name: str

        foo = MyModel(id=1, name="Foo")
        bar = MyModel(id=2, name="Bar")

        model_set = {foo, bar}
        assert foo in model_set
        assert bar in model_set
        assert MyModel.by_id(1) in model_set
        assert MyModel.by_id(2) in model_set
        assert MyModel(id=3, name="Baz") not in model_set

    def test_indexed_model_resolves_properties(self) -> None:
        class MyModel(IndexedBaseModel[int]):
            id: int

            @class_cached_property
            @classmethod
            def bar(cls) -> "MyModel":
                return cls(id=2)

        assert MyModel.bar.all() == [MyModel.bar]

    def test_resolve_class_cache_property(self) -> None:
        class MyModel(BaseModel, ignored_types=(class_cached_property,)):
            id: int

            @class_cached_property
            @classmethod
            def foo(cls) -> "MyModel":
                return cls(id=3)

        assert MyModel.foo is MyModel.foo
        assert MyModel.foo.id == 3

    def test_missing_id(self) -> None:
        with pytest.raises(TypeError, match=r"must define an 'id' field."):

            class MyModel(IndexedBaseModel[int]):
                name: str

    def test_indexed_model_proxy_ordering(self) -> None:
        class Foo(IndexedBaseModel[int]):
            id: int

        class Bar(IndexedBaseModel[int]):
            id: int

        foo1 = IndexedBaseModelProxy.from_model(Foo(id=1))
        foo2 = IndexedBaseModelProxy.from_model(Foo(id=2))
        bar1 = IndexedBaseModelProxy.from_model(Bar(id=1))
        bar2 = IndexedBaseModelProxy.from_model(Bar(id=2))

        assert sorted([foo1, foo2, bar1, bar2]) == [bar1, bar2, foo1, foo2]

    def test_json_serialization(self) -> None:
        class Foo(IndexedBaseModel[int]):
            id: int

        class Bar(IndexedBaseModel[int]):
            id: int
            foo: Annotated[
                Foo | None,
                model_serializer(int, optional=True),
            ]
            foos: Annotated[
                set[Foo] | None,
                model_sequence_serializer(int, optional=True),
            ]
            foos2: Annotated[
                list[Foo] | None,
                model_sequence_serializer(int, optional=True),
            ]
            foo_n: Annotated[
                Foo | None,
                model_serializer(int, optional=True),
            ] = None
            foos_n: Annotated[
                set[Foo] | None,
                model_sequence_serializer(int, optional=True),
            ] = None

        foo1 = Foo(id=1)
        foo2 = Foo(id=2)
        bar1 = Bar(id=1, foo=foo1, foos={foo2, foo1}, foos2=[foo2, foo1])

        json_data = bar1.model_dump_json()

        assert json.loads(json_data) == {
            "id": 1,
            "foo": {"type": "foo", "id": 1, "key": "1"},
            "foos": [
                {"type": "foo", "id": 1, "key": "1"},
                {"type": "foo", "id": 2, "key": "2"},
            ],
            "foos2": [
                {"type": "foo", "id": 2, "key": "2"},
                {"type": "foo", "id": 1, "key": "1"},
            ],
            "foo_n": None,
            "foos_n": None,
        }


class TestDataFactions:
    def test_faction_by_id(self) -> None:
        assert HLLFaction.by_id(0) == HLLFaction.GER
        assert HLLFaction.by_id(1) == HLLFaction.US
        assert HLLFaction.by_id(2) == HLLFaction.SOV
        assert HLLFaction.by_id(3) == HLLFaction.CW
        assert HLLFaction.by_id(4) == HLLFaction.DAK
        assert HLLFaction.by_id(5) == HLLFaction.B8A
        assert HLLFaction.by_id(6) == HLLFaction.CAN
        assert HLLFaction.by_id(7) is None

        with pytest.raises(ValueError, match="not found"):
            HLLFaction.by_id(8)

        assert HLLVFaction.by_id(0) is None
        assert HLLVFaction.by_id(1) == HLLVFaction.US
        assert HLLVFaction.by_id(6) == HLLVFaction.NVA
        assert HLLVFaction.by_id(8) is None

        with pytest.raises(ValueError, match="not found"):
            HLLVFaction.by_id(2)
        with pytest.raises(ValueError, match="not found"):
            HLLVFaction.by_id(7)

        assert None not in HLLFaction.all()

    class FactionProperties(NamedTuple):
        faction: AnyFaction
        is_allied: bool
        is_axis: bool

    @pytest.mark.parametrize(
        "properties",
        [
            FactionProperties(HLLFaction.GER, False, True),
            FactionProperties(HLLFaction.US, True, False),
            FactionProperties(HLLFaction.SOV, True, False),
            FactionProperties(HLLFaction.CW, True, False),
            FactionProperties(HLLFaction.DAK, False, True),
            FactionProperties(HLLFaction.B8A, True, False),
            FactionProperties(HLLVFaction.US, True, False),
            FactionProperties(HLLVFaction.NVA, False, True),
        ],
    )
    def test_faction_properties(self, properties: FactionProperties) -> None:
        assert properties.faction.is_allied is properties.is_allied
        assert properties.faction.is_axis is properties.is_axis


class TestDataGameModes:
    def test_game_mode_by_id(self) -> None:
        assert HLLGameMode.by_id("warfare") == HLLGameMode.WARFARE
        assert HLLGameMode.by_id("offensive") == HLLGameMode.OFFENSIVE
        assert HLLGameMode.by_id("skirmish") == HLLGameMode.SKIRMISH

        assert HLLGameMode.by_id("wArFaRe") == HLLGameMode.WARFARE

        with pytest.raises(ValueError, match="not found"):
            HLLGameMode.by_id("invalid_mode")

    def test_game_mode_scale(self) -> None:
        large = HLLGameMode(id="large", scale=GameModeScale.LARGE)
        small = HLLGameMode(id="small", scale=GameModeScale.SMALL)

        assert large.is_large()
        assert not large.is_small()

        assert not small.is_large()
        assert small.is_small()


class TestDataLayers:
    def test_layer_by_id(self) -> None:
        assert (
            HLLLayer.by_id("DRL_S_1944_Day_P_Skirmish") == HLLLayer.DRIEL_SKIRMISH_DAY
        )
        assert (
            HLLLayer.by_id("drl_s_1944_day_p_skirmish") == HLLLayer.DRIEL_SKIRMISH_DAY
        )

        with pytest.raises(ValueError, match="not parse"):
            HLLLayer.by_id("Not a layer", strict=False)

        with pytest.raises(ValueError, match="not found"):
            HLLLayer.by_id("Not a layer", strict=True)

    def test_layer_str(self) -> None:
        layer = HLLLayer.DRIEL_SKIRMISH_DAY
        assert str(layer) == layer.id

    def test_layer_repr(self) -> None:
        layer = HLLLayer.DRIEL_SKIRMISH_DAY
        expected_repr = "HLLLayer(id='DRL_S_1944_Day_P_Skirmish')"
        assert repr(layer) == expected_repr

    def test_layer_equality(self) -> None:
        layer = HLLLayer.DRIEL_SKIRMISH_DAY
        assert layer == layer  # noqa: PLR0124
        assert layer == layer.id.upper()
        assert layer != HLLLayer.DRIEL_SKIRMISH_DAWN
        assert layer != "Some other layer"
        assert layer != 12345

    def test_layer_hash(self) -> None:
        layer = HLLLayer.DRIEL_SKIRMISH_DAY
        assert hash(layer) == hash(layer.id.lower())
        assert hash(layer) != hash(HLLLayer.DRIEL_SKIRMISH_DAWN)

    @pytest.mark.parametrize(
        ("layer", "name"),
        [
            (HLLLayer.DRIEL_SKIRMISH_DAY, "Driel Skirmish"),
            (HLLLayer.DRIEL_OFFENSIVE_CW_DAY, "Driel Off. CW"),
            (HLLLayer.MORTAIN_OFFENSIVE_GER_OVERCAST, "Mortain Off. GER (Overcast)"),
            (HLLLayer.STMARIEDUMONT_SKIRMISH_RAIN, "St. Marie Du Mont Skirmish (Rain)"),
            (HLLLayer.ELALAMEIN_WARFARE_DUSK, "El Alamein Warfare (Dusk)"),
            (
                HLLLayer.ELSENBORNRIDGE_OFFENSIVE_US_DAWN,
                "Elsenborn Ridge Off. US (Dawn, Snow)",
            ),
        ],
    )
    def test_layer_pretty_name(self, layer: HLLLayer, name: str) -> None:
        assert layer.pretty_name == name

    def test_layer_pretty_name_missing_attacking_team(self) -> None:
        map_ = HLLMap.KHARKOV
        game_mode = HLLGameMode.OFFENSIVE
        grid = Grid.large(map_.orientation)
        layer = HLLLayer(
            id="test_layer",
            map=map_,
            game_mode=game_mode,
            time_of_day=TimeOfDay.DAY,
            weather=Weather.OVERCAST,
            attacking_team=None,
            layout=HLLLayout(
                grid=grid,
                position_cm=(0, 0),
                size_cm=grid.size_cm,
                map=map_,
                game_mode=game_mode,
                sectors=[],
            ),
        )
        assert layer.pretty_name == "Kharkov Off. (Overcast)"

    def test_layer_attackers(self) -> None:
        layer1 = HLLLayer.KURSK_OFFENSIVE_SOV_DAY
        assert layer1.attacking_team == HLLTeam.ALLIES
        assert layer1.defending_team == HLLTeam.AXIS
        assert layer1.attacking_faction == HLLFaction.SOV
        assert layer1.defending_faction == HLLFaction.GER

        layer2 = HLLLayer.KURSK_OFFENSIVE_GER_DAY
        assert layer2.attacking_team == HLLTeam.AXIS
        assert layer2.defending_team == HLLTeam.ALLIES
        assert layer2.attacking_faction == HLLFaction.GER
        assert layer2.defending_faction == HLLFaction.SOV

        layer3 = HLLLayer.KURSK_WARFARE_DAY
        assert layer3.attacking_team is None
        assert layer3.defending_team is None
        assert layer3.attacking_faction is None
        assert layer3.defending_faction is None

    def test_layer_props(self) -> None:
        layer = HLLLayer.KURSK_OFFENSIVE_GER_DAY
        assert layer.grid is layer.layout.grid
        assert layer.sectors is layer.layout.sectors

    def test_layer_parse_id_small(self) -> None:
        layer = HLLLayer.by_id("FOO_S_1942_Rain_P_Skirmish", strict=False)
        assert layer.map.id == "FOO"
        assert layer.map.tag == "FOO"
        assert layer.map.name == "Foo"
        assert layer.game_mode == HLLGameMode.SKIRMISH
        assert layer.time_of_day == TimeOfDay.DAY
        assert layer.weather == Weather.RAIN
        assert layer.attacking_faction is None

    def test_layer_parse_id_large(self) -> None:
        layer = HLLLayer.by_id("FOO_L_1942_OffensiveCW_Morning", strict=False)
        assert layer.map.id == "FOO"
        assert layer.map.tag == "FOO"
        assert layer.map.name == "Foo"
        assert layer.game_mode == HLLGameMode.OFFENSIVE
        assert layer.time_of_day == TimeOfDay.DAWN
        assert layer.weather == Weather.CLEAR
        assert layer.attacking_faction == HLLFaction.CW

    def test_layer_parse_id_legacy(self) -> None:
        layer = HLLLayer.by_id("foo_warfare_night", strict=False)
        assert layer.map.id == "foo"
        assert layer.map.tag == "FOO"
        assert layer.map.name == "Foo"
        assert layer.game_mode == HLLGameMode.WARFARE
        assert layer.time_of_day == TimeOfDay.NIGHT
        assert layer.weather == Weather.CLEAR
        assert layer.attacking_faction is None

    def test_layer_parse_id_legacy_offensive(self) -> None:
        layer = HLLLayer.by_id("foo_offensive_ger", strict=False)
        assert layer.map.id == "foo"
        assert layer.map.tag == "FOO"
        assert layer.map.name == "Foo"
        assert layer.game_mode == HLLGameMode.OFFENSIVE
        assert layer.time_of_day == TimeOfDay.DAY
        assert layer.weather == Weather.CLEAR
        assert layer.attacking_faction == HLLFaction.GER

    def test_layer_parse_id_unknown_game_mode(self) -> None:
        with pytest.raises(ValueError, match="not parse"):
            HLLLayer.by_id("foy_notamode", strict=False)

    def test_layer_can_parse_known_layers(self) -> None:
        all_layers = HLLLayer.all()
        HLLLayer._lookup_map.clear()

        for layer in all_layers:
            HLLMap._lookup_map.clear()
            HLLLayer._parse_id(layer.id)

    def test_layer_field_serializers(self) -> None:
        layer = HLLLayer.KURSK_OFFENSIVE_GER_DAY
        exclude = {
            "layout",
        }
        assert json.loads(layer.model_dump_json(exclude=exclude)) == {
            **layer.model_dump(exclude=exclude),
            "map": {
                "type": "map",
                "id": "kursk",
                "key": "kursk",
            },
            "game_mode": {
                "type": "game_mode",
                "id": "offensive",
                "key": "offensive",
            },
            "time_of_day": "Day",
            "weather": "Clear",
            "attacking_team": {"type": "team", "id": 2, "key": "2"},
            "attacking_faction": {"type": "faction", "id": 0, "key": "0"},
            "defending_team": {"type": "team", "id": 1, "key": "1"},
            "defending_faction": {"type": "faction", "id": 2, "key": "2"},
        }


class TestDataLayouts:
    def test_grid(self) -> None:
        grid = Grid(
            cell_size_cm=(40000, 40000),
            offset_cm=(1000, 0),
            size=(5, 3),
        )

        assert grid.offset == (1000 / 40000, 0)
        assert grid.size_cm == (5 * 40000, 3 * 40000)

    def test_grid_to_world(self) -> None:
        grid = Grid(
            cell_size_cm=(40000, 40000),
            offset_cm=(1000, 0),
            size=(5, 3),
        )

        assert grid.grid_to_world_space((0, 0)) == (1000, 0)
        assert grid.grid_to_world_space((1, 2)) == (41000, 80000)
        assert grid.grid_to_world_space((1, 1.5)) == (41000, 60000)
        assert grid.grid_to_world_space((-1, -2)) == (-39000, -80000)

    def test_world_to_grid(self) -> None:
        grid = Grid(
            cell_size_cm=(40000, 40000),
            offset_cm=(1000, 0),
            size=(5, 3),
        )

        assert grid.world_to_grid_space((1000, 0)) == (0, 0)
        assert grid.world_to_grid_space((41000, 80000)) == (1, 2)
        assert grid.world_to_grid_space((41000, 60000)) == (1, 1.5)
        assert grid.world_to_grid_space((-39000, -80000)) == (-1, -2)

    def test_layout_area(self) -> None:
        layout = HLLLayer.TOBRUK_WARFARE_DAY.layout
        assert layout.sectors[0].position_cm == (-80000, 0)
        assert layout.sectors[0].bounds_cm == (
            (-100000, -60000),
            (-60000, 60000),
        )

        layout = HLLLayer.PURPLEHEARTLANE_SKIRMISH_RAIN.layout
        assert layout.sectors[0].position_cm == (0, -55705.6)
        assert layout.sectors[0].bounds_cm == (
            (-55705.6, -69632),
            (55705.6, -41779.2),
        )

    def test_sphere_is_inside(self) -> None:
        shape = Sphere(
            grid=Grid.large(Orientation.HORIZONTAL),
            position_cm=(10, 0, 0),
            radius_cm=10,
        )

        assert shape.position == (10 / 40000, 0)
        assert shape.radius == 10 / 40000

        assert shape.is_inside((10, 0, 0))
        assert shape.is_inside((20, 0, 0))
        assert shape.is_inside((10, 10, 0))
        assert not shape.is_inside((-1, 0, 0))
        assert not shape.is_inside((10, 10, 10))
        assert shape.is_inside((10, 10))

    def test_rectangle_is_inside(self) -> None:
        shape = Rectangle(
            grid=Grid.large(Orientation.HORIZONTAL),
            position_cm=(10, 0),
            size_cm=(20, 20),
        )

        assert shape.position == (10 / 40000, 0)
        assert shape.size == (20 / 40000, 20 / 40000)
        assert shape.bounds == ((0, -10 / 40000), (20 / 40000, 10 / 40000))

        assert shape.is_inside((10, 0))
        assert shape.is_inside((20, 0))
        assert shape.is_inside((10, 10))
        assert shape.is_inside((10, 10, 9999))
        assert not shape.is_inside((-1, 0))

    def test_capture_zone_is_inside(self) -> None:
        layout = HLLLayer.MORTAIN_WARFARE_DAY.layout
        objective = layout.sectors[2].objectives[2]
        zone = objective.soft_capture_zone

        assert objective.id == "U.S. SOUTHERN ROADBLOCK"
        assert zone.shape.position_cm == (0, 40000)

        assert zone.is_inside((0, 40000))
        assert zone.is_inside((-19000, 21000))
        assert zone.is_inside((19000, 21000))
        assert zone.is_inside((19000, 59000))
        assert zone.is_inside((-19000, 59000))

        assert not zone.is_inside((0, 0))
        assert not zone.is_inside((-21000, 40000))

    def test_sector_is_inside(self) -> None:
        sector = HLLLayer.KHARKOV_WARFARE_DAY.sectors[2]

        assert sector.is_inside((0, 0))
        assert sector.is_inside((0, 19000))
        assert not sector.is_inside((0, 21000))
        assert sector.is_inside((59000, 19000))
        assert not sector.is_inside((61000, 19000))


class TestDataMaps:
    def test_map_by_id(self) -> None:
        assert HLLMap.by_id("kharkov") == HLLMap.KHARKOV
        assert HLLMap.by_id("driel") == HLLMap.DRIEL
        assert HLLMap.by_id("elalamein") == HLLMap.EL_ALAMEIN
        assert HLLMap.by_id("mortain") == HLLMap.MORTAIN
        assert HLLMap.by_id("elsenbornridge") == HLLMap.ELSENBORN_RIDGE

        assert HLLMap.by_id("kHaRkOv") == HLLMap.KHARKOV

        with pytest.raises(ValueError, match="not found"):
            HLLMap.by_id("invalid_map")

    def test_map_str(self) -> None:
        map_ = HLLMap.KHARKOV
        assert str(map_) == map_.id

    def test_map_repr(self) -> None:
        map_ = HLLMap.KHARKOV
        expected_repr = "HLLMap(id='kharkov')"
        assert repr(map_) == expected_repr

    def test_map_equality(self) -> None:
        map_ = HLLMap.KHARKOV
        assert map_ == map_  # noqa: PLR0124
        assert map_ == map_.id.lower()
        assert map_ != HLLMap.DRIEL
        assert map_ != "Some other map"
        assert map_ != 12345

    def test_map_hash(self) -> None:
        map_ = HLLMap.KHARKOV
        assert hash(map_) == hash(map_.id.lower())
        assert hash(map_) != hash(HLLMap.DRIEL)

    @pytest.mark.parametrize(
        ("allies_direction", "axis_direction", "orientation", "is_mirrored"),
        [
            (
                CardinalDirection.LEFT_TO_RIGHT,
                CardinalDirection.RIGHT_TO_LEFT,
                Orientation.HORIZONTAL,
                False,
            ),
            (
                CardinalDirection.RIGHT_TO_LEFT,
                CardinalDirection.LEFT_TO_RIGHT,
                Orientation.HORIZONTAL,
                True,
            ),
            (
                CardinalDirection.TOP_TO_BOTTOM,
                CardinalDirection.BOTTOM_TO_TOP,
                Orientation.VERTICAL,
                False,
            ),
            (
                CardinalDirection.BOTTOM_TO_TOP,
                CardinalDirection.TOP_TO_BOTTOM,
                Orientation.VERTICAL,
                True,
            ),
        ],
    )
    def test_map_axis_direction(
        self,
        allies_direction: CardinalDirection,
        axis_direction: CardinalDirection,
        orientation: Orientation,
        is_mirrored: bool,
    ) -> None:
        map_ = HLLMap(
            id="foo",
            name="Foo",
            tag="FOO",
            year=1944,
            pretty_name="Foo",
            short_name="FOO",
            allies=HLLFaction.US,
            axis=HLLFaction.GER,
            allies_direction=allies_direction,
        )
        assert map_.axis_direction == axis_direction
        assert map_.orientation == orientation
        assert map_.is_mirrored == is_mirrored


class TestDataTeams:
    def test_team_by_id(self) -> None:
        assert HLLTeam.by_id(1) == HLLTeam.ALLIES
        assert HLLTeam.by_id(2) == HLLTeam.AXIS

        with pytest.raises(ValueError, match="not found"):
            HLLTeam.by_id(3)


class TestDataRoles:
    def test_role_by_id(self) -> None:
        assert HLLRole.by_id(0) == HLLRole.RIFLEMAN
        assert HLLRole.by_id(1) == HLLRole.ASSAULT
        assert HLLRole.by_id(2) == HLLRole.AUTOMATIC_RIFLEMAN
        assert HLLRole.by_id(3) == HLLRole.MEDIC
        assert HLLRole.by_id(4) == HLLRole.SPOTTER
        assert HLLRole.by_id(5) == HLLRole.SUPPORT
        assert HLLRole.by_id(6) == HLLRole.MACHINE_GUNNER
        assert HLLRole.by_id(7) == HLLRole.ANTI_TANK
        assert HLLRole.by_id(8) == HLLRole.ENGINEER
        assert HLLRole.by_id(9) == HLLRole.OFFICER
        assert HLLRole.by_id(10) == HLLRole.SNIPER
        assert HLLRole.by_id(11) == HLLRole.CREWMAN
        assert HLLRole.by_id(12) == HLLRole.TANK_COMMANDER
        assert HLLRole.by_id(13) == HLLRole.COMMANDER

        with pytest.raises(ValueError, match="not found"):
            HLLTeam.by_id(14)

    class RoleProperties(NamedTuple):
        roles: list[AnyRole]
        is_infantry: bool
        is_tanker: bool
        is_artillery: bool
        is_mortar: bool
        is_recon: bool
        is_helicopter: bool
        is_squad_leader: bool

    @pytest.mark.parametrize(
        "properties",
        [
            RoleProperties(
                [
                    HLLRole.RIFLEMAN,
                    HLLRole.ASSAULT,
                    HLLRole.AUTOMATIC_RIFLEMAN,
                    HLLRole.MEDIC,
                    HLLRole.SUPPORT,
                    HLLRole.MACHINE_GUNNER,
                    HLLRole.ANTI_TANK,
                    HLLRole.ENGINEER,
                    HLLVRole.RIFLEMAN,
                    HLLVRole.MEDIC,
                    HLLVRole.SPECIALIST,
                    HLLVRole.MACHINE_GUNNER,
                    HLLVRole.GRENADIER,
                    HLLVRole.ENGINEER,
                ],
                is_infantry=True,
                is_tanker=False,
                is_artillery=False,
                is_mortar=False,
                is_recon=False,
                is_helicopter=False,
                is_squad_leader=False,
            ),
            RoleProperties(
                [
                    HLLRole.SPOTTER,
                    HLLVRole.SPOTTER,
                ],
                is_infantry=False,
                is_tanker=False,
                is_artillery=False,
                is_mortar=False,
                is_recon=True,
                is_helicopter=False,
                is_squad_leader=True,
            ),
            RoleProperties(
                [
                    HLLRole.OFFICER,
                    HLLVRole.SQUAD_LEADER,
                ],
                is_infantry=True,
                is_tanker=False,
                is_artillery=False,
                is_mortar=False,
                is_recon=False,
                is_helicopter=False,
                is_squad_leader=True,
            ),
            RoleProperties(
                [
                    HLLRole.SNIPER,
                    HLLVRole.SNIPER,
                ],
                is_infantry=False,
                is_tanker=False,
                is_artillery=False,
                is_mortar=False,
                is_recon=True,
                is_helicopter=False,
                is_squad_leader=False,
            ),
            RoleProperties(
                [
                    HLLRole.CREWMAN,
                    HLLVRole.CREWMAN,
                ],
                is_infantry=False,
                is_tanker=True,
                is_artillery=False,
                is_mortar=False,
                is_recon=False,
                is_helicopter=False,
                is_squad_leader=False,
            ),
            RoleProperties(
                [
                    HLLRole.TANK_COMMANDER,
                    HLLVRole.TANK_COMMANDER,
                ],
                is_infantry=False,
                is_tanker=True,
                is_artillery=False,
                is_mortar=False,
                is_recon=False,
                is_helicopter=False,
                is_squad_leader=True,
            ),
            RoleProperties(
                [
                    HLLRole.COMMANDER,
                    HLLVRole.COMMANDER,
                ],
                is_infantry=False,
                is_tanker=False,
                is_artillery=False,
                is_mortar=False,
                is_recon=False,
                is_helicopter=False,
                is_squad_leader=True,
            ),
            RoleProperties(
                [
                    HLLRole.ARTILLERY_OBSERVER,
                ],
                is_infantry=False,
                is_tanker=False,
                is_artillery=True,
                is_mortar=False,
                is_recon=False,
                is_helicopter=False,
                is_squad_leader=True,
            ),
            RoleProperties(
                [
                    HLLRole.OPERATOR,
                    HLLRole.GUNNER,
                ],
                is_infantry=False,
                is_tanker=False,
                is_artillery=True,
                is_mortar=False,
                is_recon=False,
                is_helicopter=False,
                is_squad_leader=False,
            ),
            RoleProperties(
                [
                    HLLVRole.OBSERVER,
                ],
                is_infantry=False,
                is_tanker=False,
                is_artillery=False,
                is_mortar=True,
                is_recon=False,
                is_helicopter=False,
                is_squad_leader=True,
            ),
            RoleProperties(
                [
                    HLLVRole.SUPPORT,
                    HLLVRole.GUNNER,
                ],
                is_infantry=False,
                is_tanker=False,
                is_artillery=False,
                is_mortar=True,
                is_recon=False,
                is_helicopter=False,
                is_squad_leader=False,
            ),
            RoleProperties(
                [
                    HLLVRole.LOGISTICS_OFFICER,
                ],
                is_infantry=False,
                is_tanker=False,
                is_artillery=False,
                is_mortar=False,
                is_recon=False,
                is_helicopter=True,
                is_squad_leader=True,
            ),
            RoleProperties(
                [
                    HLLVRole.PILOT,
                ],
                is_infantry=False,
                is_tanker=False,
                is_artillery=False,
                is_mortar=False,
                is_recon=False,
                is_helicopter=True,
                is_squad_leader=False,
            ),
        ],
    )
    def test_role_properties(self, properties: RoleProperties) -> None:
        for role in properties.roles:
            assert role.is_infantry is properties.is_infantry
            assert role.is_tanker is properties.is_tanker
            assert role.is_artillery is properties.is_artillery
            assert role.is_mortar is properties.is_mortar
            assert role.is_recon is properties.is_recon
            assert role.is_helicopter is properties.is_helicopter
            assert role.is_squad_leader is properties.is_squad_leader

    def test_role_hllv_get_available_capacity(self) -> None:
        role = HLLVRole.SNIPER

        assert role.get_available_capacity(0).max_weight == 6
        assert role.get_available_capacity(1).max_weight == 6
        assert role.get_available_capacity(10).max_weight == 15
        assert role.get_available_capacity(11).max_weight == 15

    def test_role_hllv_get_available_items(self) -> None:
        role = HLLVRole.SNIPER
        faction = HLLVFaction.US

        l1_items = {
            HLLVLoadoutItem.M40,
            HLLVLoadoutItem.WFL_USHAMMER,
            HLLVLoadoutItem.M18_SMOKE,
            HLLVLoadoutItem.M61,
            HLLVLoadoutItem.WFL_TNT,
            HLLVLoadoutItem.WFL_USBANDAGE,
            HLLVLoadoutItem.M3_KNIFE,
            HLLVLoadoutItem._1911A1,
        }

        l10_items = l1_items | {
            HLLVLoadoutItem.M18_SMOKEX2,
            HLLVLoadoutItem.M61X2,
            HLLVLoadoutItem.M18_CLAYMORE,
            HLLVLoadoutItem.M18_SMOKEX3,
            HLLVLoadoutItem.M61X3,
            HLLVLoadoutItem.M18_CLAYMOREX2,
            HLLVLoadoutItem.MODEL_77E_SHOTGUN,
            HLLVLoadoutItem.WFL_M1A1_THOMPSON,
            HLLVLoadoutItem.M14_SCOPED,
        }

        assert role.get_available_items(0, faction) == l1_items
        assert role.get_available_items(1, faction) == l1_items
        assert role.get_available_items(10, faction) == l10_items
        assert role.get_available_items(11, faction) == l10_items

        l1_weapons = {item.weapon for item in l1_items}
        l10_weapons = {item.weapon for item in l10_items}

        assert role.get_available_weapons(0, faction) == l1_weapons
        assert role.get_available_weapons(1, faction) == l1_weapons
        assert role.get_available_weapons(10, faction) == l10_weapons
        assert role.get_available_weapons(11, faction) == l10_weapons

    @pytest.mark.parametrize("role", HLLVRole.all())
    def test_role_hllv_progression_incremental(self, role: HLLVRole) -> None:
        assert len(role.progression) == 10

        for i, progression in enumerate(role.progression):
            assert progression.level == i + 1

        for prev, curr in itertools.pairwise(role.progression):
            assert prev.max_weight <= curr.max_weight
            assert not (
                prev.secondary_slot_unlocked and not curr.secondary_slot_unlocked
            )
            assert not (prev.extra_ammo_unlocked and not curr.extra_ammo_unlocked)
            assert prev.lethal_slots <= curr.lethal_slots
            assert prev.utility_slots <= curr.utility_slots

            prev_items = role.get_available_items(prev.level, HLLVFaction.US)
            curr_items = role.get_available_items(curr.level, HLLVFaction.US)
            assert prev_items <= curr_items


class TestDataWeapons:
    def test_weapon_by_id(self) -> None:
        assert HLLWeapon.by_id("M1 GARAND") == HLLWeapon.M1_GARAND
        assert HLLWeapon.by_id("MP40") == HLLWeapon.MP40
        assert (
            HLLWeapon.by_id("COAXIAL M1919 [Sherman M4A3E2]")
            == HLLWeapon.V_COAXIAL_M1919__SHERMAN_M4A3E2
        )

        with pytest.raises(ValueError, match="not found"):
            HLLWeapon.by_id("invalid_weapon")

        with pytest.raises(ValueError, match="not found"):
            HLLWeapon.by_id("m1 garand")

    def test_weapon_resolve_vehicle(self) -> None:
        weapon: AnyWeapon

        for weapon in HLLWeapon.all():
            weapon.vehicle  # noqa: B018

        for weapon in HLLVWeapon.all():
            weapon.vehicle  # noqa: B018

    def test_weapon_is_lethal(self) -> None:
        assert HLLWeapon.M1_GARAND.is_lethal
        assert HLLWeapon.MK2_GRENADE.is_lethal
        assert HLLWeapon.V_COAXIAL_M1919__SHERMAN_M4A3E2.is_lethal
        assert not HLLWeapon.M18_SMOKE_GRENADE.is_lethal
        assert not HLLWeapon.WESTINGHOUSE_M3_6_30.is_lethal
        assert not HLLWeapon.WRENCH.is_lethal


class TestDataVehicles:
    def test_vehicle_by_id(self) -> None:
        assert HLLVehicle.by_id("Sherman M4A3E2") == HLLVehicle.SHERMAN_M4A3E2
        assert HLLVehicle.by_id("sFH 18") == HLLVehicle.SFH_18

        with pytest.raises(ValueError, match="not found"):
            HLLVehicle.by_id("invalid_vehicle")

        with pytest.raises(ValueError, match="not found"):
            HLLVehicle.by_id("sherman m4a3e2")

    class VehicleProperties(NamedTuple):
        vehicle: HLLVehicle
        is_truck: bool
        is_tank: bool
        is_artilerry: bool
        is_emplacement: bool

    @pytest.mark.parametrize(
        "properties",
        [
            VehicleProperties(HLLVehicle.BA_10, False, True, False, False),
            VehicleProperties(HLLVehicle.BEDFORD_OYD_SUPPLY, True, False, False, False),
            VehicleProperties(
                HLLVehicle.BEDFORD_OYD_TRANSPORT,
                True,
                False,
                False,
                False,
            ),
            VehicleProperties(HLLVehicle.M1938_M_30, False, False, True, True),
            VehicleProperties(HLLVehicle.KV_2, False, False, True, False),
        ],
    )
    def test_vehicle_properties(self, properties: VehicleProperties) -> None:
        assert properties.vehicle.is_truck is properties.is_truck
        assert properties.vehicle.is_tank is properties.is_tank
        assert properties.vehicle.is_artillery is properties.is_artilerry
        assert properties.vehicle.is_emplacement is properties.is_emplacement


class TestDataLoadouts:
    def test_loadout_by_id(self) -> None:
        assert (
            HLLLoadout.by_id(HLLLoadoutId(HLLFaction.US.id, HLLRole.OFFICER.id, "NCO"))
            == HLLLoadout.US_OFFICER_NCO
        )
        assert (
            HLLLoadout.by_id(
                HLLLoadoutId(HLLFaction.CW.id, HLLRole.RIFLEMAN.id, "Standard Issue"),
            )
            == HLLLoadout.CW_RIFLEMAN_STANDARD_ISSUE
        )

        assert (
            HLLLoadout.by_id(
                HLLLoadoutId(HLLFaction.CW.id, HLLRole.RIFLEMAN.id, "sTaNdArD iSsUe"),
            )
            == HLLLoadout.CW_RIFLEMAN_STANDARD_ISSUE
        )

        with pytest.raises(ValueError, match="not found"):
            HLLLoadout.by_id(
                HLLLoadoutId(HLLFaction.US.id, HLLRole.RIFLEMAN.id, "invalid_loadout"),
            )
        with pytest.raises(ValueError, match="not found"):
            HLLLoadout.by_id(HLLLoadoutId(HLLFaction.US.id, 69, "Standard Issue"))

    def test_loadout_by_name(self) -> None:
        assert (
            HLLLoadout.by_name(HLLFaction.US, HLLRole.OFFICER, "NCO")
            == HLLLoadout.US_OFFICER_NCO
        )
        assert (
            HLLLoadout.by_name(HLLFaction.CW, HLLRole.RIFLEMAN, "Standard Issue")
            == HLLLoadout.CW_RIFLEMAN_STANDARD_ISSUE
        )

        assert (
            HLLLoadout.by_name(HLLFaction.CW, HLLRole.RIFLEMAN, "sTaNdArD iSsUe")
            == HLLLoadout.CW_RIFLEMAN_STANDARD_ISSUE
        )

        with pytest.raises(ValueError, match="not found"):
            HLLLoadout.by_name(HLLFaction.US, HLLRole.RIFLEMAN, "invalid_loadout")


class TestDataLoadoutItems:
    def test_loadoutitem_calculate_weight(self) -> None:
        loadout = HLLVLoadoutItem.RPG2
        # Base is weight 5 with 2 ammo. Each rocket adds 3 weight.
        assert loadout.calculate_weight(1) == 5
        assert loadout.calculate_weight(2) == 5
        assert loadout.calculate_weight(3) == 8

    def test_loadoutitem_field_serializers(self) -> None:
        loadout = HLLVLoadoutItem.M40
        assert json.loads(loadout.model_dump_json()) == {
            **loadout.model_dump(),
            "faction": {
                "type": "faction",
                "id": 1,
                "key": "1",
            },
            "weapon": {
                "type": "weapon",
                "id": "M40",
                "key": "M40",
            },
            "level_requirements": [
                {
                    "role": {
                        "type": "role",
                        "id": 10,
                        "key": "10",
                    },
                    "level": 0,
                },
            ],
        }
