"""Version-change pages (services/catalog_changes.py): pure rules, the fixture DB and a real-data smoke."""
import re

import services.catalog_changes as C
import validate_seed

BANNED = re.compile(r"\b(better|worse|improved|improvement|upgrade|downgrade|dropped|new)\b", re.I)


# ---------------------------------------------------------------- builders

def gen(id, slug, start, status="current", kind="generation", ordinal=1, end=None, name=None):
    return {"id": id, "slug": slug, "name": name or slug, "kind": kind, "ordinal": ordinal,
            "start_year": start, "end_year": end, "_status": status}


def var(id, slug, name, drivetrain=None, status="current", order=None, **specs):
    v = {"id": id, "variant_slug": slug, "variant_name": name, "drivetrain": drivetrain, "_status": status,
         "variant_order": order, "seats": None, "battery_kwh": None, "battery_basis": None, "power_hp": None,
         "accel_0_60_s": None, "accel_0_100_s": None, "top_speed_mph": None, "dc_kw": None}
    v.update(specs)
    return v


def off(market="US", my=2024, price=None, launch=None, currency="USD", basis="msrp_excl_destination",
        rng=None, unit="mi", cycle="EPA", connector="NACS", est=False):
    return {"market": market, "model_year": my, "current_price": price, "launch_price": launch,
            "currency": currency if (price or launch) else None, "price_basis": basis if (price or launch) else None,
            "range_value": rng, "range_unit": unit if rng else None, "range_cycle": cycle if rng else None,
            "connector": connector, "is_estimate": est}


def rows_for(go, vo, gn, vn, offers, market="US"):
    return {r["key"]: r for r in C.diff(C.side(go, vo, offers, market), C.side(gn, vn, offers, market), market)}


# ---------------------------------------------------------------- pairs

def test_adjacent_pairs_skip_cancelled_and_order_oldest_first():
    gens = [gen(3, "2024", 2024), gen(1, "2017", 2017, "discontinued"), gen(2, "2021", 2021, "cancelled"),
            gen(4, "2024-refresh", 2024, kind="refresh", ordinal=2)]
    pairs = [(a["slug"], b["slug"]) for a, b in C.adjacent_pairs(gens)]
    assert pairs == [("2017", "2024"), ("2024", "2024-refresh")]
    assert [g["slug"] for g in C.find_pair(gens, "2024", "2017")] == ["2017", "2024"]   # reversed input
    assert C.find_pair(gens, "2017", "2024-refresh") is None                           # not adjacent
    assert C.find_pair(gens, "2017", "2021") is None                                   # cancelled
    assert C.find_pair(gens, "2017", "2017") is None
    assert C.find_pair(gens, "2017", "nope") is None


# ---------------------------------------------------------------- trims

def test_match_trims_model3_aliases():
    older = [var(1, "long-range-rwd", "Long Range RWD", "RWD"), var(2, "long-range-awd", "Long Range AWD", "AWD"),
             var(3, "performance", "Performance AWD", "AWD"), var(4, "standard-range", "Standard Range RWD", "RWD")]
    newer = [var(11, "premium-rwd", "Premium RWD (Long Range RWD)", "RWD"),
             var(12, "premium-awd", "Premium AWD (Long Range AWD)", "AWD"),
             var(13, "performance", "Performance", "AWD"), var(14, "standard-rwd", "Standard RWD", "RWD")]
    matched, only_o, only_n = C.match_trims(older, newer)
    got = {(a["variant_slug"], b["variant_slug"], how) for a, b, how in matched}
    assert got == {("performance", "performance", "slug"), ("long-range-rwd", "premium-rwd", "alias"),
                   ("long-range-awd", "premium-awd", "alias")}
    assert [v["variant_slug"] for v in only_o] == ["standard-range"]
    assert [v["variant_slug"] for v in only_n] == ["standard-rwd"]   # never matched on drivetrain alone


