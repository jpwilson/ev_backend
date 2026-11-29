"""Price watch: list-price changes between consecutive model years of the same trim (GET /catalog/price-changes).

Pure functions over the cached Catalog (services/catalog_service.py). Rule (FEATURES_BRIEF_3.md, section 4):
  - Models on sale in the market; non-cancelled versions; trims of any status (a discontinued trim is reported
    with its status so the page can say "no longer sold").
  - Only the trim's offerings in that market with a model year and a current price that is not a manufacturer
    estimate. Launch prices are never used.
  - Consecutive priced model years of the same trim are compared only when the currency AND the price basis are
    the same; a pair whose basis changed (Tesla: MY2026 excluding destination, MY2027 including) is skipped.
    Nothing is converted.
  - The most recent such pair per trim; then one item per model (largest percentage change in the asked
    direction; ties by amount, then trim order); ranked by percentage.
"""
from typing import List, Optional

import services.catalog_lists as L
from services.catalog_changes import MARKET_IN, MARKET_SHORT, PRICE_BASIS_TEXT, PRICE_NOTE, _fmt_num, _money, display_name
from services.catalog_service import _num, _variant_order

DIRECTIONS = ("down", "up")
DEFAULT_LIMIT = 25
BASIS_NOTE = ("Each price is compared only with the same trim's price for its previous priced model year, in the "
              "same currency and on the same price basis. Trims whose price basis changed between those model "
              "years (for example from excluding to including the destination charge) are left out.")
GAP_NOTE = "Model years with no published price are skipped, so some pairs are more than one model year apart."


def _norm(s: Optional[str]) -> str:
    return " ".join("".join(ch if ch.isalnum() else " " for ch in (s or "").lower()).split())


def car_label(make_name: Optional[str], model_name: str, trim_name: Optional[str]) -> str:
    """'Lexus RZ 300e FWD' (trim 'RZ 300e FWD' of model 'RZ'), 'Rolls-Royce Spectre' (trim = model),
    'Mercedes-AMG EQE 53 4MATIC+' (trim names its own brand), else 'Ford Mustang Mach-E GT'."""
    full = display_name(make_name, model_name)
    if not trim_name:
        return full
    tn, mn = _norm(trim_name), _norm(model_name)
    if tn == mn or tn == _norm(full):
        return full
    if tn.split()[:1] == mn.split()[:1]:       # trim starts with the model's first word
        return display_name(make_name, trim_name)
    if tn.split()[:1] == _norm(make_name).split()[:1]:
        return trim_name
    # model 'Charger Daytona' + trim 'Daytona Scat Pack (2-door)' -> 'Dodge Charger Daytona Scat Pack (2-door)'
    raw = trim_name.split()
    mw = mn.split()
    for k in range(min(len(mw), len(raw) - 1), 0, -1):
        if [_norm(w) for w in raw[:k]] == mw[-k:]:
            return "%s %s" % (full, " ".join(raw[k:]))
    return "%s %s" % (full, trim_name)


def _priced(cat, v, market):
    """The trim's usable offerings in the market, oldest model year first."""
    offs = [o for o in cat.offerings.get(v["id"], [])
            if o["market"] == market and o["model_year"] is not None and o["current_price"] is not None
            and not o["is_estimate"]]
    return sorted(offs, key=lambda o: o["model_year"])


def trim_pair(cat, v, market):
    """(older, newer, None) for the most recent comparable consecutive pair, or (None, None, reason)
    with reason 'basis' / 'currency' when the latest pairs all changed basis or currency, None when fewer
    than two priced model years exist."""
    offs = _priced(cat, v, market)
    skipped = None
    for a, b in reversed(list(zip(offs, offs[1:]))):
        if a["currency"] != b["currency"]:
            skipped = skipped or "currency"
            continue
        if a["price_basis"] != b["price_basis"]:
            skipped = skipped or "basis"
            continue
        return a, b, None
    return None, None, skipped


def _change(a, b):
    old, new = _num(a["current_price"]), _num(b["current_price"])
    amount = round(float(new) - float(old), 2)
    amount = int(amount) if amount.is_integer() else amount
    percent = round((float(new) - float(old)) / float(old) * 100, 1) if old else None
    return {"amount": amount, "percent": percent}


def _candidates(cat, market):
    """Every trim's most recent comparable pair for models on sale in the market, plus skip counts."""
    out, skipped = [], {"basis": 0, "currency": 0}
    for m in cat.models.values():
        if not L.on_sale(cat, m, market):
            continue
        for gen in cat.gens_by_model[m["id"]]:
            if gen["_status"] == "cancelled":
                continue
            for v in cat.variants_by_gen[gen["id"]]:
                a, b, why = trim_pair(cat, v, market)
                if why:
                    skipped[why] += 1
                if a is None:
                    continue
                ch = _change(a, b)
                if ch["percent"] is None:
                    continue
                out.append({"model": m, "gen": gen, "variant": v, "older": a, "newer": b, "change": ch})
    return out, skipped


