"""
Conduit routing: decide which code a bug is about and who should own it.

    1. Search Pinecone for the chunks closest to the bug text.
    2. Optionally ask an LLM which chunks are really responsible, for a short
       triage note, and for questions to ask the reporter when the report is thin.
    3. Run git blame on the top 3 files (only the matched lines) and score each
       author: lines they own x file weight (3, 2, 1).
    4. Map authors to Cliq users through the "people" table Conduit keeps.
    5. Rate the confidence of each candidate, in two parts:
       where: how sure the AI is that the cause is in the files it picked
              (no AI: a middle value based on code search only)
       who:   the candidate's share of the blamed code (capped when there is little code)
       Each candidate's confidence is the lower of the two. The extension compares
       it with the org's minimum and sends low-confidence bugs to the team lead.
"""
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor

import requests

import index_repo
import quickml

GITHUB_GRAPHQL = "https://api.github.com/graphql"
FILE_WEIGHTS = (3, 2, 1)
MAX_CANDIDATES = 5
SNIPPET_CHARS = 900

BLAME_FIELDS = ("{target{... on Commit{blame(path:$path){ranges{startingLine endingLine "
                "commit{author{name email user{login}}}}}}}}")
BLAME_QUERY = (
    "query($owner:String!,$name:String!,$path:String!){repository(owner:$owner,name:$name)"
    "{defaultBranchRef" + BLAME_FIELDS + "}}"
)
# the same, on a chosen branch
BLAME_QUERY_REF = (
    "query($owner:String!,$name:String!,$path:String!,$ref:String!){repository(owner:$owner,name:$name)"
    "{ref(qualifiedName:$ref)" + BLAME_FIELDS + "}}"
)
BRANCH_RE = re.compile(r"^[A-Za-z0-9._/-]{1,200}$")
# GitHub's private commit emails carry the username: 12345+login@users.noreply.github.com
NOREPLY_RE = re.compile(r"^(?:\d+\+)?([a-z0-9-]+)@users\.noreply\.github\.com$")
# keep the whole /route call inside the time Cliq waits for an answer
QUICKML_TIMEOUT = 12
LLM_TIMEOUT = 10
# "where" confidence for each level the AI can give
CODE_CONFIDENCE = {"high": 90, "medium": 65, "low": 35}
NO_AI_CONFIDENCE = 65
# fewer blamed lines than this is too little to be sure who owns the code
THIN_LINES = 5
THIN_CAP = 50


class RouteError(Exception):
    pass


class BranchMissing(RouteError):
    """The chosen branch doesn't exist (renamed or deleted); blame falls back to the default branch."""


# ---------------------------------------------------------------- search

def search_chunks(host, api_key, namespace, text, top_k=8):
    body = {
        "query": {"inputs": {"text": text}, "top_k": top_k},
        "fields": ["path", "lines", index_repo.TEXT_FIELD],
    }
    resp = requests.post(f"https://{host}/records/namespaces/{namespace}/search",
                         headers=index_repo.pinecone_headers(api_key), json=body, timeout=15)
    if resp.status_code != 200:
        raise RouteError(f"code search failed (Pinecone said {resp.status_code})")
    hits = []
    for hit in resp.json().get("result", {}).get("hits", []):
        fields = hit.get("fields", {})
        if fields.get("path") and fields.get("lines"):
            hits.append({"path": fields["path"], "lines": str(fields["lines"]),
                         "text": fields.get(index_repo.TEXT_FIELD, ""),
                         "score": hit.get("_score", 0)})
    return hits


# ---------------------------------------------------------------- LLM