def test_match_trims_rejects_drivetrain_conflict_and_ambiguity():
    matched, _, _ = C.match_trims([var(1, "gt", "GT", "AWD")], [var(2, "gt", "GT", "RWD")])
    assert matched == []
    # name match, case/punctuation-insensitive
    matched, _, _ = C.match_trims([var(1, "a", "Long-Range AWD", "AWD")], [var(2, "b", "long range awd", None)])
    assert [(how) for _, _, how in matched] == ["name"]
    # two candidates for one alias: no match (strict, at most one per variant)
    matched, _, _ = C.match_trims([var(1, "x", "Long Range")],
                                  [var(2, "y", "Premium (Long Range)"), var(3, "z", "Sport (Long Range)")])
    assert matched == []


# ---------------------------------------------------------------- rows

def test_price_groups_never_cross_basis_and_use_newest_year_in_shared_group():
    go, gn = gen(1, "2017", 2017, "discontinued"), gen(2, "2024", 2024)
    vo, vn = [var(1, "a", "A")], [var(2, "b", "B")]
    offers = {1: [off(my=2019, launch=35000)],
              2: [off(my=2026, price=36990), off(my=2027, price=38380, basis="msrp_incl_destination")]}
    r = rows_for(go, vo, gn, vn, offers)["entry_price"]
    assert r["change"]["status"] == "increased" and r["change"]["delta"] == 1990
    assert r["older"]["price_kind"] == "launch" and r["older"]["model_year"] == 2019
    assert r["newer"]["model_year"] == 2026 and r["newer"]["basis"] == "msrp_excl_destination"
    # only different bases -> not comparable, no delta
    offers = {1: [off(my=2025, price=40000, basis="msrp_incl_destination")], 2: [off(my=2026, price=39000)]}
    r = rows_for(go, vo, gn, vn, offers)["entry_price"]
    assert r["change"]["status"] == "not_comparable" and r["change"]["delta"] is None
    assert "different bases" in r["change"]["reason"]
    assert r["older"]["value"] == 40000 and r["newer"]["value"] == 39000


def test_range_cycles_battery_basis_and_missing_sides():
    go, gn = gen(1, "2021", 2021, "discontinued"), gen(2, "2024", 2024)
    vo = [var(1, "a", "A", battery_kwh=77.4, battery_basis="gross", power_hp=300)]
    vn = [var(2, "a", "A", battery_kwh=84.0, battery_basis="usable", power_hp=None, dc_kw=250)]
    offers = {1: [off("EU", None, rng=500, unit="km", cycle="WLTP")], 2: [off("EU", None, rng=520, unit="km", cycle="NEDC")]}
    rows = rows_for(go, vo, gn, vn, offers, "EU")
    assert rows["longest_range"]["change"]["status"] == "not_comparable"
    assert rows["largest_battery"]["change"]["status"] == "not_comparable"
    assert rows["most_power"]["change"]["status"] == "missing_newer"
    assert rows["fastest_dc"]["change"]["status"] == "missing_older"
    assert "Not on file for the 2021" in C.row_text(rows["fastest_dc"], ("2021", "2024"), "EU")
    for r in rows.values():
        if r["change"]["status"] in C.COMPARED:
            assert r["older"] and r["newer"] and r["older"]["value"] is not None and r["newer"]["value"] is not None
    # both bases unknown: values compared, flagged, not counted
    vo[0]["battery_basis"] = vn[0]["battery_basis"] = None
    r = rows_for(go, vo, gn, vn, offers, "EU")["largest_battery"]
    assert r["change"]["basis_unknown"] and not C.is_comparable(r)
    assert C.BATTERY_UNKNOWN in C.row_text(r, ("2021", "2024"), "EU")


