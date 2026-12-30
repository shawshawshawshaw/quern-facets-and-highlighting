from quern import Bucket, Facet, Index, Keyword, Schema, Term, Text, Values, render


def test_facets_and_highlights() -> None:
    value = "The kettle boils fast. A quiet kettle, too."
    index = Index(Schema({"body": Text(), "brand": Keyword()}))
    index.add("1", {"body": value, "brand": "Orlo"})
    searcher = index.searcher()
    query = Term("body", "kettle")
    facet = searcher.facets(query, {"brands": Values("brand")})["brands"]
    assert facet == Facet(total=1, buckets=(Bucket(label="Orlo", count=1),), others=0, missing=0)
    [fragment] = searcher.highlight(query, "1", "body", size=20, count=1)
    assert render(value, fragment) == "The <em>kettle</em> boils"
