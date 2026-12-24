"""Validates an RDF Turtle dataset against petroonto_schema.ttl and shapes_shacl.ttl."""

import argparse
import sys
from pathlib import Path

import owlrl
import pyshacl
import rdflib


def validate_graph(
    data_path: Path,
    schema_path: Path,
    shacl_path: Path,
    materialize: bool = True,
) -> tuple[bool, str]:
    """Loads data + schema, optionally runs OWLRL materialization, and validates with SHACL."""
    data_graph = rdflib.Graph()
    data_graph.parse(str(data_path), format="turtle")

    schema_graph = rdflib.Graph()
    schema_graph.parse(str(schema_path), format="turtle")

    if materialize:
        combined = rdflib.Graph()
        for triple in data_graph:
            combined.add(triple)
        for triple in schema_graph:
            combined.add(triple)
        owlrl.DeductiveClosure(owlrl.OWLRL_Semantics).expand(combined)
        clean = rdflib.Graph()
        for s, p, o in combined:
            if not isinstance(s, rdflib.Literal):
                clean.add((s, p, o))
        data_graph = clean

    shacl_graph = rdflib.Graph()
    shacl_graph.parse(str(shacl_path), format="turtle")

    conforms, _, results_text = pyshacl.validate(
        data_graph=data_graph,
        shacl_graph=shacl_graph,
        ont_graph=schema_graph,
        inference="none" if materialize else "rdfs",
        abort_on_first=False,
    )
    return conforms, results_text


def main() -> int:
    site_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description="Validate RDF graph using SHACL.")
    parser.add_argument(
        "--data",
        type=Path,
        default=site_root / "ontology" / "petroonto_data.ttl",
        help="Path to RDF data Turtle file",
    )
    parser.add_argument(
        "--schema",
        type=Path,
        default=site_root / "ontology" / "petroonto_schema.ttl",
        help="Path to OWL schema Turtle file",
    )
    parser.add_argument(
        "--shacl",
        type=Path,
        default=site_root / "ontology" / "shapes_shacl.ttl",
        help="Path to SHACL shapes Turtle file",
    )
    args = parser.parse_args()

    conforms, report = validate_graph(args.data, args.schema, args.shacl)
    print(f"Conforms: {conforms}")
    print(report.strip())
    return 0 if conforms else 1


if __name__ == "__main__":
    sys.exit(main())
