#!/usr/bin/env python3
"""Dashboard typography audit / auto-patch / before-after capture.

Exit code: 0 pass, 1 violations, 2 runtime error.
No external API, no secrets, no paid quota. Network is blocked unless --allow-network.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import re
import sys
import time
from pathlib import Path

VERSION = "1.0.0"
PATCH_ID = "dashboard-standard-patch"
UNITS = r"(?:GB/s|TB/s|Gbps|Mbps|GiB|GB|TB|MB|KB|Gb|Mb|GHz|MHz|TOPS/W|TOPS|mW|W|mV|V|ns|ms|℃|°C|nm|mm)"
NUM_UNIT = re.compile(r"(?<![A-Za-z0-9_.])(\d[\d,.]*)[ \t]+(" + UNITS + r")(?![A-Za-z0-9/])")

log = logging.getLogger("typecheck")


class JsonFormatter(logging.Formatter):
    def format(self, r):
        return json.dumps({"ts": round(r.created, 3), "level": r.levelname, "msg": r.getMessage(),
                           **getattr(r, "kv", {})}, ensure_ascii=False)


def info(msg, **kv):
    log.info(msg, extra={"kv": kv})


AUDIT_JS = r"""
(cfg) => {
  const out = [], skipped = {contrast: 0};
  const HANGUL = /[\uAC00-\uD7A3]/, CJK = /[\uAC00-\uD7A3\u3040-\u30FF\u4E00-\u9FFF]/g;
  const UNIT = new RegExp(cfg.unit, 'g');
  const path = el => {
    const p = [];
    while (el && el.nodeType === 1 && el !== document.documentElement) {
      if (el.id && /^[A-Za-z][\w-]*$/.test(el.id)) { p.unshift('#' + el.id); return p.join(' > '); }
      let i = 1, s = el;
      while ((s = s.previousElementSibling)) if (s.tagName === el.tagName) i++;
      p.unshift(el.tagName.toLowerCase() + ':nth-of-type(' + i + ')');
      el = el.parentElement;
    }
    return p.join(' > ');
  };
  const add = (rule, sev, el, detail, fix) =>
    out.push({rule, sev, selector: path(el), text: (el.textContent || '').trim().slice(0, 50), detail, fix: fix || null});
  const visible = el => {
    const s = getComputedStyle(el), r = el.getBoundingClientRect();
    return s.display !== 'none' && s.visibility !== 'hidden' && r.width > 1 && r.height > 1;
  };
  const blockOf = el => {
    while (el.parentElement && ['inline', 'contents'].includes(getComputedStyle(el).display)) el = el.parentElement;
    return el;
  };
  const groups = new Map(), owners = new Set();
  const tw = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let n;
  while ((n = tw.nextNode())) {
    const p = n.parentElement;
    if (!n.data.trim() || !p || p.closest('script,style,noscript,svg,template') || !visible(p)) continue;
    owners.add(p);
    const b = blockOf(p);
    if (!groups.has(b)) groups.set(b, []);
    groups.get(b).push(n);
  }

  // R01 minimum size, R12 contrast (WCAG 1.4.3)
  const cv = document.createElement('canvas'); cv.width = cv.height = 1;
  const cx = cv.getContext('2d', {willReadFrequently: true});
  const rgba = c => { cx.clearRect(0,0,1,1); cx.fillStyle = c; cx.fillRect(0,0,1,1);
    const d = cx.getImageData(0,0,1,1).data; return [d[0], d[1], d[2], d[3] / 255]; };
  const over = (top, bot) => [0,1,2].map(i => top[i]*top[3] + bot[i]*(1-top[3])).concat(1);
  const lum = c => { const f = v => { v /= 255; return v <= .04045 ? v/12.92 : Math.pow((v+.055)/1.055, 2.4); };
    return .2126*f(c[0]) + .7152*f(c[1]) + .0722*f(c[2]); };
  for (const el of owners) {
    const s = getComputedStyle(el), fs = parseFloat(s.fontSize);
    if (fs < cfg.minFont - 0.01 && !el.closest('sup,sub'))
      add('R01', 'error', el, `font-size ${fs}px < ${cfg.minFont}px`, {'font-size': cfg.minFont + 'px'});
    const layers = []; let e = el, img = false;
    while (e) { const st = getComputedStyle(e);
      if (st.backgroundImage !== 'none') { img = true; break; }
      const c = rgba(st.backgroundColor); if (c[3] > 0) layers.push(c);
      if (c[3] >= 1) break; e = e.parentElement; }
    if (img) { skipped.contrast++; continue; }
    let bg = [255,255,255,1];
    for (let i = layers.length - 1; i >= 0; i--) bg = over(layers[i], bg);
    const fg = over(rgba(s.color), bg), a = lum(fg), b = lum(bg);
    const ratio = (Math.max(a,b)+.05) / (Math.min(a,b)+.05);
    const large = fs >= 24 || (fs >= 18.66 && parseInt(s.fontWeight) >= 700);
    const need = large ? 3 : 4.5;
    if (ratio < need) add('R12', 'error', el, `contrast ${ratio.toFixed(2)}:1 < ${need}:1`);
  }

  // line-level checks
  for (const [el, nodes] of groups) {
    const s = getComputedStyle(el), fs = parseFloat(s.fontSize);
    let str = ''; const line = []; let cur = 0, cy = null;
    for (const node of nodes) {
      const fz = parseFloat(getComputedStyle(node.parentElement).fontSize);
      for (let i = 0; i < node.data.length && str.length < 4000; i++) {
        const rg = document.createRange(); rg.setStart(node, i); rg.setEnd(node, i + 1);
        const rc = [...rg.getClientRects()].find(r => r.width > 0);
        let ch = node.data[i];
        if (rc) {
          const y = rc.top + rc.height / 2;
          if (cy === null) cy = y; else if (y > cy + fz * 0.6) { cur++; cy = y; }
        }
        str += ch; line.push(cur);
      }
    }
    const lines = cur + 1, tag = el.tagName;
    const heading = /^H[1-6]$/.test(tag) || fs >= 20;
    const scan = !!el.closest('table,nav,button,.scan,[data-density="scan"],.kpi,small,.caption');

    if (s.textAlign === 'justify' && lines > 1) add('R04', 'error', el, 'justified text', {'text-align': 'left'});

    for (let i = 1; i < str.length; i++)
      if (line[i] !== line[i-1] && HANGUL.test(str[i]) && HANGUL.test(str[i-1])) {
        add('R05', 'error', el, `word split: "${str.slice(Math.max(0,i-5), i)}|${str.slice(i, i+5)}"`,
            {'word-break': 'keep-all', 'overflow-wrap': 'break-word'});
        break;
      }
    for (const m of str.matchAll(UNIT))
      if (line[m.index] !== line[m.index + m[0].length - 1])
        add('R08', 'error', el, `number/unit split: "${m[0]}"`);

    if (lines < 2) continue;
    const rect = el.getBoundingClientRect();
    const perLine = Array.from({length: lines}, () => '');
    [...str].forEach((c, i) => { if (line[i] !== undefined) perLine[line[i]] += c; });
    const longest = Math.max(...perLine.map(t => t.trim().replace(/\s+/g, ' ').length));
    const nonSpace = str.replace(/\s/g, '');
    const isCjk = (nonSpace.match(CJK) || []).length / Math.max(1, nonSpace.length) > 0.3;
    const limit = isCjk ? cfg.cjkMeasure : cfg.latinMeasure;
    if (longest > limit)
      add('R03', 'warn', el, `${longest} chars/line > ${limit}`,
          {'max-width': Math.floor(rect.width * limit / longest * 0.97) + 'px'});

    // line pitch, measured from the computed line-height (normal ~= 1.2)
    const lh = s.lineHeight === 'normal' ? 1.2 : parseFloat(s.lineHeight) / fs;
    const min = heading ? 1.15 : scan ? 1.35 : 1.5;
    if (lh < min - 0.005) add('R02', 'warn', el, `line-height ${lh.toFixed(2)} < ${min}`, {'line-height': String(min)});

    const last = perLine[lines-1].trim(), words = str.trim().split(/\s+/).length;
    if (/^(P|LI|H1|H2|H3|H4)$/.test(tag) && words >= 4 && last && !/\s/.test(last))
      add('R07', 'warn', el, `last line has one word: "${last}"`,
          {'text-wrap': /^H/.test(tag) ? 'balance' : 'pretty'});
  }

  // R06 subheading proximity
  for (const h of document.querySelectorAll('h2,h3,h4,h5,h6')) {
    const a = h.previousElementSibling, b = h.nextElementSibling;
    if (!a || !b || !visible(h) || !visible(a) || !visible(b)) continue;
    const r = h.getBoundingClientRect(), up = r.top - a.getBoundingClientRect().bottom,
          dn = b.getBoundingClientRect().top - r.bottom;
    if (up < -0.5 || dn < -0.5 || up > dn + 0.5) continue;
    const mt = parseFloat(getComputedStyle(h).marginTop) || 0;
    add('R06', 'warn', h, `gap above ${up.toFixed(0)}px <= below ${dn.toFixed(0)}px`,
        {'margin-top': Math.ceil(mt + dn - up + 8) + 'px'});
  }

  // R09 tabular figures
  for (const c of document.querySelectorAll('td,.kpi,.num')) {
    if (!visible(c) || !/^[\s$₩€+\-−]*\d[\d,.\s]*[%A-Za-z/℃°억조만원]*\s*$/.test(c.textContent)) continue;
    if (!getComputedStyle(c).fontVariantNumeric.includes('tabular-nums'))
      add('R09', 'warn', c, 'number without tabular-nums', {'font-variant-numeric': 'tabular-nums'});
  }

  // R11 page overflow
  const sw = document.documentElement.scrollWidth, vw = document.documentElement.clientWidth;
  if (sw > vw + 1) add('R11', 'error', document.body, `page scrolls sideways: ${sw}px > ${vw}px`);
  return {findings: out, skipped};
}
"""

CLIP_JS = r"""
() => [...document.body.querySelectorAll('*')].map((el, i) => {
  const s = getComputedStyle(el);
  const hx = ['hidden','clip'].includes(s.overflowX) && el.scrollWidth > el.clientWidth + 1;
  const hy = ['hidden','clip'].includes(s.overflowY) && el.scrollHeight > el.clientHeight + 1;
  return (hx || hy) && el.textContent.trim() && el.clientWidth > 1
    ? {i, tag: el.tagName.toLowerCase(), text: el.textContent.trim().slice(0, 50)} : null;
}).filter(Boolean)
"""

# WCAG 2.2 SC 1.4.12 override values
SPACING_CSS = ("*{line-height:1.5!important;letter-spacing:.12em!important;word-spacing:.16em!important}"
               "p{margin-bottom:2em!important}")


def launch(p):
    try:
        return p.chromium.launch()
    except Exception:  # bundled browser missing: use installed Chrome
        return p.chromium.launch(channel="chrome")


def goto(page, url, timeout_ms, attempts):
    for n in range(attempts):
        try:
            page.goto(url, wait_until="load", timeout=timeout_ms)
            page.evaluate("() => Promise.race([document.fonts.ready, new Promise(r => setTimeout(r, 5000))])")
            return
        except Exception as e:
            if n == attempts - 1:
                raise
            delay = 2 ** n
            log.warning("load failed, retrying", extra={"kv": {"attempt": n + 1, "sleep_s": delay, "error": str(e)[:200]}})
            time.sleep(delay)


def audit(url, a, shot_prefix=None):
    from playwright.sync_api import sync_playwright
    cfg = {"minFont": a.min_font, "cjkMeasure": a.cjk_measure, "latinMeasure": a.latin_measure,
           "unit": NUM_UNIT.pattern}
    result = {"findings": [], "skipped": {"contrast": 0}, "blocked_requests": 0}
    with sync_playwright() as p:
        browser = launch(p)
        try:
            for width in a.widths:
                ctx = browser.new_context(viewport={"width": width, "height": 900})
                page = ctx.new_page()
                page.set_default_timeout(a.timeout * 1000)
                if not a.allow_network:
                    def block(route):
                        result["blocked_requests"] += 1
                        route.abort()
                    page.route(re.compile(r"^https?://"), block)
                goto(page, url, a.timeout * 1000, a.retries)
                r = page.evaluate(AUDIT_JS, cfg)
                for f in r["findings"]:
                    f["width"] = width
                result["findings"] += r["findings"]
                result["skipped"]["contrast"] += r["skipped"]["contrast"]
                if shot_prefix:
                    page.screenshot(path=f"{shot_prefix}_{width}.png", full_page=True)
                before = page.evaluate(CLIP_JS)
                page.add_style_tag(content=SPACING_CSS)
                after = page.evaluate(CLIP_JS)
                seen = {c["i"] for c in before}
                for c in before:
                    result["findings"].append({"rule": "R13", "sev": "warn", "width": width, "selector": c["tag"],
                                               "text": c["text"], "detail": "text clipped/truncated", "fix": None})
                for c in after:
                    if c["i"] not in seen:
                        result["findings"].append({"rule": "R10", "sev": "error", "width": width, "selector": c["tag"],
                                                   "text": c["text"], "detail": "clipped under WCAG 1.4.12 spacing",
                                                   "fix": None})
                info("audited", width=width, findings=len(result["findings"]))
                ctx.close()
        finally:
            browser.close()
    return result


def bind_units(html: str) -> str:
    """Join number+unit with &nbsp; in visible text only (tags, script, style, pre, textarea untouched)."""
    parts = re.split(r"(<(?:script|style|pre|textarea)\b.*?</(?:script|style|pre|textarea)\s*>|<!--.*?-->|<[^>]*>)",
                     html, flags=re.S | re.I)
    for i in range(0, len(parts), 2):
        parts[i] = NUM_UNIT.sub(r"\1&nbsp;\2", parts[i])
    return "".join(parts)


def build_patch(findings) -> str:
    rules: dict[str, dict[str, str]] = {}
    for f in findings:
        if not f["fix"] or not f["selector"]:
            continue
        d = rules.setdefault(f["selector"], {})
        for k, v in f["fix"].items():
            if k in ("max-width", "margin-top") and k in d:
                pick = min if k == "max-width" else max
                v = pick(d[k], v, key=lambda s: int(s[:-2]))
            d[k] = v
    return "\n".join(f"{sel}{{{';'.join(f'{k}:{v}!important' for k, v in sorted(d.items()))}}}"
                     for sel, d in sorted(rules.items()))


def apply_patch(html: str, css: str) -> str:
    """Idempotent: an existing patch block is merged once, never duplicated."""
    pat = re.compile(rf'<style id="{PATCH_ID}">(.*?)</style>\n?', re.S)
    old = pat.search(html)
    merged = "\n".join(x for x in [(old.group(1).strip() if old else ""), css] if x)
    html = bind_units(pat.sub("", html))
    block = f'<style id="{PATCH_ID}">\n{merged}\n</style>\n'
    m = re.search(r"</head\s*>", html, re.I)
    return html[:m.start()] + block + html[m.start():] if m else html + block


def atomic_write(path: Path, data: str):
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(data, encoding="utf-8")
    os.replace(tmp, path)


def side_by_side(before: str, after: str, out: str):
    from PIL import Image, ImageDraw
    a, b = Image.open(before).convert("RGB"), Image.open(after).convert("RGB")
    gap, head = 24, 32
    canvas = Image.new("RGB", (a.width + b.width + gap, max(a.height, b.height) + head), (120, 120, 120))
    draw = ImageDraw.Draw(canvas)
    draw.text((8, 10), "BEFORE", fill="white")
    draw.text((a.width + gap + 8, 10), "AFTER", fill="white")
    canvas.paste(a, (0, head))
    canvas.paste(b, (a.width + gap, head))
    canvas.save(out)


def run_key(src: Path, a) -> str:
    h = hashlib.sha256()
    h.update(json.dumps([VERSION, a.widths, a.min_font, a.cjk_measure, a.latin_measure, a.fix,
                         a.allow_network, a.fail_on]).encode())
    deps = sorted(x for x in src.parent.rglob("*")
                  if x.suffix.lower() in {".css", ".js", ".json", ".woff", ".woff2"} and x.is_file()
                  and a.out.resolve() not in x.resolve().parents)
    for f in [src, Path(__file__), *deps]:
        h.update(f.read_bytes())
    return h.hexdigest()


def exit_code(findings, fail_on) -> int:
    bad = {"error"} if fail_on == "error" else {"error", "warn"}
    return 1 if any(f["sev"] in bad for f in findings) else 0


def summarize(findings):
    s = {}
    for f in findings:
        s[f["rule"]] = s.get(f["rule"], 0) + 1
    return dict(sorted(s.items()))


def parse(argv):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input", help="local .html file, or URL (needs --allow-network)")
    ap.add_argument("--out", type=Path, default=Path("typecheck_out"))
    ap.add_argument("--widths", type=lambda s: [int(x) for x in s.split(",")], default=[390, 1440])
    ap.add_argument("--fix", action="store_true", help="write <name>.fixed.html next to input; original untouched")
    ap.add_argument("--fail-on", choices=["error", "warn"], default="error")
    ap.add_argument("--min-font", type=float, default=12)
    ap.add_argument("--cjk-measure", type=int, default=40)
    ap.add_argument("--latin-measure", type=int, default=80)
    ap.add_argument("--timeout", type=int, default=30, help="seconds per page operation")
    ap.add_argument("--retries", type=int, default=3)
    ap.add_argument("--allow-network", action="store_true")
    ap.add_argument("--force", action="store_true", help="ignore cached result")
    ap.add_argument("--dry-run", action="store_true")
    return ap.parse_args(argv)


def main(argv=None) -> int:
    a = parse(argv)
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(JsonFormatter())
    log.handlers[:] = [handler]
    log.setLevel(logging.INFO)

    is_url = a.input.startswith(("http://", "https://"))
    src = None if is_url else Path(a.input).resolve()
    if is_url and (not a.allow_network or a.fix):
        log.error("URL input needs --allow-network and does not support --fix")
        return 2
    if src and not src.is_file():
        log.error("input not found: %s", src)
        return 2
    fixed = src.with_name(src.stem + ".fixed.html") if a.fix else None
    if fixed and src.name.endswith(".fixed.html"):
        log.error("input is already a patched file; run --fix on the original")
        return 2
    url = a.input if is_url else src.as_uri()

    if a.dry_run:
        print(json.dumps({"input": url, "widths": a.widths, "out": str(a.out), "writes_fixed": str(fixed or ""),
                          "network": a.allow_network}, ensure_ascii=False))
        return 0

    a.out.mkdir(parents=True, exist_ok=True)
    lock, report_path = a.out / ".lock", a.out / "report.json"
    try:
        os.close(os.open(lock, os.O_CREAT | os.O_EXCL))
    except FileExistsError:
        log.error("another run holds %s (delete it if stale)", lock)
        return 2
    try:
        key = None if is_url else run_key(src, a)
        if key and not a.force and report_path.exists():
            old = json.loads(report_path.read_text(encoding="utf-8"))
            if old.get("key") == key and (not fixed or fixed.exists()):
                info("unchanged input, reusing report", report=str(report_path))
                return old["exit_code"]
        before = audit(url, a, str(a.out / "before"))
        report = {"version": VERSION, "key": key, "input": url, "widths": a.widths,
                  "before": {**before, "summary": summarize(before["findings"])}}
        final = before["findings"]
        if fixed:
            atomic_write(fixed, apply_patch(src.read_text(encoding="utf-8"), build_patch(before["findings"])))
            after = audit(fixed.as_uri(), a, str(a.out / "after"))
            report["after"] = {**after, "summary": summarize(after["findings"])}
            report["fixed_file"] = str(fixed)
            final = after["findings"]
            for w in a.widths:
                side_by_side(str(a.out / f"before_{w}.png"), str(a.out / f"after_{w}.png"),
                             str(a.out / f"compare_{w}.png"))
        report["exit_code"] = exit_code(final, a.fail_on)
        atomic_write(report_path, json.dumps(report, ensure_ascii=False, indent=2))
        print(json.dumps({"before": report["before"]["summary"],
                          "after": report.get("after", {}).get("summary"),
                          "report": str(report_path), "exit_code": report["exit_code"]}, ensure_ascii=False))
        return report["exit_code"]
    except Exception as e:
        log.error("run failed: %s", e)
        return 2
    finally:
        lock.unlink(missing_ok=True)


if __name__ == "__main__":
    sys.exit(main())
