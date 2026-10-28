# Project summary and Materials & Methods writing guide

Generated 2026-10-28. Covers the work held in the assistant's session context; the
earliest portion of the project was compacted and is summarised more coarsely.

---

# PART 1 — What has been done

## 1.1 Data assets

**Satellite index**
- Peak GCVI, `GCVI = (NIR / GREEN) - 1`, per-pixel **maximum** over the kharif window.
- Sensors: NASA HLS `HLSL30/v002` (NIR = B5, GREEN = B3) and `HLSS30/v002` (NIR = B8,
  GREEN = B3), merged.
- Cloud mask: `Fmask.bitwiseAnd(14).eq(0)` — removes bits 1–3 (cloud shadow, adjacent
  cloud, cloud). **Leaves cirrus (bit 0) and snow/ice (bit 4) unmasked.**
- Projection EPSG:4326. Export `maxPixels = 1e13`.
- Resolutions in use:
  - **500 m** — 12 crop years, 2013–2024, all states.
  - **300 m** — 2023 only, 27 states. The primary analysis set.
  - **10 m** — Madhya Pradesh only, Jordi-masked, tiled Drive export (6 tiles, 32768²).
    **No true 10 m raw exists.** Files named `*_10m.tif` in `data/gcvi/` root are
    actually 299 m (capped `getDownloadURL` downloads) — do not use them as 10 m.
- Compositing window: earlier exports recorded as **May 1 – Nov 30**; the 2023 GEE
  script as pasted uses **Jul 1 – Oct 30**. Which produced the 300 m set is
  **unresolved**. Verified empirically that raw, v1 and v2 300 m rasters carry
  bit-identical GCVI on every shared pixel, so they are mutually comparable whatever
  the window was.
- GCVI values are **not truncated** at any stage. Observed maxima reach 1288
  (Punjab raw). Clipping or winsorising changes district-level correlations by < 0.02.
- Nodata is encoded as **-inf**, not NaN. Code must test `np.isfinite`, not `np.isnan`.

**Crop masks**
- `raw` — no mask.
- `esri` — ESRI Global LULC 10 m time series, class 5 (crops), annual `mode()`.
- `jordi` (v1) — `projects/gsvgroundlabel/assets/india_crop_states_alpha/crop_map_<State>`,
  selected with `.eq(2)`. Single national model.
- `jordi_20models` — regional-model variant. **Dropped from reporting** by decision;
  the single national model is the default.
- `jordi v2` — `india_crop_states_alpha_v2`, same `.eq(2)`.
- Legume and maize class masks for MP, both versions.

**Classifier class definitions — decoded and verified**

Checked against `census_*_ha` columns in `data/district_agreement_for_gee.csv`; the
sums match DES kharif areas for MP to the hectare.

| class | DES crops |
|---|---|
| Rice | Rice |
| Peas / legumes | Soybean + Urad + Groundnut + Moong |
| Maize | Maize + Bajra + Jowar |
| Cotton | Cotton |
| Sugarcane | Sugarcane |
| *(not in any class)* | Sesamum, Tur, Small Millets, Nigerseed, Castorseed |

Note Tur is a pulse but is **excluded**, not placed in legumes.

**Administrative boundaries**
- GAUL 2024 L2, `projects/sat-io/open-datasets/FAO/GAUL/GAUL_2024_L2`, filtered to India.
- District name normalisation: strip, title-case, collapse whitespace, then a
  `NAME_FIXES` dictionary (104 entries). Added this session:
  `Khandwa -> East Nimar`, `Khargone -> West Nimar`.
- 600 of 669 GAUL districts (89.7%) have a row in the agreement file.

**Agricultural statistics**
- DES district files, `data/yield/DES-District-Data-For-*.csv`, crop years 2013-14 to
  2024-25. Columns `Area-`, `Production-`, `Yield-` per year.