def compute(cat, market: str) -> dict:
    """Both directions for one market, memoised on the cached catalog."""
    memo = getattr(cat, "derived", None)
    key = ("price_changes", market)
    if memo is not None and key in memo:
        return memo[key]
    cands, skipped = _candidates(cat, market)
    res = {"skipped": skipped}
    for direction in DIRECTIONS:
        sign = -1 if direction == "down" else 1
        best = {}
        for c in cands:
            if c["change"]["amount"] * sign <= 0:
                continue
            k = c["model"]["id"]
            rank = (c["change"]["percent"] * sign, c["change"]["amount"] * sign)
            cur = best.get(k)
            if cur is None or rank > cur[0] or (rank == cur[0] and _trim_order(c) < _trim_order(cur[1])):
                best[k] = (rank, c)
        items = sorted(best.values(), key=lambda t: (-t[0][0], -t[0][1], _name(cat, t[1]["model"]).lower()))
        res[direction] = [c for _, c in items]
    if memo is not None:
        memo[key] = res
    return res


def _trim_order(c):
    """Default version first, then newer versions, then seed order."""
    gen = c["gen"]
    return (0 if gen["id"] == c["model"]["_default_gen_id"] else 1, -(gen.get("start_year") or 0)) + \
        _variant_order(c["variant"])


def _name(cat, m) -> str:
    return display_name(cat.makes[m["make_id"]]["catalog_name"], m["name"])


def basis_text(basis, market) -> str:
    """'US MSRP excluding destination'."""
    return "%s %s" % (MARKET_SHORT.get(market, market), PRICE_BASIS_TEXT.get(basis, basis))


def item_text(label, a, b, ch, basis, market, sold) -> str:
    """'Lexus RZ 300e FWD: $55,150 (2024 model year) to $43,975 (2025 model year), $11,175 lower (20.3%);
    US MSRP including destination. This trim is no longer sold.'"""
    word = "lower" if ch["amount"] < 0 else "higher"
    txt = "%s: %s (%d model year) to %s (%d model year), %s %s (%s%%); %s." % (
        label, _money(a["current_price"], a["currency"]), a["model_year"],
        _money(b["current_price"], b["currency"]), b["model_year"],
        _money(abs(ch["amount"]), a["currency"]), word, _fmt_num(abs(ch["percent"])), basis_text(basis, market))
    if not sold:
        txt += " This trim is no longer sold."
    return txt


def to_item(cat, c, rank, market) -> dict:
    m, gen, v, a, b = c["model"], c["gen"], c["variant"], c["older"], c["newer"]
    make = cat.makes[m["make_id"]]
    path = cat.model_path(m)
    image = cat.primary_image(gen["id"]) or cat.primary_image(m["_default_gen_id"])
    sold = v["_status"] == "current"
    label = car_label(make["catalog_name"], m["name"], v["variant_name"])
    return {
        "rank": rank,
        "model": {"key": cat.key_of(path), "slug": m["slug"], "name": m["name"], "display_name": _name(cat, m),
                  "path": path, "make": {"slug": make["slug"], "name": make["catalog_name"], "path": "/make/%s" % make["slug"]},
                  "image": image},
        "generation": {"slug": gen["slug"], "name": gen["name"], "path": cat.gen_path(gen), "status": gen["_status"],
                       "is_default": gen["id"] == m["_default_gen_id"]},
        "variant": dict(cat.variant_mini(v), status=v["_status"]),
        "label": label,
        "older": {"model_year": a["model_year"], "price": _num(a["current_price"])},
        "newer": {"model_year": b["model_year"], "price": _num(b["current_price"])},
        "currency": a["currency"],
        "basis": a["price_basis"],
        "basis_text": basis_text(a["price_basis"], market),
        "change": c["change"],
        "still_sold": sold,
        "text": item_text(label, a, b, c["change"], a["price_basis"], market, sold),
    }


def rule_text(market, direction) -> str:
    return ("%s list-price %s between consecutive priced model years of the same trim, for cars on sale in %s: "
            "same currency and same price basis only, no manufacturer estimates, no launch prices. The most recent "
            "such pair per trim; one trim per model (the largest percentage change); ranked by percentage."
            % (MARKET_SHORT.get(market, market), "cuts" if direction == "down" else "rises", MARKET_IN.get(market, market)))


def response(cat, market: str, direction: str = "down", limit: Optional[int] = None) -> dict:
    res = compute(cat, market)
    items = res[direction]
    shown = items[:limit or DEFAULT_LIMIT]
    out_items = [to_item(cat, c, i + 1, market) for i, c in enumerate(shown)]
    notes = [PRICE_NOTE, BASIS_NOTE]
    if any(i["newer"]["model_year"] - i["older"]["model_year"] > 1 for i in out_items):
        notes.append(GAP_NOTE)
    return {"market": market, "direction": direction, "rule": rule_text(market, direction),
            "count": len(items), "skipped_basis_change": res["skipped"]["basis"],
            "skipped_currency_change": res["skipped"]["currency"], "notes": notes, "items": out_items}
