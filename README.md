# Video to UE5

**English** · [简体中文](README.zh-CN.md) · [v1.0.1](CHANGELOG.md) · **[Download the skill](https://github.com/quietpilotpeter/video-to-ue5/releases/download/v1.0.1/video-to-ue5-open-v1.0.1.zip)** · [Use as a skill](#use-as-a-skill)

Rebuild editable Blender and UE5 scenes from photos or video. The tools solve camera movement and check geometry against held-out views. An artist or agent builds the models and lights the scene.

## Footage vs. UE5

Each pair shows the original on the left and the matching UE5 render on the right. Download a full film to see both views through a moving divider.

**Beach walk** · 52.7 s · [4K MP4](https://github.com/quietpilotpeter/video-to-ue5/releases/download/v1.0.1/Beach-4K.mp4) · [How the shoreline and lighting were built](examples/beach/README.md)

[![A lifeguard tower and breaking waves, with footage and UE5 side by side](examples/beach/preview.webp)](examples/beach/README.md)

**Munich basement passage** · 17 s · [4K MP4](https://github.com/quietpilotpeter/video-to-ue5/releases/download/v1.0.1/Cellar-4K.mp4) · [Side by side](https://github.com/quietpilotpeter/video-to-ue5/releases/download/v1.0.1/Cellar-Side-by-side-4K.mp4) · [How the stair corner was corrected](examples/cellar/README.md)

[![Overhead pipes and a turn past the stairs. The two pairs compare footage with UE5.](examples/cellar/preview.webp)](examples/cellar/README.md)

**Auditorium corridor** · 16.27 s · [4K MP4](https://github.com/quietpilotpeter/video-to-ue5/releases/download/v1.0.1/Corridor-4K.mp4) · [How the camera and TV were matched](examples/corridor/README.md)

[![The entrance and exit of the corridor. Each pair shows footage and UE5.](examples/corridor/preview.webp)](examples/corridor/README.md)

<details open>
<summary>Photo example · Six translucent dice in Blender</summary>

<table>
  <thead>
    <tr>
      <th width="50%" align="center"><a href="examples/dice/README.md#source-and-reuse">Reference photo · CC0</a></th>
      <th width="50%" align="center"><a href="examples/dice/match.png?raw=true">Blender Cycles render</a></th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td width="50%" align="center"><a href="examples/dice/reference.jpg?raw=true"><img src="examples/dice/reference-preview.webp" width="100%" alt="Photograph of six translucent dice"></a></td>
      <td width="50%" align="center"><a href="examples/dice/match.png?raw=true"><img src="examples/dice/match-preview.webp" width="100%" alt="Six editable dice rendered from the matched camera"></a></td>
    </tr>
  </tbody>
</table>

[See the camera fit and close-ups](examples/dice/README.md)

</details>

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

The ZIP includes the [4K auditorium corridor film](examples/corridor/Corridor-4K.mp4) and the [dice close-up](examples/dice/review.html). The beach and basement films are separate downloads above. Viewing the examples requires no installation. If you have Python, `python demo.py --lang en` prints the two local paths without installing any packages.

To repeat the photo fit and verify the movie, use 64-bit Python 3.13 at the repository root.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe tools/doctor.py
.\.venv\Scripts\python.exe examples/dice/run.py --out runs/photo --lang en
.\.venv\Scripts\python.exe scripts/footage.py check examples/corridor/Corridor-4K.mp4 --fps 30 --size 2160 3840 --frames 488
```

- [Close-up · translucent dice](examples/dice/README.md) fits a camera and six placements from 46 marks. Open `runs/photo/review.html` to compare the photo with the bundled render.
- [Film · auditorium corridor](examples/corridor/Corridor-4K.mp4) shows a complete walk. The last command decodes all 488 frames and checks dimensions and timing. See the [production notes](examples/corridor/README.md) for camera fitting, modelling and rendering.

On macOS or Linux use `python3 -m venv .venv` and `source .venv/bin/activate`, then use `python` for the remaining commands. In PowerShell you can activate the environment with `.\.venv\Scripts\Activate.ps1`. Choose a fresh output folder for each run.

## Use as a skill

The skill directory is `video-to-ue5-open`. To keep this name when cloning, run `git clone https://github.com/quietpilotpeter/video-to-ue5.git video-to-ue5-open`. Ask your agent to read [SKILL.md](SKILL.md) from this checkout, or copy the whole clean repository to an unused skill folder supported by your agent. Keep virtual environments and generated runs out of the installation. This package uses a distinct skill name and has no automatic installer.

> Use $video-to-ue5-open to inspect my clip. Identify lens changes and select a stable segment. Solve its cameras, report gaps, and reserve three views. Build a blockout in a fresh folder and check widths and occlusion at each turn. Preserve the first pass.

Use English or Simplified Chinese with the same skill. Explicit language requests take priority. HTML pages follow the browser unless you pass `--lang en` or `--lang zh-CN`. Switch at any time with the language button. [Advanced guide](docs/field-guide.md) · [Language options](docs/languages.md)

For a local change, preserve the camera and other assets. For an [existing UE project](references/unreal.md#existing-project), check the destination before writing. Verify gameplay and packaged builds separately.

## Token usage

You can view the examples, run the included scripts and render locally without using model tokens. These are rounded counts from two Codex runs that helped create the examples.

| Task | Uncached input | Cached input | Output |
| --- | ---: | ---: | ---: |
| [Dice](examples/dice/README.md) · Second pass on the existing scene | 90K | 7.58M | 31K |
| [Corridor](examples/corridor/README.md) · From source footage to a 16.27 s 4K comparison, including three review agents | 442K | 30.16M | 79K |

The same context can count toward cached input across many steps. Usage varies with the number of frames inspected and rounds of revision. To save tokens, start with a camera and layout check on a few keyframes.

## Scope and licence

The [MIT licence](LICENSE) covers the code, documentation and original dice renders. See [beach media use](examples/beach/README.md#media-use) for the showcase footage and previews. The [apartment footage and derived media](examples/apartment/README.md#media-use) are excluded. Confirm permissions before redistribution. The [dice photograph](examples/dice/README.md#source-and-reuse) is CC0 1.0. Angoca released the [corridor source](examples/corridor/README.md) under CC0 1.0. The [Munich basement source](examples/cellar/README.md#source-and-render) by Pittigrilli is also CC0 1.0. These comparisons combine the source clips with UE5 renders. The source dedications do not grant separate rights over bystanders, logos or third-party artwork. Engines, dependencies, fonts and your own media retain their respective terms.