def llm_triage(llm, title, description, severity, hits, ask_questions):
    """Return {"ranked": [hit indexes], "note": str, "questions": [str],
    "code_level": "high"|"medium"|"low"|"", "code_reason": str}, {"error": str}, or None."""
    if not (llm and (llm.get("key") or quickml.configured(llm.get("quickml"))) and hits):
        return None
    snippets = []
    for i, hit in enumerate(hits):
        code = hit["text"]
        if code.startswith("File: "):
            code = code.split("\n", 1)[1] if "\n" in code else ""
        snippets.append(f"[{i}] {hit['path']} (lines {hit['lines']})\n{code[:SNIPPET_CHARS]}")
    ask = (
        "If the report lacks something a developer needs to find the bug (steps to reproduce, "
        "expected vs actual behaviour, which page or screen), add up to 3 short questions for the "
        "reporter, each under 90 characters. If the report is clear enough, return an empty list."
        if ask_questions else "Return an empty list for questions."
    )
    prompt = (
        f"Bug report\nTitle: {title}\nSeverity: {severity}\nDescription: {description}\n\n"
        f"Code snippets found by search:\n\n" + "\n\n".join(snippets) + "\n\n"
        "Which snippets most likely contain the cause of this bug? Rank up to 3 snippet numbers "
        "(the number in square brackets, as an integer), best first. Write a note of at most two sentences naming the likely cause; in the note refer to files by "
        "their file name (for example favorite-button.component.ts), never by snippet number. "
        f"{ask} "
        "Also say how sure you are that the cause is in the snippets you ranked: \"high\" when the "
        "report clearly points to that code, \"medium\" when it is the best guess, \"low\" when the "
        "report is vague or the cause could be somewhere else. Add a reason under 100 characters "
        "that a team lead can read, naming files by file name.\n\n"
        "Answer with JSON only, exactly this shape:\n"
        '{"ranked": [0, 2], "note": "...", "questions": [], "confidence": "medium", "confidence_reason": "..."}'
    )
    data, model, problems = None, "", []
    # Zoho's own model first (Catalyst QuickML), then the OpenAI-compatible fallback (Groq)
    if quickml.configured(llm.get("quickml")):
        try:
            data = parse_json(quickml.generate(llm["quickml"], prompt, timeout=QUICKML_TIMEOUT))
            model = llm["quickml"].get("label") or "QuickML"
        except (quickml.QuickMLError, requests.RequestException, ValueError, TypeError) as err:
            problems.append(str(err) if isinstance(err, quickml.QuickMLError) else "QuickML call failed")
            data = None
    if not isinstance(data, dict) and llm.get("key"):
        try:
            resp = requests.post(
                llm["base"].rstrip("/") + "/chat/completions",
                headers={"Authorization": f"Bearer {llm['key']}", "Content-Type": "application/json",
                         "User-Agent": "conduit-indexer/1.0"},
                json=chat_body(llm, prompt),
                timeout=LLM_TIMEOUT)
            if resp.status_code != 200:
                problems.append(f"AI call failed ({resp.status_code})")
            else:
                data = parse_json(resp.json()["choices"][0]["message"]["content"])
                model = llm["model"]
        except (requests.RequestException, KeyError, IndexError, ValueError, TypeError):
            problems.append("AI call failed")
            data = None
    if not isinstance(data, dict):
        return {"error": "; ".join(problems) or "AI reply was not JSON"}
    ranked = []
    for item in data.get("ranked", []) or []:
        index = to_index(item, hits)
        if index is not None:
            ranked.append(index)
    questions = [str(q).strip()[:100] for q in data.get("questions", []) if str(q).strip()][:3]
    level = str(data.get("confidence", "")).strip().lower()
    return {"ranked": list(dict.fromkeys(ranked))[:3],
            "note": clean_note(str(data.get("note", "")), hits)[:400],
            "questions": questions if ask_questions else [],
            "model": model,
            "code_level": level if level in CODE_CONFIDENCE else "",
            "code_reason": clean_note(str(data.get("confidence_reason", "")), hits)[:120]}


def clean_note(note, hits):
    """Replace leftover snippet references like ([1]) or [1] with the file name."""
    def name(match):
        i = int(match.group(1))
        return hits[i]["path"].rsplit("/", 1)[-1] if 0 <= i < len(hits) else ""
    note = re.sub(r"\(\s*\[(\d+)\]\s*\)", lambda m: "(" + name(m) + ")" if name(m) else "", note)
    note = re.sub(r"\[(\d+)\]", name, note)
    note = re.sub(r"\(?\s*snippets?\s*#?\d+(\s*(-|–|,|and|&)\s*#?\d+)*\s*\)?", " ", note, flags=re.I)
    note = re.sub(r"\(\s*\)", "", note)
    return re.sub(r"\s{2,}", " ", note).replace(" ,", ",").replace(" .", ".").strip()


def to_index(item, hits):
    """Models sometimes answer with a file name or "[2]" instead of 2; accept all of them."""
    if isinstance(item, bool):
        return None
    if isinstance(item, int):
        return item if 0 <= item < len(hits) else None
    text = str(item).strip().strip("[]").strip()
    if text.isdigit():
        number = int(text)
        return number if number < len(hits) else None
    for i, hit in enumerate(hits):
        if text and (hit["path"] == text or hit["path"].endswith("/" + text)):
            return i
    return None


