"""The director's library: plain Python functions over the template library,
the docs and the breakdown tool.

The MCP server (director/mcp_server.py) is a thin adapter over these, and
they can be used directly from Python or tests. See docs/director-playbook.md.
"""

from __future__ import annotations

import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

# The app's own files (in the packaged exe, PyInstaller's unpack folder).
BUNDLE = Path(__file__).resolve().parent.parent

if str(BUNDLE / "tools") not in sys.path:
    sys.path.insert(0, str(BUNDLE / "tools"))

import app_paths  # noqa: E402

# The user's files: the repo root from source, a folder next to the exe when
# packaged (see tools/app_paths.py). Saved templates and outputs go here.
ROOT = app_paths.library_root()
TEMPLATES = ROOT / "templates"
BREAKDOWNS = ROOT / "breakdowns"
# Read-only templates shipped with the exe; None when they are TEMPLATES itself.
BUILTIN_TEMPLATES = None if app_paths.builtin_templates().resolve() == TEMPLATES.resolve() else app_paths.builtin_templates()
DOCS = BUNDLE / "docs"
SCHEMAS = BUNDLE / "schemas"

import breakdown as _breakdown  # noqa: E402
import build_index as _build_index  # noqa: E402
import export_gif as _export_gif  # noqa: E402
import export_sprites as _export_sprites  # noqa: E402
import range_guide as _range_guide  # noqa: E402
import sheet_cells as _sheet_cells  # noqa: E402
import validate as _validate  # noqa: E402

DOC_FILES = {
    "vocabulary": DOCS / "vocabulary.md",
    "template-format": DOCS / "template-format.md",
    "director-playbook": DOCS / "director-playbook.md",
    "gif-breakdown-playbook": DOCS / "gif-breakdown-playbook.md",
    "sound-design": DOCS / "sound-design.md",
    "exporting": DOCS / "exporting.md",
}

VIEWS = ("front", "side", "top", "three_quarter")
_SAFE_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")


class LibraryError(ValueError):
    """A request the library refuses (bad id, would overwrite, invalid template)."""


# ---------------------------------------------------------------- reading


def _template_dirs() -> list[Path]:
    return [TEMPLATES] + ([BUILTIN_TEMPLATES] if BUILTIN_TEMPLATES else [])


def _template_files() -> list[Path]:
    """Every template file, the user's first; a user file hides a built-in one at the same path."""
    seen: set[str] = set()
    out = []
    for folder in _template_dirs():
        if not folder.is_dir():
            continue
        for p in sorted(p for p in folder.rglob("*.json") if p.name != "index.json"):
            rel = p.relative_to(folder).as_posix()
            if rel not in seen:
                seen.add(rel)
                out.append(p)
    return out


def _relative(path: Path, folder: Path) -> Path | None:
    """path relative to folder (resolved or not), or None if it is not inside it."""
    for base in (folder, folder.resolve()):
        if base in path.parents:
            return path.relative_to(base)
    return None


def _display_path(path: Path) -> str:
    """templates/<element>/<name>.json, wherever the file lives."""
    for folder in _template_dirs():
        rel = _relative(path, folder)
        if rel is not None:
            return "templates/" + rel.as_posix()
    return path.as_posix()


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _find(template_id: str) -> Path | None:
    for path in _template_files():
        try:
            if _load(path).get("id") == template_id:
                return path
        except (OSError, json.JSONDecodeError):
            continue
    return None


CLASS_AXES = ("category", "delivery", "area", "duration")


def _class_matches(cls: dict, filters: dict) -> bool:
    for axis, want in filters.items():
        if not want:
            continue
        if axis == "stage":
            if want not in (cls.get("stages") or []):
                return False
        elif axis == "category":
            if want != cls.get("category") and want not in (cls.get("also") or []):
                return False
        elif cls.get(axis) != want:
            return False
    return True


