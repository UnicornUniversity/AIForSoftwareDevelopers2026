# Ontology Sources and Provenance

## pizza.owl — the Stanford Pizza Ontology

| | |
| --- | --- |
| File | `ontology/pizza.owl` |
| Canonical URL | <https://protege.stanford.edu/ontologies/pizza/pizza.owl> |
| Version | 2.0 |
| Origin | Co-ODE project, University of Manchester; distributed in the Protégé ontology library |
| Licence | Creative Commons Attribution 3.0 (CC BY 3.0) |
| Size | 163,301 bytes |
| SHA-256 | `f1af596252f2e2a9f2df85bc64a9384dcf88a558084c25add5ffedca163ba45a` |
| Triples | 1,944 |
| Namespace | `http://www.co-ode.org/ontologies/pizza/pizza.owl#` |
| Modifications | **None** |

The file is redistributed byte-for-byte for teaching. Do not edit it, re-save
it from an editor, or "fix" its deliberately unsatisfiable classes (`IceCream`,
`CheeseyVegetableTopping`); those are part of the lesson.

### How to verify

```powershell
.\.venv\Scripts\python.exe scripts\download_ontology.py --check
```

The expected size and digest are constants in `src/config.py` and are asserted
by `tests/test_ontology_integrity.py`.

### How it was obtained

Downloaded from the canonical URL above. If the network is unavailable and you
already have a byte-identical copy of the file, place it in `ontology/` and run
`--check`. The checksum, not the route, is the proof of identity.

## pizza_extension.owl — this project's additions

`ontology/pizza_extension.owl` is **not** part of the Stanford ontology. It is
an application vocabulary (24 triples) layered on top:

- `app:Recipe` — subclass of `pizza:Pizza`;
- `app:BasilTopping` — subclass of `pizza:HerbSpiceTopping` (basil is the one
  catalog ingredient the original does not define);
- `app:UnclassifiedTopping` — subclass of `pizza:PizzaTopping`, used to model
  an ingredient whose dietary status the ontology cannot settle;
- `app:ingredientsComplete` — boolean datatype property recording whether a
  recipe's topping list is the whole recipe;
- `app:basedOnNamedPizza` — annotation property linking a recipe to an
  original named pizza class.

Every entity carries an `rdfs:comment` saying it is an application addition.
No IRI in the `pizza:` namespace is redefined. See
`docs/ONTOLOGY_MAPPING.md` for the full mapping and the justification for each
addition.

## Attribution

The Pizza Ontology was developed by the Co-ODE project at the University of
Manchester and is distributed under CC BY 3.0 through the Protégé ontology
library. If you reuse or redistribute the ontology, keep this attribution and
the licence notice with it.

Suggested citation:

> The Pizza Ontology, version 2.0. Co-ODE project, University of Manchester.
> Available from the Protégé ontology library:
> <https://protege.stanford.edu/ontologies/pizza/pizza.owl>. Licensed CC BY 3.0.

## Related sources

- Protégé, the editor used to inspect the ontology:
  <https://protege.stanford.edu/>
- owlready2 documentation (HermiT integration):
  <https://owlready2.readthedocs.io/>
- W3C OWL 2 Primer: <https://www.w3.org/TR/owl2-primer/>
- W3C SPARQL 1.1 Query Language: <https://www.w3.org/TR/sparql11-query/>
