#!/usr/bin/env python3
"""Builds docs/fonts/IntersliceWordmark.woff2, the wordmark face, from Zx Gamut.

Not a build step: the site ships the .woff2 this writes. Run it by hand only when the
wordmark's letterforms or kerning change, then commit the font and paste the two lockup
constants it prints into docs/index.html (see "Wordmark lockup" in CLAUDE.md).

    uv run --with fonttools --with brotli tools/wordmark_font.py 'ZxGamut[wght].woff2' docs/fonts/IntersliceWordmark.woff2

Source: https://github.com/0xType/Gamut, fonts/variable/ZxGamut[wght].woff2 (SIL OFL 1.1,
no Reserved Font Name; a modified font still gets its own name). What changes:
- the lowercase i loses its dot, and its stem's top gets the same cut as Gamut's l and t
  (a short flat at the left, then a slope down to the right edge), per weight master;
- the l is cut down to the t's height, keeping its own cut;
- the nine letter pairs of "interslice" are kerned for the wordmark's two weights (KERN).
Everything else, including every other glyph's spacing and kerning, is Gamut's.
"""
import sys
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._g_l_y_f import Glyph
from fontTools.ttLib.tables.TupleVariation import TupleVariation
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib.tables import otTables as ot
from fontTools.otlLib.builder import buildPairPosGlyphsSubtable, buildValue
from fontTools.varLib.builder import buildVarData, buildVarDevTable, buildVarRegion

# Kerning of the name, in font units (2048/em), as the total between the two letters at
# wght 800 (the tube) and wght 900 (paper). These replace Gamut's own values for the nine
# pairs; the page's -0.04em tracking comes on top. What they were tuned to, as the narrowest
# white between the two letters from baseline to x-height (900 / 800, units):
#   i|n and l|i, stem to stem           136 / 151   (they were 126 and 142: now one rhythm)
#   e|r, s|l, i|c, round against stem    76 /  84
#   n|t, t|e, r|s, c|e, corners          61-64 / 68-71   (n|t was 7: the t's bar ran into the n)
KERN = {            # pair: (at 800, at 900)
    ('i', 'n'): (11, 10),
    ('n', 't'): (-12, 1),
    ('t', 'e'): (-24, -7),
    ('e', 'r'): (1, 4),
    ('r', 's'): (-27, -24),
    ('s', 'l'): (-15, -8),
    ('l', 'i'): (-6, -6),
    ('i', 'c'): (8, 14),
    ('c', 'e'): (-38, -26),
}

src, out = sys.argv[1:3]
f = TTFont(src, recalcTimestamp=False)   # same input, same bytes out
glyf, gvar = f['glyf'], f['gvar']

def masters(name):
    """Full point coordinates of a glyph at default, wght min, wght max (deltas are explicit
    for every point we read, or IUP-inferred from equal coordinates, as checked below)."""
    base = [tuple(p) for p in glyf[name].getCoordinates(glyf)[0]]
    out = {'default': base}
    for tv in gvar.variations[name]:
        key = 'min' if tv.axes['wght'][1] < 0 else 'max'
        d = tv.coordinates
        out[key] = [(x + (d[i] or (0, 0))[0], y + (d[i] or (0, 0))[1]) for i, (x, y) in enumerate(base)]
    return out

# The l's top: points 2 (top-left), 3 (end of the flat), 4 (top-right, lower). All three
# carry explicit deltas in both masters, so masters() is exact for them.
L = masters('l')
cut = {}
for m, p in L.items():
    (x0, y0), (xf, yf), (x1, y1) = p[2], p[3], p[4]
    assert y0 == yf
    cut[m] = (xf - x0, (yf - y1) / (x1 - xf))   # flat width, slope (units down per unit right)

# The i's stem: points 0..3 = (left,0) (left,top) (right,top) (right,0). Its deltas are sparse:
# 0 and 2 are untouched and IUP-infer from neighbours with equal coordinates (0 takes 1's x
# and 3's y; 2 takes 1's y and 3's x), so stem left/right per master are those of points 1 and 3.
I = masters('i')
stemx = {}
for tv in gvar.variations['i']:
    m = 'min' if tv.axes['wght'][1] < 0 else 'max'
    d = tv.coordinates
    assert d[0] is None and d[2] is None and d[1][1] == 0 and d[3][1] == 0
    stemx[m] = (I['default'][1][0] + d[1][0], I['default'][3][0] + d[3][0])
