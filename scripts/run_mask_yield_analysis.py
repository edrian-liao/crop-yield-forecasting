#!/usr/bin/env python
"""
Rice-mask / GCVI-yield analysis, end to end.

Reproduces every number and figure in outputs/for_jordi/ for Kharif 2023 at 300 m:
district panel -> state-level correlations -> district-level pooled correlations
-> rice-share quintiles -> figures.

Usage
-----
    python scripts/run_mask_yield_analysis.py              # full run
    python scripts/run_mask_yield_analysis.py --no-extract # reuse cached panel
    python scripts/run_mask_yield_analysis.py --no-maps    # skip the India maps (slow)

Inputs (all under data/)
------------------------
    gcvi/peak_gcvi_kharif_2023_<state>_raw_300m.tif          unmasked
    gcvi/peak_gcvi_kharif_2023_<state>_esri_300m.tif         ESRI cropland
    gcvi/peak_gcvi_kharif_2023_<state>_jordi_300m.tif        rice mask v1
    gcvi/peak_gcvi_kharif_2023_<state>_jordi_300m_v2.tif     rice mask v2
    gcvi/peak_gcvi_kharif_2023_<state>_rice_v3.tif           rice mask v3
    yield/DES-District-Data-For-*.csv                        DES area/yield
    statewise_report_summary.csv                             training-point counts

Requires: numpy pandas geopandas rasterio rasterstats scipy matplotlib nbformat shapely
"""
import os, re, glob, argparse, warnings
import numpy as np
import pandas as pd
import nbformat
import geopandas as gpd
import rasterio
from rasterstats import zonal_stats
from shapely.ops import unary_union
from scipy import stats
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patheffects as pe
from matplotlib.lines import Line2D

warnings.filterwarnings('ignore')

# ── configuration ───────────────────────────────────────────────────────────
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT  = f'{ROOT}/outputs'
DEL  = f'{OUT}/for_jordi'
YEAR = 2023
CENSUS_RICE_MHA = 38.7          # DES kharif rice total over the matched districts
PX_HA = (299.1 ** 2) / 1e4      # one 300 m pixel, hectares (see caveat in README)
MAP_DECIM = 3                   # decimation for plotting only
VMIN, VMAX = 0.48, 7.99         # shared colour scale, 2nd-98th pct of raw

# mask column -> (file suffix, pretty label)
MASKS = {
    'raw_300m':      ('raw_300m',          'raw'),
    'esri_300m':     ('esri_300m',         'ESRI'),
    'jordi_300m':    ('jordi_300m',        'v1'),
    'jordi_300m_v2': ('jordi_300m_v2',     'v2'),
    'rice_v3':       ('rice_v3',           'v3'),
}
AGG_CROPS = {'Total Food Grains', 'Cereals', 'Total Pulses',
             'Nutri/Coarse Cereals', 'Shree Anna /Nutri Cereals'}

plt.rcParams.update({
    'font.size': 14, 'axes.titlesize': 17, 'axes.labelsize': 15,
    'xtick.labelsize': 13, 'ytick.labelsize': 13,
    'legend.fontsize': 13, 'legend.title_fontsize': 13, 'figure.titlesize': 20,
})


# ── shared project config (REGIONS, load_yield, NAME_FIXES) ─────────────────
def load_project_config():
    """The canonical config lives in a notebook cell; exec it here."""
    nb = nbformat.read(f'{ROOT}/notebooks/02_mask_analysis/gsv_preds_exploration.ipynb',
                       as_version=4)
    src = next(c.source for c in nb.cells if c.get('id') == 'ee4f17d1')
    src = (src.replace("os.makedirs('outputs', exist_ok=True)", "")
              .replace("'../../data/", f"'{ROOT}/data/"))
    cfg = {}
    exec(src, cfg)
    return cfg


def file_keys(regions):
    """region_key -> token used in the TIF filename (GEE writes 'west_bengal' for 'wb')."""
    fk = {}
    for f in glob.glob(f'{ROOT}/data/gcvi/peak_gcvi_kharif_{YEAR}_*_raw_300m.tif'):
        tok = re.search(rf'{YEAR}_(.+)_raw_300m\.tif', f).group(1)
        fk[{'west_bengal': 'wb'}.get(tok, tok)] = tok
    return fk


