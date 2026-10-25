"""
Conduit indexer service.

A small web service that does Conduit's heavy lifting:
    POST /index   index a GitHub repo into Pinecone (Add repo, Re-index)
    GET  /status  indexing progress for the /repo card
    POST /route   decide which code a bug is about and who should own it (/bug)
    POST /tickets/add, /tickets/remove, /tickets/similar, /tickets/clear
                  open tickets as searchable text, to catch duplicate reports
    POST /register
                  give a newly installed org its own secret
    POST /reminders/connect, /reminders/disconnect
                  an org hands over (or withdraws) an extension token so the
                  indexer can tick its copy of Conduit for reminders
Each org's secret carries a tenant id, and every namespace it touches is stored
under that tenant, so two orgs with a project called "payments" never mix.
It also "ticks" every org that turned on reminders, so each one's copy of
Conduit can send them.

Environment variables
    CONDUIT_SECRET      required. Any long random string. Signs every org's secret.
                        Used directly as a secret it acts as the original org,
                        whose data has no tenant prefix.
    CONDUIT_REGISTER_KEY optional. Turns on /register; the same value is built into
                        the extension, so only Conduit itself can sign orgs up.
    PINECONE_API_KEY    required. Your Pinecone API key.
    PINECONE_INDEX      optional. Index name, default "conduit".
    CLIQ_WEBHOOK_TOKEN  optional. A Cliq webhook token; when set, the service
                        messages the person through the bot when indexing ends.
    CLIQ_BOT_NAME       optional. Bot unique name, default "conduit".
    CLIQ_APPKEYS        App key of the Conduit extension (My Extensions -> Conduit ->
                        Connectors), used with CLIQ_WEBHOOK_TOKEN for the
                        "indexing finished" message.
    CLIQ_API_BASE       optional. Default https://cliq.zoho.com; India accounts
                        use https://cliq.zoho.in
    TICK_MINUTES        optional. How often to tick connected orgs while awake,
                        default 10. 0 turns it off (Catalyst Cron calls /tick anyway).
    LLM_API_KEY         optional. Turns on AI triage. A Groq key (gsk_...) by default.
    LLM_BASE_URL        optional. Any OpenAI-compatible endpoint; default Groq,
                        https://api.groq.com/openai/v1
    LLM_MODEL           optional. Default openai/gpt-oss-120b
    QUICKML_URL, QUICKML_ENDPOINT_KEY, QUICKML_ORG
                        optional. A Catalyst QuickML LLM endpoint; when set (with the
                        three ZOHO_* values) it is tried first and LLM_* is the fallback.
    QUICKML_ENVIRONMENT optional. Development (default) or Production
    QUICKML_MODEL_LABEL optional. Name shown in /repo, default GLM-4.7-Flash
    ZOHO_CLIENT_ID, ZOHO_CLIENT_SECRET, ZOHO_REFRESH_TOKEN
                        a Zoho Self Client with scope QuickML.deployment.READ
    ZOHO_ACCOUNTS_URL   optional. Default https://accounts.zoho.com
    DUP_THRESHOLD       optional. How similar a new bug must be to an open ticket
                        to count as a duplicate, default 0.87

Runs on Zoho Catalyst AppSail (reads X_ZOHO_CATALYST_LISTEN_PORT) or any host
that sets PORT, such as Render.
"""
import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
from datetime import datetime, timezone

import requests
from flask import Flask, jsonify, request, send_from_directory

import index_repo
import quickml
import registry
import router
import tickets

app = Flask(__name__)

