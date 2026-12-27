import glob
import json
import os
import re
from collections import Counter
from datetime import datetime

import storage  # 요약 md 위치(Drive + 로컬) 한곳 관리

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS_PATH = os.path.join(BASE_DIR, "output", "results.json")
ENRICH_PATH = os.path.join(BASE_DIR, "enrich.json")
DATA_JS_PATH = os.path.join(BASE_DIR, "assets", "data.js")
DASHBOARD_META_JS_PATH = os.path.join(BASE_DIR, "assets", "dashboard_meta.js")
DETAIL_DIR = os.path.join(BASE_DIR, "assets", "summaries")

MAX_POINTS = 5


def _norm(s):
    return re.sub(r"[^a-z0-9]+", "", s.lower())


def _clean(s):
    """마크다운 강조 제거 + 카드 innerHTML에서 태그로 해석되지 않도록 꺾쇠 치환."""
    s = re.sub(r"\*\*|__|`", "", s).strip()
    return s.replace("<", "＜").replace(">", "＞")


def _section(text, name):
    m = re.search(r"^##\s*\d*\.?\s*" + name + r"[^\n]*\n(.*?)(?=^##\s|\Z)", text, re.M | re.S)
    return m.group(1) if m else ""


def _bullets(block):
    return [_clean(l.lstrip()[2:]) for l in block.splitlines() if re.match(r"^- ", l)]


def parse_summary_file(path):
    """요약 md → {summary, points, takeaway}. 섹션이 없으면 해당 키는 비워 둔다."""
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()

    execsum = [b for b in _bullets(_section(text, "Executive Summary")) if b]

    insights = _section(text, "Key Insights")
    points = [_clean(h) for h in re.findall(r"^###\s+(.+)$", insights, re.M)]
    if not points:  # 구형 포맷: 최상위 불릿이 곧 항목
        points = [b for b in _bullets(insights) if b]

    takeaway = [b for b in _bullets(_section(text, "Conclusion")) if b]

    m_date = re.search(r"(\d{4}-\d{2}-\d{2})", os.path.basename(path))
    file_date = m_date.group(1) if m_date else None
    t_match = re.search(r"^#\s*(?:\[[^\]]*\]\s*)?(.+)$", text, re.M)
    title_str = t_match.group(1).strip() if t_match else ""

    return {
        "summary": "\n".join(execsum),
        "points": points[:MAX_POINTS],
        "takeaway": "\n".join(takeaway),
        "_detail": parse_detail(text),
        "_head": text[:3000],
        "_title": title_str,
        "_path": path,
        "_date": file_date,
    }


def _md(s):
    """모달 상세용: 마크다운 강조 기호만 제거한다(이스케이프는 클라이언트가 한다)."""
    return re.sub(r"\*\*|__|`", "", s).strip()


def _split_sections(text):
    """'## N. 제목' 단위로 {번호: 본문} 분리. 본문의 '---' 구분선은 제거한다."""
    parts = re.split(r"^##\s*(\d+)\.[^\n]*\n", text, flags=re.M)
    out = {}
    for i in range(1, len(parts) - 1, 2):
        out[int(parts[i])] = re.sub(r"^\s*---\s*$", "", parts[i + 1], flags=re.M).strip("\n")
    return out


def _table(block):
    """첫 마크다운 표 → {head, rows}. 없으면 None."""
    lines = [l.strip() for l in block.splitlines() if l.strip().startswith("|")]
    if len(lines) < 2:
        return None
    cells = [[_md(c) for c in l.strip("|").split("|")] for l in lines]
    rows = [r for r in cells if not all(re.fullmatch(r":?-{2,}:?", c.replace(" ", "")) for c in r)]
    return {"head": rows[0], "rows": rows[1:]}


