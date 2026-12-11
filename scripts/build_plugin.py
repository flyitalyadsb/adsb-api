#!/usr/bin/env python3
"""Build the Claude Code plugin and the agent skill from python/, or check they are up to date.

    python3 scripts/build_plugin.py          # write them
    python3 scripts/build_plugin.py --check  # exit 1 if anything is stale (CI, scripts/checks.sh)

What it writes, all from python/src/flyitalyadsb (the one source):
- plugins/flyitalyadsb/bin/flyitalyadsb: the CLI as one executable zip (a Python zipapp, standard
  library only, Python 3.9+), so the plugin needs neither pip nor uv. Stored, not compressed, with fixed
  dates: the same sources always give the same bytes, on any machine.
- plugins/flyitalyadsb/skills/flyitalyadsb-cli/SKILL.md and skills/flyitalyadsb-cli/SKILL.md: copies of
  python/src/flyitalyadsb/SKILL.md (`flyitalyadsb skill` prints the same text).
- the version in plugins/flyitalyadsb/.claude-plugin/plugin.json and .claude-plugin/marketplace.json:
  the package's.
"""

import io
import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "python" / "src" / "flyitalyadsb"
PLUGIN = ROOT / "plugins" / "flyitalyadsb"
BIN = PLUGIN / "bin" / "flyitalyadsb"
SKILL_COPIES = (PLUGIN / "skills" / "flyitalyadsb-cli" / "SKILL.md", ROOT / "skills" / "flyitalyadsb-cli" / "SKILL.md")
PLUGIN_JSON = PLUGIN / ".claude-plugin" / "plugin.json"
MARKETPLACE_JSON = ROOT / ".claude-plugin" / "marketplace.json"

# The zip's entry point: a clear error on an old Python, then the CLI, telling it how it was installed.
MAIN = '''import sys

if sys.version_info < (3, 9):
    sys.stderr.write('{"error": {"code": "python-too-old", "message": "flyitalyadsb needs Python 3.9 or newer", '
                     '"next": "install Python 3.9+, or run: uvx flyitalyadsb"}}\\n')
    sys.exit(1)

from flyitalyadsb import cli  # noqa: E402

cli.CHANNEL = "plugin"
cli.run()
'''
DATE = (1980, 1, 1, 0, 0, 0)


def version():
    text = (SRC / "_version.py").read_text(encoding="utf-8")
    return re.search(r'__version__ = "([^"]+)"', text).group(1)


def zipapp_bytes():
    files = sorted(p for p in SRC.rglob("*") if p.is_file() and "__pycache__" not in p.parts
                   and p.suffix in (".py", ".md", ".typed"))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        entries = [("__main__.py", MAIN.encode())]
        entries += [("flyitalyadsb/" + p.relative_to(SRC).as_posix(), p.read_bytes()) for p in files]
        for name, data in entries:
            info = zipfile.ZipInfo(name, DATE)
            info.external_attr = 0o644 << 16
            info.compress_type = zipfile.ZIP_STORED
            z.writestr(info, data)
    return b"#!/usr/bin/env python3\n" + buf.getvalue()


def with_version(path, v):
    data = json.loads(path.read_text(encoding="utf-8"))
    if path == MARKETPLACE_JSON:
        for plugin in data["plugins"]:
            if plugin["name"] == "flyitalyadsb":
                plugin["version"] = v
    else:
        data["version"] = v
    return (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode()


def wanted():
    v = version()
    skill = (SRC / "SKILL.md").read_bytes()
    out = {BIN: zipapp_bytes()}
    out.update({p: skill for p in SKILL_COPIES})
    out[PLUGIN_JSON] = with_version(PLUGIN_JSON, v)
    out[MARKETPLACE_JSON] = with_version(MARKETPLACE_JSON, v)
    return out


def main():
    check = "--check" in sys.argv[1:]
    stale = []
    for path, data in wanted().items():
        current = path.read_bytes() if path.exists() else None
        executable = path != BIN or (path.exists() and path.stat().st_mode & 0o111 == 0o111)
        if current == data and executable:
            continue
        stale.append(path.relative_to(ROOT).as_posix())
        if not check:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            if path == BIN:
                path.chmod(0o755)
    if check and stale:
        print("stale, run python3 scripts/build_plugin.py: " + ", ".join(stale), file=sys.stderr)
        return 1
    print(("up to date" if not stale else "wrote " + ", ".join(stale)) if not check else "plugin and skill up to date")
    return 0


if __name__ == "__main__":
    sys.exit(main())
