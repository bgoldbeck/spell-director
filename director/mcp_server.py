"""SpellDirector MCP server: lets an AI agent act as the director, and lets
any MCP client pull the spell vocabulary, the template format and the spells.

Run (stdio):  python -m director.mcp_server
Run (HTTP):   python -m director.mcp_server --http [--host 0.0.0.0] [--port 47812]
              [--token SECRET] [--allow-writes]
              Clients connect to http://<host>:<port>/mcp. Over HTTP the server
              is read-only (vocabulary, docs, templates, validation) unless
              --allow-writes. See docs/mcp.md.

It's a thin adapter over director/library.py. Never print to stdout here:
stdout is the MCP channel.
"""

from __future__ import annotations

import argparse
import contextlib
import hmac
import json
import os
import sys
from typing import Any

from mcp.server.mcpserver import Image, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from director import library

INSTRUCTIONS = """\
You are the SpellDirector: you turn loose spell requests ("heavy boss lightning,
top-down game") or reference GIFs and videos into precise effect templates. The user does
not know VFX terms; you do. Follow the director playbook
(resource spelldirector://docs/director-playbook, or the `direct_spell` prompt):
read the vocabulary, template format and sound cues, look at similar templates, ask at most
2-3 plain-word choices, write the template, validate_template, then
save_template and give the user the preview URL. Keep templates game- and
engine-agnostic, and make them read from all four views (front, side, top, 3/4).

Pulling the vocabulary: get_vocabulary (all of it), list_vocabulary_sections and
get_vocabulary_section (one part), lookup_term (one word), get_vocabulary_values
(the exact values each field accepts, from the schema). Templates are also
resources: spelldirector://templates and spelldirector://templates/{id}.

Building a spell in an engine: don't create texture assets with code (no scripts
that write pixels). Generate textures with an image generation tool such as Codex
image generation, or use the textures in the export. See vocabulary section
texture-assets.
"""

mcp = MCPServer("spelldirector", instructions=INSTRUCTIONS)

READ_ONLY = ToolAnnotations(readOnlyHint=True, openWorldHint=False)


def _call(fn, *args):
    """Run a library function, turning expected failures into messages the model sees."""
    try:
        return fn(*args)
    except (library.LibraryError, OSError, ValueError) as exc:
        raise ToolError(str(exc)) from exc


# ---------------------------------------------------------------- tools


@mcp.tool(annotations=READ_ONLY)
def list_templates(element: str | None = None, archetype: str | None = None, category: str | None = None,
                   delivery: str | None = None, area: str | None = None, duration: str | None = None,
                   stage: str | None = None) -> dict[str, Any]:
    """List the templates in the library (id, name, element, archetype, classification,
    hero view, duration, tags, description). Optionally filter by element, archetype or
    classification: category (damage, buff, debuff, control, heal, utility; matches
    `also` too), delivery (projectile, beam, chain, strike, melee, emanate, applied,
    placed), area (single, multi, self, group, targeted_aoe, pbae, ground_aoe, cone,
    line), duration (instant, channeled, lingering, sustained) or stage (cast, travel,
    impact, linger)."""
    return {"templates": library.list_templates(element, archetype, category, delivery, area, duration, stage)}


@mcp.tool(annotations=READ_ONLY)
def get_template(template_id: str) -> dict[str, Any]:
    """Get the full JSON of one template by its id (e.g. "lightning-sky-strike")."""
    return _call(library.get_template, template_id)


@mcp.tool(annotations=READ_ONLY)
def get_vocabulary() -> str:
    """The director's vocabulary: phases, timing words, curves, shape, color,
    layers, space, camera views and lightning terms (markdown)."""
    return library.get_doc("vocabulary")


@mcp.tool(annotations=READ_ONLY)
def list_vocabulary_sections() -> dict[str, Any]:
    """The vocabulary's sections (id, title, parent): phases, timing words, curves,
    shape, color, layers, decals, space, camera views, element terms, auras, buffs,
    gestures, sword skills, warcries, status effects, classification, sound cues,
    shader intent, volumetric, styles. Pull one with get_vocabulary_section."""
    return {"sections": library.vocabulary_sections()}


