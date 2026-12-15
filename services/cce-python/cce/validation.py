import re
from datetime import datetime, timezone
STOP = {"the","and","for","with","from","that","this","are","was","were","what","when","where","how","does","into","about","your","have","has","will","would","could","should","recent","latest","analyze"}
def tokens(text): return {x for x in re.findall(r"[a-zA-Z0-9]{3,}", text.lower()) if x not in STOP}
def validate(query, output, sources):
    if not sources: return {"score":0.0,"passed":False,"issues":["no_sources_supplied"],"components":{"source_coverage":0.0,"freshness":0.0,"provenance":0.0}}
    qterms, corpus = tokens(query), " ".join(s["content"] for s in sources)
    coverage = len(qterms & tokens(corpus)) / max(1,len(qterms))
    fresh, provenance, issues = [], [], []
    now = datetime.now(timezone.utc)
    for s in sources:
        provenance.append(1.0 if s.get("verified") else 0.5)
        stamp = s.get("observed_at")
        if not stamp:
            fresh.append(0.25); issues.append("source_date_missing:"+s["source_id"]); continue
        try:
            dt = datetime.fromisoformat(stamp.replace("Z","+00:00"))
            if dt.tzinfo is None: dt = dt.replace(tzinfo=timezone.utc)
            age = max(0,(now-dt.astimezone(timezone.utc)).total_seconds()/86400)
            fresh.append(1.0 if age<=30 else .75 if age<=180 else .4 if age<=365 else .1)
            if age>365: issues.append("stale_source:"+s["source_id"])
        except ValueError: fresh.append(0.0); issues.append("invalid_source_date:"+s["source_id"])
    freshness, prov = sum(fresh)/len(fresh), sum(provenance)/len(provenance)
    score = round(.55*coverage + .25*freshness + .20*prov,4)
    if coverage < .25: issues.append("weak_query_source_overlap")
    if not any(s.get("verified") for s in sources): issues.append("no_caller_verified_sources")
    return {"score":score,"passed":not issues and score>=.72,"issues":issues,
            "components":{"source_coverage":round(coverage,4),"freshness":round(freshness,4),"provenance":round(prov,4)},
            "limitations":["heuristic_not_truth_verification","source_authenticity_not_independently_checked","verified_flag_is_caller_assertion"]}
def policy_decision(action):
    if action in ("none","read_only"): return {"decision":"allow_read_only","requires_human_approval":False,"execution_enabled":False}
    return {"decision":"approval_required","requires_human_approval":True,"execution_enabled":False,"reason":"No external side-effect executor is configured; human authorization is required."}
