# Ontology Mapping

This document records exactly how the assistant's language maps onto the
**original** Stanford Pizza Ontology, and exactly which additions are not
original. The distinction matters: the central claim is that the real
ontology does the semantic work, so anything invented must be visible and
minimal.

## The original ontology

| Property | Value |
| --- | --- |
| File | `ontology/pizza.owl` |
| Source | <https://protege.stanford.edu/ontologies/pizza/pizza.owl> |
| Version | 2.0 (Protégé ontology library) |
| Licence | CC BY 3.0 |
| Bytes | 163,301 |
| SHA-256 | `f1af596252f2e2a9f2df85bc64a9384dcf88a558084c25add5ffedca163ba45a` |
| Triples | 1,944 |
| Named classes | 99 |
| Object properties | 8 |
| Namespace | `http://www.co-ode.org/ontologies/pizza/pizza.owl#` |
| Modified by this project | **No** |

The file is parsed as-is. Nothing in the application writes to it, and the
integrity test fails if its size, checksum, or triple count changes.

## Properties the application uses

| Property | Characteristics in the original | Used for |
| --- | --- | --- |
| `pizza:hasTopping` | `owl:ObjectProperty`, **inverse functional** | recipe → topping; the basis of every constraint |
| `pizza:hasIngredient` | super-property of `hasTopping` | not used directly; present for completeness |
| `pizza:hasBase` | functional **and** inverse functional | not set in the catalog, but part of `Pizza`'s restriction |
| `pizza:isToppingOf` | inverse of `hasTopping` | available in the graph; the app queries the forward direction |
| `pizza:hasSpiciness` | object property to `Spiciness` individuals | not used by the recommendation logic |

`hasTopping` being inverse functional is the property that shapes the whole
catalog design. Two pizzas with the same topping individual are inferred to be
the same pizza. A shared `app:mozzarella` across twelve recipes would make the
ontology inconsistent; see "Per-recipe individuals" below.

## Classes used from the original

### Hierarchy roots

```text
owl:Thing
├── Pizza
│   ├── NamedPizza
│   │   ├── Margherita, Capricciosa, AmericanHot, Giardiniera, …
│   │   └── Mushroom  (a named pizza, not a topping)
│   ├── VegetarianPizza        defined: Pizza AND NOT(meat) AND NOT(fish)
│   ├── NonVegetarianPizza     defined: Pizza AND NOT VegetarianPizza
│   ├── MeatyPizza             has some MeatTopping
│   └── …
└── PizzaTopping
    ├── CheeseTopping
    ├── FishTopping            label: "SeafoodTopping"
    ├── FruitTopping
    ├── HerbSpiceTopping
    ├── MeatTopping
    │   ├── ChickenTopping
    │   ├── HamTopping
    │   ├── HotSpicedBeefTopping
    │   ├── ParmaHamTopping
    │   └── PeperoniSausageTopping
    ├── NutTopping
    ├── SauceTopping
    ├── VegetableTopping
    │   ├── MushroomTopping
    │   ├── OliveTopping
    │   ├── OnionTopping
    │   ├── TomatoTopping
    │   └── …
    └── …
```

The eight top-level topping categories offered to the model are `MeatTopping`,
`FishTopping`, `CheeseTopping`, `VegetableTopping`, `HerbSpiceTopping`,
`FruitTopping`, `NutTopping`, and `SauceTopping`. They are pairwise disjoint
in the source, which is what makes negative proofs possible.

Two spelling details are worth pointing at in class:

- The ontology spells the topping **`PeperoniSausageTopping`** (one "p"). The
  catalog uses that class for pepperoni; it does not add a `PepperoniTopping`.
- `FishTopping` carries the English label **"SeafoodTopping"**. The UI shows
  the label, so students see "SeafoodTopping" for the class whose IRI is
  `FishTopping`.

## Natural-language concept mapping

