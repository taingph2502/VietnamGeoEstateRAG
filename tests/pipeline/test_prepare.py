import json

from geoestate.pipeline.prepare import prepare


def test_only_allowed_fields_are_copied(tmp_path):
    bronze = tmp_path / "old" / "data" / "bronze"
    silver = tmp_path / "old" / "data" / "silver"
    silver.mkdir(parents=True)
    for folder in ("ban-can-ho-chung-cu-tp-ho-chi-minh", "ban-nha-dat-tp-ho-chi-minh"):
        (bronze / folder).mkdir(parents=True)
        raw = {"listing_code": "1", "title": "Nhà", "link_location": "key=BI_MAT"}
        (bronze / folder / "data.jsonl").write_text(json.dumps(raw) + "\n", encoding="utf-8")
    (bronze / "osm_poi_nodes.csv").write_text("osm_id\n", encoding="utf-8")
    (silver / "listing_poi_routes.csv").write_text("listing_id\n", encoding="utf-8")

    assert prepare(tmp_path / "old", tmp_path / "raw") == 2
    text = (tmp_path / "raw" / "listings.jsonl").read_text(encoding="utf-8")
    assert "BI_MAT" not in text
    assert json.loads(text.splitlines()[0])["title"] == "Nhà"
    assert (tmp_path / "raw" / "routes.csv").exists()
