"""Two-person chat (A and V) inside the dashboard. Free, no new service. Password-protected (needs CHAT_PIN_A / CHAT_PIN_V or CHAT_PIN in the Streamlit secrets).
How it works: messages live in ONE shared list inside the running dashboard process, so everybody who opens the same dashboard link sees them within ~3 seconds (also saved to a temp file so a page reload / quick restart keeps them).
Honest limits: if Streamlit Cloud puts the app to sleep or redeploys it, the history can be lost. The chat is LOCKED until a password is set in the Streamlit secrets (CHAT_PIN_A / CHAT_PIN_V, or one shared CHAT_PIN): nothing is readable or writable without logging in.
Optional (only if YOU add them to the Streamlit Cloud secrets): TG_TOKEN + TG_CHAT_ID (same values as the bot) -> every message is also forwarded to Telegram (so the other person gets a notification and a permanent copy)."""
import os, json, time, threading, tempfile, datetime as dt
import requests
import store

USERS = ("A", "V", "X")                                         # X = a third person / guest. A user only exists if a password for that name is set in the secrets
FILE = os.path.join(tempfile.gettempdir(), "btc_tool_chat.json")
KEEP = 500
_LOCK = threading.Lock()


def _load():
    try:
        d = json.load(open(FILE))
        if isinstance(d, list): return d[-KEEP:], {}                 # older file format: messages only
        return d.get("msgs", [])[-KEEP:], {k: float(v) for k, v in d.get("seen", {}).items()}
    except Exception: return [], {}


_MSGS, _SEEN = _load()                                           # _SEEN: user -> last heartbeat (epoch s), also kept across restarts for "last seen"
_SAVED = [0.0]


_REM = {"restored": False, "dirty": False, "last": 0.0}


def restore(st):
    """Once per process: if the temp file is gone (sleep / redeploy) take the history from the private data repo."""
    if _REM["restored"]: return
    _REM["restored"] = True
    if _MSGS: return
    b = store.get(st, "chat.json")
    if b:
        try:
            d = json.loads(b.decode()); ms = d.get("msgs", [])[-KEEP:]
            with _LOCK: _MSGS[:] = ms; _SEEN.update({k: float(v) for k, v in d.get("seen", {}).items()}); _save()
        except Exception as ex: print("chat restore error", type(ex).__name__)


def flush(st, force=False):
    """Permanent copy (private repo): at most every 20 s while there are new messages."""
    if _REM["dirty"] and (force or time.time() - _REM["last"] > 20):
        with _LOCK: data = json.dumps(dict(msgs=_MSGS[-KEEP:], seen=_SEEN), ensure_ascii=False).encode()
        _REM["last"] = time.time()
        if store.put(st, "chat.json", data, "chat"): _REM["dirty"] = False


def export_text():
    return "\n".join(f"[{_ist(m['ts'])} IST] {m['u']}: {m['t']}" for m in recent(KEEP)) or "(koi message nahi)"


def _save():
    try:
        tmp = FILE + ".tmp"; json.dump(dict(msgs=_MSGS[-KEEP:], seen=_SEEN), open(tmp, "w")); os.replace(tmp, FILE); _SAVED[0] = time.time()
    except Exception: pass


def _secret(st, name):
    try: v = st.secrets.get(name)
    except Exception: v = None
    return str(v or os.environ.get(name, "")).strip()


def add(user, text, tg=None):
    """Adds one message (max 1000 chars). Returns the stored message or None for empty / unknown user."""
    text = (text or "").strip()[:1000]
    if user not in USERS or not text: return None
    m = dict(u=user, t=text, ts=time.time())
    with _LOCK: _MSGS.append(m); del _MSGS[:-KEEP]; _save(); _REM["dirty"] = True
    if tg and tg[0] and tg[1]:
        try: requests.post(f"https://api.telegram.org/bot{tg[0]}/sendMessage", data=dict(chat_id=tg[1], text=f"🤖 Notified from BTC Tool\n💬 {user}: {text}"), timeout=8)
        except Exception: pass                                    # never let a Telegram problem break the chat (and never print the token)
    return m


def recent(n=100):
    with _LOCK: return list(_MSGS[-n:])


def heartbeat(user):
    if user in USERS:
        _SEEN[user] = time.time()
        if time.time() - _SAVED[0] > 20:
            with _LOCK: _save()


def last_seen_text(user):
    t = _SEEN.get(user)
    if not t: return "abhi tak nahi aaya"
    s = time.time() - t
    if s <= 15: return "online"
    ago = f"{int(s // 60)} min pehle" if s < 3600 else f"{int(s // 3600)} ghante pehle" if s < 86400 else f"{int(s // 86400)} din pehle"
    return f"last seen {_ist(t)} IST ({ago})"