The interpretation stage produces identifiers; this table is the mapping you
will see in Inspector section 3.

| Customer wording | Resolves to | Kind | Path shown in the Inspector |
| --- | --- | --- | --- |
| "meat" | `pizza:MeatTopping` | selected category | `MeatTopping → PizzaTopping` |
| "ham" | `pizza:HamTopping` | ingredient | `HamTopping → MeatTopping → PizzaTopping` |
| "pepperoni" | `pizza:PeperoniSausageTopping` | ingredient | `PeperoniSausageTopping → MeatTopping → PizzaTopping` |
| "cheese" | `pizza:CheeseTopping` | selected category | `CheeseTopping → PizzaTopping` |
| "mozzarella" | `pizza:MozzarellaTopping` | ingredient | `MozzarellaTopping → CheeseTopping → PizzaTopping` |
| "fish" / "seafood" | `pizza:FishTopping` | selected category | `FishTopping → PizzaTopping` |
| "anchovies" | `pizza:AnchoviesTopping` | ingredient | `AnchoviesTopping → FishTopping → PizzaTopping` |
| "olives" | `pizza:OliveTopping` | ingredient | `OliveTopping → VegetableTopping → PizzaTopping` |
| "mushrooms" | `pizza:MushroomTopping` | ingredient | `MushroomTopping → VegetableTopping → PizzaTopping` |
| "basil" | `app:BasilTopping` | ingredient | `BasilTopping → HerbSpiceTopping → PizzaTopping` **(extension)** |
| "vegetarian" | `MeatTopping` + `FishTopping` excluded | composite rule | see below |
| "House Pizza" | `app:recipe_house` | target recipe | a catalog individual, not an ontology class |
| "Za'atar blend" | `app:UnclassifiedTopping` | unclassified topping | `UnclassifiedTopping → PizzaTopping` **(extension)** |

"Vegetarian" is not a class lookup. The original ontology defines
`VegetarianPizza` as a pizza with no meat and no fish topping, so the
interpreter is instructed to emit both exclusions. (A `VALUES`/`FILTER` on
`?recipe a pizza:VegetarianPizza` would also work for complete recipes but
would drop incomplete ones — see "Why vegetarian is not a SPARQL filter" in
`TECHNICAL_NOTES.md`.)

Resolution is **not** a hand-written synonym dictionary. `ClassIndex` builds
its alias map from the loaded graph: local names, labels, and normalized forms,
with singular/plural handling and a unique-fragment fallback. If a term is not
in the graph, it does not resolve.

## The extension: everything that is not original

`ontology/pizza_extension.owl` is 24 triples. It adds vocabulary only, and
every entity carries an `rdfs:comment` saying it is an application addition.

| Entity | Type | Statement | Why it exists |
| --- | --- | --- | --- |
| `app:Recipe` | OWL class | `rdfs:subClassOf pizza:Pizza` | Distinguishes catalog recipes from the ontology's abstract named pizzas while still being pizzas |
| `app:BasilTopping` | OWL class | `rdfs:subClassOf pizza:HerbSpiceTopping` | Basil is used by the catalog but absent from the original. Placed under the real herb/spice category so vegetarian inference still works |
| `app:UnclassifiedTopping` | OWL class | `rdfs:subClassOf pizza:PizzaTopping` | A topping the ontology cannot classify; drives the "complete but not confirmable" case |
| `app:ingredientsComplete` | datatype property | domain `app:Recipe`, range `xsd:boolean` | OWL has no way to say "this list is the whole recipe"; the flag is how the application represents closure |
| `app:basedOnNamedPizza` | annotation property | links a recipe to an original named pizza class | Documentation only; carries no logical meaning |

No IRI in the `http://www.co-ode.org/ontologies/pizza/pizza.owl#` namespace is
redefined, and the extension makes no statement whose subject is an original
IRI. `tests/test_ontology_integrity.py` enforces both rules.

## The catalog

