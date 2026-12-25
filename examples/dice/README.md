# Six translucent dice from one photograph

[中文](README.zh-CN.md) · [Offline comparison](review.html) · [Close-up tools](../../docs/close-up.md)

| Photograph | Editable Cycles reconstruction |
| --- | --- |
| ![Reference photograph of six translucent dice](reference.jpg) | ![Reconstruction with a matched camera](match.png) |

Download or extract the repository and open `review.html` locally. Use **Rims**, **Pips**, **Support**, **Refraction** and **Shadows**. Click either view to zoom, then drag. The [additional camera](side.png) probes the geometry. It has no matching photograph.

## Rebuild

Use the Python environment from the [quick start](../../README.md#quick-start). Run from the repository root. Each command needs a fresh output folder.

```powershell
python examples/dice/run.py --out runs/photo
python examples/dice/run.py --blender "$env:BLENDER" --out runs/dice
```

The first command refits the camera and objects using manual observations and copies the bundled renders into a standalone comparison folder. The second command also builds and saves `scene/dice.blend`, renders both cameras in Blender Cycles and reopens the scene for geometry checks. Set `BLENDER` to your Blender executable. CPU rendering is the default. Append `--optix` to the second command for a supported NVIDIA GPU. The packaged renders used Blender 4.5.3, 2400 × 1600 and 64 samples.

- [solve.py](solve.py) records hand-marked pip centres on a 3887 × 2592 preview. The fit uses 46 points from the one image, equal cube edges, a level table, inferred layer assignments, a lens prior and an approximate yaw for the partly hidden red die. The solver fixes the target height to remove a free camera translation. Focal length is an effective fit. Absolute scale is assumed at 16 mm per edge.
- [shell.py](shell.py) constructs closed meshes with fillets and recessed painted cups. [build.py](build.py) creates editable objects, a paper surface, studio lights, cameras and materials. The photograph is only used for measurement and comparison. Reverse paint colour, shadow transmission and a small visible bubble are approximations. Hidden faces follow the opposite-sum convention.
- `layout.json` records the fitted parameters and two unused top markings. The fitted mean is about 6.12 px. The two check errors are about 16.41 px and 9.32 px in the annotation frame. These points come from the same photograph. They do not validate absolute depth, unseen faces or a new viewpoint.
- `shape.json` records one connected shell per die. `contacts.json` reports four direct and two linked supports at 0.012 mm tolerance. Ground contact and approximate support paths say nothing about whether a stack would stand up in a physics simulation.

This is a worked example with a known object family, authored geometry and hand-chosen material parameters. Substituting another photo requires new observations, a fitting model and an appropriate scene. The included stills are **Blender** renders. [UE transfer](../../docs/mesh-workflow.md) needs its own materials and validation, particularly for glass.

## Source and reuse

The source photo is [Six coloured dice.jpg by Emanuel Jöbstl and Martin Thoma](https://commons.wikimedia.org/wiki/File:Six_coloured_dice.jpg), dated 30 November 2016 and released under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). The packaged `reference.jpg` keeps the original resolution, colour profile and compressed image data. EXIF, XMP and Photoshop metadata were removed. The decoded pixels were compared with the source. The project's [MIT licence](../../LICENSE) covers the original code, documentation and example renders. The reference photograph retains its own CC0 dedication.