def _items(block):
    """불릿/번호 목록 → [{label?, text}]. 들여쓴 줄(이어쓰기)은 직전 항목에 붙인다."""
    items = []
    for line in block.splitlines():
        m = re.match(r"^\s*(?:[-*]|\d+\.)\s+(.*)$", line)
        if m and not re.match(r"^\s*\|", line):
            body = m.group(1).strip()
            raw = _md(body)
            lm = re.match(r"^\*\*(.+?)\*\*\s*[:：]?\s*(.*)$", body)
            if lm:
                label = _md(lm.group(1)).rstrip(":：").strip()
                rest = lm.group(2)
                if not rest and body.endswith(":**"):
                    rest = ""
                items.append({"label": label, "text": _md(rest), "raw": raw})
            else:
                items.append({"text": raw, "raw": raw})
        elif items and line.strip() and not line.lstrip().startswith(("#", "|", ">")):
            items[-1]["text"] = (items[-1]["text"] + " " + _md(line)).strip()
    return [i for i in items if i["text"] or i.get("label")]


def _strip(items):
    return [{k: v for k, v in i.items() if k != "raw"} for i in items]


def _plain(items):
    return [i["raw"] for i in items]


def parse_detail(text):
    """요약 md 전체(1~10번 + 헤더 표) → 모달 상세용 구조. 키가 비면 생략한다."""
    sec = _split_sections(text)
    head = text.split("\n## ", 1)[0]
    meta_t = _table(head)
    meta = []
    if meta_t:
        meta = [{"k": r[0], "v": r[1]} for r in meta_t["rows"] if len(r) >= 2 and r[0] != "정리 관점"]

    insights = []
    ins_block = sec.get(2, "")
    for h in re.split(r"^###\s+", ins_block, flags=re.M)[1:]:
        title, _, body = h.partition("\n")
        title = _md(title)
        tm = re.match(r"^\[([^\]]+)\]\s*(.*)$", title)
        insights.append({
            "tag": tm.group(1) if tm else "",
            "title": tm.group(2) if tm else title,
            "items": _strip(_items(body)),
        })
    if not insights and ins_block:  # 구형 포맷: 최상위 불릿
        for it in _items(ins_block):
            tm = re.match(r"^\[([^\]]+)\]\s*(.*)$", it.get("label", ""))
            head, sep, judge = it["text"].partition("필자 판단:")
            rows = []
            if head.strip():
                rows.append({"label": "원문 근거" if sep else "", "text": head.strip().rstrip("。 ")})
            if judge.strip():
                rows.append({"label": "필자 판단", "text": judge.strip()})
            insights.append({"tag": tm.group(1) if tm else "", "title": tm.group(2) if tm else it.get("label", ""),
                             "items": [{k: v for k, v in r.items() if v} for r in rows]})

    topics = []
    for h in re.split(r"^###\s+", sec.get(4, ""), flags=re.M)[1:]:
        title, _, body = h.partition("\n")
        topics.append({"title": _md(title), "items": _strip(_items(body))})

    todos = []
    for line in sec.get(8, "").splitlines():
        m = re.match(r"^\s*-\s*\[([ xX])\]\s*(.*)$", line)
        if m:
            todos.append({"done": m.group(1) != " ", "text": _md(m.group(2))})

    detail = {
        "meta": meta,
        "summary": _strip(_items(sec.get(1, ""))),
        "insights": insights,
        "metrics": _table(sec.get(3, "")),
        "topics": topics,
        "views": _strip(_items(sec.get(5, ""))),
        "limits": _plain(_items(sec.get(6, ""))),
        "conclusion": _strip(_items(sec.get(7, ""))),
        "todos": todos,
        "glossary": _table(sec.get(9, "")),
    }
    return {k: v for k, v in detail.items() if v}


def load_summaries():
    """slug / 정규화 제목 → 파싱 결과. 헤더의 /p/<slug> URL을 우선, 없으면 제목으로 매칭.
    동일 slug가 여러 개일 경우 가장 최신 날짜(_date)의 요약이 우선권을 가짐.
    """
    by_slug, by_title = {}, {}
    for path in storage.summary_files():
        path = str(path)
        info = parse_summary_file(path)
        m = re.search(r"/p/([^\s|)>\]/?#]+)", info["_head"])
        if m:
            slug = m.group(1)
            existing = by_slug.get(slug)
            if not existing or (info.get("_date") or "") >= (existing.get("_date") or ""):
                by_slug[slug] = info
        stem = re.sub(r"^(\d+_)?\d{4}-\d{2}-\d{2}_", "", os.path.basename(path)).replace("_summary.md", "").replace("_", " ")
        for t in (info["_title"], stem):
            if t:
                norm_t = _norm(t)
                existing = by_title.get(norm_t)
                if not existing or (info.get("_date") or "") >= (existing.get("_date") or ""):
                    by_title[norm_t] = info
    return by_slug, by_title


