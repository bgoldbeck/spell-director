# Pulling the vocabulary over MCP

SpellDirector's MCP server hands any MCP client (Claude Code, Claude Desktop, Codex, an AI rebuilding spells in Unity) the spell vocabulary, the template format, the schema and every spell template. It reads the repo's own files every time: `docs/vocabulary.md` for the words, `schemas/template-0.1.0.schema.json` for the exact values, `tools/validate.py` for layer params, `web/sounds/cues.json` for sound cues and `templates/` for spells. Nothing is copied, so editing those files is all it takes to change what clients pull.

## What a client can pull

| To get | Tool | Resource |
|---|---|---|
| The whole vocabulary (markdown) | `get_vocabulary` | `spelldirector://docs/vocabulary` |
| Its sections (ids, titles, parents) | `list_vocabulary_sections` | `spelldirector://vocabulary/sections` |
| One section, e.g. `gestures`, `volumetric`, `texture-assets`, `5` | `get_vocabulary_section` | `spelldirector://vocabulary/{section}` |
| One word: where it's defined, which value lists hold it | `lookup_term` (`"ease_in"`, `"heavy"`, `"pbae"`, `"bolt"`) | |
| The exact values each field takes, layer params, cue ids | `get_vocabulary_values` (optional `group`: `"gesture"`, `"classification"`, `"bolt"`) | `spelldirector://vocabulary/values` |
| Template format, sound design, playbooks, export guide | `get_template_format`, `get_sound_cues` | `spelldirector://docs/{template-format, sound-design, director-playbook, gif-breakdown-playbook, exporting}` |
| The JSON Schema | | `spelldirector://schema/0.1.0` |
| Spells | `list_templates` (filters), `get_template` | `spelldirector://templates`, `spelldirector://templates/{id}` |
| Check a template | `validate_template` | |

The director's writing tools (`save_template`, `breakdown_gif`, `export_*`, `look_at_sprite_sheet`) are there too when the server runs on your own computer; see below.

**Textures:** the vocabulary's *Texture assets* section, the server's instructions and every export's guide tell the AI not to create texture assets with code, and to make them with an image generation tool such as Codex image generation (or use the export's own textures).

## On your own computer (stdio)

This is the usual setup and gives the full director. Use **? Help → Connect** in the viewer, `SpellDirector.exe --setup`, or the by-hand entries in [setup.md](setup.md). From the source folder: `python -m director.mcp_server` (Claude Code picks it up from `.mcp.json` in the repo).

## From anywhere on your network (HTTP)

Run the server in HTTP mode on any machine that stays on (your PC, a TrueNAS box):

```bash
python -m director.mcp_server --http --host 0.0.0.0 --token change-me
# or, without Python:  SpellDirector.exe --mcp --http --host 0.0.0.0 --token change-me
```

Clients connect to `http://<machine>:47812/mcp` and send `Authorization: Bearer change-me`. Options:

| Flag | Meaning |
|---|---|
| `--host` | Address to listen on. Default `127.0.0.1` (this computer only); `0.0.0.0` for the network. |
| `--port` | Default `47812` (the viewer is `47811`). |
| `--token` | Require this bearer token. Defaults to the `SPELLDIRECTOR_MCP_TOKEN` environment variable. Without one, anyone who can reach the port can use it, and the server warns you. |
| `--allow-writes` | Over HTTP the server is **read-only** by default: vocabulary, docs, schema, templates and `validate_template`. This adds the tools that save templates and write exports on the server's disk. |
| `--read-only` | Read tools only, on stdio too. |

Plain HTTP is fine on a home network. To reach it from outside, put it behind a reverse proxy with HTTPS (TrueNAS apps, Caddy, Tailscale) rather than opening the port.

### Connecting clients

Claude Code (for example in your Unity project):

```
claude mcp add --transport http spelldirector-vocab http://truenas.local:47812/mcp --header "Authorization: Bearer change-me"
```

Codex, in `~/.codex/config.toml`:

```toml
[mcp_servers.spelldirector-vocab]
url = "http://truenas.local:47812/mcp"
bearer_token_env_var = "SPELLDIRECTOR_MCP_TOKEN"
```

Claude Desktop's config file only starts local servers, so either use the stdio setup above, or bridge with `mcp-remote` (needs Node):

```json
"spelldirector-vocab": {
  "command": "npx",
  "args": ["mcp-remote", "http://truenas.local:47812/mcp", "--allow-http",
           "--header", "Authorization: Bearer change-me"]
}
```

Custom connectors on claude.ai need an HTTPS address reachable from the internet.

### TrueNAS (Docker)

The repo's `Dockerfile` runs the HTTP server, read-only, on port 47812. On TrueNAS SCALE, open a shell and build it straight from GitHub:

```bash
docker build -t spelldirector-mcp https://github.com/bgoldbeck/spell-director.git#main
```

Then add it as a **Custom App** (Apps → Discover Apps → Custom App, or *Install via YAML*):

```yaml
services:
  spelldirector-mcp:
    image: spelldirector-mcp
    restart: unless-stopped
    ports:
      - "47812:47812"
    environment:
      SPELLDIRECTOR_MCP_TOKEN: change-me
    # To serve your own spells instead of the built-in ones:
    # volumes:
    #   - /mnt/tank/spelldirector/templates:/app/templates:ro
```

Rebuild the image after pulling new spells or vocabulary. Anywhere else with Docker: `docker run -d -p 47812:47812 -e SPELLDIRECTOR_MCP_TOKEN=change-me spelldirector-mcp`.