def online(user, within=15): return time.time() - _SEEN.get(user, 0) <= within


def _ist(ts): return (dt.datetime.fromtimestamp(ts, dt.timezone.utc) + dt.timedelta(hours=5, minutes=30)).strftime("%d %b %H:%M")


_FAILS = {}                                                      # user -> [count, locked_until]  (shared by all sessions: brute force protection)


def pins(st):
    """{user: password}. Per-person CHAT_PIN_A / CHAT_PIN_V win; CHAT_PIN is the shared fallback. Passwords come ONLY from the Streamlit secrets (the repo is public, never hard-code one)."""
    shared = _secret(st, "CHAT_PIN")
    return {u: (_secret(st, f"CHAT_PIN_{u}") or shared) for u in USERS}


def check(user, typed, pin):
    """True only for the right password. After 5 wrong tries the user is locked for 5 minutes (any device)."""
    import hmac
    f = _FAILS.setdefault(user, [0, 0.0])
    if time.time() < f[1]: return False, f"Bahut galat try. {int(f[1] - time.time())} second baad dobara try karo."
    if pin and hmac.compare_digest(str(typed).encode(), str(pin).encode()): f[0] = 0; return True, ""
    f[0] += 1
    if f[0] >= 5: f[0] = 0; f[1] = time.time() + 300; return False, "5 galat try: 5 minute ke liye lock."
    return False, "Galat password."


NOTIFY_BTN = """<div style="font-family:sans-serif"><button id=b style="padding:6px 12px;border-radius:8px;border:1px solid #888;background:transparent;color:inherit;cursor:pointer">🔔 Browser notification chalu karo</button> <span id=s style="font-size:12px;opacity:.7"></span></div>
<script>(function(){var T;try{T=window.top.Notification?window.top:window.parent}catch(e){T=window.parent}var N=T.Notification,b=document.getElementById('b'),s=document.getElementById('s');
if(!N){b.style.display='none';s.textContent='Is browser me notification support nahi.';return}
function u(){if(N.permission==='granted'){b.style.display='none';s.textContent='🔔 Notification chalu hai'}else if(N.permission==='denied'){b.style.display='none';s.textContent='Notification browser me block hai (site settings se allow karo)'}}
u();b.onclick=function(){N.requestPermission().then(u)}})();</script>"""

NOTIFY_JS = """<script>(function(){
var ME=%ME%, MSGS=%MSGS%, NONCE=%NONCE%;   /* NONCE changes every run, so the browser re-runs this script and the badge clears within ~3 s of opening the chat tab */
try{
 var P=window.parent, D=P.document, TOP=null; try{ if(window.top.document) TOP=window.top }catch(e){}
 var W=TOP||P, key='btcchat_seen_'+ME, nkey='btcchat_notified_'+ME;
 var base=(P.__btcBaseTitle=P.__btcBaseTitle||W.document.title.replace(/^\\(\\d+\\) .*? - /,''));
 var seen=parseFloat(W.sessionStorage.getItem(key)||'0'), noted=parseFloat(W.sessionStorage.getItem(nkey)||'0');
 var tabs=[].slice.call(D.querySelectorAll('[role="tab"]')).filter(function(t){return t.textContent.indexOf('Chat')>=0});
 var sel=tabs.length&&tabs[0].getAttribute('aria-selected')==='true';
 var active=(D.visibilityState==='visible')&&D.hasFocus()&&sel;
 var latest=MSGS.length?MSGS[MSGS.length-1].ts:0;
 if(!W.sessionStorage.getItem(key)) {W.sessionStorage.setItem(key,String(latest)); seen=latest; noted=latest;}   // first visit: do not announce old history
 if(active){W.sessionStorage.setItem(key,String(latest)); seen=latest}
 var unread=MSGS.filter(function(m){return m.ts>seen}), n=unread.length;
 tabs.forEach(function(t){var tx=t.textContent.replace(/ \\(\\d+\\)$/,'').replace(/ 🔴$/,''); var want=n?tx+' 🔴':tx; if(t.__lab!==want){t.__lab=want; var p=t.querySelector('p')||t; p.textContent=want}});
 try{W.document.title=n?('('+n+') 💬 Naya message - '+base):base}catch(e){}
 if(n&&latest>noted&&W.Notification&&W.Notification.permission==='granted'){
   W.sessionStorage.setItem(nkey,String(latest)); var m=unread[unread.length-1];
   var x=new W.Notification('💬 '+m.u+' ka message',{body:m.t.slice(0,120),tag:'btcchat'}); x.onclick=function(){try{W.focus();x.close()}catch(e){}};
 }
}catch(e){try{console.warn('btcchat',String(e))}catch(_){}}
})();</script>"""


