"""Sampling frames for the New York City benchmark: Adams (2025) and Mamdani (2026).

Run on GitHub's runner (nyc.gov is not reachable from every machine). Writes to pipelines/socialism/city/raw/:
  eos.json    every regular mayoral executive order in 2025 and 2026 (number, date, title, text, url).
              Emergency executive orders (five-day extensions of the jail and shelter emergencies) are left out.
  rules.json  every rule on rules.cityofnewyork.us/recently-adopted-rules/ (title, agency, effective date, url)
              with the text of its rule page (statement of basis and purpose) for those effective 2025-2027.
Local laws come from the Council's Legistar data, archived at github.com/jehiah/nyc_legislation (see sample_city.py).
"""
import json
import re
import time
from html import unescape
from pathlib import Path

import requests

OUT = Path(__file__).resolve().parent / "raw"
OUT.mkdir(exist_ok=True)
S = requests.Session()
S.headers["User-Agent"] = "Mozilla/5.0 (weighing-the-evidence research; github.com/nathanbarber213/weighing-the-evidence)"


def get(url, retries=(0, 2, 5)):
    for wait in retries:
        time.sleep(wait)
        try:
            r = S.get(url, timeout=30)
            if r.status_code == 200:
                return r.text
            if 400 <= r.status_code < 500:
                return None          # missing page: don't retry
        except requests.RequestException:
            pass
    return None


def text_of(html):
    html = re.sub(r"(?is)<(script|style|nav|header|footer)[^>]*>.*?</\1>", " ", html)
    m = re.search(r"(?is)<main[^>]*>(.*)</main>", html)
    body = m.group(1) if m else html
    body = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</h\d>", "\n", body)
    body = unescape(re.sub(r"<[^>]+>", " ", body))
    return re.sub(r"[ \t]+", " ", re.sub(r"\n\s*\n+", "\n\n", body)).strip()


def executive_orders():
    out = []
    # (year, numbers, mayor)
    # Adams issued Nos. 47-64 in 2025 (No. 48 is dated February 20, No. 64 December 31); Mamdani Nos. 1-26 in 2026.
    for year, nums, mayor in [(2025, range(46, 66), "Adams"), (2026, range(1, 28), "Mamdani")]:
        start = 1
        for n in nums:
            slugs = [f"executive-order-no--{n}", f"executive-order-{n}", f"executive-order-{n:02d}", f"executive-order-no-{n}"]
            found = None
            for mm in range(start, 13):          # orders are numbered in date order
                for slug in slugs:
                    url = f"https://www.nyc.gov/mayors-office/news/{year}/{mm:02d}/{slug}.html"
                    html = get(url, retries=(0,))
                    if html:
                        found = (url, html)
                        start = mm
                        break
                if found:
                    break
            if not found:
                print("EO", year, n, "not found")
                continue
            url, html = found
            txt = text_of(html)
            date = re.search(r"(January|February|March|April|May|June|July|August|September|October|November|December) \d{1,2}, " + str(year), txt)
            lines = [l.strip() for l in txt.split("\n") if l.strip()]
            title = next((l for l in lines if l.isupper() and len(l) > 6), "")
            if mayor not in txt:
                continue
            out.append({"mayor": mayor, "number": n, "year": year, "date": date.group(0) if date else None,
                        "title": title.title() if title else "", "url": url, "text": txt[:12000]})
            print("EO", year, n, title[:60])
    (OUT / "eos.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))


def rules():
    html = get("https://rules.cityofnewyork.us/recently-adopted-rules/")
    rows = re.findall(r'(?is)<tr[^>]*>\s*<td[^>]*>\s*<a href="([^"]+)"[^>]*>(.*?)</a>.*?</td>\s*<td[^>]*>(.*?)</td>\s*<td[^>]*>(.*?)</td>', html or "")
    out = []
    for url, title, agency, eff in rows:
        title = unescape(re.sub(r"<[^>]+>", "", title)).strip()
        agency = unescape(re.sub(r"<[^>]+>", "", agency)).strip()
        eff = re.sub(r"<[^>]+>", "", eff).strip()
        m = re.match(r"(\d\d)-(\d\d)-(\d{4})", eff)
        iso = f"{m[3]}-{m[1]}-{m[2]}" if m else None
        item = {"title": title, "agency": agency, "effective": iso, "url": url}
        if iso and "2025-01-01" <= iso <= "2027-12-31":
            page = get(url)
            item["text"] = text_of(page)[:15000] if page else ""
            time.sleep(0.3)
        out.append(item)
    print("rules:", len(out))
    (OUT / "rules.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    executive_orders()
    rules()