def merge_summaries(results):
    if not storage.summary_files():
        return 0
    by_slug, by_title = load_summaries()
    merged = 0
    # 이전 빌드 잔재 제거 후 글별 상세 데이터 재생성.
    # file://에서도 읽히도록 JSON이 아닌 <script>로 로드하는 .js(window.POST_DETAIL[slug])로 쓴다.
    if os.path.isdir(DETAIL_DIR):
        for old in glob.glob(os.path.join(DETAIL_DIR, "*.json")) + glob.glob(os.path.join(DETAIL_DIR, "*.js")):
            os.remove(old)
    os.makedirs(DETAIL_DIR, exist_ok=True)
    for r in results:
        info = by_slug.get(r["slug"]) or by_title.get(_norm(r.get("title", "")))
        if not info:
            continue
        if info["summary"]:
            r["feed_summary"] = r.get("summary", "")
            r["summary"] = info["summary"]
        if info["points"] and not r.get("points"):
            r["points"] = info["points"]
        if info["takeaway"] and not r.get("takeaway"):
            r["takeaway"] = info["takeaway"]
        if info.get("_title"):
            r["title"] = info["_title"]
        if info.get("_date"):
            cur_date = str(r.get("published_at", ""))[:10]
            if not cur_date or info["_date"] > cur_date:
                r["published_at"] = f"{info['_date']}T00:00:00.000Z" 
        if info.get("_detail"):
            payload = json.dumps(info["_detail"], ensure_ascii=False, separators=(",", ":"))
            with open(os.path.join(DETAIL_DIR, r["slug"] + ".js"), "w", encoding="utf-8") as f:
                f.write("window.POST_DETAIL=window.POST_DETAIL||{};"
                        "window.POST_DETAIL[%s]=%s;\n" % (json.dumps(r["slug"]), payload))
            r["has_detail"] = True
        merged += 1
    return merged


def build_data():
    with open(RESULTS_PATH, "r", encoding="utf-8") as f:
        results = json.load(f)

    enrich = {}
    if os.path.exists(ENRICH_PATH):
        with open(ENRICH_PATH, "r", encoding="utf-8") as f:
            enrich = json.load(f)

    # Ensure enrich fields are merged if missing
    for r in results:
        slug = r.get("slug") or r.get("url", "").rstrip("/").split("/")[-1]
        r["slug"] = slug
        if slug in enrich:
            if not r.get("title_ko"):
                r["title_ko"] = enrich[slug].get("ko")
            if not r.get("category"):
                r["category"] = enrich[slug].get("c")

    merged = merge_summaries(results)
    d = storage.drive_dir()
    print(f"Merged {merged}/{len(results)} posts with {len(storage.summary_files())} summaries (Drive: {d if d else '미연결, 로컬만'})")

    data_json = json.dumps(results, ensure_ascii=False, indent=2)
    js_content = f"/* Auto-generated by scripts/build_data.py — file:// fallback data */\nwindow.POSTS = {data_json};\n"

    os.makedirs(os.path.dirname(DATA_JS_PATH), exist_ok=True)
    with open(DATA_JS_PATH, "w", encoding="utf-8") as f:
        f.write(js_content)

    print(f"Successfully generated {DATA_JS_PATH} with {len(results)} records.")
    build_dashboard_meta(results)


def _safe_json_len(rel_path):
    p = os.path.join(BASE_DIR, rel_path)
    if not os.path.isfile(p):
        return 0
    try:
        with open(p, "r", encoding="utf-8") as f:
            data = json.load(f)
        return len(data) if isinstance(data, (list, dict)) else 0
    except Exception:
        return 0


