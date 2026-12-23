"""Permanent storage for the dashboard's Notes and Chat (added 23 Dec). Streamlit Cloud's disk is temporary (sleep / redeploy = files gone), so the data is ALSO saved in a PRIVATE GitHub repository.
Setup (free, one time): 1) create a PRIVATE repo, e.g. `btc-tool-data` (empty is fine). 2) GitHub -> Settings -> Developer settings -> Fine-grained token -> only that repo -> Permissions: Contents = Read and write.
3) Streamlit Cloud -> App -> Settings -> Secrets:  GH_TOKEN = "...",  DATA_REPO = "badmanx075-oss/btc-tool-data"  (optional DATA_KEY = "long-password" for encryption; default = NOTES_PIN).
Safety: the token lives ONLY in the Streamlit secrets. If the repo is NOT private the dashboard refuses to store anything there. Files are encrypted when the `cryptography` package is available.
Also here: sending a file to Telegram (sendDocument)."""
import base64, json, time, hashlib
import requests

_CACHE = {"private": {}, "sha": {}}


def conf(st):
    def sec(n):
        try: v = st.secrets.get(n)
        except Exception: v = None
        return str(v).strip() if v else ""
    return sec("GH_TOKEN"), sec("DATA_REPO"), (sec("DATA_KEY") or sec("NOTES_PIN"))


def _h(tok): return {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}


def ready(st):
    """(ok, text). ok only if token + repo are set AND the repo is private."""
    tok, repo, _ = conf(st)
    if not (tok and repo): return False, "Permanent storage band hai (GH_TOKEN / DATA_REPO secrets set nahi)."
    if repo not in _CACHE["private"]:
        try: r = requests.get(f"https://api.github.com/repos/{repo}", headers=_h(tok), timeout=10); _CACHE["private"][repo] = (r.ok and bool(r.json().get("private")), r.status_code)
        except Exception: return False, "GitHub tak nahi pahunch paya."
    ok, code = _CACHE["private"][repo]
    return (True, "Permanent storage chalu (private repo).") if ok else (False, f"Repo private nahi hai ya token galat hai (code {code}): isliye kuch store nahi kiya.")


def seal(key, data):
    try:
        from cryptography.fernet import Fernet
        if key: return b"ENC1" + Fernet(base64.urlsafe_b64encode(hashlib.pbkdf2_hmac("sha256", key.encode(), b"btc-tool-data", 120000, 32))).encrypt(data)
    except Exception: pass
    return data


def unseal(key, raw):
    if raw[:4] != b"ENC1": return raw
    from cryptography.fernet import Fernet
    return Fernet(base64.urlsafe_b64encode(hashlib.pbkdf2_hmac("sha256", key.encode(), b"btc-tool-data", 120000, 32))).decrypt(raw[4:])


def get(st, path):
    """bytes of the file (already decrypted) or None."""
    ok, _ = ready(st)
    if not ok: return None
    tok, repo, key = conf(st)
    try:
        r = requests.get(f"https://api.github.com/repos/{repo}/contents/{path}", headers=_h(tok), timeout=15)
        if r.status_code != 200: return None
        j = r.json(); _CACHE["sha"][path] = j["sha"]
        raw = base64.b64decode(j["content"]) if j.get("content") else requests.get(j["download_url"], headers=_h(tok), timeout=15).content
        return unseal(key, raw)
    except Exception as ex: print("store.get error", type(ex).__name__); return None


def put(st, path, data, msg="update"):
    ok, _ = ready(st)
    if not ok: return False
    tok, repo, key = conf(st); body = base64.b64encode(seal(key, data)).decode()
    for _ in range(2):
        try:
            q = dict(message=msg, content=body)
            if path in _CACHE["sha"]: q["sha"] = _CACHE["sha"][path]
            r = requests.put(f"https://api.github.com/repos/{repo}/contents/{path}", headers=_h(tok), json=q, timeout=20)
            if r.status_code in (200, 201): _CACHE["sha"][path] = r.json()["content"]["sha"]; return True
            if r.status_code in (409, 422):                              # stale sha: fetch the current one and retry once
                g = requests.get(f"https://api.github.com/repos/{repo}/contents/{path}", headers=_h(tok), timeout=15)
                if g.status_code == 200: _CACHE["sha"][path] = g.json()["sha"]; continue
            print("store.put failed", r.status_code); return False
        except Exception as ex: print("store.put error", type(ex).__name__); return False
    return False


def tg_file(st, filename, data, caption=""):
    try: tok = str(st.secrets.get("TG_TOKEN") or ""); chat = str(st.secrets.get("TG_CHAT_ID") or "")
    except Exception: tok = chat = ""
    if not (tok and chat): return False, "TG_TOKEN / TG_CHAT_ID Streamlit secrets me nahi hain."
    try:
        r = requests.post(f"https://api.telegram.org/bot{tok}/sendDocument", data=dict(chat_id=chat, caption=("🤖 Notified from BTC Tool\n" + caption)[:1000]), files=dict(document=(filename, data)), timeout=30)
        return r.ok, "Telegram par file bhej di." if r.ok else f"Telegram ne mana kiya ({r.status_code})."
    except Exception: return False, "Telegram error."
