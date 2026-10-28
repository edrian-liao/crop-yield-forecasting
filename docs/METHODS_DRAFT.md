# Materials and Methods — draft

Three paragraphs: (1) data and signal isolation, (2) correlation analysis,
(3) yield prediction models. Placeholders marked `[[ ... ]]`.

---

## Data and signal isolation

The primary satellite covariate is the seasonal peak Green Chlorophyll Vegetation Index
(GCVI), computed as $\mathrm{GCVI} = \rho_{\mathrm{NIR}}/\rho_{\mathrm{Green}} - 1$ from
NASA's Harmonized Landsat Sentinel-2 products (HLSL30 and HLSS30, v002) accessed through
Google Earth Engine. The two collections were merged and GCVI was evaluated per
observation, using B5/B3 for the Landsat-derived scenes and B8/B3 for the
Sentinel-derived scenes. Cloud contamination was handled with the Fmask quality band
supplied with each observation: pixels were retained only where the Cloud (bit 1),
Adjacent to Cloud (bit 2) and Cloud Shadow (bit 3) flags were all zero.
[[NOTE — the cirrus (bit 0) and snow/ice (bit 4) flags are *not* tested by this mask;
state this explicitly if you want to pre-empt a reviewer, or drop the sentence.]]
The per-pixel seasonal maximum was then taken over the Kharif window
[[WINDOW — your prior report states May 1 to November 30. The Earth Engine script that
produced the 2023 300 m exports uses July 1 to October 30. Confirm which window produced
the rasters used here before fixing this sentence; the two composites were verified to be
mutually consistent across the mask variants, but the dates themselves must be stated
correctly.]]
and exported in EPSG:4326 at 300 m for the single-season national analysis and at 500 m
for the multi-year panel. GCVI values were not clipped or otherwise truncated at any
stage. Two masks were applied to this composite to progressively isolate the crop signal.
The first is a generic cropland mask derived from the ESRI Global Land Use/Land Cover
10 m time series, taking the annual modal class and retaining the cropland class.
[[MASK PROVENANCE — your prior report used ESA WorldCover 2021 (class 40); the present
analysis uses ESRI. Decide which you are reporting and, if both appear anywhere in the
manuscript, say so.]]
The second is the 10 m national crop-type map of India [[CITE — Soler et al. / the
analogous Thailand map]], from which the rice class was extracted to form a rice-specific
mask. Yield labels are district-level Kharif rice yields (kg/ha) published by the
Department of Agriculture and Farmers Welfare, covering crop years 2013-14 through
2024-25. District boundaries are FAO GAUL 2024 level-2 polygons; district names were
normalised and reconciled against the yield records with a manual alias table
[[OPTIONAL — report the match rate, 596 districts across 27 states, and note that 2022-23
was excluded from the multi-year analysis because of a level shift in the reported
statistics; see the anomaly paragraph in Results]]. Pixel values were aggregated to
districts by the spatial mean using zonal statistics. Districts in which a mask retained
no pixels were assigned a mean of zero and kept in the analysis rather than dropped,
since an empty mask is itself an indication of rice absence; this affected
[[N — 15 of 596 districts for the rice mask]] and the principal results are insensitive
to the alternative treatment [[SENSITIVITY — Delta r falls from +0.474 to +0.435 when
these districts are dropped]].

## Correlation analysis

Two complementary correlation analyses were performed, both for Kharif 2023. At the state
level, a Pearson correlation between district mean peak GCVI and district rice yield was
computed separately within each of [[N — 25]] states with a sufficient number of
districts, under each of the three signal-isolation conditions (no mask, ESRI cropland
mask, rice crop mask). The effect of masking was summarised as the per-state change in
the squared correlation coefficient, and tested against zero with a one-sample t-test
across states. Because a separate test was performed for each state, p-values were
adjusted with the Benjamini-Hochberg procedure to control the false discovery rate
[[STATE — the family size over which BH was applied, and that 8 of 22 nominally
significant states survived]]. At the district level, all [[N — 596]] districts were
pooled into a single cross-sectional correlation, which increases statistical power and
avoids the multiplicity burden of per-state testing. Because the masked and unmasked
correlations are computed on the same districts and share the yield variable, the
difference between them was tested with Steiger's test for dependent correlations, using
the Olkin-Siotani covariance; a two-sample Fisher z-test is not valid for this comparison.
[[OPTIONAL BUT RECOMMENDED — one sentence on the cluster bootstrap: districts within a
state are spatially dependent, so the difference was additionally assessed by resampling
the 27 states with replacement over 5,000 replicates and recomputing both correlations on
each replicate.]]
To examine whether the benefit of the rice mask varies with landscape composition,
districts were stratified into quintiles of census rice share, defined as the district's
reported rice area divided by its total Kharif cropped area, and the pooled correlation
was recomputed within each quintile.
[[SUPPLEMENTARY EXPERIMENTS — this is where the appendix analyses belong. Add one or two
sentences defining: (i) the crop-type entropy measure, (ii) the district map-census
agreement statistic and the threshold applied to it, and (iii) how training-point presence
was determined per district. For (ii), note that the agreement statistic was supplied with
the crop-type map and state its definition — it could not be reconstructed from the
distributed file.]]

## Yield prediction models

District-year observations were assembled into a flat feature vector combining the
district mean peak GCVI with monthly meteorological covariates from the ECMWF ERA5
reanalysis — 2 m air temperature, skin temperature, total precipitation, leaf area index
for low vegetation, potential evaporation and volumetric soil water in layer 1 — averaged
to districts over [[MONTHS — July through October]] of each Kharif season, giving
[[D — 24]] features per district-year. Three regressors were trained: Ridge regression as
a regularised linear baseline, Random Forest regression, and Gradient Boosting regression
[[HYPERPARAMETERS — carry over from the prior report: RF 100 trees, max depth 5; GBR 100
trees, max depth 2, learning rate 0.1; Ridge penalty selected by cross-validation]]. The
identical feature construction and training procedure were applied under each masking
condition, so that differences in performance are attributable to the masking alone.
Models were evaluated by leave-one-group-out cross-validation with the year as the group,
training on all but one Kharif season and testing on the held-out season, and performance
is reported as the mean and standard deviation of the out-of-sample coefficient of
determination across folds [[N FOLDS — 11 after excluding 2022-23; reconcile with the
12-fold figure in the prior report and state the exclusion]]. To identify which inputs
drive the predictions, SHAP values were computed for the [[MODEL — Random Forest]] and
mean absolute SHAP contributions reported in kg/ha
[[OPTIONAL — one sentence noting that the crop-type map is a single 2023 product applied
to every year in the panel, and that this is revisited in the Discussion.]]

---

### Checklist of placeholders

| tag | what you need to supply |
|---|---|
| WINDOW | the compositing window actually used for the 2023 300 m exports |
| MASK PROVENANCE | ESA WorldCover vs ESRI — which is reported |
| CITE | the crop-type map reference |
| N (×3) | 25 states, 596 districts, 15 zero-pixel districts |
| STATE | BH family size and the 8-of-22 survival count |
| SENSITIVITY | the KEEP vs drop comparison, if you want it in Methods |
| SUPPLEMENTARY EXPERIMENTS | entropy, agreement, training points definitions |
| MONTHS / D | ERA5 months and resulting feature count |
| HYPERPARAMETERS | model settings from the prior report |
| N FOLDS | 11 vs 12, and the 2022-23 exclusion |
| MODEL | which model the SHAP analysis used |
