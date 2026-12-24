"""Saves the built lander: the Blender file with its textures inside, and the GLB the app loads."""

import bpy

for image in list(bpy.data.images):
    if image.users == 0:
        bpy.data.images.remove(image)
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=globals()["BLEND"], compress=True)
bpy.ops.export_scene.gltf(
    filepath=globals()["GLB"],
    export_format="GLB",
    export_yup=False,
    export_image_format="WEBP",
    export_image_quality=88,
    export_tangents=False,
    export_animations=False,
    export_cameras=False,
    export_lights=False,
    export_extras=False,
)
result = {"saved": True}
