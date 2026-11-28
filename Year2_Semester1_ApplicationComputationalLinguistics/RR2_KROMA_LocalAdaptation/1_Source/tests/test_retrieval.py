"""Tests for 2-hop neighborhood sampling and dictionary/ontology knowledge retrieval."""

from importlib import import_module

retrieval_mod = import_module("1_Source.agents.retrieval")


def test_two_hop_neighborhood_sampling():
    edges = [
        ("Root", "ParentA"),
        ("Root", "ParentB"),
        ("ParentA", "Target"),
        ("ParentA", "Sibling"),
        ("Target", "Child1"),
        ("Child1", "Grandchild1"),
    ]
    p_map, c_map = retrieval_mod.build_bidirectional_adjacency(edges)
    nbrs = retrieval_mod.sample_two_hop_neighborhood(p_map, c_map, "Target")
    assert nbrs["parents"] == ["ParentA"]
    assert nbrs["children"] == ["Child1"]
    assert nbrs["grandparents"] == ["Root"]
    assert nbrs["grandchildren"] == ["Grandchild1"]
    assert nbrs["siblings"] == ["Sibling"]


def test_knowledge_retrieval_vs_disabled_mode():
    dictionaries = {
        "bio_src": retrieval_mod.load_extended_dictionary("2_Dataset/dictionaries/bio_src_dict.jsonl")
    }
    p_map, c_map = retrieval_mod.build_bidirectional_adjacency([("S05", "S18")])
    enriched = retrieval_mod.enrich_concept_context(
        code="S18",
        uri="http://example.org/bio_src#Erythrocyte",
        parents_map=p_map,
        children_map=c_map,
        dictionary=dictionaries,
        query_options=["bio_src", "ontology"],
        code_to_label={"S05": "HematopoieticSystem", "S18": "Erythrocyte"},
        enable_knowledge_retrieval=True,
    )
    assert "Red Blood Cell" in enriched.synonyms
    assert len(enriched.definitions) == 1

    disabled = retrieval_mod.enrich_concept_context(
        code="S18",
        uri="http://example.org/bio_src#Erythrocyte",
        parents_map=p_map,
        children_map=c_map,
        dictionary=dictionaries,
        query_options=["bio_src", "ontology"],
        code_to_label={"S05": "HematopoieticSystem", "S18": "Erythrocyte"},
        enable_knowledge_retrieval=False,
    )
    assert disabled.synonyms == []
    assert disabled.definitions == []
    assert disabled.parents == ["HematopoieticSystem"]
