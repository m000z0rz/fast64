import os

import bpy

from bpy.props import BoolProperty, CollectionProperty, IntProperty, PointerProperty, StringProperty
from bpy.types import Action, Object, Operator, PropertyGroup, UILayout
from mathutils import Matrix

from ...utility import PluginError, prop_split, selectSingleObject, toAlnum, writeCData
from ..exporter.animation import ootExportLinkAnimation, ootExportNonLinkAnimation
from ..utility import getOOTScale
from .object_export import ObjectExport

# The player's 21 limbs and the root position, 3 values each, and the face
PLAYER_FRAME_SIZE = 22 * 3 + 1


class Z64_MakeAnimation(PropertyGroup):
    """One exported animation. An armature can have any number of them"""

    action: PointerProperty(type=Action, name="Action")
    path: StringProperty(
        name="File",
        description="Output path without extension, relative to the .blend's folder. Named after the action if empty",
    )
    symbol: StringProperty(
        name="Symbol", description="Name of the animation header in C. Named after the action if empty"
    )
    is_player: BoolProperty(
        name="Player Animation",
        description="Write a player animation. Its frames go in a second file, which belongs in the link_animetion"
        " segment",
    )

    def get_path(self):
        return self.path or toAlnum(self.action.name)

    def get_symbol(self):
        return self.symbol or toAlnum(self.action.name)


class Z64_MakeAnimationsProperties(PropertyGroup):
    entries: CollectionProperty(type=Z64_MakeAnimation)


class Z64_MakeAnimationAdd(Operator):
    """Export another animation of this armature. Starts with the active action"""

    bl_idname = "object.z64_make_animation_add"
    bl_label = "Add Animation"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        obj = context.object
        entry = AnimationExport.get_props(obj).entries.add()
        if obj.animation_data is not None:
            entry.action = obj.animation_data.action
        return {"FINISHED"}


class Z64_MakeAnimationRemove(Operator):
    """Stop exporting this animation. The action itself is kept"""

    bl_idname = "object.z64_make_animation_remove"
    bl_label = "Remove Animation"
    bl_options = {"REGISTER", "UNDO"}

    index: IntProperty()

    def execute(self, context):
        AnimationExport.get_props(context.object).entries.remove(self.index)
        return {"FINISHED"}


class AnimationExport(ObjectExport):
    """An action played on an armature. The pose is what Blender shows, with constraints such as IK applied"""

    key = "animations"
    label = "Animation"
    properties = Z64_MakeAnimationsProperties
    object_type = "ARMATURE"
    extensions = (".c", ".h")

    def __init__(self, obj: Object, entry: Z64_MakeAnimation):
        self.obj = obj
        self.entry = entry
        if entry.action is None:
            raise PluginError(f"{obj.name} ({self.label}): no action chosen.")
        self.name = f"{obj.name}, {entry.action.name} ({self.label})"
        self.set_output(entry.get_path())
        self.symbol = entry.get_symbol()
        self.check_name(self.symbol)

    @classmethod
    def find(cls, context):
        return [
            cls(obj, entry)
            for obj in context.scene.objects
            if obj.type == cls.object_type
            for entry in cls.get_props(obj).entries
        ]

    @classmethod
    def draw_panel(cls, layout: UILayout, obj: Object):
        for i, entry in enumerate(cls.get_props(obj).entries):
            box = layout.box().column()
            row = box.row()
            row.prop(entry, "action", text="")
            row.operator(Z64_MakeAnimationRemove.bl_idname, text="", icon="X").index = i
            if entry.action is None:
                continue
            prop_split(box, entry, "path", "File")
            prop_split(box, entry, "symbol", "Symbol")
            box.prop(entry, "is_player")
            path = entry.get_path()
            box.label(text=f"Writes {path}.c and .h", icon="INFO")
            if entry.is_player:
                box.label(text=f"Writes {path}Data.c and .h", icon="INFO")
            box.label(text=f"Symbol: {entry.get_symbol()}", icon="INFO")
        layout.operator(Z64_MakeAnimationAdd.bl_idname, icon="ADD")

    def outputs(self):
        names = [self.filename, self.filename + "Data"] if self.entry.is_player else [self.filename]
        return [os.path.join(self.folder, name + ext) for name in names for ext in self.extensions]

    def symbols(self):
        return [self.symbol, self.symbol + "Data"] if self.entry.is_player else [self.symbol]

    def export(self):
        os.makedirs(self.folder, exist_ok=True)
        selectSingleObject(self.obj)
        transform = Matrix.Scale(getOOTScale(self.obj.ootActorScale), 4) @ Matrix.Diagonal(self.obj.scale).to_4x4()
        with ActionPlayer(self.obj, self.entry.action):
            if self.entry.is_player:
                self.export_player(transform)
            else:
                anim = ootExportNonLinkAnimation(self.obj, transform, self.symbol, self.filename)
                anim.name = self.symbol
                self.write(anim.toC(), self.filename)

    def export_player(self, transform: Matrix):
        anim = ootExportLinkAnimation(self.obj, transform, self.symbol)
        if len(anim.data) != anim.frameCount * PLAYER_FRAME_SIZE:
            raise PluginError(f"{self.name}: player animations need an armature with the player's 21 limbs.")
        anim.headerName = self.symbol
        data, header = anim.toC(True)
        # Fast64 names these files after the symbol
        data.source = data.source.replace(f'"{self.symbol}Data.h"', f'"{self.filename}Data.h"')
        header.source = header.source.replace(f'"{self.symbol}.h"', f'"{self.filename}.h"')
        header.source = header.source.replace(f'"{self.symbol}Data.h"', f'"{self.filename}Data.h"')
        self.write(data, self.filename + "Data")
        self.write(header, self.filename)

    def write(self, data, name: str):
        path = os.path.join(self.folder, name)
        writeCData(data, path + ".h", path + ".c")


