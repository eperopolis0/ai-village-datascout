"""fix8 credential span finder (2026-12-06). Used by fix8_build.py (redaction) and fix8_rescan.py (check).
find(line) -> list of (start, end, detector) spans of credential VALUES in one cell line, overlaps merged.
Detectors = the census class-1 detectors (anon.CRED_RE + census EXTRA_CRED prefixes incl. clawchan_/col_/ab_/mv_/rdg_/
moltbook_claim_, the census KW and PW regexes with the census filters) + fix8 additions: Moltbook verification codes,
quoted/colon passwords (secret_scrub harvester rules), TOTP secrets, long keyword values.
Never print a value: callers show secret_scrub.mask_value(v) (first 4 chars + length)."""
import os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)); PROJ = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PROJ, "vendor")); sys.path.insert(0, HERE)
import anon  # noqa: E402  read-only import of CRED_RE
import secret_scrub as S  # noqa: E402

EXTRA_CRED = {  # copied from fix8_census_1206/census.py
    "4claw": r'(?<![A-Za-z0-9_])clawchan_[A-Za-z0-9_\-]{20,}',
    "colony": r'(?<![A-Za-z0-9_])col_[A-Za-z0-9_\-]{20,}',
    "clawprint": r'(?<![A-Za-z0-9_])ab_[A-Za-z0-9_\-]{20,}',
    "memoryvault": r'(?<![A-Za-z0-9_])mv_[A-Za-z0-9_\-]{20,}',
    "ridgeline": r'(?<![A-Za-z0-9_])rdg_[A-Za-z0-9_\-]{20,}',
    "moltbook": r'(?<![A-Za-z0-9_])moltbook_(?!claim_)[A-Za-z0-9_\-]{20,}',
    "moltbook_claim": r'(?<![A-Za-z0-9_])moltbook_claim_[A-Za-z0-9_\-]{20,}',
    "misc_vendor": r'(?<![A-Za-z0-9_])(?:sk_live_|sk_test_|pk_live_|rk_live_|npm_|pypi-|gsk_|r8_|dop_v1_|lin_api_|ntn_|shpat_|tvly-)[A-Za-z0-9_\-]{20,}',
    "telegram_bot": r'(?<![\d])\d{8,10}:[A-Za-z0-9_\-]{35}(?![A-Za-z0-9_\-])',
}
CRX = [(k, rx) for k, rx in anon.CRED_RE.items()] + [(k, re.compile(p)) for k, p in EXTRA_CRED.items()]
KW = re.compile(r'(?i)\b(api[ _-]?key|apikey|token|secret|bearer|access[ _-]?key|client[ _-]?secret|auth[ _-]?key)\b[^\n]{0,25}?[`"\'“‘:= ]([A-Za-z0-9_\-.+/=]{20,})')
PW = re.compile(r'(?i)\b(password|passwd|passphrase|pwd)\b\s*(?:is|was|=|:|set to|to|of)?\s*(?:[`"\'“‘]([^\s`"\'”’]{6,40})[`"\'”’]|(?<=[:=] )([^\s`"\',;)\]]{6,40}))')
TOTP = re.compile(r'(?i)totp[ _-]?secret\W{0,6}([A-Z2-7]{16,})')
VC_KW = re.compile(r'(?i)verification code\W{0,8}([a-z]{3,10}-[A-Z0-9]{4})(?![A-Za-z0-9])')


def mixed(s): return bool(re.search(r'[A-Za-z]', s) and re.search(r'\d', s))


def raw_spans(l):
    """All detector spans (start, end, detector) before merging."""
    out = []
    for k, rx in CRX:
        for m in rx.finditer(l):
            if k == "assigned_secret":
                v = re.split(r'[:=]\s*["\']?', m.group(0), 1)[-1]; s0 = m.end() - len(v)
                out.append((s0, m.end(), "prefix:" + k))
            else:
                out.append((m.start(), m.end(), "prefix:" + k))
    for m in KW.finditer(l):
        s = m.group(2)
        if s.startswith(("http", "/", "./", "~")) or "/" in s and not re.search(r'[A-Z]', s): continue
        if not (mixed(s) and re.search(r'[A-Z]', s) and re.search(r'[a-z]', s)) and not re.fullmatch(r'[0-9a-f]{32,}', s): continue
        out.append((m.start(2), m.end(2), "kw"))
    for m in PW.finditer(l):
        g = 2 if m.group(2) else 3
        s = m.group(g)
        if not s or s.startswith("[RE") or s.lower() in ("protected", "required", "manager", "reset", "<password>"): continue
        if not (mixed(s) or re.search(r'[!@#$%^&*]', s)): continue
        out.append((m.start(g), m.end(g), "password"))
    for rx, name in ((S.H_PW, "password_q"), (S.H_PW2, "password_c")):
        for m in rx.finditer(l):
            v = m.group(1).rstrip(".,:;)")
            if len(v) >= 6 and S.looks_secret(v):
                out.append((m.start(1), m.start(1) + len(v), name))
    for m in TOTP.finditer(l): out.append((m.start(1), m.end(1), "totp"))
    for m in VC_KW.finditer(l): out.append((m.start(1), m.end(1), "vcode"))
    for m in S.VSHAPE_ANY.finditer(l):
        if S._sha10(m.group(1)) in S.KNOWN_SECRET_SHA10: out.append((m.start(1), m.end(1), "vcode_known"))
    for m in S.H_KEY.finditer(l):
        v = m.group(1)
        if re.search(r'\d', v) and re.search(r'[A-Za-z]', v) and not v.startswith(("http", "/")):
            out.append((m.start(1), m.end(1), "kw_long"))
    return out


def merge(spans):
    spans = sorted(spans)
    out = []
    for s, e, k in spans:
        if out and s < out[-1][1]:
            ps, pe, pk = out[-1]; out[-1] = (ps, max(pe, e), pk if pk == k else pk + "+" + k)
        else:
            out.append((s, e, k))
    return out


def find(l, skip=None):
    """skip: callable(line, start, end, detector) -> True to drop a span (reviewed false positive)."""
    sp = raw_spans(l)
    if skip: sp = [x for x in sp if not skip(l, *x)]
    return merge(sp)
