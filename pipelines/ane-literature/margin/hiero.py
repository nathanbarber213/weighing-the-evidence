import re
J = "/tmp/src/jsesh/jsesh/src/main"
canon = dict(re.findall(r'putCanon\("([^"]+)",\s*"([^"]+)"\)', open(J + "/java/jsesh/signcodes/ManuelDeCodage.java").read()))
uni = {}
for l in open(J + "/resources/jsesh/model/unicode/mdc2unicode.txt", encoding="utf8"):
    p = l.rstrip("\n").split("\t")
    if len(p) >= 3 and not p[0].startswith("#") and p[2].startswith("0x"):
        uni[p[0]] = chr(int(p[2], 16))
txt = "\n".join(open(f"/tmp/src/MDC-texts/texts/{f}.gly", encoding="latin-1").read() for f in ["Great Hymn to the Aten", "P. BM 10474-Teaching of Amenemope"])
lines, miss = [], {}
for raw in txt.splitlines():
    if raw.startswith("++") or "+b" in raw or "+i" in raw: continue
    raw = re.sub(r"\|[^-]*-", "", raw)                  # |01- line labels
    for seg in raw.split("!"):
        out = []
        for tok in re.split(r"[-:*&()\s]+", seg):
            tok = re.sub(r"\\[A-Za-z]*\d*", "", tok)    # \40 \l \R180 modifiers
            tok = tok.strip("<>.#^ =_")
            if tok.startswith("$") or "/" in tok: continue
            if not tok or tok in {"H", "0", "1", "2", "3"} and tok not in uni: continue
            code = canon.get(tok, tok)
            c = uni.get(code) or uni.get(code.upper()) or uni.get(re.sub(r"[A-Z]$", "", code))
            if c: out.append(c)
            else: miss[tok] = miss.get(tok, 0) + 1
        if out: lines.append("".join(out))
open("egy.txt", "w").write("\n".join(lines))
print(len(canon), len(uni), len(lines), sum(map(len, lines)))
print(sorted(miss.items(), key=lambda x: -x[1])[:30])
print(lines[0][:60])
