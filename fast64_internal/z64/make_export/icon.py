import math
import os
import tempfile

import bpy
import numpy as np

from bpy.props import BoolProperty, FloatProperty, IntProperty, PointerProperty
from bpy.types import Object, UILayout

from ...utility import PluginError, prop_split
from .object_export import ObjectExport, ObjectExportProperties

# The render is this many times larger than the icon, and is averaged down for smooth edges
SUPERSAMPLING = 16


class Z64_MakeIconProperties(ObjectExportProperties):
    subject: PointerProperty(
        type=Object, name="Object", description="Object to show, with its children. Everything else is hidden"
    )
    size: IntProperty(name="Size", description="Width and height in pixels", default=32, min=8, max=256)

    # Same meaning as in Krita's and Photoshop's drop shadow. Sizes are in pixels of the finished icon
    shadow: BoolProperty(name="Drop Shadow", default=True)
    shadow_angle: FloatProperty(
        name="Angle", description="Where the light comes from, in degrees: 90 is above, 180 is left", default=120
    )
    shadow_distance: FloatProperty(name="Distance", description="How far the shadow moves", default=3, min=0)
    shadow_blur: FloatProperty(
        name="Blur", description="Softness. 0 gives a hard edge, like the vanilla icons", default=0, min=0
    )
    shadow_opacity: FloatProperty(name="Opacity", default=1, min=0, max=1, subtype="FACTOR")

    def draw_props(self, layout: UILayout):
        super().draw_props(layout)
        prop_split(layout, self, "subject", "Object")
        prop_split(layout, self, "size", "Size")
        layout.prop(self, "shadow")
        if self.shadow:
            prop_split(layout, self, "shadow_angle", "Angle")
            prop_split(layout, self, "shadow_distance", "Distance")
            prop_split(layout, self, "shadow_blur", "Blur")
            prop_split(layout, self, "shadow_opacity", "Opacity")


class IconExport(ObjectExport):
    """Renders an object through a camera to a small PNG. The icon is what the camera sees in a square view"""

    key = "icon"
    label = "Icon"
    properties = Z64_MakeIconProperties
    object_type = "CAMERA"
    extensions = (".rgba32.png",)

    def export(self):
        if self.props.subject is None:
            raise PluginError(f"{self.name}: no object chosen.")

        # Images here are arrays of rows from the top, with color multiplied by alpha so that they can be blended
        icon = downscale(self.render(), SUPERSAMPLING)
        if icon[..., 3].max() == 0:
            raise PluginError(f"{self.name}: the camera doesn't see {self.props.subject.name}.")
        if self.props.shadow:
            shadow = self.get_shadow(icon[..., 3])
            icon[..., 3] += shadow * (1 - icon[..., 3])  # The shadow is black, so it adds no color
        os.makedirs(self.folder, exist_ok=True)
        save_png(icon, self.outputs()[0])

    def render(self):
        """Returns the render at ``SUPERSAMPLING`` times the icon's size"""

        scene = bpy.context.scene
        shown = {self.props.subject, *self.props.subject.children_recursive}
        size = self.props.size * SUPERSAMPLING

        # The shaders are set up so that colors match the game's without any further color management
        settings = [
            (scene, "camera", self.obj),
            (scene.render, "resolution_x", size),
            (scene.render, "resolution_y", size),
            (scene.render, "resolution_percentage", 100),
            (scene.render, "pixel_aspect_x", 1),
            (scene.render, "pixel_aspect_y", 1),
            (scene.render, "film_transparent", True),
            (scene.render, "use_border", False),
            (scene.render, "use_compositing", False),
            (scene.render, "use_sequencer", False),
            (scene.render.image_settings, "file_format", "PNG"),
            (scene.render.image_settings, "color_mode", "RGBA"),
            (scene.render.image_settings, "color_depth", "8"),
            (scene.view_settings, "view_transform", "Standard"),
            *((obj, "hide_render", obj not in shown) for obj in scene.objects if obj.type != "LIGHT"),
        ]
        old_values = [getattr(owner, name) for owner, name, _ in settings]
        old_filepath = scene.render.filepath
        with tempfile.TemporaryDirectory() as folder:
            try:
                for owner, name, value in settings:
                    setattr(owner, name, value)
                scene.render.filepath = os.path.join(folder, "render.png")
                bpy.ops.render.render(write_still=True)
                return load_png(scene.render.filepath)
            finally:
                scene.render.filepath = old_filepath
                for (owner, name, _), value in zip(settings, old_values):
                    setattr(owner, name, value)

    def get_shadow(self, alpha: np.ndarray):
        """Returns the opacity of the shadow cast by ``alpha``. This is what Krita's drop shadow does"""

        angle = math.radians(self.props.shadow_angle)
        x = round(-self.props.shadow_distance * math.cos(angle))
        y = round(self.props.shadow_distance * math.sin(angle))
        height, width = alpha.shape

        # Leave room so that nothing wraps around the edges
        pad = math.ceil(self.props.shadow_blur) + max(abs(x), abs(y))
        shadow = blur(np.pad(alpha, pad), self.props.shadow_blur)
        return shadow[pad - y : pad - y + height, pad - x : pad - x + width] * self.props.shadow_opacity


def blur(image: np.ndarray, radius: float):
    if radius <= 0:
        return image
    sigma = 0.3 * radius + 0.3
    offsets = np.arange(-math.ceil(radius), math.ceil(radius) + 1)
    kernel = np.exp(-(offsets**2) / (2 * sigma**2))
    kernel /= kernel.sum()
    for axis in (0, 1):
        image = np.apply_along_axis(np.convolve, axis, image, kernel, "same")
    return image


def downscale(image: np.ndarray, factor: int):
    height, width, channels = image.shape
    return image.reshape(height // factor, factor, width // factor, factor, channels).mean(axis=(1, 3))


def load_png(path: str):
    image = bpy.data.images.load(path)
    try:
        pixels = np.empty(len(image.pixels), dtype=np.float32)
        image.pixels.foreach_get(pixels)
        pixels = pixels.reshape(image.size[1], image.size[0], 4)[::-1].astype(np.float64)
    finally:
        bpy.data.images.remove(image)
    pixels[..., :3] *= pixels[..., 3:]
    return pixels


def save_png(pixels: np.ndarray, path: str):
    pixels = pixels.copy()
    alpha = pixels[..., 3:]
    np.divide(pixels[..., :3], alpha, out=pixels[..., :3], where=alpha > 0)
    height, width, _ = pixels.shape
    image = bpy.data.images.new("z64_make_icon", width, height, alpha=True)
    try:
        image.pixels.foreach_set(pixels[::-1].astype(np.float32).ravel())
        image.file_format = "PNG"
        image.save(filepath=path)
    finally:
        bpy.data.images.remove(image)
