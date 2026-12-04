# Architecture

The application is a five-stage pipeline in which the semantic authority sits
in the middle. The language model is an adapter at both ends; it never touches
the graph, the query, or the decision.

```text
                       ┌──────────────────────────────┐
   customer text ─────▶│ 1. LLM interpreter (DeepSeek)│
                       │    text -> identifiers       │
                       └──────────────┬───────────────┘
                                      │ JSON (untrusted)
                                      ▼
                       ┌──────────────────────────────┐
                       │ 2. ClassIndex validation     │
                       │    known IRIs or clarification│
                       └──────────────┬───────────────┘
                                      │ Requirements
                                      ▼
                       ┌──────────────────────────────┐
                       │ 3. SPARQL builder + guardrail│
                       │    read-only SELECT, LIMIT   │
                       └──────────────┬───────────────┘
                                      │ query text
                                      ▼
     ┌────────────────────────────────────────────────────────┐
     │ RDFLib graph = pizza.owl + extension + catalog         │
     │                + inferred triples (separate graph)     │
     └───────────────┬────────────────────────────────────────┘
                     │ rows
                     ▼
     ┌────────────────────────────────────────────────────────┐
     │ 4. Evaluator: exclusions, requirements, OWA tri-state  │
     │    + HermiT report (asserted vs inferred types)        │
     └───────────────┬────────────────────────────────────────┘
                     │ Evaluation
                     ▼
     ┌────────────────────────────────────────────────────────┐
     │ 5. Grounded explainer (DeepSeek or template)           │
     │    facts only; invented ingredients are rejected       │
     └───────────────┬────────────────────────────────────────┘
                     │ AnalysisTrace
                     ▼
     ┌────────────────────────────────────────────────────────┐
     │ Streamlit UI + 7-section Knowledge Inspector           │
     └────────────────────────────────────────────────────────┘
```

The trace on the right edge is the contract between the pipeline and the UI.
Every section of the Inspector renders an object the pipeline actually used,
so a test can assert what a student sees.

## Components and responsibilities

| Layer | Files | Owns | Must not |
| --- | --- | --- | --- |
| UI | `app.py` | Layout, session state, rendering the trace, the guarded query playground | Decide a match, build identifiers, bypass a guardrail |
| Orchestration | `src/pipeline.py` | The order of stages, early return on clarification | Interpret text or evaluate recipes itself |
| Provider | `src/llm/client.py` | DeepSeek transport, JSON mode, retry, fixtures | Know ontology classes, log or store the key |
| Interpreter | `src/llm/interpreter.py` | Prompt, JSON schema, validation of identifiers | Trust an identifier it did not resolve |
| Mapping | `src/ontology/mapping.py` | Term → class, labels, subclass paths, descendants | Invent classes or synonyms not in the graph |
| Ontology | `src/ontology/loader.py`, `src/ontology/disjointness.py` | Parsing, merging, ancestor/descendant walk, disjointness groups | Rewrite `pizza.owl` |
| Query | `src/sparql/builder.py`, `src/sparql/guardrails.py` | Deterministic SELECT generation, read-only validation, row execution | Accept model-authored SPARQL in the pipeline; the Inspector's user-entered queries still pass the guardrail |
| Teaching queries | `src/sparql/presets.py`, `scripts/sparql_tour.py` | Eight named read-only queries shared by the inspector, the terminal tour, and the tests | Replace the generated query or skip validation |
| Evaluation | `src/recommendation/engine.py`, `src/recommendation/trace.py` | Three states, violation reasons, inspector rows | Claim a match the facts do not support |
| Reasoning | `src/reasoning/hermit.py`, `src/reasoning/report.py`, `scripts/build_inferences.py` | HermiT run (build time), report and inferred triples | Emit a report when the reasoner did not run |
| Explainer | `src/llm/explainer.py` | Prompt over retrieved facts, grounded fallback template, invention check | Add an ingredient or a classification |

## Stage by stage

### 1. Interpretation