`data/pizza_catalog.ttl` holds twelve recipes in the `app:` namespace. Ten are
complete; two are deliberately incomplete for Demo 4. One is complete but
contains an unclassified topping for the Za'atar case.

| Recipe | Complete | Toppings (class) |
| --- | --- | --- |
| Margherita | yes | Tomato, Mozzarella, Basil |
| Funghi | yes | Tomato, Mozzarella, Mushroom |
| Olive & Onion | yes | Tomato, Mozzarella, Olive, Onion |
| Pepperoni | yes | Tomato, Mozzarella, Pepperoni (`PeperoniSausageTopping`) |
| Prosciutto | yes | Tomato, Mozzarella, Ham (`HamTopping`) |
| Quattro Formaggi | yes | Mozzarella, Parmesan, Gorgonzola |
| Frutti di Mare | yes | Tomato, Mozzarella, Mixed Seafood (`MixedSeafoodTopping`) |
| Vegetarian Special | yes | Tomato, Mozzarella, Mushroom, Olive, Onion |
| Giardiniera | yes | Tomato, Mozzarella, Artichoke, Garlic, Rocket |
| Za'atar Garden | yes | Tomato, Mozzarella, Za'atar blend (`UnclassifiedTopping`) |
| House Pizza | **no** | Tomato, Mozzarella |
| Chef's Special | **no** | Tomato, Mozzarella, Mushroom, Olive |

Each recipe also carries `rdfs:label`, `app:basedOnNamedPizza` where an
original named pizza exists, and `app:ingredientsComplete`.

### Per-recipe individuals

Every topping is its own individual: `app:margherita_mozzarella`,
`app:funghi_mozzarella`, and so on. This is not stylistic. Because
`pizza:hasTopping` is inverse functional, sharing `app:mozzarella` between the
Margherita and the Funghi would entail `Margherita = Funghi` and make the
whole ontology inconsistent. An integration test asserts each topping
individual belongs to exactly one recipe.

### Closure axioms

Complete recipes additionally assert a cardinality restriction on their
`rdf:type`:

```turtle
app:recipe_margherita a app:Recipe,
    [ a owl:Restriction ;
      owl:onProperty pizza:hasTopping ;
      owl:cardinality "3"^^xsd:nonNegativeInteger ] .
```

With three named toppings and an exact cardinality of three, no further
topping can exist. That is the missing piece HermiT needs to derive
`VegetarianPizza`. Incomplete recipes omit the restriction, which is why
HermiT does not classify them.

The application's *correctness* does not depend on these axioms: the evaluator
uses `app:ingredientsComplete` and the asserted topping set. The axioms exist
so the reasoner can classify the individuals and the UI can show asserted
versus inferred knowledge side by side.

## What the mapping deliberately does not do

- **No synonym classes.** Pepperoni is `PeperoniSausageTopping`; there is no
  invented `PepperoniTopping`.
- **No class invented by the model.** An unresolved term becomes a
  clarification request, never a new IRI.
- **No repair of the original.** `IceCream` and `CheeseyVegetableTopping` are
  unsatisfiable in the source *by design*. The report lists them; the app does
  not edit them.
- **No silent closed-world assumption.** "Not listed" is never treated as
  "absent" when the list is incomplete.

## Verifying the mapping

```powershell
# checksum, triple count, required classes, extension discipline, catalog flags
.\.venv\Scripts\python.exe -m unittest tests.test_ontology_integrity

# resolution and hierarchy paths
.\.venv\Scripts\python.exe -m unittest tests.test_mapping

# re-run HermiT and compare with the committed report
.\.venv\Scripts\python.exe scripts\build_inferences.py --check
```

Or open the app and expand **3. Ontology Mapping** in the Knowledge Inspector;
it shows the term, the resolved IRI, the prefixed name, the label, the kind,
the subclass path, and the descendants — the same `Resolution` objects the
tests use.
