"""Price watch (services/catalog_prices.py), model-card seats and the what-changed index
(GET /catalog/changes): rules on a synthetic catalog, then the fixture DB and real-data smokes."""
import services.catalog_changes as C
import services.catalog_prices as P
from catalog_fakes import _check_text, _sitemap, build, model, off, trim

INCL = "msrp_incl_destination"


def _cat():
    return build([
        # -10%: 2025 -> 2026, same basis
        model("a-cut", "a", trims=[trim("Base", [off(my=2025, price=50000), off(my=2026, price=45000)])]),
        # Tesla-like: the newest pair changes basis -> skipped; the older same-basis pair is used
        model("b-basis", "b", trims=[trim("Base", [off(my=2026, price=40000), off(my=2027, price=41390, basis=INCL)])]),
        model("c-older", "c", trims=[trim("Base", [off(my=2025, price=42000), off(my=2026, price=40000),
                                                   off(my=2027, price=41390, basis=INCL)])]),
        # estimate, launch price, no model year, other currency: never a pair
        model("d-est", "d", trims=[trim("Base", [off(my=2026, price=50000), off(my=2027, price=30000, est=True)])]),
        model("e-launch", "e", trims=[trim("Base", [off(my=2026, launch=60000), off(my=2027, price=50000)])]),
        model("f-cur", "f", trims=[trim("Base", [off(my=2026, price=50000), off(my=2027, price=40000, currency="CAD")])]),
        model("g-noyear", "g", trims=[trim("Base", [off(my=None, price=50000), off(my=2027, price=40000)])]),
        # one item per model: the largest percentage, ties by amount
        model("h-two", "h", trims=[trim("Small", [off(my=2026, price=40000), off(my=2027, price=38000)]),
                                   trim("Mid", [off(my=2026, price=50000), off(my=2027, price=45000)]),
                                   trim("Top", [off(my=2026, price=60000), off(my=2027, price=54000)])]),
        # the most recent pair went up: a rise, not a cut
        model("i-back", "i", trims=[trim("Base", [off(my=2024, price=50000), off(my=2025, price=40000),
                                                  off(my=2026, price=42000)])]),
        # discontinued trim of a car on sale: reported, labelled
        model("j-gone", "j", trims=[trim("Old", [off(my=2024, price=70000), off(my=2025, price=56000)],
                                         status="discontinued"),
                                    trim("Now", [off(my=2026, price=50000)])]),
        # car not on sale in the US
        model("k-off", "k", status="discontinued", trims=[trim("Base", [off(my=2024, price=50000),
                                                                         off(my=2025, price=10000)])]),
        model("l-uk", "l", markets=("UK",), trims=[trim("Base", [off("UK", 2025, price=50000, basis="list_incl_vat"),
                                                                  off("UK", 2026, price=10000, basis="list_incl_vat")])]),
    ])


def test_price_changes_rules():
    cat = _cat()
    r = P.response(cat, "US", "down")
    got = [(i["model"]["slug"], i["variant"]["name"], i["change"]["percent"]) for i in r["items"]]
    assert got == [("j-gone", "Old", -20.0), ("h-two", "Top", -10.0), ("a-cut", "Base", -10.0),
                   ("c-older", "Base", -4.8)]                                    # tie on % -> larger amount first
    assert [i["rank"] for i in r["items"]] == [1, 2, 3, 4] and r["count"] == 4
    assert r["skipped_basis_change"] == 1 and r["skipped_currency_change"] == 1   # b-basis, f-cur
    for i in r["items"]:
        _check_text(i["text"], [i["label"]])
        assert i["newer"]["model_year"] > i["older"]["model_year"]
    j, c = r["items"][0], r["items"][3]
    assert j["still_sold"] is False and j["variant"]["status"] == "discontinued" and "no longer sold" in j["text"]
    assert (c["older"], c["newer"], c["basis"]) == ({"model_year": 2025, "price": 42000},
                                                    {"model_year": 2026, "price": 40000}, "msrp_excl_destination")
    top = r["items"][1]
    assert top["change"] == {"amount": -6000, "percent": -10.0}                   # Top beats Mid (-$5,000) and Small
    assert top["text"] == ("H Two Top: $60,000 (2026 model year) to $54,000 (2027 model year), $6,000 lower (10%); "
                           "US MSRP excluding destination.")
    up = P.response(cat, "US", "up")
    assert [(i["model"]["slug"], i["change"]["percent"]) for i in up["items"]] == [("i-back", 5.0)]
    assert P.response(cat, "US", "down", 2)["count"] == 4 and len(P.response(cat, "US", "down", 2)["items"]) == 2
    uk = P.response(cat, "UK", "down")
    assert [i["model"]["slug"] for i in uk["items"]] == ["l-uk"] and uk["items"][0]["currency"] == "GBP"


