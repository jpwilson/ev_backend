# Catalog read API (`/catalog/*`)

The catalog is the new data model: **make → model → generation → variant → offering (market × model year)**.
It is read-only, public (no key), and served by `routers/catalog.py`. Data comes from the seed files in
`catalog/data/*.json`, loaded by `scripts/catalog/load_seed.py`. The legacy endpoints (`/cars/*`, `/makes`,
`/sitemap.xml`) are unchanged.

Examples below are real responses from the local database (2026-11-10, 18 seed files loaded), trimmed:
long arrays are cut to one or two items. Nothing else is changed.

## Conventions

| Topic | Rule |
|---|---|
| Base URL | local `http://localhost:8011`; production `https://ev-backend-three.vercel.app` once deployed and migrated |
| Keys | `slug`/`key`/`path` fields are always present. **Every other field may be `null`**; code must not assume a value exists. |
| Paths | `path` is the canonical frontend URL: `/make/{make}`, `/make/{make}/{model}`, `/make/{make}/{model}/{generation}`, `/make/{make}/{model}/{generation}/{variant}`. Build links only from `path`. `key` is the same path without `/make/` (`tesla/model-3/2024/premium-awd`). |
| `slug` of a model | API key = the legacy `make_model_slug` for existing models (`tesla-model-3`, `polestar-2`), `{make}-{url_slug}` for new ones. Used by compare URLs. `url_slug` is the URL segment (`model-3`). |
| Status | `status` is the **effective** status (`upcoming`, `current`, `discontinued`, `cancelled`), computed once in `services/catalog_status.py`. `own_status` is the stored value. Under a defunct/acquired brand or a discontinued parent, `current` becomes `discontinued` and `upcoming` becomes `cancelled`; under a cancelled parent everything is `cancelled`. A variant with no own status inherits its generation's. |
| Brand | `make.status` is the stored company fact (`active`, `pre-production`, `defunct`, `acquired`). `brand_status` is `defunct` for defunct or acquired brands, otherwise the stored value. Show a "defunct brand" badge with `status_date` (partial dates allowed: `2024`, `2024-06`, `2024-06-17`) and `status_details`. |
| Make label | `display_status`: `defunct`; else `current` if any model is current, else `upcoming`, else `discontinued`. Only on list endpoints (`null` inside model/variant responses). |
| Range | Always `range` + `range_unit` (`mi` for EPA, `km` for WLTP/CLTC/WLTC/KR/MIDC) + `range_cycle`. Never convert. |
| Price | `price` (current) and `launch_price` with `currency` (ISO 4217, native), `price_basis` (`msrp_excl_destination`, `msrp_incl_destination`, `list_incl_vat`), `market`, `model_year`. Never convert. `is_estimate` = manufacturer target for an unreleased car. |
| Acceleration | `accel_0_60_s` and `accel_0_100_s` are separate facts; one is never derived from the other. |
| Battery | `battery_kwh` with `battery_basis` (`usable`, `gross`, or `null` = not stated). |
| `model_year` | `null` on offerings in markets without model years (EU, CN, ...): "currently offered". |
| Markets | `US, CA, EU, UK, CN, JP, KR, IN, AU`. `EU` = EEA + Switzerland. |
| Images | Only images a researcher opened and confirmed (`verified_by_viewing`) are returned. A generation with no verified photo returns `images: []`: show a "no photo of this generation yet" placeholder, never another generation's photo. Show `credit` + `license` linked to `page_url` when present (Wikimedia Commons needs attribution). `source: legacy` = a file from `eeveecars/public/pub_assets/car_images/` (relative URL). `source: press` is either an https URL or a press photo saved to the site under `/pub_assets/car_images/catalog/` (relative URL, with `credit` and `page_url`). Relative URLs are site paths: use them as `src` as-is and prefix `https://www.evlineup.org` for og:image / JSON-LD. |
| Sources | `sources: [{"fields": [...], "url": "...", "name": "..."}]` at make, model, generation and variant level. A variant's sources cover its offerings. |
| Default generation | Newest `current` generation; else newest not `cancelled`; else newest. The model page shows it first; `is_default: true`. Generations are returned newest first. |
| Caching | Lists: `public, s-maxage=300, stale-while-revalidate=3600`; details and resolve: `s-maxage=600`; `/catalog/makes` and the sitemap: `s-maxage=3600, stale-while-revalidate=86400` (same policies as the legacy GETs). |
| Not migrated yet | Every `/catalog/*` route returns **503** `{"detail": "Catalog tables are not available yet (migration catalog_02_hierarchy has not been applied)."}` with `Cache-Control: no-store`, `Retry-After: 300`. Treat 503 as "fall back to the legacy page", never as 404. |
| Errors | 404 `{"detail": "..."}` for unknown make/model/variant/best key/resolve key, for a generation pair that is not adjacent, and for a comparison of a model with itself; 400 for a bad `kind` or a `market` the pair (or model, for alternatives) has no offerings in. |
| Indexable | Comparison pages and lists carry `indexable`. Render every page, but when `indexable` is false add `<meta name="robots" content="noindex">`, keep it out of links and the sitemap (the API's link lists already contain only indexable pages). |
| Whole-catalog endpoints | `/catalog/compare*`, `/catalog/changes` (the index), `/catalog/price-changes`, `/catalog/lists`, `/catalog/best/*`, `.../alternatives` and the sitemap read one in-memory snapshot of the whole catalog per process, rebuilt when the data changes (key: newest change + row count of every catalog table). |

## Endpoints

| Method + path | Purpose |
|---|---|
| `GET /catalog/meta` | Counts and `dataAsOf` (for "N models", "updated on" claims) |
| `GET /catalog/makes?status=` | All makes with display status and model counts |
| `GET /catalog/makes/{slug}?market=` | Make page: make + model cards grouped by effective status |
| `GET /catalog/models?market=&status=&make=&body_style=&q=&commercial=&limit=&offset=` | Model cards for browse/home pages |
| `GET /catalog/models/{make}/{model}` | Model page: full tree |
| `GET /catalog/variants/{make}/{model}/{generation}/{variant}` | Variant page |
| `GET /catalog/changes/{make}/{model}/{older}/{newer}?market=` | Version-change page: what changed between two adjacent generations |
| `GET /catalog/changes?market=&limit=&indexable=` | Index of version-change pages, newest first (Magazine lead stories) |
| `GET /catalog/price-changes?market=&direction=&limit=` | List-price cuts (or rises) between consecutive model years of the same trim |
| `GET /catalog/models/{make}/{model}/alternatives?market=` | Model-page links: similar cars, indexable comparisons, lists the model is ranked in |
| `GET /catalog/compare/{a}/{b}?market=` | Model vs model comparison page (either order, legacy slugs accepted) |
| `GET /catalog/compare-pairs?model=&indexable=` | Every selected comparison pair (the `/compare` hub, links, sitemap) |
| `GET /catalog/resolve?kind=model\|make\|variant&key=` | Legacy URL → new path |
| `GET /catalog/lists` | The best-list registry with rule, count and `indexable` (the `/best` hub) |
| `GET /catalog/best/{key}?limit=` | One generated list (any registry key) |
| `GET /catalog/sitemap.xml` | Sitemap of canonical catalog URLs |

### `GET /catalog/meta`

`dataAsOf` is the date of the newest catalog row change (seed load), `YYYY-MM-DD`.

```json
{
  "counts": {
    "makes": 18,
    "models": 129,
    "generations": 167,
    "variants": 503,
    "offerings": 979,
    "images": 118
  },
  "models_by_status": {
    "discontinued": 30,
    "current": 89,
    "upcoming": 10
  },
  "makes_by_display_status": {
    "current": 17,
    "upcoming": 1
  },
  "markets": [
    "AU",
    "CA",
    "CN",
    "EU",
    "IN",
    "JP",
    "KR",
    "UK",
    "US"
  ],
  "dataAsOf": "2026-11-10",
  "data_updated_at": "2026-11-10T17:25:36.033360-06:00"
}
```

### `GET /catalog/makes`

Sorted by name. `status` filter = comma-separated `display_status` values. `logo_url` is the legacy logo
(relative or absolute URL). A seed `make.logo` fills it only when the make had none; seed logos are
site paths under `/pub_assets/logos/` (SVG or PNG) or https URLs. `model_counts` counts models by effective status.

```json
{
  "count": 18,
  "makes": [
    {
      "slug": "buick",
      "name": "Buick",
      "path": "/make/buick",
      "status": "active",
      "brand_status": "active",
      "display_status": "current",
      "status_date": null,
      "status_details": null,
      "country": "US",
      "founded": 1903,
      "logo_url": null,
      "model_counts": {
        "upcoming": 0,
        "current": 3,
        "discontinued": 2,
        "cancelled": 0
      }
    },
    {
      "slug": "cadillac",
      "name": "Cadillac",
      "path": "/make/cadillac",
      "status": "active",
      "brand_status": "active",
      "display_status": "current",
      "status_date": null,
      "status_details": null,
      "country": "US",
      "founded": 1902,
      "logo_url": "/pub_assets/makes/cadillac_logo.png",
      "model_counts": {
        "upcoming": 0,
        "current": 5,
        "discontinued": 0,
        "cancelled": 0
      }
    }
  ]
}
```

### `GET /catalog/makes/{slug}`

`slug` is the make slug (`mercedes-benz`, `citroen`, `kia`). For legacy slugs (`mercedes`, `citron`, `vw`) call
`/catalog/resolve?kind=make` first. `models` always has the four keys `upcoming`, `current`, `discontinued`,
`cancelled`; cards inside are newest first. `market` sets the headline market of the cards (see below).
`legacy_id` is the old `makes.id` (null for makes added by the catalog).

```json
{
  "make": {
    "slug": "polestar",
    "name": "Polestar",
    "path": "/make/polestar",
    "status": "active",
    "brand_status": "active",
    "display_status": "current",
    "status_date": null,
    "status_details": null,
    "country": "SE",
    "founded": 1996,
    "logo_url": "/pub_assets/makes/polestar_logo.png",
    "model_counts": {
      "upcoming": 1,
      "current": 4,
      "discontinued": 0,
      "cancelled": 0
    },
    "headquarters": "Gothenburg (Torslanda), Sweden",
    "parent_group": "Geely (Li Shufu)",
    "website_url": "https://www.polestar.com",
    "description": "Swedish electric-car brand that grew out of a racing team founded in 1996, bought by Volvo in 2015 and relaunched as a standalone EV maker in 2017; it is majority-owned by Geely founder Li Shufu's companies and Geely Holding. In June 2026 it said it would stop selling new cars in the US after being denied authorisation under the Connected Vehicle Rule, and it is concentrating on Europe.",
    "sources": [
      {
        "url": "https://en.wikipedia.org/wiki/Polestar",
        "name": "Wikipedia",
        "fields": [
          "founded",
          "parent_group",
          "status"
        ]
      }
    ],
    "legacy_id": 27
  },
  "models": {
    "upcoming": [
      {
        "slug": "polestar-7",
        "key": "polestar/polestar-7",
        "url_slug": "polestar-7",
        "path": "/make/polestar/polestar-7",
        "name": "Polestar 7",
        "make": {
          "slug": "polestar",
          "name": "Polestar",
          "path": "/make/polestar",
          "status": "active",
          "brand_status": "active",
          "status_date": null
        },
        "status": "upcoming",
        "own_status": "upcoming",
        "brand_status": "active",
        "body_style": "suv",
        "is_commercial": false,
        "aliases": [],
        "years": {
          "start": 2028,
          "end": null
        },
        "markets": [],
        "default_generation": {
          "slug": "2028",
          "name": "First generation",
          "path": "/make/polestar/polestar-7/2028"
        },
        "image": null,
        "headline_market": null,
        "from_price": null,
        "max_range": null,
        "quickest_0_60": null,
        "quickest_0_100": null,
        "variant_count": 0
      }
    ],
    "current": [
      {
        "slug": "polestar-5",
        "key": "polestar/polestar-5",
        "url_slug": "polestar-5",
        "path": "/make/polestar/polestar-5",
        "name": "Polestar 5",
        "make": {
          "slug": "polestar",
          "name": "Polestar",
          "path": "/make/polestar",
          "status": "active",
          "brand_status": "active",
          "status_date": null
        },
        "status": "current",
        "own_status": "current",
        "brand_status": "active",
        "body_style": "sedan",
        "is_commercial": false,
        "aliases": [],
        "years": {
          "start": 2026,
          "end": null
        },
        "markets": [
          "EU",
          "UK"
        ],
        "default_generation": {
          "slug": "2026",
          "name": "First generation",
          "path": "/make/polestar/polestar-5/2026"
        },
        "image": {
          "url": "https://upload.wikimedia.org/wikipedia/commons/d/dc/Polestar_5_Auto_Zuerich_2025_DSC_3198.jpg",
          "source": "commons",
          "page_url": "https://commons.wikimedia.org/wiki/File:Polestar_5_Auto_Zuerich_2025_DSC_3198.jpg",
          "credit": "Alexander Migl",
          "license": "CC BY-SA 4.0",
          "view": "front_3q",
          "alt": "Polestar Polestar 5 (First generation, 2026), front three-quarter view",
          "is_primary": true,
          "width": null,
          "height": null
        },
        "headline_market": "EU",
        "from_price": {
          "value": 119900,
          "currency": "EUR",
          "basis": "list_incl_vat",
          "market": "EU",
          "model_year": null,
          "is_estimate": false,
          "variant": {
            "id": 488,
            "slug": "dual-motor",
            "name": "Dual Motor",
            "path": "/make/polestar/polestar-5/2026/dual-motor"
          }
        },
        "max_range": {
          "value": 670,
          "unit": "km",
          "cycle": "WLTP",
          "market": "EU",
          "model_year": null,
          "is_estimate": false,
          "variant": {
            "id": 488,
            "slug": "dual-motor",
            "name": "Dual Motor",
            "path": "/make/polestar/polestar-5/2026/dual-motor"
          }
        },
        "quickest_0_60": {
          "value": 3.1,
          "unit": "s",
          "variant": {
            "id": 489,
            "slug": "performance",
            "name": "Performance",
            "path": "/make/polestar/polestar-5/2026/performance"
          }
        },
        "quickest_0_100": null,
        "variant_count": 2
      }
    ],
    "discontinued": [],
    "cancelled": []
  }
}
```

### `GET /catalog/models`

Model cards (one per model), sorted by make name then model name. Filters (all optional, comma lists allowed):

| Param | Meaning |
|---|---|
| `market` | Only models with a row for that market; `status` then filters the **market** status, and each card gets `market_status`. Also fixes the headline market. |
| `status` | Effective status (model status, or market status when `market` is given). Home page: `market=US&status=current`; "coming soon": `status=upcoming`. |
| `make` | Make slug(s) |
| `body_style` | `sedan, hatchback, wagon, coupe, convertible, suv, pickup, van, minivan, microcar` |
| `q` | Case-insensitive; every word must appear in make name/slug, model name/slug or aliases |
| `commercial` | `false` hides cargo vans, semis and fleet-only models (do this for consumer lists) |
| `limit`, `offset` | Paging; `count` is the total before paging |

Card headline figures are computed over the **default generation's** non-cancelled variants, in the headline
market (`market` param, else the first of US, EU, UK, CN, CA, JP, KR, AU, IN that has offerings):
`from_price` = lowest current price (newest model year per variant, majority currency), `max_range` = longest
range in that market's main cycle (EPA for US/CA, WLTP for EU/UK/AU, CLTC for CN, ...), `quickest_0_60` /
`quickest_0_100` = lowest time. Each names the `variant` it came from. `image` is the default generation's
primary verified image or `null`. `years.end` is `null` while any generation is open-ended.
`seats` = distinct seat counts of the default generation's non-cancelled trims, ascending (`[5, 7]`); `[]` when
no trim has a seat count on file (27 of the 81 US on-sale consumer models on 2026-11-29). Treat `[]` as unknown,
never as "matches". Also on the cards of `/catalog/makes/{slug}`.

```json
{
  "count": 6,
  "offset": 0,
  "market": null,
  "models": [
    {
      "slug": "tesla-cybercab",
      "key": "tesla/cybercab",
      "url_slug": "cybercab",
      "path": "/make/tesla/cybercab",
      "name": "Cybercab",
      "make": {
        "slug": "tesla",
        "name": "Tesla",
        "path": "/make/tesla",
        "status": "active",
        "brand_status": "active",
        "status_date": null
      },
      "status": "current",
      "own_status": "current",
      "brand_status": "active",
      "body_style": "coupe",
      "is_commercial": true,
      "aliases": [
        "Robotaxi"
      ],
      "years": {
        "start": 2026,
        "end": null
      },
      "markets": [
        "US"
      ],
      "default_generation": {
        "slug": "2026",
        "name": "First generation",
        "path": "/make/tesla/cybercab/2026"
      },
      "image": {
        "url": "https://upload.wikimedia.org/wikipedia/commons/3/3d/Tesla_Cybercab_-_San_Francisco_-_June_2026.jpg",
        "source": "commons",
        "page_url": "https://commons.wikimedia.org/wiki/File:Tesla_Cybercab_-_San_Francisco_-_June_2026.jpg",
        "credit": "9yz",
        "license": "CC BY 4.0",
        "view": "side",
        "alt": "Tesla Cybercab (First generation, 2026), side view",
        "is_primary": true,
        "width": null,
        "height": null
      },
      "headline_market": null,
      "from_price": null,
      "max_range": null,
      "quickest_0_60": null,
      "quickest_0_100": null,
      "variant_count": 1,
      "seats": []
    }
  ]
}
```

### `GET /catalog/models/{make}/{model}`

`make` = make slug, `model` = `url_slug`. Returns the make, the model, `headline` (same computation as the
card), `default_generation` (slug), all generations newest first (each with images, sources and variants with
their offerings), and `relations`. `relations[].relation` is `twin`, `successor` (the related model replaced
this one) or `predecessor` (this model replaced the related one), e.g.
`{"relation": "predecessor", "model": {"slug": "fisker-ocean", "name": "Ocean", "path": "/make/fisker/ocean", "make": {...}, "status": "discontinued"}}`.
`model.markets[]` gives per-market `status` (effective), `own_status`, `local_name`, `launch`, `end` (partial dates).
Variants are in the order the researchers listed them (base to top). `updated_at` = newest change in the tree.
`changes` lists the version-change pages of the model (one per pair of adjacent non-cancelled generations),
newest pair first: `{path, older{slug,name}, newer{slug,name}, indexable}`. Link only the entries with
`indexable: true` (see `GET /catalog/changes/...`); a model with one generation has `changes: []`.

```json
{
  "make": {
    "slug": "tesla",
    "name": "Tesla",
    "path": "/make/tesla",
    "status": "active",
    "brand_status": "active",
    "display_status": null,
    "status_date": null,
    "status_details": null,
    "country": "US",
    "founded": 2003,
    "logo_url": "https://1000logos.net/wp-content/uploads/2021/04/Tesla-logo.png",
    "model_counts": null,
    "headquarters": "Austin, Texas, USA",
    "parent_group": null,
    "website_url": "https://www.tesla.com",
    "description": "American electric-car maker founded in 2003, known for the Roadster, Model S, X, 3 and Y and the Cybertruck. The Model Y and Model 3 are its volume sellers; the Model S and X ended production in May 2026 and the Cybercab robotaxi and Semi truck entered production in 2026.",
    "sources": [
      {
        "url": "https://en.wikipedia.org/wiki/Tesla,_Inc.",
        "name": "Wikipedia: Tesla, Inc.",
        "fields": [
          "headquarters",
          "founded"
        ]
      }
    ],
    "legacy_id": 1
  },
  "model": {
    "slug": "tesla-model-3",
    "key": "tesla/model-3",
    "url_slug": "model-3",
    "path": "/make/tesla/model-3",
    "name": "Model 3",
    "aliases": [],
    "body_style": "sedan",
    "is_commercial": false,
    "status": "current",
    "own_status": "current",
    "brand_status": "active",
    "years": {
      "start": 2017,
      "end": null
    },
    "description": "Tesla's mid-size electric sedan, delivered from July 2017 and one of the best-selling EVs of all time. The heavily refreshed 'Highland' version arrived in late 2023 (US 2024 model year), with a new Performance model in 2024 and a cheaper Standard trim in October 2025.",
    "official_url": "https://www.tesla.com/model3",
    "markets": [
      {
        "market": "US",
        "status": "current",
        "own_status": "current",
        "local_name": null,
        "launch": "2017-07",
        "end": null
      }
    ],
    "sources": [
      {
        "url": "https://en.wikipedia.org/wiki/Tesla_Model_3",
        "name": "Wikipedia: Tesla Model 3",
        "fields": [
          "years"
        ]
      }
    ]
  },
  "headline": {
    "market": "US",
    "from_price": {
      "value": 38380,
      "currency": "USD",
      "basis": "msrp_incl_destination",
      "market": "US",
      "model_year": 2027,
      "is_estimate": false,
      "variant": {
        "id": 557,
        "slug": "standard-rwd",
        "name": "Standard RWD",
        "path": "/make/tesla/model-3/2024/standard-rwd"
      }
    },
    "max_range": {
      "value": 363,
      "unit": "mi",
      "cycle": "EPA",
      "market": "US",
      "model_year": 2027,
      "is_estimate": false,
      "variant": {
        "id": 558,
        "slug": "premium-rwd",
        "name": "Premium RWD (Long Range RWD)",
        "path": "/make/tesla/model-3/2024/premium-rwd"
      }
    },
    "quickest_0_60": {
      "value": 2.9,
      "unit": "s",
      "variant": {
        "id": 560,
        "slug": "performance",
        "name": "Performance",
        "path": "/make/tesla/model-3/2024/performance"
      }
    },
    "quickest_0_100": null
  },
  "default_generation": "2024",
  "generations": [
    {
      "id": 142,
      "slug": "2024",
      "key": "tesla/model-3/2024",
      "path": "/make/tesla/model-3/2024",
      "name": "Highland",
      "kind": "refresh",
      "ordinal": 1,
      "code_name": "Highland",
      "platform": null,
      "start_year": 2024,
      "end_year": null,
      "status": "current",
      "own_status": "current",
      "description": "Major refresh with new front and rear styling, a new interior with rear screen, better range and refinement; deliveries began October 2023 outside North America and January 2024 in the US.",
      "is_default": true,
      "images": [
        {
          "url": "/pub_assets/car_images/tes_m3_std_range.png",
          "source": "legacy",
          "page_url": null,
          "credit": null,
          "license": null,
          "view": "front_3q",
          "alt": "Tesla Model 3 (Highland, 2024), front three-quarter view",
          "is_primary": true,
          "width": null,
          "height": null
        }
      ],
      "sources": [
        {
          "url": "https://en.wikipedia.org/wiki/Tesla_Model_3",
          "name": "Wikipedia",
          "fields": [
            "years"
          ]
        }
      ],
      "updated_at": "2026-11-10T17:25:36.033360-06:00",
      "variants": [
        {
          "id": 557,
          "slug": "standard-rwd",
          "key": "tesla/model-3/2024/standard-rwd",
          "path": "/make/tesla/model-3/2024/standard-rwd",
          "name": "Standard RWD",
          "status": "current",
          "own_status": "current",
          "year_from": 2026,
          "year_to": null,
          "drivetrain": "RWD",
          "body_type": "sedan",
          "seats": 5,
          "battery_kwh": null,
          "battery_basis": null,
          "power_hp": null,
          "torque_lbft": null,
          "accel_0_60_s": 5.8,
          "accel_0_100_s": null,
          "top_speed_mph": null,
          "dc_kw": null,
          "offerings": [
            {
              "market": "US",
              "model_year": 2027,
              "price": 38380,
              "launch_price": null,
              "currency": "USD",
              "price_basis": "msrp_incl_destination",
              "range": 321,
              "range_unit": "mi",
              "range_cycle": "EPA",
              "connector": "NACS",
              "is_estimate": false
            },
            {
              "market": "US",
              "model_year": 2026,
              "price": 36990,
              "launch_price": null,
              "currency": "USD",
              "price_basis": "msrp_excl_destination",
              "range": 321,
              "range_unit": "mi",
              "range_cycle": "EPA",
              "connector": "NACS",
              "is_estimate": false
            }
          ],
          "sources": [
            {
              "url": "https://tslna.com/en/model-3-usa-guide/",
              "name": "TSLNA: 2026 Tesla Model 3 USA guide",
              "fields": [
                "price",
                "specs"
              ]
            }
          ],
          "updated_at": "2026-11-10T17:25:36.033360-06:00"
        }
      ]
    },
    {
      "id": 141,
      "slug": "2017",
      "key": "tesla/model-3/2017",
      "path": "/make/tesla/model-3/2017",
      "name": "Original",
      "kind": "generation",
      "ordinal": 1,
      "code_name": null,
      "platform": null,
      "start_year": 2017,
      "end_year": 2023,
      "status": "discontinued",
      "own_status": "discontinued",
      "description": "The original design, built 2017 to early 2024 in Fremont and Shanghai; Long Range and Performance packs grew to 82 kWh for 2021.",
      "is_default": false,
      "images": [
        {
          "url": "/pub_assets/car_images/tes_m3_perf.png",
          "source": "legacy",
          "page_url": null,
          "credit": null,
          "license": null,
          "view": "front_3q",
          "alt": "Tesla Model 3 (Original, 2017), front three-quarter view",
          "is_primary": true,
          "width": null,
          "height": null
        }
      ],
      "sources": [
        {
          "url": "https://en.wikipedia.org/wiki/Tesla_Model_3",
          "name": "Wikipedia",
          "fields": [
            "years"
          ]
        }
      ],
      "updated_at": "2026-11-10T17:25:36.033360-06:00",
      "variants": [
        {
          "id": 553,
          "slug": "standard-range",
          "key": "tesla/model-3/2017/standard-range",
          "path": "/make/tesla/model-3/2017/standard-range",
          "name": "Standard Range RWD",
          "status": "discontinued",
          "own_status": "discontinued",
          "year_from": 2019,
          "year_to": 2020,
          "drivetrain": "RWD",
          "body_type": "sedan",
          "seats": 5,
          "battery_kwh": null,
          "battery_basis": null,
          "power_hp": null,
          "torque_lbft": null,
          "accel_0_60_s": null,
          "accel_0_100_s": null,
          "top_speed_mph": 130.0,
          "dc_kw": null,
          "offerings": [
            {
              "market": "US",
              "model_year": 2020,
              "price": null,
              "launch_price": null,
              "currency": null,
              "price_basis": null,
              "range": 220,
              "range_unit": "mi",
              "range_cycle": "EPA",
              "connector": "NACS",
              "is_estimate": false
            },
            {
              "market": "US",
              "model_year": 2019,
              "price": null,
              "launch_price": 35000,
              "currency": "USD",
              "price_basis": "msrp_excl_destination",
              "range": 220,
              "range_unit": "mi",
              "range_cycle": "EPA",
              "connector": "NACS",
              "is_estimate": false
            }
          ],
          "sources": [
            {
              "url": "https://en.wikipedia.org/wiki/Tesla_Model_3",
              "name": "Wikipedia",
              "fields": [
                "years",
                "price"
              ]
            }
          ],
          "updated_at": "2026-11-10T17:25:36.033360-06:00"
        }
      ]
    }
  ],
  "changes": [
    {
      "path": "/make/tesla/model-3/changes/2017-vs-2024",
      "older": {"slug": "2017", "name": "Original"},
      "newer": {"slug": "2024", "name": "Highland"},
      "indexable": true
    }
  ],
  "relations": [],
  "updated_at": "2026-11-10T17:25:36.033360-06:00"
}
```

### `GET /catalog/variants/{make}/{model}/{generation}/{variant}`

The variant with all offerings, its generation (without other variants), the model summary, `siblings`
(other variants of the same generation) and `generations` (for a generation switcher). `variant.id` is the
`cars.id`, so legacy favourites/notes keyed by car id still match.

```json
{
  "make": {
    "slug": "tesla",
    "name": "Tesla",
    "path": "/make/tesla",
    "status": "active",
    "brand_status": "active",
    "display_status": null,
    "status_date": null,
    "status_details": null,
    "country": "US",
    "founded": 2003,
    "logo_url": "https://1000logos.net/wp-content/uploads/2021/04/Tesla-logo.png",
    "model_counts": null,
    "headquarters": "Austin, Texas, USA",
    "parent_group": null,
    "website_url": "https://www.tesla.com",
    "description": "American electric-car maker founded in 2003, known for the Roadster, Model S, X, 3 and Y and the Cybertruck. The Model Y and Model 3 are its volume sellers; the Model S and X ended production in May 2026 and the Cybercab robotaxi and Semi truck entered production in 2026.",
    "sources": [
      {
        "url": "https://en.wikipedia.org/wiki/Tesla,_Inc.",
        "name": "Wikipedia: Tesla, Inc.",
        "fields": [
          "headquarters",
          "founded"
        ]
      }
    ],
    "legacy_id": 1
  },
  "model": {
    "slug": "tesla-model-3",
    "name": "Model 3",
    "path": "/make/tesla/model-3",
    "status": "current",
    "own_status": "current",
    "body_style": "sedan",
    "is_commercial": false,
    "official_url": "https://www.tesla.com/model3",
    "years": {
      "start": 2017,
      "end": null
    }
  },
  "generation": {
    "id": 142,
    "slug": "2024",
    "key": "tesla/model-3/2024",
    "path": "/make/tesla/model-3/2024",
    "name": "Highland",
    "kind": "refresh",
    "ordinal": 1,
    "code_name": "Highland",
    "platform": null,
    "start_year": 2024,
    "end_year": null,
    "status": "current",
    "own_status": "current",
    "description": "Major refresh with new front and rear styling, a new interior with rear screen, better range and refinement; deliveries began October 2023 outside North America and January 2024 in the US.",
    "is_default": true,
    "images": [
      {
        "url": "/pub_assets/car_images/tes_m3_std_range.png",
        "source": "legacy",
        "page_url": null,
        "credit": null,
        "license": null,
        "view": "front_3q",
        "alt": "Tesla Model 3 (Highland, 2024), front three-quarter view",
        "is_primary": true,
        "width": null,
        "height": null
      }
    ],
    "sources": [
      {
        "url": "https://en.wikipedia.org/wiki/Tesla_Model_3",
        "name": "Wikipedia",
        "fields": [
          "years"
        ]
      }
    ],
    "updated_at": "2026-11-10T17:25:36.033360-06:00"
  },
  "variant": {
    "id": 559,
    "slug": "premium-awd",
    "key": "tesla/model-3/2024/premium-awd",
    "path": "/make/tesla/model-3/2024/premium-awd",
    "name": "Premium AWD (Long Range AWD)",
    "status": "current",
    "own_status": "current",
    "year_from": 2024,
    "year_to": null,
    "drivetrain": "AWD",
    "body_type": "sedan",
    "seats": 5,
    "battery_kwh": 78.1,
    "battery_basis": null,
    "power_hp": null,
    "torque_lbft": null,
    "accel_0_60_s": 3.8,
    "accel_0_100_s": null,
    "top_speed_mph": 125.0,
    "dc_kw": 250.0,
    "offerings": [
      {
        "market": "US",
        "model_year": 2027,
        "price": 48880,
        "launch_price": null,
        "currency": "USD",
        "price_basis": "msrp_incl_destination",
        "range": 346,
        "range_unit": "mi",
        "range_cycle": "EPA",
        "connector": "NACS",
        "is_estimate": false
      },
      {
        "market": "US",
        "model_year": 2026,
        "price": 47490,
        "launch_price": null,
        "currency": "USD",
        "price_basis": "msrp_excl_destination",
        "range": 346,
        "range_unit": "mi",
        "range_cycle": "EPA",
        "connector": "NACS",
        "is_estimate": false
      }
    ],
    "sources": [
      {
        "url": "https://www.carsdirect.com/automotive-news/2026-tesla-model-3-mid-year-changes-explained",
        "name": "CarsDirect: 2026 Model 3 mid-year changes",
        "fields": [
          "price",
          "specs"
        ]
      },
      {
        "url": "https://tslna.com/en/model-3-usa-guide/",
        "name": "TSLNA",
        "fields": [
          "price"
        ]
      }
    ],
    "updated_at": "2026-11-10T17:25:36.033360-06:00"
  },
  "siblings": [
    {
      "id": 557,
      "slug": "standard-rwd",
      "name": "Standard RWD",
      "path": "/make/tesla/model-3/2024/standard-rwd",
      "status": "current"
    },
    {
      "id": 204,
      "slug": "rwd",
      "name": "RWD",
      "path": "/make/tesla/model-3/2024/rwd",
      "status": "current"
    }
  ],
  "generations": [
    {
      "slug": "2024",
      "name": "Highland",
      "path": "/make/tesla/model-3/2024",
      "status": "current",
      "start_year": 2024,
      "end_year": null
    },
    {
      "slug": "2017",
      "name": "Original",
      "path": "/make/tesla/model-3/2017",
      "status": "discontinued",
      "start_year": 2017,
      "end_year": 2023
    }
  ]
}
```

### `GET /catalog/changes/{make}/{model}/{older}/{newer}?market=`

What changed between two **adjacent** generations of a model (frontend URL
`/make/{make}/{model}/changes/{older}-vs-{newer}`). Generations are ordered by start year, then ordinal, then
slug; cancelled generations are skipped, so only neighbouring non-cancelled generations form a pair.
Computed in `services/catalog_changes.py` from the same data as the model tree; the frontend only displays it.

- **Order:** either order is accepted. `path` is always the canonical URL (older first, no market); when it
  differs from the URL the page was requested at, redirect (301) to `path`. A pair that is not adjacent, an
  unknown generation slug, or the same slug twice → 404.
- **`market`:** optional; must be one of `markets` (else 400). Without it the API chooses: `US` when both
  generations have US offerings, else the market with the most comparable facts (ties by `US, EU, UK, CN, CA,
  JP, KR, AU, IN`); `null` when neither generation has an offering anywhere. `market` affects price, range,
  connector and model-year rows, and which trims count (trims sold in that market plus trims with no offering
  anywhere). The canonical page (and `indexable`, `summary` for crawlers) is the default market.
- **`indexable`** = both generations non-cancelled and at least 3 comparable numeric rows in the default
  market (`quality.default_market_comparable_facts`). Send `noindex` and do not link the page when false.
  `quality.comparable_facts` counts the rows for the market actually shown.
- **`relation`:** `refresh` when the newer generation's `kind` is `refresh`, else `new_generation`.
- **`older` / `newer`:** generation objects as in the model tree, without `variants`, plus `model_years`
  (`{market: {from, to}}` from the offerings on file) and `years_text` (`2017–2023`, `2024–present`, `from 2027`).
- **`rows[]`:** `{key, label, kind, older, newer, change{status, delta, unit, reason}, qualifier, text}`.
  A row exists only when at least one side has data. Keys in order: `entry_price`, `longest_range`,
  `largest_battery`, `most_power`, `quickest_0_60`, `quickest_0_100`, `top_speed`, `fastest_dc` (kind `number`),
  `connector`, `drivetrains`, `seats` (kind `set`, `value` is a list), `trims` (kind `count`, all trims on file
  in any market; informational, never counted as comparable), `model_years` (kind `span`, `value` like
  `2017–2023` plus `from`/`to`).
  - Row side: `value, unit, cycle, market, model_year, price_kind (price|launch), basis, is_estimate,
    variant{id,slug,name,path}` (the trim the value came from; `null` on set/count/span rows).
    `unit` is the currency for prices.
  - `change.status`: `increased | decreased | unchanged` (same comparability group, both values present;
    `delta` = newer − older in `unit`); `not_comparable` (different currency/price basis, range cycle/unit, or
    battery basis: both raw values shown, `reason` says why, no delta); `missing_older | missing_newer`
    ("Not on file for the ..."; never "new"); `changed` for sets (with `added`, `removed`); `info` for
    `model_years`. `change.basis_unknown: true` on a battery row whose two values both have no stated basis:
    the delta is shown with `reason` "The source doesn't say whether these are gross or usable." and the row
    is not counted as comparable. `partial_data`: see "Coverage" below.
  - Comparability groups: price = (market, currency, price_basis), range = (market, unit, cycle), battery =
    battery_basis. Per trim the newest model year with a value in the chosen group is used; price is `price`,
    else `launch_price` (`price_kind: "launch"`). Values are never converted.
  - **Coverage** (every `number` row): `coverage: {"older": {"on_file": n, "of": m}, "newer": {...}}`. `of` =
    the trims the row considers on that side (price and range: the trims with an offering in the market shown;
    spec rows: the trims in scope, i.e. sold in that market or with no offering anywhere). Prices and ranges for
    a version on sale use the trims offered in its two most recent model years: for a `current` version a trim
    counts for price and range only with an offering in that market in one of the two most recent model years on
    file for the version there, or an offering without a model year; its value comes only from such trims (a trim
    last offered for MY2024 while the others run to MY2027 neither blocks nor sets the row). Discontinued and
    upcoming versions keep every trim. The page then adds that sentence to `notes`. Matched-trim rows in
    `trims.matched` are not narrowed. `on_file` = those with
    the figure in the row's comparability group. Each number row reports the extreme across trims (lowest price,
    longest range, largest battery, most power, quickest times, highest top speed, fastest DC peak), and two
    extremes from unrelated trims are not a like-for-like comparison, so:
    1. coverage complete on both sides → compared as described above;
    2. incomplete on either side, but the two extremes come from trims that are matched to each other (same
       matcher as `trims.matched`; with ties, any matched pair among the trims holding the extreme value) →
       compared between those two trims. The row then carries `matched_trims: {older, newer, match, name}` and its
       `label` names them: `Quickest 0–60 mph (Performance AWD / Performance)` (`name` is the shared name, the name
       that carries the other as its bracketed alias, or `older / newer`). In `text` and `summary` the trim is
       named once ("the 0–60 mph time of the Performance went from 3.5 s to 3.3 s").
    3. otherwise `status: "partial_data"`: both values still shown (each side's `variant` names its trim),
       `change.extreme` = `highest | lowest`, no `delta`, `reason` like "On file for 1 of 6 trims of the
       Original, so the highest is not compared.", text "Most power: the highest on file is 280 hp (Standard
       Range RWD) in the Original and 460 hp (Performance) in the Juniper. On file for ...". A `partial_data` row
       never counts toward comparable facts (so not toward `indexable`) and never appears in `summary`, `faq`, or
       `top_rows` of `GET /catalog/changes`. Show it without a highlight or change arrow.
    Set rows (connector, drivetrains, seats) and `trims.matched[].rows` (one trim per side) are unaffected.
  - Upcoming newer generation or an offering with `is_estimate` → `is_estimate: true` ("manufacturer estimate").
  - `qualifier` = what holds for both sides (`US, MSRP excluding destination`, `US, EPA`, `gross`); `text` =
    the full templated sentence for the row.
- **`trims`:** `matched[{older, newer, match, rows}]` (match = `slug`, `name` or `alias`: the text in
  parentheses on one side equals the other side's name, e.g. `Premium AWD (Long Range AWD)` ↔ `Long Range AWD`;
  never when both drivetrains are set and differ; at most one match per trim), `only_older[]`, `only_newer[]`
  (say "only in the {generation}", not "dropped": it may be a rename). Matched `rows` use plain labels
  (`Price`, `Range`, `Battery`, `Power`, `0–60 mph`, `0–100 km/h`, `Top speed`, `DC charging peak`).
- **`summary[]`:** sentences. First always "{Make} {Model} {newer} ({years}) is a refresh of / replaced / is
  the successor to / is the upcoming successor to the {older} ({years})."; then "The {newer} is not on sale
  yet..." for an upcoming generation; then up to three of the largest comparable changes (relative size) with
  the market named; then one plain sentence each for a missing or not comparable price and range.
- **`faq[]`:** `{q, a}`; only questions the data answers: what changed; more range (range comparable); more
  expensive (price comparable); which model years are which (markets where both have model years on file);
  charges faster (DC peak comparable). Put them on the page visibly if they go into FAQPage JSON-LD.
- **`notes[]`:** footer lines: "List prices are as published, not adjusted for inflation." whenever a price
  row exists, the estimate note when any value is an estimate, and "Prices and ranges for a version on sale use
  the trims offered in its two most recent model years." when a price or range row exists and a version is on
  sale.
- **`sources[]`:** both generations' and their trims' sources, de-duplicated. `updated_at` = newest change of
  the two generations and their variants.

Tesla Model 3 2017 vs 2024 (trimmed: rows cut to 4 of 14, one matched trim with one row, three FAQ entries,
one source; image and description arrays shortened):

```json
{
  "path": "/make/tesla/model-3/changes/2017-vs-2024",
  "key": "tesla/model-3/changes/2017-vs-2024",
  "indexable": true,
  "quality": {
    "comparable_facts": 4,
    "default_market": "US",
    "default_market_comparable_facts": 4,
    "min_for_indexing": 3
  },
  "make": {
    "slug": "tesla",
    "name": "Tesla",
    "path": "/make/tesla",
    "status": "active",
    "brand_status": "active",
    "status_date": null
  },
  "model": {
    "slug": "tesla-model-3",
    "name": "Model 3",
    "path": "/make/tesla/model-3",
    "official_url": "https://www.tesla.com/model3",
    "status": "current",
    "years": {
      "start": 2017,
      "end": null
    }
  },
  "relation": "refresh",
  "older": {
    "id": 141,
    "slug": "2017",
    "key": "tesla/model-3/2017",
    "path": "/make/tesla/model-3/2017",
    "name": "Original",
    "kind": "generation",
    "ordinal": 1,
    "code_name": null,
    "platform": null,
    "start_year": 2017,
    "end_year": 2023,
    "status": "discontinued",
    "own_status": "discontinued",
    "description": "The original design, built 2017 to early 2024 in Fremont and Shanghai; Long Range and Performance packs grew to 82 kW...",
    "is_default": false,
    "images": [
      {
        "url": "/pub_assets/car_images/tes_m3_perf.png",
        "source": "legacy",
        "page_url": null,
        "credit": null,
        "license": null,
        "view": "front_3q",
        "alt": "Tesla Model 3 (Original, 2017), front three-quarter view",
        "is_primary": true,
        "width": null,
        "height": null
      }
    ],
    "sources": [
      {
        "url": "https://en.wikipedia.org/wiki/Tesla_Model_3",
        "name": "Wikipedia",
        "fields": [
          "years"
        ]
      }
    ],
    "updated_at": "2026-11-10T17:25:36.033360-06:00",
    "model_years": {
      "US": {
        "from": 2017,
        "to": 2023
      }
    },
    "years_text": "2017–2023"
  },
  "newer": {
    "id": 142,
    "slug": "2024",
    "key": "tesla/model-3/2024",
    "path": "/make/tesla/model-3/2024",
    "name": "Highland",
    "kind": "refresh",
    "ordinal": 1,
    "code_name": "Highland",
    "platform": null,
    "start_year": 2024,
    "end_year": null,
    "status": "current",
    "own_status": "current",
    "description": "Major refresh with new front and rear styling, a new interior with rear screen, better range and refinement; deliveri...",
    "is_default": true,
    "images": [
      {
        "url": "/pub_assets/car_images/tes_m3_std_range.png",
        "source": "legacy",
        "page_url": null,
        "credit": null,
        "license": null,
        "view": "front_3q",
        "alt": "Tesla Model 3 (Highland, 2024), front three-quarter view",
        "is_primary": true,
        "width": null,
        "height": null
      }
    ],
    "sources": [
      {
        "url": "https://en.wikipedia.org/wiki/Tesla_Model_3",
        "name": "Wikipedia",
        "fields": [
          "years"
        ]
      }
    ],
    "updated_at": "2026-11-10T17:25:36.033360-06:00",
    "model_years": {
      "US": {
        "from": 2024,
        "to": 2027
      }
    },
    "years_text": "2024–present"
  },
  "market": "US",
  "markets": [
    "US"
  ],
  "summary": [
    "Tesla Model 3 Highland (2024–present) is a refresh of the Original (2017–2023).",
    "Largest changes on file in the US: the 0–60 mph time of the Performance AWD / Performance went from 3.1 s to 2.9 s; the longest EPA range went from 358 mi to 363 mi; and the top speed of the Performance AWD / Performance went from 162 mph to 163 mph."
  ],
  "rows": [
    {
      "key": "entry_price",
      "label": "Entry price",
      "kind": "number",
      "older": {
        "value": 35000,
        "unit": "USD",
        "cycle": null,
        "market": "US",
        "model_year": 2019,
        "price_kind": "launch",
        "basis": "msrp_excl_destination",
        "is_estimate": false,
        "variant": {
          "id": 553,
          "slug": "standard-range",
          "name": "Standard Range RWD",
          "path": "/make/tesla/model-3/2017/standard-range"
        }
      },
      "newer": {
        "value": 36990,
        "unit": "USD",
        "cycle": null,
        "market": "US",
        "model_year": 2026,
        "price_kind": "price",
        "basis": "msrp_excl_destination",
        "is_estimate": false,
        "variant": {
          "id": 557,
          "slug": "standard-rwd",
          "name": "Standard RWD",
          "path": "/make/tesla/model-3/2024/standard-rwd"
        }
      },
      "change": {
        "status": "partial_data",
        "delta": null,
        "unit": null,
        "reason": "On file for 1 of 7 trims of the Original, so the lowest is not compared.",
        "extreme": "lowest"
      },
      "coverage": {"older": {"on_file": 1, "of": 7}, "newer": {"on_file": 4, "of": 4}},
      "qualifier": "US, MSRP excluding destination",
      "text": "Entry price (US, MSRP excluding destination): the lowest on file is $35,000 (Standard Range RWD, 2019 model year, launch price) in the Original and $36,990 (Standard RWD, 2026 model year) in the Highland. On file for 1 of 7 trims of the Original, so the lowest is not compared."
    },
    {
      "key": "largest_battery",
      "label": "Largest battery (Premium AWD [Long Range AWD])",
      "kind": "number",
      "older": {
        "value": 82.0,
        "unit": "kWh",
        "cycle": null,
        "market": null,
        "model_year": null,
        "price_kind": null,
        "basis": null,
        "is_estimate": false,
        "variant": {
          "id": 24,
          "slug": "long-range-awd",
          "name": "Long Range AWD",
          "path": "/make/tesla/model-3/2017/long-range-awd"
        }
      },
      "newer": {
        "value": 78.1,
        "unit": "kWh",
        "cycle": null,
        "market": null,
        "model_year": null,
        "price_kind": null,
        "basis": null,
        "is_estimate": false,
        "variant": {
          "id": 559,
          "slug": "premium-awd",
          "name": "Premium AWD (Long Range AWD)",
          "path": "/make/tesla/model-3/2024/premium-awd"
        }
      },
      "change": {
        "status": "decreased",
        "delta": -3.9,
        "unit": "kWh",
        "reason": "The source doesn't say whether these are gross or usable.",
        "basis_unknown": true
      },
      "coverage": {"older": {"on_file": 3, "of": 7}, "newer": {"on_file": 3, "of": 5}},
      "matched_trims": {
        "older": {"id": 24, "slug": "long-range-awd", "name": "Long Range AWD", "path": "/make/tesla/model-3/2017/long-range-awd"},
        "newer": {"id": 559, "slug": "premium-awd", "name": "Premium AWD (Long Range AWD)", "path": "/make/tesla/model-3/2024/premium-awd"},
        "match": "alias",
        "name": "Premium AWD [Long Range AWD]"
      },
      "qualifier": "",
      "text": "Largest battery (Premium AWD [Long Range AWD]): 82 kWh in the Original vs 78.1 kWh in the Highland, 3.9 kWh smaller. The source doesn't say whether these are gross or usable."
    },
    {
      "key": "connector",
      "label": "Charging connector",
      "kind": "set",
      "older": {
        "value": [
          "NACS"
        ],
        "unit": null,
        "cycle": null,
        "market": "US",
        "model_year": null,
        "price_kind": null,
        "basis": null,
        "is_estimate": false,
        "variant": null
      },
      "newer": {
        "value": [
          "NACS"
        ],
        "unit": null,
        "cycle": null,
        "market": "US",
        "model_year": null,
        "price_kind": null,
        "basis": null,
        "is_estimate": false,
        "variant": null
      },
      "change": {
        "status": "unchanged",
        "delta": null,
        "unit": null,
        "reason": null
      },
      "qualifier": "US",
      "text": "Charging connector (US): NACS in both."
    },
    {
      "key": "model_years",
      "label": "Model years on file",
      "kind": "span",
      "older": {
        "value": "2017–2023",
        "unit": null,
        "cycle": null,
        "market": "US",
        "model_year": null,
        "price_kind": null,
        "basis": null,
        "is_estimate": false,
        "variant": null,
        "from": 2017,
        "to": 2023
      },
      "newer": {
        "value": "2024–2027",
        "unit": null,
        "cycle": null,
        "market": "US",
        "model_year": null,
        "price_kind": null,
        "basis": null,
        "is_estimate": false,
        "variant": null,
        "from": 2024,
        "to": 2027
      },
      "change": {
        "status": "info",
        "delta": null,
        "unit": null,
        "reason": null
      },
      "qualifier": "US",
      "text": "Model years on file (US): 2017–2023 for the Original; 2024–2027 for the Highland."
    }
  ],
  "trims": {
    "matched": [
      {
        "older": {
          "id": 4,
          "slug": "performance",
          "name": "Performance AWD",
          "path": "/make/tesla/model-3/2017/performance",
          "status": "discontinued"
        },
        "newer": {
          "id": 560,
          "slug": "performance",
          "name": "Performance",
          "path": "/make/tesla/model-3/2024/performance",
          "status": "current"
        },
        "match": "slug",
        "rows": [
          {
            "key": "entry_price",
            "label": "Price",
            "kind": "number",
            "older": null,
            "newer": {
              "value": 56380,
              "unit": "USD",
              "cycle": null,
              "market": "US",
              "model_year": 2027,
              "price_kind": "price",
              "basis": "msrp_incl_destination",
              "is_estimate": false,
              "variant": {
                "id": 560,
                "slug": "performance",
                "name": "Performance",
                "path": "/make/tesla/model-3/2024/performance"
              }
            },
            "change": {
              "status": "missing_older",
              "delta": null,
              "unit": null,
              "reason": null
            },
            "qualifier": "US, MSRP including destination",
            "text": "Price (US, MSRP including destination): $56,380 (2027 model year) in the Highland. Not on file for the Original."
          }
        ]
      }
    ],
    "only_older": [
      {
        "id": 553,
        "slug": "standard-range",
        "name": "Standard Range RWD",
        "path": "/make/tesla/model-3/2017/standard-range",
        "status": "discontinued"
      },
      {
        "id": 554,
        "slug": "standard-range-plus",
        "name": "Standard Range Plus RWD",
        "path": "/make/tesla/model-3/2017/standard-range-plus",
        "status": "discontinued"
      },
      {
        "id": 555,
        "slug": "mid-range",
        "name": "Mid Range RWD",
        "path": "/make/tesla/model-3/2017/mid-range",
        "status": "discontinued"
      }
    ],
    "only_newer": [
      {
        "id": 557,
        "slug": "standard-rwd",
        "name": "Standard RWD",
        "path": "/make/tesla/model-3/2024/standard-rwd",
        "status": "current"
      }
    ]
  },
  "faq": [
    {
      "q": "What changed between the Tesla Model 3 Original and the Highland?",
      "a": "Comparing US data: the quickest 0–60 mph time went from 3.1 s to 2.9 s; the entry price (MSRP excluding destination) went from $35,000 (2019 model year, launch price) to $36,990 (2026 model year); the longest EPA range went from 358 mi to 363 mi; and the highest top speed went from 162 mph to 163 mph. Trims only in the Original: Standard Range RWD, Standard Range Plus RWD, Mid Range RWD. Trims only in the Highland: Standard RWD."
    },
    {
      "q": "Does the Tesla Model 3 Highland have more range than the Original?",
      "a": "Yes. The longest EPA range on file in the US is 363 mi (Premium RWD [Long Range RWD], 2027 model year) in the Highland vs 358 mi (Long Range AWD, 2023 model year) in the Original."
    },
    {
      "q": "Is the Tesla Model 3 Highland more expensive than the Original?",
      "a": "Yes. The lowest MSRP excluding destination on file in the US is $36,990 (Standard RWD, 2026 model year) in the Highland vs $35,000 (Standard Range RWD, 2019 model year, launch price) in the Original. List prices are as published, not adjusted for inflation."
    }
  ],
  "notes": [
    "List prices are as published, not adjusted for inflation.",
    "Prices and ranges for a version on sale use the trims offered in its two most recent model years."
  ],
  "sources": [
    {
      "url": "https://en.wikipedia.org/wiki/Tesla_Model_3",
      "name": "Wikipedia",
      "fields": [
        "years"
      ]
    }
  ],
  "updated_at": "2026-11-10T17:25:36.033360-06:00"
}
```

Kia EV6 2022 vs 2025 with `?market=EU`: the US default has no older US price (`missing_older`); in the EU both
have `list_incl_vat` EUR prices, so the price is compared:

```json
{"key": "entry_price", "label": "Entry price", "kind": "number",
 "older": {"value": 46990, "unit": "EUR", "market": "EU", "model_year": null, "price_kind": "price", "basis": "list_incl_vat", "variant": {"name": "Standard Range RWD", "...": "..."}},
 "newer": {"value": 44990, "unit": "EUR", "market": "EU", "model_year": null, "price_kind": "price", "basis": "list_incl_vat", "variant": {"name": "Standard Range RWD", "...": "..."}},
 "change": {"status": "decreased", "delta": -2000, "unit": "EUR", "reason": null},
 "qualifier": "EU, list price including VAT",
 "text": "Entry price (EU, list price including VAT): €46,990 (Standard Range RWD) in the First generation vs €44,990 (Standard Range RWD) in the Facelift, €2,000 lower."}
```

### `GET /catalog/changes?market=&limit=&indexable=`

Index of version-change pages (one item per adjacent generation pair), for the Magazine's lead stories and hubs.
Whole-catalog, memoised. Not the same route as the page above: the page needs all four path segments
(`/catalog/changes/tesla/model-3` alone is a 404).

| Param | Meaning |
|---|---|
| `indexable` | `true` (default): indexable pairs only, exactly the `/changes/` URLs in the sitemap. `false`: the others. |
| `market` | Keep pairs whose **default** market (the one the page shows by default) is this one. 400 for an unknown market. |
| `limit` | 1–500; `count` is the total before the limit. |

Order: the newer version's `start_year` descending, then `comparable_facts` descending, then `path`.
Every item is built from the same data as the page's default market: `summary` is the page's `summary`;
`top_rows` are the page's largest comparable changes (at most 3, by relative change), topped up with comparable
rows whose `status` is `unchanged` when fewer than 3 changed. `status` is numeric (`decreased` on a 0–60 time
means quicker): use `text` for the wording. `label` is the plain label, `qualifier` the market/basis/cycle
(`"US, EPA"`). `newer.image` follows the image rule (that generation's own photo or `null`).
Counts on 2026-11-29: 199 pairs, 92 indexable, 27 indexable with default market US (108 / 35 before the
coverage rule; "Most power" on this Model Y pair was 280 hp → 460 hp, a base trim against a Performance).
`top_rows` never include a `partial_data` row; a row compared between matched trims names them in `label`.

```json
{
  "market": "US", "indexable": true, "count": 27,
  "items": [
    {
      "path": "/make/tesla/model-y/changes/2020-vs-2026", "indexable": true,
      "make": {"slug": "tesla", "name": "Tesla", "path": "/make/tesla", "status": "active", "brand_status": "active", "status_date": null},
      "model": {"slug": "tesla-model-y", "name": "Model Y", "path": "/make/tesla/model-y", "status": "current"},
      "display_name": "Tesla Model Y", "relation": "refresh",
      "older": {"slug": "2020", "name": "Original", "years_text": "2020–2025", "start_year": 2020},
      "newer": {"slug": "2026", "name": "Juniper", "years_text": "2026–present", "start_year": 2026, "status": "current",
                "image": {"url": "/pub_assets/car_images/catalog/tesla-model-y-2026.jpg", "source": "press", "alt": "Tesla Model Y (Juniper, 2026), front three-quarter view", "...": "..."},
                "description": "Refresh with full-width light bars, new interior with rear screen and ventilated seats, ..."},
      "market": "US", "comparable_facts": 4,
      "top_rows": [
        {"key": "quickest_0_60", "label": "Quickest 0–60 mph (Performance AWD / Performance)", "qualifier": "", "status": "decreased",
         "older": {"value": 3.5, "unit": "s", "model_year": null, "variant": {"id": 3, "slug": "performance", "name": "Performance AWD", "path": "/make/tesla/model-y/2020/performance"}},
         "newer": {"value": 3.3, "unit": "s", "model_year": null, "variant": {"id": 203, "slug": "performance", "name": "Performance", "path": "/make/tesla/model-y/2026/performance"}},
         "delta": -0.2, "unit": "s",
         "text": "Quickest 0–60 mph (Performance AWD / Performance): 3.5 s in the Original vs 3.3 s in the Juniper, 0.2 s quicker."},
        {"key": "longest_range", "label": "Longest range", "qualifier": "US, EPA", "status": "increased",
         "older": {"value": 337, "unit": "mi", "model_year": 2025, "variant": {"name": "Long Range RWD", "...": "..."}},
         "newer": {"value": 355, "unit": "mi", "model_year": 2027, "variant": {"name": "Premium RWD (Long Range RWD)", "...": "..."}},
         "delta": 18, "unit": "mi",
         "text": "Longest range (US, EPA): 337 mi (Long Range RWD, 2025 model year) in the Original vs 355 mi (Premium RWD [Long Range RWD], 2027 model year) in the Juniper, 18 mi longer."},
        {"key": "top_speed", "label": "Highest top speed (Performance AWD / Performance)", "qualifier": "", "status": "unchanged",
         "...": "...", "delta": 0, "unit": "mph",
         "text": "Highest top speed (Performance AWD / Performance): 155 mph in both the Original and the Juniper."}
      ],
      "summary": [
        "Tesla Model Y Juniper (2026–present) is a refresh of the Original (2020–2025).",
        "Largest changes on file in the US: the 0–60 mph time of the Performance AWD / Performance went from 3.5 s to 3.3 s and the longest EPA range went from 337 mi to 355 mi.",
        "No US price is on file for the Original."
      ],
      "updated_at": "2026-11-11T14:22:53.159647-06:00"
    }
  ]
}
```

### `GET /catalog/price-changes?market=&direction=&limit=`

List-price changes between consecutive model years of the same trim (`services/catalog_prices.py`).
`market` default `US` (400 if unknown), `direction` `down` (default, cuts) or `up` (rises) (400 otherwise),
`limit` 1–100, default 25 (`count` is the total before the limit). Whole-catalog, memoised.

Rule (also in `rule`): models on sale in the market; non-cancelled versions; trims of any status. Per trim, only
its offerings in the market with a model year and a current price that is not a manufacturer estimate (never
`launch_price`), oldest first. Consecutive entries are compared only with the same currency **and** the same
`price_basis`; a pair whose basis or currency changed is skipped, nothing is converted (Tesla Model 3 MY2026
excluding destination vs MY2027 including: skipped). The most recent such pair per trim is kept; then, in the asked
direction, one item per model (largest percentage; ties by amount, then default version first, then trim order);
ranked by percentage. A trim whose most recent pair went the other way is not listed (a price that was cut and
then raised again is a rise, not a cut).

`variant.status` / `still_sold` (`status == "current"`): label `still_sold: false` as "no longer sold".
`generation.is_default: false` means the trim belongs to an earlier version of a car still on sale.
`model.image` is that version's photo, else the default version's. `label` is the car + trim as one name
(`"Lexus RZ 300e FWD"`, the model name is not repeated). `percent` is rounded to 0.1 and signed, `amount` signed.
`skipped_basis_change` / `skipped_currency_change` count trims left out because every recent pair changed
basis/currency. Show `notes`.

US on 2026-11-29: 9 cuts (5 of them trims no longer sold), 11 rises, 7 trims skipped for a basis change
(Tesla Model 3 x4, Rivian R1S and R1T Dual Large, Hyundai Ioniq 5 N).

```json
{
  "market": "US", "direction": "down",
  "rule": "US list-price cuts between consecutive priced model years of the same trim, for cars on sale in the US: same currency and same price basis only, no manufacturer estimates, no launch prices. The most recent such pair per trim; one trim per model (the largest percentage change); ranked by percentage.",
  "count": 9, "skipped_basis_change": 7, "skipped_currency_change": 0,
  "notes": [
    "List prices are as published, not adjusted for inflation.",
    "Each price is compared only with the same trim's price for its previous priced model year, in the same currency and on the same price basis. Trims whose price basis changed between those model years (for example from excluding to including the destination charge) are left out.",
    "Model years with no published price are skipped, so some pairs are more than one model year apart."
  ],
  "items": [
    {
      "rank": 1,
      "model": {"key": "lexus/rz", "slug": "lexus-rz", "name": "RZ", "display_name": "Lexus RZ", "path": "/make/lexus/rz",
                "make": {"slug": "lexus", "name": "Lexus", "path": "/make/lexus"},
                "image": {"url": "https://upload.wikimedia.org/wikipedia/commons/8/81/Lexus_RZ_300e_%28XEBM10%29_IMG_6622.jpg", "credit": "Alexander Migl", "license": "CC BY-SA 4.0", "alt": "Lexus RZ (Original, 2022), front three-quarter view", "...": "..."}},
      "generation": {"slug": "2023", "name": "Original", "path": "/make/lexus/rz/2023", "status": "discontinued", "is_default": false},
      "variant": {"id": 1777, "slug": "rz-300e", "name": "RZ 300e FWD", "path": "/make/lexus/rz/2023/rz-300e", "status": "discontinued"},
      "label": "Lexus RZ 300e FWD",
      "older": {"model_year": 2024, "price": 55150},
      "newer": {"model_year": 2025, "price": 43975},
      "currency": "USD", "basis": "msrp_incl_destination", "basis_text": "US MSRP including destination",
      "change": {"amount": -11175, "percent": -20.3},
      "still_sold": false,
      "text": "Lexus RZ 300e FWD: $55,150 (2024 model year) to $43,975 (2025 model year), $11,175 lower (20.3%); US MSRP including destination. This trim is no longer sold."
    }
  ]
}
```

### `GET /catalog/resolve?kind=&key=`

Maps a legacy URL key to its new path, in one hop. `kind=model` takes the old `/model_detail/{slug}` slug,
`kind=make` the old `/manufacturer/{slug}` slug (`citron`, `mercedes`, `vw`, also the new slug), `kind=variant`
the old `/car_detail/{id}` id. Keys are case-insensitive. `reason`: `legacy` (same entity), `merge` (a
duplicate legacy row/slug folded into this entity, e.g. `polestar-two` → `/make/polestar/polestar-2`), `alias`,
or `current` (not a legacy key, but a current model slug / make slug / variant id). 404 when there is no catalog
page (for example a make whose seed file is not loaded yet): show the legacy page or a 404 with `noindex`.
Recommended edge cache for the redirect itself: `s-maxage=86400, stale-while-revalidate=604800`.

```json
{
  "kind": "model",
  "key": "polestar-two",
  "path": "/make/polestar/polestar-2",
  "entity_type": "model",
  "entity_id": 56,
  "reason": "merge"
}
```

### `GET /catalog/compare/{a}/{b}?market=`

Model vs model, computed once in the backend (`services/catalog_compare.py`); React and the prerenderer only display it.
`a`/`b` are model `slug`s in either order; legacy slugs resolve through `url_redirects` (`polestar-two`). The
response `path` is canonical: `/compare/{slugA}-vs-{slugB}`, slugs alphabetical. Redirect (301) when the URL
differs from `path`. `?market=` switches rows, summary and FAQ inside the page; it is never part of the canonical
URL or of any link. 404 for an unknown model or the same model twice; 400 for a market not in `markets`.

- **Sides.** Each model is represented by the trims of its default (current) version that are on sale (else
  upcoming, else any not cancelled). `a`/`b` carry `name` (display name, make included), `make`, `model`,
  `generation` (with `image` and `description`), `market_status` (the model's status in `market`) and `on_sale_in`.
- **Rows** use the version-change rules (`services/catalog_changes.py`): two values are compared only inside one
  group (price = market + currency + basis, range = market + unit + cycle, battery = basis), never converted.
  Row keys: `entry_price`, `longest_range`, `largest_battery`, `most_power`, `quickest_0_60`, `quickest_0_100`,
  `top_speed`, `fastest_dc`, `connector`, `drivetrains`, `seats`, `trims` (count of current trims on file, all
  markets, informational), `model_years` (only when both sides have them). Each side: `value, unit, cycle,
  market, model_year, price_kind, basis, is_estimate, variant`. `compare.status`: `a_higher | b_higher | equal |
  not_comparable | missing_a | missing_b` for numbers (`delta` = b minus a, in `unit`), `equal | different` for
  sets (`only_a`/`only_b` list the differences), `info` for model years. `compare.basis_unknown`: a battery
  row where neither side states gross/usable (delta shown with the caveat, not counted as comparable).
  Number rows carry `coverage: {"a": {"on_file", "of"}, "b": {...}}` (same meaning as on the version-change
  page; prices and ranges for a version on sale use the trims offered in its two most recent model years, and
  the page then adds that sentence to `notes`). Two models' trims are never matched, so a number row is compared only when its figure is on file for
  every trim considered on both sides; otherwise `compare.status` is `partial_data`: both values shown with their
  trims, `compare.extreme` `highest | lowest`, `reason` "On file for 1 of 3 trims of the BMW i4, so the lowest
  is not compared.", no delta, no highlight, not counted toward `comparable_facts`, never in `summary` or `faq`.
  `highlight` (`a`/`b`/`null`) only on comparable rows with a clear direction: lower entry price, longer range,
  higher DC peak, quicker 0–60 / 0–100. `qualifier` is what holds for both sides (`US, MSRP excluding destination`).
  `text` is the row as one sentence.
- **`indexable`** and the default market come from the pair index (below). `quality`: `default_market` (US
  when both have US offerings, else the market with most comparable facts), `comparable_facts` (in the default
  market), `has_price`/`has_range` (both sides show one there), `source` (`pinned | twin | successor | same_make |
  rival`, `null` = not a selected pair), `reason` (why it is or is not indexable), `min_for_indexing`,
  `comparable_facts_shown` (for the market shown).
- **`relation`**: `{"kind": "twin" | "successor" | "same_make", "newer": slug of the successor or null}` or `null`.
- **`summary`**: what the two are (twins / successor / same make / body styles), whether each is on sale in the
  market, up to three comparable figures ("Figures on file for the US, A vs B: ..."), then a plain sentence for a
  missing or not comparable price or range. No verdict.
- **`faq`**: only questions the data answers: which is cheaper (only when currency and basis match), which has
  more range, which charges faster (DC peak), which is quicker 0–60 (or 0–100), where each is on sale.
- **`more`**: `{a: [], b: []}`, up to 6 other indexable pairs per model, only on indexable pages.
  **`lists`**: up to 6 indexable lists either model is shown in, with `a_rank`/`b_rank`.
- **`notes`**: footer lines (prices as published; excl.-destination prices cost more; DC peak is not a charging
  time; estimates; which trims and market the figures come from).

```json
{
  "path": "/compare/tesla-model-3-vs-tesla-model-y",
  "key": "tesla-model-3-vs-tesla-model-y",
  "indexable": true,
  "quality": {"default_market": "US", "comparable_facts": 3, "has_price": true, "has_range": true, "source": "same_make", "reason": "3 comparable figures in the US data", "min_for_indexing": 3, "comparable_facts_shown": 3},
  "relation": {"kind": "same_make", "newer": null},
  "a": {"name": "Tesla Model 3", "make": {"slug": "tesla", "name": "Tesla", "path": "/make/tesla", "status": "active", "brand_status": "active", "status_date": null}, "model": {"slug": "tesla-model-3", "name": "Model 3", "path": "/make/tesla/model-3", "status": "current", "body_style": "sedan", "years": {"start": 2017, "end": null}, "official_url": "https://www.tesla.com/model3"}, "generation": {"slug": "2024", "name": "Highland", "path": "/make/tesla/model-3/2024", "years": "2024–present", "status": "current", "image": {"url": "/pub_assets/car_images/tes_m3_std_range.png", "...": "..."}, "description": "..."}, "market_status": "current", "on_sale_in": ["US"]},
  "b": {"name": "Tesla Model Y", "...": "same shape as a"},
  "market": "US",
  "markets": ["US"],
  "summary": [
    "Both are Tesla models: the Tesla Model 3 is a sedan and the Tesla Model Y is an SUV.",
    "Both are on sale in the US.",
    "Figures on file for the US, Tesla Model 3 vs Tesla Model Y: entry price $36,990 vs $39,990 (MSRP excluding destination); longest EPA range 363 mi vs 355 mi; quickest 0–60 mph 2.9 s vs 3.3 s."
  ],
  "rows": [
    {"key": "entry_price", "label": "Entry price", "kind": "number", "qualifier": "US, MSRP excluding destination", "a": {"value": 36990, "unit": "USD", "cycle": null, "market": "US", "model_year": 2026, "price_kind": "price", "basis": "msrp_excl_destination", "is_estimate": false, "variant": {"slug": "standard-rwd", "name": "Standard RWD", "...": "..."}}, "b": {"value": 39990, "unit": "USD", "cycle": null, "market": "US", "model_year": 2026, "price_kind": "price", "basis": "msrp_excl_destination", "is_estimate": false, "variant": {"slug": "standard-rwd", "name": "Standard RWD", "...": "..."}}, "compare": {"status": "b_higher", "delta": 3000, "unit": "USD", "reason": null}, "coverage": {"a": {"on_file": 4, "of": 4}, "b": {"on_file": 5, "of": 5}}, "highlight": "a", "text": "Entry price (US, MSRP excluding destination): $36,990 (Standard RWD, 2026 model year) for the Tesla Model 3 vs $39,990 (Standard RWD, 2026 model year) for the Tesla Model Y, $3,000 higher for the Tesla Model Y."},
    {"key": "longest_range", "label": "Longest range", "kind": "number", "qualifier": "US, EPA", "a": {"value": 363, "unit": "mi", "cycle": "EPA", "market": "US", "model_year": 2027, "price_kind": null, "basis": null, "is_estimate": false, "variant": {"slug": "premium-rwd", "name": "Premium RWD (Long Range RWD)", "...": "..."}}, "b": {"value": 355, "unit": "mi", "cycle": "EPA", "market": "US", "model_year": 2027, "price_kind": null, "basis": null, "is_estimate": false, "variant": {"slug": "premium-rwd", "name": "Premium RWD (Long Range RWD)", "...": "..."}}, "compare": {"status": "a_higher", "delta": -8, "unit": "mi", "reason": null}, "highlight": "a", "text": "Longest range (US, EPA): 363 mi (Premium RWD [Long Range RWD], 2027 model year) for the Tesla Model 3 vs 355 mi (Premium RWD [Long Range RWD], 2027 model year) for the Tesla Model Y, 8 mi shorter for the Tesla Model Y."},
    {"key": "quickest_0_60", "compare": {"status": "b_higher", "delta": 0.4, "unit": "s", "reason": null}, "highlight": "a", "text": "Quickest 0–60 mph: 2.9 s (Performance) for the Tesla Model 3 vs 3.3 s (Performance) for the Tesla Model Y, 0.4 s slower for the Tesla Model Y.", "...": "..."},
    {"key": "fastest_dc", "compare": {"status": "partial_data", "delta": null, "unit": null, "reason": "On file for 3 of 5 trims of the Tesla Model 3 and 3 of 5 trims of the Tesla Model Y, so the highest is not compared.", "extreme": "highest"}, "coverage": {"a": {"on_file": 3, "of": 5}, "b": {"on_file": 3, "of": 5}}, "highlight": null, "text": "Fastest DC charging peak: the highest on file is 250 kW (Premium RWD [Long Range RWD]) for the Tesla Model 3 and 250 kW (Premium RWD [Long Range RWD]) for the Tesla Model Y. On file for 3 of 5 trims of the Tesla Model 3 and 3 of 5 trims of the Tesla Model Y, so the highest is not compared.", "...": "..."},
    {"key": "connector", "compare": {"status": "equal", "delta": null, "unit": null, "reason": null}, "highlight": null, "text": "Charging connector (US): NACS for both.", "...": "..."}
  ],
  "faq": [
    {"q": "Which is cheaper, the Tesla Model 3 or the Tesla Model Y?", "a": "The Tesla Model 3 has the lower entry price on file in the US: $36,990 (Standard RWD, 2026 model year) vs $39,990 (Standard RWD, 2026 model year) for the Tesla Model Y, both MSRP excluding destination. List prices are as published, not adjusted for inflation. Destination charges are extra."},
    {"q": "Which has more range, the Tesla Model 3 or the Tesla Model Y?", "a": "The Tesla Model 3 has the longer EPA range on file in the US: 363 mi (Premium RWD [Long Range RWD], 2027 model year) vs 355 mi (Premium RWD [Long Range RWD], 2027 model year) for the Tesla Model Y. Ranges are rated EPA figures as published; ..."},
    {"q": "Which is quicker from 0 to 60 mph, the Tesla Model 3 or the Tesla Model Y?", "a": "The Tesla Model 3 has the quicker published 0–60 mph time: 2.9 s (Performance) vs 3.3 s (Performance) for the Tesla Model Y."},
    {"q": "Where are the Tesla Model 3 and the Tesla Model Y on sale?", "a": "In our data, both are on sale in the US."}
  ],
  "more": {"a": [{"path": "/compare/bmw-i4-vs-tesla-model-3", "key": "bmw-i4-vs-tesla-model-3", "name": "BMW i4 vs Tesla Model 3", "other": {"slug": "bmw-i4", "name": "BMW i4", "path": "/make/bmw/i4"}}, "..."], "b": ["..."]},
  "lists": [
    {"key": "cheapest-evs", "title": "Cheapest Electric Cars", "path": "/best/cheapest-evs", "market": "US", "count": 12, "a_rank": 11, "b_rank": null},
    {"key": "longest-range-evs", "title": "Longest Range Electric Cars", "path": "/best/longest-range-evs", "market": "US", "count": 12, "a_rank": 12, "b_rank": null}
  ],
  "notes": [
    "List prices are as published, not adjusted for inflation.",
    "Prices marked \"excluding destination\" cost more than shown: the destination charge is extra.",
    "DC charging figures are the peak power as published, not a charging time.",
    "Each model is represented by the trims of its current version on sale; prices, ranges and connectors are those on file for the US.",
    "Prices and ranges for a version on sale use the trims offered in its two most recent model years."
  ],
  "sources": [
    {"url": "https://en.wikipedia.org/wiki/Tesla_Model_3", "name": "Wikipedia: Tesla Model 3", "fields": ["years"]},
    "..."
  ],
  "updated_at": "2026-11-11T14:22:53.159647-06:00"
}
```

Unselected pair (still answers, never linked, not in the sitemap):
`GET /catalog/compare/byd-seagull/tesla-model-3` → `"path": "/compare/byd-seagull-vs-tesla-model-3", "indexable": false,
"quality": {"default_market": "US", "comparable_facts": 1, "has_price": false, "has_range": false, "source": null,
"reason": "not a selected pair", ...}, "more": {"a": [], "b": []}`.

Frontend consumers (eeveecars, branch `compare-lists`): `src/pages/ComparePage.tsx` +
`src/components/catalog/CompareTable.tsx` (React), `buildComparePage` in `api/prerender.js` (crawler HTML, `noindex`
when `indexable` is false, 301 to `path`); `/compare` hub = `CompareIndexPage.tsx` / `buildCompareIndexPage`
(`/catalog/compare-pairs?indexable=true`); `/best` hub = `BestIndexPage.tsx` / `buildBestIndexPage` (`/catalog/lists`,
indexable only); lists = `BestPage.tsx` / `buildBestPage`; model-page card = `AlternativesCard.tsx` and the crawler
sections from `alternativesHtml`. They only display these fields; nothing is recomputed in the frontend.

#### The pair index (which pairs are indexable)

Built from the whole catalog, deterministic (every step sorted), cached per process per data version.
Constants at the top of `services/catalog_compare.py`. Sources in priority order:

1. **Pinned**: `routers/seo.py` `COMPARE_PAIRS` (the single list, canonical slug order). Indexable whenever both
   models exist and are not cancelled (exempt from the facts rule).
2. **Relations** (`model_relations`): twins (two-way rows deduplicated; both on sale), then successors (successor
   on sale, predecessor current or discontinued).
3. **Same make, different body style**: at most `SAME_MAKE_PER_MODEL = 2` per model, nearest entry price first
   (first market of US, EU, UK, CN where both have a price in its currency).
4. **Rivals** per market (US, EU, UK, CN): same body style, different make, same currency, entry prices within a
   ratio of `RIVAL_PRICE_RATIO = 1.3`, both with a range on the market's main cycle; each model's
   `RIVALS_PER_MODEL = 3` nearest by price. Ordered by market (US first), then price closeness.

Generated pairs need both models on sale (current), not commercial, brand not defunct, default version not
cancelled. A selected pair is **indexable** when, in its default market, it has at least 3 comparable numeric
rows and both sides show a price and a range, and it is among the first `MAX_INDEXED_PAIRS = 300` pairs (in the
order above) that pass. A `partial_data` row (a figure on file for only some trims) is not a comparable row.
Real data (2026-11-29): 507 selected (pinned 10, twin 43, successor 21, same make 108, rival 325), 300 indexable
(10, 16, 5, 62, 207); 26 pass the rule but fall beyond the cap (all rivals). Before the coverage rule: 300
indexable (10, 18, 8, 79, 185), 104 beyond the cap.

### `GET /catalog/compare-pairs?model=&indexable=`

Every selected pair in priority order. `model` (a slug, legacy slugs resolved) keeps the pairs including it;
`indexable=true|false` filters. `market` is the default market, `selected_market` the market a rival or
same-make pair was chosen in. `by_source` counts the whole index (not the filtered list).

```json
{
  "count": 6,
  "cap": 300,
  "indexed": 300,
  "by_source": {"pinned": {"selected": 10, "indexable": 10}, "twin": {"selected": 43, "indexable": 16}, "successor": {"selected": 21, "indexable": 5}, "same_make": {"selected": 108, "indexable": 62}, "rival": {"selected": 325, "indexable": 207}},
  "pairs": [
    {"path": "/compare/bmw-i4-vs-tesla-model-3", "key": "bmw-i4-vs-tesla-model-3", "name": "BMW i4 vs Tesla Model 3", "a": {"slug": "bmw-i4", "name": "BMW i4", "path": "/make/bmw/i4", "make": {"slug": "bmw", "name": "BMW"}}, "b": {"slug": "tesla-model-3", "name": "Tesla Model 3", "path": "/make/tesla/model-3", "make": {"slug": "tesla", "name": "Tesla"}}, "source": "pinned", "market": "US", "selected_market": null, "comparable_facts": 2, "indexable": true, "reason": "pinned pair"},
    {"path": "/compare/hyundai-ioniq-6-vs-tesla-model-3", "key": "hyundai-ioniq-6-vs-tesla-model-3", "name": "Hyundai Ioniq 6 vs Tesla Model 3", "a": {"slug": "hyundai-ioniq-6", "name": "Hyundai Ioniq 6", "path": "/make/hyundai/ioniq-6", "make": {"slug": "hyundai", "name": "Hyundai"}}, "b": {"slug": "tesla-model-3", "name": "Tesla Model 3", "path": "/make/tesla/model-3", "make": {"slug": "tesla", "name": "Tesla"}}, "source": "pinned", "market": "US", "selected_market": null, "comparable_facts": 0, "indexable": true, "reason": "pinned pair"},
    "..."
  ]
}
```

### `GET /catalog/models/{make}/{model}/alternatives?market=`

Separate from the model endpoint so that one stays a single-model load. `markets`: where the model is on sale
(else where it has offerings), in preference order; the default `market` is the first with a price or range on
file. `alternatives` (max 6): other models of the same body style on sale in `market` with a lowest published
price within a ratio of 1.3 (by the main-cycle range when the model has no price there), closest first; each with
`card`, `price`, `range`, `compare_path` (only when that pair is indexable) and `relation` (`twin`, `successor`,
`predecessor`, `same_make` or `null`). `rule` states the rule with its numbers (show it). `compare` (max 6): the
model's indexable pairs. `lists` (max 5): indexable lists it is shown in, with `rank` and `count`.
400 for a `market` not in `markets`.

```json
{
  "model": {"slug": "tesla-model-3", "name": "Tesla Model 3", "path": "/make/tesla/model-3"},
  "market": "US",
  "markets": ["US"],
  "rule": "Other sedans on sale in the US with a lowest published price from $29,524 to $49,894, closest in price first. The Tesla Model 3 starts at $38,380 on file (MSRP including destination, 2027 model year).",
  "alternatives": [
    {"card": {"slug": "mercedes-benz-cla-electric", "name": "CLA Electric", "path": "/make/mercedes-benz/cla-electric", "...": "model card, headline market = market"}, "price": {"value": 47950, "currency": "USD", "basis": "msrp_excl_destination", "market": "US", "model_year": 2027, "is_estimate": false, "variant": {"slug": "250-plus", "name": "CLA 250+", "...": "..."}}, "range": {"value": 374, "unit": "mi", "cycle": "EPA", "market": "US", "model_year": 2027, "is_estimate": false, "variant": {"slug": "250-plus", "name": "CLA 250+", "...": "..."}}, "compare_path": "/compare/mercedes-benz-cla-electric-vs-tesla-model-3", "relation": null},
    "..."
  ],
  "compare": [
    {"path": "/compare/bmw-i4-vs-tesla-model-3", "key": "bmw-i4-vs-tesla-model-3", "name": "BMW i4 vs Tesla Model 3", "source": "pinned", "other": {"slug": "bmw-i4", "name": "BMW i4", "path": "/make/bmw/i4"}},
    {"path": "/compare/hyundai-ioniq-6-vs-tesla-model-3", "key": "hyundai-ioniq-6-vs-tesla-model-3", "name": "Hyundai Ioniq 6 vs Tesla Model 3", "source": "pinned", "other": {"slug": "hyundai-ioniq-6", "name": "Hyundai Ioniq 6", "path": "/make/hyundai/ioniq-6"}},
    "..."
  ],
  "lists": [
    {"key": "cheapest-evs", "title": "Cheapest Electric Cars", "path": "/best/cheapest-evs", "rank": 11, "count": 12, "market": "US"},
    {"key": "longest-range-evs", "title": "Longest Range Electric Cars", "path": "/best/longest-range-evs", "rank": 12, "count": 12, "market": "US"},
    "..."
  ]
}
```

### `GET /catalog/lists`

The registry of generated lists (`services/catalog_lists.py`, `LISTS`, max `MAX_LISTS = 30`). Each entry:
`key, path, title, h1, blurb, market (US | UK | EU | CN | null), metric (price_asc | range_desc | accel_asc |
dc_desc | markets_desc), rule, count (items shown), ranked (all that qualify), indexable, reason, related`.

```json
{
  "count": 26,
  "indexable": 20,
  "max": 30,
  "lists": [
    {"key": "evs-under-40k", "path": "/best/evs-under-40k", "title": "EVs Under $40,000, Ranked by Range", "h1": "Electric cars under $40,000, longest range first", "blurb": "Every electric car on sale in the US with a published price under $40,000, ranked by EPA range, longest first.", "market": "US", "metric": "range_desc", "rule": "Cars on sale in the US with a published price under $40,000, ranked by EPA range, longest first.", "count": 12, "ranked": 14, "indexable": false, "reason": "Top 10 overlaps cheapest-evs by 70%; 70% or more is too close.", "related": [{"key": "cheapest-evs", "path": "/best/cheapest-evs", "title": "Cheapest Electric Cars"}, {"key": "longest-range-evs", "path": "/best/longest-range-evs", "title": "Longest Range Electric Cars"}, {"key": "fastest-evs", "path": "/best/fastest-evs", "title": "Fastest Electric Cars (0-60 mph)"}, {"key": "3-row-evs", "path": "/best/3-row-evs", "title": "Best 3-Row Electric SUVs (6+ Seats)"}]},
    {"key": "cheapest-evs-uk", "path": "/best/cheapest-evs-uk", "title": "Cheapest Electric Cars in the UK", "h1": "Cheapest electric cars in the UK", "blurb": "Every electric car on sale in the UK, ranked by its lowest published list price, cheapest first.", "market": "UK", "metric": "price_asc", "rule": "Cars on sale in the UK, ranked by lowest current published price in GBP, cheapest first (launch-only and estimated prices are left out).", "count": 15, "ranked": 84, "indexable": true, "reason": "84 ranked.", "related": [{"key": "evs-under-30k-uk", "path": "/best/evs-under-30k-uk", "title": "EVs Under £30,000 in the UK, Ranked by Range"}, {"key": "longest-range-evs-uk", "path": "/best/longest-range-evs-uk", "title": "Longest Range Electric Cars in the UK"}, {"key": "7-seat-evs-uk", "path": "/best/7-seat-evs-uk", "title": "7-Seat Electric Cars in the UK"}, {"key": "cheapest-electric-suvs-uk", "path": "/best/cheapest-electric-suvs-uk", "title": "Cheapest Electric SUVs in the UK"}]},
    "..."
  ]
}
```

Real data (2026-11-12): 26 lists, 20 indexable. Not indexable: `evs-under-40k`, `300-mile-range-evs`,
`cheapest-electric-suvs`, `evs-with-nacs` (top 10 overlaps `cheapest-evs` by 70–90%), `electric-trucks`
(5 pickups on sale with an EPA range), `evs-under-30k` (3 ranked).

### `GET /catalog/best/{key}?limit=`

Any registry key. The 7 original keys keep their URLs and meaning, except two re-rankings so no two lists are
identical: `evs-under-40k` now ranks by EPA range (longest first) under the ceiling, `300-mile-range-evs` ranks
cheapest first. `limit` is capped at 25 (no pagination); default is the list's own limit (12 or 15; 25 for
`evs-not-sold-in-us`).

Rules: one market per list (US lists have no suffix; `-uk`, `-europe`, `-china`; ceilings in local currency;
`evs-not-sold-in-us` has `market: null`). A model qualifies only when on sale in that market, not commercial,
brand not defunct; figures come from the current trims of its default version sold there. **Price**: lowest
current published price in the market's currency, newest model year per trim; launch-only and estimated prices
are left out; US lists rank incl.- and excl.-destination MSRPs together and label each (`basis`, `qualifier`).
No price-ranked Europe lists (the country behind an EU price is not recorded). **Range**: the market's main cycle
only (US EPA mi; EU/UK WLTP km; CN CLTC km). **Acceleration**: 0–60 mph in the US, 0–100 km/h elsewhere.
**Charging**: highest published DC peak. Cars without the ranking figure are counted in `excluded`, never ranked
last; `excluded.unknown` lists cars a filter could not be checked for (no price for a ceiling, no seat count, ...).
`electric-trucks` keeps its old behaviour of listing upcoming pickups after the ranked ones (`status: upcoming`,
figures are manufacturer estimates).

Gates (`indexable`): at least 6 ranked; a price-ceiling list must differ from the next lower ceiling (same
market, metric and other filters) by at least 3 models; a list whose top 10 overlaps an indexable
higher-priority list (earlier in the registry) in the same market by 70% or more is not indexable.

Fields kept: `key, title, market, metric (price | range | accel | dc | markets: the old short form), items
[{model (card), value, unit, variant, rank}], count`. Added: `path, h1, blurb, ranking (the registry metric),
rule, ranked, excluded {count, reason, unknown[]}, indexable, reason, related [{key, path, title, market}],
notes[]`, and per item `name, status, display ("363 mi"), qualifier ("EPA, 2027 model year"), basis, cycle,
model_year, is_estimate` (`label` on acceleration items, `markets` on `evs-not-sold-in-us`).

```json
{
  "key": "evs-under-40k",
  "path": "/best/evs-under-40k",
  "title": "EVs Under $40,000, Ranked by Range",
  "h1": "Electric cars under $40,000, longest range first",
  "blurb": "Every electric car on sale in the US with a published price under $40,000, ranked by EPA range, longest first.",
  "market": "US",
  "metric": "range",
  "ranking": "range_desc",
  "rule": "Cars on sale in the US with a published price under $40,000, ranked by EPA range, longest first.",
  "items": [
    {"model": {"slug": "tesla-model-3", "path": "/make/tesla/model-3", "name": "Model 3", "...": "the full model card (as before), headline market = the list market"}, "value": 363, "unit": "mi", "variant": {"id": 558, "slug": "premium-rwd", "name": "Premium RWD (Long Range RWD)", "path": "/make/tesla/model-3/2024/premium-rwd"}, "status": "current", "rank": 1, "name": "Tesla Model 3", "display": "363 mi", "qualifier": "EPA, 2027 model year", "basis": null, "cycle": "EPA", "model_year": 2027, "is_estimate": false},
    "..."
  ],
  "count": 12,
  "ranked": 14,
  "excluded": {"count": 0, "reason": null, "unknown": ["17 cars on sale in the US have no published price, so we can't tell whether they are under $40,000."]},
  "indexable": false,
  "reason": "Top 10 overlaps cheapest-evs by 70%; 70% or more is too close.",
  "related": [
    {"key": "cheapest-evs", "path": "/best/cheapest-evs", "title": "Cheapest Electric Cars", "market": "US"},
    {"key": "longest-range-evs", "path": "/best/longest-range-evs", "title": "Longest Range Electric Cars", "market": "US"},
    "..."
  ],
  "notes": [
    "Prices are list prices as published, before taxes, fees and incentives; each is labelled with its basis.",
    "Prices marked \"excluding destination\" cost more than shown: the destination charge is extra.",
    "Ranges are rated EPA figures as published; real-world range is usually lower in cold weather and at highway speed.",
    "Figures come from the trims of each model's current version sold in the US."
  ]
}
```

### `GET /catalog/sitemap.xml`

Canonical URLs only: static pages (no `/marketplace`), `/make`, every make (defunct included), every model,
every non-default generation, every variant, every **indexable** version-change page
(`/make/{make}/{model}/changes/{older}-vs-{newer}`, priority 0.6, `lastmod` = newest change of the two
generations and their variants), the `/compare` and `/best` hubs (0.7), every **indexable** comparison pair
(`/compare/{a}-vs-{b}`, 0.6, `lastmod` = newest change of the two models, their default versions and those
versions' trims) and every **indexable** list (`/best/{key}`, 0.8, no `lastmod`). Non-indexable pages are never
listed. `lastmod` = newest change of the entity and its children; static pages and hubs have none. Real data
(2026-11-12): 3,632 URLs (was 3,327: +300 pairs and 20 lists, -10 old pair entries and 7 old list entries, +2 hubs). The frontend's `/sitemap.xml` (`api/sitemap.js`) already proxies the backend `/sitemap.xml`, which serves this catalog sitemap once the catalog is migrated; `api/sitemap.js` no longer adds `/best` URLs of its own.

```xml
<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url>
    <loc>https://www.evlineup.org/</loc>
    <priority>1.0</priority>
  </url>
  <url>
    <loc>https://www.evlineup.org/about</loc>
    <priority>0.6</priority>
  </url>
  <url>
    <loc>https://www.evlineup.org/people</loc>
    <priority>0.6</priority>
  </url>
  <url>
    <loc>https://www.evlineup.org/advertise</loc>
    <priority>0.6</priority>
  </url>
  <url>
    <loc>https://www.evlineup.org/privacy</loc>
  ...
</urlset>
```

## Running it locally

See `_catalog_work/handover/backend.md` (start Postgres on 54329, `scripts/catalog/reset_local.sh`, then
`uvicorn main:app --port 8011` with `DATABASE_URL`, `SUPABASE_DATABASE_URL` and `USE_LOCAL_DB=false` set).
