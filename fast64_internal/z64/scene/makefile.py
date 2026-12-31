"""Headless make integration for scene export (mod-specific, not upstream Fast64).

A makefile runs ``object.oot_export_level_makefile`` on a .blend in the background. It writes a .d file next to
the .blend that lists the C files the scene export produces and a rule that re-exports them when the .blend changes.
"""

import bpy

from bpy.path import abspath, basename
from bpy.props import StringProperty
from bpy.types import Operator
from bpy.ops import object
from mathutils import Matrix, Vector

from ...game_data import game_data
from ...utility import PluginError, raisePluginError
from ..utility import ExportInfo, sceneNameFromID, is_hackeroot
from ..exporter import SceneExport


def get_scene_export_info(context):
    """Builds the ``ExportInfo`` the scene export operator would use (mirrors ``OOT_ExportScene.execute``)."""

    settings = context.scene.ootSceneExportSettings
    levelName = settings.name
    option = settings.option if game_data.z64.is_oot() else settings.mm_option

    bootOptions = None
    is_hackeroot_features = False

    if game_data.z64.is_oot():
        bootOptions = context.scene.fast64.oot.bootupSceneOptions
        is_hackeroot_features = is_hackeroot()

    if settings.customExport:
        isCustomExport = True
        exportPath = abspath(settings.exportPath)
        customSubPath = None
    else:
        if option == "Custom":
            customSubPath = "assets/scenes/" + settings.subFolder + "/"
        else:
            levelName = sceneNameFromID(option)
            customSubPath = None
        isCustomExport = False
        exportPath = abspath(context.scene.ootDecompPath)

    return ExportInfo(
        isCustomExport,
        exportPath,
        customSubPath,
        levelName,
        option,
        context.scene.saveTextures,
        settings.singleFile,
        context.scene.fast64.oot.useDecompFeatures if not is_hackeroot_features else is_hackeroot_features,
        bootOptions if bootOptions is not None and is_hackeroot_features else None,
        settings.auto_add_room_objects,
    )


class Z64_WriteSceneMakefile(Operator):
    """Writes a makefile defining which files a scene export generates"""

    bl_idname = "object.oot_export_level_makefile"
    bl_label = "Generate Makefile"
    bl_options = {"REGISTER"}

    subdir: StringProperty(default="./", description="Path of the .blend's folder as seen from the makefile")

    def execute(self, context):
        try:
            if context.mode != "OBJECT":
                object.mode_set(mode="OBJECT")

            obj = context.scene.ootSceneExportObj
            if obj is None:
                raise PluginError("Scene object input not set.")
            elif obj.type != "EMPTY" or obj.ootEmptyType != "Scene":
                raise PluginError("The input object is not an empty with the Scene type.")

            scaleValue = context.scene.ootBlenderScale
            finalTransform = Matrix.Diagonal(Vector((scaleValue, scaleValue, scaleValue))).to_4x4()

            scene, _ = SceneExport.create_scene(obj, finalTransform, get_scene_export_info(context))

            blendPath = context.blend_data.filepath
            blendfile = f"{self.subdir}{basename(blendPath)}"
            sceneCFile = f"{self.subdir}{scene.name}.c"
            sceneHFile = f"{self.subdir}{scene.name}.h"
            roomCFiles = " ".join(f"{self.subdir}{room.name}.c" for room in scene.rooms.entries)
            exportCmd = "import bpy ; bpy.ops.object.mode_set(mode = 'OBJECT') ; bpy.ops.object.oot_export_level()"
            makefileContents = "\n".join(
                [
                    f"GENERATED_MOD_SCENE_C_FILES := $(GENERATED_MOD_SCENE_C_FILES) {sceneCFile} {roomCFiles}",
                    f"{sceneCFile} {sceneHFile} {roomCFiles} &: {blendfile}",
                    f'\tblender $< --background --python-exit-code 1 --python-expr "{exportCmd}"',
                    "",
                ]
            )

            with open(blendPath.removesuffix(".blend") + ".d", "w") as f:
                f.write(makefileContents)

            return {"FINISHED"}

        except Exception as e:
            raisePluginError(self, e)
            return {"CANCELLED"}