class ActionPlayer:
    """Plays an action on an armature, and puts everything back as it was in the .blend afterwards.

    Bones without keys keep the pose they have, and IK starts from it. Without putting it back, an exported animation
    would depend on the ones exported before it.
    """

    def __init__(self, armature: Object, action: Action):
        self.armature = armature
        self.action = action

    def __enter__(self):
        scene = bpy.context.scene
        self.frame = scene.frame_current
        self.assigned = []
        self.values = []
        animated = [obj for obj in scene.objects if obj.animation_data is not None]
        self.tracks = {obj: len(obj.animation_data.nla_tracks) for obj in animated}
        for obj in animated:
            self.save_values(obj)
        try:
            self.assign(self.armature)
            # An action can also move other objects, such as IK targets. Its slots are named after them
            slots = {slot.identifier: slot for slot in getattr(self.action, "slots", ())}
            for obj in scene.objects:
                slot = slots.get(f"OB{obj.name}")
                playing = obj.animation_data is not None and obj.animation_data.action == self.action
                if obj != self.armature and slot is not None and not playing:
                    self.assign(obj, slot)
        except Exception:
            self.restore()
            raise

    def __exit__(self, *_):
        self.restore()

    def assign(self, obj: Object, slot=None):
        anim_data = obj.animation_data or obj.animation_data_create()
        self.assigned.append((obj, anim_data.action, getattr(anim_data, "action_slot", None)))
        anim_data.action = self.action
        if slot is not None:
            anim_data.action_slot = slot
        if hasattr(anim_data, "action_slot") and anim_data.action_slot is None:
            raise PluginError(f'The action "{self.action.name}" has no slot for {obj.name}.')
        self.save_values(obj)

    def save_values(self, obj: Object):
        """Saves what the object's current action animates, before it plays"""
        if obj.animation_data.action is None:
            return
        for curve in get_curves(obj.animation_data):
            try:
                value = obj.path_resolve(curve.data_path)
            except ValueError:
                continue  # Animates something this object doesn't have
            self.values.append((obj, curve.data_path, value[:] if hasattr(value, "__len__") else value))

    def restore(self):
        for obj, action, slot in reversed(self.assigned):
            obj.animation_data.action = action
            if slot is not None:
                obj.animation_data.action_slot = slot
        # The exporter stashes the action in a new track, which would play along with the next one
        for obj in bpy.context.scene.objects:
            if obj.animation_data is not None:
                tracks = obj.animation_data.nla_tracks
                while len(tracks) > self.tracks.get(obj, 0):
                    tracks.remove(tracks[-1])
        bpy.context.scene.frame_set(self.frame)
        # Last, because changing the frame plays the actions
        for obj, path, value in reversed(self.values):
            owner_path, _, name = path.rpartition(".")
            owner = obj.path_resolve(owner_path) if owner_path else obj
            if name:
                setattr(owner, name, value)


def get_curves(anim_data):
    """Returns the curves of the object's slot in its action"""
    slot = getattr(anim_data, "action_slot", None)
    if slot is None:
        return list(getattr(anim_data.action, "fcurves", ()))
    return [
        curve
        for layer in anim_data.action.layers
        for strip in layer.strips
        for bag in strip.channelbags
        if bag.slot_handle == slot.handle
        for curve in bag.fcurves
    ]
