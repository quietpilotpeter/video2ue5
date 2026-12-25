# Video to UE5 Open

**English** · [简体中文](README.zh-CN.md) · [v1.0.0](CHANGELOG.md) · [Use as a skill](#use-as-a-skill)

Rebuild editable Blender and UE5 objects or scenes from a photo, several views or a video. An artist or agent authors the model and lighting. The tools solve cameras and check geometry against views left out of fitting.

**[Download the skill and examples](https://github.com/quietpilotpeter/video-to-ue5-open/releases/download/v1.0.0/video-to-ue5-open-v1.0.0.zip)** · [4K comparison MP4](https://github.com/quietpilotpeter/video-to-ue5-open/releases/download/v1.0.0/Corridor-4K.mp4) · [Dice close-up](examples/dice/README.md)

[![Entrance and exit, footage and UE5. Open the full 4K film](examples/corridor/comparison.jpg)](examples/corridor/Corridor-4K.mp4)

Each pair shows footage on the left and UE5 on the right. The full walk takes 16 seconds. [Watch the bundled MP4](examples/corridor/Corridor-4K.mp4) · [How it was made](examples/corridor/README.md)

| [Reference photo · CC0](examples/dice/README.md#source-and-reuse) | [Blender Cycles reconstruction](examples/dice/match.png) |
| --- | --- |
| ![Six translucent dice in a photograph](examples/dice/reference.jpg) | ![Six edited meshes rendered from the fitted camera](examples/dice/match.png) |

## Pick a task

| Goal | Start here |
| --- | --- |
| Inspect or compare existing work | [Review](docs/first-pass.md#independent-review) · [Video comparison](docs/workflow.md#compare) |
| Match a photo | [Close-up](docs/close-up.md) · [Material detail](docs/micro-materials.md) |
| Solve cameras and check a blockout | [Footage](docs/workflow.md) · [Measurements](docs/structure.md) · [Drift](docs/alignment.md) |
| Finish a scene | [Scene review](docs/first-pass.md) · [Editors](references/unreal.md) · [Meshes](docs/mesh-workflow.md) |
| Match a specific detail | [Prints](docs/prints.md) · [Displays](docs/screens.md) · [Moving objects](docs/moving-shots.md) |
| Render a film | [Lumen and MRQ](docs/mrq.md) · [Export checks](docs/final-review.md) · [Test coverage](docs/validation.md) |

Use existing, sampled or generated materials. Prefer original graphics for identifiable prints and screens. Keep depictions in artwork and omit live people and animals from the 3D model.

## Quick start

After extraction, open the [4K comparison](examples/corridor/Corridor-4K.mp4) or the [dice close-up](examples/dice/review.html) directly. Watching requires no installation. If you have Python, `python demo.py --lang en` prints the two local paths without installing any packages.

To repeat the photo fit and verify the movie, use 64-bit Python 3.13 at the repository root.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe tools/doctor.py
.\.venv\Scripts\python.exe examples/dice/run.py --out runs/photo --lang en
.\.venv\Scripts\python.exe scripts/footage.py check examples/corridor/Corridor-4K.mp4 --fps 30 --size 2160 3840 --frames 488
```

- [Close-up · translucent dice](examples/dice/README.md) fits a camera and six placements from 46 marks. Open `runs/photo/review.html` to compare the photo with the bundled render.
- [Film · real corridor](examples/corridor/Corridor-4K.mp4) shows a complete walk. The last command decodes all 488 frames and checks dimensions and timing. See the [production notes](examples/corridor/README.md) for camera fitting, modelling and rendering.

On macOS or Linux use `python3 -m venv .venv` and `source .venv/bin/activate`, then use `python` for the remaining commands. In PowerShell you can activate the environment with `.\.venv\Scripts\Activate.ps1`. Choose a fresh output folder for each run.

## Use as a skill

Keep the directory named `video-to-ue5-open`. Ask your agent to read [SKILL.md](SKILL.md) from this checkout, or copy the whole clean repository to an unused skill folder supported by your agent. Keep virtual environments and generated runs out of the installation. This package uses a distinct skill name and has no automatic installer.

> Use $video-to-ue5-open to inspect my clip. Identify lens changes and select a stable segment. Solve its cameras, report gaps, and reserve three views. Build a blockout in a fresh folder and check widths and occlusion at each turn. Preserve the first pass.

Use English or Simplified Chinese with the same skill. Explicit language requests take priority. HTML pages follow the browser unless you pass `--lang en` or `--lang zh-CN`. Switch at any time with the language button. [Advanced guide](docs/field-guide.md) · [Language options](docs/languages.md)

For a local change, preserve the camera and other assets. For an [existing UE project](references/unreal.md#existing-project), check the destination before writing. Verify gameplay and packaged builds separately.

## Scope and licence

The [MIT licence](LICENSE) covers the code, documentation and original dice renders. The [apartment footage and derived media](examples/apartment/README.md#media-use) are excluded. Confirm permissions before redistribution. The [dice photograph](examples/dice/README.md#source-and-reuse) is CC0 1.0. Angoca released the [corridor source](examples/corridor/README.md) under CC0 1.0. The comparison combines that footage with UE5 renders. The source dedications do not grant separate rights over bystanders, logos or third-party artwork. Engines, dependencies, fonts and your own media retain their respective terms.
