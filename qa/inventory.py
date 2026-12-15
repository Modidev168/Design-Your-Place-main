"""Compile project templates and check literal static references and JS syntax."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))
os.environ["DJANGO_SETTINGS_MODULE"] = "myproject.settings"
import django
django.setup()
from django.template.loader import get_template
from django.contrib.staticfiles import finders
from django.contrib import admin

assets = []
for base in ("myapp", "chatbot"):
    for path in (root / base).rglob("*"):
        if path.suffix not in (".js", ".css", ".html"):
            continue
        text = path.read_text(encoding="utf-8-sig")
        if path.suffix == ".js":
            subprocess.run(["node", "--check", str(path)], check=True)
        if path.suffix == ".html":
            get_template(path.relative_to(root / base / "templates").as_posix())
            for static in re.findall(r"""{%\s*static ['"]([^'"]+)['"]""", text):
                assert finders.find(static), static
        assets.append([path.relative_to(root).as_posix(), path.stat().st_size])
models = {m._meta.label: [f.name for f in m._meta.fields] for m in admin.site._registry}
report = root / "qa/evidence/inventory.json"
report.parent.mkdir(exist_ok=True)
report.write_text(json.dumps(dict(assets=sorted(assets), models=models), indent=2),encoding="utf8")
print(len(assets), "assets and templates;", len(models), "registered models")