def test_pick_market_prefers_us_then_most_comparable():
    go, gn = gen(1, "2021", 2021), gen(2, "2024", 2024)
    vo, vn = [var(1, "a", "A")], [var(2, "a", "A")]
    both_us = {1: [off("US", 2023, rng=300), off("EU", None, rng=500, unit="km", cycle="WLTP")],
               2: [off("US", 2025, rng=310), off("EU", None, rng=520, unit="km", cycle="WLTP")]}
    assert C.pick_market(go, vo, gn, vn, both_us) == "US"
    no_us = {1: [off("CN", None, rng=500, unit="km", cycle="CLTC"), off("EU", None, price=40000, currency="EUR", basis="list_incl_vat")],
             2: [off("CN", None, rng=520, unit="km", cycle="CLTC"), off("EU", None, rng=400, unit="km", cycle="WLTP")]}
    assert C.pick_market(go, vo, gn, vn, no_us) == "CN"
    assert C.pick_market(go, vo, gn, vn, {}) is None


def test_summary_and_faq_are_neutral_and_data_backed():
    go = gen(1, "2017", 2017, "discontinued", end=2023, name="Original")
    gn = gen(2, "2024", 2024, kind="refresh", name="Highland")
    vo = [var(1, "p", "Performance", "AWD", accel_0_60_s=3.1, top_speed_mph=162, dc_kw=250)]
    vn = [var(2, "p", "Performance", "AWD", accel_0_60_s=2.9, top_speed_mph=163, dc_kw=250)]
    offers = {1: [off(my=2023, rng=315)], 2: [off(my=2026, rng=309)]}
    so, sn = C.side(go, vo, offers, "US"), C.side(gn, vn, offers, "US")
    rows = C.diff(so, sn, "US")
    assert C.comparable_facts(rows) == 4
    labels = C.gen_labels(go, gn)
    s = C.summary("Tesla Model 3", go, gn, "refresh", rows, "US", labels)
    assert s[0] == "Tesla Model 3 Highland (2024–present) is a refresh of the Original (2017–2023)."
    assert any("No US price is on file for either version." == x for x in s)
    faq = C.faq("Tesla Model 3", rows, "US", labels, (C.model_years(so), C.model_years(sn)))
    qs = [f["q"] for f in faq]
    assert not any("expensive" in q for q in qs)           # price not comparable: no price question
    assert any("more range" in q for q in qs) and any("charge faster" in q for q in qs)
    text = " ".join(s + [f["a"] for f in faq] + [C.row_text(r, labels, "US") for r in rows])
    assert not BANNED.search(text), BANNED.search(text)
    # upcoming newer generation: tense + estimate tags
    gn["_status"] = "upcoming"
    rows = C.diff(C.side(go, vo, offers, "US"), C.side(gn, vn, offers, "US"), "US")
    s = C.summary("Tesla Model 3", go, gn, "refresh", rows, "US", labels)
    assert "upcoming refresh" in s[0] and "not on sale yet" in s[1]
    assert all(r["newer"]["is_estimate"] for r in rows if r.get("newer"))


# ---------------------------------------------------------------- coverage (extremes on file for some trims only)

def _model_y_like():
    """Original: power only for its base trim, 0-60 for two of three; Juniper: power only for Performance."""
    go = gen(1, "2020", 2020, "discontinued", end=2025, name="Original")
    gn = gen(2, "2026", 2026, kind="refresh", name="Juniper")
    vo = [var(1, "standard-range-rwd", "Standard Range RWD", "RWD", order=1, power_hp=280, accel_0_60_s=5.3),
          var(2, "long-range-awd", "Long Range AWD", "AWD", order=2),
          var(3, "performance", "Performance AWD", "AWD", order=3, accel_0_60_s=3.5)]
    vn = [var(11, "standard-rwd", "Standard RWD", "RWD", order=1, accel_0_60_s=6.8),
          var(12, "premium-awd", "Premium AWD (Long Range AWD)", "AWD", order=2, accel_0_60_s=4.6),
          var(13, "performance", "Performance", "AWD", order=3, power_hp=460, accel_0_60_s=3.3)]
    offers = {1: [off(my=2024, rng=260)], 2: [off(my=2024, rng=310)], 3: [off(my=2024, rng=279)],
              11: [off(my=2026, rng=321)], 12: [off(my=2026, rng=327)], 13: [off(my=2026, rng=306)]}
    return go, vo, gn, vn, offers


