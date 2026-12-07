from scripts.extractlib.loader import Model, Object
from scripts.extractlib.structs.vec3 import Vec3


class BoxComponentProperties(Model):
    box_extent: Vec3
    relative_location: Vec3 = Vec3(x=0, y=0, z=0)


class BoxComponent(Object[BoxComponentProperties]):
    pass
