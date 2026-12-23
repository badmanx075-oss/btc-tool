"""Private notes (added 19 Dec): a password-protected notebook in the dashboard sidebar. Password ONLY from the Streamlit secrets (NOTES_PIN), never in the repo.
Honest limits: notes live in a file on the Streamlit server. If Streamlit Cloud sleeps / redeploys the app, the file can be lost: use 'Download backup' (or 'Telegram backup') regularly.
If the `cryptography` package is available the file is encrypted with a key made from your password; otherwise it is plain text on the server (still behind the password screen)."""
import os, json, time, hmac, base64, hashlib, tempfile, datetime as dt
import store

FILE = os.path.join(tempfile.gettempdir(), "btc_tool_notes.json")
_ST = {"fails": 0, "until": 0.0}

def _secret(st, name):
    try: v = st.secrets.get(name)
    except Exception: v = None
    return str(v) if v else None

def _fernet(pin):
    try:
        from cryptography.fernet import Fernet
        return Fernet(base64.urlsafe_b64encode(hashlib.pbkdf2_hmac("sha256", pin.encode(), b"btc-tool-notes", 120000, 32)))
    except Exception: return None

def load(pin, st=None):
    try: raw = open(FILE, "rb").read()
    except Exception:
        raw = None
        if st is not None and not _ST.get("tried"):                       # local file gone (Streamlit slept / redeployed): restore from the private data repo
            _ST["tried"] = True; b = store.get(st, "notes.json")
            if b:
                try: open(FILE, "wb").write(b); raw = b
                except Exception: pass
        if raw is None: return []
    try:
        f = _fernet(pin)
        if raw[:4] == b"ENC1":
            return json.loads(f.decrypt(raw[4:]).decode()) if f else []
        return json.loads(raw.decode())
    except Exception: return []

def save(pin, notes, st=None):
    data = json.dumps(notes, ensure_ascii=False).encode(); f = _fernet(pin)
    if st is not None: _ST["remote"] = store.put(st, "notes.json", data, "notes")                # permanent copy (private repo, encrypted)
    tmp = FILE + ".tmp"
    try:
        open(tmp, "wb").write(b"ENC1" + f.encrypt(data) if f else data); os.replace(tmp, FILE)
    except Exception as ex: print("notes save error", type(ex).__name__)

def export_text(notes):
    return "\n\n".join(f"## {n['title']}\n({n['updated']})\n{n['text']}" for n in sorted(notes, key=lambda n: n["updated"], reverse=True)) or "(koi note nahi)"

def render(st):
    pin = _secret(st, "NOTES_PIN")
    if not pin:
        st.warning("🔒 Notes band hai kyunki password set nahi hai.\n\nStreamlit Cloud → App → Settings → Secrets me likho aur Save karo:\n\n`NOTES_PIN = \"apna-password\"`\n\n(Password GitHub me kabhi mat likhna.)"); return
    if not st.session_state.get("notes_ok"):
        if time.time() < _ST["until"]: st.error(f"Bahut galat try. {int(_ST['until'] - time.time())} second baad dobara."); return
        with st.form("notes_login", clear_on_submit=True):
            p = st.text_input("Notes ka password", type="password"); go = st.form_submit_button("Kholo")
        if go:
            if hmac.compare_digest(p.encode(), pin.encode()): _ST["fails"] = 0; st.session_state["notes_ok"] = True; st.rerun()
            else:
                _ST["fails"] += 1
                if _ST["fails"] >= 5: _ST["until"] = time.time() + 300; _ST["fails"] = 0
                st.error("Galat password.")
        return
    notes = load(pin, st); now = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=5, minutes=30)).strftime("%d %b %Y %H:%M IST")
    c1, c2 = st.columns(2)
    if c1.button("🔓 Lock karo", key="notes_lock"): st.session_state["notes_ok"] = False; st.rerun()
    c2.download_button("⬇️ Backup", export_text(notes), file_name="btc_tool_notes.txt", key="notes_dl")
    with st.form("notes_new", clear_on_submit=True):
        t = st.text_input("Title"); x = st.text_area("Note", height=140)
        if st.form_submit_button("➕ Save note") and (t.strip() or x.strip()):
            notes.append(dict(id=str(int(time.time() * 1000)), title=t.strip() or "(bina title)", text=x, created=now, updated=now)); save(pin, notes, st); st.rerun()
    q = st.text_input("🔎 Search", key="notes_q").strip().lower(); shown = [n for n in sorted(notes, key=lambda n: n["updated"], reverse=True) if not q or q in n["title"].lower() or q in n["text"].lower()]
    st.caption(f"{len(shown)} / {len(notes)} notes")
    for n in shown:
        with st.expander(f"📝 {n['title']}  ·  {n['updated']}"):
            nt = st.text_input("Title", n["title"], key=f"nt{n['id']}"); nx = st.text_area("Note", n["text"], height=140, key=f"nx{n['id']}"); a, b = st.columns(2)
            if a.button("💾 Update", key=f"nu{n['id']}"): n.update(title=nt, text=nx, updated=now); save(pin, notes, st); st.rerun()
            if b.button("🗑️ Delete", key=f"nd{n['id']}"): save(pin, [m for m in notes if m["id"] != n["id"]], st); st.rerun()
    if st.button("📎 Notes ki file Telegram par bhejo", key="notes_tg"):
        ok, msg = store.tg_file(st, "btc_tool_notes.txt", export_text(notes).encode(), "🔒 Notes backup"); (st.success if ok else st.error)(msg)
    st.caption("💾 " + store.ready(st)[1] + (" (last save remote: OK)" if _ST.get("remote") else "")) 
