"""Install the PhoneAgent Cursor plugin for this user."""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN_SRC = Path(__file__).resolve().parent
PLUGIN_DST = Path.home() / ".cursor" / "plugins" / "local" / "phoneagent"


def _python() -> Path:
    if sys.platform == "win32":
        return ROOT / ".venv" / "Scripts" / "python.exe"
    return ROOT / ".venv" / "bin" / "python"


def install() -> Path:
    python = _python()
    if not python.is_file():
        raise SystemExit(f"PhoneAgent virtualenv is missing: {python}")
    PLUGIN_DST.parent.mkdir(parents=True, exist_ok=True)
    if PLUGIN_DST.exists():
        shutil.rmtree(PLUGIN_DST)
    shutil.copytree(PLUGIN_SRC, PLUGIN_DST, ignore=shutil.ignore_patterns("install.py", "__pycache__"))
    (PLUGIN_DST / "root.txt").write_text(str(ROOT) + "\n", encoding="utf-8")
    mcp = {
        "mcpServers": {
            "phoneagent": {
                "type": "stdio",
                "command": str(python),
                "args": ["-m", "phone_remote.mcp_server"],
                "cwd": str(ROOT),
                "env": {"PYTHONPATH": str(ROOT)},
            }
        }
    }
    (PLUGIN_DST / "mcp.json").write_text(json.dumps(mcp, indent=2) + "\n", encoding="utf-8")
    return PLUGIN_DST


def main() -> int:
    dest = install()
    print(f"Installed PhoneAgent Cursor plugin to {dest}")
    print("Reload the Cursor window, then enable phoneagent under Customize if it is not already on.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