stemx['default'] = (I['default'][1][0], I['default'][3][0])
top = I['default'][1][1]

def new_points(m):
    left, right = stemx[m]
    flat, slope = cut[m]
    xf = left + flat
    return [(left, 0), (left, top), (xf, top), (right, round(top - (right - xf) * slope)), (right, 0)]

pts = {m: new_points(m) for m in ('default', 'min', 'max')}
pen = TTGlyphPen(None)
pen.moveTo(pts['default'][0])
for p in pts['default'][1:]: pen.lineTo(p)
pen.closePath()
glyf['i'] = pen.glyph()
glyf['i'].recalcBounds(glyf)
# The left side bearing in hmtx was the dot's (it overhung the stem); renderers place a glyph
# by that number, so it has to follow the new outline or the stem lands left of where it is drawn.
f['hmtx']['i'] = (f['hmtx']['i'][0], glyf['i'].xMin)

new_vars = []
for tv in gvar.variations['i']:
    m = 'min' if tv.axes['wght'][1] < 0 else 'max'
    phantom = [c or (0, 0) for c in tv.coordinates[-4:]]
    deltas = [(a[0] - b[0], a[1] - b[1]) for a, b in zip(pts[m], pts['default'])]
    new_vars.append(TupleVariation(dict(tv.axes), deltas + phantom))
gvar.variations['i'] = new_vars

# The l comes down to the t's height: its three top points (2, 3, 4) drop by the difference
# between the two tops, per master, so the cut keeps its shape. Every l point has explicit deltas.
T = masters('t')
lbase = L['default']
drop = {m: L[m][2][1] - T[m][5][1] for m in L}     # t's point 5 is the top of its stem
assert all(T[m][5][1] == T[m][6][1] for m in T)
lnew = {m: [(x, y - drop[m]) if i in (2, 3, 4) else (x, y) for i, (x, y) in enumerate(L[m])] for m in L}
coords = glyf['l'].coordinates
for i, xy in enumerate(lnew['default']): coords[i] = xy
glyf['l'].recalcBounds(glyf)
for tv in gvar.variations['l']:
    m = 'min' if tv.axes['wght'][1] < 0 else 'max'
    for i in range(len(lbase)):
        tv.coordinates[i] = (lnew[m][i][0] - lnew['default'][i][0], lnew[m][i][1] - lnew['default'][i][1])

# Kerning. Gamut's kern lookup 0 is [glyph pairs, glyph pairs, classes]; within a lookup the
# first subtable that holds the pair wins, so a new glyph-pair subtable in front overrides just
# these nine pairs. Each value keeps Gamut's own figure at wght 400 and below (so the lighter
# weights stay as designed) and reaches the tuned figures at 800 and 900 through two deltas:
# Gamut's existing 400..900 region, plus a new region peaking at 800 (normalized 0.8).
gpos, store = f['GPOS'].table, f['GDEF'].table.VarStore
kern0 = gpos.LookupList.Lookup[0]
assert [fr.FeatureTag for fr in gpos.FeatureList.FeatureRecord] == ['kern'] and kern0.LookupType == 2
regions = [[(a.StartCoord, a.PeakCoord, a.EndCoord) for a in r.VarRegionAxis] for r in store.VarRegionList.Region]
assert regions == [[(-1.0, -1.0, 0.0)], [(0.0, 1.0, 1.0)]]
N800 = (800 - 400) / (900 - 400)

def gamut_kern(a, b):
    """(value at 400, delta at wght min) of Gamut's own kerning for a pair."""
    for st in kern0.SubTable:
        cov = st.Coverage.glyphs
        if a not in cov: continue
        if st.Format == 1:
            v = next((r.Value1 for r in st.PairSet[cov.index(a)].PairValueRecord if r.SecondGlyph == b), None)
            if v is None: continue
        else:
            v = st.Class1Record[st.ClassDef1.classDefs.get(a, 0)].Class2Record[st.ClassDef2.classDefs.get(b, 0)].Value1
        dmin, dev = 0, getattr(v, 'XAdvDevice', None)
        if dev is not None:
            vd = store.VarData[dev.StartSize]
            dmin = dict(zip(vd.VarRegionIndex, vd.Item[dev.EndSize])).get(0, 0)
        return getattr(v, 'XAdvance', 0) or 0, dmin
    return 0, 0