def chat_body(llm, prompt):
    body = {"model": llm["model"], "temperature": 0,
            "messages": [{"role": "system",
                          "content": "You triage bug reports for a software team. Reply with JSON only."},
                         {"role": "user", "content": prompt}]}
    # gpt-oss models think before answering; keep that short so Cliq doesn't time out
    if "gpt-oss" in llm["model"]:
        body["reasoning_effort"] = "low"
    return body


def parse_json(text):
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        return json.loads(text)
    except ValueError:
        match = re.search(r"\{.*\}", text, re.S)
        if not match:
            raise
        return json.loads(match.group(0))


# ---------------------------------------------------------------- blame

def is_bot(name, email, login):
    joined = f"{name} {email} {login}".lower()
    return "[bot]" in joined or "dependabot" in joined or "github-actions" in joined


def blame_file(owner, repo, token, path, start, end, ref=None):
    """Return {author_key: {"lines": n, "name", "email", "login"}} for lines start..end.
    Uses the repository's default branch, or `ref` when a branch was chosen."""
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    variables = {"owner": owner, "name": repo, "path": path}
    query, field = BLAME_QUERY, "defaultBranchRef"
    if ref:
        query, field = BLAME_QUERY_REF, "ref"
        variables["ref"] = ref if ref.startswith("refs/") else f"refs/heads/{ref}"
    resp = requests.post(GITHUB_GRAPHQL, headers=headers, timeout=12, json={
        "query": query, "variables": variables})
    if resp.status_code == 401:
        raise RouteError("GitHub blame failed (401): the project token was rejected")
    if resp.status_code != 200:
        raise RouteError(f"GitHub blame failed ({resp.status_code})")
    payload = resp.json() or {}
    data = payload.get("data") or {}
    repository = data.get("repository")
    if ref and repository is not None and repository.get("ref") is None:
        raise BranchMissing(f"branch {ref} not found")
    try:
        ranges = repository[field]["target"]["blame"]["ranges"]
    except (KeyError, TypeError):
        reason = ""
        for err in payload.get("errors") or []:
            reason = str(err.get("message") or err.get("type") or "")[:160]
            break
        raise RouteError(f"GitHub returned no blame for {path}" + (f": {reason}" if reason else ""))
    owners = {}
    for r in ranges:
        lo, hi = max(r["startingLine"], start), min(r["endingLine"], end)
        if lo > hi:
            continue
        author = (r.get("commit") or {}).get("author") or {}
        name = author.get("name") or ""
        email = (author.get("email") or "").lower()
        login = ((author.get("user") or {}).get("login") or "").lower()
        if is_bot(name, email, login):
            continue
        key = login or email
        if not key:
            continue
        entry = owners.setdefault(key, {"lines": 0, "name": name or key, "email": email, "login": login})
        entry["lines"] += hi - lo + 1
    return owners


# ---------------------------------------------------------------- people

def match_cliq(info, people, linked_emails):
    """Find the Cliq user for a blame author: by GitHub login, by the login inside a
    GitHub noreply email, by commit email, or when the commit email is itself a linked Cliq email."""
    login, email = info.get("login") or "", info.get("email") or ""
    if login and people.get(login):
        return people[login]
    noreply = NOREPLY_RE.match(email)
    if noreply and people.get(noreply.group(1)):
        return people[noreply.group(1)]
    if email and people.get(email):
        return people[email]
    if email and email in linked_emails:
        return email
    return ""


# ---------------------------------------------------------------- confidence

def code_confidence(ai):
    """Where: how sure we are that the cause is in the files that were blamed."""
    if ai and "error" not in ai and ai.get("code_level"):
        level = ai["code_level"]
        return {"level": level, "percent": CODE_CONFIDENCE[level],
                "reason": ai.get("code_reason", ""), "source": "ai"}
    reason = "AI unavailable; based on code search only"
    if ai and "error" not in ai:
        reason = "AI gave no confidence; based on code search only"
    return {"level": "medium", "percent": NO_AI_CONFIDENCE, "reason": reason, "source": "search"}


def rate_candidates(candidates, code_percent, blamed_lines):
    """Who: each candidate's share of the blamed code, then the lower of where and who."""
    total = sum(c["score"] for c in candidates)
    thin = blamed_lines < THIN_LINES
    for cand in candidates:
        share = round(100 * cand["score"] / total) if total else 0
        if thin:
            share = min(share, THIN_CAP)
        cand["share"] = share
        cand["confidence"] = min(share, code_percent)
    return thin


# ---------------------------------------------------------------- main

