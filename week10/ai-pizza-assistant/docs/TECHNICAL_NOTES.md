# Technical Notes

How RDF, OWL, SPARQL, reasoning, and the open-world assumption are actually
implemented here — including the parts that surprised the author. This is the
document to read if you are adapting the project rather than simply running it.

## 1. RDF: four graphs, one merged view

`src/ontology/loader.py` parses four sources:

| Graph | Source | Format | Triples |
| --- | --- | --- | --- |
| `bundle.pizza` | `ontology/pizza.owl` | RDF/XML | 1,944 |
| `bundle.extension` | `ontology/pizza_extension.owl` | RDF/XML | 24 |
| `bundle.catalog` | `data/pizza_catalog.ttl` | Turtle | 294 |
| `bundle.inferred` | `data/inferred_triples.ttl` | Turtle | 141 |

`bundle.graph` is the union, used for every query and for class lookups. The
separate graphs are kept so the application can answer "was this asserted or
inferred?" without guessing from a triple's shape.

Parsing is explicit: `python` never uses format sniffing for the two ontology
files. `parse_pizza_ontology` passes `format="xml"`; the catalog passes
`format="turtle"`. An integrity test asserts the byte size, SHA-256, and
triple count of the original file, so an accidental re-serialization is caught
immediately.

`class_iris()` collects every class IRI from `rdf:type owl:Class`, the subject
and object positions of `rdfs:subClassOf`, and the subject of
`owl:equivalentClass`. That is deliberately broader than the ontology's
declared classes: it includes classes used only in an axiom.

## 2. OWL: what the code relies on

### Property characteristics

`pizza:hasTopping` is inverse functional in the source. The catalog therefore
creates one topping individual per recipe. This is enforced by
`test_toppings_belong_to_exactly_one_recipe`; it is also the reason a
"convenient" shared ingredient list is not an option here.

`pizza:hasBase` is functional and inverse functional, and `Pizza` is declared
to have some base. The catalog does not assert bases, so this axiom contributes
no individual-level inference; it is mentioned because students will see it in
Protégé.

### Disjointness

`src/ontology/disjointness.py` reads two encodings:

- `owl:AllDisjointClasses` with an `owl:members` list (the source uses this for
  the topping categories and the named pizzas);
- pairwise `owl:disjointWith`.

It expands each group to the full set of descendants of every member. Two
classes are *provably disjoint* when their ancestor sets contain two
**different** members of the same group:

```python
for group in self.groups:
    left_hits = left_ancestors & group
    right_hits = right_ancestors & group
    if any(a != b for a in left_hits for b in right_hits):
        return True
```

The `a != b` condition is not cosmetic. The first version compared only the
intersection with the group and concluded that any two descendants of a
disjoint parent were disjoint from each other — including a class from itself.
That misclassified Za'atar Garden as confirmed on Demo 1.

### Restrictions and closure

Complete recipes assert `owl:cardinality N` on `pizza:hasTopping` as an extra
`rdf:type` (a blank-node restriction). With the full topping set asserted and
an exact count, the list is closed, and HermiT can prove the negatives that
`VegetarianPizza` requires.

Incomplete recipes have no such restriction. This is the *only* structural
difference between a complete and an incomplete recipe in the graph, and it is
what makes the inference differ.

The catalog also uses `owl:AllDifferent` over each recipe's topping
individuals. OWL does not assume distinct IRIs denote distinct individuals;
without `AllDifferent`, a reasoner could satisfy a three-topping cardinality by
making tomato and mozzarella the same individual. The axiom closes that gap.

### Definitions

`VegetarianPizza` and `NonVegetarianPizza` come from the source as
`owl:equivalentClass` definitions. The application never asserts them. Any
`VegetarianPizza` type a student sees is computed.

## 3. Reasoning with HermiT

### Build time, not request time

`src/reasoning/hermit.py` is a script-level module. `scripts/build_inferences.py`
runs it and writes two artifacts. The app loads only the artifacts. This keeps
Streamlit startup fast and makes the demo work on a machine without
Java.

### The run

1. Merge the pizza, extension, and catalog graphs.
2. Serialize as N-Triples into `data/_reasoning_input.nt` (gitignored).
3. Load with `owlready2.World().get_ontology(...)`.
4. Run `owlready2.sync_reasoner(world, infer_property_values=True, debug=0)`.
5. If the ontology is inconsistent, `OwlReadyInconsistentOntologyError` is
   caught and recorded as `consistent=false`; the script stops with exit 3
   rather than writing a misleading report.
6. Collect inferred types and unsatisfiable classes, attach a timestamp, and
   return a `ReasonerReport`.