SECRET = os.environ.get("CONDUIT_SECRET", "")
REGISTER_KEY = os.environ.get("CONDUIT_REGISTER_KEY", "")
PINECONE_KEY = os.environ.get("PINECONE_API_KEY", "")
INDEX_NAME = os.environ.get("PINECONE_INDEX", "conduit")
CLIQ_TOKEN = os.environ.get("CLIQ_WEBHOOK_TOKEN", "")
CLIQ_BOT = os.environ.get("CLIQ_BOT_NAME", "conduit")
CLIQ_BASE = os.environ.get("CLIQ_API_BASE", "https://cliq.zoho.com").rstrip("/")
CLIQ_APPKEYS = [k.strip() for k in os.environ.get("CLIQ_APPKEYS", "").split(",") if k.strip()]
TICK_MINUTES = float(os.environ.get("TICK_MINUTES", "10") or 0)
LLM = {
    "key": os.environ.get("LLM_API_KEY", ""),
    "base": os.environ.get("LLM_BASE_URL", "https://api.groq.com/openai/v1"),
    "model": os.environ.get("LLM_MODEL", "openai/gpt-oss-120b"),
    # Catalyst QuickML (Zoho-hosted model); tried first when configured
    "quickml": {
        "url": os.environ.get("QUICKML_URL", ""),
        "endpoint_key": os.environ.get("QUICKML_ENDPOINT_KEY", ""),
        "org": os.environ.get("QUICKML_ORG", ""),
        "environment": os.environ.get("QUICKML_ENVIRONMENT", "Development"),
        "label": os.environ.get("QUICKML_MODEL_LABEL", "GLM-4.7-Flash"),
        "client_id": os.environ.get("ZOHO_CLIENT_ID", ""),
        "client_secret": os.environ.get("ZOHO_CLIENT_SECRET", ""),
        "refresh_token": os.environ.get("ZOHO_REFRESH_TOKEN", ""),
        "accounts": os.environ.get("ZOHO_ACCOUNTS_URL", "https://accounts.zoho.com"),
    },
}

DUP_THRESHOLD = float(os.environ.get("DUP_THRESHOLD", tickets.DEFAULT_THRESHOLD) or tickets.DEFAULT_THRESHOLD)

REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
NAMESPACE_RE = re.compile(r"^[a-z0-9_-]{1,64}$")
TOKEN_RE = re.compile(r"^cdt_(o[a-z0-9]{9})_([a-f0-9]{32})$")
ENDPOINT_RE = re.compile(r"^https://([a-z.]+)/api/v2/applications/\d+/incoming\?appkey=[A-Za-z0-9+/=_%-]+$")
# Cliq data centres; an org's token only works on its own one
CLIQ_HOSTS = ["cliq.zoho.com", "cliq.zoho.in", "cliq.zoho.eu", "cliq.zoho.com.au",
              "cliq.zoho.jp", "cliq.zohocloud.ca", "cliq.zoho.sa", "cliq.zoho.com.cn"]

jobs = {}             # namespace -> job dict
jobs_lock = threading.Lock()
host_cache = {}       # index name -> host


def now():
    return datetime.now(timezone.utc)


def stamp(moment):
    return moment.strftime("%d %b %H:%M UTC")


def sign(tenant):
    return hmac.new(SECRET.encode(), tenant.encode(), hashlib.sha256).hexdigest()[:32]


def tenant_of(given):
    """The tenant a secret belongs to: "" for the original org, None if it is not valid."""
    if not SECRET or not given:
        return None
    if hmac.compare_digest(given, SECRET):
        return ""
    m = TOKEN_RE.match(given)
    if m and hmac.compare_digest(m.group(2), sign(m.group(1))):
        return m.group(1)
    return None


def caller():
    return tenant_of(request.headers.get("X-Conduit-Secret", ""))


@app.before_request
def guard_registry():
    """No project may be called like the registry namespace."""
    ns = request.args.get("namespace", "")
    if not ns and request.is_json:
        ns = str((request.get_json(silent=True) or {}).get("namespace", ""))
    if ns.startswith("__"):
        return jsonify({"error": "namespace must not start with __"}), 400


def scoped(tenant, namespace):
    """Where a project's data lives in Pinecone for this tenant."""
    return f"{tenant}-{namespace}" if tenant else namespace


def get_host():
    if INDEX_NAME not in host_cache:
        host_cache[INDEX_NAME] = index_repo.ensure_index(PINECONE_KEY, INDEX_NAME)
    return host_cache[INDEX_NAME]


def notify(email, text):
    """Message one person through the Cliq bot. Best effort only."""
    if not (CLIQ_TOKEN and email):
        return
    params = {"zapikey": CLIQ_TOKEN}
    if CLIQ_APPKEYS:
        params["appkey"] = CLIQ_APPKEYS[0]
    try:
        requests.post(f"{CLIQ_BASE}/api/v2/bots/{CLIQ_BOT}/message",
                      params=params, json={"text": text, "userids": email}, timeout=20)
    except requests.RequestException:
        pass