def notify_button(st):
    import streamlit.components.v1 as components
    components.html(NOTIFY_BTN, height=44)


def notify_js(st, me, others_msgs):
    """Browser-side only: tab title '(N) 💬 Naya message', a red dot on the Chat tab and (if allowed) a desktop/phone notification while this dashboard is open in another tab/app."""
    import streamlit.components.v1 as components
    components.html(NOTIFY_JS.replace("%ME%", json.dumps(me)).replace("%NONCE%", str(int(time.time() * 1000))).replace("%MSGS%", json.dumps([dict(u=m["u"], t=m["t"], ts=m["ts"]) for m in others_msgs[-30:]])), height=0)


def render(st):
    st.subheader("👥 Chat: A aur V"); restore(st); flush(st)
    P = pins(st)
    if not any(P.values()):
        st.warning("🔒 Chat abhi band hai kyunki password set nahi hai.\n\nStreamlit Cloud → App → Settings → Secrets me ye likho aur Save karo:\n\n`CHAT_PIN_A = \"A-ka-password\"`\n\n`CHAT_PIN_V = \"V-ka-password\"`\n\n(Dono ka ek hi chahiye to sirf `CHAT_PIN = \"...\"`.) Password code ya GitHub me mat likhna.")
        return
    me = st.session_state.get("chat_user")
    avail = [u for u in USERS if P.get(u)]
    if me not in avail:                                          # ---- login screen (shown every time the tab is opened in a new session)
        st.info("🔐 Chat secure hai. Naam chuno aur password daalo.")
        with st.form("chat_login"):
            u = st.radio("Tum kaun ho?", avail, horizontal=True); pw = st.text_input("Password", type="password"); ok = st.form_submit_button("Login")
        if ok:
            good, msg = check(u, pw, P.get(u, ""))
            if good: st.session_state["chat_user"] = u; st.rerun()
            else: st.error(msg)
        return
    notify_button(st)
    c1, c2 = st.columns([5, 1]); c1.success(f"Login: **{me}**")
    if c2.button("Logout", key="chat_logout"): st.session_state.pop("chat_user", None); st.rerun()
    tg = (_secret(st, "TG_TOKEN"), _secret(st, "TG_CHAT_ID"))
    others = [u for u in USERS if u != me and P.get(u)]
    st.caption("Dono apne-apne device par yehi dashboard kholo aur login karo. Naye message ~3 second me dikhte hain." + (" Har message Telegram par bhi jata hai." if tg[0] and tg[1] else ""))

    def feed():
        heartbeat(me); flush(st)
        st.caption("  ·  ".join(("🟢" if online(o) else "⚪") + f" **{o}** {last_seen_text(o)}" for o in others) or "Dusra koi user abhi set nahi hai.")
        box = st.container(height=420)
        ms = recent(100)
        if not ms: box.info("Abhi koi message nahi. Pehla message tum likho.")
        notify_js(st, me, [m for m in ms if m["u"] != me])
        for m in ms:
            with box.chat_message("user" if m["u"] == me else "assistant", avatar="🧑" if m["u"] == me else "👤"):
                st.markdown(f"**{m['u']}** · {_ist(m['ts'])}\n\n{m['t']}")
    if hasattr(st, "fragment"): st.fragment(run_every=3)(feed)()
    else: feed(); st.button("🔄 Refresh", key="chat_refresh")
    with st.form("chat_form", clear_on_submit=True):
        c1, c2 = st.columns([6, 1]); txt = c1.text_input("Message", label_visibility="collapsed", placeholder=f"{me} ke naam se likho…"); go = c2.form_submit_button("Send")
    if go and txt.strip(): add(me, txt, tg); flush(st, True); st.rerun()
    with st.expander("💾 Chat history: save / Telegram"):
        st.caption("💾 " + store.ready(st)[1]); b1, b2 = st.columns(2)
        b1.download_button("⬇️ Download", export_text(), file_name="btc_tool_chat.txt", key="chat_dl")
        if b2.button("📎 File Telegram par bhejo", key="chat_tgfile"): ok, msg = store.tg_file(st, "btc_tool_chat.txt", export_text().encode(), "💬 Chat history"); (st.success if ok else st.error)(msg)
