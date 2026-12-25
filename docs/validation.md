# Validation and cost

[简体中文](validation.zh-CN.md) · [Apartment measurements](../examples/apartment/README.md)

## Corridor film

The [4K comparison](../examples/corridor/Corridor-4K.mp4) uses a fresh camera solve from the 4320 × 7680 source. UE 5.4.4 rendered 488 frames at 2160 × 3840. We checked both decoded views, timing and the moving split across the film. The command below verifies dimensions, frame count and timestamps in the bundled MP4. See the [production notes](../examples/corridor/README.md) for scale assumptions and local differences.

## Historical checks

The [six-view analytic exercise](structure.md) reproduces opening, occlusion, contact and reserved-view checks. The table preserves historical camera and editor records. It does not establish performance on unseen footage. The apartment videos are excluded.

| Stage | Observed | Scope |
| --- | --- | --- |
| Video | 494 frames per clip, 1280 × 960 at 30 fps, silent H.264 BT.709 | The earlier demo compared two existing clips. The full apartment project is separate. |
| TV corner | Mean error on three held-out observations dropped from 66.007 to 0.449 px at 960 × 720 | The starting marker was deliberately offset. Four marks were fitted using existing poses. This measures one point. |
| Sparse solve | A local run registered 21/21 views from frames 111–171 with a mean residual of about 0.55 px | Registration and point counts can vary. The fit above uses the supplied camera, independently of this optional solve. |
| Editor bridge | Blender 4.5.3 and UE 5.4.4 reopened the four-part diagnostic. UE read back 25 camera samples. Both exported local frames 0, 12 and 24. | This checks import and basic preview rendering. |
| Offline review | Chrome tested English and Chinese defaults, switching, stepping, playback, chapter navigation, divider and endpoints. The detail and lighting pages were checked separately. | Keep the folder intact. Local hosting requires byte ranges for seeking. |
| Luma | The mean absolute difference between the two frame averages was 0.66 levels on a 0–255 scale. | This ignores differences within each frame. Check highlights, reflections and contacts in motion. |

## Close-up checks

On a local Windows machine the annotated [dice](../examples/dice/README.md) solve produced a 4.34 px mean fit residual on 46 marks and 12.83 px and 10.06 px on two reserved marks. All coordinates refer to the 3887 × 2592 annotation frame. These are point checks on one photograph. The reconstruction uses a known shape family and a chosen scale. The two render views come from Blender Cycles.

A background Blender fixture includes a supported stack, a 0.20 mm gap, a penetrating part and a pair of rotated pieces. The test checks link paths, a failed support check, negative clearance, spacing, camera coverage and unchanged input bytes. Set `BLENDER` to an installed executable to run it with the suite. Without this variable the fixture is skipped. The remaining close-up tests run under ordinary Python. See [rebuild](../examples/dice/README.md#rebuild) for a full render.

The [still-life tests](../tests/test_still.py) use a partly hidden rim and a glass sphere to check a reserved mark, tint, unit conversion and changes in light direction. Without `requirements-bake.txt` the sphere test is skipped.

## Reproduce

From an activated environment at repository root run the following.

```sh
python -m pip install -r requirements-solve.txt -r requirements-bake.txt
python tools/doctor.py --solve
python -m unittest discover -s tests -v
python examples/dice/run.py --out runs/photo --lang en
python scripts/footage.py check examples/corridor/Corridor-4K.mp4 --fps 30 --size 2160 3840 --frames 488
```

The tests cover geometry, occlusion and contact, timing, video normalization, non-square pixel rejection, player generation, duplicate input and output guards, selected light controls and refusal of an altered cleanup plan. The GitHub Actions configuration targets Ubuntu and Windows. Local results do not establish hosted CI status.

The test environment used 64-bit Python 3.13 with NumPy 2.5.5, SciPy 1.18.1, Pillow 12.3.0, OpenCV headless 4.14.0.94, PyAV 19.1.0 and pycolmap 4.2.1. The requirements specify ranges to allow available wheels. When a solve fails, record package versions and check the build of pycolmap before comparing experiments.

## Plan resources

- No keys, paid inference or external service calls are needed for the Python demo. Package installation needs a package source. Agent calls and independent reviewers consume the resources of the host you choose.
- Install Blender and UE separately if needed. Shader compilation on a cold editor can dominate a short run. Render three frames before committing to a sequence. Read `editor.log` and `blender.log` for the current machine.
- 494 uncompressed RGBA8 frames occupy about 2.26 GiB at 1280 × 960, or 20.35 GiB at 3840 × 2880. PNG size depends on content. Keep room for additional passes, solve databases and editor caches.
- Use new run folders. Treat `cleanup_frames.py` as an optional, separate tool for registered render series. Review [the exact procedure](field-guide.md#cleanup) before applying a plan.

## Authored transfer checks

The separate [mesh example](mesh-workflow.md) was generated locally with Blender 4.5.3 and the optional diffuse sampler. On a stock UE 5.4.4 Windows installation a new project reloaded three assemblies, five material instances and 48 lens keys, with a planar reflection visible on the sampled frames. Test other editor versions before use. The default tests run in Python. Setting `BLENDER` enables the optional Blender fixture.

Render-target dimensions can change after setting properties in an unattended editor. Both capture paths check the actual target and PNG header. A native-resolution probe is still useful for image quality and memory. Capture quality is for an editor view of the planned shot. The authoring path does not configure collision, navigation, interaction, physical lens metadata or packaged-game performance.

## Reproducible geometry checks

The [real exit](../examples/corridor/README.md) and [analytic passage](structure.md) exercise fitting and regressions. Negative cases shrink and lower the opening, remove a route, swap a connection, resize a named solid and displace a Blender wall. The last check needs BLENDER. Rebuild old source manifests before running displays or optical flow. CI does not start UE. Check target output separately.