@mcp.tool(annotations=READ_ONLY)
def get_vocabulary_section(section: str) -> dict[str, Any]:
    """One section of the vocabulary as markdown, by id ("gestures", "volumetric"),
    title or number ("5"). Also resource spelldirector://vocabulary/{section}."""
    return _call(library.get_vocabulary_section, section)


@mcp.tool(annotations=READ_ONLY)
def lookup_term(term: str, limit: int = 20) -> dict[str, Any]:
    """Look up one word ("ease_in", "heavy", "volumetric", "pbae", "bolt", "crackle"):
    the table rows in the vocabulary, template format and sound design docs that
    define it, which schema value lists it belongs to, a layer type's params, a
    sound cue's description, or else the vocabulary lines that mention it."""
    return _call(library.lookup_term, term, limit)


@mcp.tool(annotations=READ_ONLY)
def get_vocabulary_values(group: str | None = None) -> dict[str, Any]:
    """The exact values each template field accepts, straight from the schema
    (element, archetype, classification.*, beats.phase, curve.shape, layers.type,
    layers.plane, layers.blend, gesture.kind, anchor, shader.material, style.preset,
    ...), the params each layer type knows and the sound cue ids. `group` filters by
    key ("gesture", "classification", "shader") or a layer type ("bolt") for its params."""
    return _call(library.get_vocabulary_values, group)


@mcp.tool(annotations=READ_ONLY)
def get_template_format() -> str:
    """The template format reference, field by field, with known params per layer type (markdown)."""
    return library.get_doc("template-format")


@mcp.tool(annotations=READ_ONLY)
def get_sound_cues(category: str | None = None) -> dict[str, Any]:
    """The sound cue vocabulary for `sound_cue` layers: generic cues such as
    charge, buzz, crackle, zap, crack, boom, rumble, ignite, fire, whoosh, impact,
    crash, shatter, wind, shimmer, splash, stream, freeze, squelch, heartbeat,
    whisper, drain and drone, each with what it sounds like (and its character:
    texture, pitch, envelope, layers, tail), one_shot or sustained, plain words
    that map to it, and the phases it suits. Also lists the sound_cue params and
    per-element flavor words (resource spelldirector://docs/sound-design has the
    full sound vocabulary). Optionally filter by category (electric, fire, impact, ...)."""
    return _call(library.get_sound_cues, category)


@mcp.tool(annotations=READ_ONLY)
def validate_template(template: dict[str, Any]) -> dict[str, Any]:
    """Check a template against the schema and the extra rules (beat timing,
    references, keyframes, ranges, unknown params). Returns valid, errors, warnings."""
    return library.validate_template(template)


@mcp.tool(annotations=ToolAnnotations(destructiveHint=False, idempotentHint=True, openWorldHint=False))
def save_template(template: dict[str, Any], overwrite: bool = False) -> dict[str, Any]:
    """Validate and save a template to templates/<element>/, and rebuild the
    viewer's index. Refuses invalid templates. Refuses to replace an existing
    template unless overwrite is true (use it only to revise that same template).
    Returns the saved path and preview URLs for the viewer."""
    return _call(library.save_template, template, overwrite)


@mcp.tool(annotations=ToolAnnotations(destructiveHint=False, openWorldHint=False), structured_output=False)
def breakdown_gif(path: str, name: str | None = None, start_s: float | None = None, end_s: float | None = None,
                  include_images: bool = True) -> list[Any]:
    """Break a reference spell GIF or video (MP4, WebM, MOV) down into timing,
    phase hints, palette, footprint and a camera-view guess, following the GIF
    breakdown playbook. `path` is a file on this machine. start_s and end_s
    (seconds) trim a GIF or video to the spell; videos are sampled at up to 30 fps
    and 20 s. Output goes to breakdowns/<name>/. With include_images, also
    returns the contact sheet and curves chart to look at."""
    result = _call(library.breakdown_reference, path, name, start_s, end_s)
    out: list[Any] = [json.dumps(result, indent=2)]
    if include_images:
        for key in ("contact_sheet", "curves"):
            img = result["images"].get(key)
            if img:
                out.append(Image(path=img))
    return out


