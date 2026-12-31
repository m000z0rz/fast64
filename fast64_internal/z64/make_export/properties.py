from bpy.props import PointerProperty
from bpy.types import Object, Panel, PropertyGroup
from bpy.utils import register_class, unregister_class

from .collision import CollisionExport
from .display_list import DisplayListExport

object_export_types = (DisplayListExport, CollisionExport)


class Z64_MakeExports(PropertyGroup):
    """The exports declared on an object, one pointer per type"""

    __annotations__ = {t.key: PointerProperty(type=t.properties) for t in object_export_types}


class Z64_MakeExportPanel(Panel):
    bl_label = "Make Exports"
    bl_idname = "OBJECT_PT_z64_make_exports"
    bl_space_type = "PROPERTIES"
    bl_region_type = "WINDOW"
    bl_context = "object"

    @classmethod
    def poll(cls, context):
        return (
            context.scene.gameEditorMode in {"OOT", "MM"}
            and context.object is not None
            and context.object.type == "MESH"
        )

    def draw(self, context):
        for export_type in object_export_types:
            props = export_type.get_props(context.object)
            box = self.layout.box().column()
            box.prop(props, "enabled", text=export_type.label)
            if props.enabled:
                props.draw_props(box, export_type.default_path(context.object))


classes = (*(t.properties for t in object_export_types), Z64_MakeExports)


def make_export_props_register():
    for cls in classes:
        register_class(cls)
    Object.z64_make_exports = PointerProperty(type=Z64_MakeExports)


def make_export_props_unregister():
    del Object.z64_make_exports
    for cls in reversed(classes):
        unregister_class(cls)


def make_export_panels_register():
    register_class(Z64_MakeExportPanel)


def make_export_panels_unregister():
    unregister_class(Z64_MakeExportPanel)
