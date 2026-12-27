"""Model how vf_colorspace carries state from frame to frame.

A hand translation of create_filtergraph() in FFmpeg 9.0.2. It tracks which tags each
cached item was built from, not pixel values. ANCHORS ties it to the real source, so a
changed file fails the tests. The result of a frame is compared with a new filter that
only ever saw that frame.
"""
from types import SimpleNamespace as NS

UNSET = 2                                   # AVCOL_*_UNSPECIFIED for all three tags
BT709, BT601, BT2020, SRGB, GAMMA22 = 1, 6, 9, 13, 4
TV, PC = 1, 2

ANCHORS = (
    'if (in->color_primaries  != s->in_prm)  s->in_primaries  = NULL;',
    'if (in->color_trc        != s->in_trc)  s->in_txchr      = NULL;',
    'if (out->color_trc       != s->out_trc) s->out_txchr     = NULL;',
    'in->color_range      != s->in_rng)  s->in_lumacoef   = NULL;',
    'if (out->color_range     != s->out_rng) s->rgb2yuv       = NULL;',
    's->in_trc = s->user_itrc;',
    'if (!s->rgb2rgb_passthrough && !s->lin_lut) {',
    's->yuv2yuv_fastmode = s->rgb2rgb_passthrough && fmt_identical;',
    'if (!s->yuv2yuv_passthrough) {',
    'if (s->yuv2yuv_fastmode && (redo_yuv2rgb || redo_rgb2yuv)) {',
    'if (s->yuv2yuv_passthrough) {\n        res = av_frame_copy(out, in);',
)


class Filter:
    """tables: 'upstream' (two), 'direct' (patch 0001) or 'reuse' (compose in place).
    keep: compare the tag in use (patch 0003). pending: keep unfinished work (patch 0004)."""

    def __init__(self, override=None, out=(BT709, BT709, BT709, TV), same_format=False,
                 same_depth=True, tables='upstream', keep=False, pending=False):
        self.o = {'prm': None, 'trc': None, 'csp': None, 'rng': None, **(override or {})}
        self.out, self.same_format, self.same_depth = out, same_format, same_depth
        self.tables, self.keep, self.pending = tables, keep, pending
        self.s = NS(in_prm=0, out_prm=0, in_trc=0, out_trc=0, in_csp=0, in_rng=0, out_rng=0,
                    prm=None, txi=None, txo=None, luma=None, match=False, matrix=None,
                    lut=None, yuv2rgb=None, rgb2yuv=None, yuv2yuv=None)
        self.builds = 0

    def used(self, tag, frame):
        return self.o[tag] if self.o[tag] is not None else frame[tag]

    def frame(self, prm, trc, csp=BT709, rng=TV):
        """Return what this frame would be converted with. None marks a null function."""
        s, f = self.s, {'prm': prm, 'trc': trc, 'csp': csp, 'rng': rng}
        oprm, otrc, ocsp, orng = self.out
        if orng is None:                    # no range option: the output copies the input tag
            orng = rng
        if prm != s.in_prm or oprm != s.out_prm:
            s.prm = None
        if (self.used('trc', f) if self.keep else trc) != s.in_trc:
            s.txi = None
        if otrc != s.out_trc:
            s.txo = None
        if csp != s.in_csp or rng != s.in_rng:
            s.luma = None
        if orng != s.out_rng:
            s.rgb2yuv = None

        if s.prm is None:
            s.in_prm, s.out_prm, s.prm = self.used('prm', f), oprm, True
            s.match = s.in_prm == s.out_prm
            if not s.match:
                s.matrix = (s.in_prm, s.out_prm)
        if s.txi is None:
            s.lut, s.in_trc, s.txi = None, self.used('trc', f), True
        if s.txo is None:
            s.lut, s.out_trc, s.txo = None, otrc, True
        plain = s.match and s.in_trc == s.out_trc
        if not plain and s.lut is None:
            self.builds += 1
            s.lut = (s.in_trc, s.out_trc, self.tables == 'reuse' and s.match)

        redo_in = redo_out = False
        if s.luma is None:
            s.in_csp, s.in_rng, s.luma = self.used('csp', f), self.used('rng', f), True
            redo_in = True
        if s.rgb2yuv is None:
            s.out_rng, redo_out = orng, True

        fast = plain and self.same_format
        if fast and s.in_rng == s.out_rng and s.in_csp == ocsp and self.same_depth:
            if self.pending and redo_in:
                s.luma = None
            return 'copy'
        if redo_in:
            s.yuv2rgb = (s.in_csp, s.in_rng)
        if redo_out:
            s.rgb2yuv = (ocsp, s.out_rng)
        if (self.same_format if self.pending else fast) and (redo_in or redo_out):
            s.yuv2yuv = (s.yuv2rgb, s.rgb2yuv)
        if fast:
            return 'yuv2yuv', s.yuv2yuv
        return 'rgb', s.yuv2rgb, () if plain else self.steps(), s.rgb2yuv

    def steps(self):
        a, b, composed = self.s.lut
        first = [('linear', a), ('encode', b)] if composed else [('linear', a)]
        if self.s.match:                    # "reuse" skips the second pass, right or wrong
            return tuple(first if self.tables == 'reuse' else [('linear', a), ('encode', b)])
        return (*first, ('matrix', *self.s.matrix), ('encode', b))


def fresh(frame, **options):
    return Filter(**options).frame(*frame)


# Studio's options: ispace, iprimaries, itrc and irange are fixed, 4:4:4 in, 4:2:2 or 4:2:0 out.
STUDIO = dict(override={'prm': BT709, 'trc': SRGB, 'csp': BT709, 'rng': TV})


def png_tags(srgb, chrm, gama):
    """Tags set by populate_avctx_color_fields() for headers that Studio admits."""
    if srgb:
        return BT709, SRGB
    return (BT709 if chrm else UNSET), (GAMMA22 if gama else UNSET)