@mcp.tool(annotations=ToolAnnotations(destructiveHint=False, idempotentHint=True, openWorldHint=False))
def export_sprites(template_id: str, seed: int = 1, frame: int = 192, fps: int | None = None,
                   views: list[str] | None = None, layers: bool = True, style: str | None = None) -> dict[str, Any]:
    """Export a template as sprite sheets for rebuilding it in a game engine
    (Unity, Godot, ...): all.png for the whole spell and one layer-<id>.png per
    drawn layer, where columns are frames and rows are the views (front, side,
    top, three_quarter), plus a JSON file and a Markdown assembly guide with
    every layer's timing, blend mode and colors, the beats, sound cues, screen
    flashes and camera shake. `frame` is the cell size in px; `fps` defaults to
    the template's. `style` is the art style (stylized, realistic, toon or
    pixel; default the template's own): it sets the sheets' look and adds that
    style's Unity and Godot steps (depth decals, lava flow maps, cel ramps,
    pixel flipbooks) to the guide. Writes to exports/<id>-seed<seed>/ (plus
    -<style> unless stylized) and returns the paths."""
    return _call(library.export_sprites, template_id, seed, frame, fps, views, layers, style)


@mcp.tool(annotations=ToolAnnotations(destructiveHint=False, idempotentHint=True, openWorldHint=False))
def export_spell_zip(template_id: str, seed: int = 1, frame: int = 192, fps: int | None = None,
                     views: list[str] | None = None, style: str | None = None,
                     out_path: str | None = None) -> dict[str, Any]:
    """Export a spell as one .zip, ready to hand to a game engine or to an AI
    building it in Unity or Godot. Inside, under one <id>-seed<seed> folder:
    all.png and a sheet per layer (frames across, views down), the assembly
    guide (<id>.guide.md, read it first) and its JSON, the template, the sound
    cue sheet and sound files, the caster rig (<id>.caster.glb with a
    Mixamo-named skeleton and the casting animation, <id>.timeline.json with
    every event keyed to a bone socket or world point) and render/ (per layer:
    the viewer code, materials, blend state as Unity ShaderLab, GLSL shaders;
    render/PORTING.md maps them to Unity and Godot) and range-guide/ (annotated
    key frames, sizes at gameplay distances). The guide opens with a required
    checklist: whoever builds the spell must use every reference (all four
    views, every sheet, beats, must-read cues, key frames, range guide, render
    notes, rig, timeline, sounds) and check the build against each before
    calling it done. Pass that on. `out_path` is a .zip
    path or a folder (for example the game project's import folder); by
    default the zip goes next to the export folder. Same options as
    export_sprites. Returns the zip path, its size and the file list."""
    return _call(library.export_spell_zip, template_id, seed, frame, fps, views, style, out_path)


@mcp.tool(annotations=ToolAnnotations(destructiveHint=False, idempotentHint=True, openWorldHint=False))
def export_gif(template_id: str, views: list[str] | None = None, seed: int = 1, width: int = 480, fps: int = 20,
               speed: float = 1.0, length: str | None = None, style: str | None = None) -> dict[str, Any]:
    """Export looping animated GIFs of a spell as the viewer shows it (set,
    stand-ins, bloom, art style, camera shake, screen flashes), one per view.
    `views` picks any of front, side, top, three_quarter and quad (the four
    views in one GIF); default all five. `width` in px (height is 3/4 of it),
    `fps` 5-50, `speed` below 1 for slow motion. For an aura, `length` "loop"
    (the default) records its seamless sustain loop and "spell" the whole
    start-up, loop and end. `style`: stylized, realistic, toon or pixel
    (default the template's). Good for sharing or reviewing a spell; for
    engine handoff use export_sprites. Writes to
    exports/<id>-seed<seed>[-<style>]-gifs/ and returns the paths."""
    return _call(library.export_gif, template_id, views, seed, width, fps, speed, length, style)


