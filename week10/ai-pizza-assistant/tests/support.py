"""Shared helpers for the offline test suite."""

from __future__ import annotations

from functools import lru_cache

from src.llm.client import demo_fixture_client
from src.models import Requirements
from src.ontology.loader import load_bundle
from src.ontology.mapping import ClassIndex
from src.pipeline import PizzaPipeline
from src.recommendation.engine import evaluate
from src.sparql.builder import build_query
from src.sparql.guardrails import run_query
from src.vocabulary import PIZZA


@lru_cache(maxsize=1)
def bundle():
    return load_bundle()


@lru_cache(maxsize=1)
def index() -> ClassIndex:
    return ClassIndex(bundle().graph)


@lru_cache(maxsize=1)
def pipeline() -> PizzaPipeline:
    return PizzaPipeline.load(client=demo_fixture_client())


def vegetarian_requirements(**overrides) -> Requirements:
    return Requirements(
        exclude_categories=(str(PIZZA.MeatTopping), str(PIZZA.FishTopping)),
        **overrides,
    )


def evaluate_query(requirements: Requirements):
    rows = run_query(bundle().graph, build_query(requirements))
    return evaluate(requirements, bundle(), pipeline().report, rows), rows