def summary(job):
    state = job["state"]
    if state == "running":
        if job["stage"] == "upload" and job["total"]:
            pct = int(100 * job["done"] / job["total"])
            return f"indexing, {pct}% ({job['done']}/{job['total']} chunks)"
        return "indexing, downloading the repo"
    if state == "ready":
        return (f"indexed, {job['chunks']} chunks from {job['files']} files, "
                f"finished {stamp(job['finished'])}")
    return f"indexing failed: {job['error']}"


def public(job, namespace):
    return {
        "namespace": namespace,
        "state": job["state"],
        "summary": summary(job),
        "repo": job["repo"],
        "files": job.get("files"),
        "chunks": job.get("chunks"),
        "error": job.get("error"),
    }


def worker(key, namespace, repo, token, ref, email):
    """key is where the data goes in Pinecone; namespace is the name the org knows."""
    job = jobs[key]

    def progress(stage, done, total):
        job["stage"], job["done"], job["total"] = stage, done, total

    try:
        files, chunks, host = index_repo.run_index(
            repo, key, token, PINECONE_KEY, INDEX_NAME, ref, progress)
        host_cache[INDEX_NAME] = host
        job.update(state="ready", files=files, chunks=chunks, finished=now())
        notify(email, f"✅ Indexing finished for *{namespace}* ({repo}): "
                      f"{chunks} chunks from {files} files. /bug can now search it.")
    except index_repo.IndexerError as err:
        job.update(state="failed", error=str(err), finished=now())
        notify(email, f"⚠️ Indexing failed for *{namespace}* ({repo}): {err}")
    except Exception as err:  # keep the service alive whatever happens
        job.update(state="failed", error=f"unexpected error: {err}", finished=now())
        notify(email, f"⚠️ Indexing failed for *{namespace}* ({repo}) with an unexpected error.")


def ai_label():
    names = []
    if quickml.configured(LLM["quickml"]):
        names.append(LLM["quickml"]["label"])
    if LLM["key"]:
        names.append(LLM["model"])
    return " → ".join(names) if names else "off"


@app.get("/")
def health():
    problems = []
    if not SECRET:
        problems.append("CONDUIT_SECRET is not set")
    if not PINECONE_KEY:
        problems.append("PINECONE_API_KEY is not set")
    return jsonify({
        "service": "conduit-indexer", "ok": not problems, "problems": problems,
        "ai": ai_label(),
        "registration": "open" if (SECRET and REGISTER_KEY) else "off",
        "reminders": f"every {TICK_MINUTES:g} min" if TICK_MINUTES > 0 else "on demand",
    })


@app.post("/index")
def start_index():
    tenant = caller()
    if tenant is None:
        return jsonify({"error": "wrong or missing secret"}), 401
    if not PINECONE_KEY:
        return jsonify({"error": "the indexer has no PINECONE_API_KEY"}), 500
    body = request.get_json(silent=True) or {}
    repo = str(body.get("repo", "")).strip()
    namespace = str(body.get("namespace", "")).strip()
    token = str(body.get("token", "")).strip()
    ref = str(body.get("ref", "")).strip() or None
    email = str(body.get("notify", "")).strip()
    if not REPO_RE.match(repo):
        return jsonify({"error": "repo must look like owner/name"}), 400
    if not NAMESPACE_RE.match(namespace):
        return jsonify({"error": "namespace must be lowercase letters, digits, - or _"}), 400
    key = scoped(tenant, namespace)

    with jobs_lock:
        current = jobs.get(key)
        if current and current["state"] == "running":
            return jsonify(public(current, namespace)), 409
        jobs[key] = {"state": "running", "stage": "download", "done": 0, "total": 0,
                     "repo": repo, "started": now()}
    threading.Thread(target=worker, args=(key, namespace, repo, token, ref, email),
                     daemon=True).start()
    return jsonify(public(jobs[key], namespace)), 202


