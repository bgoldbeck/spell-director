# Exporting sprite sheets for a game engine

SpellDirector exports a spell as sprite sheets plus an assembly guide, so it can be rebuilt in Unity, Godot or any engine that plays sprite animations. Nothing in the export is tied to one engine.

## How to export

- **Viewer:** pick the spell and seed, click **Export sprites…**, choose views, cell size and frame rate, then **Export .zip**. Works in the Windows app too.
- **Command line:** `python tools/export_sprites.py lightning-sky-strike --seed 7 --frame 256` writes to `exports/<id>-seed<seed>/` (git-ignored). Needs `pip install -r requirements-export.txt` and a browser: `python -m playwright install chromium`, or an installed Chrome or Edge (found automatically), or a Chromium path in `SPELLDIRECTOR_CHROMIUM`.
- **One .zip:** add `--zip` to the command line (`--zip <folder or file.zip>` to choose where; by default `exports/<id>-seed<seed>-sprites.zip`). It holds the whole export under one `<id>-seed<seed>/` folder, the same layout as the viewer's download.
- **Director (MCP):** the `export_sprites` tool does the same as the command line, and `export_spell_zip` does it and packs the zip: give it a template id (from `list_templates`), optionally `seed`, `frame`, `fps`, `views`, `style` and `out_path` (a `.zip` path, or a folder such as a game project's import folder). The zip also holds the range guide (`range-guide/<id>-range-guide.png`, `.md`, `.json`). It returns the zip path, its size, the file list, `read_first` (`README.md`, the guide and `render/PORTING.md`) and `instructions` (use every reference, check the build against each, report the result). An AI working in Unity or Godot with the SpellDirector MCP server connected can call it to fetch a spell, unzip it and start from the guide.

Options: views (default all four), cell size in px (default 192), frame rate (default the template's `fps_hint`, else 30), seed, whether to make a sheet per layer, and whether to bake the bloom glow in (default on; `--no-bloom`).

## Use every reference (required)

Every export starts with a `README.md`, and every guide opens with **Use every reference (required)**. It is written for whoever rebuilds the spell, AI models above all, which tend to glance at one view and guess the rest. It has:

- firm rules: every reference is required; look at all four views, not one; don't build a generic effect from memory; don't guess numbers that are written down; actually look at the images; say so if a reference is missing; not done until the final check passes;
- **Before you build**: a checklist of every reference this export has (each camera view, the whole-spell sheet, every layer sheet, the JSON and template, beats, layer notes, must-read cues, key frames, the range guide, render notes, the caster rig and timeline, sounds, decal maps, six-way smoke maps, volumetric layers checked in all four views, the aura loop), each with its files and what to take from it;
- **Before you call it done**: the same list, each with how to check the build against it, and an ask to report every line with what was compared and the result.

The JSON carries the list as `reference_checklist` (`id`, `ref`, `files`, `use`, `check`). Only references the export has are listed; the range guide is always listed, since `export_spell_zip` packs it and anyone else can make it with `python tools/range_guide.py <id>`.

## Reference, not literal instructions

The sheets show timing, layering, composition and palette. They are not the effect to ship, and an AI model should not copy them pixel for pixel. Each layer's **shader intent** (from the template, see [vocabulary §11](vocabulary.md#11-shader-intent-the-magic)) says how to build the look with shaders and particles; the guide turns it into short Unity and Godot recipes, and the JSON carries it as `layers[].shader` and `layers[].engine_hints`, with the same notice in `how_to_use`. Use the frames to check the rebuild, or directly only for prototypes, flipbook-style games and texture sources.

**Textures come from image generation, not code.** The guide's rules and the README tell the builder not to create texture assets with code (no scripts that write pixels). Any texture a layer needs that the export doesn't have (a flipbook, sprite, mask, ramp, decal image) is made with an image generation tool such as Codex image generation, prompted with the layer's look, palette and material. Noise and flow computed inside a shader are fine. See [vocabulary: Texture assets](vocabulary.md#texture-assets-image-generation-not-code).

### Build one layer at a time

Every guide has a build order (also `build_order` in the JSON): core hero layer first (highest z), then secondary layers (glow, crackle, ring, local flash), particles (sparks, smoke), decals, and a finish step for lights, screen flashes, camera shake, sound and a timing pass. After each step, compare that layer with its cells (`tools/sheet_cells.py contact <export> --sheet <layer>`) before adding the next.

**Every layer gets an on/off switch.** The guide asks the builder to make each layer its own switchable part of the effect, named by its layer id: in Unity a child GameObject per layer under the spell's prefab with an enabled flag per layer on the root (plus Solo and All on), in Godot a child node per layer with an exported bool. Build with only the current layer on, compare it with its sheet, then switch on the earlier layers and check them together (the build table's **Switch on** column). The switches stay in the finished spell for tuning, debugging and cheaper variants. The JSON lists them in build order as `layer_toggles` (`id`, `type`, `stage`, `build_step`, `default_on`), each build step names its `toggle`, and every layer event in the caster timeline carries a `toggle` the driver checks before it plays.

### How we rendered it (code and shaders)

Each layer also gets `render/<layer id>.md`: how SpellDirector's viewer drew it, so the builder can port the real technique instead of guessing from pixels. It holds:

- the layer's class from `web/js/engine/effect.js` and every top-level helper it uses, followed across the engine's own imports (the stage, gesture and rig files that only place anchors are left out and named; the caster timeline gives those points);
- the settings it was drawn with for this seed;
- a snapshot of the Three.js objects it made at its strongest frame (Mesh, Points, Sprite, ...), with vertex counts and what each usually becomes in Unity;
- every material: blending, depth write and test, culling, color, textures, its render state written as Unity ShaderLab (`Blend SrcAlpha One`, `ZWrite Off`, `Cull Off`...), the uniform values at the snapshot, and any `onBeforeCompile` patch;
- the GLSL of every custom shader (each program written once per layer).

`render/PORTING.md` maps it to engines: how the viewer is built (every layer is `update(t)`, a pure function of time), Three.js objects to Unity components, blend modes to ShaderLab and Shader Graph settings, a GLSL to HLSL table (`mix` to `lerp`, `fract` to `frac`, `mod`, matrices, built-ins), Shader Graph Custom Function and VFX Graph tips, a step-by-step for porting one layer, and Godot notes. The JSON lists the files as `render` (`porting`, `engine`, and per layer `id`, `type`, `file`, `summary`, in build order), and each `layers[]` entry names its `render` file. Sound cue layers have none (the sound sheet covers them).

## What you get

| File | What it is |
|---|---|
| `all.png` | The whole spell, every layer together. |
| `layer-<layer id>.png` | One sheet per drawn layer. |
| `<id>.guide.md` | The assembly guide: layout, beats, every layer's timing, blend, colors and draw order, the non-sprite tracks, where the caster and target are, and steps for Unity and Godot. |
| `<id>.spritesheet.json` | The same data, machine-readable (format `spelldirector.spritesheet/1`). |
| `<id>.template.json` | The template the sheets came from. |
| `decal-<layer id>.png` | For each decal layer: its top-down texture for a decal projector (see [Decals](#decals)). |
| `<id>.sounds.json` | The sound cue sheet (format `spelldirector-sounds-1`): every sound event (time, frame, file, beat, role, volume, pitch) and, per cue, what it should sound like, a text-to-SFX prompt with duration and loop settings, a synthesis recipe and library search terms. See [Sound](#sound). |
| `<id>.preview.wav` | The whole spell's placeholder sound mix, starting at 0 ms: a timing reference to play under `all.png`. |
| `sound-<cue>.wav` | One placeholder sound per cue, peak-normalized to -1 dBFS. Replace each with a real sound of the same name. |
| `render/<layer id>.md`, `render/PORTING.md` | How we rendered each layer: the viewer's code, materials and blend state (as Unity ShaderLab), uniforms and GLSL, plus porting notes for Unity and Godot. See [How we rendered it](#how-we-rendered-it-code-and-shaders). |
| `<id>.caster.glb`, `<id>.timeline.json`, `<id>.caster.clip.json` | The caster rig (Mixamo bone names) with the casting animation, and every event tied to a bone socket or a world point. See [Caster rig](#caster-rig-and-animation-unity-humanoid). |

### Sheet layout

- **Columns are frames, rows are views** (front, side, top, 3/4, in that order, or the subset you exported). One column shows one moment from every view.
- A layer's sheet holds only the frames where that layer is visible; column 0 is its first frame. The JSON and guide give each sheet's `first_frame`, `frame_count`, `start_ms` and `end_ms`. `all.png` always covers every frame.
- Every cell is the same size and each view uses the same camera in every sheet, so layer sprites placed at the same position stack into the full spell pixel for pixel.
- Sheets are capped at 4096 px wide. Longer sheets wrap: the next frames go in a new block of view rows below. Frame `k` for view row `v` is at column `k % columns`, row `floor(k / columns) × views + v`.
- Each view's camera is zoomed onto the square around everything the spell draws in that view, so the effect fills its cells. Pixel positions of the caster, target and sky point, and pixels per world unit, are in the JSON and the guide for placing and scaling it.

### Transparency

Each frame is rendered on black and on white and the two are compared to get straight (not premultiplied) alpha on a transparent background. That keeps additive glows and normal-blended smoke both correct. Layers marked `add` look closest with an additive material in the engine.

The viewer's bloom glow is baked into the sprites by default (`bloom_baked` in the JSON). If your engine adds its own bloom, untick **Bake bloom** (or pass `--no-bloom`) so the glow isn't doubled.

### Decals

Each `decal` layer gets its sheet like any layer, plus `decal-<layer id>.png`: a 512 × 512 top-down texture (straight alpha, palette color baked in, right edge along the cast direction) for an engine's decal projector. The JSON's `decals` list gives its size in world units, blend (`alpha` paints the ground, `add` glows and belongs in emission), anchor, timing (`start_ms`, `fade_in_ms`, `hold_until_ms`, `fade_out_ms`, `end_ms`, which may be after the spell ends) and per-frame `curves` for opacity, scale and rotation. The guide has step-by-step setups for Unity's URP/HDRP Decal Projector and Godot 4's Decal node, and a note for 2D engines.

Decals with depth or a fill (the realistic style, or a template `fill` such as `lava`) also get `decal-<id>-height.png` (white = ground, black = deepest; for parallax occlusion mapping), `decal-<id>-emissive.png` (where the fill sits) and, for lava and void, `decal-<id>-flow.png` (a flow map, outward from the centre). The JSON adds `depth`, `fill`, `fill_colors` and `fill`/`heat` curves, and the guide has a "Depth and fills" section.

### Styles

Pick a **Style** in the export dialog (it defaults to the viewer's), or pass `--style realistic` (`stylized`, `realistic`, `toon`, `pixel`) to `tools/export_sprites.py` or `style` to the director's `export_sprites` tool. The guide gets a "Style" section with whole-effect Unity and Godot steps for that style, and every layer's recipe gets the style's extra steps (vocabulary §12). The sheets show the style too: realistic decals with depth, toon cells posterized with hard edges and ink outlines, pixel art cells in chunky pixels with few shades. Tone mapping is left to your engine. Non-default styles export to `<id>-seed<seed>-<style>`.

### Auras (looping)

An aura (a template with `timing.loop_range`, see [template-format.md](template-format.md#auras)) exports the same sheets, plus where its loop is:

- the JSON's `loop_range`: `first_frame`, `end_frame` (exclusive: it looks the same as `first_frame`), `frame_count`, the start-up and end frames, and `frame_exact` (false when the loop's ends don't fall on frames at the export's fps);
- each looping layer's `loop_columns` in its own sheet (`first`, `end` exclusive); one-shot layers have `null`;
- the guide's **Aura loop** section: a start-up / loop / end table and the Unity (Animator clips, looping prewarmed particle systems) and Godot (three animations, preprocessed GPUParticles) steps;
- in the sound sheet, `spell.loop_range` and each event's `section` (`intro`, `loop`, `outro`) and `in_loop` (sustained cues held while the aura lasts, and one-shots that repeat every loop).

### Not drawn into the sheets

These are exported as tracks with one value per frame, because an engine does them better than baked pixels:

- **Screen flashes** (`flash` with `scope: screen`): color, add or multiply, and an opacity curve.
- **Camera shake**: frequency and an amplitude curve in template pixels (100 px = one character height).
- **Lights**: anchor, offset from it (`offset_units`, x along the cast direction, y up, z to its right) and `orbit_hz`, color, range and an energy curve.
- **Sound cues**: start time and frame, cue, length, volume, pitch, one-shot or sustained, and the cue's text-to-SFX prompt. The full sound brief is in its own files, see [Sound](#sound).

### Six-way lit smoke

Smoke layers drawn six-way lit (shader intent `lighting: "six_way"`, or any alpha smoke in the Realistic style) export two lightmap flipbooks each, `smoke-<id>-sixway-pos.png` and `smoke-<id>-sixway-neg.png` (4 × 4 frames over a puff's life, linear, Unity's packing), listed in the JSON's `six_way_smoke` with their layout. The guide's **Six-way lit smoke** section has the Unity (Output Particle Six-way Smoke Lit) and Godot (spatial shader) steps.

### Volumetric layers

Layers with shader intent `volumetric: true` (a flame jet, a fireball, billows, an ooze blob, a wind funnel) must read as a thick body from every angle, not a flat card or strip (see [vocabulary.md](vocabulary.md#volumetric)). The guide's **Volumetric layers** section lists them with the target (crossed or camera-facing layers, a core inside a softer shell, soft edges, soft particles, check all four views), and each one's Unity and Godot steps say how for its technique. The JSON has it as `layers[].shader.volumetric`.

### Quality target and moving actors

The guide's **Quality target** section says how far away the look is judged from, the must-read cues to protect when simplifying for performance or distance, and the key frames to compare the rebuild with (from the template's `readability`, see [template-format.md](template-format.md#readability)). Every layer says what happens when the actor it sits on moves: it **follows** (parent it to the bone), **trails** (parent the emitter, simulate particles in world space) or **stays where it landed** (spawn it in the level), with Unity and Godot steps; the JSON has it as `layers[].tracking`. `python tools/range_guide.py <id>` draws a range guide: how wide each part reads at gameplay distances.

### Sound

Yes, sound is exported. The viewer's sounds are procedural placeholders: the timing and rough character are right, the quality isn't final. The export carries them as WAV files so the engine side can be wired up straight away, plus everything needed to make the real ones: the guide's **Sound** section (a beat-by-beat summary, an event table, per-cue briefs with text-to-SFX prompts, recipes and search terms, a copy-paste prompt for Claude or GPT, and Unity/Godot steps) and `<id>.sounds.json`. Final sounds come from a text-to-SFX generator, an AI-written synthesizer, a sound library or your own recordings; save them under the same file names. The vocabulary behind the briefs is [sound-design.md](sound-design.md).

## Caster rig and animation (Unity Humanoid)

Every export also carries the caster, so a person or an AI can rebuild the spell around a real character in Unity (or any engine):

| File | What it is |
|---|---|
| `<id>.caster.glb` | The caster's skeleton with **Mixamo bone names** (`mixamorig:Hips`, `mixamorig:LeftArm`, `mixamorig:LeftHandIndex1`...), rest pose a T-pose, a crude stick mesh skinned to it, **socket** empties on the bones where effects attach (`socket_caster_hand`, `socket_caster_fingertip`, `socket_caster_blade_tip`...), the spell's world **points** (`point_primary_target`, `point_target_0`, `point_sky`...) and the casting animation baked at the export's frame rate. Meters (one character height = 1.8 m), the caster facing +Z. |
| `<id>.timeline.json` | Format `spelldirector.timeline/1`. `events`: every gesture (with `release_ms`, when a throw lets go), beat, layer, light, screen flash and sound, at `t_ms`, each tied to a `socket` on the bones or a world `point`, with `end_ms`. `sockets`: each one's bone and offset. `points`: positions in glTF and Unity space. `socket_tracks`: every socket's position at every frame. |
| `<id>.caster.clip.json` | The same animation as a SpellDirector clip (`spelldirector.clip/1`), to play it again in SpellDirector (`space.caster_clip`). |

**Why this split:** the animation travels as an animation (the GLB), because Unity retargets a Humanoid clip onto any character; the effects travel as data (the timeline), keyed to bone names Unity already knows (`HumanBodyBones.LeftHand` is `mixamorig:LeftHand`), so whoever builds the spell attaches each effect to the right bone at the right time instead of guessing from pixels. The sprite sheets stay the visual reference for what each layer looks like.

The animation is whatever the viewer plays: the template's gestures, its `caster_clip`, or a Mixamo animation picked under **Animation** (see [template-format.md](template-format.md#mixamo-clips)).

### In Unity

1. Convert the GLB to FBX with Blender: `blender -b -P tools/blender_glb_to_fbx.py -- <id>.caster.glb <id>.caster.fbx` (or import the GLB with the glTFast package).
2. FBX import settings, **Rig**: Animation Type **Humanoid**, Avatar Definition **Create From This Model**. The mixamorig bones map on their own.
3. **Animation**: the clip has the spell's id. Untick Loop Time for a one-shot.
4. Play the clip from your caster's Animator (any Humanoid character), and spawn each timeline event's effect at its time: parent it to the socket's bone (`Animator.GetBoneTransform(HumanBodyBones.LeftHand)` plus `offset_m`) or place it at the world point, and stop it at `end_ms`.

**The casting hand is the left hand** (`caster_hand` = `mixamorig:LeftHand`). For a right-handed caster, tick **Mirror** on the clip and swap Left and Right in the sockets. Positions are glTF space; Unity's importers flip x, so Unity = (-x, y, z) (the timeline's `unity_position_m`). The stand-in's squash in a reaction isn't exported (a skeleton can't squash); push, lift, lean and spin are, on the hips.

## Letting an AI model check the sheets

The sheets carry no numbers or gridlines (the engine wants clean pixels), so the JSON is the map. Every guide has a section for AI readers with the grid math, a worked example for that export and a crop snippet. A model shouldn't read a whole sheet at once: it gets scaled down and the cells blur. Crop instead:

```bash
python tools/sheet_cells.py contact exports/lightning-sky-strike-seed1 --sheet main-bolt   # labeled grid of one sheet
python tools/sheet_cells.py frame   exports/lightning-sky-strike-seed1 --frame 15 --layers # one moment, every view and layer
python tools/sheet_cells.py cell    exports/lightning-sky-strike-seed1 --sheet main-bolt --view top --frame 14
python tools/sheet_cells.py labeled exports/lightning-sky-strike-seed1                     # *_labeled.png debug copies
python tools/sheet_cells.py map     exports/lightning-sky-strike-seed1                     # every cell's rectangle as text
```

Output goes to an `ai/` folder inside the export. The director's MCP server has the same thing as `look_at_sprite_sheet`, which returns the image to the model. Only Pillow is needed, and it works on a .zip from the viewer once unpacked.

## Code

- `web/js/engine/spritesheet.js`: pure and Node-tested. Frame plan, sheet layout, tracks, the manifest and the guide.
- `web/js/exporter.js`: renders the frames with Three.js (the same `Effect` as the viewer, so frames are a pure function of template, seed and time) and builds the PNGs.
- `web/js/zip.js`: a small stored-ZIP writer for the viewer's download.
- `tools/sheet_cells.py`: crops and labels cells from an export using its JSON, for review.
- `tools/export_sprites.py`: starts the viewer server, opens it in headless Chromium and calls `window.spellDirectorExport`.

## Animated GIFs

For sharing or reviewing a spell rather than rebuilding it, export GIFs: the spell as the viewer shows it (the set and stand-ins, bloom, the art style, camera shake and screen flashes), one looping GIF per view. Each view starts from the viewer's camera and widens, if needed, so the whole spell stays in frame for the whole GIF (a tall tornado, rising smoke, a long beam); it never zooms in, so the caster and targets stay in the picture.

- **Viewer:** **Export GIF…** (or G). Tick any of Front, Side, Top, 3/4 and All four (the four views in one GIF, with labels), or **All**. It starts with the view on screen ticked. Pick the size (320 × 240 to 1024 × 768, always 4:3), frame rate (10 to 30 fps), speed (0.5× and 0.25× for slow motion) and style. One view downloads as `<id>-seed<seed>-<view>.gif`, several as a .zip. Uses the current seed and leaves out layers you've unticked.
- **Command line:** `python tools/export_gif.py fire-pyre-ward --views front,quad --width 640` writes to `exports/<id>-seed<seed>-gifs/` (plus `-<style>` for non-stylized). Options: `--views` (`front`, `side`, `top`, `three_quarter`, `quad`; default all five), `--seed`, `--width`, `--fps`, `--speed`, `--length`, `--style`, `--no-bloom`, `--no-dither`. Needs a browser, as for sprite sheets above.
- **Director (MCP):** the `export_gif` tool, with the same options.

**Auras** record their seamless sustain loop by default (a whole number of frames fits in it, so the GIF wraps with no seam and holds as long as it plays). Choose **Whole spell** (`--length spell`) for the start-up, loop and end.

GIFs have 255 colors. All frames share one palette, so the ground never flickers, and a fixed dot pattern (**Smooth gradients**, on by default; off for Toon and Pixel art, which are flat on purpose) keeps glows from banding. Frames that don't change are merged, and each frame stores only what changed, so files stay small: a 480 × 360 view of a one-second spell is usually a few hundred KB.

