---
name: video-to-ue5-open
description: Reconstruct, refine or check editable Blender and Unreal Engine 5 scenes or objects from photos and video. Use for camera matching, geometry, materials, lighting, rendering or synchronized comparisons. 从照片或视频还原可编辑的 Blender 和 UE5 场景或物件，支持局部修改、结构复核与成片对比。
---

# Match footage to an editable scene

[中文任务入口](docs/skill.zh-CN.md) · [Setup and examples](README.md)

Follow explicit language choices for conversation and deliverables separately. Otherwise use the latest substantive instruction, preserving context for short replies. Localize reports and review briefs. Keep raw measurements, paths, flags, logs and user notes intact. For [page tools](docs/languages.md) use `--lang en` or `--lang zh-CN`, or `auto` with paired labels.

## Choose the work the user requested

Pick one starting point. Read other guides only when the shot or the requested output needs them. Stop at the requested deliverable.

| Request | Start here |
| --- | --- |
| Feasibility or review only | Inspect existing material. Report findings without editing, launching editors or rebuilding. For blind review use the [review protocol](docs/first-pass.md#independent-review). |
| Compare existing results | Reuse aligned plates. Check content sync, aspect and timing with the [comparison guide](docs/workflow.md#compare). For stills use `compare_details.py`. |
| Local correction | Keep good cameras, timing and unaffected assets. Compare matched views, neighbours and affected reflections or shadows. Broaden checks only where the change propagates. |
| Photo, still life or close-up | [Fit visible landmarks and outlines](docs/close-up.md). Check scale, support and a reserved detail before [materials and lighting](docs/micro-materials.md). Flag inferred depth. |
| Camera or blockout | [Map source frames and solve](docs/workflow.md). Check cuts, zoom, repeats and parallax. For a blockout use [structure checks](docs/structure.md) and inspect the reopened geometry. |
| Finished scene | Follow the scene path below. For an existing model start at the missing stage. |

## Scene path

1. Before fitting, reserve views and record visible objects, openings, connections and occlusions independently. Use the [structure workflow](docs/structure.md). Check near and far edges through transitions, contacts, gaps and counts. Fix structural conflicts first. Keep the baseline and use fresh views after tuning.
2. Finish [one representative area](docs/first-pass.md) with foreground, middle distance and background. Extend it with real geometry, materials and lighting. Use the [editor bridge](references/unreal.md) for supported primitives or [mesh workflow](docs/mesh-workflow.md) for authored assets. Reload and check bindings. Serialize editor writes.
3. For film output, use [Lumen, virtual shadows and MRQ](docs/mrq.md) when appropriate. Inspect clean aligned previews. For complex first scenes or close-ups use [three independent reviewers](docs/first-pass.md#independent-review) when available and permitted. Honour the requested scope and count. Disclose self-review. Use fresh reviewers for requested repeats.
4. Recheck fixes in the target renderer. For a film [check the full export](docs/final-review.md), including native frames, exposure, artifacts, timing and the decoded result. State what was measured, inferred, reused, changed and left unverified. Link the outputs and key frames.

Use [motion alignment](docs/alignment.md) for drift, [moving shots](docs/moving-shots.md) for independent motion and the [field guide](docs/field-guide.md) for specific camera, geometry or lighting issues.

## Boundaries

- Keep originals and earlier takes intact. Use fresh outputs outside the skill. For a restart measure the scene anew from the requested references. Keep private assets and scene code out of releases. [Cleanup](docs/field-guide.md#cleanup) only on request.
- **Never project a whole reference frame back into the scene**, even on a backdrop or emissive card. Choose or combine local samples, existing textures, libraries and procedural materials freely. Prefer clear original [print graphics](docs/prints.md) and [screen content](docs/screens.md) on their matching surfaces. Sync changing displays and separate captured light from ordinary surface colour.
- **Do not model people or animals**, including parts, silhouettes or stand-ins. Mask their occlusions, shadows and reflections when measuring or sampling. Keep depictions within artwork and screens. Exclude omitted subjects from acceptance checks.
