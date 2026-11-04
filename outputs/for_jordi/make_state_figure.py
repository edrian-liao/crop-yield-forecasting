"""
State-level correlation figure: masked GCVI vs unmasked GCVI, one point per state.

Reads   state_level_correlation.csv  (shipped alongside this script)
Writes  state_level_correlation_scatter.png

The panels share axis limits so positions are comparable across them.
Bubble area is proportional to the number of rice training points; states with
no recorded count are drawn hollow rather than at the minimum size, so that
"unknown" is not confused with "none".

Requires: numpy, pandas, scipy, matplotlib
"""

import numpy as np
import pandas as pd
from scipy import stats
import matplotlib.pyplot as plt
import matplotlib.patheffects as pe
from matplotlib.lines import Line2D

CSV = 'state_level_correlation.csv'
OUTFILE = 'state_level_correlation_scatter.png'

plt.rcParams.update({
    'font.size': 14, 'axes.titlesize': 17, 'axes.labelsize': 15,
    'xtick.labelsize': 13, 'ytick.labelsize': 13,
    'legend.fontsize': 13, 'legend.title_fontsize': 13, 'figure.titlesize': 20,
})

# ── data ────────────────────────────────────────────────────────────────────
T = pd.read_csv(CSV)
PANELS = [
    ('r_esri',      'ESRI-cropland GCVI vs yield',
     'ESRI cropland  vs  no mask'),
    ('r_rice_mask', 'Rice-masked GCVI vs yield',
     'Rice crop mask, single national model  vs  no mask'),
]

n_known = int(T.n_rice_training_points.notna().sum())
print(f'{len(T)} states; training-point count available for {n_known}')
if n_known < len(T):
    print('  no count: ' + ', '.join(T.loc[T.n_rice_training_points.isna(), 'state_name']))
print(f'  range {T.n_rice_training_points.min():.0f}'
      f'-{T.n_rice_training_points.max():.0f}, '
      f'median {T.n_rice_training_points.median():.0f}')


def ttest(v):
    """One-sample t-test of the per-state delta against zero."""
    v = pd.Series(v).dropna()
    n = len(v)
    t, p = stats.ttest_1samp(v, 0)
    lo, hi = stats.t.interval(0.95, n - 1, loc=v.mean(),
                              scale=v.std(ddof=1) / np.sqrt(n))
    return dict(n=n, mean=v.mean(), lo=lo, hi=hi, p=p, pos=100 * (v > 0).mean())


def stat_line(v):
    s = ttest(v)
    return (f"mean Δr = {s['mean']:+.3f}  [{s['lo']:+.3f}, {s['hi']:+.3f}]  "
            f"p = {s['p']:.4f}  ·  {s['pos']:.0f}% above")


# ── bubble scaling: area proportional to sqrt(points) ───────────────────────
PTS_MAX = float(np.nanmax(T.n_rice_training_points))
LO_SIZE, HI_SIZE = 90.0, 1500.0


def bubble(n, pts_max=PTS_MAX, lo=LO_SIZE, hi=HI_SIZE):
    """Marker AREA in points^2. NaN is treated as 0 for sizing; such states are
    drawn hollow by the caller so they remain visually distinct."""
    s = np.sqrt(np.where(np.isfinite(np.asarray(n, dtype=float)), n, 0.0))
    return lo + (hi - lo) * (s / np.sqrt(pts_max))


def area_to_markersize(area):
    """scatter() takes area in pt^2; Line2D takes DIAMETER in pt."""
    return np.sqrt(np.asarray(area, dtype=float) / (np.pi / 4.0))


# ── shared axis limits across both panels ───────────────────────────────────
vals = pd.concat([T.r_raw] + [T[c] for c, _, _ in PANELS]).dropna()
LO, HI = vals.min() - 0.10, vals.max() + 0.10


def frame(ax):
    ax.fill_between([LO, HI], [LO, HI], HI, color='#2ca02c', alpha=0.06, zorder=0)
    ax.fill_between([LO, HI], LO, [LO, HI], color='#c0504d', alpha=0.06, zorder=0)
    ax.plot([LO, HI], [LO, HI], ls='--', c='grey', lw=1.8, zorder=1)
    ax.axhline(0, color='black', lw=0.8, ls=':')
    ax.axvline(0, color='black', lw=0.8, ls=':')
    ax.set_xlim(LO, HI); ax.set_ylim(LO, HI); ax.set_aspect('equal')
    ax.tick_params(labelsize=17); ax.grid(alpha=0.3)


# ── figure ──────────────────────────────────────────────────────────────────
fig, axes = plt.subplots(1, 2, figsize=(27, 14.5))

for ax, (col, ylab, title) in zip(axes, PANELS):
    d = T.dropna(subset=['r_raw', col])
    frame(ax)
    up = d[col] > d.r_raw
    known = d.n_rice_training_points.notna()
    for sel, colr in [(up, '#2ca02c'), (~up, '#c0504d')]:
        m = sel & known
        if m.any():
            ax.scatter(d.r_raw[m], d[col][m], s=bubble(d.n_rice_training_points[m]),
                       color=colr, ec='white', lw=1.3, alpha=0.85, zorder=3)
        m = sel & ~known
        if m.any():                       # unknown count: hollow, fixed size
            ax.scatter(d.r_raw[m], d[col][m], s=LO_SIZE * 1.6,
                       facecolors='none', edgecolors=colr, lw=2.2,
                       linestyle='--', zorder=3)
    for _, r in d.iterrows():
        ax.annotate(r.state_name, (r.r_raw, r[col]), fontsize=14, ha='center',
                    textcoords='offset points', xytext=(0, 16), zorder=5,
                    path_effects=[pe.withStroke(linewidth=3.2, foreground='white')])
    ax.set_xlabel('r  —  raw GCVI vs yield', fontsize=22)
    ax.set_ylabel(f'r  —  {ylab}', fontsize=22)
    ax.set_title(f'{title}   (n = {len(d)} states)\n{stat_line(d[col] - d.r_raw)}',
                 fontsize=26, linespacing=1.5)
    ax.text(0.03, 0.97, 'mask BETTER', transform=ax.transAxes, va='top',
            fontsize=19, color='#2ca02c', fontweight='bold')
    ax.text(0.97, 0.04, 'no mask BETTER', transform=ax.transAxes, ha='right',
            fontsize=19, color='#c0504d', fontweight='bold')

# ── bubble-size legend ──────────────────────────────────────────────────────
ticks = [50, 500, 2000, 4000]
handles = [Line2D([], [], marker='o', ls='',
                  markersize=area_to_markersize(bubble(np.array([t]))[0]),
                  markerfacecolor='#999999', markeredgecolor='white',
                  label=f'{t:,}') for t in ticks]
handles.append(Line2D([], [], marker='o', ls='',
                      markersize=area_to_markersize(LO_SIZE * 1.6),
                      markerfacecolor='none', markeredgecolor='#555555',
                      markeredgewidth=2.2, label='no count'))
axes[1].legend(handles=handles, title='rice training points', loc='lower right',
               fontsize=15, title_fontsize=16, labelspacing=1.7,
               borderpad=1.1, handletextpad=1.6, framealpha=0.95)

fig.suptitle('Comparison of state-level correlation change between '
             'ESRI cropland and rice crop type mask', y=1.02, fontsize=32)
plt.tight_layout()
plt.savefig(OUTFILE, dpi=300, bbox_inches='tight')
print(f'wrote {OUTFILE}')
