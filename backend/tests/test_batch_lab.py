import io


def test_batch_csv_researcher(client, researcher_headers):
    csv_text = (
        "site,ph,Turbidity,Solids,Hardness,Chloramines,Nitrate,Arsenic,Iron\n"
        "Safe tap,7.2,0.8,350,150,1.5,10,0.002,0.05\n"
        "Arsenic borewell,5.9,4,1200,400,0,20,0.06,1.2\n"
        "Partial lake,7.0,8,640,, ,44,0.008,0.3\n"
    )
    resp = client.post(
        "/api/inspect/batch",
        headers=researcher_headers,
        files={"file": ("sites.csv", io.BytesIO(csv_text.encode()), "text/csv")},
        data={"standard": "BIS"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["summary"]["sites_analyzed"] == 3
    assert body["summary"]["hard_rule_overrides"] >= 1
    assert body["summary"]["non_compliant_sites"] >= 1
    assert 0 <= body["summary"]["mean_completeness_pct"] <= 100
    sites = {s["site"]: s for s in body["sites"]}
    assert sites["Safe tap"]["status"] == "Compliant"
    assert sites["Arsenic borewell"]["status"] == "Non-Compliant"
    assert sites["Arsenic borewell"]["hard_override"] is True
    for site in body["sites"]:
        assert 0 <= site["potability_pct"] <= 100
        assert 0 <= site["wri_score"] <= 100
        assert site["completeness_pct"] < 100 or site["site"] == "Safe tap"


def test_batch_csv_citizen_forbidden(client, citizen_headers):
    csv_text = "site,ph,Turbidity\nTap,7.2,1.5\n"
    resp = client.post(
        "/api/inspect/batch",
        headers=citizen_headers,
        files={"file": ("sites.csv", io.BytesIO(csv_text.encode()), "text/csv")},
        data={"standard": "WHO"},
    )
    assert resp.status_code == 403
