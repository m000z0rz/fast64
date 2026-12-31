"""
Builds the project the open .blend is in and starts the game in the scene being edited.

This only runs make in the first folder above the .blend with a Makefile that mentions BOOT_SCENE:
    make rom BOOT_SCENE=<name> BOOT_SPAWN=<index>            to start at an entrance
    make rom BOOT_SCENE=<name> BOOT_POS="x y z yaw room"     to start anywhere
and then the same with "run", which starts the emulator. The name is the one the scene is exported with, in capitals.
"""

import os
import re
import signal
import subprocess
import tempfile

from pathlib import Path

import bpy

from bpy.props import BoolProperty
from bpy.types import Object, Operator
from mathutils import Matrix, Vector

from ...utility import PluginError, raisePluginError, yUpToZUp
from ..exporter.utility import Utility
from ..utility import getObjectList

LOG_TEXT = "Play Log"
UPDATE_INTERVAL = 0.25  # seconds


def find_make_folder() -> Path | None:
    folders = Path(bpy.data.filepath).parents if bpy.data.is_saved else []
    for folder in folders:
        for makefile in (folder / "Makefile", folder / "mod.mk"):
            if makefile.is_file() and "BOOT_SCENE" in makefile.read_text(encoding="utf-8", errors="replace"):
                return folder
    return None


class Job:
    """A make process and everything it starts. Its output goes to a file, as a full pipe would block it"""

    def __init__(self, folder: Path, arguments: list[str]):
        self.log = tempfile.TemporaryFile()
        # Leave out what is meant for Blender itself, or for a make that Blender was started from
        environment = {k: v for k, v in os.environ.items() if k not in {"MAKEFLAGS", "MFLAGS", "LD_LIBRARY_PATH"}}
        self.process = subprocess.Popen(
            ["make", *arguments],
            cwd=folder,
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=self.log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )

    def is_running(self) -> bool:
        return self.process.poll() is None

    def stop(self):
        if self.is_running():
            os.killpg(self.process.pid, signal.SIGTERM)
            try:
                self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                os.killpg(self.process.pid, signal.SIGKILL)
                self.process.wait()

    def read_log(self) -> str:
        self.log.seek(0)
        return self.log.read().decode("utf-8", errors="replace")


class Play:
    build: Job | None = None
    game: Job | None = None
    folder: Path | None = None
    boot: list[str] = []


def redraw_panels():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == "VIEW_3D":
                area.tag_redraw()


