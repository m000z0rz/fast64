from types import SimpleNamespace

from bpy.props import BoolProperty
from bpy.types import Object, UILayout

from ...utility import toAlnum
from ..exporter.collision import CollisionHeader
from .object_export import ObjectExport, ObjectExportProperties


class Z64_MakeCollisionProperties(ObjectExportProperties):
    include_children: BoolProperty(name="Include Child Objects", default=True)

    def draw_props(self, layout: UILayout):
        super().draw_props(layout)
        layout.prop(self, "include_children")


class CollisionExport(ObjectExport):
    key = "collision"
    label = "Collision"
    properties = Z64_MakeCollisionProperties

    @classmethod
    def default_path(cls, obj: Object):
        return f"{toAlnum(obj.name)}_collision"

    @classmethod
    def default_symbol(cls, obj: Object):
        return f"{toAlnum(obj.name)}_collisionHeader"

    def export(self):
        self.select()
        # Stands in for OOTCollisionExportSettings
        settings = SimpleNamespace(
            customExport=True,
            exportPath=self.folder,
            folder="",
            isCustomFilename=True,
            filename=self.filename,
            includeChildren=self.props.include_children,
        )
        degen_tris = CollisionHeader.export(self.obj, self.transform(), settings, self.symbol)
        for mesh, material in degen_tris or []:
            print(f"Warning: {self.name}: skipped degenerate tris in mesh {mesh} (material {material})")
