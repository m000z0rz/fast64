import os

from bpy.path import abspath
from bpy.props import BoolProperty, StringProperty
from bpy.types import Object, PropertyGroup, UILayout
from mathutils import Matrix

from ...utility import PluginError, prop_split, selectSingleObject, toAlnum
from ..utility import getOOTScale


class ObjectExportProperties(PropertyGroup):
    """Settings shared by the exports that write a .c and .h file from one object"""

    enabled: BoolProperty(name="Enabled", description="Export this when make builds the .blend")
    path: StringProperty(
        name="File",
        description="Output path without extension, relative to the .blend's folder. Named after the object if empty",
    )

    def draw_props(self, layout: UILayout, default_path: str):
        prop_split(layout, self, "path", "File")
        layout.label(text=f"Writes {self.path or default_path}.c and .h", icon="INFO")


class ObjectExport:
    """An export that is declared on an object and writes a .c and .h file"""

    key: str
    label: str
    properties: type[ObjectExportProperties]

    def __init__(self, obj: Object):
        self.obj = obj
        self.props = self.get_props(obj)
        self.name = f"{obj.name} ({self.label})"

        path = self.props.path or self.default_path(obj)
        self.folder, self.filename = os.path.split(os.path.normpath(abspath("//" + path)))
        if self.filename != toAlnum(self.filename):
            raise PluginError(f'{self.name}: "{self.filename}" can only have letters, digits and underscores.')

    @classmethod
    def get_props(cls, obj: Object) -> ObjectExportProperties:
        return getattr(obj.z64_make_exports, cls.key)

    @classmethod
    def default_path(cls, obj: Object) -> str:
        return toAlnum(obj.name)

    @classmethod
    def find(cls, context):
        return [cls(obj) for obj in context.scene.objects if obj.type == "MESH" and cls.get_props(obj).enabled]

    def outputs(self):
        return [os.path.join(self.folder, self.filename + ext) for ext in (".c", ".h")]

    def select(self):
        """Selects the object, showing it if needed. The exporters duplicate the selection, so it must be selectable"""
        self.obj.hide_viewport = self.obj.hide_select = False
        self.obj.hide_set(False)
        if not self.obj.visible_get():
            raise PluginError(f"{self.name}: the object is in a hidden or excluded collection.")
        selectSingleObject(self.obj)

    def transform(self):
        return Matrix.Scale(getOOTScale(self.obj.ootActorScale), 4)