`interpret(text, client, index, recipes)` sends the model the actual class list
(categories and toppings with IRIs and labels), the recipe list, and a JSON
schema. DeepSeek is called with `response_format={"type":"json_object"}`; the
client allows one retry on a transport error.

The payload has seven keys:

```json
{
  "exclude_categories": [],
  "require_categories": [],
  "excluded_ingredients": [],
  "required_ingredients": [],
  "unmapped_terms": [],
  "clarification_question": null,
  "target_recipe": null
}
```

The model is told to express "vegetarian" as excluding both `MeatTopping` and
`FishTopping`, because the ontology defines `VegetarianPizza` that way.

### 2. Validation and mapping

`validate_payload` walks every identifier through `ClassIndex.resolve`:

- `pizza:HamTopping`, `app:BasilTopping`, the full IRI, the local name, and
  the label in any case all resolve to the same class;
- plural forms ("olives") resolve through normalization;
- a distinctive fragment ("seafood") resolves only when exactly one class
  matches;
- anything else is added to `unmapped_terms` and becomes a clarification
  question.

Resolution is built from the graph at startup, not from a hand-written synonym
table. If a class is not in the loaded ontology, it cannot resolve. The alias
map prefers topping classes over named pizzas when a word is shared (the
ontology has both `pizza:Mushroom`, a named pizza, and
`pizza:MushroomTopping`), because an ingredient request means the topping.

If `requirements.needs_clarification`, the pipeline stops: no query, no
evaluation, no invented answer.

### 3. Retrieval

`build_query(requirements)` produces one `SELECT DISTINCT` over `app:Recipe`,
projecting the recipe, label, completeness flag, and each topping with its
label and asserted class. Constraints become:

- exclusions: `FILTER NOT EXISTS { ?recipe pizza:hasTopping ?x .
  ?x a/rdfs:subClassOf* <excluded> }`
- requirements: the corresponding `FILTER EXISTS`
- a target recipe: `VALUES ?recipe { <iri> }` and no filters

The query text is reproducible: the same `Requirements` always yield the same
string, and no model output is interpolated. `validate_query` rejects every
non-read-only form and appends `LIMIT` when missing; `run_query` executes
against the in-memory graph only.

Vegetarian is deliberately *not* a `FILTER`. Filtering on
`?recipe a pizza:VegetarianPizza` would drop incomplete recipes, and those are
the open-world lesson. They are retrieved and evaluated.

### 4. Evaluation

`evaluate(requirements, bundle, report, rows)` groups rows into recipes and
applies three kinds of checks:

1. **Hard violations.** A topping whose class is a kind of an excluded
   category or ingredient. The reason names the topping, its class, and the
   hierarchy path (`PeperoniSausageTopping → MeatTopping`).
2. **Requirement satisfaction.** A topping that is a kind of a required
   category or ingredient satisfies it, with the path in the reason.
3. **Open-world uncertainty.** A topping whose class is not provably disjoint
   from an excluded or required class blocks a negative conclusion. A missing
   required category on an incomplete list is uncertainty, not a violation.

The state assembly is:

| Situation | State |
| --- | --- |
| any violation | `REJECTED` |
| any uncertainty | `POSSIBLE MATCH / INSUFFICIENT INFORMATION` |
| incomplete list | `POSSIBLE MATCH / INSUFFICIENT INFORMATION` |
| otherwise | `CONFIRMED MATCH` |

Disjointness is read from the graph's `owl:AllDisjointClasses` and
`owl:disjointWith` axioms. Two ancestor sets prove disjointness only when they
contain **different** members of the same group; an earlier version wrongly
concluded that everything under a disjoint parent was disjoint from everything
else, including itself.

HermiT's `inferred_types` are attached to each result next to the asserted
types. The evaluator does not consume them to decide the state — they are the
reasoner's opinion, shown for comparison and used by the explainer.

### 5. Explanation

`explain` builds a facts block (requirements, recipes, toppings, states,
reasons, reasoner types) and asks the model for 3–6 sentences. The answer is
scanned for topping names that do not appear in any fact row; class references
such as `HamTopping` are stripped first so talking about the hierarchy is not
mistaken for inventing an ingredient. On a violation, the deterministic
template is used and the substitution is disclosed. With no provider, the
template is the whole answer.