def pick_files(hits, ranked):
    """Up to 3 distinct files, in the order the AI (or the search) ranked them."""
    order = list(ranked) + [i for i in range(len(hits)) if i not in ranked]
    files, seen = [], set()
    for i in order:
        hit = hits[i]
        if hit["path"] in seen:
            continue
        seen.add(hit["path"])
        files.append(hit)
        if len(files) == 3:
            break
    return files


def route(req, host, pinecone_key, llm=None):
    repo_full = req["repo"]
    owner, repo = repo_full.split("/", 1)
    token = req.get("token", "")
    ref = str(req.get("ref") or "").strip()
    if ref and not BRANCH_RE.match(ref):
        ref = ""
    people = {str(k).lower(): str(v).lower() for k, v in (req.get("people") or {}).items()}
    text = f"{req.get('title', '')}. {req.get('description', '')}"
    warnings = []

    started = time.monotonic()
    hits = search_chunks(host, pinecone_key, req["namespace"], text)
    if not hits:
        raise RouteError(f"no matching code; has namespace {req['namespace']} been indexed?")
    searched = time.monotonic()

    ai = llm_triage(llm, req.get("title", ""), req.get("description", ""), req.get("severity", ""),
                    hits, bool(req.get("ask_questions")))
    ranked, note, questions, ai_used = [], "", [], False
    if ai and "error" in ai:
        warnings.append(ai["error"] + "; used the search order instead")
    elif ai:
        ranked, note, questions, ai_used = ai["ranked"], ai["note"], ai["questions"], True
    triaged = time.monotonic()

    files = pick_files(hits, ranked)
    branch_missing = []

    def blame_one(item):
        index, hit = item
        start, end = (int(x) for x in hit["lines"].split("-"))
        try:
            try:
                return index, blame_file(owner, repo, token, hit["path"], start, end, ref or None), None
            except BranchMissing as err:
                branch_missing.append(str(err))
                return index, blame_file(owner, repo, token, hit["path"], start, end, None), None
        except (RouteError, requests.RequestException, ValueError) as err:
            return index, {}, str(err)

    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(blame_one, enumerate(files)))
    blamed = time.monotonic()
    if branch_missing:
        warnings.append(f"{branch_missing[0]}; used the default branch for blame")

    linked_emails = set(people.values())
    scores, debug_files, blamed_lines = {}, [], 0
    for index, owners, error in results:
        if error:
            warnings.append(error)
        authors = []
        for key, info in owners.items():
            cliq = match_cliq(info, people, linked_emails)
            authors.append({"key": key, "login": info["login"], "email": info["email"],
                            "lines": info["lines"], "cliq": cliq})
            blamed_lines += info["lines"]
            merge_key = cliq or key
            cand = scores.setdefault(merge_key, {"key": key, "name": info["name"], "login": info["login"],
                                                 "email": info["email"], "cliq": cliq, "score": 0,
                                                 "files": []})
            cand["score"] += info["lines"] * FILE_WEIGHTS[index]
            if files[index]["path"] not in cand["files"]:
                cand["files"].append(files[index]["path"])
        debug_files.append({"path": files[index]["path"], "lines": files[index]["lines"],
                            "authors": authors, "error": error or ""})

    ranked_all = sorted(scores.values(), key=lambda c: -c["score"])
    where = code_confidence(ai)
    thin = rate_candidates(ranked_all, where["percent"], blamed_lines)
    candidates = ranked_all[:MAX_CANDIDATES]
    return {
        "files": [{"path": f["path"], "lines": f["lines"],
                   "url": f"https://github.com/{repo_full}/blob/{ref or 'HEAD'}/{f['path']}#L"
                          + f["lines"].replace("-", "-L")} for f in files],
        "candidates": candidates,
        "note": note,
        "questions": questions,
        "ai_used": ai_used,
        "ai_model": ai.get("model", "") if (ai and "error" not in ai) else "",
        "warnings": warnings,
        "code_confidence": where,
        "blamed_lines": blamed_lines,
        "thin_evidence": thin,
        "debug": {
            "ref": ref or "(default branch)",
            "token": "set" if token else "missing",
            "linked_people": sorted(people.keys()),
            "hits": [f"{h['path']}:{h['lines']}" for h in hits],
            "ranked": ranked,
            "files": debug_files,
            "seconds": {"search": round(searched - started, 2), "ai": round(triaged - searched, 2),
                        "blame": round(blamed - triaged, 2), "total": round(blamed - started, 2)},
        },
    }
