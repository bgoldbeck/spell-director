"""The vocabulary, piece by piece, and the MCP server over HTTP."""

import json
import socket
import subprocess
import sys
import time
from pathlib import Path

import anyio
import pytest

from director import library

ROOT = Path(__file__).resolve().parent.parent


def test_sections_follow_the_doc():
    sections = library.vocabulary_sections()
    ids = [s["id"] for s in sections]
    assert ids[0] == "phases"
    assert {"layers", "gestures", "volumetric", "spell-classification", "sound-cues", "styles"} <= set(ids)
    assert len(ids) == len(set(ids)), "section ids must be unique"
    heads = [line for line in library.get_doc("vocabulary").splitlines() if line.startswith(("## ", "### "))]
    assert len(sections) == len(heads)
    assert next(s for s in sections if s["id"] == "volumetric")["parent"] == "shader-intent"


def test_get_section_by_id_number_title_or_word():
    layers = library.get_vocabulary_section("layers")
    assert layers["text"].startswith("## 5. Layers")
    assert "### Decal words" in layers["text"]  # a ## section holds its subsections
    assert "## 6." not in layers["text"]
    assert library.get_vocabulary_section("5")["id"] == "layers"
    assert library.get_vocabulary_section("Volumetric")["id"] == "volumetric"
    assert library.get_vocabulary_section("timing")["id"] == "timing-words-numbers"
    with pytest.raises(library.LibraryError, match="one of"):
        library.get_vocabulary_section("no-such-thing")
    with pytest.raises(library.LibraryError):
        library.get_vocabulary_section("terms")  # names several sections


def test_values_come_from_the_schema():
    schema = library.get_schema()
    out = library.get_vocabulary_values()
    v = out["values"]
    assert v["element"]["values"] == schema["properties"]["element"]["enum"]
    assert v["beats.phase"]["values"] == ["anticipation", "release", "travel", "impact", "dissipation"]
    assert "spin_throw" in v["gesture.kind"]["values"]
    assert "pbae" in v["classification.area"]["values"]
    assert "scorch" in v["layers[decal].params.shape"]["values"]
    assert "gem" in v["layers[motif].params.shape"]["values"]
    assert "jaggedness" in out["layer_params"]["bolt"]
    assert "crackle" in out["sound_cues"] or "buzz" in out["sound_cues"]
    gestures = library.get_vocabulary_values("gesture")
    assert set(gestures["values"]) == {"gesture.hand", "gesture.kind", "gesture.shape"}
    assert library.get_vocabulary_values("bolt")["layer_params"].keys() == {"bolt"}
    with pytest.raises(library.LibraryError):
        library.get_vocabulary_values("zzz")


def test_lookup_term():
    r = library.lookup_term("ease_in")
    assert r["definitions"][0]["section"] == "2. Intensity curves"
    assert "curve.shape" in r["in_values"]
    assert any(d["section"] == "Timing words → numbers" for d in library.lookup_term("heavy")["definitions"])
    assert library.lookup_term("`Volumetric`")["definitions"]
    bolt = library.lookup_term("bolt")
    assert "layers.type" in bolt["in_values"] and "segments" in bolt["layer_params"]
    assert library.lookup_term("buzz")["sound_cue"]["category"]
    assert "note" in library.lookup_term("qwertyuiop")
    with pytest.raises(library.LibraryError):
        library.lookup_term("  ")


def test_mcp_vocabulary_tools_and_resources():
    from mcp.client import Client

    from director.mcp_server import mcp

    async def run():
        async with Client(mcp) as c:
            tools = {t.name for t in (await c.list_tools()).tools}
            assert {"list_vocabulary_sections", "get_vocabulary_section", "lookup_term",
                    "get_vocabulary_values"} <= tools
            r = await c.call_tool("get_vocabulary_section", {"section": "gestures"})
            assert not r.is_error and "Gestures" in r.structured_content["title"]
            r = await c.call_tool("get_vocabulary_section", {"section": "nope"})
            assert r.is_error
            r = await c.call_tool("lookup_term", {"term": "pbae"})
            assert not r.is_error and "classification.area" in r.structured_content["in_values"]

            uris = {str(x.uri) for x in (await c.list_resources()).resources}
            assert {"spelldirector://vocabulary/values", "spelldirector://vocabulary/sections",
                    "spelldirector://templates", "spelldirector://docs/vocabulary",
                    "spelldirector://docs/exporting"} <= uris
            templates = {str(x.uri_template) for x in (await c.list_resource_templates()).resource_templates}
            assert {"spelldirector://vocabulary/{section}", "spelldirector://templates/{template_id}"} <= templates
            r = await c.read_resource("spelldirector://vocabulary/volumetric")
            assert r.contents[0].text.startswith("### Volumetric")
            r = await c.read_resource("spelldirector://templates/lightning-chain-arc")
            assert json.loads(r.contents[0].text)["archetype"] == "chain"
            r = await c.read_resource("spelldirector://templates")
            assert any(t["id"] == "lightning-sky-strike" for t in json.loads(r.contents[0].text))

    anyio.run(run)


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def http_server():
    port = _free_port()
    proc = subprocess.Popen(
        [sys.executable, "-m", "director.mcp_server", "--http", "--port", str(port), "--token", "s3cret"],
        cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    deadline = time.time() + 30
    while time.time() < deadline:
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                break
        if proc.poll() is not None:
            raise RuntimeError(proc.stderr.read().decode())
        time.sleep(0.1)
    yield f"http://127.0.0.1:{port}/mcp"
    proc.terminate()
    proc.wait(timeout=10)


def test_http_server_is_read_only_and_needs_the_token(http_server):
    from mcp.client import Client
    from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client

    async def run():
        async with create_mcp_http_client() as h:
            assert (await h.post(http_server, json={})).status_code == 401
        async with create_mcp_http_client(headers={"Authorization": "Bearer s3cret"}) as h:
            async with Client(streamable_http_client(http_server, http_client=h)) as c:
                tools = {t.name for t in (await c.list_tools()).tools}
                assert {"get_vocabulary", "lookup_term", "get_template", "validate_template"} <= tools
                assert not tools & {"save_template", "export_spell_zip", "breakdown_gif"}
                r = await c.call_tool("get_vocabulary_values", {"group": "classification"})
                assert "classification.delivery" in r.structured_content["values"]

    anyio.run(run)


def test_texture_rule_is_served():
    section = library.get_vocabulary_section("texture-assets")
    assert "Don't create texture assets with code" in section["text"]
    assert "Codex image generation" in section["text"]
    from director.mcp_server import INSTRUCTIONS
    text = " ".join(INSTRUCTIONS.split())
    assert "Codex image generation" in text and "texture assets with code" in text