# ── 1. district panel ───────────────────────────────────────────────────────
def district_means(tif, shp):
    """Zonal mean per district. Nodata arrives as -inf, so test isfinite, not isnan.
    KEEP convention: a district with no retained pixels gets a mean of 0."""
    g = gpd.read_file(shp).to_crs('EPSG:4326')
    g['district'] = (g['gaul2_name'].str.strip().str.title()
                     .str.replace(r'\s+', ' ', regex=True))
    with rasterio.open(tif) as s:
        a = s.read(1).astype('float32'); nd = s.nodata; aff = s.transform
    a[~np.isfinite(a)] = np.nan
    if nd is not None:
        a[a == nd] = np.nan
    st = zonal_stats(g, a, affine=aff, stats=['mean', 'count'], nodata=np.nan)
    d = pd.DataFrame({'district': g['district'].values,
                      'gcvi': [x['mean'] for x in st],
                      'n_px': [x['count'] for x in st]})
    d['gcvi'] = d.gcvi.fillna(0)
    return d.groupby('district', as_index=False).agg(gcvi=('gcvi', 'mean'),
                                                     n_px=('n_px', 'sum'))


def build_panel(cfg, fk, states):
    regions, load_yield = cfg['REGIONS'], cfg['load_yield']
    frames = []
    for k in states:
        y = load_yield(regions[k]['state_name'])
        y = y[y.year == YEAR][['district', 'yield_kg_ha']]
        base = None
        for col, (suffix, _) in MASKS.items():
            tif = f'{ROOT}/data/gcvi/peak_gcvi_kharif_{YEAR}_{fk[k]}_{suffix}.tif'
            if not os.path.exists(tif):
                print(f'  ! missing {os.path.basename(tif)}')
                continue
            d = district_means(tif, regions[k]['shp']).rename(
                columns={'gcvi': col, 'n_px': f'px_{col}'})
            base = d if base is None else base.merge(d, on='district', how='outer')
        if base is None:
            continue
        base['region_key'] = k
        base['state_name'] = regions[k]['state_name']
        frames.append(base.merge(y, on='district', how='inner'))
        print(f'  {k:<18} {len(frames[-1]):>3} districts')
    W = pd.concat(frames, ignore_index=True)
    W.to_csv(f'{OUT}/mask_yield_panel_{YEAR}.csv', index=False)
    return W


# ── 2. census rice share ────────────────────────────────────────────────────
def census_rice_share(name_fixes):
    rows = []
    for f in sorted(glob.glob(f'{ROOT}/data/yield/DES-District-Data-For-*.csv')):
        x = pd.read_csv(f, encoding='utf-8-sig')
        sx = x[x.Season == 'Kharif']
        for col in [c for c in x.columns if c.startswith('Area-')]:
            if int(re.search(r'Area-(\d{4})', col).group(1)) != YEAR:
                continue
            t = sx[['State', 'District', 'Crop', col]].copy()
            t.columns = ['state_name', 'district', 'crop', 'area']
            t['area'] = pd.to_numeric(t.area, errors='coerce')
            rows.append(t)
    ca = pd.concat(rows, ignore_index=True).dropna(subset=['area'])
    ca = ca[(ca.area > 0) & (~ca.crop.isin(AGG_CROPS))].copy()
    ca['district'] = (ca.district.str.strip().str.title()
                      .str.replace(r'\s+', ' ', regex=True).replace(name_fixes))
    tot = ca.groupby(['state_name', 'district']).area.sum().rename('kharif_ha')
    ric = (ca[ca.crop == 'Rice'].groupby(['state_name', 'district']).area.sum()
           .rename('rice_ha'))
    o = pd.concat([tot, ric], axis=1).fillna({'rice_ha': 0}).reset_index()
    o['rice_share'] = o.rice_ha / o.kharif_ha
    return o[['state_name', 'district', 'rice_share']]


# ── statistics ──────────────────────────────────────────────────────────────
def pear(d, col, y='yield_kg_ha'):
    x = d[[col, y]].dropna()
    if len(x) < 4 or x[col].nunique() < 2:
        return np.nan, np.nan
    r = stats.pearsonr(x[col], x[y])
    return r.statistic, r.pvalue