def list_templates(element: str | None = None, archetype: str | None = None, category: str | None = None,
                   delivery: str | None = None, area: str | None = None, duration: str | None = None,
                   stage: str | None = None) -> list[dict]:
    """Summaries of every template in the library, optionally filtered by element,
    archetype or classification (category also matches `also`; stage is one of
    the template's stages)."""
    filters = {"category": category, "delivery": delivery, "area": area, "duration": duration, "stage": stage}
    out = []
    for path in _template_files():
        try:
            doc = _load(path)
        except (OSError, json.JSONDecodeError):
            continue
        if element and doc.get("element") != element:
            continue
        if archetype and doc.get("archetype") != archetype:
            continue
        if not _class_matches(doc.get("classification") or {}, filters):
            continue
        out.append({
            "id": doc.get("id"),
            "name": doc.get("name"),
            "element": doc.get("element"),
            "archetype": doc.get("archetype"),
            "classification": doc.get("classification"),
            "line": doc.get("line"),
            # An aura's seamless sustain loop, or None for a one-shot.
            "loop_range": doc.get("timing", {}).get("loop_range"),
            "hero_view": doc.get("views", {}).get("hero"),
            "duration_ms": doc.get("timing", {}).get("duration_ms"),
            "tags": doc.get("tags", []),
            "description": doc.get("description", ""),
            "path": _display_path(path),
        })
    return out


def get_template(template_id: str) -> dict:
    """The full template with this id."""
    path = _find(template_id)
    if path is None:
        raise LibraryError(f"no template with id {template_id!r}")
    return _load(path)


def get_doc(name: str) -> str:
    """One of the director's reference docs, by short name (see DOC_FILES)."""
    if name not in DOC_FILES:
        raise LibraryError(f"unknown doc {name!r}; one of {sorted(DOC_FILES)}")
    return DOC_FILES[name].read_text(encoding="utf-8")


def get_sound_cues(category: str | None = None) -> dict:
    """The sound cue vocabulary (web/sounds/cues.json): what each cue sounds like,
    whether it's a one-shot or sustained, the words that map to it and the phases
    it suits. Optionally only one category (electric, fire, impact, ...)."""
    cues = _validate.known_cues()
    if category:
        cues = {k: v for k, v in cues.items() if v.get("category") == category}
    return {
        "cues": {
            k: {f: v.get(f) for f in ("label", "category", "kind", "duration_ms", "describes", "words", "phases", "character")}
            for k, v in cues.items()
        },
        "flavors": _validate.cue_flavors(),
        "design_doc": "resource spelldirector://docs/sound-design: phases and sound roles, words for texture, pitch and envelope, timing and level rules",
        "categories": sorted({v.get("category") for v in _validate.known_cues().values()}),
        "params": {
            "cue": "cue id from this list (required)",
            "gain": "0-1 loudness, default 0.8",
            "pitch": "playback-rate multiplier, 0.5-2, default 1; a {min, max} range varies it per cast",
            "offset_ms": "delay after the beat starts, default 0",
            "duration_ms": "override length; sustained cues otherwise last the layer's beats",
            "repeat_ms": "one-shots only: retrigger every N ms inside each beat (hops, restrikes)",
            "size": "small | medium | large: which sound bank recording plays. small is shorter, higher and lighter (a spark, a dagger), large longer, deeper and heavier (a big AoE, a greatsword). Default: medium, or the closest length when duration_ms is set",
        },
    }


def get_schema(version: str = "0.1.0") -> dict:
    path = SCHEMAS / f"template-{version}.schema.json"
    if not path.is_file():
        raise LibraryError(f"unknown schema version {version!r}")
    return _load(path)


# ---------------------------------------------------------------- vocabulary, piece by piece
#
# The vocabulary lives in docs/vocabulary.md (the words and what they mean) and
# the template schema (the exact values each field takes). These read both, so
# a client can pull one section, one term or one list of values instead of the
# whole document. Nothing here is copied: edit the doc or the schema.