@app.post("/forget")
def forget_repo():
    """Delete a project's chunks from Pinecone when it is removed from Conduit."""
    tenant = caller()
    if tenant is None:
        return jsonify({"error": "wrong or missing secret"}), 401
    if not PINECONE_KEY:
        return jsonify({"error": "the indexer has no PINECONE_API_KEY"}), 500
    body = request.get_json(silent=True) or {}
    namespace = str(body.get("namespace", "")).strip()
    if not NAMESPACE_RE.match(namespace):
        return jsonify({"error": "namespace must be lowercase letters, digits, - or _"}), 400
    key = scoped(tenant, namespace)
    with jobs_lock:
        current = jobs.get(key)
        if current and current["state"] == "running":
            return jsonify({"error": "this project is being indexed right now"}), 409
        jobs.pop(key, None)
    try:
        ok = index_repo.clear_namespace(get_host(), PINECONE_KEY, key)
        tickets.forget(get_host(), PINECONE_KEY, key)
    except (index_repo.IndexerError, requests.RequestException) as err:
        return jsonify({"error": f"could not reach Pinecone: {err.__class__.__name__}"}), 502
    if not ok:
        return jsonify({"error": "Pinecone refused to delete the data"}), 502
    return jsonify({"namespace": namespace, "deleted": True})


@app.post("/route")
def route_bug():
    tenant = caller()
    if tenant is None:
        return jsonify({"error": "wrong or missing secret"}), 401
    if not PINECONE_KEY:
        return jsonify({"error": "the indexer has no PINECONE_API_KEY"}), 500
    body = request.get_json(silent=True) or {}
    repo = str(body.get("repo", "")).strip()
    namespace = str(body.get("namespace", "")).strip()
    if not REPO_RE.match(repo):
        return jsonify({"error": "repo must look like owner/name"}), 400
    if not NAMESPACE_RE.match(namespace):
        return jsonify({"error": "namespace must be lowercase letters, digits, - or _"}), 400
    people = body.get("people") or {}
    if isinstance(people, str):
        try:
            people = json.loads(people)
        except ValueError:
            people = {}
    req = {
        "repo": repo, "namespace": scoped(tenant, namespace), "token": str(body.get("token", "")).strip(),
        "title": str(body.get("title", ""))[:300], "description": str(body.get("description", ""))[:3000],
        "severity": str(body.get("severity", "")), "people": people,
        "ask_questions": str(body.get("ask_questions", "")).lower() in ("true", "1", "yes"),
        "ref": str(body.get("ref", "")).strip(),
    }
    try:
        result = router.route(req, get_host(), PINECONE_KEY, LLM)
    except (router.RouteError, index_repo.IndexerError) as err:
        log_route(tenant, repo, namespace, req["ref"], people, error=str(err))
        return jsonify({"error": str(err)}), 422
    except requests.RequestException as err:
        log_route(tenant, repo, namespace, req["ref"], people, error=f"network error: {err.__class__.__name__}")
        return jsonify({"error": f"network error: {err.__class__.__name__}"}), 502
    log_route(tenant, repo, namespace, req["ref"], people, result=result)
    return jsonify(result)


def log_route(tenant, repo, namespace, ref, people, result=None, error=""):
    """One line per /route call in the Catalyst logs: what was searched, blamed and matched."""
    line = {"event": "route", "tenant": tenant, "repo": repo, "namespace": namespace,
            "ref": ref or "(default branch)", "linked_people": len(people or {})}
    if error:
        line["error"] = error
    if result:
        line["debug"] = result.get("debug", {})
        line["candidates"] = [{"key": c["key"], "cliq": c["cliq"], "score": c["score"],
                               "share": c.get("share"), "confidence": c.get("confidence")}
                              for c in result.get("candidates", [])]
        line["code_confidence"] = result.get("code_confidence")
        line["warnings"] = result.get("warnings", [])
        line["ai"] = result.get("ai_model") or "search order"
    print("CONDUIT " + json.dumps(line, default=str), flush=True)


def ticket_request():
    """Common checks for the /tickets endpoints. Returns (body, error response)."""
    tenant = caller()
    if tenant is None:
        return None, (jsonify({"error": "wrong or missing secret"}), 401)
    if not PINECONE_KEY:
        return None, (jsonify({"error": "the indexer has no PINECONE_API_KEY"}), 500)
    body = request.get_json(silent=True) or {}
    namespace = str(body.get("namespace", "")).strip()
    if not NAMESPACE_RE.match(namespace):
        return None, (jsonify({"error": "namespace must be lowercase letters, digits, - or _"}), 400)
    body["namespace"] = scoped(tenant, namespace)
    return body, None