def show_error(title: str, log: str):
    text = bpy.data.texts.get(LOG_TEXT) or bpy.data.texts.new(LOG_TEXT)
    text.use_fake_user = False
    text.from_string(log)

    # Colors are escape codes, which Blender would show
    lines = [re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", line).strip() for line in log.splitlines()]
    # make's own message comes last and only says which file failed
    errors = [line for line in lines if re.search(r"\berror\b|Error:|\*\*\* \[|Traceback", line, re.IGNORECASE)]
    shown = (errors or [line for line in lines if line])[:8]

    def draw(menu, _context):
        for line in shown:
            menu.layout.label(text=line[:160])
        menu.layout.label(text=f'The full log is in the text "{LOG_TEXT}"', icon="TEXT")

    print(f"{title}\n" + "\n".join(shown))
    bpy.context.window_manager.popup_menu(draw, title=title, icon="ERROR")


def update_jobs():
    """Starts the game when the build is done, and reports failures"""
    try:
        if Play.build is not None and not Play.build.is_running():
            build, Play.build = Play.build, None
            if build.process.returncode == 0:
                Play.game = Job(Play.folder, ["run", *Play.boot])
            else:
                show_error("The build failed", build.read_log())
            redraw_panels()
        if Play.game is not None and not Play.game.is_running():
            game, Play.game = Play.game, None
            if game.process.returncode != 0:
                show_error("The game could not start, or crashed", game.read_log())
            redraw_panels()
    except Exception as e:
        print(f"Could not play: {e}")
        Play.build = Play.game = None
    return UPDATE_INTERVAL if Play.build is not None or Play.game is not None else None


def stop_jobs():
    for job in (Play.build, Play.game):
        if job is not None:
            job.stop()
    Play.build = Play.game = None


def find_room(scene_obj: Object, position: Vector, context) -> Object:
    """The room whose mesh is right below the position, or else the closest one"""
    rooms = getObjectList(scene_obj.children_recursive, "EMPTY", "Room")
    if not rooms:
        raise PluginError("The scene has no rooms.")
    room_of = {child: room for room in rooms for child in room.children_recursive}
    depsgraph = context.evaluated_depsgraph_get()

    down = Vector((0, 0, -1))
    start = position + Vector((0, 0, 0.1))  # The cursor is often exactly on the floor
    for _ in range(100):
        hit, location, _, _, obj, _ = context.scene.ray_cast(depsgraph, start, down)
        if not hit:
            break
        if obj.original in room_of:
            return room_of[obj.original]
        start = location + down * 0.001

    def distance(room):
        centers = [
            child.matrix_world @ (sum((Vector(corner) for corner in child.bound_box), Vector()) / 8)
            for child in room.children_recursive
            if child.type == "MESH"
        ]
        return min(((center - position).length for center in centers), default=float("inf"))

    return min(rooms, key=distance)


def get_boot_arguments(context, at_cursor: bool) -> list[str]:
    scene_obj = context.scene.ootSceneExportObj
    name = context.scene.ootSceneExportSettings.name
    if scene_obj is None or not name:
        raise PluginError("Choose the scene and its name in the scene export panel first.")
    arguments = [f"BOOT_SCENE={name.upper()}"]

    if at_cursor:
        scale = context.scene.ootBlenderScale
        cursor = context.scene.cursor
        room = find_room(scene_obj, cursor.location, context)
        # The exporter converts objects, so make one that is never added to the scene
        marker = bpy.data.objects.new("Play", None)
        try:
            marker.matrix_world = cursor.matrix
            transform = Matrix.Scale(scale, 4) @ yUpToZUp.inverted()
            position, rotation, _, _ = Utility.getConvertedTransform(transform, scene_obj, marker, True)
        finally:
            bpy.data.objects.remove(marker)
        values = [*position, rotation[1], room.ootRoomHeader.roomIndex]
        return [*arguments, f"BOOT_POS={' '.join(str(int(value)) for value in values)}"]

    spawn = 0
    selected = context.active_object
    if selected is not None and selected.select_get() and selected.type == "EMPTY":
        if selected.ootEmptyType == "Entrance":
            spawn = selected.ootEntranceProperty.spawnIndex
    return [*arguments, f"BOOT_SPAWN={spawn}"]


class Z64_Play(Operator):
    """Save, build and start the game in this scene"""

    bl_idname = "object.z64_play"
    bl_label = "Play"
    bl_options = {"REGISTER"}

    at_cursor: BoolProperty(options={"SKIP_SAVE"})

    @classmethod
    def description(cls, _context, properties):
        place = "the 3D cursor" if properties.at_cursor else "the selected entrance, or else the first one"
        return f"Save, build and start the game in this scene, at {place}. Closes the game started from here before"

    @classmethod
    def poll(cls, context):
        if context.mode != "OBJECT":
            cls.poll_message_set("Only works in object mode")
            return False
        if Play.build is not None:
            cls.poll_message_set("Already building")
            return False
        if find_make_folder() is None:
            cls.poll_message_set("No Makefile that supports BOOT_SCENE in any folder above this .blend")
            return False
        return True

    def execute(self, context):
        try:
            boot = get_boot_arguments(context, self.at_cursor)
            bpy.ops.wm.save_mainfile()
            stop_jobs()
            Play.folder, Play.boot = find_make_folder(), boot
            Play.build = Job(Play.folder, [f"-j{os.cpu_count() or 1}", "rom", *boot])
            if not bpy.app.timers.is_registered(update_jobs):
                bpy.app.timers.register(update_jobs, first_interval=UPDATE_INTERVAL, persistent=True)
            return {"FINISHED"}
        except Exception as e:
            raisePluginError(self, e)
            return {"CANCELLED"}


class Z64_PlayStop(Operator):
    """Stop the build, or close the game started from here"""

    bl_idname = "object.z64_play_stop"
    bl_label = "Stop"
    bl_options = {"REGISTER"}

    def execute(self, _context):
        stop_jobs()
        return {"FINISHED"}


def draw_play(layout):
    row = layout.row(align=True)
    row.operator(Z64_Play.bl_idname, icon="PLAY").at_cursor = False
    row.operator(Z64_Play.bl_idname, text="Play from 3D Cursor", icon="CURSOR").at_cursor = True
    if Play.build is not None or Play.game is not None:
        row = layout.row()
        row.label(text="Building..." if Play.build is not None else "Game running")
        row.operator(Z64_PlayStop.bl_idname, icon="CANCEL")


def play_unregister():
    if bpy.app.timers.is_registered(update_jobs):
        bpy.app.timers.unregister(update_jobs)