_HEADING = re.compile(r"^(#{2,3})\s+(.+?)\s*$")


def _slug(title: str) -> str:
    """"5. Layers" -> "layers"; "Phases (the shape ...)" -> "phases"; "Timing words → numbers" -> "timing-words-numbers"."""
    title = re.sub(r"^\d+\.\s*", "", title)
    title = re.sub(r"\(.*?\)", "", title)
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")


def _vocab_sections() -> list[dict]:
    """Every ## and ### heading of the vocabulary with its text. A ## section
    holds its ### subsections too."""
    lines = get_doc("vocabulary").splitlines()
    heads = []
    in_code = False
    for i, line in enumerate(lines):
        if line.startswith("```"):
            in_code = not in_code
        m = None if in_code else _HEADING.match(line)
        if m:
            heads.append((i, len(m.group(1)), m.group(2)))
    out: list[dict] = []
    parent = None
    for n, (i, level, title) in enumerate(heads):
        end = len(lines)
        for j, lv, _ in heads[n + 1:]:
            if lv <= level:
                end = j
                break
        number = re.match(r"^(\d+)\.", title)
        if level == 2:
            parent = _slug(title)
        out.append({
            "id": _slug(title),
            "title": title,
            "level": level,
            "number": number.group(1) if number else None,
            "parent": parent if level == 3 else None,
            "text": "\n".join(lines[i:end]).strip() + "\n",
        })
    return out


def vocabulary_sections() -> list[dict]:
    """The vocabulary's sections and subsections (id, title, parent), in order."""
    return [{k: s[k] for k in ("id", "title", "level", "parent")} for s in _vocab_sections()]


def get_vocabulary_section(section: str) -> dict:
    """One section of the vocabulary as markdown. `section` is an id from
    vocabulary_sections ("layers", "gestures"), a title, a section number ("5")
    or a word that names exactly one section."""
    want = (section or "").strip()
    sections = _vocab_sections()
    key = _slug(want)
    for s in sections:
        if want and (s["id"] == key or s["number"] == want or s["title"].lower() == want.lower()):
            return {k: s[k] for k in ("id", "title", "parent", "text")}
    hits = [s for s in sections if key and key in s["id"]]
    if len(hits) == 1:
        s = hits[0]
        return {k: s[k] for k in ("id", "title", "parent", "text")}
    choices = [s["id"] for s in (hits or sections)]
    raise LibraryError(f"no single vocabulary section {section!r}; one of {choices}")


def _table_rows(text: str):
    """(header cells, row cells) for every markdown table row in text."""
    header = None
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            header = None
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if header is None:
            header = cells
        elif all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
            continue
        else:
            yield header, cells


def _cell_words(cell: str) -> set[str]:
    """The words a table's first cell names: "`ease_in`" -> {ease_in}; "heavy / weighty" -> {heavy, weighty}."""
    words = set(re.findall(r"`([^`]+)`", cell))
    plain = re.sub(r"[`*]", "", cell)
    words |= {w.strip() for w in re.split(r"[/,]| or ", plain) if w.strip()}
    words.add(plain.strip())
    return {w.lower() for w in words}


def schema_values() -> dict:
    """Every fixed list of values in the template schema, keyed by where it is
    used ("element", "layers.type", "layers[decal].params.shape", "gesture.kind")."""
    out: dict = {}

    def walk(node, path: list[str]):
        if isinstance(node, dict):
            if "enum" in node and path:
                key = ".".join(path)
                entry = out.setdefault(key, {"values": []})
                entry["values"] += [v for v in node["enum"] if v not in entry["values"]]
                if node.get("description") and "description" not in entry:
                    entry["description"] = node["description"]
            for k, v in node.items():
                if k in ("properties", "$defs"):
                    for name, child in v.items():
                        walk(child, path + [name])
                elif k == "items":
                    walk(v, path)
                elif k in ("allOf", "anyOf", "oneOf"):
                    for sub in v:
                        cond = (sub.get("if") or {}).get("properties", {}).get("type", {}).get("const")
                        if cond and path:
                            walk(sub.get("then", {}), path[:-1] + [f"{path[-1]}[{cond}]"])
                        else:
                            walk(sub, path)
    walk(get_schema(), [])
    return dict(sorted(out.items()))


