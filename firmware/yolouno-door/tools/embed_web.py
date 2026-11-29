Import("env")
from pathlib import Path
import gzip

project = Path(env.subst("$PROJECT_DIR"))
web = project / "web"
assets = [
    ("WEB_INDEX", (web / "index.html").read_bytes()),
    ("WEB_CSS", (web / "style.css").read_bytes()),
    ("WEB_JS", (web / "app.js").read_bytes()),
]
lines = ["#pragma once", "// Generated from web/; do not edit."]
for name, data in assets:
    compressed = gzip.compress(data, mtime=0)
    lines.append("static const unsigned char %s[]={%s};" %
                 (name, ",".join(map(str, compressed))))

generated = project / ".pio" / "generated"
generated.mkdir(parents=True, exist_ok=True)
env.Append(CPPPATH=[str(generated)])
header = generated / "web_assets.h"
content = "\n".join(lines) + "\n"
if not header.exists() or header.read_text(encoding="utf-8") != content:
    header.write_text(content, encoding="utf-8")