def _count_files(rel_dir, ext=None, recursive=True):
    root = os.path.join(BASE_DIR, rel_dir)
    if not os.path.isdir(root):
        return 0
    if not recursive:
        return sum(
            1 for f in os.listdir(root)
            if os.path.isfile(os.path.join(root, f)) and (ext is None or f.endswith(ext))
        )
    total = 0
    for _, _, files in os.walk(root):
        for f in files:
            if ext is None or f.endswith(ext):
                total += 1
    return total


def _parse_last_run():
    log_path = os.path.join(BASE_DIR, "logs", "startup_run.log")
    if not os.path.isfile(log_path):
        return {"timestamp": None, "status": "실행 이력 없음"}
    try:
        with open(log_path, "r", encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()[-40:]
        ts = None
        for line in reversed(lines):
            m = re.search(r"\[(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2})\]", line)
            if m:
                ts = m.group(1)
                break
        joined = "\n".join(lines)
        if "크롤링 파이프라인 성공 완료" in joined:
            status = "정상 완료 (최신 상태)" if "새로운 신규 아티클이 없습니다" in joined else "정상 완료 (신규 반영)"
        elif "ERROR" in joined or "실패" in joined:
            status = "점검 필요 (최근 로그 오류)"
        else:
            status = "실행 기록 확인"
        return {"timestamp": ts, "status": status}
    except Exception:
        return {"timestamp": None, "status": "로그 확인 불가"}


def _parse_period_start():
    cfg_path = os.path.join(BASE_DIR, "config", "config.yaml")
    if not os.path.isfile(cfg_path):
        return "2020-01-01"
    try:
        with open(cfg_path, "r", encoding="utf-8") as f:
            m = re.search(r"^\s*start\s*:\s*(\d{4}-\d{2}-\d{2})", f.read(), re.M)
        return m.group(1) if m else "2020-01-01"
    except Exception:
        return "2020-01-01"


def build_dashboard_meta(results):
    """dashboard.html용 실데이터 메타 파일(assets/dashboard_meta.js) 생성. 비밀값·개인정보는 제외한다."""
    catalog_path = os.path.join(BASE_DIR, "docs", "index.json")
    tag_counter = Counter()
    tags_by_slug = {}
    authors_by_slug = {}
    read_time_by_slug = {}
    catalog_count = 0

    if os.path.isfile(catalog_path):
        try:
            with open(catalog_path, "r", encoding="utf-8") as f:
                catalog = json.load(f)
            catalog_count = len(catalog)
            for item in catalog:
                url = item.get("source_url") or ""
                slug = url.rsplit("/p/", 1)[-1].split("?")[0].strip("/") if "/p/" in url else (item.get("slug") or "")
                tags = item.get("tags") or []
                for t in tags:
                    tag_counter[t] += 1
                if slug:
                    if tags and slug not in tags_by_slug:
                        tags_by_slug[slug] = tags[:6]
                    if item.get("author") and slug not in authors_by_slug:
                        authors_by_slug[slug] = item["author"]
                    rt = (item.get("stats") or {}).get("read_time_min")
                    if rt and slug not in read_time_by_slug:
                        read_time_by_slug[slug] = rt
        except Exception as e:
            print(f"[!] docs/index.json 읽기 경고: {e}")

    paid_count = sum(1 for r in results if r.get("paywalled"))
    with_detail_count = sum(1 for r in results if r.get("has_detail"))
    dates = sorted(str(r.get("published_at", ""))[:10] for r in results if r.get("published_at"))

    folder_specs = [
        ("output/semianalysis", "원문·요약 파일", "수집한 Substack 원문(.md)과 요약본(.md)", _count_files("output/semianalysis", ".md", False) + _count_files("output/semianalysis/summary", ".md", False), "데이터"),
        ("docs", "배포 페이지", "GitHub Pages 파일(index.html, dashboard.html), 목록(index.json), 발송 대기(pending.json)", _count_files("docs"), "배포"),
        ("assets", "화면용 데이터", "대시보드·리더가 불러오는 data.js, dashboard_meta.js, 글별 요약 JS", _count_files("assets"), "데이터"),
        ("scripts", "실행 스크립트", "수집, 요약, 사이트 빌드, 메일 발송, Drive 동기화 코드", _count_files("scripts", ".py", False), "코드"),
        ("data", "처리 기록", "이미 가져온 URL 기록(pipeline_history.json)과 메일 발송 기록(sent.json)", _count_files("data"), "기록"),
        ("config", "설정", "수집 대상·기간·Drive 경로(config.yaml)와 발송 설정", _count_files("config"), "설정"),
        ("notes", "사용 문서", "요약·수집·대시보드 운영 메모", _count_files("notes"), "문서"),
        (".agents", "규칙·스킬", "세션 시작 훅, 규칙 파일, 요약·발송 스킬", _count_files(".agents"), "규칙"),
    ]
    folders = [
        {"path": p, "title": title, "desc": desc, "count": cnt, "badge": badge}
        for p, title, desc, cnt, badge in folder_specs
        if os.path.exists(os.path.join(BASE_DIR, p))
    ]

    script_specs = [
        ("scripts/url_monitor_pipeline.py", "수집·요약", "새 글 탐색 → 본문 수집 → 요약 → 로컬·Drive 저장 → 사이트 갱신"),
        ("build_site.py", "사이트 빌드", "data.js·dashboard_meta.js 재생성, 캐시 번호 갱신, docs/ 복사"),
        ("scripts/build_catalog.py", "목록 생성", "요약본에서 태그·저자·읽기 시간을 뽑아 docs/index.json 생성"),
        ("scripts/send_email.py", "메일 발송", "pending.json의 미발송 글을 Resend 메일로 전송"),
        ("scripts/storage.py", "저장 경로", "Google Drive와 로컬 output/semianalysis 경로 규칙 관리"),
        ("scripts/sync_to_gdrive.py", "Drive 동기화", "로컬과 Google Drive 중 한쪽에만 있는 원문·요약본을 맞춰 복사"),
        ("scripts/check_mcp_health.py", "설정·보안 점검", "MCP 설정, API 키 환경변수, Git 키 유출 여부 확인"),
        ("scripts/run_on_startup.py", "부팅 시 실행", "로그온 뒤 4시간 간격으로 수집 → 메일 발송 → Git 푸시 실행 (테스트용 실행 주의)"),
    ]
    active_scripts = [
        {"path": p, "role": role, "desc": desc}
        for p, role, desc in script_specs
        if os.path.isfile(os.path.join(BASE_DIR, p))
    ]

    meta = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "source_name": "SemiAnalysis",
        "source_url": "https://newsletter.semianalysis.com",
        "period_start": _parse_period_start(),
        "latest_published": dates[-1] if dates else None,
        "earliest_published": dates[0] if dates else None,
        "last_run": _parse_last_run(),
        "stats": {
            "posts": len(results),
            "with_detail": with_detail_count,
            "paid": paid_count,
            "free": len(results) - paid_count,
            "raw_md": _count_files("output/semianalysis", ".md", False),
            "summary_md": _count_files("output/semianalysis/summary", ".md", False),
            "catalog": catalog_count,
            "history": _safe_json_len(os.path.join("data", "pipeline_history.json")),
            "sent": _safe_json_len(os.path.join("data", "state", "sent.json")),
            "pending": _safe_json_len(os.path.join("docs", "pending.json")),
            "drive_connected": storage.drive_dir() is not None,
        },
        "top_tags": [[t, c] for t, c in tag_counter.most_common(24)],
        "tags_by_slug": tags_by_slug,
        "authors_by_slug": authors_by_slug,
        "read_time_by_slug": read_time_by_slug,
        "folders": folders,
        "active_scripts": active_scripts,
    }

    meta_json = json.dumps(meta, ensure_ascii=False, indent=2)
    with open(DASHBOARD_META_JS_PATH, "w", encoding="utf-8") as f:
        f.write(f"/* Auto-generated by scripts/build_data.py — live workspace metadata */\nwindow.DASHBOARD_META = {meta_json};\n")
    print(f"Successfully generated {DASHBOARD_META_JS_PATH}.")

if __name__ == "__main__":
    build_data()
