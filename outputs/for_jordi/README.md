# Rice-mask / GCVI–yield analysis — deliverables

Kharif 2023, 300 m, 596 districts across 27 states. Mask versions: v1
(`india_crop_states_alpha`), v2 (`..._alpha_v2`), v3 (`..._rice_v3` exports).

## Maps (India-wide, national outline only, no labels)
| file | content |
|---|---|
| `01_raw_no_mask.png` | unmasked peak GCVI |
| `02_esri_cropland_mask.png` | ESRI cropland mask |
| `03_rice_crop_mask.png` | rice mask **v1** |
| `04_rice_crop_mask_v2.png` | rice mask **v2** |
| `03_rice_crop_mask_v3.png` | rice mask **v3** |

All five share one colour scale (RdYlGn, 0.48–7.99) and one extent, so they
are directly comparable. 220 dpi, transparent background.

## Figures
| file | content |
|---|---|
| `state_level_correlation_scatter.png` | state scatter, ESRI and rice **v1** vs no mask |
| `state_level_correlation_scatter_v3.png` | same, rice **v3** |
| `riceshare_quintile_v3.png` | quintile line plot, v3 (v1 dashed) |
| `quintile_comparison_v1_v2_v3.png` | **quintile analysis, all three versions** |

## Tables
| file | rows | content |
|---|---|---|
| `state_level_correlation.csv` | 25 | per-state r for raw / ESRI / rice **v1**, with p, Δr, training-point counts |
| `state_level_correlation_v3.csv` | 25 | same with **v3** added |
| `state_v1_v2_v3.csv` | 25 | per-state r for raw / ESRI / v1 / v2 / v3 side by side |
| `district_quintile_correlation.csv` | 5 | rice-share quintiles, **v1** |
| `district_quintile_correlation_v3.csv` | 5 | rice-share quintiles, **v3** |
| `quintile_v1_v2_v3.csv` | 5 | quintiles, all three versions |
| `district_pooled_summary.csv` | 5 | pooled r, Δr, Steiger z, pixel counts and mapped area by mask |

## Script
`make_state_figure.py` regenerates the state scatter from
`state_level_correlation.csv`; needs only numpy / pandas / scipy / matplotlib.

## Headline numbers
Pooled over 596 districts, raw-yield scale:

    raw   -0.1459   ESRI  +0.0472   v1  +0.3285   v2  +0.0181   v3  +0.2467

Pairwise Steiger: v2 vs v1 z=-7.85 (p=4e-15); v3 vs v1 z=-3.24 (p=0.0012);
v3 vs v2 z=+7.06 (p=2e-12). Ordering v1 > v3 > v2, every gap significant.

Mapped rice area against the 38.7 Mha census total: v1 1.62x, v2 2.83x,
v3 1.54x. So v3 has the best-calibrated footprint but not the best
yield correlation.

## Caveats
- v3 is the only version whose GCVI values are **not** identical to the
  unmasked composite on shared pixels (95–99.4% match; Telangana worst).
  v1 and v2 match raw exactly. Maharashtra and Rajasthan are also on a
  different grid from raw under v3. Part of the v1-vs-v3 gap may be an
  export artefact rather than a property of the map.
- Training-point counts come from `n_points_class_2` in
  `statewise_report_summary.csv`, the **v1** model's class numbering.
  Five states have no value (Himachal Pradesh, Manipur, Meghalaya,
  Mizoram, Nagaland); Gujarat and Tripura have a genuine zero.
- Quintile tables are z-scored within state; the pooled summary is on the
  raw-yield scale. The two differ materially — see the manuscript note.
- KEEP convention: districts where a mask retains no pixels enter with
  GCVI = 0 (v1: 15 districts; v3: 4).