`llm_only_answer` is the comparison arm: the same client, the same user text,
a system prompt that says there is no menu and no database. Its answer is
labelled unverified in the UI; it is never corrected or sabotaged.

## Data files and their ownership

| File | Written by | Trust |
| --- | --- | --- |
| `ontology/pizza.owl` | Stanford, downloaded once | byte-verified, immutable |
| `ontology/pizza_extension.owl` | this project, by hand | reviewed, minimal |
| `data/pizza_catalog.ttl` | this project, by hand | reviewed |
| `data/reasoning_report.json` | `scripts/build_inferences.py` | generated; committed |
| `data/inferred_triples.ttl` | `scripts/build_inferences.py` | generated; committed |
| `data/_reasoning_input.nt` | `src/reasoning/hermit.py` | intermediate, gitignored |
| `.env` | the user | gitignored; never committed |

The extension declares only what the original lacks: `app:Recipe`,
`app:BasilTopping`, `app:UnclassifiedTopping`, `app:ingredientsComplete`,
`app:basedOnNamedPizza`. It never states anything about an original subject;
an integrity test enforces that.

## Reasoner strategy

HermiT is a **build-time** step, not a request-time dependency:

1. `scripts/build_inferences.py` merges the three source graphs, serializes
   them as N-Triples, loads them with `owlready2`, and runs HermiT.
2. The report records consistency, unsatisfiable classes, inferred types for
   every recipe individual, and inferred superclasses of topping classes.
3. The inferred triples are written to Turtle with a header naming HermiT and
   the run.

At runtime the app reads the report and the Turtle file. If Java or
`owlready2` is absent, the application still loads, still queries, still
evaluates, and labels the reasoner status as unavailable. What is lost is
class-level reasoning: `VegetarianPizza`, `NonVegetarianPizza`, and
`MeatyPizza` types, plus any superclass entailments. The three states are
computed from asserted facts and application rules and do not depend on those
types.

`--check` is the guard against stale artifacts: it re-runs the reasoner and
compares consistency, unsatisfiable classes, inferred types, and inferred
superclasses with the committed report.

## Runtime and performance

- The graph is parsed once per process and the `PizzaPipeline` is cached with
  `st.cache_resource`.
- Total asserted triples: 2,262 (1,944 original + 24 extension + 294 catalog).
  Inferred: 141.
- A query is a few hundred milliseconds against the in-memory graph; the LLM
  call dominates latency.
- The Streamlit process holds conversation history and the last trace in
  `st.session_state`. Nothing is persisted to disk between runs.

## Failure modes and how they are handled

| Failure | Behaviour |
| --- | --- |
| DeepSeek key missing | Sidebar says so; offline mode replays fixtures |
| DeepSeek network error | Client retries once; interpreter returns an error and a clarification |
| Model returns non-JSON | Parser fails cleanly; a clarification question is produced |
| Model invents an IRI | Identifier is routed to `unmapped_terms`; no requirement is created |
| Explainer invents an ingredient | Answer replaced with the template and the substitution is disclosed |
| `pizza.owl` missing or edited | Startup reports the error / checksum mismatch |
| Java or `owlready2` missing | Reasoner status unavailable; asserted-fact evaluation continues |
| Stale inferred artifacts | `build_inferences.py --check` exits 1 with a diff |
| Unsafe generated query | Guardrail raises before execution |

## Design rules worth preserving

- **The model proposes, the ontology disposes.** Every identifier crosses the
  `ClassIndex`; no model text reaches SPARQL.
- **Keep the three states.** Collapsing them to a boolean erases the lesson.
- **Keep uncertainty visible.** An unclassified topping is not "probably
  fine"; it blocks confirmation and says so.
- **Do not edit the original ontology.** The two unsatisfiable classes are
  intentional teaching material.
- **Do not fabricate inferences.** If the reasoner did not run, say so.
