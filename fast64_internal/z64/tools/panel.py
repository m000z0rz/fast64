from bpy.utils import register_class, unregister_class
from ...panels import OOT_Panel
from ..utility import is_oot_features
from .actor_models import ACTOR_MODELS_FOLDER, actor_models_register, actor_models_unregister
from .add_player import Z64_AddPlayer
from .operators import (
    OOT_AddWaterBox,
    OOT_AddDoor,
    OOT_AddScene,
    OOT_AddRoom,
    OOT_AddCutscene,
    OOT_AddPath,
    OOTClearTransformAndLock,
    OOTQuickImport,
    Z64_AddAnimatedMaterial,
    Z64_AddActorCutscenes,
)
from .play import Z64_Play, Z64_PlayStop, draw_play, play_unregister
from .project_files import find_in_project


class OoT_ToolsPanel(OOT_Panel):
    bl_idname = "Z64_PT_tools"
    bl_label = "Tools"

    def draw(self, context):
        col = self.layout.row(align=True)
        col.operator(OOT_AddWaterBox.bl_idname)
        col.operator(OOT_AddDoor.bl_idname)

        col = self.layout.row(align=True)
        col.operator(OOT_AddScene.bl_idname)
        col.operator(OOT_AddRoom.bl_idname)

        col = self.layout.row(align=True)
        col.operator(OOT_AddCutscene.bl_idname)
        col.operator(OOT_AddPath.bl_idname)

        col = self.layout.row(align=True)
        col.operator(OOTClearTransformAndLock.bl_idname)
        col.operator(OOTQuickImport.bl_idname)

        if not is_oot_features():
            col = self.layout.row(align=True)
            col.operator(Z64_AddAnimatedMaterial.bl_idname)
            col.operator(Z64_AddActorCutscenes.bl_idname)

        self.layout.operator(Z64_AddPlayer.bl_idname)

        if find_in_project(ACTOR_MODELS_FOLDER) is not None:
            self.layout.prop(context.scene.fast64.oot, "show_actor_models")

        draw_play(self.layout)


oot_operator_panel_classes = [
    OoT_ToolsPanel,
]

toolOpsToRegister = [
    OOT_AddWaterBox,
    OOT_AddDoor,
    OOT_AddScene,
    OOT_AddRoom,
    OOT_AddCutscene,
    OOT_AddPath,
    OOTClearTransformAndLock,
    OOTQuickImport,
    Z64_AddAnimatedMaterial,
    Z64_AddActorCutscenes,
    Z64_AddPlayer,
    Z64_Play,
    Z64_PlayStop,
]


def oot_operator_panel_register():
    for cls in oot_operator_panel_classes:
        register_class(cls)


def oot_operator_panel_unregister():
    for cls in oot_operator_panel_classes:
        unregister_class(cls)


def oot_operator_register():
    for cls in toolOpsToRegister:
        register_class(cls)
    actor_models_register()


def oot_operator_unregister():
    play_unregister()
    actor_models_unregister()
    for cls in reversed(toolOpsToRegister):
        unregister_class(cls)