@app.post("/tickets/add")
def tickets_add():
    body, err = ticket_request()
    if err:
        return err
    record_id = str(body.get("record_id", "")).strip()
    if not record_id:
        return jsonify({"error": "record_id is required"}), 400
    try:
        tickets.add(get_host(), PINECONE_KEY, body["namespace"], record_id,
                    str(body.get("ticket_id", "")), str(body.get("title", ""))[:300],
                    str(body.get("text", ""))[:3000])
    except (index_repo.IndexerError, requests.RequestException) as e:
        return jsonify({"error": f"could not store the ticket: {e.__class__.__name__}"}), 502
    return jsonify({"stored": record_id})


@app.post("/tickets/remove")
def tickets_remove():
    body, err = ticket_request()
    if err:
        return err
    record_id = str(body.get("record_id", "")).strip()
    if not record_id:
        return jsonify({"error": "record_id is required"}), 400
    try:
        ok = tickets.remove(get_host(), PINECONE_KEY, body["namespace"], record_id)
    except (index_repo.IndexerError, requests.RequestException) as e:
        return jsonify({"error": f"could not reach Pinecone: {e.__class__.__name__}"}), 502
    return jsonify({"removed": record_id, "ok": ok})


@app.post("/tickets/clear")
def tickets_clear():
    """Forget every stored ticket of one project (used by /sweep). The code index is kept."""
    body, err = ticket_request()
    if err:
        return err
    try:
        ok = tickets.forget(get_host(), PINECONE_KEY, body["namespace"])
    except (index_repo.IndexerError, requests.RequestException) as e:
        return jsonify({"error": f"could not reach Pinecone: {e.__class__.__name__}"}), 502
    return jsonify({"cleared": bool(ok)})


@app.post("/tickets/similar")
def tickets_similar():
    body, err = ticket_request()
    if err:
        return err
    info = {}
    try:
        matches = tickets.similar(get_host(), PINECONE_KEY, body["namespace"],
                                  str(body.get("title", ""))[:300], str(body.get("text", ""))[:3000],
                                  DUP_THRESHOLD, body.get("exclude"), info)
    except (index_repo.IndexerError, requests.RequestException) as e:
        return jsonify({"error": f"could not search tickets: {e.__class__.__name__}", "matches": []}), 502
    # "best" is the closest score seen, even below the threshold; handy for tuning DUP_THRESHOLD
    return jsonify({"matches": matches, "threshold": DUP_THRESHOLD, "best": info.get("best", 0)})


def ping_org(endpoint, token):
    """Tick one org's copy of Conduit through its extension incoming webhook."""
    try:
        r = requests.post(endpoint, params={"zapikey": token}, json={"action": "tick"}, timeout=30)
        return r.status_code
    except requests.RequestException:
        return "error"


def ping_orgs():
    """Tick every org that turned on reminders. Returns (orgs, delivered, error)."""
    if not (PINECONE_KEY and SECRET):
        return 0, 0, "the indexer has no PINECONE_API_KEY"
    try:
        orgs = registry.load(get_host(), PINECONE_KEY, SECRET)
    except (index_repo.IndexerError, requests.RequestException) as err:
        return 0, 0, f"could not read the org list: {err}"
    ok = 0
    for org in orgs:
        if ping_org(org["endpoint"], org["token"]) in (200, 204):
            ok += 1
    return len(orgs), ok, None


def ticker():
    """Ping the bots every TICK_MINUTES while the service is awake."""
    while True:
        time.sleep(TICK_MINUTES * 60)
        ping_orgs()


if SECRET and TICK_MINUTES > 0:
    threading.Thread(target=ticker, daemon=True).start()


@app.get("/flux.png")
def flux_icon():
    """Flux's avatar, public so Cliq can show it on messages Conduit posts in channels."""
    resp = send_from_directory(os.path.dirname(os.path.abspath(__file__)), "flux.png", mimetype="image/png")
    resp.headers["Cache-Control"] = "public, max-age=86400"
    return resp


@app.post("/register")
def register():
    """A new org installed Conduit: hand it a secret of its own."""
    given = request.headers.get("X-Conduit-Register", "")
    if not (SECRET and REGISTER_KEY) or not hmac.compare_digest(given, REGISTER_KEY):
        return jsonify({"error": "registration is not open"}), 401
    tenant = "o" + "".join(secrets.choice("abcdefghijklmnopqrstuvwxyz0123456789") for _ in range(9))
    return jsonify({"secret": f"cdt_{tenant}_{sign(tenant)}"})


