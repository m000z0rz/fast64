import os

import bpy

from bpy.path import abspath
from mathutils import Matrix, Vector

from ...game_data import game_data
from ...utility import PluginError
from ..exporter import SceneExport
from ..utility import ExportInfo, getSceneDirFromLevelName, is_hackeroot, sceneNameFromID


class Z64SceneExport:
    """The scene set up in the scene export panel. Its settings are the ones the export button uses"""

    def __init__(self, context):
        self.obj = context.scene.ootSceneExportObj
        self.name = f"{self.obj.name} (Scene)"
        if not context.scene.ootSceneExportSettings.singleFile:
            raise PluginError(f'{self.name}: make can only export scenes with "Export as Single File" on.')

    @classmethod
    def find(cls, context):
        return [cls(context)] if context.scene.ootSceneExportObj is not None else []

    def outputs(self):
        context = bpy.context
        scale = context.scene.ootBlenderScale
        transform = Matrix.Diagonal(Vector((scale, scale, scale))).to_4x4()
        info = get_scene_export_info(context)

        # The room files depend on the scene's contents, so this has to build the scene
        scene, _ = SceneExport.create_scene(self.obj, transform, info)
        folder = get_scene_folder(info)
        files = [f"{scene.name}.c", f"{scene.name}.h", *(f"{room.name}.c" for room in scene.rooms.entries)]
        return [os.path.join(folder, file) for file in files]

    def symbols(self):
        return []  # Scene symbols start with the scene's name, so they can't clash with an object's

    def export(self):
        bpy.ops.object.oot_export_level()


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


def get_scene_folder(info: ExportInfo):
    """Returns the folder ``SceneExport.export`` writes to"""

    subdir = info.customSubPath or ""
    if not info.isCustomExportPath and info.customSubPath is None:
        subdir = os.path.dirname(getSceneDirFromLevelName(info.name))
    return os.path.join(info.exportPath, subdir, info.name)