def steiger(r_mask, r_raw, r_between, n):
    """Steiger's test for two dependent correlations sharing the yield variable,
    using the Olkin-Siotani covariance. A two-sample Fisher z is NOT valid here."""
    cov = ((r_between - 0.5 * r_mask * r_raw)
           * (1 - r_mask**2 - r_raw**2 - r_between**2) + r_between**3) / n
    cov_z = cov / ((1 - r_mask**2) * (1 - r_raw**2))
    q = np.arctanh(r_mask) - np.arctanh(r_raw)
    z = q / np.sqrt(2 / (n - 3) - 2 * cov_z)
    return z, 2 * (1 - stats.norm.cdf(abs(z)))


def ttest(v):
    v = pd.Series(v).dropna(); n = len(v)
    t, p = stats.ttest_1samp(v, 0)
    lo, hi = stats.t.interval(0.95, n - 1, loc=v.mean(),
                              scale=v.std(ddof=1) / np.sqrt(n))
    return dict(n=n, mean=v.mean(), lo=lo, hi=hi, p=p,
                pw=stats.wilcoxon(v).pvalue, pos=100 * (v > 0).mean())


def bh_survivors(pvals, alpha=0.05):
    p = np.sort(np.asarray(pvals, float)); m = len(p)
    adj = np.minimum.accumulate((p * m / np.arange(1, m + 1))[::-1])[::-1]
    return int((adj < alpha).sum()), int((p < alpha).sum())


def sr2(r):
    return np.sign(r) * r ** 2


# ── 3. state level ──────────────────────────────────────────────────────────
def state_level(W, labels):
    rows = []
    for k, g in W.groupby('region_key'):
        rec = {'region_key': k, 'state_name': labels.get(k, k), 'n_districts': len(g)}
        for col, (_, nm) in MASKS.items():
            rec[f'r_{nm}'], rec[f'p_{nm}'] = pear(g, col)
        rows.append(rec)
    T = pd.DataFrame(rows)
    T = T[T.r_raw.notna()].copy()
    for nm in ['ESRI', 'v1', 'v2', 'v3']:
        T[f'd_{nm}'] = T[f'r_{nm}'] - T.r_raw
        T[f'dsR2_{nm}'] = sr2(T[f'r_{nm}']) - sr2(T.r_raw)

    rep = pd.read_csv(f'{ROOT}/data/statewise_report_summary.csv')
    alias = {'Madhya Pradesh': 'mp', 'Uttar Pradesh': 'up', 'West Bengal': 'wb',
             'Jammu and Kashmir': 'jammu_kashmir', 'NCT of Delhi': 'delhi',
             'Daman and Diu': 'dadra_nagar_haveli'}
    rep['region_key'] = rep.state_rf.map(lambda s: alias.get(s, s.lower().replace(' ', '_')))
    T['n_rice_training_points'] = T.region_key.map(
        rep.set_index('region_key')['n_points_class_2'])
    T.to_csv(f'{DEL}/state_v1_v2_v3.csv', index=False)

    print(f'\n{"="*78}\nSTATE LEVEL  (n = {len(T)} states with a defined correlation)\n{"="*78}')
    print(f"{'comparison':<22}{'mean':>9}{'95% CI':>22}{'t p':>9}{'Wilcox p':>10}{'% above':>9}")
    print('-' * 81)
    for nm in ['ESRI', 'v1', 'v2', 'v3']:
        for pre, lab in [('d', 'Δr'), ('dsR2', 'ΔsR²')]:
            s = ttest(T[f'{pre}_{nm}'])
            print(f"{f'{nm} - raw ({lab})':<22}{s['mean']:>+9.4f}"
                  f"{f'[{s[chr(108)+chr(111)]:+.3f}, {s[chr(104)+chr(105)]:+.3f}]':>22}"
                  f"{s['p']:>9.4f}{s['pw']:>10.4f}{s['pos']:>8.0f}%")
    print()
    for a, b in [('v1', 'v2'), ('v1', 'v3'), ('v2', 'v3')]:
        s = ttest(T[f'r_{b}'] - T[f'r_{a}'])
        print(f"  {b} - {a}: mean {s['mean']:+.4f}  t p={s['p']:.4f}  "
              f"Wilcoxon p={s['pw']:.4f}  {b} better in "
              f"{int((T[f'r_{b}'] > T[f'r_{a}']).sum())}/{len(T)}")
    print()
    for nm in ['v1', 'v2', 'v3']:
        surv, nom = bh_survivors(T[f'p_{nm}'].dropna())
        print(f"  BH on per-state p({nm} vs yield): {nom} nominal, {surv} survive")
    return T


