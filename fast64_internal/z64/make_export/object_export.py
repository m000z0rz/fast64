import os

from bpy.path import abspath
from bpy.props import BoolProperty, StringProperty
from bpy.types import Object, PropertyGroup, UILayout
from mathutils import Matrix

from ...utility import PluginError, prop_split, selectSingleObject, toAlnum
from ..utility import getOOTScale


class ObjectExportProperties(PropertyGroup):
    """Settings shared by every export that is declared on an object"""

    enabled: BoolProperty(name="Enabled", description="Export this when make builds the .blend")
    path: StringProperty(
        name="File",
        description="Output path without extension, relative to the .blend's folder. Named after the object if empty",
    )

    def draw_props(self, layout: UILayout):
        prop_split(layout, self, "path", "File")


class ObjectExport:
    """An export that is declared on an object"""

    key: str
    label: str
    properties: type[ObjectExportProperties]
    object_type: str
    extensions: tuple[str, ...]

    def __init__(self, obj: Object):
        self.obj = obj
        self.props = self.get_props(obj)
        self.name = f"{obj.name} ({self.label})"
        self.set_output(self.get_path(obj))

    def set_output(self, path: str):
        """Sets where to write from a path without extension, relative to the .blend"""
        self.folder, self.filename = os.path.split(os.path.normpath(abspath("//" + path)))
        self.check_name(self.filename)

    def check_name(self, name: str):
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
    def get_path(cls, obj: Object) -> str:
        return cls.get_props(obj).path or cls.default_path(obj)

    @classmethod
    def draw_panel(cls, layout: UILayout, obj: Object):
        """Draws everything about this type of export on an object"""
        props = cls.get_props(obj)
        box = layout.box().column()
        box.prop(props, "enabled", text=cls.label)
        if props.enabled:
            cls.draw(box, obj)

    @classmethod
    def draw(cls, layout: UILayout, obj: Object):
        cls.get_props(obj).draw_props(layout)
        layout.label(text=f"Writes {cls.get_path(obj)}{' and '.join(cls.extensions)}", icon="INFO")

    @classmethod
    def find(cls, context):
        return [cls(obj) for obj in context.scene.objects if obj.type == cls.object_type and cls.get_props(obj).enabled]

    def outputs(self):
        return [os.path.join(self.folder, self.filename + ext) for ext in self.extensions]

    def symbols(self):
        return []


class MeshExportProperties(ObjectExportProperties):
    """Settings shared by the exports that write C from a mesh object"""

    symbol: StringProperty(name="Symbol", description="Name of the exported data in C. Named after the object if empty")

    def draw_props(self, layout: UILayout):
        super().draw_props(layout)
        prop_split(layout, self, "symbol", "Symbol")


class MeshExport(ObjectExport):
    """An export that writes a .c and .h file from a mesh object"""

    object_type = "MESH"
    extensions = (".c", ".h")

    def __init__(self, obj: Object):
        super().__init__(obj)
        self.symbol = self.get_symbol(obj)
        self.check_name(self.symbol)

    @classmethod
    def default_symbol(cls, obj: Object) -> str:
        return toAlnum(obj.name)

    @classmethod
    def get_symbol(cls, obj: Object) -> str:
        return cls.get_props(obj).symbol or cls.default_symbol(obj)

    @classmethod
    def get_exported_symbols(cls, obj: Object) -> list[str]:
        """Returns the symbols C code would use. Usually just the one from ``get_symbol``"""
        return [cls.get_symbol(obj)]

    @classmethod
    def draw(cls, layout: UILayout, obj: Object):
        super().draw(layout, obj)
        for symbol in cls.get_exported_symbols(obj):
            layout.label(text=f"Symbol: {symbol}", icon="INFO")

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
