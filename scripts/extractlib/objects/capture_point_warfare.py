from typing import Any

from scripts.extractlib.loader import Model, Object, ObjectReference
from scripts.extractlib.objects.box_component import BoxComponent
from scripts.extractlib.objects.sphere_component import SphereComponent
from scripts.extractlib.structs.team import ETeam
from scripts.extractlib.types import String


class CapturePointWarfareProperties(Model):
    objective_name: String
    default_owner: ETeam | None = None
    soft_capture_point_shape: ObjectReference[Any]
    hard_capture_point_shape: ObjectReference[SphereComponent]
    linked_sectors_territories: list[int]

    def get_hard_capture_point_shape(self) -> SphereComponent:
        return self.hard_capture_point_shape.get(SphereComponent)

    def get_soft_capture_point_shape(self) -> BoxComponent:
        return self.soft_capture_point_shape.get(BoxComponent)


class CapturePointWarfare(Object[CapturePointWarfareProperties]):
    pass