def _diff(go, vo, gn, vn, offers, market="US", match=True):
    so, sn = C.side(go, vo, offers, market), C.side(gn, vn, offers, market)
    return so, sn, {r["key"]: r for r in C.diff(so, sn, market, match=match)}


def test_complete_coverage_compares_as_before():
    go, vo, gn, vn, offers = _model_y_like()
    _, _, rows = _diff(go, vo, gn, vn, offers)
    r = rows["longest_range"]                          # every trim has a US EPA range
    assert r["coverage"] == {"older": {"on_file": 3, "of": 3}, "newer": {"on_file": 3, "of": 3}}
    assert r["change"]["status"] == "increased" and r["change"]["delta"] == 17 and "matched_trims" not in r
    assert r["label"] == "Longest range" and r["older"]["variant"]["slug"] == "long-range-awd"
    assert C.is_comparable(r)


def test_partial_without_matched_pair_is_not_compared():
    go, vo, gn, vn, offers = _model_y_like()
    so, sn, rows = _diff(go, vo, gn, vn, offers)
    r = rows["most_power"]                              # base trim vs performance trim
    assert r["coverage"] == {"older": {"on_file": 1, "of": 3}, "newer": {"on_file": 1, "of": 3}}
    ch = r["change"]
    assert ch["status"] == "partial_data" and ch["delta"] is None and ch["unit"] is None
    assert ch["extreme"] == "highest" and not C.is_comparable(r)
    assert r["older"]["value"] == 280 and r["newer"]["value"] == 460          # both values still shown
    labels = ("Original", "Juniper")
    assert C.partial_reason(r, labels) == ("On file for 1 of 3 trims of the Original and 1 of 3 trims of the "
                                           "Juniper, so the highest is not compared.")
    t = C.row_text(r, labels, "US")
    assert t.startswith("Most power: the highest on file is 280 hp (Standard Range RWD) in the Original and "
                        "460 hp (Performance) in the Juniper. On file for 1 of 3"), t
    allrows = list(rows.values())
    s = " ".join(C.summary("Tesla Model Y", go, gn, "refresh", allrows, "US", labels))
    f = " ".join(x["q"] + " " + x["a"] for x in C.faq("Tesla Model Y", allrows, "US", labels,
                                                     (C.model_years(so), C.model_years(sn))))
    assert "hp" not in s and "hp" not in f and "power" not in s
    assert r not in C.top_changes(allrows, 9)
    assert C.comparable_facts(allrows) == 2              # range + 0-60 (matched); power not counted


def test_partial_with_matched_pair_compares_those_trims():
    go, vo, gn, vn, offers = _model_y_like()
    so, sn, rows = _diff(go, vo, gn, vn, offers)
    r = rows["quickest_0_60"]                           # Original 2 of 3; extremes are both Performance
    assert r["coverage"]["older"] == {"on_file": 2, "of": 3} and r["coverage"]["newer"] == {"on_file": 3, "of": 3}
    assert r["change"]["status"] == "decreased" and r["change"]["delta"] == -0.2 and C.is_comparable(r)
    assert r["matched_trims"]["match"] == "slug" and r["matched_trims"]["name"] == "Performance AWD / Performance"
    assert r["label"] == "Quickest 0–60 mph (Performance AWD / Performance)"
    labels = ("Original", "Juniper")
    assert C.row_text(r, labels, "US") == ("Quickest 0–60 mph (Performance AWD / Performance): 3.5 s in the "
                                           "Original vs 3.3 s in the Juniper, 0.2 s quicker.")
    assert C._went(r) == "the 0–60 mph time of the Performance AWD / Performance went from 3.5 s to 3.3 s"
    # same rows on a model-vs-model page (no matched trims): not compared
    _, _, rows = _diff(go, vo, gn, vn, offers, match=False)
    assert rows["quickest_0_60"]["change"]["status"] == "partial_data"
    assert rows["longest_range"]["change"]["status"] == "increased"    # complete coverage still compares
    # a shared name reads once; an alias names both
    assert C.matched_trim_name(vo[1], vn[1]) == "Premium AWD [Long Range AWD]"
    assert C.matched_trim_name(var(5, "p", "Performance"), var(6, "p", "performance")) == "performance"