# ── 4. district level ───────────────────────────────────────────────────────
def district_level(W):
    r0, p0 = pear(W, 'raw_300m')
    rows = [dict(mask='raw', r=r0, p=p0, delta_r=np.nan, steiger_z=np.nan,
                 p_delta_r=np.nan, pixels=int(W.px_raw_300m.sum()),
                 area_Mha=W.px_raw_300m.sum() * PX_HA / 1e6, ratio_to_census=np.nan)]
    print(f'\n{"="*78}\nDISTRICT LEVEL  (pooled over {len(W)} districts, raw-yield scale)\n{"="*78}')
    print(f"{'mask':<8}{'r':>10}{'p':>12}{'Δr vs raw':>12}{'Steiger z':>11}"
          f"{'area Mha':>10}{'/census':>9}")
    print('-' * 72)
    print(f"{'raw':<8}{r0:>+10.4f}{p0:>12.3g}")
    for col, (_, nm) in MASKS.items():
        if nm == 'raw':
            continue
        r, p = pear(W, col)
        rb = stats.pearsonr(W.raw_300m, W[col]).statistic
        z, pz = steiger(r, r0, rb, len(W))
        area = W[f'px_{col}'].sum() * PX_HA / 1e6
        rows.append(dict(mask=nm, r=r, p=p, delta_r=r - r0, steiger_z=z, p_delta_r=pz,
                         pixels=int(W[f'px_{col}'].sum()), area_Mha=area,
                         ratio_to_census=area / CENSUS_RICE_MHA))
        print(f"{nm:<8}{r:>+10.4f}{p:>12.3g}{r-r0:>+12.4f}{z:>+11.2f}"
              f"{area:>10.1f}{area/CENSUS_RICE_MHA:>8.2f}x")
    pd.DataFrame(rows).to_csv(f'{DEL}/district_pooled_summary.csv', index=False)

    print('\npairwise Steiger between mask versions:')
    for a, b in [('jordi_300m', 'jordi_300m_v2'), ('jordi_300m', 'rice_v3'),
                 ('jordi_300m_v2', 'rice_v3')]:
        la, lb = MASKS[a][1], MASKS[b][1]
        ra = stats.pearsonr(W[a], W.yield_kg_ha).statistic
        rb_ = stats.pearsonr(W[b], W.yield_kg_ha).statistic
        z, p = steiger(rb_, ra, stats.pearsonr(W[a], W[b]).statistic, len(W))
        print(f'  {lb} vs {la}: {ra:+.4f} -> {rb_:+.4f}   z={z:+.2f}  p={p:.3g}')


# ── 5. rice-share quintiles ─────────────────────────────────────────────────
def quintiles(W):
    """Both variables are z-scored WITHIN STATE before pooling, so the quintile
    correlations describe within-state district ranking, not between-state levels."""
    V = W[W.rice_share.notna()].copy()
    Z = V.copy()
    for c in list(MASKS) + ['yield_kg_ha']:
        Z[c] = Z.groupby('region_key')[c].transform(
            lambda s: (s - s.mean()) / s.std(ddof=0) if s.std(ddof=0) > 0 else np.nan)
    V['q'] = pd.qcut(V.rice_share, 5, labels=False)
    rows = []
    for q in range(5):
        idx = V[V.q == q].index
        d = Z.loc[idx][list(MASKS) + ['yield_kg_ha']].dropna()
        s = V.loc[idx]
        rr = stats.pearsonr(d.raw_300m, d.yield_kg_ha).statistic
        rec = dict(quintile=f'Q{q+1}', share_min=round(s.rice_share.min(), 4),
                   share_max=round(s.rice_share.max(), 4),
                   share_median=round(s.rice_share.median(), 4),
                   n=len(d), n_states=s.region_key.nunique(), r_raw=rr)
        for col, (_, nm) in MASKS.items():
            if nm == 'raw':
                continue
            rv = stats.pearsonr(d[col], d.yield_kg_ha).statistic
            rec[f'r_{nm}'] = rv
            rec[f'dr_{nm}'] = rv - rr
        rows.append(rec)
    Q = pd.DataFrame(rows)
    Q.to_csv(f'{DEL}/quintile_v1_v2_v3.csv', index=False)
    print(f'\n{"="*78}\nRICE-SHARE QUINTILES  (z-scored within state)\n{"="*78}')
    print(f"{'q':<4}{'share':>14}{'n':>5}{'raw':>9}{'v1':>9}{'v2':>9}{'v3':>9}"
          f"{'Δr v1':>8}{'Δr v2':>8}{'Δr v3':>8}")
    print('-' * 83)
    for _, r in Q.iterrows():
        print(f"{r.quintile:<4}{f'{r.share_min:.2f}-{r.share_max:.2f}':>14}{int(r.n):>5}"
              f"{r.r_raw:>+9.4f}{r.r_v1:>+9.4f}{r.r_v2:>+9.4f}{r.r_v3:>+9.4f}"
              f"{r.dr_v1:>+8.3f}{r.dr_v2:>+8.3f}{r.dr_v3:>+8.3f}")
    return Q