@app.get("/privacy")
def privacy_page():
    """Public privacy policy, linked from the Zoho Marketplace listing."""
    return send_from_directory(os.path.join(os.path.dirname(os.path.abspath(__file__)), "legal"), "privacy.html", mimetype="text/html")


@app.get("/terms")
def terms_page():
    """Public terms of service, linked from the Zoho Marketplace listing."""
    return send_from_directory(os.path.join(os.path.dirname(os.path.abspath(__file__)), "legal"), "terms.html", mimetype="text/html")


@app.route("/tick", methods=["GET", "POST"])
def tick():
    """For an outside scheduler: keeps the service awake and sends reminders now."""
    given = request.args.get("secret", "") or request.headers.get("X-Conduit-Secret", "")
    if not SECRET or not hmac.compare_digest(given, SECRET):
        return jsonify({"error": "wrong or missing secret"}), 401
    orgs, delivered, error = ping_orgs()
    out = {"orgs": orgs, "delivered": delivered}
    if error:
        out["error"] = error
    return jsonify(out)


@app.post("/reminders/connect")
def reminders_connect():
    """Store an org's extension token, after checking it really reaches their Conduit."""
    tenant = caller()
    if tenant is None:
        return jsonify({"error": "wrong or missing secret"}), 401
    if not PINECONE_KEY:
        return jsonify({"error": "the indexer has no PINECONE_API_KEY"}), 500
    body = request.get_json(silent=True) or {}
    endpoint = str(body.get("endpoint", "")).strip()
    token = str(body.get("token", "")).strip()
    m = ENDPOINT_RE.match(endpoint)
    if not m or m.group(1) not in CLIQ_HOSTS:
        return jsonify({"error": "endpoint must be the extension's incoming webhook URL"}), 400
    given_host = m.group(1)
    if not token or len(token) > 500:
        return jsonify({"error": "token is missing"}), 400
    tried = {}
    # the org's own data centre first, then the others
    for host in [given_host] + [h for h in CLIQ_HOSTS if h != given_host]:
        candidate = endpoint.replace(given_host, host, 1)
        code = ping_org(candidate, token)
        tried[host] = code
        if code in (200, 204):
            try:
                registry.save(get_host(), PINECONE_KEY, SECRET, tenant, candidate, token)
            except (index_repo.IndexerError, requests.RequestException) as e:
                return jsonify({"error": f"could not save: {e.__class__.__name__}"}), 502
            return jsonify({"connected": True, "host": host})
    return jsonify({"error": "Cliq did not accept the token", "tried": tried}), 422


@app.post("/reminders/disconnect")
def reminders_disconnect():
    tenant = caller()
    if tenant is None:
        return jsonify({"error": "wrong or missing secret"}), 401
    try:
        ok = registry.remove(get_host(), PINECONE_KEY, tenant)
    except (index_repo.IndexerError, requests.RequestException) as e:
        return jsonify({"error": f"could not reach Pinecone: {e.__class__.__name__}"}), 502
    return jsonify({"disconnected": ok})


@app.get("/status")
def status():
    tenant = caller()
    if tenant is None:
        return jsonify({"error": "wrong or missing secret"}), 401
    namespace = request.args.get("namespace", "").strip()
    if not NAMESPACE_RE.match(namespace):
        return jsonify({"error": "namespace must be lowercase letters, digits, - or _"}), 400
    key = scoped(tenant, namespace)
    job = jobs.get(key)
    if job:
        return jsonify(public(job, namespace))
    # The service may have restarted since the last run; ask Pinecone instead.
    count = None
    if PINECONE_KEY:
        try:
            count = index_repo.namespace_count(get_host(), PINECONE_KEY, key)
        except index_repo.IndexerError:
            count = None
    if count:
        text = f"indexed, {count} chunks"
        state = "ready"
    elif count == 0:
        text, state = "not indexed yet", "missing"
    else:
        text, state = "status unknown", "unknown"
    return jsonify({"namespace": namespace, "state": state, "summary": text, "chunks": count})


if __name__ == "__main__":
    port = int(os.environ.get("X_ZOHO_CATALYST_LISTEN_PORT") or os.environ.get("PORT") or 9000)
    app.run(host="0.0.0.0", port=port, threaded=True)
