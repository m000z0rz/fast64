import os

import bpy

from bpy.props import StringProperty
from bpy.types import Operator
from bpy.utils import register_class, unregister_class

from ...game_data import game_data
from ...utility import PluginError, raisePluginError
from .animation import Z64_MakeAnimationAdd, Z64_MakeAnimationRemove
from .properties import object_export_types
from .scene import Z64SceneExport

export_types = (*object_export_types, Z64SceneExport)


def find_exports(context):
    """Returns every export the .blend declares"""

    # Files saved in edit mode open in edit mode, where the exporters can't run
    if context.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    # Fast64 does this from a timer after loading a file, which never fires in the background
    game_data.update(context.scene.gameEditorMode)

    exports = [export for export_type in export_types for export in export_type.find(context)]

    owners = {}
    for export in exports:
        for output in (*export.outputs(), *export.symbols()):
            if output in owners:
                raise PluginError(f"{owners[output]} and {export.name} both write {output}.")
            owners[output] = export.name
    return exports


def find_texture_files(context):
    """Returns the image files that materials in the scene read. Packed images are part of the .blend"""

    materials = {slot.material for obj in context.scene.objects for slot in obj.material_slots if slot.material}
    images = {tex.tex for mat in materials if mat.is_f3d for tex in (mat.f3d_mat.tex0, mat.f3d_mat.tex1) if tex.tex}
    paths = {bpy.path.abspath(image.filepath) for image in images if image.filepath and not image.packed_file}
    # Skip missing files: they may belong to a material that isn't exported, and if not the export reports them
    return sorted(path for path in paths if os.path.isfile(path))


class Z64_MakeListExports(Operator):
    """Write a makefile that lists the files this .blend exports"""

    bl_idname = "object.z64_make_list_exports"
    bl_label = "List Exports for Make"
    bl_options = {"REGISTER"}

    makefile: StringProperty(description="Makefile to write")
    root: StringProperty(description="Folder make runs in. Paths in the makefile are relative to it")

    def execute(self, context):
        try:
            root = os.path.realpath(self.root)

            def make_path(path):
                return os.path.relpath(os.path.realpath(path), root).replace(" ", "\\ ")

            blend = make_path(context.blend_data.filepath)
            outputs = " ".join(make_path(path) for export in find_exports(context) for path in export.outputs())

            # The including makefile owns the recipe, so this only has to say what comes from where
            lines = [f"# Generated from {blend} by Fast64"]
            if outputs:
                textures = [make_path(path) for path in find_texture_files(context)]
                lines += [
                    f"BLEND_EXPORTS += {outputs}",
                    f"{outputs} &: {' '.join([blend, *textures])}",
                    "\t$(BLEND_EXPORT)",
                    # Without a rule, make would stop at a texture that was deleted or renamed, before it gets to
                    # list the exports again (gcc's -MP does the same)
                    *(f"{texture}:" for texture in textures),
                ]
            with open(self.makefile, "w", encoding="utf-8", newline="\n") as f:
                f.write("\n".join(lines) + "\n")
            return {"FINISHED"}

        except Exception as e:
            raisePluginError(self, e)
            return {"CANCELLED"}


class Z64_MakeExport(Operator):
    """Export everything this .blend declares"""

    bl_idname = "object.z64_make_export"
    bl_label = "Export Everything Declared"
    bl_options = {"REGISTER"}

    only: StringProperty(description="Only write the export with this output file name (without extension)")

    def execute(self, context):
        try:
            exports = find_exports(context)
            if self.only:
                exports = [
                    export
                    for export in exports
                    if self.only in {os.path.basename(path).split(".")[0] for path in export.outputs()}
                ]
                if not exports:
                    raise PluginError(f'No declared export writes a file named "{self.only}".')

            for export in exports:
                print(f"Exporting {export.name}")
                export.export()
                missing = [path for path in export.outputs() if not os.path.exists(path)]
                if missing:
                    raise PluginError(f"{export.name} did not write {', '.join(missing)}.")
            return {"FINISHED"}

        except Exception as e:
            raisePluginError(self, e)
            return {"CANCELLED"}


classes = (Z64_MakeListExports, Z64_MakeExport, Z64_MakeAnimationAdd, Z64_MakeAnimationRemove)


def make_export_ops_register():
    for cls in classes:
        register_class(cls)


def make_export_ops_unregister():
    for cls in reversed(classes):
        unregister_class(cls)
