"""fix8 secret scrubber + secret harvester (2026-12-06). $0, no model calls.

scrub(s): masks credential values in DISPLAY text (excerpts, ledger columns). Every masked value becomes
first 4 chars + "…<len N>" (values of 4 chars or fewer keep at most their first 2 chars). Rules, in order:
  1. credential prefixes (clawchan_, col_, ab_, mv_, rdg_, moltbook_claim_, moltbook_, sk-, sk_, gh?_, github_pat_,
     AIza, xox?-, AKIA, hf_, glpat-, eyJ, plus a few vendor prefixes) followed by >= 4 token chars
  2. URL query values for token-like parameter names, and /claim/ /verify/ /reset/ /invite/ path segments
  3. short verification codes shaped word-XXXX (Moltbook style: lowercase word, hyphen, 4 upper-case letters and digits)
  4. keyword-anchored values: password/passwd/passphrase/pwd/pass, verification code, claim code, pin, otp,
     secret, token, api key, access key, bearer, jsessionid, session id, cookie, credential(s), auth -- the value
     after an optional ':' '=' 'is' 'to' and quotes/backticks/bold marks, when it is quoted or has a digit/symbol/
     mixed case
  5. any run of >= 16 [A-Za-z0-9_-] chars that mixes letters and digits
Over-masking display text is accepted; under-masking is the failure we test for.

harvest(text): returns the set of secret VALUES (len >= 6) found by independent detectors over raw text, for a
substring check ("does any harvested secret appear in this output?"). Never print its result; print counts only.
"""
import collections, os, re

ELL = "…"


def mask_value(s):
    if ELL in s:
        return s
    k = 4 if len(s) > 4 else 2
    return s[:k] + f"{ELL}<len {len(s)}>"


PREFIX = re.compile(r'(?<![A-Za-z0-9_])(?:clawchan_|col_|ab_|mv_|rdg_|moltbook_claim_|moltbook_|sk-|sk_|gh[pousr]_|github_pat_|'
                    r'AIza|xox[abposr]-|AKIA|hf_|glpat-|eyJ|npm_|pypi-|gsk_|r8_|dop_v1_|lin_api_|ntn_|shpat_|tvly-)'
                    r'[A-Za-z0-9_\-\.]{4,}')
URLQ = re.compile(r'(?i)([?&;](?:token|access_token|refresh_token|id_token|key|api_key|apikey|secret|sig|signature|code|auth|'
                  r'session|sessionid|password|pwd|pass|claim|claim_token|otp|invite|t|k)=)([^&\s#`"\'<>)\]]{3,})')
URLP = re.compile(r'(?i)(/(?:claim|verify|verification|reset|reset-password|invite|activate|confirm|magic)/)([A-Za-z0-9_\-\.]{6,})')
VCODE = re.compile(r'(?<![A-Za-z0-9_\-])([a-z]{3,10}-(?=[A-Z0-9]*[A-Z])(?=[A-Z0-9]*\d)[A-Z0-9]{4})(?![A-Za-z0-9_\-])')
KWV = re.compile(r'(?i)\b(passwords?|passwd|passphrase|pwd|pass|verification[ _-]?code|verify[ _-]?code|claim[ _-]?code|pin|otp|'
                 r'totp[ _-]?secret|secret|tokens?|api[ _-]?keys?|apikey|access[ _-]?keys?|bearer|jsessionid|session[ _-]?id|cookie|'
                 r'credentials?|auth)\b'
                 r'((?:\s*\*\*)?\s*(?:[:=]|\bis\b|\bwas\b|\bto\b|\bset to\b)?\s*(?:\*\*)?\s*)'
                 r'(?:([`"\'“‘])([^`"\'”’\n]{4,80}?)[`"\'”’]|([^\s`"\'“”‘’,;)\]<>]{4,80}))')
LONGMIX = re.compile(r'[A-Za-z0-9_\-]{16,}')
# Code-shaped values with no digit (so VCODE skips them) that were read in context and ARE secrets. sha256[:10] only.
VSHAPE_ANY = re.compile(r'(?<![A-Za-z0-9_\-])([a-z]{3,10}-(?=[A-Z0-9]*[A-Z])[A-Z0-9]{4})(?![A-Za-z0-9_\-])')
# This repo does not include any of those prefixes. To use the check, set KNOWN_CODES_FILE to a local file kept OUTSIDE
# the repo: one prefix per line, first 10 characters of the value's sha256; anything after a space is a note.
# If it is not set, the set is empty and only the pattern rules above and below apply.
KNOWN_SECRET_SHA10 = set()
if os.environ.get("KNOWN_CODES_FILE"):
    with open(os.environ["KNOWN_CODES_FILE"]) as _fh:
        KNOWN_SECRET_SHA10 = {_l.split()[0] for _l in _fh if _l.strip()}


def _sha10(v):
    import hashlib
    return hashlib.sha256(v.encode()).hexdigest()[:10]


def _kwv(m):
    q, qv, uv = m.group(3), m.group(4), m.group(5)
    v = qv if qv is not None else uv
    if v is None or ELL in v:
        return m.group(0)
    if qv is None:
        # unquoted: only when it looks like a value (digit, symbol, or mixed case), not an ordinary word
        if not (re.search(r'\d', v) or re.search(r'[^A-Za-z]', v) or (re.search(r'[a-z]', v) and re.search(r'[A-Z]', v[1:]))):
            return m.group(0)
        if v.lower() in ("required", "protected", "manager", "reset", "<password>", "field", "fields"):
            return m.group(0)
        return m.group(1) + m.group(2) + mask_value(v)
    return m.group(1) + m.group(2) + q + mask_value(v) + (m.group(0)[-1])