def get_vocabulary_values(group: str | None = None) -> dict:
    """The exact values the template format accepts, from the schema (elements,
    archetypes, classification, phases, curves, layer types, planes, blends,
    gestures, anchors, materials...), the params each layer type knows and the
    sound cue ids. `group` keeps only lists whose key contains it ("gesture",
    "classification", "layers.type")."""
    values = schema_values()
    params = {k: sorted(v) for k, v in sorted(_validate.KNOWN_PARAMS.items())}
    cues = sorted(_validate.known_cues())
    if group:
        g = group.strip().lower()
        values = {k: v for k, v in values.items() if g in k.lower()}
        params = {k: v for k, v in params.items() if g in ("params", "layer_params", k) or g == f"{k}.params"}
        if g not in ("sound", "sound_cue", "sound_cues", "cue", "cues"):
            cues = []
        if not (values or params or cues):
            raise LibraryError(f"no value list matches {group!r}; keys are {sorted(schema_values())}")
    out = {"values": values, "layer_params": params}
    if cues:
        out["sound_cues"] = cues
    return out


def lookup_term(term: str, limit: int = 20) -> dict:
    """Where a word is defined: rows of the vocabulary, template format and sound
    design tables that name it, and the schema value lists it belongs to. If no
    table defines it, the vocabulary lines that mention it."""
    want = (term or "").strip().strip("`").lower()
    if not want:
        raise LibraryError("give a term to look up")
    limit = max(1, min(int(limit), 100))
    defs = []
    for doc in ("vocabulary", "template-format", "sound-design"):
        text = get_doc(doc)
        section = None
        for block in re.split(r"(?m)^(?=#{1,3} )", text):
            first = block.splitlines()[0] if block else ""
            if first.startswith("#"):
                section = first.lstrip("#").strip()
            for header, cells in _table_rows(block):
                if want in _cell_words(cells[0]):
                    defs.append({
                        "doc": doc,
                        "section": section,
                        "row": {(header[i] if i < len(header) and header[i] else f"col{i + 1}"): c
                                for i, c in enumerate(cells)},
                    })
    in_values = [k for k, v in schema_values().items() if want in [str(x).lower() for x in v["values"]]]
    out: dict = {"term": term, "definitions": defs[:limit], "in_values": in_values}
    if want in _validate.KNOWN_PARAMS:
        out["layer_params"] = sorted(_validate.KNOWN_PARAMS[want])
    if want in {k.lower() for k in _validate.known_cues()}:
        out["sound_cue"] = get_sound_cues()["cues"].get(want)
    if not defs:
        pat = re.compile(r"(?<![a-z0-9_])" + re.escape(want) + r"(?![a-z0-9_])", re.I)
        mentions = []
        for s in _vocab_sections():
            if s["level"] == 2 and any(t["parent"] == s["id"] for t in _vocab_sections()):
                body = s["text"].split("\n### ")[0]
            else:
                body = s["text"]
            for line in body.splitlines()[1:]:
                if pat.search(line):
                    mentions.append({"section": s["id"], "line": line.strip()})
        out["mentions"] = mentions[:limit]
    if not (defs or in_values or out.get("mentions") or out.get("layer_params") or out.get("sound_cue")):
        out["note"] = "not in the vocabulary; see list_vocabulary_sections or get_vocabulary_values"
    return out


# ---------------------------------------------------------------- checking and saving


def validate_template(template: dict) -> dict:
    """Schema + extra rules. Returns {valid, errors, warnings}."""
    if not isinstance(template, dict):
        return {"valid": False, "errors": ["template must be a JSON object"], "warnings": []}
    errors, warnings = _validate.check(template)
    return {"valid": not errors, "errors": errors, "warnings": warnings}


