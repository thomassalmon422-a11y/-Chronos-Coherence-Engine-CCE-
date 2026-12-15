from dataclasses import dataclass
from typing import Protocol

@dataclass
class ModelOutput:
    text: str
    adapter: str
    simulated: bool

class ModelAdapter(Protocol):
    def generate(self, query: str, source_texts: list[str]) -> ModelOutput: ...
    def revise(self, query: str, prior_text: str, issues: list[str], source_texts: list[str]) -> ModelOutput: ...

class DemoModelAdapter:
    name = "demo-simulation"
    def generate(self, query, source_texts):
        if not source_texts: text = "DEMO OUTPUT: No evidence sources were supplied. I cannot substantiate an answer."
        else: text = "DEMO OUTPUT — NOT A PRODUCTION MODEL. Query: " + query + "\nEvidence excerpts supplied by caller: " + " ".join(s[:700] for s in source_texts[:5])
        return ModelOutput(text, self.name, True)
    def revise(self, query, prior_text, issues, source_texts):
        text = "DEMO REVISION — NOT A PRODUCTION MODEL. Query: " + query + "\nIssues: " + ", ".join(issues) + "\nEvidence: " + " ".join(s[:700] for s in source_texts[:5])
        return ModelOutput(text, self.name, True)