# ── 6. figures ──────────────────────────────────────────────────────────────
def fig_quintile(Q):
    fig, axes = plt.subplots(1, 2, figsize=(21, 9))
    ax = axes[0]
    ax.plot(Q.share_max, Q.r_raw, 'o-', lw=3.5, ms=13, color='#3778bf', label='raw GCVI (no mask)')
    ax.plot(Q.share_max, Q.r_v1, 's--', lw=2.2, ms=10, color='#9e9e9e', alpha=.9, label='rice mask v1')
    ax.plot(Q.share_max, Q.r_v2, 'D-', lw=3.5, ms=13, color='#e07b20', label='rice mask v2')
    ax.plot(Q.share_max, Q.r_v3, '^-', lw=3.5, ms=14, color='#2ca02c', label='rice mask v3')
    ax.axhline(0, color='k', lw=1.2, ls=':')
    ax.set_ylabel('pooled r with yield (z-scored within state)', fontsize=18)
    ax.set_xlabel('upper bound of census rice share in the quintile', fontsize=18)
    ax.set_title('Correlation with yield, by rice-share quintile', fontsize=20)
    ax = axes[1]
    w, x = 0.26, np.arange(5)
    for i, (c, lab, col) in enumerate([('dr_v1', 'v1', '#9e9e9e'),
                                       ('dr_v2', 'v2', '#e07b20'),
                                       ('dr_v3', 'v3', '#2ca02c')]):
        ax.bar(x + (i - 1) * w, Q[c], w, color=col, edgecolor='black', lw=.8,
               label=f'rice mask {lab}')
        for xi, v in zip(x + (i - 1) * w, Q[c]):
            ax.annotate(f'{v:+.2f}', (xi, v), xytext=(0, 4), textcoords='offset points',
                        ha='center', fontsize=10, rotation=90)
    ax.axhline(0, color='k', lw=1.2)
    ax.set_xticks(x)
    ax.set_xticklabels([f"Q{i+1}\n{r.share_min:.2f}–{r.share_max:.2f}\nn={int(r.n)}"
                        for i, (_, r) in enumerate(Q.iterrows())], fontsize=12)
    ax.set_ylabel('Δr  (masked − raw)', fontsize=18)
    ax.set_xlabel('census rice-share quintile', fontsize=18)
    ax.set_title('Mask benefit by quintile', fontsize=20)
    for a_ in axes:
        a_.grid(alpha=.3); a_.tick_params(labelsize=14); a_.legend(fontsize=14)
    fig.suptitle(f'Rice-share quintile analysis — mask versions v1, v2, v3\n'
                 f'{int(Q.n.sum())} districts, Kharif {YEAR}, 300 m, z-scored within state',
                 y=1.03, fontsize=23, linespacing=1.3)
    plt.tight_layout()
    plt.savefig(f'{DEL}/quintile_comparison_v1_v2_v3.png', dpi=160, bbox_inches='tight')
    plt.close(); print('  quintile_comparison_v1_v2_v3.png')


