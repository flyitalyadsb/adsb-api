#!/usr/bin/env python3
"""Build the Claude Code plugin and the agent skill from python/, or check they are up to date.

    python3 scripts/build_plugin.py          # write them
    python3 scripts/build_plugin.py --check  # exit 1 if anything is stale (CI, scripts/checks.sh)

What it writes, all from python/src/flyitalyadsb (the one source):
- plugins/flyitalyadsb/bin/flyitalyadsb: a short launcher in plain text (Python 3.9+, standard library
  only) that runs the CLI from plugins/flyitalyadsb/lib/flyitalyadsb/, so the plugin needs neither pip nor
  uv. Everything in the plugin is readable text: the Claude directory holds back compiled or packed files.
- plugins/flyitalyadsb/lib/flyitalyadsb/: copies of the package sources (.py, SKILL.md, py.typed).
- plugins/flyitalyadsb/skills/flyitalyadsb-cli/SKILL.md and skills/flyitalyadsb-cli/SKILL.md: copies of
  python/src/flyitalyadsb/SKILL.md (`flyitalyadsb skill` prints the same text).
- plugins/flyitalyadsb-skill/: the plugin for the Claude directory, which takes no bin/, scripts or programs
  from an organization that is not Verified. Only the skill (worded for `uvx flyitalyadsb`) and the manifest;
  the manifest has no `network` field, which the directory does not accept.
- the version in plugins/flyitalyadsb/.claude-plugin/plugin.json and .claude-plugin/marketplace.json:
  the package's.
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "python" / "src" / "flyitalyadsb"
PLUGIN = ROOT / "plugins" / "flyitalyadsb"
BIN = PLUGIN / "bin" / "flyitalyadsb"
LIB = PLUGIN / "lib" / "flyitalyadsb"
SKILL_COPIES = (PLUGIN / "skills" / "flyitalyadsb-cli" / "SKILL.md", ROOT / "skills" / "flyitalyadsb-cli" / "SKILL.md")
PLUGIN_JSON = PLUGIN / ".claude-plugin" / "plugin.json"
DIR_PLUGIN = ROOT / "plugins" / "flyitalyadsb-skill"
DIR_PLUGIN_JSON = DIR_PLUGIN / ".claude-plugin" / "plugin.json"
DIR_SKILL = DIR_PLUGIN / "skills" / "flyitalyadsb-cli" / "SKILL.md"
DIR_ICON = DIR_PLUGIN / ".claude-plugin" / "icon.png"

# The first paragraph of the skill says the plugin puts the command on the PATH; this plugin does not.
SKILL_PATH_OLD = ("Run `flyitalyadsb <command>`: with the Claude Code plugin it is already on the PATH. Only if "
                  "`command -v flyitalyadsb` finds nothing, use `uvx flyitalyadsb <command>`")
SKILL_PATH_NEW = ("Run `flyitalyadsb <command>` if `command -v flyitalyadsb` finds it (`pip install flyitalyadsb`). "
                  "Otherwise use `uvx flyitalyadsb <command>`")
MARKETPLACE_JSON = ROOT / ".claude-plugin" / "marketplace.json"

# The launcher: a clear error on an old Python, then the CLI from ../lib, telling it how it was installed.
LAUNCHER = '''#!/usr/bin/env python3
"""The flyitalyadsb command of the Claude Code plugin: runs the CLI from ../lib/flyitalyadsb."""

import os
import sys

if sys.version_info < (3, 9):
    sys.stderr.write('{"error": {"code": "python-too-old", "message": "flyitalyadsb needs Python 3.9 or newer", '
                     '"next": "install Python 3.9+, or run: uvx flyitalyadsb"}}\\n')
    sys.exit(1)

sys.dont_write_bytecode = True  # no .pyc files inside the plugin folder
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, "lib"))

from flyitalyadsb import cli  # noqa: E402

cli.CHANNEL = "plugin"
cli.run()
'''


def lib_files():
    return sorted(p for p in SRC.rglob("*") if p.is_file() and "__pycache__" not in p.parts
                  and p.suffix in (".py", ".md", ".typed"))


def version():
    text = (SRC / "_version.py").read_text(encoding="utf-8")
    return re.search(r'__version__ = "([^"]+)"', text).group(1)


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
    out = {BIN: LAUNCHER.encode()}
    out.update({LIB / p.relative_to(SRC): p.read_bytes() for p in lib_files()})
    out.update({p: skill for p in SKILL_COPIES})
    text = skill.decode("utf-8")
    assert SKILL_PATH_OLD in text, "SKILL.md first paragraph changed: update SKILL_PATH_OLD"
    out[DIR_SKILL] = text.replace(SKILL_PATH_OLD, SKILL_PATH_NEW).encode("utf-8")
    out[DIR_PLUGIN_JSON] = with_version(DIR_PLUGIN_JSON, v)
    out[DIR_ICON] = (PLUGIN / ".claude-plugin" / "icon.png").read_bytes()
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