@mcp.tool(annotations=ToolAnnotations(destructiveHint=False, idempotentHint=True, openWorldHint=False),
          structured_output=False)
def look_at_sprite_sheet(export_dir: str, mode: str = "frame", sheet: str = "all", view: str | None = None,
                         frame: int | None = None, ms: float | None = None, layers: bool = False) -> list[Any]:
    """Look at an exported sprite sheet cell by cell. The sheets have no numbers
    on them, so don't read a whole sheet: this crops cells using the export's
    .spritesheet.json map and labels them. `export_dir` is the export folder
    (from export_sprites). mode "cell": one cell (sheet = layer id or "all",
    view, frame); "frame": one moment in every view (layers=True: also a row per
    layer); "contact": a whole sheet as a labeled grid. `frame` is the spell
    frame (0 = 0 ms), or give `ms`. Returns the image and where it was saved."""
    result = _call(library.look_at_sprite_sheet, export_dir, mode, sheet, view, frame, ms, layers)
    return [json.dumps(result, indent=2), Image(path=result["path"])]


# ---------------------------------------------------------------- resources


def _doc_resource(name: str, title: str) -> None:
    @mcp.resource(f"spelldirector://docs/{name}", name=name, title=title, mime_type="text/markdown")
    def _read() -> str:
        return library.get_doc(name)


_doc_resource("vocabulary", "Director vocabulary")
_doc_resource("template-format", "Template format")
_doc_resource("sound-design", "Sound design vocabulary")
_doc_resource("director-playbook", "Director playbook")
_doc_resource("gif-breakdown-playbook", "GIF breakdown playbook")
_doc_resource("exporting", "Exporting to a game engine")


@mcp.resource("spelldirector://vocabulary/values", name="vocabulary-values", title="Vocabulary values",
              mime_type="application/json")
def vocabulary_values_resource() -> str:
    """Every fixed list of values in the template format, layer params and sound cue ids."""
    return json.dumps(library.get_vocabulary_values(), indent=2)


@mcp.resource("spelldirector://vocabulary/sections", name="vocabulary-sections", title="Vocabulary sections",
              mime_type="application/json")
def vocabulary_sections_resource() -> str:
    """The vocabulary's section ids, for spelldirector://vocabulary/{section}."""
    return json.dumps(library.vocabulary_sections(), indent=2)


@mcp.resource("spelldirector://vocabulary/{section}", name="vocabulary-section", title="Vocabulary section",
              mime_type="text/markdown")
def vocabulary_section_resource(section: str) -> str:
    """One vocabulary section (ids from spelldirector://vocabulary/sections)."""
    return library.get_vocabulary_section(section)["text"]


@mcp.resource("spelldirector://templates", name="templates", title="Spell templates",
              mime_type="application/json")
def templates_resource() -> str:
    """Every spell template: id, name, element, archetype, classification, tags, description."""
    return json.dumps(library.list_templates(), indent=2)


@mcp.resource("spelldirector://templates/{template_id}", name="template", title="Spell template",
              mime_type="application/json")
def template_resource(template_id: str) -> str:
    """One spell template's full JSON (ids from spelldirector://templates)."""
    return json.dumps(library.get_template(template_id), indent=2)


@mcp.resource("spelldirector://schema/0.1.0", name="schema-0.1.0", title="Template JSON Schema 0.1.0",
              mime_type="application/json")
def schema_resource() -> str:
    return json.dumps(library.get_schema("0.1.0"), indent=2)


# ---------------------------------------------------------------- prompts


@mcp.prompt(title="Direct a spell")
def direct_spell(request: str) -> str:
    """Start the director on a loose spell request, e.g. "heavy boss lightning, top-down game"."""
    return (
        f"Spell request: {request}\n\n"
        "Act as the SpellDirector. Follow this playbook exactly:\n\n"
        + library.get_doc("director-playbook")
    )