def fig_state_scatter(T, mask_col, label, outfile):
    d = T.dropna(subset=['r_raw', f'r_{mask_col}', 'r_ESRI'])
    vals = pd.concat([d.r_raw, d.r_ESRI, d[f'r_{mask_col}']]).dropna()
    LO, HI = vals.min() - .10, vals.max() + .10
    pts_max = float(np.nanmax(d.n_rice_training_points))

    def bubble(n, lo=90., hi=1500.):
        s = np.sqrt(np.where(np.isfinite(np.asarray(n, float)), n, 0.))
        return lo + (hi - lo) * (s / np.sqrt(pts_max))

    def a2m(a):
        return np.sqrt(np.asarray(a, float) / (np.pi / 4))

    def stat_line(v):
        s = ttest(v)
        return (f"mean Δr = {s['mean']:+.3f}  [{s['lo']:+.3f}, {s['hi']:+.3f}]  "
                f"p = {s['p']:.4f}  ·  {s['pos']:.0f}% above")

    fig, axes = plt.subplots(1, 2, figsize=(27, 14.5))
    spec = [('r_ESRI', 'ESRI-cropland GCVI vs yield', 'ESRI cropland  vs  no mask'),
            (f'r_{mask_col}', 'Rice-masked GCVI vs yield', f'Rice crop mask ({label})  vs  no mask')]
    for ax, (col, ylab, title) in zip(axes, spec):
        ax.fill_between([LO, HI], [LO, HI], HI, color='#2ca02c', alpha=.06, zorder=0)
        ax.fill_between([LO, HI], LO, [LO, HI], color='#c0504d', alpha=.06, zorder=0)
        ax.plot([LO, HI], [LO, HI], ls='--', c='grey', lw=1.8, zorder=1)
        ax.axhline(0, color='k', lw=.8, ls=':'); ax.axvline(0, color='k', lw=.8, ls=':')
        ax.set_xlim(LO, HI); ax.set_ylim(LO, HI); ax.set_aspect('equal')
        ax.grid(alpha=.3); ax.tick_params(labelsize=17)
        up = d[col] > d.r_raw; kn = d.n_rice_training_points.notna()
        for sel, c in [(up, '#2ca02c'), (~up, '#c0504d')]:
            m = sel & kn
            if m.any():
                ax.scatter(d.r_raw[m], d[col][m], s=bubble(d.n_rice_training_points[m]),
                           color=c, ec='white', lw=1.3, alpha=.85, zorder=3)
            m = sel & ~kn
            if m.any():   # unknown training-point count: hollow, so it is not read as zero
                ax.scatter(d.r_raw[m], d[col][m], s=144, facecolors='none',
                           edgecolors=c, lw=2.2, ls='--', zorder=3)
        for _, r in d.iterrows():
            ax.annotate(r.state_name, (r.r_raw, r[col]), fontsize=14, ha='center',
                        textcoords='offset points', xytext=(0, 16), zorder=5,
                        path_effects=[pe.withStroke(linewidth=3.2, foreground='white')])
        ax.set_xlabel('r  —  raw GCVI vs yield', fontsize=22)
        ax.set_ylabel(f'r  —  {ylab}', fontsize=22)
        ax.set_title(f'{title}   (n = {len(d)} states)\n{stat_line(d[col] - d.r_raw)}',
                     fontsize=26, linespacing=1.5)
        ax.text(.03, .97, 'mask BETTER', transform=ax.transAxes, va='top',
                fontsize=19, color='#2ca02c', fontweight='bold')
        ax.text(.97, .04, 'no mask BETTER', transform=ax.transAxes, ha='right',
                fontsize=19, color='#c0504d', fontweight='bold')
    h = [Line2D([], [], marker='o', ls='', markersize=a2m(bubble(np.array([t]))[0]),
                markerfacecolor='#999', markeredgecolor='white', label=f'{t:,}')
         for t in [50, 500, 2000, 4000]]
    h.append(Line2D([], [], marker='o', ls='', markersize=a2m(144), markerfacecolor='none',
                    markeredgecolor='#555', markeredgewidth=2.2, label='no count'))
    axes[1].legend(handles=h, title='rice training points', loc='lower right', fontsize=15,
                   title_fontsize=16, labelspacing=1.7, borderpad=1.1,
                   handletextpad=1.6, framealpha=.95)
    fig.suptitle(f'State-level correlation change: ESRI cropland vs rice crop type mask ({label})',
                 y=1.02, fontsize=32)
    plt.tight_layout(); plt.savefig(outfile, dpi=300, bbox_inches='tight')
    plt.close(); print(f'  {os.path.basename(outfile)}')


