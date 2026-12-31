from pathlib import Path

import bpy

from bpy.props import StringProperty
from bpy.types import Operator

from ...utility import PluginError, raisePluginError

# Optional file in the project the .blend belongs to. Each of its collections is a version of the player to add
PLAYER_FILE = "mod_assets/stand_ins/player.blend"


def find_player_file() -> Path | None:
    """Looks for the file from each folder above the open .blend"""
    folders = Path(bpy.data.filepath).parents if bpy.data.is_saved else []
    return next((folder / PLAYER_FILE for folder in folders if (folder / PLAYER_FILE).is_file()), None)


class Z64_AddPlayer(Operator):
    """Add the player at the selected entrance or the 3D cursor, to judge sizes. It is never exported"""

    bl_idname = "object.z64_add_player"
    bl_label = "Add Player"
    bl_options = {"REGISTER", "UNDO"}

    # Empty to ask which one
    version: StringProperty(name="Version", options={"SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        if context.mode != "OBJECT":
            cls.poll_message_set("Only works in object mode")
            return False
        if find_player_file() is None:
            cls.poll_message_set(f"No {PLAYER_FILE} in any folder above this .blend")
            return False
        return True

    def invoke(self, context, event):
        if self.version:
            return self.execute(context)
        try:
            versions = self.get_versions()
        except Exception as e:
            raisePluginError(self, e)
            return {"CANCELLED"}

        def draw(menu, _context):
            for version in versions:
                menu.layout.operator(self.bl_idname, text=version).version = version

        context.window_manager.popup_menu(draw, title=self.bl_label)
        return {"FINISHED"}

    def execute(self, context):
        try:
            versions = self.get_versions()
            version = self.version or versions[0]
            if version not in versions:
                raise PluginError(f'{PLAYER_FILE} has no collection named "{version}".')

            # Linking keeps the scene small and follows changes to the file
            with bpy.data.libraries.load(str(find_player_file()), link=True, relative=True) as (_, data):
                data.collections = [version]
            if data.collections[0] is None:
                raise PluginError(f'Could not read "{version}" from {PLAYER_FILE}.')

            # An empty with no type and no parent, so the exporters have nothing to write for it
            player = bpy.data.objects.new(f"Player ({version})", None)
            player.instance_type = "COLLECTION"
            player.instance_collection = data.collections[0]

            selected = context.active_object
            if (
                selected is not None
                and selected.select_get()
                and selected.type == "EMPTY"
                and selected.ootEmptyType == "Entrance"
            ):
                location, rotation, _ = selected.matrix_world.decompose()
                player.location = location
                player.rotation_euler = rotation.to_euler()
            else:
                player.location = context.scene.cursor.location

            context.scene.collection.objects.link(player)
            for obj in context.selected_objects:
                obj.select_set(False)
            player.select_set(True)
            context.view_layer.objects.active = player
            return {"FINISHED"}

        except Exception as e:
            raisePluginError(self, e)
            return {"CANCELLED"}

    @staticmethod
    def get_versions() -> list[str]:
        with bpy.data.libraries.load(str(find_player_file()), link=True) as (data, _):
            versions = sorted(data.collections)
        if not versions:
            raise PluginError(f"{PLAYER_FILE} has no collections.")
        return versions