@mcp.prompt(title="Direct a spell from a GIF or video")
def direct_from_gif(path: str, notes: str = "") -> str:
    """Start the director on a reference GIF or MP4 on this machine."""
    return (
        f"Reference GIF or video: {path}\n"
        + (f"User notes: {notes}\n" if notes else "")
        + "\nAct as the SpellDirector. Call breakdown_gif on the file, then follow the GIF breakdown "
        "playbook and the director playbook below. Learn the character of the reference; don't copy it.\n\n"
        + library.get_doc("gif-breakdown-playbook")
        + "\n\n---\n\n"
        + library.get_doc("director-playbook")
    )


@mcp.prompt(title="Grow the library")
def grow_library(element: str = "lightning", count: int = 3) -> str:
    """Have the director write several varied templates on its own."""
    return (
        f"Write {count} new, varied {element} templates for the library, following the "
        "'Library mode' section of the director playbook below.\n\n"
        + library.get_doc("director-playbook")
    )


# ---------------------------------------------------------------- serving

# Tools that write files or read paths on the server's machine. Over HTTP the
# client is somewhere else, so these are off unless --allow-writes.
WRITE_TOOLS = ("save_template", "breakdown_gif", "export_sprites", "export_spell_zip", "export_gif",
               "look_at_sprite_sheet")
DEFAULT_HTTP_PORT = 47812
TOKEN_ENV = "SPELLDIRECTOR_MCP_TOKEN"


def read_only() -> None:
    """Drop the tools that write files or read local paths."""
    for name in WRITE_TOOLS:
        with contextlib.suppress(Exception):
            mcp.remove_tool(name)


class BearerToken:
    """ASGI wrapper: HTTP requests need `Authorization: Bearer <token>`."""

    def __init__(self, app, token: str):
        self.app = app
        self.expected = f"Bearer {token}".encode()

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            got = dict(scope.get("headers") or []).get(b"authorization", b"")
            if not hmac.compare_digest(got, self.expected):
                await send({"type": "http.response.start", "status": 401,
                            "headers": [(b"content-type", b"text/plain"), (b"www-authenticate", b"Bearer")]})
                await send({"type": "http.response.body", "body": b"missing or wrong bearer token"})
                return
        await self.app(scope, receive, send)


def http_app(host: str = "127.0.0.1", token: str | None = None):
    """The streamable HTTP app at /mcp, behind a bearer token if one is given."""
    app = mcp.streamable_http_app(host=host)
    return BearerToken(app, token) if token else app


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(prog="python -m director.mcp_server",
                                 description="Run the SpellDirector MCP server (stdio by default).")
    ap.add_argument("--http", action="store_true", help="serve over streamable HTTP at /mcp instead of stdio")
    ap.add_argument("--host", default="127.0.0.1",
                    help="address to listen on with --http (0.0.0.0 for other machines; default 127.0.0.1)")
    ap.add_argument("--port", type=int, default=DEFAULT_HTTP_PORT, help=f"port with --http (default {DEFAULT_HTTP_PORT})")
    ap.add_argument("--token", default=os.environ.get(TOKEN_ENV),
                    help=f"require this bearer token over HTTP (default: ${TOKEN_ENV})")
    ap.add_argument("--allow-writes", action="store_true",
                    help="over HTTP, also offer the tools that save templates and write exports on this machine")
    ap.add_argument("--read-only", action="store_true", help="offer only the read tools (also on stdio)")
    with contextlib.redirect_stdout(sys.stderr):  # --help and errors must not hit the MCP channel
        return ap.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if args.read_only or (args.http and not args.allow_writes):
        read_only()
    if not args.http:
        mcp.run()
        return
    import uvicorn

    if args.host not in ("127.0.0.1", "localhost", "::1") and not args.token:
        print(f"warning: serving on {args.host} without a token; anyone who can reach port {args.port} "
              f"can use it (set --token or ${TOKEN_ENV})", file=sys.stderr)
    print(f"SpellDirector MCP on http://{args.host}:{args.port}/mcp"
          + (" (read-only)" if args.read_only or not args.allow_writes else ""), file=sys.stderr)
    uvicorn.run(http_app(args.host, args.token), host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
