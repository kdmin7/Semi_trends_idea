import os
import sys
import subprocess
import shutil
import re
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SCRIPTS_DIR = os.path.join(BASE_DIR, "scripts")
DOCS_DIR = os.path.join(BASE_DIR, "docs")
ASSETS_DIR = os.path.join(BASE_DIR, "assets")

def build_all(html_only=False):
    # 1. Build assets/data.js from output/results.json + enrich.json
    if html_only:
        print("Skipping scripts/build_data.py (--html-only).")
    else:
        build_data_script = os.path.join(SCRIPTS_DIR, "build_data.py")
        if os.path.exists(build_data_script):
            subprocess.run([sys.executable, build_data_script], check=True)

    # 2. Update cache buster in HTML pages to guarantee browser refresh shows new posts/styles
    pages = ["index.html", "dashboard.html"]
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    for p in pages:
        page_path = os.path.join(BASE_DIR, p)
        if os.path.exists(page_path):
            with open(page_path, "r", encoding="utf-8") as f:
                html = f.read()
            updated_html = re.sub(
                r'(?<!<code>)assets/(data\.js|dashboard_meta\.js|dashboard-type\.css)(?:\?v=[^"\'\s<>]+)?',
                rf'assets/\1?v={ts}',
                html,
            )
            if updated_html != html:
                with open(page_path, "w", encoding="utf-8") as f:
                    f.write(updated_html)

    # 3. Sync HTML pages and assets to docs/ for static hosting (e.g. GitHub Pages)
    for p in pages:
        src = os.path.join(BASE_DIR, p)
        if os.path.exists(src):
            dst = os.path.join(DOCS_DIR, p)
            shutil.copy2(src, dst)

    # Copy assets to docs/assets
    docs_assets = os.path.join(DOCS_DIR, "assets")
    if os.path.exists(ASSETS_DIR):
        if os.path.exists(docs_assets):
            shutil.rmtree(docs_assets)
        # 글별 상세 요약(assets/summaries)은 비공개: 공개 사이트(docs/)로 복사하지 않는다
        shutil.copytree(ASSETS_DIR, docs_assets, ignore=shutil.ignore_patterns("summaries"))

    print("All site pages and assets successfully built and synced to docs/!")

if __name__ == "__main__":
    build_all(html_only="--html-only" in sys.argv[1:])