def viewer_url() -> str:
    """Base URL of the local viewer: the running one if there is one (it may
    have moved to another port), else tools/serve.py's port setting."""
    import serve  # tools/serve.py

    running = serve.InstanceLock().running_url()
    # Check it at 127.0.0.1: on Windows, "localhost" can take seconds while IPv6 is tried first.
    if running and serve.is_viewer(running.replace("://localhost:", "://127.0.0.1:"), timeout=0.5):
        return running if running.endswith("/") else running + "/"
    port = os.environ.get("SPELLDIRECTOR_PORT") or serve.DEFAULT_PORT
    return f"http://localhost:{port}/"


def preview_url(template_id: str, view: str | None = None, t_ms: int | None = None) -> str:
    url = f"{viewer_url()}?template={template_id}"
    if view:
        url += f"&view={view}"
    if t_ms is not None:
        url += f"&t={t_ms}"
    return url


def _target_path(doc: dict) -> Path:
    element, tid = doc["element"], doc["id"]
    # Match the existing naming: templates/lightning/sky-strike.json holds id lightning-sky-strike.
    stem = tid[len(element) + 1:] if tid.startswith(element + "-") and len(tid) > len(element) + 1 else tid
    path = (TEMPLATES / element / f"{stem}.json").resolve()
    if TEMPLATES.resolve() not in path.parents:
        raise LibraryError("template path escapes the library")
    return path


