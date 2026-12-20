import re, sys, unicodedata
SUB = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")
signs = {}
for ln in open("/tmp/src/CuneiPy/signs.txt", encoding="utf8").read().splitlines()[1:]:
    p = [x.strip() for x in ln.split("\t")]
    if len(p) >= 3 and p[2] and p[0] not in signs:
        signs[p[0]] = p[2]
ACC = {"á": ("a", 2), "à": ("a", 3), "é": ("e", 2), "è": ("e", 3), "í": ("i", 2), "ì": ("i", 3), "ú": ("u", 2), "ù": ("u", 3)}
CIRC = str.maketrans("âêîûÂÊÎÛ", "aeiuAEIU")
def norm(v):
    v = v.translate(CIRC).lower()
    m = re.fullmatch(r"(.+)\[(\d+)\]", v)            # U[4] -> u4
    if m: v = m.group(1) + m.group(2)
    n = 0
    for k, (b, i) in ACC.items():
        if k in v: v = v.replace(k, b); n = i
    v = re.sub(r"(\d+)$", lambda m: m.group(1).translate(SUB), v)
    if n and not re.search(r"[₀-₉]$", v): v += str(n).translate(SUB)
    v = v.translate(str.maketrans("āēīūḫ", "aeiuh"))
    return v.replace("sz", "š").replace("'", "")
def sign(v):
    v = norm(v)
    for c in (v, v.rstrip("₁"), v + "₁"):
        if c in signs: return signs[c]
    return None
missing = {}
def line(t):
    t = re.sub(r"\([^)]*\)", "", t)                  # (iš), 4(limmu) readings
    t = re.sub(r"[\[\]#?!<>⸢⸣]|\.\.\.|…", "", t)
    out = []
    for word in t.split():
        for part in re.split(r"(\{[^}]+\})", word):
            if not part: continue
            if part.startswith("{"): parts = [part[1:-1]]
            else: parts = re.split(r"[-.+]", part)
            for p in parts:
                if not p or p in "x": continue
                if p.upper() == "ISHTAR": p = "ištar"
                if p.upper() == "AMARUTU": out += [sign("amar"), sign("utu")]; continue
                if p.upper() == "ZUAB": out += [sign("zu"), sign("ab")]; continue
                if p == "II": p = "2(diš)"
                s = sign(p)
                if s: out.append(s)
                else: missing[p] = missing.get(p, 0) + 1
        out.append(" ")
    return "".join(o for o in out if o).strip()
if __name__ == "__main__":
    for l in sys.stdin.read().splitlines():
        if l.strip(): print(line(l))
    print("MISSING", sorted(missing.items(), key=lambda x: -x[1])[:40], file=sys.stderr)
