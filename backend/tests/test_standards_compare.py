def test_standards_compare_differentiates_who_bis_epa(client, researcher_headers):
    resp = client.post(
        "/api/inspect/standards-compare",
        headers=researcher_headers,
        json={"tabular": {"Nitrate": 47.0, "Solids": 750.0, "ph": 7.2}},
    )
    assert resp.status_code == 200, resp.text
    by_code = {s["standard"]: s for s in resp.json()["standards"]}
    assert set(by_code) == {"WHO", "BIS", "EPA"}
    # Nitrate 47: WHO/EPA limit 50 (pass), BIS limit 45 (fail). Solids 750:
    # WHO limit 1000 (pass), BIS acceptable 500 / EPA 500 (fail).
    assert by_code["WHO"]["passed"] is True
    assert by_code["BIS"]["passed"] is False
    assert by_code["EPA"]["passed"] is False
    bis_params = {v["parameter"] for v in by_code["BIS"]["violations"]}
    assert {"Nitrate", "Solids"} <= bis_params
    assert by_code["BIS"]["label"] == "BIS IS 10500:2012"
    assert by_code["EPA"]["label"] == "US EPA"


def test_standards_compare_empty_tabular_all_pass(client, citizen_headers):
    resp = client.post("/api/inspect/standards-compare", headers=citizen_headers, json={"tabular": {}})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["evaluated_parameters"] == []
    assert all(s["passed"] and s["evaluated_count"] == 0 for s in body["standards"])
