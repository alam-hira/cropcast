# Data sources

All data is fetched at runtime from FAOSTAT bulk downloads and cached outside the
repository. **No data file is ever committed.** This document is the authoritative,
human-readable record of *what* is fetched, *from where*, *under what licence*, and
*when it was verified*. The `fetch` module records the same URL/size/date plus a
SHA-256 checksum into a machine-readable metadata file in the cache at download time
(build step 3); the concrete checksums are copied back here after the first real run
(`make smoke`, build step 11).

## Verification record

- **Licence terms verified on:** 2026-07-14 (build plan) and re-verified 2026-07-15
  (build step 1) at the FAO Statistical Database Terms of Use page:
  <https://www.fao.org/contact-us/terms/db-terms-of-use/en/>
- **Bulk URLs, file sizes, and update dates verified on:** 2026-07-15, from FAOSTAT's
  own bulk-download manifest: <https://bulks-faostat.fao.org/production/datasets_E.json>
- **Access date used in citations:** 15 July 2026

### FAOSTAT licensing (quoted from the terms page, 2026-07-15)

> "all datasets disseminated through FAO corporate statistical databases … are
> licensed under the Creative Commons Attribution-4.0 International licence (CC BY 4.0)"

Third-party exception clause (verbatim):

> "FAO corporate statistical databases may include data provided by third parties which
> may not be redistributed or reused without the consent of the original data provider …
> It is your responsibility to determine if a particular dataset is fully or partially
> owned by third parties and/or whether additional restrictions may apply."

Mandated attribution format (verbatim):

> "FAO. [YYYY (year of last update)]. [Name of database: Name of dataset OR Name of
> database]. [Accessed on [DD Month YYYY]]. [URL] Licence: CC-BY-4.0."

The per-domain third-party determination required by that clause is done below. The
terms page contains **no** clause singling out trade data, UNSD/UN Comtrade, or Eurostat
for different terms.

---

## Domain 1 — Target: Trade in Crops and Livestock Products

| Field | Value |
|---|---|
| FAOSTAT domain code | `TCL` |
| Dataset name | Trade: Crops and livestock products |
| Element used | **Export value** (unit: 1000 US$) — verified spelling (lower-case v) |
| Aggregate item used | **Crops and livestock products** (item code `1882`) — the FAOSTAT total-agriculture aggregate for this domain; discovered in step 11 (see docs/DECISIONS.md) |
| Domain page | <https://www.fao.org/faostat/en/#data/TCL> |
| Bulk download (All Data, Normalized) | `https://bulks-faostat.fao.org/production/Trade_CropsLivestock_E_All_Data_(Normalized).zip` |
| File size (manifest) | 271305 KB (~265 MB); fetched 277,815,777 bytes |
| Rows (manifest) | 17,270,631 |
| Last updated (manifest `DateUpdate`) | 2025-12-23 |
| SHA-256 (fetched 2026-07-15) | `0598c7ac2ee797fc411ab50e396e9fd5b75f4094b7b539f6c16ea19da0eb94ef` |
| Licence | CC BY 4.0 |

**Third-party check.** FAOSTAT's description states the trade data "is mainly provided
by UNSD, Eurostat, and other national authorities" and is then "collected, processed and
disseminated by FAO" (IMTS methodology: outlier checks, mirror/partner data for
non-reporters, food-aid additions). UNSD and Eurostat are therefore *upstream sources* of
a value-added FAO product, not co-owners imposing a redistribution restriction. FAOSTAT
publishes the whole TCL domain under CC BY 4.0, and its dataset metadata flags **no**
dataset-specific restriction. Independently confirmed as CC BY 4.0 (web verification,
2026-07-15). **Result: passes — CC BY 4.0, no third-party restriction.** The provenance
is documented here for transparency (see also `docs/DECISIONS.md`, 2026-07-15).

---

## Domain 2 — Covariate: Production Indices

| Field | Value |
|---|---|
| FAOSTAT domain code | `QI` |
| Dataset name | Production: Production Indices |
| Element used | Gross Production Index Number (2014–2016 = 100; scale-free by design) |
| Domain page | <https://www.fao.org/faostat/en/#data/QI> |
| Bulk download (All Data, Normalized) | `https://bulks-faostat.fao.org/production/Production_Indices_E_All_Data_(Normalized).zip` |
| File size (manifest) | 15789 KB (~15 MB) |
| Last updated (manifest `DateUpdate`) | 2026-05-11 |
| SHA-256 | *recorded at first real fetch (step 11)* |
| Licence | CC BY 4.0 |

**Third-party check.** FAO-computed indices ("The FAO indices of agricultural
production…"), produced entirely by FAO from FAO production data. No third-party
ownership stated in the metadata. **Result: passes — CC BY 4.0, no third-party
restriction.**

---

## Domain 3 — Covariate: Pesticides Use

| Field | Value |
|---|---|
| FAOSTAT domain code | `RP` |
| Dataset name | Land, Inputs and Sustainability: Pesticides Use |
| Item / element used | Pesticides (total), element Agricultural Use |
| Domain page | <https://www.fao.org/faostat/en/#data/RP> |
| Bulk download (All Data, Normalized) | `https://bulks-faostat.fao.org/production/Inputs_Pesticides_Use_E_All_Data_(Normalized).zip` |
| File size (manifest) | 753 KB (~0.7 MB) |
| Last updated (manifest `DateUpdate`) | 2025-07-15 |
| SHA-256 | *recorded at first real fetch (step 11)* |
| Licence | CC BY 4.0 |

**Third-party check.** "The FAOSTAT Pesticides Use domain contains statistics…"
compiled and disseminated by FAO. No third-party ownership stated in the metadata.
**Result: passes — CC BY 4.0, no third-party restriction.**

---

## FAO-mandated attribution lines

These exact lines appear in `NOTICE` and are reproduced in the generated report. Years
are each domain's year of last update; the access date is the verification date above.

- FAO. 2025. FAOSTAT: Trade: Crops and livestock products. Accessed on 15 July 2026. https://bulks-faostat.fao.org/production/Trade_CropsLivestock_E_All_Data_(Normalized).zip Licence: CC-BY-4.0.
- FAO. 2026. FAOSTAT: Production: Production Indices. Accessed on 15 July 2026. https://bulks-faostat.fao.org/production/Production_Indices_E_All_Data_(Normalized).zip Licence: CC-BY-4.0.
- FAO. 2025. FAOSTAT: Land, Inputs and Sustainability: Pesticides Use. Accessed on 15 July 2026. https://bulks-faostat.fao.org/production/Inputs_Pesticides_Use_E_All_Data_(Normalized).zip Licence: CC-BY-4.0.
