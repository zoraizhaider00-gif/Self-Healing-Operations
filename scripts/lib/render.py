"""Render a ${VAR} template using infra/sites.env plus extra KEY=VALUE args.

Usage: python3 render.py TEMPLATE OUTPUT [KEY=VALUE ...]
Unknown variables are an error (no silent empty substitutions).
"""
import sys
from pathlib import Path
from string import Template

root = Path(__file__).resolve().parents[2]
values = {}
for line in (root / "infra" / "sites.env").read_text().splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.split("=", 1)
        values[k] = v
for arg in sys.argv[3:]:
    k, v = arg.split("=", 1)
    values[k] = v
out = Template(Path(sys.argv[1]).read_text()).substitute(values)
Path(sys.argv[2]).parent.mkdir(parents=True, exist_ok=True)
Path(sys.argv[2]).write_text(out)
