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

    symbol: StringProperty(name="Symbol", description="Name of the exported data in C. Named after the object if empty")

    def draw_props(self, layout: UILayout):
        prop_split(layout, self, "path", "File")
        prop_split(layout, self, "symbol", "Symbol")


class ObjectExport:
    """An export that is declared on an object and writes a .c and .h file"""

    key: str
    label: str
    properties: type[ObjectExportProperties]

    def __init__(self, obj: Object):
        self.obj = obj
        self.props = self.get_props(obj)
        self.name = f"{obj.name} ({self.label})"

        self.symbol = self.get_symbol(obj)
        self.folder, self.filename = os.path.split(os.path.normpath(abspath("//" + self.get_path(obj))))
        for name in (self.filename, self.symbol):
            if name != toAlnum(name):
                raise PluginError(
                    f'{self.name}: "{name}" can only have letters, digits and underscores, and can\'t start with a digit.'
                )

    @classmethod
    def get_props(cls, obj: Object) -> ObjectExportProperties:
        return getattr(obj.z64_make_exports, cls.key)

    @classmethod
    def default_path(cls, obj: Object) -> str:
        return toAlnum(obj.name)

    @classmethod
    def default_symbol(cls, obj: Object) -> str:
        return toAlnum(obj.name)

    @classmethod
    def get_path(cls, obj: Object) -> str:
        return cls.get_props(obj).path or cls.default_path(obj)

    @classmethod
    def get_symbol(cls, obj: Object) -> str:
        return cls.get_props(obj).symbol or cls.default_symbol(obj)

    @classmethod
    def get_exported_symbols(cls, obj: Object) -> list[str]:
        """Returns the symbols C code would use. Usually just the one from ``get_symbol``"""
        return [cls.get_symbol(obj)]

    @classmethod
    def draw(cls, layout: UILayout, obj: Object):
        cls.get_props(obj).draw_props(layout)
        layout.label(text=f"Writes {cls.get_path(obj)}.c and .h", icon="INFO")
        for symbol in cls.get_exported_symbols(obj):
            layout.label(text=f"Symbol: {symbol}", icon="INFO")

    @classmethod
    def find(cls, context):
        return [cls(obj) for obj in context.scene.objects if obj.type == "MESH" and cls.get_props(obj).enabled]

    def outputs(self):
        return [os.path.join(self.folder, self.filename + ext) for ext in (".c", ".h")]

    def symbols(self):
        return self.get_exported_symbols(self.obj)

    def select(self):
        """Selects the object, showing it if needed. The exporters duplicate the selection, so it must be selectable"""
        self.obj.hide_viewport = self.obj.hide_select = False
        self.obj.hide_set(False)
        if not self.obj.visible_get():
            raise PluginError(f"{self.name}: the object is in a hidden or excluded collection.")
        selectSingleObject(self.obj)

    def transform(self):
        return Matrix.Scale(getOOTScale(self.obj.ootActorScale), 4)