`sync_reasoner` is the owlready2 wrapper around HermiT. `infer_property_values`
is on so inverse and symmetric property facts are materialized; the app does
not depend on them, but Protégé users expect them.

### Two owlready2 details that cost time

**Named individuals only.** `Ontology.individuals()` returns only individuals
typed `owl:NamedIndividual`. The catalog's recipes are not, so the code finds
the `app:Recipe` class and uses `recipe_class.instances()`.

**Incomplete `is_a` for defined classes.** `Individual.is_a` after reasoning
does not consistently include types derived through `owl:equivalentClass`.
`Class.instances()`, by contrast, does include inferred membership. The code
therefore iterates every class and asks which of the known recipe individuals
it contains:

```python
for cls in onto.classes():
    for individual in cls.instances():
        if individual.iri in inferred_by_recipe:
            inferred_by_recipe[individual.iri].add(cls.iri)
```

Trivial superclasses of `app:Recipe` (everything entailed by
`app:Recipe ⊑ pizza:Pizza`) are subtracted, so the report contains only new
knowledge.

### What "unsatisfiable" means here

The report lists `IceCream` and `CheeseyVegetableTopping`. Both are
unsatisfiable in the original ontology by construction — they are teaching
examples for inconsistency detection. `world.inconsistent_classes()` is used
for unsatisfiable named classes; `owl:Nothing` itself is filtered out. The app
displays the list in the sidebar and in Inspector section 4. It does not treat
them as an error condition, and it does not edit them.

### The artifacts

`data/reasoning_report.json` stores `available`, `reasoner`, `consistent`,
`unsatisfiable_classes`, `inferred_types` (recipe IRI → class IRIs),
`inferred_superclasses` (class IRI → superclass IRIs), `error`, `source`, and
`generated_at`.

`data/inferred_triples.ttl` materializes the same information as triples plus a
header naming HermiT and the run. The application loads it as `bundle.inferred`
so the two graphs can differ visibly.

### Fallback

If `owlready2` or Java is absent, `run_hermit` returns
`available=False` without raising. At runtime the app still loads and the
evaluator still computes the three states from asserted facts and application
rules. What is lost:

- `VegetarianPizza`, `NonVegetarianPizza`, `MeatyPizza`, `CheesyPizza`,
  `InterestingPizza` classifications;
- class-level superclass entailments;
- the "inferred types" line on each card.

The UI labels the reasoner status and the explainer template says the states
come from application rules. Nothing is simulated.

## 4. SPARQL

### The builder

`build_query(Requirements)` is pure: same requirements in, same string out.
It emits:

- the five prefixes;
- a comment block naming the excluded/required classes and the target recipe;
- `SELECT DISTINCT ?recipe ?label ?complete ?topping ?toppingLabel ?toppingClass`;
- a `WHERE` block with `OPTIONAL` for toppings so a recipe with no toppings
  still appears;
- one `FILTER NOT EXISTS` per exclusion and one `FILTER EXISTS` per
  requirement, each using `?x a/rdfs:subClassOf* <IRI>`;
- `ORDER BY ?label ?topping` and `LIMIT 200` (from `MAX_ROWS`).

`VALUES ?recipe { <iri> }` restricts a targeted query; filters are skipped in
that mode because the user asked about one recipe and wants the reason *even
when it is rejected*.

### Why vegetarian is not a SPARQL filter

Filtering on the inferred type would be shorter:

```sparql
?recipe a pizza:VegetarianPizza .
```

But an incomplete recipe has no such type, so it would be dropped silently —
and it is exactly the recipe Demo 4 is about. The decision "possible, not
confirmed" is a three-state judgement, so it belongs in the evaluator. The
generated query carries a comment explaining this.

### Guardrails

`src/sparql/guardrails.py`:

- `_first_keyword` skips comments and `PREFIX`/`BASE` lines, then lowercases
  the first real keyword.
- Allowed: `SELECT`, `ASK`, `CONSTRUCT`, `DESCRIBE`.
- Forbidden by keyword: `INSERT`, `DELETE`, `LOAD`, `CLEAR`, `DROP`, `CREATE`,
  `ADD`, `MOVE`, `COPY`, `WITH`.
- Forbidden by substring: `SERVICE` (federation to an external endpoint) and
  `USING` (dataset clauses that name external graphs).
- An empty query is rejected.
- A `LIMIT` is appended if absent (case-insensitive check).
- `run_query` executes against the in-memory `Graph` only; no remote endpoint
  is ever configured.
- Results are shaped for one caller: SELECT → one dict per row, ASK →
  `{"ask": bool}`, CONSTRUCT/DESCRIBE → subject/predicate/object dicts.