def test_car_label():
    assert P.car_label("Lexus", "RZ", "RZ 300e FWD") == "Lexus RZ 300e FWD"
    assert P.car_label("Rolls-Royce", "Spectre", "Spectre") == "Rolls-Royce Spectre"
    assert P.car_label("Mercedes-Benz", "EQE SUV", "Mercedes-AMG EQE 53 4MATIC+ SUV") == "Mercedes-AMG EQE 53 4MATIC+ SUV"
    assert P.car_label("Mercedes-Benz", "EQS Sedan", "EQS 450+") == "Mercedes-Benz EQS 450+"
    assert P.car_label("Dodge", "Charger Daytona", "Daytona Scat Pack (2-door)") == "Dodge Charger Daytona Scat Pack (2-door)"
    assert P.car_label("Ford", "Mustang Mach-E", "GT") == "Ford Mustang Mach-E GT"
    assert P.car_label("Polestar", "Polestar 2", "Long Range") == "Polestar 2 Long Range"


def test_model_card_seats():
    cat = build([model("a-seven", "a", trims=[trim("A", seats=7), trim("B", seats=5), trim("C"),
                                              trim("D", seats=8, status="cancelled"), trim("E", seats=5)]),
                 model("b-none", "b", trims=[trim("A")])])
    cards = {m["slug"]: cat.model_card(m, "US") for m in cat.models.values()}
    assert cards["a-seven"]["seats"] == [5, 7] and cards["b-none"]["seats"] == []


# ---------------------------------------------------------------- API

def test_fixture_routes_do_not_shadow(fixture_db):
    env = fixture_db["env"]
    idx = env.get("/catalog/changes")
    assert idx.status_code == 200 and "s-maxage=300" in idx.headers["cache-control"]
    page = env.get("/catalog/changes/tesla/model-3/2017/2024")
    assert page.status_code == 200 and page.json()["path"] == "/make/tesla/model-3/changes/2017-vs-2024"
    assert env.get("/catalog/changes/tesla/model-3").status_code == 404
    assert env.get("/catalog/changes?market=XX").status_code == 400
    assert env.get("/catalog/price-changes?direction=sideways").status_code == 400
    assert env.get("/catalog/price-changes?market=ZZ").status_code == 400
    pc = env.get("/catalog/price-changes")
    assert pc.status_code == 200 and pc.json()["market"] == "US" and pc.json()["direction"] == "down"
    every = {i["path"] for i in idx.json()["items"]} | \
        {i["path"] for i in env.get("/catalog/changes?indexable=false").json()["items"]}
    assert page.json()["path"] in every
    cards = env.get("/catalog/models?market=US").json()["models"]
    assert all(isinstance(c["seats"], list) for c in cards)


def test_real_price_changes(real_db):
    env = real_db["env"]
    cards = {c["slug"]: c for c in env.get("/catalog/models?market=US").json()["models"]}
    tree_cache = {}
    for direction in ("down", "up"):
        d = env.get("/catalog/price-changes?market=US&direction=%s&limit=100" % direction).json()
        assert d["count"] == len(d["items"])
        slugs = [i["model"]["slug"] for i in d["items"]]
        assert len(slugs) == len(set(slugs))                                     # one item per model
        pcts = [abs(i["change"]["percent"]) for i in d["items"]]
        assert pcts == sorted(pcts, reverse=True)
        for i in d["items"]:
            assert (i["change"]["amount"] < 0) == (direction == "down") and i["change"]["amount"] != 0
            assert cards[i["model"]["slug"]]["market_status"] == "current"
            _check_text(i["text"], [i["label"]])
            k = i["model"]["key"]
            if k not in tree_cache:
                tree_cache[k] = env.get("/catalog/models/" + k).json()
            v = next(v for g in tree_cache[k]["generations"] for v in g["variants"] if v["id"] == i["variant"]["id"])
            offs = {o["model_year"]: o for o in v["offerings"] if o["market"] == "US"}
            a, b = offs[i["older"]["model_year"]], offs[i["newer"]["model_year"]]
            assert (a["price"], b["price"]) == (i["older"]["price"], i["newer"]["price"])
            assert a["price_basis"] == b["price_basis"] == i["basis"] and a["currency"] == b["currency"]
            assert not a["is_estimate"] and not b["is_estimate"]
            between = [o for y, o in offs.items() if a["model_year"] < y < b["model_year"]]
            assert all(o["price"] is None or o["is_estimate"] for o in between)  # consecutive priced years


def test_real_changes_index(real_db):
    env = real_db["env"]
    d = env.get("/catalog/changes").json()
    paths = [i["path"] for i in d["items"]]
    assert all(i["indexable"] for i in d["items"]) and len(paths) == len(set(paths))
    assert set(paths) == {p for p in _sitemap(env, "make") if "/changes/" in p}
    keys = [(-(i["newer"]["start_year"] or 0), -i["comparable_facts"]) for i in d["items"]]
    assert keys == sorted(keys)
    us = env.get("/catalog/changes?market=US&limit=6").json()
    assert len(us["items"]) <= 6 and all(i["market"] == "US" for i in us["items"])
    for i in d["items"]:
        assert i["comparable_facts"] >= C.MIN_COMPARABLE_FACTS and len(i["top_rows"]) <= 3
        for r in i["top_rows"]:
            assert r["status"] in C.COMPARED and r["older"]["value"] is not None and r["newer"]["value"] is not None
        assert i["summary"] and i["summary"][0].startswith(i["display_name"])
