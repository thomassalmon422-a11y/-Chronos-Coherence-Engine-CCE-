import uuid
from .models import DemoModelAdapter
from .validation import validate, policy_decision
class CCEOrchestrator:
    def __init__(self, ledger, min_score, max_revisions):
        self.ledger, self.min_score, self.max_revisions = ledger, min_score, max_revisions
        self.model = DemoModelAdapter()
    def run(self, data):
        request_id = str(uuid.uuid4())
        sources = [s.model_dump(mode="json") if hasattr(s,"model_dump") else s for s in data["sources"]]
        texts = [s["content"] for s in sources]
        output = self.model.generate(data["query"], texts)
        validation = validate(data["query"], output.text, sources)
        requested_revisions = data.get("revision_attempts")
        revisions, limit = 0, min(self.max_revisions if requested_revisions is None else requested_revisions, self.max_revisions)
        while not validation["passed"] and revisions<limit and sources:
            revisions += 1
            output = self.model.revise(data["query"],output.text,validation["issues"],texts)
            validation = validate(data["query"],output.text,sources)
        if validation["score"] < self.min_score: validation["passed"] = False
        policy = policy_decision(data.get("requested_action","none"))
        status = "blocked" if not validation["passed"] else ("awaiting_human_approval" if policy["requires_human_approval"] else "approved_read_only")
        result = {"request_id":request_id,"status":status,"output":output.text if status!="blocked" else None,
                  "candidate_output":output.text,"validation":validation,"revision_attempts_used":revisions,
                  "model":{"adapter":output.adapter,"simulated":output.simulated},"policy":policy,"sources_received":len(sources)}
        self.ledger.append(request_id,"analysis_completed",result)
        return result