An early bug is worth recording: the first keyword scan did not skip comment
lines, so every generated query (all of which start with a comment) was
rejected. The guardrail tests cover both an empty query and the generated
query shape.

### The teaching presets and the Inspector playground

`src/sparql/presets.py` holds eight named read-only queries: the catalog at a
glance, the meat hierarchy, recipes containing meat, inferred vegetarians, the
Pepperoni chain, an `ASK`, a `COUNT`, and the incomplete recipes. Each
`Preset` carries a stable `key`, a title, the question it answers, and the
expected result, so a wrong answer is visible rather than plausible.

The Inspector's section 5 loads the generated query into an editable text
area. Choosing a preset copies that preset's text into the editor; pressing
**Run query** calls the same `run_query` guardrail as the application. Writes,
remote `SERVICE` calls, and malformed SPARQL are refused in the UI, not just
in the CLI. `scripts/sparql_tour.py` runs the same presets offline, and
`tests/test_presets.py` pins their results to the catalog and the committed
HermiT output. Three callers, one source of query text.

## 5. The open-world evaluator

`src/recommendation/engine.py` receives the `Requirements` and the query rows,
groups the rows by recipe, and evaluates each one.

### Inputs

- The recipe's topping IRIs and asserted classes.
- `app:ingredientsComplete`.
- The requested excluded/required categories and ingredients.
- The `Disjointness` index and the `ReasonerReport` types.

### Checks, in order

1. **Excluded category or ingredient.** If a topping class is that class or a
   descendant, the recipe is rejected. The reason includes the path, e.g.
   `HamTopping → MeatTopping`. Applied only to the requested names plus the
   vegetarian composite (`MeatTopping`, `FishTopping`).
2. **Required category or ingredient.** If a topping satisfies it, record the
   satisfaction path. If not:
   - complete list → the requirement is provably unmet, so reject;
   - incomplete list → possible, not rejected.
3. **Uncertainty.** For every topping class, ask whether it is provably
   disjoint from each excluded or required class that is not already satisfied
   by that topping. If not, the ontology cannot rule it out. That produces a
   reason such as "Za'atar blend is typed Unclassified topping, and the
   ontology does not state that it is not a MeatTopping; absence cannot be
   proven."
4. **State assembly.** Violations → `REJECTED`; otherwise uncertainty →
   `POSSIBLE`; otherwise incomplete → `POSSIBLE`; otherwise `CONFIRMED`.

The evaluator never consumes the reasoner's inferred types to decide the
state. That keeps the app runnable without Java and keeps the demonstration
honest: the two paths agree on the catalog, and the UI shows both.

### Why uncertainty is per-topping and not per-recipe

"Could this recipe contain meat?" is a question about the ingredients the
catalog lists, under the assumption that the list might be incomplete. But a
*listed* topping with an unclassified type is a different problem: the list is
complete, yet the ontology cannot classify what is on it. Both block
confirmation, and they produce different reasons — which is why reasons name
the topping and the class they could not exclude.

### The three-state constants

`CONFIRMED`, `POSSIBLE`, `REJECTED` live in `src/models.py`. `POSSIBLE`'s
rendered text is "POSSIBLE MATCH / INSUFFICIENT INFORMATION" so the state
cannot be mistaken for a soft yes.

## 6. The LLM contract

### Client

`DeepSeekClient` wraps the `openai` SDK with `base_url`, model, timeout, and
one retry. It sends `response_format={"type": "json_object"}` for interpreter
requests. The key is read once from the environment (or `.env` via
`python-dotenv`) and never logged, never included in an error message, never
written to a trace.

`FixtureClient` reads `tests/fixtures/llm/demos.json`, keyed by stage and then
by the exact user prompt. A missing fixture raises `LLMError` rather than
returning an empty object; the pipeline then shows a clarification. This is
intentional: a silent blank fixture would make a broken demo look plausible.

### Interpreter

`schema` requires the seven keys. `validate_payload` resolves every identifier
through `ClassIndex`; unresolved originals are preserved in `unmapped_terms`,
and if there are any, a clarification question is generated (unless the model
already supplied one). A non-JSON response is caught and turned into a
clarification with the parse error recorded in the trace.

The prompt lists only classes that exist and instructs the model not to invent
identifiers. That is a mitigation, not a security boundary; the validation
step is the boundary.

### Explainer

The facts block contains recipe labels, states, toppings, completeness,
reasoner types, and reasons. The answer is checked for topping words that are
not in that block:

- class references ending in "Topping" are stripped before the scan;
- ingredient wording is derived from labels (`AnchoviesTopping` →
  "anchovies", `MixedSeafoodTopping` → "mixed seafood");
- topping ancestors (e.g. "cheese") and the requested identifiers are allowed,
  because "contains a cheese topping" is grounded when cheese was required;