def test_partial_ties_any_matched_pair_among_the_tied_trims():
    go, gn = gen(1, "2021", 2021, "discontinued"), gen(2, "2024", 2024)
    # older: two trims tie at 250 kW, only the second has a counterpart; a third trim has no figure
    vo = [var(1, "lr", "Long Range", order=1, dc_kw=250), var(2, "perf", "Performance", order=2, dc_kw=250),
          var(3, "sr", "Standard Range", order=3)]
    vn = [var(11, "base", "Base", order=1, dc_kw=170), var(12, "perf", "Performance", order=2, dc_kw=250),
          var(13, "max", "Max", order=3, dc_kw=250)]
    _, _, rows = _diff(go, vo, gn, vn, {})
    r = rows["fastest_dc"]
    assert r["change"]["status"] == "unchanged" and r["coverage"]["older"] == {"on_file": 2, "of": 3}
    assert r["older"]["variant"]["slug"] == "perf" and r["newer"]["variant"]["slug"] == "perf"
    assert r["label"] == "Fastest DC charging peak (Performance)"
    # no tied trim is matched: not compared
    vn[1]["variant_slug"], vn[1]["variant_name"] = "perf-plus", "Performance Plus"
    _, _, rows = _diff(go, vo, gn, vn, {})
    assert rows["fastest_dc"]["change"]["status"] == "partial_data"
    # complete coverage on both sides with a tie: compared as before, first tied trim, no trim in the label
    vo[2]["dc_kw"] = 150
    _, _, rows = _diff(go, vo, gn, vn, {})
    r = rows["fastest_dc"]
    assert r["change"]["status"] == "unchanged" and "matched_trims" not in r and r["older"]["variant"]["slug"] == "lr"


def test_partial_price_counts_trims_offered_in_the_market():
    go, gn = gen(1, "2021", 2021, "discontinued"), gen(2, "2024", 2024)
    vo = [var(1, "a", "A"), var(2, "b", "B"), var(3, "eu", "EU only")]
    vn = [var(11, "c", "C"), var(12, "d", "D")]
    offers = {1: [off(my=2023, price=40000)], 2: [off(my=2023, rng=300)], 3: [off("EU", None, rng=500, unit="km", cycle="WLTP")],
              11: [off(my=2026, price=42000)], 12: [off(my=2026, price=50000)]}
    so, sn, rows = _diff(go, vo, gn, vn, offers)
    r = rows["entry_price"]                             # B has a US offering without a price; EU-only trim not counted
    assert r["coverage"] == {"older": {"on_file": 1, "of": 2}, "newer": {"on_file": 2, "of": 2}}
    assert r["change"]["status"] == "partial_data" and r["change"]["extreme"] == "lowest"
    labels = ("2021", "2024")
    assert "lowest on file is $40,000" in C.row_text(r, labels, "US")
    s = C.summary("X", go, gn, "new_generation", list(rows.values()), "US", labels)
    assert not any("price" in x for x in s)               # never in the summary, no "No US price" either
    assert not any("expensive" in f["q"] for f in C.faq("X", list(rows.values()), "US", labels, ({}, {})))


def _recent_case(newer_status="current"):
    """Newer version: three trims run to MY2026/2027; 'old' was last offered for MY2024 (no price, longest range)."""
    go, gn = gen(1, "2017", 2017, "discontinued", end=2023), gen(2, "2024", 2024, newer_status)
    vo = [var(1, "a", "A"), var(2, "b", "B")]
    vn = [var(11, "std", "Standard", order=1), var(12, "lr", "Long Range", order=2),
          var(13, "perf", "Performance", order=3), var(14, "old", "RWD", order=4)]
    offers = {1: [off(my=2019, price=35000, rng=220)], 2: [off(my=2021, price=45000, rng=322)],
              11: [off(my=2026, price=36990, rng=321), off(my=2027, price=38380, rng=321)],
              12: [off(my=2025, rng=340), off(my=2026, price=42490, rng=363)],
              13: [off(my=2027, price=54990, rng=303)],
              14: [off(my=2024, rng=400)]}
    return go, vo, gn, vn, offers


