# SPARQL queries for the Pizza Ontology

Nine read-only SPARQL queries that run against the **unmodified Stanford
Pizza Ontology** (`../ontology/pizza.owl`) in Protégé's SPARQL Query tab. They
need no reasoner, no Python environment, and no network.

These queries deliberately use **only the original ontology**, so they work in
Protégé after opening `pizza.owl` — no catalog and no HermiT output are
required. Queries that use the app's recipes (`app:Recipe`,
`app:ingredientsComplete`) or HermiT's inferred types live in
`../src/sparql/presets.py` and run against the merged graph through
`../scripts/sparql_tour.py` or the app's Knowledge Inspector.

## Files and expected results

| File | Question | Expected |
| --- | --- | --- |
| `01-meat-toppings.rq` | Which topping classes are kinds of `MeatTopping`? | 5 rows: Chicken, Ham, Hot spiced beef, Parma ham, Peperoni sausage |
| `02-meat-pizzas.rq` | Which named pizzas require a meat topping? | 9 rows |
| `03-ask-pepperoni-meat.rq` | Is `PeperoniSausageTopping` a `MeatTopping`? | `true` |
| `04-hot-toppings.rq` | Which toppings are hot? | 5 rows |
| `05-topping-categories.rq` | What are the eight topping categories? | 8 rows |
| `06-disjoint-with-meat.rq` | Which categories are disjoint with `MeatTopping`? | 7 rows |
| `07-asserted-vegetarian-pizzas.rq` | Which named pizzas are asserted `VegetarianPizza`? | 0 rows (open-world lesson) |
| `08-vegetarian-definition.rq` | How is `VegetarianPizza` defined? | 3 rows: `Pizza` + two negated restrictions |
| `09-toppings-with-properties.rq` | List every topping with its label, category, spiciness and origin | 49 rows for 48 classes (`CheeseyVegetableTopping` has two categories) |

The numbers were verified against the committed `pizza.owl` (SHA-256
`f1af5962…3ba45a`, 1,944 triples).

## Run them in Protégé

1. Install **Protégé 5.6.x** (Java 11+; the Windows installer may bundle a
   runtime).
2. **File → Open…** and choose
   `ai-pizza-assistant/ontology/pizza.owl`.
   Do not open a copy you edited, and do not save over this file: Protégé
   re-serializes RDF, which changes the checksum the app verifies. If you want
   to experiment, use **File → Save As…** to a scratch path.
3. Open **Window → Tabs → SPARQL Query**. (If the menu item is missing, the
   SPARQL plugin is not installed in that Protégé build.)

   If the tab shows only the purple **SPARQL query:** header and a blank area,
   you have hit a [known Protégé 5.6.x bug][protege-1110]: the bundled RDF
   library throws `NoSuchMethodError` as soon as an ontology is open. See
   **If the SPARQL tab is blank** below for workarounds.
4. Open one `.rq` file in any text editor, copy its whole contents, paste them
   into the query box, and press **Execute**.
5. Read the result table below the query box. `ASK` queries show a single
   `true`/`false` instead of a table.

The `PREFIX` lines are included in every file, so a copied query is
self-contained. Protégé also predefines the `pizza:` prefix for the active
ontology, but relying on the file's own prefixes makes the query portable to
GraphDB, RDFLib, and Jena.

## If the SPARQL tab is blank

This is a Protégé bug, not a problem with the queries or your setup. The view
renders its header, then `RDFTranslator` fails during
`SparqlQueryView.initializeReasoner` with
`java.lang.NoSuchMethodError: org.semanticweb.owlapi.rdf.model.AbstractTranslator.<init>`.
It is reported in [protege#1110][protege-1110] and [protege#1200][protege-1200]
and is still open.

Workarounds, easiest first:

1. **Use the app's own SPARQL box.** Start the Streamlit app, click any demo,
   open **Knowledge Inspector → 5. SPARQL Query**, paste a query from this
   folder, and press **Run query**. The app queries the merged graph, which
   contains the original ontology, so the nine queries here return the same
   rows. The app's guardrail also refuses writes and adds `LIMIT`.
2. **Patch the RDF library.** Close Protégé, back up
   `<Protege install dir>/plugins/rdf-library-*.jar`, replace it with the fixed
   `rdf-library-3.0.0.jar` from
   [LorenzBuehmann/rdf-library][rdf-lib], and restart. Reports are mixed: some
   users get the tab back, others see a long hang.
3. **Install Snap SPARQL.** It is the usual recommendation for this bug, but it
   **does not support SPARQL 1.1 property paths** (`*`, `/`), so most files in
   this folder will not run there. It is fine for simple `SELECT`/`ASK`
   queries without paths.
4. **Use GraphDB** instead of Protégé. It runs
   the full SPARQL 1.1 syntax and has a visual graph browser.

Updating plugins via **File → Check for plugins…** is worth one attempt, but
the GitHub issue reports that it usually does not fix 5.6.x.

## What the SPARQL tab does and does not see

- It queries the **asserted axioms** of the active ontology. That is why
  `07-asserted-vegetarian-pizzas.rq` returns 0 rows even though many named
  pizzas look vegetarian: nothing asserts the type, and the ontology never
  closes a pizza's topping list.
- It does **not** include HermiT's inferred axioms. For entailments, start
  HermiT and use **Window → Tabs → DL Query**. For example:
  - `Pizza and hasTopping some MeatTopping` → the nine named pizzas.
  - `PizzaTopping and hasSpiciness some Hot` → the five hot toppings.
  - `Pizza and hasTopping some CheeseTopping and not (hasTopping some
    MeatTopping)` → empty, because the open world blocks the negative.
- This is exactly the distinction the app makes with three states instead of a
  boolean: absence of a triple is not a negative fact.

## Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| Empty result where the table above promises rows | The active ontology is not the original `pizza.owl` (an edited copy, or a different tab). Re-open the original. |
| `Unresolved prefixed name: pizza:` | You pasted only the query body. Copy the `PREFIX` lines too. |
| Property-path syntax error (`*`, `/`) | Protégé older than 5.6 has a limited SPARQL engine. Use Protégé 5.6.x or run the file in GraphDB. |
| No **SPARQL Query** tab | **Window → Tabs → SPARQL Query**; if absent, that Protégé build lacks the plugin. |
| The reasoner menu is greyed out | Only matters for DL Query. The SPARQL files here need no reasoner. |

## See also

- `../docs/ONTOLOGY_MAPPING.md` — the class hierarchy and every construct the
  application uses.
- `../docs/TECHNICAL_NOTES.md` — reasoning, disjointness, and the open-world
  assumption as implemented.

[protege-1110]: https://github.com/protegeproject/protege/issues/1110
[protege-1200]: https://github.com/protegeproject/protege/issues/1200
[rdf-lib]: https://github.com/LorenzBuehmann/rdf-library/releases/tag/rdf-library-3.0.0