- a hit replaces the answer with the deterministic template plus a disclosure.

The check is a guard against fluent invention, not a proof of correctness. It
can miss a novel phrasing or flag a legitimate synonym the ontology does not
know. That is the right trade for a teaching app: fail closed to the template.

## 7. Configuration and secrets

`src/config.py` holds paths, checksums, model settings, and limits. Every
value can be overridden by an environment variable; there are no secrets in
the module. `.env` is gitignored and `.env.example` has placeholders only.

The comparison mode uses the same client and model. It is not a second
provider, and there is no local-model path by design.

## 8. Platform quirks

These are Windows- and owlready2-specific but recorded because they are easy
to reintroduce:

- **CRLF breaks format sniffing.** owlready2 decides a file's format partly by
  inspecting characters around the first newline. Writing N-Triples with
  Windows `\r\n` made it parse the file as RDF/XML. The writer uses
  `newline="\n"`.
- **`Path.as_uri()` is unsafe here.** `file:///C:/...` was turned into
  `/C:/...` by owlready2. The code passes `str(path)`.
- **Console encoding.** The reason strings contain `→`. On a cp1252 console,
  printing them crashes; run scripts with `PYTHONIOENCODING=utf-8` or set the
  terminal to UTF-8.
- **Streamlit width API.** `use_container_width` is deprecated in recent
  Streamlit; the app uses `width="stretch"` and pins `streamlit>=1.49`.

## 9. Testing strategy

The suite is 77 stdlib `unittest` tests, all offline:

| File | Guards |
| --- | --- |
| `test_ontology_integrity.py` | checksum, bytes, triple count, required classes, extension discipline, catalog flags, one-owner toppings |
| `test_mapping.py` | prefixed/local/label/plural resolution, extension classes, invented-IRI rejection, hierarchy paths, payload validation |
| `test_reasoning.py` | report shape, consistency, the two unsatisfiable classes, vegetarian and non-vegetarian classifications, staleness guard |
| `test_sparql.py` | generated query shape, hierarchy filters, combined exclusions, write/SERVICE rejection, LIMIT |
| `test_presets.py` | every teaching preset is documented, read-only, returns rows, and matches the catalog and HermiT facts |
| `test_recommendation_owa.py` | incomplete never confirmed, complete vegetarian confirmed, meat rejected with path, unclassified blocks, unmet requirement rejects, incomplete compatible is possible |
| `test_llm_contract.py` | fixture schema, missing-key error, invented identifiers, clarification, explainer invention check, grounded fixture answer |
| `test_pipeline.py` | all six demos end to end, inspector rows populated, clarification path, comparison arm |

`tests/support.py` caches the bundle, index, and pipeline per process; parsing
the ontology once keeps the suite at a few seconds. HermiT is not run by the
tests — they read the committed report. `scripts/build_inferences.py --check`
is the separate, explicit staleness check.

Static fixtures make the LLM contract testable without network access. They
are keyed by the exact demo sentences, so editing a demo prompt requires
updating the fixture or the fixture lookup fails loudly.

## 10. Known limitations

- **No explanation from the reasoner.** HermiT reports *that* a recipe is
  `NonVegetarianPizza`, not a derivation. The application reconstructs the
  explanation from the topping's class path, which is the didactic point but
  is not a proof object.
- **Disjointness-only negatives.** The evaluator proves a negative only when
  the disjointness axioms settle it. It does not attempt full OWL entailment
  checking (for example, via `owlready2` at request time); a subtle
  inconsistency elsewhere in the ontology would not be consulted per query.
- **The catalog is hand-built.** Twelve recipes, no source of truth beyond the
  TTL. Completeness is an assertion by the author, not a derived fact.
- **The LLM contract is prompt-based.** DeepSeek is asked for JSON and usually
  complies; failures degrade to clarification, not retry-with-correction.
- **Fixtures are wording, not semantics.** In offline mode the explanation is
  recorded. The states, query, and mapping are computed live.
- **No persistence.** Conversations live in the Streamlit session only.
- **English-centric.** The ontology's labels are effectively local names plus
  Portuguese translations; the app uses English wording.

## 11. Verification

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -t .
.\.venv\Scripts\python.exe scripts\download_ontology.py --check
.\.venv\Scripts\python.exe scripts\build_inferences.py --check
.\.venv\Scripts\python.exe scripts\sparql_tour.py --all
.\.venv\Scripts\streamlit.exe run app.py
```

The first must be green; the second must print `checksum: OK`; the third must
print `Up to date` and list the two unsatisfiable classes. Then open the app
and run Demo 4: a confirmed House Pizza would mean the open-world logic has
been broken.