def test_recent_model_years_scope_for_a_version_on_sale():
    go, vo, gn, vn, offers = _recent_case()
    so, sn, rows = _diff(go, vo, gn, vn, offers)
    assert C.recent_model_years(sn, "US") == {2026, 2027}
    # in scope: trims with an offering in MY2026 or MY2027 (Long Range also has MY2025: still in)
    assert [v["variant_slug"] for v in C.market_trims(sn, "US")] == ["std", "lr", "perf"]
    # out of scope: 'old' (MY2024 only) neither blocks the price row nor gives the longest range
    p, r = rows["entry_price"], rows["longest_range"]
    assert p["coverage"]["newer"] == {"on_file": 3, "of": 3} and p["change"]["status"] == "increased"
    assert r["coverage"]["newer"] == {"on_file": 3, "of": 3} and r["newer"]["value"] == 363
    assert r["newer"]["variant"]["slug"] == "lr" and r["change"]["delta"] == 41
    # spec rows are not market-scoped: unaffected
    assert C._row_trims(sn, "spec", "US") == sn["scope"] and len(sn["scope"]) == 4
    rows_page = list(rows.values())
    assert C.recent_note_applies((so, sn), rows_page)
    assert C.RECENT_NOTE == "Prices and ranges for a version on sale use the trims offered in its two most recent model years."


def test_recent_scope_no_model_years_and_discontinued_unaffected():
    # offerings without a model year (EU/CN style) always count
    go, gn = gen(1, "2020", 2020, "discontinued"), gen(2, "2024", 2024)
    vo, vn = [var(1, "a", "A")], [var(11, "x", "X"), var(12, "y", "Y")]
    offers = {1: [off("EU", None, rng=400, unit="km", cycle="WLTP")],
              11: [off("EU", None, rng=500, unit="km", cycle="WLTP")], 12: [off("EU", None, rng=520, unit="km", cycle="WLTP")]}
    so, sn, rows = _diff(go, vo, gn, vn, offers, "EU")
    assert C.recent_model_years(sn, "EU") == set()
    assert [v["variant_slug"] for v in C.market_trims(sn, "EU")] == ["x", "y"]
    assert rows["longest_range"]["newer"]["value"] == 520 and rows["longest_range"]["coverage"]["newer"]["of"] == 2
    # a discontinued (or upcoming) version keeps every trim it offered in the market
    for status in ("discontinued", "upcoming"):
        go, vo, gn, vn, offers = _recent_case(status)
        so, sn, rows = _diff(go, vo, gn, vn, offers)
        assert [v["variant_slug"] for v in C.market_trims(sn, "US")] == ["std", "lr", "perf", "old"]
        assert rows["longest_range"]["newer"]["value"] == 400 and rows["longest_range"]["newer"]["variant"]["slug"] == "old"
        assert rows["entry_price"]["change"]["status"] == "partial_data"       # 'old' has no price: 3 of 4
    # the older (discontinued) side is never narrowed either
    go, vo, gn, vn, offers = _recent_case()
    so, _, _ = _diff(go, vo, gn, vn, offers)
    assert [v["variant_slug"] for v in C.market_trims(so, "US")] == ["a", "b"]


def test_validator_rejects_changes_like_generation_slugs():
    def doc(slug):
        return {"make": {"slug": "x", "name": "X", "status": "active", "sources": []},
                "models": [{"slug": "x-a", "url_slug": "a", "name": "A", "body_style": "suv", "status": "current",
                            "generations": [{"slug": slug, "name": "G", "kind": "generation", "start_year": 2024,
                                             "status": "current", "variants": []}]}]}
    for slug, bad in (("2024", False), ("2024-vs-2025", True), ("changes", True)):
        rep = validate_seed.Report()
        validate_seed.FileCheck(rep, "x.json").run(doc(slug))
        hit = [e for e in rep.errors if "must not be 'changes'" in e["message"]]
        assert bool(hit) == bad, (slug, rep.errors)


