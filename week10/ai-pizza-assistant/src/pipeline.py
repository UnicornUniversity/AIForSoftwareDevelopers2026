"""The end-to-end request: interpret, map, query, evaluate, explain.

Each step has one owner and the trace records what every one of them did:

    user text -> LLM (interpretation only)
              -> ClassIndex validation (ontology mapping)
              -> SPARQL over the RDF graph (retrieval and decidable filters)
              -> evaluate() (three states under the open-world assumption)
              -> LLM (explanation grounded in those facts)

The pipeline never lets the model reach the graph or the state decision.
"""

from __future__ import annotations

from rdflib.namespace import RDF
from rdflib.term import URIRef

from src.llm.client import LLMClient
from src.llm.explainer import explain, llm_only_answer
from src.llm.interpreter import interpret
from src.models import AnalysisTrace, Evaluation, ReasonerReport, Requirements
from src.ontology.loader import OntologyBundle, label_of, load_bundle
from src.ontology.mapping import ClassIndex
from src.reasoning.report import load_report
from src.recommendation.engine import evaluate
from src.recommendation.trace import build_trace
from src.sparql.builder import build_query
from src.sparql.guardrails import run_query
from src.vocabulary import APP


class PizzaPipeline:
    def __init__(
        self,
        bundle: OntologyBundle,
        report: ReasonerReport,
        index: ClassIndex,
        client: LLMClient | None,
    ):
        self.bundle = bundle
        self.report = report
        self.index = index
        self.client = client

    @classmethod
    def load(cls, client: LLMClient | None = None) -> "PizzaPipeline":
        bundle = load_bundle()
        return cls(
            bundle=bundle,
            report=load_report(),
            index=ClassIndex(bundle.graph),
            client=client,
        )

    def recipes(self) -> list[tuple[str, str]]:
        found = []
        for subject in self.bundle.catalog.subjects(RDF.type, APP.Recipe):
            if isinstance(subject, URIRef):
                found.append((str(subject), label_of(self.bundle.catalog, str(subject))))
        return sorted(found, key=lambda item: item[1])

    def ask(self, text: str, compare: bool = False) -> AnalysisTrace:
        interpretation = interpret(text, self.client, self.index, self.recipes())
        requirements = interpretation.requirements

        if requirements.needs_clarification:
            evaluation = Evaluation(results=[], reasoner=self.report)
            return build_trace(
                user_input=text,
                requirements=requirements,
                interpretation_raw=interpretation.raw,
                evaluation=evaluation,
                sparql="",
                rows=[],
                explanation=requirements.clarification_question or "",
                index=self.index,
                graph=self.bundle.graph,
                clarification=requirements.clarification_question,
                comparison=self._comparison(text) if compare else None,
            )

        sparql = build_query(requirements)
        rows = run_query(self.bundle.graph, sparql)
        evaluation = evaluate(requirements, self.bundle, self.report, rows)
        explanation = explain(
            evaluation, requirements, self.client, self.index, key=text
        )
        comparison = self._comparison(text) if compare else None

        return build_trace(
            user_input=text,
            requirements=requirements,
            interpretation_raw=interpretation.raw,
            evaluation=evaluation,
            sparql=sparql,
            rows=rows,
            explanation=explanation,
            index=self.index,
            graph=self.bundle.graph,
            comparison=comparison,
        )

    def _comparison(self, text: str) -> dict[str, str]:
        return {"llm_only": llm_only_answer(text, self.client, text)}