def save_template(template: dict, overwrite: bool = False) -> dict:
    """Validate, write templates/<element>/<name>.json and rebuild templates/index.json.

    Refuses invalid templates. Refuses to replace an existing template (same id,
    or a different template at the same path) unless overwrite is true; even
    then it never replaces a template with a different id.
    """
    result = validate_template(template)
    if not result["valid"]:
        raise LibraryError("template is invalid:\n" + "\n".join(f"- {e}" for e in result["errors"]))

    existing = _find(template["id"])
    path = existing or _target_path(template)
    if BUILTIN_TEMPLATES and _relative(path, BUILTIN_TEMPLATES):
        # Built-in templates are read-only: a revision goes to the user's library and hides the built-in one.
        path = TEMPLATES / _relative(path, BUILTIN_TEMPLATES)
    builtin = BUILTIN_TEMPLATES / _relative(path, TEMPLATES) if BUILTIN_TEMPLATES else None
    occupant = path if path.exists() else builtin if builtin and builtin.exists() else None
    if occupant is not None:
        current = _load(occupant)
        if current.get("id") != template["id"]:
            raise LibraryError(f"{_display_path(occupant)} already holds template {current.get('id')!r}")
        if not overwrite:
            raise LibraryError(f"template {template['id']!r} already exists; pass overwrite=true to revise it")

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(template, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    # Not build_index.main(): it prints, and stdout is the MCP stdio channel.
    (TEMPLATES / "index.json").write_text(json.dumps(_build_index.build(TEMPLATES), indent=2) + "\n", encoding="utf-8")
    return {
        "saved": True,
        "id": template["id"],
        "path": _display_path(path),
        "file": str(path),
        "replaced": existing is not None,
        "warnings": result["warnings"],
        "preview_url": preview_url(template["id"], template.get("views", {}).get("hero")),
        "preview_all_views_url": preview_url(template["id"], "quad"),
    }


# ---------------------------------------------------------------- references


def breakdown_reference(path: str, name: str | None = None, start_s: float | None = None,
                        end_s: float | None = None) -> dict:
    """Run the breakdown tool on a reference GIF or video (MP4, WebM, MOV...);
    output goes to breakdowns/<name>/. start_s/end_s (seconds) trim it."""
    src = Path(path).expanduser()
    if not src.is_file():
        raise LibraryError(f"no such file: {path}")
    name = name or re.sub(r"[^a-z0-9-]+", "-", src.stem.lower()).strip("-") or "reference"
    if not _SAFE_NAME.match(name):
        raise LibraryError(f"name must be kebab-case: {name!r}")
    out = BREAKDOWNS / name
    try:
        result = _breakdown.breakdown(src, out, start_s=start_s or 0.0, end_s=end_s)
    except ValueError as exc:
        raise LibraryError(str(exc)) from exc
    images = {k: str(out / v) for k, v in result["images"].items() if isinstance(v, str)}
    return {
        "summary": _breakdown.summary(result),
        "out_dir": str(out),
        "breakdown_json": str(out / "breakdown.json"),
        "images": images,
        "gif": result["gif"],
        "timing": result["timing"],
        "space": result["space"],
        "palette": result["palette"],
        "frame_count": len(result["frames"]),
    }


# ---------------------------------------------------------------- export


def export_sprites(template_id: str, seed: int = 1, frame: int = 192, fps: int | None = None,
                   views: list[str] | None = None, layers: bool = True, style: str | None = None) -> dict:
    """Export a template as sprite sheets for a game engine: all.png (the whole
    spell) and layer-<id>.png per drawn layer (columns are frames, rows are the
    views), plus <id>.spritesheet.json and an assembly guide <id>.guide.md.
    `style` (stylized, realistic, toon, pixel; default the template's own)
    sets the look of the sheets and the per-style engine recipe in the guide.
    Goes to exports/<id>-seed<seed>/ (plus -<style> unless stylized). Needs
    Playwright and a browser (requirements-export.txt)."""
    if _find(template_id) is None:
        raise LibraryError(f"no template with id {template_id!r}")
    if not 32 <= frame <= 1024:
        raise LibraryError("frame must be between 32 and 1024 px")
    if style is not None and style not in _export_sprites.STYLES:
        raise LibraryError(f"unknown style {style!r}; use {', '.join(_export_sprites.STYLES)}")
    try:
        # Playwright's sync API refuses to run inside an asyncio loop (the MCP server), so use a thread.
        with ThreadPoolExecutor(max_workers=1) as pool:
            res = pool.submit(_export_sprites.export, template_id, seed=seed, frame=frame, fps=fps,
                              views=views, layers=layers, style=style).result()
    except _export_sprites.ExportError as exc:
        raise LibraryError(str(exc)) from exc
    m = res["manifest"]
    return {
        "out_dir": res["out"],
        "files": res["files"],
        "guide": next((f for f in res["files"] if f.endswith(".guide.md")), None),
        "frame_count": m["frame_count"],
        "fps": m["fps"],
        "view_rows": m["view_rows"],
        "style": (m.get("style") or {}).get("id", "stylized"),
        "sheets": [{k: sh[k] for k in ("image", "first_frame", "frame_count", "start_ms", "end_ms")} for sh in m["sheets"]],
    }


# Told to whoever opens the zip (the receiving AI reads the tool result too).
USE_EVERY_REFERENCE = (
    "Read the guide first and follow its 'Use every reference (required)' checklist: study every "
    "reference in this export (all four camera views, the whole-spell and per-layer sheets, beats, "
    "must-read cues, key frames, the range guide, render notes, caster rig and timeline, sounds), "
    "build one layer at a time, and check the build against each item before calling it done. "
    "Report each checklist item with what was compared and the result."
)


def export_spell_zip(template_id: str, seed: int = 1, frame: int = 192, fps: int | None = None,
                     views: list[str] | None = None, style: str | None = None, out_path: str | None = None,
                     range_guide: bool = True) -> dict:
    """Export a spell as one .zip for a game engine: everything export_sprites
    writes (sheets per layer, guide, JSON, template, sounds, the caster rig
    GLB, timeline and clip, and render/ notes with the code and shaders that
    drew each layer), plus the range guide (range-guide/: annotated key
    frames and how wide each part reads at gameplay distances), packed as
    <folder>/<files>. `out_path` is a .zip path or a folder to put
    <folder>-sprites.zip in (default: next to the export folder). Returns the
    zip's path plus what's inside."""
    res = export_sprites(template_id, seed, frame, fps, views, True, style)
    folder = Path(res["out_dir"])
    warnings = []
    if range_guide:
        try:
            with ThreadPoolExecutor(max_workers=1) as pool:
                rg = pool.submit(_range_guide.guide, template_id, seed=seed, style=style,
                                 out=folder / "range-guide").result()
            res["files"] = res["files"] + rg["files"]
        except Exception as exc:  # noqa: BLE001 - the sheets are still worth handing over
            warnings.append(f"no range guide in the zip ({exc}); make one with: python tools/range_guide.py {template_id}")
    zpath = _export_sprites.zip_folder(res["out_dir"], out_path)
    rel = [Path(f).relative_to(folder).as_posix() for f in res["files"]]
    out = {
        "zip": str(zpath),
        "size_bytes": zpath.stat().st_size,
        "out_dir": res["out_dir"],
        "guide": Path(res["guide"]).relative_to(folder).as_posix() if res["guide"] else None,
        "read_first": [r for r in rel if r == "README.md"] + [r for r in rel if r.endswith(".guide.md")] + [r for r in rel if r == "render/PORTING.md"],
        "instructions": USE_EVERY_REFERENCE,
        "contents": rel,
        "frame_count": res["frame_count"],
        "fps": res["fps"],
        "view_rows": res["view_rows"],
        "style": res["style"],
    }
    if warnings:
        out["warnings"] = warnings
    return out


def export_gif(template_id: str, views: list[str] | None = None, seed: int = 1, width: int = 480, fps: int = 20,
               speed: float = 1.0, length: str | None = None, style: str | None = None) -> dict:
    """Export animated GIFs of the spell as the viewer shows it, one per view
    (front, side, top, three_quarter, and quad = all four in one GIF; default
    all five). Auras record their seamless loop unless length is "spell".
    Goes to exports/<id>-seed<seed>[-<style>]-gifs/."""
    if _find(template_id) is None:
        raise LibraryError(f"no template with id {template_id!r}")
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:  # Playwright's sync API can't run in the MCP event loop
            res = pool.submit(_export_gif.export, template_id, views=views, seed=seed, width=width, fps=fps,
                              speed=speed, length=length, style=style).result()
    except _export_sprites.ExportError as exc:
        raise LibraryError(str(exc)) from exc
    m = res["manifest"]
    return {
        "out_dir": res["out"],
        "files": res["files"],
        "views": [g["view"] for g in m["gifs"]],
        "frame_count": m["frame_count"],
        "fps": m["fps"],
        "size": [m["width"], m["height"]],
        "length": m["length"],
        "time_range_ms": [m["start_ms"], m["end_ms"]],
        "style": m["style"],
    }


def look_at_sprite_sheet(export_dir: str, mode: str = "frame", sheet: str = "all", view: str | None = None,
                         frame: int | None = None, ms: float | None = None, layers: bool = False) -> dict:
    """Crop an exported sprite sheet into something a model can look at, using
    its .spritesheet.json map: mode "cell" (one cell, enlarged), "frame" (one
    moment in every view; layers=True adds a row per layer sheet) or "contact"
    (a whole sheet as a grid, each cell labeled with frame, ms and view).
    Writes the PNG to <export_dir>/ai/ and returns its path."""
    try:
        res = _sheet_cells.look(export_dir, mode, sheet, view, frame, ms, layers)
        m, _ = _sheet_cells.load(export_dir)
    except _sheet_cells.SheetError as exc:
        raise LibraryError(str(exc)) from exc
    return {
        **res,
        "frame_count": m["frame_count"],
        "frame_ms": m["frame_ms"],
        "view_rows": m["view_rows"],
        "sheets": [{k: s[k] for k in ("id", "first_frame", "frame_count", "start_ms", "end_ms")} for s in m["sheets"]],
    }