- Reported `Yield` is effectively `1000 x Production / Area`: median absolute
  difference 0.23 kg/ha, 99.3% of 688 kharif-rice district rows agree within 1 kg/ha.
- Subtotal rows excluded from crop baskets: Total Food Grains, Cereals, Total Pulses,
  Nutri/Coarse Cereals, Shree Anna /Nutri Cereals, Total Oil Seeds.
- **2024-25 is the last crop year. There is no 2025-26.**

**Training points**
- `data/trainval_points_204k.csv`: 203,975 points, of which **83,677 rice**.
- Classes: cotton, legumes, maize_sorghum_millet, not_cropland, rice, sugarcane.
  (Note the taxonomy differs from the v1 report's Peas / Maize labels.)
- 83,514 of 83,677 rice points join to a state polygon.
- **228 of 669 districts contain at least one rice point.**
- Points are heavily clustered: median nearest-neighbour distance 11 m in MP, p90 70 m.
- Per-state counts also in `data/statewise_report_summary.csv` as `n_points_class_2`
  (class 2 = Rice in the v1 ordering, corroborated by the sibling `crop_2_Rice_N`).

**Map-vs-census agreement**
- `data/district_agreement_for_gee.csv`: 731 rows, 33 states, per-crop `agreement_*`,
  `census_*_ha`, `pred_*_ha`, plus `census_total_ha` / `pred_total_ha`.
- `agreement_Rice` distribution over the 552 valued districts in the analysis frame:
  mean 0.817, median 0.910, sd 0.221; 21.4% below 0.75, 27.5% below 0.80.
- **The agreement formula could not be reproduced** from the file's own columns. Closest
  candidate (min/max of rice share) matches exactly for only 3.9% of rows. Treat the
  definition as unknown and obtain it from the source before relying on it.
- `pred_*_ha` does not reconcile with 300 m pixel counts (MP: 7.25 Mha in the file vs
  1.94 Mha from the raster), so the two are computed at different resolutions/extents.

## 1.2 Processing pipeline

- `district_means(tif)`: `rasterio.open` -> read band 1 as float32 -> set non-finite to
  NaN -> set nodata to NaN -> `rasterstats.zonal_stats(stats=['mean','count'],
  nodata=np.nan)` -> **KEEP convention**: districts with no retained pixels get
  `gcvi_mean = 0` via `fillna(0)` and are retained with their real yield.
- The alternative **COMMON** variant (drop those rows) was explored and parked. Dropping
  the 15 zero-pixel districts changes pooled Delta r from +0.474 to +0.435.
- The identical function reproduces the stored v1 panel bit-exactly (max |delta| =
  0.000000, n_px identical), which was used to verify that v2 differences are data, not code.

## 1.3 Principal findings

**Cross-sectional mask benefit (the main positive result)**
- 2023, 300 m, 596 districts, 27 states, Jordi v1, raw-yield scale:
  raw **-0.1459** (p = 3.5e-04), masked **+0.3285** (p = 1.8e-16), **Delta r = +0.4744**.
- Steiger test for dependent correlations sharing yield: **z = +10.14**, p < 1e-23.
- Cluster bootstrap over 27 states, 5000 replicates: 95% CI [+0.325, +0.621],
  **p = 0.0002** (the resolution floor; no replicate crossed zero).
- Survives z-scoring within state (Delta r +0.281, z = +7.16) and dropping zero-pixel
  districts (Delta r +0.435, z = +10.24).

**Where the benefit sits (rice-share quintiles, v1)**
- Raw-yield scale: Delta r by quintile +0.621, +0.576, +0.631, +0.358, +0.357;
  Spearman(quintile, Delta r) = -0.70.
- z-scored: +0.280, +0.366, +0.281, +0.336, +0.193; Spearman = -0.30, and `rel` is flat
  (0.26-0.35, Spearman -0.10).
- The masked correlation is comparatively stable across quintiles; the **baseline** is
  what moves. Raw GCVI only tracks yield in the top quintile.

**Training points**
- Districts with >=1 rice point vs none: raw gap **+0.358**, masked gap **+0.050**.
- Gap difference tested on the Fisher-z scale with the Olkin-Siotani covariance:
  **z = -3.89, p = 0.0001**; cluster bootstrap **p = 0.036**.
- Identity: (raw gap) - (masked gap) = Delta r(no points) - Delta r(points). The
  "leveling" statement and the "Delta r larger where unsampled" statement are one number.
- Group composition: median census rice share **0.838** (points) vs **0.115** (none),
  Mann-Whitney p = 2.1e-28. Pixel retention 0.449 vs 0.070, p = 9.65e-22.
- **Agreement does not differ** by training-point presence (median 0.917 vs 0.905,
  Mann-Whitney **p = 0.112**) — evidence the map generalises away from its labels.
- 10 m near/far experiment in MP (buffers 200 m / 500 m / 1 km / 5 km, Steiger):
  all four radii gave r_near < r_far, none significant (best p = 0.095).

**District filters** (agreement < 0.80, zero training points, either, none)
- No filter: raw -0.1459, Jordi +0.3285. Drop low agreement: -0.1872 / +0.3127.
  Drop zero-point: +0.1222 / +0.3576. Drop either: +0.1391 / +0.4113.
- The agreement arm is null on every estimand (p 0.6-0.93); the training-point arm
  separates raw GCVI far more than masked GCVI.

**Map version 2**
- Retains 2.16x more pixels (median). Pooled 300 m r falls to **+0.0181 (p = 0.66)**;
  beats v1 in only 3 of 27 states; r_v2 - r_v1 mean -0.237 (t p = 0.0026,
  Wilcoxon p = 0.0003). Steiger v2 vs v1: z = -7.85.
- **v2 over-predicts rice area ~3x**: median predicted/census 3.11 vs v1's 1.38;
  totals 109.4 Mha (v2) and 62.8 Mha (v1) against 38.7 Mha census, over the same
  596 districts. v2 claims 41% of all land and ~76% of ESRI cropland is rice.
- v2 is still spatially selecting rice (retention vs census rice share Spearman +0.656).
  The failure is extent/calibration, not class confusion.
- MP: v1 +0.654 -> v2 +0.346 (Steiger p = 0.011). The 323,103 pixels v2 adds average
  GCVI 3.964, *below* the 4.045 background mean.
- UP: v1 +0.296 -> v2 +0.258 (Steiger p = 0.66); 73 of 74 districts shift down;
  retention 0.213 -> 0.822.

**Other crop classes (MP only)**
- Legumes: no masked correlation distinguishable from zero against either
  area-weighted legume yield or soybean yield. The all-district baseline (-0.396) is a
  **Simpson's paradox**: +0.515 where legume share >= 0.5 (n = 22), -0.646 where < 0.5
  (n = 27). In the high-share subset raw GCVI outperforms both masks.
- Maize: both masks make the correlation *more negative* against maize yield. v2 is the
  better-calibrated map (area 1.90x -> 1.23x; retention decorrelates from rice share,
  +0.489 -> +0.006) yet does not predict yield.

**DES yield discontinuity, 2022-23**
- MP district-mean kharif rice yield: 1,905 (2021-22), **2,888** (2022-23), 1,787
  (2023-24), 1,874 (2024-25). 2022-23 is the maximum of the 12-year series.
- Ratio 2022-23 / mean(2023-24, 2024-25): median **1.60**, IQR 1.51-1.77,
  **52 of 52 districts above 1**, paired Wilcoxon **p = 1.11e-09**.
- Production-weighted gives the same (1.55). Reported **area is flat** (3.85 Mha) while
  **production jumps** 8.80 -> 13.13 Mt.
- Nationally only Goa (16.4x, driven by an implausible 42,018 kg/ha), MP (1.58),
  Nagaland (1.50) and Sikkim (1.48) show large ratios; 19 of 33 states are below 1.

**Training-point coverage measure**
- `VR_ptw` = point-weighted variance of a district variable / all-district variance,
  with companions `VR_samp`, `range_cov`, decile occupancy, Shannon evenness, Kish
  effective district count, and a standardised mean shift.
- 13 of 19 states have `VR_ptw < 0.7` on yield; 4 states have ~0 on both yield and rice
  share. Correlations of `VR_ptw` with mask benefit are all null (n = 19).

## 1.4 Errors found and corrected (disclose the material ones)

- **Yield-zeroing bug** (earlier): `yield_kg_ha` was overwritten with 0 where
  `gcvi_mean == 0`, inflating pooled Delta r from +0.192 to +0.438 and flipping three
  states' signs. Removed from three notebooks; all current numbers post-date the fix.
- `GeoDataFrame.area` shadowed a data column, producing a map coloured by polygon size.
- A shell filter (`grep -v MKL`) silently deleted data rows from printed tables, which
  was initially misattributed to nbconvert.
- `peak_gcvi_kharif_2023_mp_*_10m.tif` are 299 m, not 10 m.
- Assistant hypothesis that v2's `.eq(2)` selected coarse cereals — **disproved**
  (retention correlates +0.656 with rice share, -0.444 with coarse cereals).
- Assistant claim that v2's footprint was "closer to census" — **wrong**, it rested on
  mismatched denominators; the absolute-area comparison reverses it.
- GEE script bug: `exportList` contained an empty object `{}` because the object's
  *contents* were commented out but the braces were not, producing
  "Unknown element type provided: undefined".

## 1.5 Known-stale or unresolved

- `outputs/state_predictors.csv` carries pre-bug-fix `delta`/`rel`.
- `notebooks/02_mask_analysis/census_crop_entropy.ipynb` and
  `state_predictors_figures.ipynb` not rerun since the fix.
- `outputs/district_filter_by_state_2023.csv` no longer regenerated.
- 2023 TIFs for 22 states are 300 m while other years remain 500 m — a hazard if
  `data/processed/gcvi_district_cache.csv` is regenerated.
- Three notebooks still read TIFs directly and would pick up the mixed resolution:
  `gsv_preds_exploration.ipynb`, `gsv_preds_exploration_noclass.ipynb`,
  `poor_performing_states.ipynb`.
- The agreement formula and the 300 m compositing window remain unconfirmed.

---

# PART 2 — Materials & Methods writing guide

Write in past tense, passive or first-person-plural, and state every parameter a reader
would need to reproduce the number. Suggested section order below; each bullet is
something to *state*, with the value already in hand.

## 2.1 Study area and period

- Name the 27 states that reach the analysis and say why the others were excluded
  (no Jordi mask, GAUL boundary mismatch, no kharif rice in DES, no AOI).
- State the crop year convention explicitly: "2023" means kharif of crop year 2023-24.
- Say that the primary cross-sectional analysis is single-year (2023) at 300 m, and the
  multi-year panel (2013-2024) is 500 m.

## 2.2 Satellite data and vegetation index

State: both HLS collections and versions; the band pairs for each sensor; the GCVI
formula; that the composite is a **per-pixel maximum** over the window; the window
dates; the cloud-mask bit test **and what it leaves in** (cirrus, snow/ice); the export
CRS and nominal scale; that values were not clipped or truncated.

> Flag for you: resolve the May-Nov vs Jul-Oct window before submission. If the 300 m
> set used Jul 1 - Oct 30, say so; if May 1 - Nov 30, say that. Do not write a window
> you have not confirmed against the exported assets.

A reviewer will likely ask why `.max()` rather than a percentile composite. Pre-empt it:
state the observed maxima (up to 1288) and report the sensitivity (clipping changes
district correlations by < 0.02).

## 2.3 Crop masks

- Give the full GEE asset paths and the class index used (`.eq(2)` for rice).
- **Give the class-to-crop mapping** (the table in 1.1). This is non-obvious and
  essential for anyone comparing to census statistics.
- Distinguish v1 (`india_crop_states_alpha`) from v2 (`..._alpha_v2`) and state that
  both were applied to the identical GCVI composite — the masks differ only in
  footprint, verified by bit-identical values on shared pixels.
- State the ESRI comparator: collection, class 5, annual `mode()`.
- **Disclose the static-map limitation**: a single 2023 classification applied to all
  years in the multi-year analysis, so it cannot carry year-specific information.

## 2.4 Administrative boundaries and record linkage

- Name the boundary product and vintage (GAUL 2024 L2).
- Describe normalisation (strip / title-case / whitespace collapse) and that a manual
  alias dictionary was required; give its size and cite an example
  (`Khandwa` <-> `East Nimar`).
- Report match rates: 600/669 districts for agreement, 596 districts in the 300 m panel.
- Note the GAUL entry `Disputed (Ratlam & Mandsaur)` and that Himachal's GAUL name
  contains a corrupted character.

## 2.5 Agricultural statistics

- Source, release, crop years covered, and that kharif rice was selected on
  `Season == 'Kharif'` and `Crop == 'Rice'`.
- State that reported Yield equals Production/Area to within rounding, with the figure
  (99.3% within 1 kg/ha) — this forestalls a question about which you used.
- List the subtotal rows excluded when constructing crop baskets.
- For multi-crop classes, define the **area-weighted yield**:
  `sum(yield_i x area_i) / sum(area_i)`, and say why (the class bundles crops with very
  different yield levels). Give the worked case: groundnut at 1,988 kg/ha against
  soybean at 877 made the weighted legume target behave differently from soybean alone.
- **Disclose the 2022-23 discontinuity** and that it was excluded from the multi-year
  modelling (`EXCLUDE_YEARS = [2022]`), with the supporting statistic (52/52 districts
  above 1, Wilcoxon p = 1.11e-09).

## 2.6 Training points

- Count, class taxonomy, and that the taxonomy differs between the v1 report and the
  current points file.
- Spatial clustering: median nearest-neighbour 11 m in MP. This matters because it
  undercuts any treatment of points as independent samples.
- District coverage: 228 of 669.
- If you report the coverage measure, give the `VR_ptw` formula and at least one
  companion statistic, and state that district is the finest unit at which it can be
  computed.

## 2.7 Zonal statistics

- Library and call (`rasterstats.zonal_stats`, `stats=['mean','count']`, `nodata=NaN`).
- That nodata arrives as `-inf` and is converted before aggregation.
- **Define the KEEP convention explicitly** and justify it: districts where the mask
  retains no pixels are assigned a mean of 0 rather than dropped, because an empty mask
  is itself a statement about rice presence. Report how many districts this affects
  (15 of 596 for v1, 4 for v2) and the sensitivity (Delta r +0.474 -> +0.435 when dropped).
- Pixel-area conversion: state `(299.1 m)^2 = 8.95 ha` **and** that this overstates true
  ground area by roughly 10% at 25 degrees N because EPSG:4326 east-west spacing shrinks
  with latitude. Better: reproject to an equal-area CRS and say so.

## 2.8 Statistical analysis

This is the section most likely to be scrutinised. Be explicit about which test goes
with which comparison and why.

- **Pooled Pearson correlation** between district mean GCVI and district yield. State
  the unit (district), n, and that districts are pooled across states unweighted.
- **Comparing masked vs unmasked on the same districts** -> **Steiger's test for
  dependent correlations sharing a variable**, with the Olkin-Siotani covariance.
  Say explicitly that Fisher's two-sample z is inappropriate here because the two
  correlations come from the same sample and share the yield variable, and that the
  correction matters more as r(raw, masked) rises — give the worked contrast
  (naive z = 2.84 vs Steiger z = 6.90 when r(raw, masked) = 0.834).
- **Comparing two disjoint district groups** -> two-sample Fisher z is valid. Say which
  comparisons were of this type.
- **Comparing a subset to the full sample** -> no closed form; cluster bootstrap.
- **Cluster bootstrap**: resample the 27 states with replacement, recompute both
  correlations on each replicate, 5000 replicates, p = 2 x min(share <= 0, share >= 0).
  State that this is a confidence-interval-based p, not a permutation null, and that
  with 27 clusters the tails are coarse and cluster bootstraps are anti-conservative
  below ~30-40 clusters.
- **Within-state standardisation**: define it as z-scoring **both** GCVI and yield
  within each state. Justify it (62% of district yield variance is between states; the
  27 state means of GCVI and yield correlate -0.476). State that Chandigarh drops out
  (single district, undefined sd), so n = 595. Report both the standardised and
  unstandardised results — they differ materially and the reader should see both.
- **Effect measures**: define `Delta r = r_masked - r_raw` and
  `rel = Delta r / (1 - r_raw)`, and explain that `rel` exists because Delta r is bounded
  by the headroom the baseline leaves. Say which is primary.
- **Multiplicity**: state how many tests each family contains and what correction was
  applied (BH or Bonferroni), or state plainly that a table is exploratory and
  uncorrected. Several tables in this project are the latter — say so rather than
  letting a reader assume otherwise.
- **Non-independence**: acknowledge that districts within a state are spatially
  dependent, so nominal p-values at n = 596 are anti-conservative, and that the cluster
  bootstrap is the guard against this.

## 2.9 Software

State versions: Python, numpy, pandas, geopandas, rasterio, rasterstats, scipy,
matplotlib, and Google Earth Engine. Note that statsmodels was deliberately avoided and
nested-model F-tests were implemented with `np.linalg.lstsq`.

## 2.10 Data and code availability

List the notebooks that produce each reported number. Current primary ones:

| notebook | produces |
|---|---|
| `02_mask_analysis/gcvi_2023_300m.ipynb` | the 300 m district panel, per-state correlations |
| `district_filter_experiment.ipynb` | filters, group tests, rice-share quintiles, n=596 scatters |
| `map_v2_comparison.ipynb` | v1 vs v2, pixel overlap, per-state shift figures |
| `mp_legume_analysis.ipynb` | legume class, MP |
| `mp_maize_analysis.ipynb` | maize class, MP |
| `training_point_experiment.ipynb` | near/far 10 m experiment, coverage measures |
| `yield_year_consistency.ipynb` | the 2022-23 DES discontinuity |
| `localize_state_analysis.ipynb` | within-state band and moving-window analyses |

Flag the stale artefacts in 1.5 so nobody reuses them.

## 2.11 Limitations to state in Methods (not only in Discussion)

1. Single year for the primary cross-sectional result; the forecasting (LOGO-CV) result
   is null and should be reported as such.
2. The crop map is a single 2023 classification applied to all years.
3. `agreement_Rice` is used as a covariate but its construction is unknown and could not
   be reproduced; any threshold applied to it inherits that uncertainty.
4. Mixed pixels at 300 m: a binary mask counts a whole 9 ha pixel as rice if any rice is
   present, so predicted area exceeds census area even for a perfect classifier. This is
   why a predicted/census ratio above 1 is expected, and why v1's 1.38x is not by itself
   evidence of over-prediction while v2's 3.11x is.
5. District-mean GCVI is a coarse test of a pixel-level product: classification errors
   average out within a district, so good district correlations do not demonstrate good
   pixel accuracy. Per-state F1 is the direct evidence.
6. Training-point presence, census agreement and rice share are mutually entangled, so
   no single-covariate analysis in this project can attribute an effect to one of them.