# ---------------------------------------------------------------- API (fixture DB, real DB)

def _sitemap_changes(env):
    body = env.get("/catalog/sitemap.xml").text
    return set(re.findall(r"<loc>https://www\.evlineup\.org(/make/[^<]+/changes/[^<]+)</loc>", body))


def _all_index_items(env):
    return [i for flag in ("true", "false") for i in env.get("/catalog/changes?indexable=" + flag).json()["items"]]


def _complete(cov):
    return cov["on_file"] == cov["of"]


def _check_coverage(row, trim_ok=True):
    """A compared extreme row has full coverage on both sides, or (versions of one model) names its matched trims."""
    st, cov = row["change"]["status"], row.get("coverage")
    if row["kind"] != "number":
        return
    assert cov and set(cov) == {"older", "newer"}, row
    if st in C.COMPARED:
        assert (_complete(cov["older"]) and _complete(cov["newer"])) or (trim_ok and row.get("matched_trims")), row
    if st == "partial_data":
        assert row["change"]["delta"] is None and row["change"]["reason"].startswith("On file for "), row
        assert not (_complete(cov["older"]) and _complete(cov["newer"])) and "matched_trims" not in row, row
        assert row["older"]["value"] is not None and row["newer"]["value"] is not None, row


def _check_page(env, path, market=None):
    url = "/catalog/changes/" + path[len("/make/"):].replace("/changes/", "/").replace("-vs-", "/")
    r = env.get(url + ("?market=" + market if market else ""))
    assert r.status_code == 200, path
    d = r.json()
    assert d["path"] == path
    names = [d["model"]["name"], d["make"]["name"], d["older"]["name"], d["newer"]["name"]] + \
        [t[s]["name"] for t in d["trims"]["matched"] for s in ("older", "newer")] + \
        [v["name"] for v in d["trims"]["only_older"] + d["trims"]["only_newer"]] + \
        [row[s]["variant"]["name"] for row in d["rows"] for s in ("older", "newer")
         if row.get(s) and row[s].get("variant")]

    def clean(t):   # names come from the data and may contain any word
        for nm in sorted({n for n in names if n}, key=len, reverse=True):
            t = t.replace(nm, "").replace(nm.replace("(", "[").replace(")", "]"), "")
        return t
    for row in d["rows"] + [x for t in d["trims"]["matched"] for x in t["rows"]]:
        st, o, n = row["change"]["status"], row["older"], row["newer"]
        if st in ("increased", "decreased", "unchanged"):
            assert o and n and o["value"] is not None and n["value"] is not None, (path, row)
            if row["kind"] == "number":   # same comparability group on both sides
                assert (o["unit"], o["cycle"], o["market"], o["basis"]) == (n["unit"], n["cycle"], n["market"], n["basis"]), row
        if st == "not_comparable":
            assert row["change"]["delta"] is None and row["change"]["reason"]
        assert not BANNED.search(clean(row["text"])), row["text"]
    for row in d["rows"]:
        _check_coverage(row)
    for s in d["summary"] + [f["q"] + " " + f["a"] for f in d["faq"]]:
        assert not BANNED.search(clean(s)), s
    if not d["indexable"]:
        assert d["quality"]["default_market_comparable_facts"] < C.MIN_COMPARABLE_FACTS
    return d


