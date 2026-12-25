# First-pass scene review

[中文](../references/first-pass.md) · [Close-up workflow](close-up.md) · [Final export](final-review.md)

For a local correction, check the affected area and its neighbours. Follow shadows and reflections to other views if needed. For review alone, skip to [independent review](#independent-review). A blockout request ends after geometry checks.

Compare a near edge and a fixed distant feature as occlusions change. Check revealed openings, supports, the sides and spacing of repeated objects, and any visible route to its end or occlusion. Investigate drift with [alignment checks](alignment.md) and suspected gaps with a [surface check](structure.md#optional-surface-check). Keep live subjects out of the 3D inventory and preserve depictions in artwork.

## Build one representative area first

Start from clean footage. Identify the strongest perspective change, nearest approach, silhouette transition, reverse view and hard light. Keep useful views out of the fit. If the camera only rotates, mark depth estimates explicitly. Include a nearby occluder, a middle-distance group and one distant anchor in a single working area.

| Distance | What to prove before repeating the work |
| --- | --- |
| Near | Edge thickness, seams, openings, frame depth, support and shadow contact should survive a closer view, lateral move and a change of light. |
| Middle | Compare grouped objects by count, orientation, spacing, depth order and negative space. Preserve deliberate regularity. Vary wear or growth only where the footage supports it. |
| Far | Match the contour, brightness and atmospheric separation of the skyline, trees, end of the street or far opening. Check for coverage gaps, flipped faces and popping under motion. |

Practise on the [corridor](../examples/corridor/README.md). Inspect the revealed jambs, lintel and the changing width of the exit. For a single subject use the [dice](../examples/dice/README.md).

Inspect straight on, from the side and with a different light. Extra views help test plausibility. They cannot establish accuracy for hidden details. Recheck the assembly after instancing, relighting or importing. If contributors work in parallel, agree on units, coordinates, timing and separate write locations. Serialize changes to a shared editor and render queue.

## Independent review

When supported and permitted, default to **three independent reviewers** on a complex first scene or first close-up. Typical triggers include layered transparency, a dense stack with uncertain supports, interlocking parts, moving reflections or multiple sight lines. A single photograph can qualify. Combine the wide and detail views into one review round. Follow any explicit scope, reviewer count or request to skip review.

1. Prepare neutral filenames and record hashes. Provide only the original and comparable unmarked output, plus essential timing or camera facts. Prefer the actual target renderer. Keep examples, working files, user hints, previous findings, diagnostic crops and automated measurements separate.
2. Use new reviewers with empty histories who did not work on the reconstruction. Each inspects the full material and chooses native details independently. For a sequence vary the starting point. Give them separate report destinations. If independent sessions are unavailable, do a single self-check and state its scope. Never count multiple passes in one session as independent reviews.
3. Collect all first reports before sharing findings. Group by location and time. Recheck individual findings as well as consensus against the source. Distinguish visible evidence, measurements and inference. State the renderer, source and actual coverage, including any resized views.
4. For a correction recheck the affected area, neighbours and unchanged anchors. Check a final UE deliverable in UE even if an earlier Blender sample was reviewed. For a requested new blind round use new reviewers and the exact new files. Avoid attributing previous reviews to changed bytes.

Suggested brief for a clean review

> Inspect only these files. Compare the whole frame, choose details yourself and look at neighbouring views. Rank visible differences by impact. Give the frame or image, location, observation on both sides, confidence and a feature worth preserving. Separate hypotheses from observations. For angles lacking a reference, assess plausibility only. Report what you actually inspected.
