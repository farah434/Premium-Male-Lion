# Premium Male Lion: handoff (30 December 2026)

The work session is closed. No new improvements were started during the handoff.

## Start here
| What | Where (inside `handoff_v4/`) |
|---|---|
| **Latest model, all fixes included** | `blend/lion_v4_latest.blend` (hash in `SHA256SUMS.txt`) |
| Script that produces it | `scripts/lion_upgrade.py`, run with `scripts/Run-LionUpgrade.ps1` |
| Checks | `scripts/verify.py` |
| Renders | `scripts/render_views.py`, `scripts/render_jaw.py` |
| Before/after images | `renders/` |

- The `.blend` was **saved by Blender 5.1.0** (`bpy` module). The owner uses **5.0.1**, and neither the file nor the script has been tested there.
- It was built from the repository's `Lion_Premium_v3.blend`
  (SHA-256 `dc59c151ea7984dfea32917b42e1d54a88065243fa30c1f059599195f843f92e`).
  It was **not** built from the local `LionWork\00_baseline.blend`, which was never seen. They may differ.
- `Lion_Premium_v3.blend`, the two zips and the local baseline are not modified.
- Git LFS objects are needed: run `git lfs pull` after cloning.

## The brief, in short
Turn the existing model into a photorealistic, commercially presentable adult African male lion:
anatomy, face, eyes, nose, mouth, ears, layered mane, body, paws, tail, materials, UVs, topology,
deformation and presentation. Never overwrite the original or the baseline; keep checkpoints; preserve
rig, animations, UVs, materials and LODs; claim nothing without evidence; do real model work, not render
tricks; work independently. Owner's PC: Windows, PowerShell 5.1, 8 GB RAM.
The written brief received was cut off in section 5, and its four inspection images never arrived.
The owner writes in English and Roman Urdu.

## Completed
**Surface.** `SK_Body` smoothed (Taubin plus local unfolding), heavier under the mane and chin.
Edges folded more than 80 degrees: 11,050 to 6,017. Chin pad tucked and tinted warmer.

**Mane and fur.** Hair curves replace the card mane in renders: `HAIR_Mane` 110,000,
`HAIR_BodyFur` 170,000, `HAIR_TailTuft` 5,000, `HAIR_ChinTuft` 3,500 strands, material `M_Lion_Strands`.
They follow the rig through *Deform Curves on Surface*, using an added UV layer `HairAttach`.
`SK_Mane` is hidden, not deleted.

**Eyes.** Cleaner rims from the smoothing; warmer, brighter iris.

**Mouth and jaw.**
- Lip rim was weighted 50% to `jaw` on both lips, causing a stretched sheet across the open mouth.
  Upper rim now follows `head`, lower rim `jaw`, easing toward the corners (`TAPER = .085`).
  2,436 vertices reweighted.
- Lower jaw widened up to 18% below the lip line and smoothed.
- `SK_MouthBag` rear walls pulled in 18% so they no longer poke through.
- Black patch under the jaw was the **normal map**, baked for the old lumpy surface. It is faded through
  the point attribute `normal_strength`. (Earlier chat notes blamed texture colour; that was wrong.)

## Verified
- Vertex and face counts, bones, action names, shape key names and `UVMap` match the source.
- No hair root more than 1 cm off the skin at rest or at one frame each of Roar, LieDown, Walk, Sit, Run.
- A rebuild gives identical body, weights, body fur and tufts. **Mane strand shapes vary between runs**,
  so treat the supplied `.blend` as the reference.
- Peak memory in the first build and a low-sample render: about 1.8 GB (measured before the mouth fixes).

## Not verified
Blender 5.0.1; the other 41 actions; other frames; mouth appearance outside Roar frame 52; EEVEE;
FBX/GLB export; `Run-LionUpgrade.ps1` (never run on Windows).

## Remaining defects
1. Small black wedges at both corners of the open mouth; mouth interior is flat and plain.
2. Chin reads as a round, pale ball, clearest from below and in three-quarter views.
3. Nose, lips and eyelids are soft in close-up.
4. Skin under the open jaw shows stretched texture and a fold.
5. 6,017 sharply folded edges remain; topology has not been rebuilt.
6. Body anatomy, legs, paws, ears and skin textures had no dedicated work.
7. Game exports: hair curves do not export to FBX/GLB. Exports would still use the old card mane,
   and existing exports in the RC1 zip predate all of this work.

## Exact next steps
1. In Blender 5.0.1, open `lion_v4_latest.blend`. Check that the four `HAIR_*` objects appear and follow
   the Roar action. If not, rebuild from the source with `Run-LionUpgrade.ps1 -Baseline <path>`.
2. Run `verify.py` (command below).
3. Compare `00_baseline.blend` with `Lion_Premium_v3.blend`. If the baseline is newer, build from it and
   check that no newer mane object is still visible.
4. Mouth corners: close the wedges by extending/reshaping `SK_MouthBag` and checking several Roar frames.
5. Chin: reduce and reshape the pad, shorten `HAIR_ChinTuft` and chin fur; recheck the closed mouth.
6. Nose, lips, eyelids: local sculpt or retopology, on a new checkpoint.
7. Decide the game route: rebuild card mane (and LODs) from the new groom if FBX/GLB matter.
8. Then body, paws, textures.

```powershell
& "C:\Program Files\Blender Foundation\Blender 5.0\blender.exe" --background --python .\handoff_v4\scripts\verify.py -- .\Lion_Premium_v3.blend .\handoff_v4\blend\lion_v4_latest.blend
```

## Notes on the script
It refuses to write over its input, over an existing file, or to a name containing "baseline".
Output checkpoints: `1_surface`, `1b_mouth`, `2_mane`, `3_fur`. They are not included because the script
regenerates them. `--density 0.5` halves the strand count.
The `.blend` contains an embedded UI script, `lion_face_ui.py`, from the source file; it stays disabled
unless you allow scripts to run.