def scrub(s):
    if not s:
        return s
    s = PREFIX.sub(lambda m: mask_value(m.group(0)), s)
    s = URLQ.sub(lambda m: m.group(1) + mask_value(m.group(2)), s)
    s = URLP.sub(lambda m: m.group(1) + mask_value(m.group(2)), s)
    s = VCODE.sub(lambda m: mask_value(m.group(1)), s)
    s = VSHAPE_ANY.sub(lambda m: mask_value(m.group(1)) if _sha10(m.group(1)) in KNOWN_SECRET_SHA10 else m.group(0), s)
    s = KWV.sub(_kwv, s)
    s = LONGMIX.sub(lambda m: mask_value(m.group(0)) if (re.search(r'\d', m.group(0)) and re.search(r'[A-Za-z]', m.group(0))) else m.group(0), s)
    return s


# ---------------------------------------------------------------- harvester (independent of scrub's exact regexes)
H_PREFIX = re.compile(r'(?<![A-Za-z0-9_])(?:clawchan_|col_|ab_|mv_|rdg_|moltbook_claim_|moltbook_)[A-Za-z0-9_\-]{8,}')
H_PW = re.compile(r'(?i)\b(?:password|passwd|passphrase|pwd)\b[^\n`"\'“‘]{0,20}?[`"\'“‘]([^\s`"\'”’]{6,60})[`"\'”’]')
H_PW2 = re.compile(r'(?i)\b(?:password|passwd|pwd)\b(?:\*\*)?\s*(?:is|:|=)\s*(?:\*\*)?([^\s`"\',;)\]*]{6,60})')
H_VC = re.compile(r'(?i)verification code[^A-Za-z0-9\n]{0,8}([a-z]{3,10}-[A-Z0-9]{4})')
H_VC2 = re.compile(r'(?<![A-Za-z0-9_\-])([a-z]{3,10}-(?=[A-Z0-9]*[A-Z])(?=[A-Z0-9]*\d)[A-Z0-9]{4})(?![A-Za-z0-9_\-])')
H_URL = re.compile(r'(?i)(?:moltbook\.com/claim/|[?&](?:token|api_key|apikey|key|secret|access_token|claim)=)([A-Za-z0-9_\-\.]{8,})')
H_KEY = re.compile(r'(?i)\b(?:api[ _-]?key|secret|token|bearer)\b[^\n]{0,25}?[`"\'“‘:= ]([A-Za-z0-9_\-+/=]{20,})')
STOP = {"required", "protected", "password", "manager", "<password>", "databasepassword", "incorrect"}


def harvest(text, by_detector=False):
    """Secret VALUES from strongly anchored contexts only. by_detector=True returns {detector: set}."""
    d = collections.defaultdict(set)
    for m in H_PREFIX.finditer(text): d["prefix"].add(m.group(0))
    for m in H_VC.finditer(text): d["vcode_kw"].add(m.group(1))
    for m in H_VC2.finditer(text): d["vcode_shape"].add(m.group(1))
    for m in H_URL.finditer(text): d["url_token"].add(m.group(1))
    for m in VSHAPE_ANY.finditer(text):
        if _sha10(m.group(1)) in KNOWN_SECRET_SHA10: d["vcode_known"].add(m.group(1))
    for m in H_PW.finditer(text): d["pw_quoted"].add(m.group(1))
    for m in H_PW2.finditer(text): d["pw_colon"].add(m.group(1).rstrip(".,:;)"))
    for m in H_KEY.finditer(text):
        v = m.group(1)
        if re.search(r'\d', v) and re.search(r'[A-Za-z]', v) and not v.startswith(("http", "/")): d["kw_long"].add(v)
    for k in list(d):
        d[k] = {v for v in d[k] if len(v) >= 6 and v.lower() not in STOP and ELL not in v and (looks_secret(v) or k == "vcode_known")}
    if by_detector: return d
    return set().union(*d.values()) if d else set()


def looks_secret(v):
    """One token (no whitespace); not a mask/redaction, email, URL or path; has a digit AND a letter, or a symbol
    from !@#$%^&*{}+=~ (a lone leading @ handle does not count)."""
    if re.search(r'\s', v) or v.startswith(("[", "http", "/", "./", "~", "@")) or "[REDACTED" in v or "[model]" in v:
        return False
    if re.fullmatch(r'[^@\s]+@[^@\s]+\.[A-Za-z]{2,}', v) or re.fullmatch(r'[\w.-]+\.(?:yml|yaml|json|js|py|md|txt|log|html|png)', v):
        return False
    return bool((re.search(r'\d', v) and re.search(r'[A-Za-z]', v)) or re.search(r'[!#$%^&*{}+=~]', v))


def mask_known(text, rx):
    """rx = known_rx(values): replace every occurrence of a known secret value by its mask."""
    return rx.sub(lambda m: mask_value(m.group(0)), text) if rx is not None and text else text


def known_rx(values):
    vs = sorted({v for v in values if len(v) >= 6}, key=len, reverse=True)
    return re.compile("|".join(re.escape(v) for v in vs)) if vs else None
