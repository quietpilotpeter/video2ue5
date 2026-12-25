# Six translucent dice from one photograph

[中文](README.zh-CN.md) · [Offline comparison](review.html) · [Close-up tools](../../docs/close-up.md)

<table>
  <thead>
    <tr>
      <th width="50%" align="center"><a href="#source-and-reuse">Reference photo · CC0</a></th>
      <th width="50%" align="center"><a href="match.png?raw=true">Blender Cycles render</a></th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td width="50%" align="center"><a href="reference.jpg?raw=true"><img src="reference-preview.webp" width="100%" alt="Photograph of six translucent dice"></a></td>
      <td width="50%" align="center"><a href="match.png?raw=true"><img src="match-preview.webp" width="100%" alt="Six editable dice rendered from the matched camera"></a></td>
    </tr>
  </tbody>
</table>

Click either image for the full 5413 × 3609 view. For synchronized zoom, [download the skill ZIP](https://github.com/quietpilotpeter/video-to-ue5-open/releases/download/v1.0.1/video-to-ue5-open-v1.0.1.zip), extract it and open `examples/dice/review.html`. Select **Pips** to inspect the paint or **Shadows** to follow the coloured light across the paper. The [low angle](side.png) shows how the dice meet. Only the main view has a reference photo.

## Rebuild

Start with the [Python setup](../../README.md#quick-start). Run these commands from the repository root, using a new output folder each time.

```powershell
python examples/dice/run.py --out runs/photo
```

This refits the camera and dice and builds a local viewer using the supplied renders. To generate the meshes, lighting and images again, install the casting dependencies and set `BLENDER` to your Blender executable.

```powershell
python -m pip install -r requirements-bake.txt
python examples/dice/run.py --blender "$env:BLENDER" --out runs/dice
```

The rebuild saves an editable `scene/dice.blend`, reopens it, renders both cameras and checks the geometry. The default uses the CPU. Append `--optix` for a compatible NVIDIA GPU or `--preview` for a 900 × 600 test. The included Cycles renders used Blender 4.5.3 with adaptive sampling. The main view uses up to 384 samples at 5413 × 3609 and the low angle up to 144 samples at 2100 × 1400.

## What to inspect

- **Camera and shape.** [The fit](solve.py) applies the [projection and outline functions](../../scripts/still_fit.py) to 46 hand-marked pip centres on a 3887 × 2592 preview plus visible silhouette limits. It estimates camera roll, die positions and small variations in size and pip placement. The nominal edge is 16 mm. A single image leaves absolute scale and hidden depth uncertain.
- **Checks.** In the annotation frame, the fitted centres have a mean error of 4.34 px. The unused violet and yellow top marks differ by 12.83 and 10.06 px. Both are from the same photograph. See `layout.json` for the estimates.
- **Contact.** [The mesh builder](shell.py) joins the rounded body to the painted recesses. Opposite faces are assumed to add up to seven. [The scene script](build.py) places four dice on the paper and two above them. Check `shape.json` for six connected shells and `contacts.json` for four direct and two linked supports at 0.012 mm tolerance. These contacts alone cannot establish stability.
- **Coloured light.** [The light bake](photons.py) uses the [shared caustics module](../../scripts/caustics.py) to trace 28.16 million rays through the meshes. [The materials](optics.py) use the packed light map on the paper, with approximate resin scattering and reverse paint colours. The photo is used for measurement and comparison only. If you move the dice or key light in Blender, set **Emission Strength** on the **Paper** material to zero until you recompute the map. Moving the camera alone is fine.

This example uses a known object shape and hand-tuned materials. For another photograph, update the observations, geometry and materials. [Transfer to UE5](../../docs/mesh-workflow.md) requires separate checks for glass and lighting.

## Source and reuse

The source photo is [Six coloured dice.jpg by Emanuel Jöbstl and Martin Thoma](https://commons.wikimedia.org/wiki/File:Six_coloured_dice.jpg), dated 30 November 2016 and released under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). The packaged `reference.jpg` keeps the original resolution, colour profile and compressed image data. EXIF, XMP and Photoshop metadata were removed. The decoded pixels were compared with the source. The project's [MIT licence](../../LICENSE) covers the original code, documentation and example renders. The reference photograph retains its own CC0 dedication.