def fig_maps(cfg, fk, states):
    """One India-wide map per mask, national outline only, shared colour scale."""
    regions = cfg['REGIONS']
    g = pd.concat([gpd.read_file(regions[k]['shp']).to_crs('EPSG:4326') for k in states],
                  ignore_index=True)
    g = gpd.GeoDataFrame(g, crs='EPSG:4326')
    g = g[g.geometry.notna() & ~g.geometry.is_empty]
    g['geometry'] = g.geometry.buffer(0)
    eps = 0.01                        # ~1 km, closes sliver gaps between state files
    outline = gpd.GeoSeries([unary_union(g.geometry.buffer(eps).values).buffer(-eps)],
                            crs='EPSG:4326')
    xmin, ymin, xmax, ymax = outline.total_bounds
    names = {'raw_300m': '01_raw_no_mask', 'esri_300m': '02_esri_cropland_mask',
             'jordi_300m': '03_rice_crop_mask', 'jordi_300m_v2': '04_rice_crop_mask_v2',
             'rice_v3': '03_rice_crop_mask_v3'}
    for col, (suffix, _) in MASKS.items():
        fig, ax = plt.subplots(figsize=(13, 13))
        for k in states:
            p = f'{ROOT}/data/gcvi/peak_gcvi_kharif_{YEAR}_{fk[k]}_{suffix}.tif'
            if not os.path.exists(p):
                continue
            with rasterio.open(p) as s:
                a = s.read(1).astype('float32'); b = s.bounds
            a[~np.isfinite(a)] = np.nan
            a = a[::MAP_DECIM, ::MAP_DECIM]
            if np.isfinite(a).any():
                ax.imshow(a, extent=[b.left, b.right, b.bottom, b.top], cmap='RdYlGn',
                          vmin=VMIN, vmax=VMAX, interpolation='nearest', zorder=2)
            del a
        outline.boundary.plot(ax=ax, color='#222', linewidth=.7, zorder=3)
        ax.set_xlim(xmin - .3, xmax + .3); ax.set_ylim(ymin - .3, ymax + .3)
        ax.set_aspect('equal'); ax.axis('off')
        fig.savefig(f'{DEL}/{names[col]}.png', dpi=220, bbox_inches='tight',
                    pad_inches=.02, transparent=True)
        plt.close(); print(f'  {names[col]}.png')


# ── main ────────────────────────────────────────────────────────────────────
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--no-extract', action='store_true',
                    help='reuse outputs/mask_yield_panel_2023.csv')
    ap.add_argument('--no-maps', action='store_true', help='skip the India-wide maps')
    args = ap.parse_args()
    os.makedirs(DEL, exist_ok=True)

    cfg = load_project_config()
    fk = file_keys(cfg['REGIONS'])
    states = sorted(k for k in fk if k in cfg['REGIONS'])
    print(f'{len(states)} states with a 300 m export')

    cache = f'{OUT}/mask_yield_panel_{YEAR}.csv'
    if args.no_extract and os.path.exists(cache):
        W = pd.read_csv(cache); print(f'reusing {os.path.basename(cache)}')
    else:
        print('\nextracting district means (slow, reads every TIF)...')
        W = build_panel(cfg, fk, states)

    W = W.merge(census_rice_share(cfg['NAME_FIXES']),
                on=['state_name', 'district'], how='left')
    print(f'\n{len(W)} districts, {W.region_key.nunique()} states; '
          f'rice share matched for {W.rice_share.notna().sum()}')
    for col, (_, nm) in MASKS.items():
        if nm != 'raw':
            print(f'  districts with {nm} mean exactly 0 (KEEP): {int((W[col] == 0).sum())}')

    T = state_level(W, cfg['REGION_LABELS'])
    district_level(W)
    Q = quintiles(W)

    print('\nfigures:')
    fig_quintile(Q)
    fig_state_scatter(T, 'v1', 'v1', f'{DEL}/state_level_correlation_scatter.png')
    fig_state_scatter(T, 'v3', 'v3', f'{DEL}/state_level_correlation_scatter_v3.png')
    if not args.no_maps:
        fig_maps(cfg, fk, states)
    print(f'\ndone -> {DEL}')


if __name__ == '__main__':
    main()