def test_fixture_changes_endpoint(fixture_db):
    env = fixture_db["env"]
    tree = env.get("/catalog/models/tesla/model-3").json()
    assert [c["path"] for c in tree["changes"]] == ["/make/tesla/model-3/changes/2017-vs-2024"]
    d = _check_page(env, "/make/tesla/model-3/changes/2017-vs-2024")
    rev = env.get("/catalog/changes/tesla/model-3/2024/2017")
    assert rev.status_code == 200 and rev.json()["path"] == d["path"]
    assert d["relation"] == "refresh" and d["older"]["slug"] == "2017" and d["newer"]["slug"] == "2024"
    assert env.get("/catalog/changes/tesla/model-3/2017/2017").status_code == 404
    assert env.get("/catalog/changes/tesla/model-3/2017/1999").status_code == 404
    assert env.get("/catalog/changes/tesla/nope/2017/2024").status_code == 404
    assert env.get("/catalog/changes/tesla/model-3/2017/2024?market=JP").status_code == 400
    sm = _sitemap_changes(env)
    assert (d["path"] in sm) == d["indexable"]


def test_real_changes_every_pair_and_sitemap(real_db):
    env = real_db["env"]
    sm = _sitemap_changes(env)
    indexable, total = set(), 0
    for card in env.get("/catalog/models").json()["models"]:
        tree = env.get("/catalog/models/%s/%s" % (card["make"]["slug"], card["url_slug"])).json()
        for ch in tree["changes"]:
            total += 1
            d = _check_page(env, ch["path"])
            assert d["indexable"] == ch["indexable"]
            for mk in d["markets"]:          # every market, not just the default one
                if mk != d["market"]:
                    _check_page(env, ch["path"], mk)
            if ch["indexable"]:
                indexable.add(ch["path"])
        gens = [g for g in tree["generations"] if g["status"] != "cancelled"]
        if len(gens) >= 3:   # newest vs oldest is never a page
            k = tree["model"]["key"]
            assert env.get("/catalog/changes/%s/%s/%s" % (k, gens[-1]["slug"], gens[0]["slug"])).status_code == 404
    print("pairs:", total, "indexable:", len(indexable))
    assert sm == indexable
    for item in _all_index_items(env):                # top rows are compared rows only
        assert all(t["status"] in C.COMPARED for t in item["top_rows"]), item["path"]


def test_real_model_y_partial_power_and_matched_0_60(real_db):
    r = real_db["env"].get("/catalog/changes/tesla/model-y/2020/2026")
    if r.status_code == 404:   # tesla.json not loaded in this checkout
        return
    d = r.json()
    rows = {x["key"]: x for x in d["rows"]}
    power = rows["most_power"]
    assert power["change"]["status"] == "partial_data" and power["change"]["delta"] is None
    assert not (_complete(power["coverage"]["older"]) and _complete(power["coverage"]["newer"]))
    acc = rows["quickest_0_60"]
    assert acc["change"]["status"] in C.COMPARED and acc["matched_trims"]
    assert acc["older"]["variant"]["slug"] == acc["newer"]["variant"]["slug"] == "performance"
    assert "Performance" in acc["label"] and acc["text"].startswith(acc["label"])
    text = " ".join(d["summary"] + [f["a"] for f in d["faq"]])
    assert "power output" not in text and " hp" not in text, text
    item = next(i for i in _all_index_items(real_db["env"]) if i["path"] == d["path"])
    assert "most_power" not in [t["key"] for t in item["top_rows"]]
    assert " hp" not in " ".join(item["summary"])


def test_real_model3_alias_matching(real_db):
    r = real_db["env"].get("/catalog/changes/tesla/model-3/2024/2017")
    if r.status_code == 404:   # tesla.json not loaded in this checkout
        return
    d = r.json()
    assert d["path"] == "/make/tesla/model-3/changes/2017-vs-2024"
    pairs = {(m["older"]["slug"], m["newer"]["slug"]): m["match"] for m in d["trims"]["matched"]}
    assert pairs.get(("long-range-awd", "premium-awd")) == "alias"
    assert pairs.get(("long-range-rwd", "premium-rwd")) == "alias"
    price = next(x for x in d["rows"] if x["key"] == "entry_price")
    assert price["older"]["basis"] == price["newer"]["basis"] == "msrp_excl_destination"