store.VarRegionList.Region.append(buildVarRegion({'wght': (0.0, N800, 1.0)}, ['wght']))
store.VarRegionList.RegionCount = len(store.VarRegionList.Region)
items, pairs = [], {}
for (a, b), (k800, k900) in KERN.items():
    base, dmin = gamut_kern(a, b)
    dmax = k900 - base
    d800 = round(k800 - base - N800 * dmax)
    pairs[(a, b)] = (buildValue({'XAdvance': base, 'XAdvDevice': buildVarDevTable((len(store.VarData) << 16) + len(items))}), None)
    items.append([dmin, dmax, d800])
    print(f'kern {a}{b}: 400 {base:4d}  min {dmin:+4d}  max {dmax:+4d}  800-region {d800:+4d}  -> 800 {base + d800 + N800 * dmax:.1f}  900 {base + dmax}')
store.VarData.append(buildVarData([0, 1, 2], items, optimize=False))
store.VarDataCount = len(store.VarData)
kern0.SubTable.insert(0, buildPairPosGlyphsSubtable(pairs, f.getReverseGlyphMap(), valueFormat1=0x44, valueFormat2=0))
kern0.SubTableCount = len(kern0.SubTable)

# A derivative gets its own name.
for r in f['name'].names:
    s = r.toUnicode()
    if r.nameID in (1, 4, 16): r.string = s.replace('Zx Gamut', 'Interslice Wordmark')
    elif r.nameID in (3, 6): r.string = s.replace('ZxGamut', 'IntersliceWordmark')
for r in f['name'].names:
    if r.nameID == 25: r.string = 'IntersliceWordmark'
f.flavor = 'woff2'
f.save(out)

# The lockup's two measured CSS constants, per medium (index.html: .wordmark). Taken from the
# outlines and advances: canvas measureText's ink bounds are quantized to 1/64 em in Chromium
# at large sizes, which is 2-3 px of tagline at full size.
from fontTools.varLib import instancer
from fontTools.pens.boundsPen import BoundsPen
NAME, TAG, NAME_TRACK, TAG_SIZE, UPM = 'interslice', 'SYSTEMS', -0.04, 0.27, f['head'].unitsPerEm
assert not any(gamut_kern(a, b) != (0, 0) for a, b in zip(TAG, TAG[1:])), 'the tagline has kerning: add it to its ink width'
def run(text, wght, kern):
    """Ink left edge, ink width and box width (units) of a line of text with no tracking."""
    inst = instancer.instantiateVariableFont(TTFont(out), {'wght': wght})
    gs, cmap, hmtx = inst.getGlyphSet(), inst.getBestCmap(), inst['hmtx']
    names = [cmap[ord(c)] for c in text]
    def bounds(g):
        bp = BoundsPen(gs); gs[g].draw(bp); return bp.bounds
    pen_x = sum(hmtx[g][0] for g in names[:-1]) + sum(kern)       # origin of the last glyph
    left, right = bounds(names[0])[0], pen_x + bounds(names[-1])[2]
    return left, right - left, pen_x + hmtx[names[-1]][0]
print('lockup constants for docs/index.html:')
for medium, name_w, tag_w, col in (('paper', 900, 200, 1), ('tube ', 800, 400, 0)):
    track = NAME_TRACK * UPM
    left, ink, box = run(NAME, name_w, [KERN[p][col] for p in zip(NAME, NAME[1:])])
    ink += track * (len(NAME) - 1); box += track * len(NAME)      # CSS tracks after every letter
    _, tag_ink, _ = run(TAG, tag_w, [])
    nudge = (left + (left + ink) - box) / UPM                      # left bearing + right overshoot
    tag_track = (ink - TAG_SIZE * tag_ink) / (len(TAG) - 1) / (TAG_SIZE * UPM)
    print(f'  {medium} {name_w}/{tag_w}:  --wm-tag-track: {tag_track:.3f}em;  --wm-name-nudge: {nudge:.3f}em;   (name ink {ink / UPM:.4f}em)')
