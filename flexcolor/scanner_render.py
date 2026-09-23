"""Bit-exact FlexColor 4.8.9 scanner renderer for the proven X5/949 path."""

from __future__ import annotations

import base64
from functools import cache
import hashlib
import lzma
import math
import struct

import numpy as np

from .scanner_fff import (
    T_B4C3,
    T_B4C7,
    T_C519,
    T_C51A,
    T_C621,
    T_IMAGEWIDTH,
    T_IMAGELENGTH,
    UnsupportedFFF,
)
from .inversion import (
    C519_PLAIN_RGB_LUT_SHA256 as RGB_LUT_SHA256,  # noqa: F401
    # Retain the established scanner_render compatibility re-exports.
    LIGHTNESS_8_LUT_SHA256,  # noqa: F401
    LIGHTNESS_15_LUT_SHA256,  # noqa: F401
    _COLOR_CORR_RED_100,
    _apply_c519_color_controls,  # noqa: F401
    _apply_c519_lightness,  # noqa: F401
    _c519_gamma_lut,
    _c519_four_point_lut,
    _c519_highshadow_input,
    _c519_limit_rising_slope,
    _c519_outer_negative_lut,
    _c519_single_point_lut,
    _c519_truncate_u14,
    _compile_c519_color_controls,  # noqa: F401
    apply_c519_post_lut_color_controls,  # noqa: F401
    apply_c519_rgb14_tail,
    c519_plain_rgb_luts as _build_c519_plain_rgb_luts,
    c519_lightness_lut,  # noqa: F401
    map_rgb14_luts,  # noqa: F401
)
from .scanner_noise import reduce_aligned, reduce_unaligned
from .scanner_preprocess import correct_pixel_plane
from .scanner_selector import replay_selector
from .scanner_direct import _apply_usm_rgb14_rows
from .scanner_curves import raw_lut


WIDTH = 72
HEIGHT = 56
STRIDE = 512
ACTIVE_WIDTH = 40
ACTIVE_HEIGHT = 24
PROVEN_ACTIVE_SIZES = {
    (ACTIVE_WIDTH, ACTIVE_HEIGHT),
    (42, 26),
    (81, 49),
    (81, 50),
    (82, 49),
    (82, 50),
    (83, 51),
    (84, 49),
    (86, 49),
    (80, 48),
    (96, 80),
    (104, 80),
    (250, 130),
    (482, 26),
    (320, 240),
    (640, 480),
    (1024, 1024),
    (1024, 1026),
    (1024, 1248),
    (1024, 1250),
    (1024, 2510),
    (1026, 1024),
    (1026, 1026),
    (1472, 1472),
    (2048, 2510),
}
_EXACT_ALIGNED_NOISE_WIDTHS = frozenset((72, 112, 128, 136, 352))

_SUPPORTED_CORRECTION = {
    "InputProfile": "Flextight X5 & 949",
    "RGBProfile": "sRGB Color Space Profile.icm",
}
_C519_USM_KEYS = (
    "ApplyUSM",
    "USMAmount",
    "USMRadius",
    "USMDarkLimit",
    "USMNoiseLimit",
    "USMColFactor",
)
_C519_USM_DEFAULT = (True, 0, 10, 10, 0, (100, 100, 100))
_C519_USM_ACTIVE_OFF = (False, 250, 10, 10, 0, (100, 100, 100))
_C519_USM_ACTIVE_ON = (True, 250, 10, 10, 0, (100, 100, 100))
_C519_COLOR_TEMPERATURE_MULTIPLIERS = {
    2000: (4096, 5219, 35956),
    3200: (4096, 4339, 9707),
    4000: (4096, 4136, 6418),
    6500: (4741, 4594, 4096),
    10000: (6292, 6125, 4096),
}
_C519_3200_TINT_MULTIPLIERS = {
    "0x0.0p+0": (4096, 4339, 9707),
    "0x1.47ae147ae147bp-7": (4096, 4532, 7691),
    "-0x1.47ae147ae147bp-7": (4096, 4157, 13318),
}
_C519_INERT_TINT_HEX = "0x1.47ae147ae147bp-7"
_C519_ZERO_TINT_HEX = "0x0.0p+0"
_PROVEN_C519_GRADATION_SLIDER_SIGNATURES = frozenset({
    (0, 0, 0),
    (10, 0, 0),
    (0, 10, 0),
    (0, 0, 10),
})
_PROVEN_C519_COLOR_NOISE_SIGNATURES = frozenset({
    # Radius present, value, ApplyCNFilter present, value.
    (True, 0, False, None),
    (True, 0, True, True),
    (True, 1, False, None),
    (True, 2, False, None),
    (True, 10, False, None),
    (True, 10, True, False),
})
_PROVEN_C519_MODE1_DEFAULT_FIELD_SIGNATURES = frozenset({
    # EnhancedShadow present/value, SoftProof present/value,
    # VignetteAmount present/value.
    (True, False, False, None, False, None),
    (True, True, False, None, False, None),
    (False, None, True, False, False, None),
    (False, None, True, True, False, None),
    (False, None, False, None, True, 0),
    (False, None, False, None, True, 100),
    (False, None, False, None, True, 200),
    (True, False, True, False, True, 100),
})
_PROVEN_C519_MODE0_DEFAULT_FIELD_SIGNATURES = frozenset({
    (False, None, True, False, False, None),
    (False, None, True, True, False, None),
})
_C519_PROFILE_FIELDS = (
    "streamableVersion", "VRefNum", "ParID", "Name", "Path", "ReadOnly",
    "Type", "Creator",
)
_C519_CMYK_PROFILE_SIGNATURES = frozenset({
    (1, 0, 0, ".dfC:", "", False, 0, 0),
    (1, 0, 0, "Hasselblad 330Skel 30K75", "", False, 0, 0),
})
_C519_GRAY_PROFILE_SIGNATURES = frozenset({
    (1, 0, 0, ".dfG:", "", False, 0, 0),
    (1, 0, 0, "Hasselblad Gray", "", False, 0, 0),
})
_PROVEN_C519_INERT_SIGNATURES = frozenset({
    # ApplyDust present/value, DustLevel present/value, CMYK, Gray,
    # NoiseFilterBias present/value.
    (False, None, False, None, False, None, False, None, False, None),
    (True, True, False, None, False, None, False, None, False, None),
    (True, False, False, None, False, None, False, None, False, None),
    (False, None, True, 0, False, None, False, None, False, None),
    (False, None, True, 50, False, None, False, None, False, None),
    (True, True, True, 50, False, None, False, None, False, None),
    (True, False, True, 50, False, None, False, None, False, None),
    (True, True, False, None, False, None, False, None, True, 0),
    *(
        (False, None, False, None, True, signature, False, None, False, None)
        for signature in _C519_CMYK_PROFILE_SIGNATURES
    ),
    *(
        (False, None, False, None, False, None, True, signature, False, None)
        for signature in _C519_GRAY_PROFILE_SIGNATURES
    ),
})
_SUPPORTED_CURVE_GAMMA = {
    (0, 2.2),
    (1, 2.2),
    (2, 1.0),
    (2, 1.8),
    (2, 2.0),
    (2, 2.1),
    (2, 2.2),
    (2, 2.4),
    (2, 4.0),
    (3, 2.2),
    (4, 2.0),
    (4, 2.2),
}
_PROVEN_GENERATED_GAMMAS = frozenset((1.0, 1.8, 2.0, 2.1, 2.2, 2.4, 4.0))
_NEW_PROVEN_40X24_GAMMAS = frozenset((1.0, 1.8, 2.4, 4.0))
_LINEAR_GRADATION = ((0, 0, 1), (255, 255, 1))
_PORTRA_160_NC_GRADATIONS = (
    ((0, 0, 1), (100, 45, 1), (197, 190, 1), (255, 255, 1)),
    *(_LINEAR_GRADATION,) * 6,
)
_PORTRA_160_NC_HISTOGRAM = (
    (256, 256, 3328, 6784),
    (128, 131, 142, 130),
    (15040, 11456, 14144, 15040),
)
_IDENTITY_HISTOGRAM = (
    (0, 0, 0, 0),
    (128, 128, 128, 128),
    (16383, 16383, 16383, 16383),
)
_GRAY_DIFFERENTIAL_HISTOGRAM = (
    (0, 0, 0, 0),
    (128, 110, 140, 200),
    (16383, 16383, 16383, 16383),
)
_HIGHSHADOW_DIFFERENTIAL_HISTOGRAM = (
    (0, 1000, 2500, 5000),
    (128, 128, 128, 128),
    (16383, 12000, 14500, 15500),
)
_COMBINED_GAMMA_1_8_HISTOGRAM = (
    (0, 512, 4096, 7168),
    (128, 96, 144, 192),
    (16383, 11000, 14000, 16000),
)
_PROVEN_C519_HISTOGRAM_CELLS = frozenset({
    ((2, 1.8), _COMBINED_GAMMA_1_8_HISTOGRAM),
    ((2, 2.2), _IDENTITY_HISTOGRAM),
    ((2, 2.2), _GRAY_DIFFERENTIAL_HISTOGRAM),
    ((2, 2.2), _HIGHSHADOW_DIFFERENTIAL_HISTOGRAM),
    ((2, 2.2), _PORTRA_160_NC_HISTOGRAM),
})
_HistogramSelection = bool | tuple[tuple[int, int, int, int], ...]
_DEFAULT_DOT_COLOR = (0,) * 7 + (255,) * 7
_DOT_COLOR_25_230 = (25,) * 7 + (230,) * 7
_DotColorSelection = tuple[int, ...] | None
DOT_COLOR_RGB_LUT_SHA256 = {
    _DOT_COLOR_25_230: (
        "9dcdf2d5b0881d3a649e7c30942091a0c35bb3887ff43808671f70d64660250e"
    ),
}
CONTRAST_BRIGHTNESS_RGB_LUT_SHA256 = {
    (10, 0): "155ea74b0399d5b7c5d29d821105223765ff7a94b9be12379ec5c54202099b3b",
    (20, 0): "f0405fefca151a05e9499e52cb44deb9565c0278dd57e9cfaa6cfb2230d6f8b1",
    (0, 10): "33e15926d9d30e462d2f8c72e0d391f47210b4c23945d384ed89579cb1716ca2",
    (0, 20): "7069b34fbbe4b2757f2ff55d9ab8e8741e0bb4b0bf04c5097cc21a552c6bd13d",
}

ENHANCED_SHADOW_RGB_LUT_SHA256 = "0ae192e76ece3c95433b4effd15ee593a3f9f98b859b22bd452a562f974c1cdc"
_ENHANCED_SHADOW_RGB_LUTS_B85 = (
    b'{Wp48S^xk9=GL@E0stWa761SMbT8$j;J^PG>|Fo=0G{sMIj%Kd?^21^8<HkVuAX<u(+wEcm3};8@Ib^Y1|TGSE;N0FH%#I=8T~qc'
    b'zIfI=zLzczg9v6f!yO=!+o=H?611`;#=-$Rl$lE_SkhlS+T|ircd(PtPL>9H8chAs4bnKuF!tkC0x~Ae=N2+=h7>`G7L7cE4&ox`'
    b'Q+8(!_c#W+vU04$?r#Sd<`4MwqOSf9;ZyR?LH4QibhsG1BQkEX2j9n>NPIW-k#saQdv*yPC|xODWv=*y{oKyh+jVMe@Ev!Gx9%&5'
    b'p9yYl=C`B-o`!$B!YOU7FvTb{mGLiKKyC%VDrKq8T5F-(XFkR8%S#|tpPe-B`;ns(m0qb3_A=uz8SDPDed9*^;{%@i>z*A&R8RQ7'
    b'V%sH5>csfBVuPl8y7vB*^$ZJs4!CEtvYM>dTa2pTyMx#IcV1b%+<hcY%$$$Oy}HCWeekj=nGit?Nu^zOyI4wAJ%9qmxdc9VX)W(w'
    b'X6fUeRHQnP5y-t?TJ%1Ic@QakWbaE!$<CEW7%I<twmLZWA@acG+MeE6vEM>WnaNV+kB9iPCO@`-?~4y}#<5+Vd>L7Qj>%ah!wTBI'
    b'A5}l44#+z!JuraAW0mgdtObv2*CoLXWWgnHG3Q@SHF=p;)!}{~+f6gO!=Q{K?#LzwB7?g+`zA?ktLNjk6@|I0Adwsb$<;Ps3KPnJ'
    b'y;<vi@Z>)zF^9Pq3|N+Z{Q#+A%K&=a|MSSGSIVj7E8t@o=Xa5vYY1$=evQ+g0E*2u0rtg<_mJSeh(T-Bk3W?chlJ_9Gv;0G=UJo#'
    b'iII#*|7s~BIgd#6<tN>-b?@Wqzhyd#Cxklh)CQjy#Yy4^y@dDPzo+o%Qr~|(S~IL)%^`Lur8rHzx2LN_v5f5Ht-;seOdP(glIh|V'
    b'{z`cWv#<UKK`-sB!ch@$;bme^K?~(<1rwFF2S!30iWW^u@tsxn;s0-V0Wx!~GX^MT;|a-icd|3Vp5#9i!b}oXR2;ko#JG8}J>1Bz'
    b'FVc|<tj3N}%H@qKI8T1z|Ao<0z~6HoQoebJt4*AhtCH3;Ko3}O19gWb`uvpI8iv}pENnT-KQbT3;miTunDy(FAbRF+prpU+u0Z%1'
    b'qB65POo4>roB|q=xDwz+CNb!W6lWD&K`0-AD*D^YFY6&_@^1(bSg2k8i^bbhR!nbwOKa>I;h4p+Tq^?_gn}`QzTm-d`frvEhM?d7'
    b'e>9!Fa|avZzKlA>-Wu|a&;3B+7O@v*bf?(?c?P1sn@p`--K@@EM}B!Q?NZwK`d%m?q(BkM>rP-y;om;&5U<;zgUVW|;FZq-L~#yU'
    b'SOPtT*EG%fdenxtXQki?Vc0Wpq0kdop00&ZQ4+ZdtFvujoaF>nb|5WGu4(3DSpys%(py7NaX;1Dk;BUwv|lnu&CjnCM_a~$BonVk'
    b'<vCqR9_9@1s@#JR*PEw+gmzQ)SW(};z79xA71R3)KfBny!-|?kc)bW>KR;?k-wcdkzdlZU+be>67Sx<>R*NxFDk&I*5a$c^`AP3n'
    b'-pkE8L<Ikfq2|p9r1Kpj-8OQO4(q6DnAWydT3XEJ5&8(o_u4b5Xy9j#K8p71?L<Qmr{+{|aQ9h&xSDTJ^mBL41>+P3Vt4%ZuRee?'
    b'_%@e41J0}rWZcWTGXFPX?!yA&#qLyhOPZO9S@H2xZML8kEkl*jY$Y^k%c8&PqIkSh*k@q4WrhN{q7gQ~H3Wp=$(uPM`7zr#pKFqX'
    b'mF2Xb=<{=Y0@L|M89TtQ5LJTg?G4dOY#os%!f+OrZ(zmz;j{sjj#W?<kBkAoLa?ZlZSEgsLAOBnQa(Z^tB>2a+gBGUz$Z|-+QEQg'
    b'jIok*;?7FqLQCQI`g)W|M`o=rSgxpCWKG*vF|pUTHBrHKkjbY%Ui#8ZYY&YaB}$(7iUa*PV3_TbhyLp`g*c41BGoD!TtDZ0NJkHR'
    b'H~V3Bf{lu~XvXRr^nJrxi@hiyXR9URkjWA_0%5Pcx8U)afk2UCDNh#TuX;6$^PFX^UQs6|IH86UZZi3i4GfS22J~SXr*6=G$83d~'
    b'Rr|^UQM;Doxbb*-EsBIX?W?w&uW4Zqk_zE_-~IqO4o2As-~8FS-+9}f-!b27xbwxKs8-kzY5Uv%BES_=(nFTrc<Ice<HXxO?}Iz8'
    b'Vhjbx+E^E6-b<<OSp3>~Bm7c?ww|P@XmJS(tV+izsFHg7&E!e{4R#5whCAfJ`iqQcVV}~8dI0|O=6N#V+i0~!x%YICvHgu4MJ|YH'
    b'(Da9;ein}U4}6_*^FhlrE=GdH1R9o%(MqeaHo*TQqM_<oTV^jIf+iySjf`;q5W)Zez?gN{gpeo5PNt>=v2Ow=gwG3fTw5Q(;e=2D'
    b'&)K9}%I}j0+0>=l)OrO~Gu4!Hrs(vqiscueJ)%+Z^nF|=^zsg`_!0COfd?&YE4)KBOf0TFCYx5z)q{t-SlE?`yc6;m)nnkhtEv*2'
    b'{(Yw_<O0z+x6U|fZRP+XM!|get<an;*RmW=5UL=!isVnJm9UOk_yqgeWxWjytr9=W;~Lee4?j$Iqdb=kGH5CLha*1N*|VH0bu@*1'
    b'^lx4INq)d}^f`~5bDSNgZ~w$jm5n))bk(N*0tMk+HNAtRm_@-%72lEXtkgBJ8OO}Ekltdf7$Z!cO(wew&%kHEo8Ru?p2wj)<XaUL'
    b'!PrI@XNuIroBmv~(A~ul`?2rdTvj6zzvNcAoX?UHbNDHET?%#W!^b4ZyKoCgpUD80VcWNmxvf9aAVq8i+ACt<F%}mT<Lvn2oxuHT'
    b'|2~F2`x8HYUu3``!CepV_@df|uc?DLWw_?azBhc(u5JfwZjhcKVx)%Ce|-Z!)?^qc_H6OH#xBYQ@tBz5W_>OmGAP^P-EaxEv0uvY'
    b'=yPFYgXf{l4N;dWGuAC{^)E$&_DgD_3suF=4!x-(k?na}g05eb1BO8DAd7O!3g>kGQ0rM*K7A0~xoS1#gVHh)0*lzg9_a6ig(XZc'
    b'jJQwB4LMz9HKa!*bzV6@k5IQDfwNi}RO)6hjFtqlW*nks0V1I)2I4FW3atCA!ZhmbobKwiJ4g6uK;=adyZh@gY?Ph6+1Mi&&=}x1'
    b'bOwf*oU|jTgMswz`8SjS-R5`BvgcjY1cz%hjub<CIr~{-QdbJlbSM<b_bD$IAaN~uD!cCge86maINGo&Lie&+LFnBTHdyFH9(;3o'
    b'4NARkh*zh29i-GCZ8gzrdR8AEn5ExrBe`CD2@W9GT?M$AmUkz)g_!5a#1x0N^;S4Bv-{XbF-jP47`nFZ&P$z;D({64Z##)m8p}$E'
    b'S+r4LH_`h-|A4RK5|6-6y;S0|X%9T-B<W`=I^f<ps+<WzdE87h`&mQOHIDOirBUqnl!HBy_Lp%__XQ1d@RCLmRxzQ>S}*_nhg3d8'
    b'f@k2Qck2i@ZKN;5n>9S@?SakNSFel9v{eWzy7b*)zR7`A`c$1rqs#O#F;v#~Fy)@pNMd~Ipgpymn`9w{jj-}oU`5C<AY#HNd%NXo'
    b'?8I3GRJk%6<nAFaBs!5=YaJ%ho|PM)+C9k?t$d$Bj+fsT!nPE>Ipb7d*vv8d5&b?iz}XkxsFlL9qFw44)ew_lERMyZW9`+}nh13U'
    b'cgYTDMb5>#sKZ2ll2j68t!9c{TYB0v^%#@v`7~;iZ?r%cS^Jaf_N{HD#*)r8;Dhy~izpRH>>_7W5A;tzBf7gqomMG+x;Q&bhVZt*'
    b'4k9gw@)D`DMWz<%;gMbL+VrWVU!h&lKiewVJzY-WN#+OSo3RgxzwSmIu@yM&8RWO8{JH{uzMWr!5~+%u;y>Ah358r^L1=3Agt%og'
    b'`EScScQc>-PC>%D#tM)}V4O#_i)t%hx`$Yzb!fqda(tRi660wE_+{2B(!7e*_bAuLB|YN|bJ<GS0Ma%AiY0r0^W$Dh0++m$hHp7{'
    b'2;}t2-&KvtTkR0L^M&^8Hz2xUZg35xLJZ^3yS6<chG@qZ!Qv3maSiQ|1#m9`0kGbBgZl%2E6_V9b!&RRC)3a|ZdGegth^dOUo#pK'
    b'^r_jC1hf};SN~uV?n&QNGsCzaN|lL##<zIxl-cG%^)7x!8bz#0flZ2dDJ|i~uMs%+{;M<m?UH;@Q_qCk`h4$`G!jTFA%xyPT7dsh'
    b'9|-)T$?vXQr8?OfwR_v4wtS4v@eFKXJ6!$FDBhN4-8iEEKksYJs!85pjcaKr7W|$<TUR%G{urW3XD+<NEw$G<PIc+0C5ddqs3E7C'
    b'AXdkbRvxbaq?rfhU6~-Y-T;F3V`)(&mtbbu`kc0uNK|oGxXwvCCE&xj3Q-<{^G8X!U;wus28BlDn_Fun3_#jEo{8~u4+PNK84W-Q'
    b'{7Ca-pGcBH8Oj#^!AyXEZ-kfJ(^nv;NS%hS=Qas6{XB4kLBjFzxeq(ymn6|}agK66=$la_%A}KAUg>FTWr1_;O{EM<4%pI9!}Gp^'
    b'0l&#3dSXjM=1Ggi1<FxH2pno}J{XJ8j79v%9%3!V*Jn<8eUOCp{g)O)RIBV|u;&;isyAncX=g%!0&mJS9#EBIkP3}lyLFIo1uf_='
    b'f02dGG3H!YTT~@BS07gDt~!YC?=VyI>|ME%-DHqzi@Ki@WO<?BX|4*e9ZwLrA(?a(^{2enR`8c*u)ImfII0ZkN0|Y}6g#u^IhH@_'
    b'SNTe3P{7D?aq(#&OjQX%bSB?jp!hE|Mqo2GGAOYA{CYj(S4jSec4k%8>G45XP!bG;y}^4$I-luF;*vFX^K1;;Y#Ai(!XS;d@+;ja'
    b'SIWik>mg^Y=6pJh6Zb>2H{l7tShs-O2+Ot<lOh*jPRb~%CR+>C7*u$%8;9&_L|J=gKX&1g4iOm56Q<Kw$$Cx8ZJ!ARr6$*{Qvfhs'
    b'73*db8X<twKfi1NL8uc^)0~4I`Se2UxJIA<$aEa{ZsM>c(3e@Dd2T}VQC2^|ls9aP7F9@GgzZQfi7vhY*3y|o(E~KYC!>^rMsIPk'
    b'QSzBHprZskSzm#F&(1Nex|u+VCi*0dZZo~e>xa7b$dNNh(1ax>O`XnVD0e7zB{aqOE@@2~Zy{4je!0GNrH1Y&YP63Y>gW<esybcA'
    b'l+Oh^N8^Dw+O>xZ1KZy;$M5$Qg!Y3ITT#DBs!)Ts66?48UZ&d{aL_TER^*L3C6`!Ft!iXduUt#%v6fe?eA2v;;hb*{?+$1|e-3oA'
    b'pUs2S3_x5Z{%-zFG=N)Z)%iBv(uHU?N-qo!R<5M5$Y;w)a{Q6&X?zZH%rp~#DjE3zv^*6Ud6Y|_tYu3i5bsYc)B?HDj_^0~^p$Z>'
    b'P+=4C4-p%+w82P3`9zZhq!xkrZk1Z3ctmw=Cvw5My`pDn{Z*f43PDu{@P(KZDE;bfR%I(;J>x~9r0Job&<XE+&&K=O4$$l?)`@Or'
    b'N&^408`t-(s2CYtJqhvuhxjkwBkE8MX>ZScw-KFyVvN0X;y~ib!8|ASnsC`VaV#4#nGEI#N5i%EMf5NB{bxC|h?R7BfkOyS1|Qct'
    b'4Vuy4X?x|JoJBwdW{qSuN|5YGIpLEM`9fF~7k9?s3;14vxv4Ttsg)iQ7LL7lnlTo_7nfF8$OvUts)C$4MD`renX3<I_qV~up9y0I'
    b'JYZ8Ua8ViB*?5j-+qg*PlMUdd0PYBHgwm~;Q8cp}d~3O%KIPZuS5G1P=l#pOnkn5HsOvlE-vttyQRzBJDHBhDCZ$9%PdO>_4nDGN'
    b'^d4scSg{9TqFF$<8$9}WISz->o8=?wu-iT=KLTbq?3LV9pT;)TLp1uNoC1bl5Jh4wk;cBfzI6_oTk7Nc(!1=K-&lwZ&-xiBioRP='
    b'x#x)cl8uV=YfCT7YR@wAAR=Z^l4Pu7cRMMcHb!e*6@e^sQfBW<M(Bh>|74?@0i&F#+VBR64Vnc|wAETkXk}`z6X}U;00P1pRLNL}'
    b'Eg%dq6uAgclgMbq9(MiMD&iUl{_Bkz67Q1<2e#pMBF$D;q<q$ICZq{}zK?dV(6Wl-hfpkyZY;4F#&5If=(@;5ZNl|U3~;c>%9Y2u'
    b'ZK%wPV3gc55P~?(2$;#m<SKpVqasJ@QQ_JrDO6x76-4U7mSVIJH0;XRJ~~>0tN*#r$iRxiYIiu^^1xHB4$|jnwwT-OPT#c`f3sSi'
    b'k<}x+zA~A&@gnN(tjv@-#*C#F0BjAhTtaS*lxvVPx?n{}TH4Yjc$UG;Bt=&}#E*i`;qAC>_G*3eJfFfZbH0~fM5E+?4%R`P?%%ir'
    b'^iAQO-wKP(M;{rwH(CC%!$Pdhl&bT6oa;&-+Q~u1iQ7D7!0u3=3lzoRxz~c`Zd#0V?tcFHe|MAD`D!zy?A&33l<{t|DeRUvM>h%<'
    b'jn*Tlk`^$QX&C8wjhTHamo`Z*3<mJZ=ecBbuRT_6JMvBW82^aM+>_J+p`ecTUNWH?gO?KRgQ0)msSaf>eO36X{5tJ4u7)G*Iz{)2'
    b'Engj4=QfC|YDQ`trKuAr{XAAq@0lYlqNZMdBy=ukrRW{hJX4xatiVi&@&JoOKC0EYIf-TBrU*QJ+SlqF38(eOrIRB}ttR`F8rPwy'
    b'2Ljj2G1I@Rv^W1O@oMA0ZNPn5#2GNt=d7v7Qm2ldTlAWR!eQG)a#TMSfC#Y8+F;$$k_q$8u(qX90Hdx@aS160DTIx3jC=R%qcnTY'
    b'4Syc3H4)PVUz!49db?X7?*p$3O9^HabCCoTMGXYhZfq6QE)SL+X0n4#MfF7^Xjp*`b)?@Vk9Zy@jV+1=C@BUS4kfqFg{+;rb8tOA'
    b';K1hJH46@Aa6$V#L$yDSnna#@NR6Hsr$m-!ZZQ^nPMKs+v<*J+6U;R|O)5D#7R!%dKBpU>v^>UT@Fvp>tSn>S*fA7?gC{}8D3<Hy'
    b'IGfI39YHuco&ZY5n)*qQT`KDh&EFe5lS~IVo`4(!(vcVyH;mnsg;2FA?t}l-l+Q9W{fIuqAIY7aEV@Opx<oROB6^AT)Mbm8-@fO?'
    b'YBCsVWtzz?(?Y#W6k67b?E$9@9!p{TgRBwpA(;(xT2*4gXFBWhyh1N|ZCAuzwHc#Va)T1@@M;vJRcxKR0#=Id`|z74l&bt<Gq2*D'
    b';M?%s9@OM4r$saJH+d0{)f(iWO)q;=FLEKrK*(a&Yh*>Mq+e059=m0$W_f#{E#1==_gU}23k}jKHvn(&dKuHNlsq>WV6*9uZOc7~'
    b'KZ)_!und*vw-GsXeD%8F=L<h#bb!{C8j(r@PAuDYiNV(N@uk-S=;Zb#ocPNY0<JCrzigC}jkDXqoB)2ZH&7(yxc!5mQ`S&!6XUTE'
    b'^+a={6ncVL6I`sy>n-7sMVi&tbTw6mhWDQ;6F-ocR3tAE=^-|yPJ;YCMR)6E=L6~_JRBFxu&o42KrYI1Zf>>$$kzrl6EVU^mg7(d'
    b'<X1W@3e%2WDqvky(jxESqQN&l;++7>#bsMH9etR7_rTm?&Uxl=*NN%>;C`m334$sZyx$R)BVEF(4+X$ULW1U0BATTc!Ye5ZpoG`E'
    b'Vd7djl;KStBmAXD=DQ*rMA{x93tll$8)?!5|1tcf9GCHSzx~-u!;9;;FyvDUbWqNHVL{MWgv?rOd#~Ph=tytL@*I%rV+v==(|GXt'
    b'XZw@^ziDcZh!RDfJlb>5tK7hF*|2ljPk%UaBj!^|Dya)AGEZvg&p;oCWcUG#mMMi|-T8n=)Cb~3Z-PS2cAEu#XPkX9NAiStW5+an'
    b'9738au5zw7J4uDLz`IhrH@a!%`H4tk)emXF4=Y{<(aBh(0LcO+RVqyMEWF0FSsRUWza?1&J%K`jD1^u>m-&BEByfW!9VF)goX3Yt'
    b'ENXdip6{<FD|GGW2A!|jp`~j^8&j`_u7h|dNgR;!B~z~cR}kY$IG0G3m9{F{8K;9orF2svl>IHQi1>NvE)=^U$+f;_Vdu_wiqOP$'
    b'nk&w-UW~Uw6Rk(k^E;G%D8`;ke8ZPVqGMK`h-JQKkZ5kM%eVT(u|luJtPTXUTy__*cW~5v)#IcW(6*}tipoQ>q&S>e1PIbsJr%yu'
    b'J;znWXI7}Pfhc7JQQoqx0oLc|@Sy{zJ-fBbyY~!_d)9X1FQdvdMSP+dMK82g0sb9&`B<R`*Gto&YKe#7m00Bkm`MM<H2I)o1K{|t'
    b'JeCiLA4s%iXPz!l!7cQw;DaAkVwTQawkfyfm8Q#YW$vZ$Ub`1QSZ?7}<qU~ez&k6tJF<vD!&6tSlX$k^GM2bNEQ$P`8?Iu>>gmO3'
    b'cfG3o{?p(K%v2@?>1@|gxT>09z<4*s{F)OVDD}-<MG`l~NEu(3Yoo`p(UKi~$JCA`9+&g*fwxBfDZF8Xi6+(uwq+kYZ+rb6&f!<M'
    b'c#qf%)MLg_m9*qpqje%jnHk^f<D%X+p@nQ*wnPhp6xV_OmLf~el;Ub;JI6P6q~#&I?_bLx!38XIl&W3=dT%CXvcs~j#+8yg@|4%Y'
    b'P3vB&u{c|}|JuPhhi>!m1y7tvE|OWE#J;ImE}Zd@fm3`+E4NF<+4uX1xDOlYohyDme_cg1D@qRCSCBebgIzg8FL>@3Z?>N-g<g?r'
    b'QimU1s%{WQS}x`Uu~?x>A$YE1sEjZt#0FJRZj8OHfnfy$AO65(wR0R3Sxn^Q^kx}FyDvM9TkatBxkqz=C~6n*ASQr*SE`xId6A@b'
    b'JUG1ieq*yXcd0b59P~8|!mMn*aqH?7^BlqLG9%9rJ$VMRB>}0DW-er;@aF%HeJ;TP$sKCcHk^@C5`{)dnU2y1DV|FH_PQ8h8%IBm'
    b'e7<CIE@;}$;%n^<rY8oRwlHQk@yJr+mEms#ghCX))tWm1`azAm_sLUSF0Czaep^n`nYt3YT{lO|aZIqf`Our(5oDNj1b+=&yLzO0'
    b'NcXon&5G_|!{M=5fhC5_=3R;J6xTziFU~>rK~X=DQ!8MojjwQ%%&CET88#RXf?yPc>ps_zV_*}0KQRx(pBBTlCz&RhEVT0du7v{;'
    b'A>o7=+&S{WARiRNOB1$>V2T>owe2L0y}mwj)Gqrmo0WA#G8C=%3g7?$h~qQ1ACEU$00D?LfPe!4Hu07?vBYQl0ssI200dcD'
)


def _gradations_signature(value) -> tuple | None:
    if type(value) is not list:
        return None
    curves = []
    for curve in value:
        if type(curve) is not dict or set(curve) != {"Points"}:
            return None
        points = curve["Points"]
        if type(points) is not list:
            return None
        signature = []
        for point in points:
            if type(point) is not dict or set(point) != {"X", "Y", "DY"}:
                return None
            if any(type(point[key]) is not int for key in ("X", "Y", "DY")):
                return None
            signature.append((point["X"], point["Y"], point["DY"]))
        curves.append(tuple(signature))
    return tuple(curves)


_FILM_CURVE_2_LUT0_B85 = b"{Wp48S^xk9=GL@E0stWa761SMbT8$j;s5^$VO;<KU<QKg!6RoyNM_sI`bR}R2Y5<*>lb3yVjP-Be_%ZnAt$ZGqsl}COfeZl?JWpG7SbR9ES|8Ptd?H@!8rPgj7{tky$^ql<urZJMtkWSm$G{Z-Xr>-0PDqTRIq!kP&`}Eb6u(?iut+PoX$#HTOV-*u2zft-qjxLlnZy51upRo8-%Ta{|@k>qRf-+@LTd?^VES-pZpVsTSn7DvM0)zPl&OU1m(3)8L6JMz&B80g%pZt4xEN$<Wi{SoY2GUo_3QH+QCc|f_UQmj6sh4)!AtAqT8LuFdtZhP5iTo-6ctjZK#kLvSLAa`SoXA<Gto*29-8Zm3AVupz({dWN!fqBltKYQ=wxTLKO=$_zl<P*02|G=2$zA$JI!b@pHr9deuR|+XKUCV`B!i_GhX{Ba&^KQ53sZ!t$#Wm$kX`v5|{TOO_?gvw9rU0|4Aa!Y39xA{*3bUY#A#S=vEfM4Uvy7Loxa&dqNQlw)Mk@vHr|BBg}d4tYDX{h4DH=oLr278kB8k(&R@5su7&%ls?@ADJ#+uX%^xQTsf2Fc~B`+1PX-<iE<gYrC>h(ONQ^SrRDBmK4WfcyhPfi&|Src?&!1CQ9J1%Ct|XM!6>-7C36F<ve3P7uR;cO?lPJ_i`79r|f+Skzx(d@hdmna~<l)@Q)DI8YA6ZLA>`kFXT&Pjso3KK3d~_MM-e+BH@N{EFy2;)BAoVtqxvQ(eRa8M0GvX1(i{FGACS&2p*|nAY@?gMVYt5<Bybzi=T*0E<Gh|bhh`AMRzSHTNu$HD%U8Qi2g=;d|xRVk|QAoJVQ@o##+k_;&J9T5&%$wIWy>pD(!#|F}*6$NG=#-`5-q;-iCwgxx$0t4jMa=tGi`JkYB91#I=|k$F%yUgvKUOD5uJ9n|1_nEpp6(w@P^zHaoczHXBk0UwxM=3x{gkEFgPu1nTwl{s#P>n%&YUqg@?F7Ur}~@y-Me7g4XJ6>jKv&=t&dtGGgw^C8G!U`8{v6Ml%N91!GYX>XdAj)DbsoBzQa)C^%4S`vTigR<UKWAUy}{<XC55^lFXmA2z*c;i3SF@!3pngnI|o~V3Mz~#)@J0hP2dE_qdlJX_KG1FAYGFW#rLP07Ac?1jl1y`(QtA&LznR3BOUABF7f2*-eokz)yF6K`knMhvW>s8R38ubQIt1nY8os`2oWj?M?>5JE2)XGaMa=u9A)9QQKGC=evWtp+M^bwd~&*>dsoo811BDFoCg$xmF|7o>h)LkSH0wz$N$o_-jqr^`W#D~p{!u*nMj1tq<ZhP|`6&JaTRQg;*^_xGocs?Xbh_r|~{?x@jS*O?XZ$rtQ-stUFS43SlkT?yI^2=82FY^$GohW(mvL5vCd#!sOEsp&cFahJ4lXHs3Q}MK!h;h59`1=NEJ~y9*nlU(i;??qW0LbC}@(>m*lFPy9vQ%Z~#4YR-%|CMD+g_XiOM2HWxQ^-^pIkX&o;wuCFD;$cL|kees6JY*kALIHWdwZ`u}1@>YRr*tH821*-}1=ll5HNQ-uPkr{Ivx(sK(r-6g7rfmupiuf)+Ef@JUIAch~4CaCKT;gYL!s(~3&IyO{WLMZfMe{Ibio0wb~yI-?AO73_lon>ZzwO#I{7!A2r-E}QlA=Lr*Z@veg019r!x{|zR}(<tG<(FM4`i=R0*(ouUR(0g@TH*T`Z*P_4<rUdNS0w*`;^V$AbUj0DNY!rY$&@>_Hb1;^Akw}^H{xTIn)<^&?br+Grloqzd<Mwmg2+6E~E&9!A5-yG%>g@0WF|GJv!@QX8uTpd-_1NP{&bU7X>~m%BI=_(iNvGyV#W*5L=?qTTUMuNj{zi;gO*G2P<ZCTMOgKNL7TjFTrm~Nnb6~1N&L`-a3O~^3OyRYv%UGk8!i1m_c#)C)l<-ULJXZ<Lw6?LE0|?9KE%Q+pxbDHgUb_3vp{&=HXUnhn8#7%-us7#RWVr;y&sv=>3H2qk0RHvl;w#Uys4PT<yhMfJR}r$^5anTP5Le=5Lv+~@CzahsKP9}-Wc}K4qo1li<h8-;sfAC}a}b)c?^vA+OF1_SRo{>LB<6cTZn0nV$-5~c2=nn)AqC0aJjMaIiT9Y>`}**}&U~*{D#nvWJ#lj}AI07vDJtFNSZ5tbc-farBYTqIUDg#F4DtUACuK~BhGlJn3+i%~|Li{-5Dd1|*zYsl=%F2%$fYsh8Qs<>y6^GM;52YJyP<@wBor<GF?D#VJ~x(v@>jps@+DCH0hXa^p~qA<jqdnNi8xRCQ|mp`=Rpj{$G@l5%2{m>$wzOzZ;5}63k};>Z4*g;Xr!~(!57KC!q8(k)UYi1jIKQf!*)R*TnKLMx08Aq_kwGW$!dKF&GKv4eh2w2N-{wjQYfRtH8RSv)cZzu_VN3=_qo&of$3Sf>r6$FtCi67HF(ro-qUWr6#0<>sFqK@0liolqJ4a>tt0jk#58|pHt5XJc2Fv<qX~AX{B-N=u@*ufhQIM<=gk{e>0J0jX>XcmZ(af{*K%s}Qxin%PA`)FC1tL`JvzJ$W57BFJ{1JyVHv<d#=_82J$Sle?;~Vp40||eQn}F(WN)fc<Dx!X>Gjw`QXm`pd><v)F&66*f}beEDvR)wQ7;vMHHUO3G2g;jOxgyW3>OlSp?>vXe?9asx`u)lrwHkJIkBlGJQkm+GU&$(GSA_yKtMV5%XU-Z_-xly-7*K-_ntg!m!^wwaf}yqx$QY`&C}ZHSk;iOt3J%Y^;dvL4B%5FbP+}iy$b9$!iAwpz_J_{BeGnOoL8&77;2O{oPJCrFOKfdljZN>(SC~?pl?}08(S1#d;U<nKz)`TPKN7fKdNeo*8LVnJK3gR8}EY&lsrNJ<fHGa@!wr+2}xDkaS8+Wyew07d^}zovxDr_0%<&6H&=wB)>=1|>br<&Q!EbMdzq%6=|Rq3xmR$?ca<36utYdV^z`A+byS{GpD$fN08$b)QC5{_Ysazo<ov<!P|Rs<=$3_&n&Vo|fCZJ%3<?X<%G2HUAZS$7EK0c_I^Jm;r7Ltyest^(vKGRZL@vk@@1JZ%90tyEkH%iV|B+X&2Ljyr{9~ctK=>g500000EU}O<_Q~+B00I3HfPe@9OFhiAvBYQl0ssI200dcD"
_GAMMA_2_0_RGB_LUTS_B85 = b"{Wp48S^xk9=GL@E0stWa761SMbT8$j;J^PA8C?JX0G{sI%3c}9g@QU6A#zjBw)N_iQLd^hcB!ufAQgGD*i3VgsL&|o{^b1HmWDy%Fp?;0n{vMli$q8wYOeS=5}`1SCZvA6f&RC6J;x^Ep?=#$Nw3cxA}q!_V=1z!X`>%%Il$3xxP7qHY<*f01RP2@=)xq@W8yNNXW}Fb#vx3I3Z&=|PDe!x-InfY<)^ua4K|z$l_r1}J9aKAJ$6@9iMG&CJC-PSBf1B?JK0eIMAP1x$jVI`lGzlz4P8g!2S#g`mJ$B04S+D#l4&Eu(J@pv7nF|f!syw&;)YNoj3FB<+GQKUwx@IIhrN=<D)cr!J`)_h&4IUK;`bEFV1+%FffZ~viY*mJT3t93k=lSP-n2BRwdN!Hs-~2wG~<6|<XsFs$8XAzm%7Al$fX3ueO*k@qTyrZ2Dr3`%&`jqa$x<4h0E4~4dc`sp&f8c)wAa{M?t~_+JMJGkIkO&`1E$oHa&dnjiO{h9AhDAl+)j<G*BK6P2Bnx@0gu7e|s!pX5SU$ekIV<q&vU$vZow;6Il-MHnT;#{?vxg*y)DMG~ra~JQ>l!!g4d{|M(O8t5FG^E(zKy_+1DqXL$}v@GCJaZFoi1{Ujc|m(Sl7R#;hOT2bd~Y-RT7r`6R+@4^2CPQEc5gqGU((7kB4ref;f`ZhVUiTAWpVIg#fk^1;m*r?OSBlp36o9rVw&JKP3%6~h)Xzg?iEdQ5WHk!o*#GpK^LkoW*6P!1-B*1zum;PAvQ2sd_KjAt@%B0MGBQmZ`j{53)hWMaFUI8IXktd~+$6P-Latp>N$9TE%8)OHn2&k1s)&9+9D`}a%xyYd#kKcC&#M7+<T&rid$khQNhgc5lMtY5e_v2wdl@d!(Zc8>;P;9CpobI6VJ$)Sf@ASsY0CY7(QLDyLJNMJ1BwLkEpz~jqug0vpWg#Yszhqv4)aurHHj_PWW&8?s@StHss@+%XcZS>H#J!=z68)VSOT8}#3{<EjA>PORIv=Fa8&W~`pAry0q5=Eq<CY7q%KU^1y!9b)wR5wJrM!U{o%Q{97oly8U(tJk^1M9YbZb~ml`>d2s<(qm7Ky?R08Q90@K;%vhihiC|Lwnd-j#X`eaFBXV2W!NgS2`7&ZR`Wm<nup$$e;awY8Wcu%K;{f#{n*0B9x6+?P-oEfNto><Igo&!3i{@~S=u6cqYgy<Jlzw_LMOW39bzL%()aax_ZArJ1pXf(15yRXAso&|+Os+$fz^z!74lXO|Tcxg`GH$ztBsN*8~XZP!mIUk3?wF8mQCKmFtfY~o&1KMarJiUJV15_!_)R2*$u2dJ}<qv{VsOyUrhP^|z3xI#?`%0a(mWB3#sEjH(o2_sy><12l(BEASfeSz7>jJy*m#Ez5^iX_Tlx>1N*kV-M%&F#O4sB7S$0o;U_i-()esFyqZ8^CL`;%Gii_?_A~cL&VNdB}sen?gnSlcju$fuwNy>7}H;l@!Cu#GFCz`yb3xZpy08DX32+Td#O*2G!YIQ)3nkqS`$DOimog^`+Cnxk%IZXT(W~bT1$DzJgqgW21x5Wm|Q!V6y4dB8PYA6-}8p1x{F#xf;Tt!Qayvbef4ef8E03m%a#KR$x#b!>F}^`lEHVu^IJV7&-1`mFqyyM%QY8zAG9pM^tO~d2fM25vUk#l%GWvCN)rv^SY?dg^*c}Ye|}gl4oY!pfq!2xb;tG-jAns!1B}~!NgE!I{aNL;>`6k#g~NuNTK;UJpQ|W-4M(|3pM{#MnqJI9gpJY+GFV))R(i|pMV0n8HNwb{hgkRa@H2M{X(rMJbmpI@i0-x4_gCoLl-9!l~M{iZjxQj<T;JwOBsmNo_Vm_jqxIMqx(s>qC#joZ(`n8={MSEDgP{599;Oxm?LBYT9)O;g_L(F{3VLC&B~{4nP`7^O#w*OiKRJR_qEqQ>+_UU@%32O>L4NHeQT7)`W^!plaCGk;48r9d4H^`RGcJrlvcgV885?FELVFbU_07hd%mAu>%08DhB&W-4l`6IvFS+98E6J^4GdQHpwnq<6qqmhI6y|)N5^XP%AJyP2yrPf(@BKu&iHJY7r^&}1T$a79nM3YGPA9-qKfHc4-BCXW%zxQ3!DU+wP;Rgx|PCd@AB@_(USvjwkL3ykn(U_Z%i9}nq}5>kl~Ua@O{SIe+JU`Kf_Cygdi`k2ukX=oj*Kdp83_OECK4ph5kBQFHR(b5z|>z-@A2>_exUttVjKL;<=<O<AQ)|i*Rv4<%J-u19V7&lChXhq*N5+G}nmka&JK%%*pSc8eO@VoK*5O9THIn^B6d$0X`!UgE&y;JkN1EfyRZW57KIVMwbqh5ggb<#%E-7^sIAdx(IefzQ_9_gnuZ4J+s!-?f7Xl>d~C@c@@dRtoKJosi@xuLmB`Y9X6}!$bb&z=I|=I?N@?pRDY<H?}!+DeMMZ_suqKAc?paeo4{HrY3lhGV`c<#2pr=^QbFV|z{9(FX1Kr=Z(g<LMZYv)*zoMr1kF21%$s;0|8kJsIC0I}Oa(U9U~hp&m7Sr1`WaTe*D6Kso>#?C!A*#z2H0Z={lXC<=u--^k>Bimsh?YaNdvf8MkRrSY7aT5bWU>yNQbns+9~+#gJ~@L0v%kmNnOw#vA}ak7_H*7w1Qg@E+)f68kQ-l=Ai%wEujjJu|ASSPf!c_6u`%*nIbEb@GVAuAQ!)C-kRZK!@`yVEU6HIH#*6&F;^7UWGsu>EJRuZ%vdhz!|>C)_{y66E9qd=p6aJ}q84ISBRAR%cx(A3=6R<X=q;ExgUaQRriMDk$w>A;k(v=Ib?Fr*?LM@mHG;2nrg9#K(TSk8@<V(3r~{+Rw7Y!HA&nFyEie}?9`XuCSH)Y)%k8Kx|KIO0Kq*UA?qrNLv6hNezR=#(k!zF`?+||hR#G+1^}qPbOWF?4YJFhER`rdjG!3}pKYH69xMPHZy2H-V)m)Mkduabg#9NJEO*U?O_06eyNUFlDgEENs-dZmcKlAL?>O~tH8?u7Y@sTC#xWfxT=sKAA%4M1gWN01kr^mz@ar7yxPdSfzh*iRQqXvFb;yg~UM@k{_jpU1nIsDvqaU0Wd2lUFAgu0!)JA|$xcHfppff;$8I7)(SN9Q(&JB){J?c>x;axy#}Zk_)+vX@ZO3t8teG|m~e{3eKT$rGWE%7OxkD-^!b+KaL97UAJ{EtDYM)G&kqLXjm)iHhv6JPjDe|K(b8XO{C*L+sT3PBLC5)Qgdp*bveg8`bK{VytDe+lkgEE*NWh^m1EHXg@79C<j`82g=VfSrgA4j1${3Ylj50$#R;v387$1-<&oS3E{$dPK<yI9+X>n2JVwUyF)cV5j4GyUL#Yis(nco3C@SvvG$TNxy8);TEMeZ>GssZ9FeYcIuQ=#aw8Fp=J94$VrxIYc?c&PZsCtu`a2n3-fTaJ-p~DvbG_90gzZDiIh>p%&=;52Eq|ocn0ve4NtiaoylDR89e?I@{8$K}kx}0}Cn&*&Kr@0lH}fEyN-pIAy0PAg5pZU8*5@0kiIJzCLp5R<iKu$!2-oKDA}_()#ng*;QvcyqS8=>n9YYh)d1>7VA_Yz-xqgPT=GTQcuAQ7f|Cu%yJ|_aY2VgUv!66u5F@mL)HLE7W=xDMUdr@-EkjHsde_@haRqJ(Zoequ3VD(&twtaT?cY_kww7EDb-)MT-A&X>O`dj)|S_$ZbN6KyL(EhHF7jtT!#R)`~{bn+<q4-|vJR4w%)gc;uIh2*Hw1^WD)UiC~4>uksiNq`ZFcdTKK6o}J`vie<!-HaGNMO@mvm2%4^L_v*rIV|x36zLaar>{Nnn|X*=r^n0or`gX_SakWf!{UE3&UG3nc4Y(@kyG^%xwI{aREHNR{e+rwYbG3>jS(O?I0%o9Px1cKw?F-(hcJ1yFGu(sq+uD5Tsx3sEZkKrkpGWbdC^r1K@J(!Jn^J+&nMyqB|ki%Z5RUfCUKKK^cYY%TmMzSd`hrK&Q2f4AJi6vc<sLhj-0%-E<;z6tX(01Rfs#+uaa_%gqF|R?Zez-4~D>KXeQ5S$R{57CI9Lv8pN1w)vjK+yImM8ceAPrID-e-&u@Mc`xfNDw--k^`=!($PFANkCP$=0S60bl}!MF+>&rEP_0QX($K-L2O6rTm1s$+3NP4W*j<G1bPZ{f-W9Mm1J#P(2tDfCb7U&qF9TMVfxZQ}Jr(3Jb=Y||)RO|6l7XHAGqR-;%#lfL0z*+(uUg(2Nj<eMb3LhphO^-wPMpJ@Ez+`!hh2Q;q(ohZrsFPU^iF2Eb9Et*L!060Q!v9_z1R>LqNjl$Znxu=m{Ul^lbERu^{?g3Az^zKV7Q$)AWHNYN2c8*oWOH`5fUC=1}j0%eY6~R3{RU~ZmFCorom7S_m3Bu7rHIP?*j^QdayG;Km^=5G(=4+K!U#Mqmo7MnTl1gh^^Z=1Iw{^>y52g>Bys)GKCCT*cjOMfAr)R+EatZaY~kKdTK54?CZcP`Bm=I9C$o@IIqM=Vnxy>iotw5@vR}X6WMGZRletNiLAoOB!m;rVny||3^zissT{<DpCxGrEcB}oK(kb`zGCD$)+bS=AI&*+ZkTD~wDf#gwV|!>>|zRrX*5w6^5dOSALHh~W@UG8KDb7n?sndbT&JMOgKM{XEl8Jxixj-d=R|d5{9qLdU~?SJLTLK#OksL5zE+^JR)2tW)NS8_kA#?e2hEdo5I)g*1h=t*rmYGofVQDvq17@2bIQwnlT8<V3gHq##dlEXFka&Ox1i`gG*Do@$B97ip&$*RyKVLa5PA<F3|136@v>xR+?~ZF;jvgC=4a_sZtt%nj^qV4uA7$OWeTYnRCjrf4t=Y^)GcQ~q7jjB2!S>)!T~$<%i`x&DloOIFS^`E`4&_t(HMp}8;frK7aB9vOLm{E-c}aZyz9Wk29MCi%FX~9R>iWy`=%@Gk6RuH(-*l#2cfm4l1g^OH;~@t+?e@Y&hKpppQL*Zgk0J~#MFsS;?_a4*SU31zroW^8&1PMG-r^@NTP`yP%uP8ZxETiu*W?zwB!#|+(?wFHTJW;`&z;(Jd2jClSg%+++?N8p|Nq{yz^5vnl)9LwFdCnIjLB|TV`;h_VWx&$cnv_u8ySQVoeYXwGz?d=wUTmOlWhI`6JY?gkbGa<40nC4JCRN3IHbqY6Tr-#NYXb*PIZAq7#EO0lsd~`fMF~4d!>57EaNxpFIRuDcA@w(veBywIi}=H=SB9cn(V^Z1)Chw~tL=9)Zf7QLazcULCL$Y?Um)IUUiasP~A?dA4{O4dZkaZ~ep;qiz{VpgeX(%O7eX8++}Cb${GT>xN@<)`>6(<_8i?FV^HzBKhMJAh`|v4mx)H+IGNajvIh)$b>L?B|=LPXgAR8EZg}`E+CJ)+f7>ObOqn%9kN50IK-z)S{IHp;k)Pnt~%cFQ7y2lY<8f*Y0>BUcnAjK4hrGT2HN~2F|iBUw2Qsh8}c%aVXH8B0UhRbb9f}<$)%cAw#2UcHTUD1q;`HMQZW^f%Iww$&9w>s^!nzV<p8rw?!HVph`HoVP2V{yl~30VGg8vzbemYukEiOrWy3r^hrP8o+rb8C(DpxtB!CKb(92nm<EUz9aF12NbBvzdW{fdux1Pi@GP{qU<c<FMv)eF)VIxdQvc{3ZX}Z)ZpKcuLjwk9vR)MRjUl+*Zz0^fjsk`*@nM!4;bTQFFJV0Yf4l2)-4!o(w#~_w3stIr^j4E`IDLT{aOKfmj>7iWafRZ`+Q!IDWUEVP46c{bOXz=lj>=}M9NiXk*8Zq@eH&z&@*D)~<U~Bd9Z`1L>ng|@fqupIP`>$C$wnCfuTji5Q#u6MMaDWBH7~0J_{jAoIf!OWs<ptz5io8tO;6mBP*!D;I_sOS=csGJ8bVV`X+(>RJNijMYZc<u!=@cQj>l*5yN)ac+>2Cd)Qmk~@e{6Fm3m1oV!-~Eq!9oNP(qVKd71_&<SZzC0%1Bnx1`Jep9Fxz;t8NHT`(t1U9QR{DEq__M(4m~pysdka3sBCieSnCXDW`{RScEW9#FdNXm(xsS3lo3?w_JPBVRV+9aD%iN-<@SdlSWN;4yIAwTI#m0HMp-+)^g8%A#+yH3Jv+@M3lM_YLzi&$@r-%eHb33+5da^xwIe!k+n1#mx4f|^>Gi(Z3|~2KktWstY#OeutEwtaoaQkHZmQ26V4NiSZGUy+8EqPU0(YovR9~%sfLW$)hD7oZ;C{&TNRwXi-qJrN|g<H`kn299G1Yz5yF5Y@KG~Mw^cUJu_)-vuJ&Ba=?m6e<Zr=5)%hZV`D3jxXsFtSqF$<4w1Mk|{mPhf-bI2Ri3HL?%(4l68nY5ux@&T0-4Nq9(_^H>`9)ub=yP^FgNvDZe(MJq(KHLwM6?etXys%Ax}iDb<cM4ssMr8o;rt4yT8wl2O$<8x1<<8bl!=d)1oh(cD+Ikz|AQ_2={dH6P<_ztclf4n%MYpTuz?YvSi;@y8hY7B*(LUe1oi8ak{#lR@+1tIh_s1_G~`VsQ?{G^Hzo3x`O5xVl*IYOXdOGMz76&9LNm8`KQxI`pYBm&vz6O?(m?SU$R6oC8V5c%D1Outr^nbbpLH&s0SA14_R@3I00000p`75bE8zjZ00FfqfPe!4rp%&WvBYQl0ssI200dcD"
_GAMMA_2_2_RGB_LUTS_B85 = b"{Wp48S^xk9=GL@E0stWa761SMbT8$j;J^PFrCk630G{sI%3c}9g>(a@v18}?WSV1Kpy};}aEy)yap@3LR=gvOWsY`>4EsuSs%HW}vJLo94=xY~Xqo{b!2N^PO0T<LwLCb69&hrnLzFSPyp%Ya`Vl4lvH1duN0jbq8gDD)Bw(nM@eZa9$VL%%zNZgBZi0+1z7(apj}vdnmv_yuRZikzNEhc*3W2yoCo&uJ$AaC~vct6?foEg-0N<xpvlapOE9-MYVa9BcShJ&l3`%Rc17fZvh@%G6G#hgdRsvPvOAZ2ImBncDH@LiBPrf^t7W7;R2qG5YWsiH`Dj|&LW8on^Dke}QnO(&mevNepx%0GG4*k!u<5<w5a`ynMqf2mwlnAHB-dpeN2atDJ>8~qCtmBwq=L^YBYZol4XbzF~b<3aWko+h7xW=U%m5M!=(602PkH~F?R5xFv1X}XOD^Zf{>evC$A-o)m%wVdj(pbVDet~Q8UXNI^-u|~YzR`;e8e5`A%c}muSHrd;S<peTcMM@Ot!^z1N9Mb8oWMfpCbNqgWYol8Uru8WkU6Idlt7`U8S1c;HBbUWdBCqsA;Nwb396l8*MU0CX{Z2q+ot2P7ZDX~wll@uitdjtgOZybgwk%@IN_-)i#!hCVH$JZ2aly=fC}~L=stW>YU%J7TB9U|8=_nxYi<SGqYA*wlORKVXlFpJfvo$xYkQJoGf>o7M;b+@`4Wn2GH86~UwWNi2(JzO)^>jGOaHQ%enZ#p7NAXD0?9EiroSO0@Reng1BrzBp(c2uy(6)_h3uhOfL2hpO$D(to`%Ez?4*q`=cfuIluJLb7^2wIofYolkoF`}O9}gYf7M0de_dZb(_zoW3-({0`r)M<ubZ-yd{!(2s<;PL+h7%V9wHuu4>e-7;DbZGnU$&$h^N)-;FJEZhV8HskP3lKNLIo%q}mqaXc*@BX<d^{sjEi8m58y5?ptzdDInY`wj}f@ZqhN<FHEy2<n^zM6@VfzwX@8z#$?GfQLhKU0-vMF&39V;j7JfH+yiEE8I|^0L}=Zqk6=d_M;AoE+bQVF^X{Tay57nYdU@_+73D3Q=JEdClAUfvoEVo0edcc%JE4e;rp^y6417?}7j4i^7JRORN^M!TM-{2m#?$&L3WSP`H@L!tvV=)@1j^@9UT*3YOyL?<#Z~Ab-GP8pftQjoV7w|Zq_?D$2(Q4VIq5XJEnE96^pvj5s=x(Ku`dMY;9QwLiZoi%Ez{a#q@|?*{g-r<)qj?=@-=KfM8nLJnKIU3%|9G6*DUnk!Izi^r|CzB!`(4(eks*S?QC~^!SpFtHy4Yi8ZbbGhv{|ciP62Hw;arn@#Nt|7eaV!rO-Dj3D7=7PR0@rEaIpY(oW)pBi!Rq6m&qV?YsT>$x!0yMG41YapkC>#&hOoa5jEvb}#vbATv<$AhV%zQ>U|>?QorfIjl7|!Ze%Z#Ne^Yv%MBSD;HCh-h7H@okM8&GSxzPQ?PzU5rDc~r`W?&QF<uAz4rJr?;k1u!&*5G_-gnI%6(Q&dtjYoI}E9dFOjXr%sa8Jwl#BfQ}2I2oI~U#G!fn_h31V-gfvJAPo8UuP=}(+L{Gs5Odk7@Ux+0hH{Go?4wIi}Go5TTO`(y*c`AdMwJCi5g)eI5qi_Z^bHYu@HqEOwJ4NQmbVqZ=Lw-VDGqn_dCVz+^W5l_89<d6AH;junTs++zQuWgRtBAu$z;UpMX5?jR&B$e5YZuC^JGo(m->2Ew3L7`xFZ*Et8N#2UhCxy9S;GL5I>}@!hE0l!2m1kzFMI>g4zKnYu2>&+)QYl|11!m;Rb?-Y!l_3<FcnLQe*2*3$wRqE7ckHEr_HmOW{Z5YFvo6qf*K|vE>3EXv`FpH847%=!b~UC0_Gq3V&VdhZ&+QppG0Ze!a2JPbs>f0eL{t(042r%3}7L5g$+D%$6`X1>X-afUe0$%_mB83X`|T|!ra=Z0Qm>*_Zw5}M3P!GIgu8~0K!`9L##xZnowqIVHBf1rVi6WecQ<iiXSPMtJqKL*`_V9(Giarrg$!*Y5EemBt(2@!WRWC<^k8yG7*MyY;t*eiDp1U)ZdN^C|H(w`Ns&06SE_q<qVM83*#_%#ttfO)-)l55M)F4-7;f85_!9!sR|aK1i-?ELjXRhjAw!NRJ%sq`@tExU);%C>p!ZZuV!MUlQGu^!)3}D!|<CO$PCe$4$WND)%K>L(1z*zYh=6%uLRI3PG*sx<zTt#<E=%R1fhF-1J;eiaB2LA=*%v7sab_$Jmy58<Vi&Y=ZPW)`hz7f7BwE=hxwFGXY5I~B&3X))XdZJt3;ITBR?oF#seKOCkC-^b?9_>C|r>DE#Nk|+z=xTx;_IAbg&c5y2ftpNX|L>v3d8!_FJc*dD%CcKZ@3mC)NfPb)H*cG?o5##>@u@yKC`n)Yc>U@)w6gvh=1SRJ@hFIiLR#SpF(4CYRh6RCJ8_u`9hjk=6!_3>31_f`o%(p%@|+loQuo)Zf(C^jWXzv(Ye1K=ZZ4c_rv*vB6!_DD0RaxEu#+tW5WItzsbOr6MjJlPSL?#Y+VjgdkqcTB9imB-T=yYsv)cCDL31iOqK&MIe%N)6lO()Fi?eI|`~^zJ<-vvw}dSTK923fIfsl@(HAN8nfuI`Ecl`RaG}Oq-VI<{0FU@YVmOoTb3+9N5fA@A(5RC>gJ|HSd)5aYJbGT<;2q+(~%{e7URtc?*<x}yE`X{7V<VTM%iuzrv9$OvxoHv1<TFj=RRnBut;>hP+QC`f79*{A@!gXMhfqUnp*{D9KClKgZtjihC@jqpf^bRXI=sm`XuPIy`p3EY5Smf;^_t|#S%GeV~%2fpmr_FT>8=!Z}$Le^<j869124i-P0<F9xwFx%{ah+>|&QoutgjO_3<9#iDg5n%^Oqu_kTVid>k>DIG}6sks|2!YuNqe&VDr1{%|KZNTfMnb*VgYb6oyvjb;u4y>0dEH5X3C+7m7BPp=Y!ks0C%<Lk+Qy3&K5uM%)JwO1=-QD1k|F_^U+z-xdhF+~M@41IOLj<#m>c&4`&CcV6f*Pdi<KKtajO0k#;-SFBH5a2~bTSx*5G3xkkhR<xcl~;6!p|Yn`hs|5fZQ2E<s)tY&BYuHX+R_JxxyZ<T=otIIlw~~#>PB$U1jH;WYe|m#sBXMZCEsx-KRQrySUMz^C)Yle#5{u3dM<z-AHg7b9>D!{`n_ESrm^8K5v#G=N?#b9%QIy=5ua|L+!|0#+`sPZO*I7Lx?>;*&)fRZN!c40N9CK4hZrOOCe*VPNfE4**u2~H6$vr@<q@1whX4;#k}S!BA|wT6%_SrB1X2ZKw-uB{0!_J?&B6!AU$N{y%PF0PW}3vWTvi}7QJA_s6`8C4?|AXNZ$WjCj)M0~QvBx*DxzY7@d5BBcnn&Sc7cnn#>kyNB#OI7qNygk6o@r(6~EW^qCHK;LfjWPI81x)u%XD5Q5SWrfDZnfF7mfP*<pRehg`b9MU+j9UO_~Q8a!-|wp!c-Uqk*IW^w}I61A*J7?&6&^}uebeGgfbhAh*DIoQ%^QKen!WHGP+&QDV}9?X{7RNNwYS0*u&%7Ct!2tQOPUIbtQs~r%0F3RqmEPDATHI3;p-A4U3sD_k6*J)Ny%LG7FZoE-?<bGJXfVXs*H&+SGx+6MB1vp&6TvrYw_((1ARdahbsCQcf3#)cw-tY`awRmhBwSj5v5*i*X|GfYMY%NAh)Vv|3jz7D#(esFG0!^|!EO*h{hO-RHM%d6u*vX|Cu3(%A+2IA?TtF+aTxVejf<XaDdX{X|mbosId;We+MlNHyc^f$@1aTPCc{d>IBn^kcqDgR4V;3yn;&IXTu!d3oP(2aoa*j#!NyhSeJf4}T?~+5xL(_EH7n@%kkM+*qwj;NBU_tRL_Dmtg3Mb&bl<4XXiMDU<^N(?Ywol(?_h1@rrt|57wuMq9{g^dnz>a^naEMVqp<Mz%!Jpc)#HoAq5xgdO&9YT=AaPpX^8_}BU@!5+e9t!FUhe9;H;}HSho2Gm2$Z<dE%?3kjSjJpP#fb{2X7w*SHkci=*xMNy!SnTM)E(HQ4|*w2AVjhcBsSw=bV3x&KNlnv3IAQ?jQelUemaJYtNiNI6lFbA{X(Z5ufZg&*sC8E<!D+ueZt*N~+TZKQ7supWGwQ+M3(5k-uxQj@_Ob)NK)|*Jm^y<aAU^0q@WYe3@Yap}t?QfG*@7FU!b_1Ck9%325@v)<13s<&5u=cKp!J9S&S{2fh>S7UXk$QeO#U3%{4ADfcLNRzWEpY~T8KFmLggxDuoYxW}m+V_(?e*3BEodIojZ7^red*d(+3Nw39X5cF2Oe$xNc@liI;9<Ifp%$%GR+B4(Ct#Aio=3L>tk*Gb+kX18cGqB7d?042>RqnlM!o<ajDusnfvE&hPO_^l5{li5e#YU@o(m%A9_HKSYr_o`O->=|KTmC@9Wi2*}mcgNBZc*P2$-iD7kURKI>;|;hmgn=XazrjtU?en^lg!`c3SU$3+JBaoyde`6=isWr-2HlF?DR<xEW_z|tK7n?32VO>BngxU19!uClv`1a9?kx>ur(p%f#93Q_(>7|LsbfVgX{5l^RI{w&XBB6R;Ku3cSvdIt%6|?Lv5Nz25>MiNtl`)c?BXgri>u@E#!bHRAe|yysCy5(Nr*Tggm72AD{BCq3Ql{0=W#<F*u0ZBBu`0(h4K-b>;bx_&_%i`b&K6Lp6hjRCD-EdF0QKt`;?|fXkakrmH8Zm{-(xeQD*uV#>}N$Rzz6{AmmxAHLTjPD^}8@=X3U##|!>d9vWaHUv=^yvmJl{@O_WDEn~-sx<bB5Uf3wY=BSEC&x~f@oEq)ge;!pw(cf7Uj1@Daf9O>b5is_VsAkl@lmMt^MUo0PstnDOQV_3LIzT@S!hIlU4QPNL5N;c<i+lWcR5=0LrT-iPj}PSvw2e%=Ua>zR}0W`97m-J{VJ%zfY;6mdx7H<su4)?+eJ$uJe!M^t_B2CG}=I!<)aCNef9odnNQx%(d><UN=fus04&9R&#g6v{+b3Su?GY_o`Vg-W(?GXtvNtp@r!Vrx6lNX;wFAgWwAX`#~a$P+Cl`o>{YJzOs}x!f!(JR{@DtA5)P|Lr+}<p58w}WTJ;FaB`6gm=YgkK`Pq4!eC#1)G8dOesN}b8A*iX9`a@_V+dkgl<?LsdNHfUP^E}HtY?v4#TVkq*d+hHbC-KY0jN(l)a_AQylhtCMjD6dDZgIB+0rMG1bnSZt{Tl1JlR`wpK+V+t<n?$%$#;Xkd2Yri&{3<9zRKe8F(X3^p37K;pDKyA$`lz@Q((lfmA!JyMWjoUY@zY9SWMUcDISD_8HFBG6i;v(LE>*CZsOh}hna}Swe}pN6mJ|!)yPq3Nn~@C=MsO3a+fyQDmh6^G??<?`y{%bCgsp<eh63BB*GXjQcajrl7iTR2HOU|1{lt8FjnQBir<quNlJ*?4mU2qc9K2ulH}{l1mVmd=Na^9w+!((Xm02Vvq?jV*K>)0B&6Y4!j_bpNLU+EioRITMa)WR<kKipJ>a~>)tYJFP9UCf4P^?!1<2Atw^@iD#*k{=9F?U}eW+atn>isty<$C);El4zeNTIiqaqG`EB%juV%$m+^Wu$)j3P>vGCq!GeWiMqM}kxGh?vSY>RYNJ@{RA(Qq&ppQs&}lV=Bk~y&nce`T&I-Go;9=NWwxhk)LDlT&kRuove(1Ab?S?n7Eo@4M{={p;zrwqGnQ$Ck*nc4fw4@Mu4o&t-_>w8V`2zU@ZD&5dS8AcMu=O)v+{P+r7!GZhI=*zR<?Yuv5l~Svs}8h^0eD%87{<fyD#dkl4}>JLg;r_lOmnmwmusRZN6y{IEMMm-a4+-a@>mC>EVamXQ*hlm4Ra*`O{#-KU=L2m#c3+Dci`uo(D{a`hrJx!WJ!z7ly`Q^UkC;PVZ<3WmzWv|xS~!vw0edmKBQ?F{oZIbY-XR{Bv5YsC*q>=Fl7+*LGw6JwEaLzYP8zupKr{q5OnBSlOE?fnkgBiqL_Altb{N}!H@*t@L+G~?LKZAgmlR?$oeU1L&2zk4?l3=zKZ4`s<S2%v+>X@~=3yU6Q>(8RG3=0(p8j;<hs<roxXCZ-1a2PkIT4c3tdhJtsw?)6S|X^g*=(EKH%szDv-e55~d>Of_I`o%qnK7)h^Qf)<ZK2@O|o@&U<AcE5~T!Vj^+)*XyD>7AM0g@B1Cobwb?CL0#IN~!0o%azPI4s!ItXQ}jIyt{EGEbGFp$)dGu}5l{n-5lA4y(+uGUV-Rm{i8AX-fhN&V6(6Eh7sIN&8B!RicDsuL@5#{2g+{Nil^qWilvfC~mOKrc?le^4+b}3G4an#r)iRxv5vT1_lUB=T)Grd%$ZTQFZg>%zX_!N>zAwM8*jR7nEUCpU8{93L+wVCjZxSY`Wm1P2<k-)fdhe{yxz#siWS|mHlSrfS78XReTJes8a%Xy55!Tp1XPy-d=u&HxlMDzRA<y(z6eU^ufsmSHERT4%bv6k9J#ne9o;AQULKX(o#Rs50nXm``E86AefXuR0JFwz21z#2?Jb&_9!(GL%vzC2G>g@C>^h8fzi0q2(~>p=VN&CHj9rf83lxiD-f0NQndBoIr(D22nLcL1h>@}t$dHqpE9=25E#{WCOR$oO&vl2AAk^J<M>dP=3eP6V<+ea7zw5UK`#qpD|og=&77(tiAGxhk%x4Kxa|256?xUpG_^%}(vxhes1#GC2SRZnI!D`&AK4U+{b%H}N-!eNis)rea|*lCE7?N6tLT@Y_(D%j&PgG>&tbLVYvk_=h4<#=yjcYJrTKLGj^w)Pc=>K*|DlOV;FtV7-@<7vQe#USBEV|MQZDBT*&p5#yXD}=zSC@6(9De;4B|_M0lx^62=c#|I}<XM7G+vn71W;@mPxlx?n}lF&?GLY3Xs1iy*3~g=iEnAVUj3*_XpFd&r{^PI!6asLe;T>f7S;L&XSY)t1yWvpM}!!;X)`~?G5EC=ftzY+Li;aKED{nkR5w;O-o_vWf|Yj8ONjODOx&gS;QzDz^aksj+VD)g(Gf_y<xdC`?WE;M4plVergbzT?9U;Q`sXFwN*I=e1f4Pq<|OM8eu->fXybJ=$m_kXp1YJo^&_@dbVlz6|+t9vl_fYLZ7%13mfMD(E?$5^iFE-Q9OFU6Wz@5oMdCvGJ6$|K<0>9<cEAEqx$W~sz=~t^mq5pW3=n@n<W5^>2C`d4z-aItaBD)QY{-d!4&O`xjpQ{n%Y_xCKdH9c0XSJUt^1*mT#a)DN1-LZ{ZKwIfrE`>BB8sqPCCf*y`tXpIgPYZv=D`TSMgl?gWAJqZ?1?UYQp0750`cj}UO`+W8HrJ}umICydowV$#@WBBEn*<+>NwX2j)_sD!W$(yA#?rF;)bZu;541j_cD#70Soj2Erg#0mR|#t?`00&G5p?jCoYd(%mGKL4d$AxZ1{M^Pn|ZRp+rJv}&B7uG@MriYc@;!CMR3;La6oPtme#4|;$r3lc$PlOCrqO_#yNq|(c#(!-?zem=({qf>?<xRy9q3S_PRpXTrd`3;1jo^~F4-AlVc=md$N2_VNWqU6(W2dz=y50xWC|sW!`m!RP=EsryRmm6NN7X+i)aUq-w`w>H=8o2%;E_48*k`l|;kIick?t_P{T(Wu744i+*AnwW=!I-JiLYu_uK&0;XQHC^l|Gt(_+4s`ujNdFHHl=Ot@WD_ouYcmzB5K*HBdZ0@yZtyT=|E(ddAyOOZ?3usQ8ZITju~!a4C<?;tj&=u_UaI<d;pNvFVKRU6ipBEzZmI<?sG@-C|QG42ag7DQp5o?piHlmz2gr@nEOtxtS4yyUu1#7%w$o;DPMFf93I1%(AHdHH=FA89bJCyP)>-UB8zyoTg%yRTOah&DTri0c#QN14M>ZN7uz9ryED2J5aX4^xaT+H4gCeek?nd-7&iDt=Ztj-*w!fDEh?CbfsTpjS&2%fKeU}^PNnB+JpL~GL4X(Hs`8x>z(M}`G5t-%F2*+WY&b+N!#(`Z0iGHv{!^YZCD~kkWkY@L0iiKEp;Ehu$1j1_w)<PhK$yi5$=8S917MTcuFTD5+sF|ka%XHU`^WFB=-#pyIhXEbQ}vP(^z|}*tTiV<t)s1qSJwUTv4A_@&w&oJo+p9#Me<!2_H_#tk5GvvP$^!;cAQ<ZIs-}8xNcpIlh*3<4LLf7WVo-gpg>iN^*#PvrFFN?8dY4<drR?_eFFDS$)hZ|7X$|xhb?wwg-~&&v?>)a}#tj0dX`_OSK2YfBigDx7>%#3Bo}}DDw5=SgIwrPe#JTZU61X2$|M4K#C+CeAn#g)7f=mKaj1SD&(V#EK7R*OBS>W*j6AqD&gm3WPU6Wi9Xp9v$^r~{{+4dW%CaT@dwxLt#Ep$=_!Fil5w%hU0goRUCh+o2YJPy00000nuN?{TTF-b00F@>fPe!4;w2&2vBYQl0ssI200dcD"

_LUT0_B85 = b"""{Wp48S^xk9=GL@E0stWa8~^|S5YJf5;Q#*z$z1>dEhX0zUSE)&gr-pO?Oy}HHHBMU$wHjTI!zI2LCY8to-PNMB1HV)L0+T`sK3+|t1fn1VD@`B9ru-bJbrDJjRNc`Y=_9A#_wj|QSxN+*=P8s^)JbnX!MxSxisG}GUl70IBb5o@Y8<&$b?}j+}Kh^9Pxc!>E`6v;Wt2^bev;Gd5>nXi<AR=LV0`<B`&}FTJ-v+cx`_>17*J1bL9_xC*G5?mO6^ed$teh{D#0>8U~vd@#hE``M5AnUXtvrI_<vzO~|4qI6xh5sRAq~YT!<_@9nRNW6V+L)l^tw3K3p!g4hqd&4H^~YK;=+ZIvdj%{7Qk$tZid-GrIV7F>cMk>!vUC+3o9Uca(ExlLg<*u)nqD%5@U1qA28l%#NYBCos=>aQ5*as9>R6qNZe8v!*OXu7u)$7{q+IZj}p1}S>J25hSYi~BpZITj^c^?RnC;T#Z<`!n0odSx3ZdqHWx5EW*nbZ{HiHoU*9A!%R*RRPD+-)}dsZEn;mkwBL1235tJujoOwk{~8MD?d;I-qMM_=vq4{u%`Ka?*SE2JUh`0(~Timy7Wb44I~&QA3xNW<NXEV@=ZNAEBE#u7>BgZYVpx#2(cKxw#)S9=#5)}aMEDAXa4I8qz=4qTn+e{co=`+l)U~}QSm}eVN0C97nXWk8qG-_mY(q|gCmRWIA)>0m|q9-d<+d95$ZS~8-l~dnSE6TmT$I(Jy#ny^Arg#ULdlz1pX-wh5H}uz%3X0iekmrKDi0RPYI2#{>5*^R9dFb70KZu<4p6cU41U^R?{20KnP7iVrA~$>~dR4qY$VhZgVVdVn<>HgR!$UPGayAH`a?N+w_5WQUUMihSBG`d|d)*7)`DyS-V!FtWGg@%XI3UU|{ng@Tzkr$9rU0R@cd-5vq?xi#0m)h@7G+WroHmM5q_uW6h>z*N>E)87ycf9O$j9ZcX3(AS>1B0GlZ_m2JVp#?S8G)eJ%WQ2BbGIq$bNyw~j^zpI%eyq1Ky`7%*()JgP#)Gz?&P!wV<F}Au5^S0xK18JKkN^?2-a95j7pkz#$az26wst)SyU`jf`QZIAAtU8qE%8W^bD)qw6UZ55R9O-cH7C<MPt5Wq>2sfc#$V%|vuC&yjxiSDkitiE+Zdr8262gtoXatou(Q1`J(24NWF}d&Y?u(^pgy1%N5{q@I&w+({hS5gXHs~0GMumLT%2-&=KZ`0yxJc@=-?K2AwmUC<T3ftH{h3%=2`LLlK_#$3%i;ZiXVU4^0^0-J`reFv_RbgV;&*^dj!Q{m1WI?MrXr{UZC`){r(={*@r!itc#wKMdad^QTWReed?uhprU;G3ptCypg$Ny1vPB^tXMnb10%tJWbuKxD<>u!0E!{Bn^p3ymXgHQnk-cG;+7c2Zo;%#a<Wng-&Z_r}<u6cgk2s<<*zSaa(}o!=eK4blgubTwPN_eB@<v}UWt<Ce;~<NL`3+tP%|UEa&<Ng@E~4_haNI<PCrBvNllr^JwQ^#k*V_BzO?4s;1s9@MXv1v8gE=<8?NNn?NciM0GNK0w>|=MXoukohz}TEQS)s=j0xMNxDcuumt>`U<N@uuHY(THiAPY+QIUB*md>4K&swxPAysK-VqdG>8jusTLeShz9*TU7>q3AXInetMf)A#D2DiC9Yi^^I2h@d)!MupJTG9ECv>n*GLOl%C5RHzL0-*;Jc%r=$)XoE-7^~rJATdfHTHa<;;k$FUie=0b}19>P@CIV<{4&D`y0SzXT4ngqpLo=w-U7Y=iu96z3eXxE2K)<gQ`{VrL0ZsE!?0JJY{aZr7)`d4Pb<&Q1qqcQm7&1^pL#-8f)g}k`o~2pz_UW)r-zapI=o+KBT_fx>v@{sY^bk5uI0Y&^NOGel_Hx<PNj6ZqiiuJ;4j7$61eD-#mkA%US@gp|IWY^BoylzX^rA6zOTCtb?NW5J7XC0*-L8Zu9b`7AcH|A_-F=W`DP;hU21@f&?ab-%(ZDY3X=yncZ}Y5}u-?ovFe9MDP9nanr%w}lBsHJ7+fLl!4>eN<GsmE%-0&V~S{Ym<LhsC=qHHtS;oW-*sHuUkfno?-S(pPikd<Ene?gFFLYAXMO_J(0nBH532q!@E3UpVW^DLB)(;Zgj)aYKse8?;<U5<+K&9tXokd;A}0pFWPtzZBG6u$n?GB+>OH2K+Q%dBExu=;fhp9Yz??%}8-czDra4?J==-$J(V6O;yJ)#zV$L9;C-W$8J@Bhblia^P!TTHt85=;9%JtlN3fnnB+<*1xgGy3&?yOQ&y+HegE^iz9vykU%-iK&9grz_rsS40B|rvA5RBu8R^+%oc0)3(`c&-~byxBVKG6Cwa2pV6`lIG9jsr-=X911UY!raiseSM)8?uWcWSDZI!RsBgVj;?L#byioJa&2t@}m95@e9eT6erAT)ldGjxLcBr{7pz6IKDFqPgX=q8UK@}UWQcFzm*VB8dll12ARU)c|dunKkE9Hn8x;1Zo{EMu)VI@L=u5zTp?vg-UWP*<VTJ36Nv7>->1tT~)gz!IzCQkEW_-^du!lgG6H00000ubIGO5U^qK00HF>fPe%5f}xCWvBYQl0ssI200dcD"""


_GAMMA_2_1_RGB_LUTS_B85 = (
    b'{Wp48S^xk9=GL@E0stWa761SMbT8$j;J^PE-(3Iz0G{sI%3c}9g@QU6A#zjBw)N_r@V(#m>Y;eQNwXF@X6J{9=q6Ar_9mU@zkR~^'
    b'I?<$4f-{EYyL22inCfz!?P9gsoH^MUq(vtBn-{@|`VzI>(}Ar24PJWW@V5SoWzrEK{61hCZhhR(6Q^l8`puTvz2#1iWzH(L2V<or'
    b'kpV$>^z618(2%b=6Oxe1Dy?r<Ygd<umCoR2iNUgJ@d-R^M&ZYHnbg5^pLPCiCX7_t7mrZY@_jl=h-$?-K9y-q0|6hoaIHGB5J-OQ'
    b'L8J6h7PBOT3gQD^l!?lUa#TWbsbH09@M8nT95pGGV;-1HvPSW>t9{89nc49Pe56PG@v)cvW6ORtPM`2BB53&w$^*Vlo+IQ6Cb@({'
    b'hs9d7<x13|b*S*m<AAQ=@^~h{Kl(aD(mO!LRSF){lJ$6^;`n*1bx8;jEq3fExdUg)w1JUo_}`xzGqiBrk5I8qEeCeum5iGAN=~6p'
    b'qxC*@1@sadwrMqVSGL4X8@;b24D1WwNWWofPaW&^q;8xqTs7HU;)}4*ZJYgc*7Y4I)xI`<A59OQjg~r9`7PS}<By3U2*yYc|J|25'
    b'xVwHGpP8P(C)@d~YRH}%q$0Uq+IqpMtF1r+aK7B~nopBbrcEOlE!0Q{jJigO78l41i33_fUj37~2MkKVGRA(_tGGNhzF=lnb1wJ9'
    b'RL92c1JDOlmEg;v9EC1pp=;#hD7xUUmw@N(;gJL*J$uK66!QmLUF#qF2PNBb#^C3fme4$n6k`|R1p~8;`ac1{)$nYymk?JDc(v(t'
    b'-3%}@mel*@X5!$L+Or=G7TE-Phpb8WNA~lAuh?Bqq18kB3jJV>9=wP^)riY(w|lNZo$gB!kR2TbX|?nZ2S?Dg%@)fAH~XKgz&1bf'
    b'dN;vXS4q-Rs36|M>0}nnCH={LTb(=47O5Ikl6?a1VvetupHHvJ_vOJIcF3vQX)#kiL@jAi#CRbX018;zEqVitR)22J!xL!5j!s<A'
    b'C4a(`R6^;V5^og5S=^pvt|FxURrfgoO!trc^+UR<9d$;LyRTR@J>F^ma%UxV7#T|;ngN=l-zvJI9>qyUb~?9(L?bA~Vf0V=u|K@+'
    b'{Kj2<GezkIUCBvii!UNjHNKWir9Pk92rq43@j2WXV*mJp*TwUB3}62qD6aPS8|wO%qbCePe(P#F5Nkpj3;5WB7lZb;>8crZ<z?tR'
    b'o&8%F8Fygxfcn<TO=EjkE7x#j>9ZeqFkb|R6xheCFNQu+x@_r%m=jiM3z8D~h4S*_=&vU8N#Tx_gx12+Tsj~0Jt`m~IJf(TV3*}7'
    b'4^ehT7M^B*#NU{M^cpm4_n5Lk84GKiNYpdo&=EwaD+FNNLSDyc{DX)b$M4S#1md$`GW=~xUj;D|u0wD*qPtnuA6J93=})2at4)+8'
    b'B~lMdpB>2b{5XDg&6GO0K5o-u+$@VH#Dn~f+pt)%#udbR2us$rNN2zRU5BCo5kCy{?sKaN%zu+iDt&U;1^9`Q#rR>Qmen<ysgKK_'
    b'(0<H_o#l@e|H_RjOZNtisOi5is)1(V9?EvD95@%2z@qFz&;Dw0CI?G=U4B?rVc4pb&1S=2R*DtNBuptzD(}>e<C^vYJ17gj?+^^7'
    b'D|G0u%?eI~s_tLjvowozr&t+e*tGAOg_`~o<!~W&RjB(mDsxIH)o_XGT)q)P%llGRqKt6p1Zst#Rp}b=C{2D2DNt1;BI2bx<1G<g'
    b'g-f6@zWEN+aN*(89ezy=0e0A@G5>o`=uLos=rdx(piNCY%ZpG>JCNMO;hWGEjd&REmAD>0oe)FJy=yKqTw;C$y7iYJ$*OF1=Dmr$'
    b'&M!vUb*SB9(-C_(t<;=CMA*4bFOrP^_B3sXSxQ_$3=Sg^4M6Y=K)cWJP`{GV@Gxk_4%gyDglhrhVPQ&w-RAy|`(>m;2DblnxZd+6'
    b'n4V}$`b1xA3P5CDJLr73PWr;Uu3Gt+0-#J5VnJp0^*CTJhLaf8-fcy)q03nz+18qZEl&E`Vrn>;(RxR!&8la!Uo)JDCp*Jk>ws7K'
    b'{Izg+Kwm!JYcpcXXOK0ic(iVxTy}x6VOy5)2|t0{i5MrIK>VWn;T?YI$<+^dcV|11x82%EO`(GJYq*$3H~UNmDHq1Xcj7^E8D2Im'
    b'o#0;9(s<+G>Jl=*H(ZS*&vZXBCZO*)6a5x&Iu{Xl7YNw4d@L-L=#3r$*8N55ejTjcPBe=8-T&SB2%&Axo$;o$M7+KuIkp3f_y;mi'
    b'K&920sAJ5uZ!K>D$YEcpF~hnDtavfTM9Kz~Y*aDNyagu5cE*PMjK#S~S0?{(d1xW^MeHS!_W&V-$th#yM8~Mrx8KH7icgJ+HvRJF'
    b'6C=c*oU?ai-8o~g?U=zDM%?@OkDJD;3)}UbH)yh5f$XF>d`bQ5SH%ocXCgWlI$yfAW@VAvs?GRw8adODk4eSIwao?@SYf1$`QH_^'
    b'rhdD4Ui*u?IjnPZqJL}w(b0Cmz~y(WJVS#6DVCbuhM;Q1*#y_a5Vy&hj|j9U#qX^bYl^i`YwU-xG^Hxz_x4Erh@_r8jnsdsq1<P4'
    b'=gaQU9Bg&jBuT4FY~K4RgFO{2e#92S2yXY7QZBM{{@Z>M4$p@zjdtq$5rl}klfmG62O`Kqn;nPGxKG*@3X(yo)zj&NM-eM4;;$Hf'
    b'!2>@8M)KV(RNQ6j2m!|n!2a&U>+EEr)wijxh(&qJT+iJ9%?M!$KCcaIGJ$;CdaIYSFx9p-H->UBRs%JfNibOB21VJPw7bnwtn-@j'
    b'?NhnKIauI~V&SWSr7bR~Huu6qKo`h3ws;xrDa-iLVU|&lvFL3b4Pt7KWUxFmI0hAXkMj-nf7J=P*2thYIkcESdsV<1rAORh#tUe$'
    b'B<IuyIMuna-+0U9%sj~w6q)#do*aeh=!k$^nG7ZOLRlhq86X-CEg)9E{D(G3B9$lI_NHL_0DZf<^3zoo;;!nBk}WF5nUF^MJXxx}'
    b'YQB(PHgG5(cHCWRcF3X*@Vi;?RM&3y2o_q@F=g*<UXJmoPj?da1g1f1e3lobhcx;chG^PlT|KoJLK@?<AU<;<LUPjz@6M=y2NH#T'
    b'Ne-_ieTas&M*H+o0fDlr)V>T-fU{$f_fuAzu@;RjJ72j;FquAD6g-|&3vi;Q{vn5D{bZz-Sn&uyZ|3R;6Gye7^7IBR*<O#1{`?%j'
    b'$Yvq1Io6or%}AH93gBqkCa+_{bg-w_4sRGhQhTYk3o4jdrL50w1i9@d%d>c67bg^=o-UlbIIp2Xy`!}LQlw}EA1?VtDX;p`WDj?1'
    b'Z#~u`>0Jxd)4xur3GPux32%aMsBfM8L7~JU;qDH%;tY&fM!L@H_JkQ1s&?U)b4sg`eIo)A@l9OWxRaItaJq*T7H>H-%68a^DZYpt'
    b'_`s|WS@psZbzKe5GR2p#%Jo`gCw~(>{-I#3G%@4y4!`I#f~NPumD&G$I3d2IJIMTiu^`EZe|wm;{rg~$NHdcHWqHZ%$~xIUu0)1y'
    b'#j%l5G!ehUM>1a=_Eb>HU~pihDlXMW6HVN&eg7pk!0V%HO|UY-zS^!BYk%MMBl;_1<{!OWdqnq#=sxO(tekVY8SuVF3uc69RuBSz'
    b'D`)OiRL>j+rp)IM?X}mfK`7`p0!fs^GDM7%wF#s`DHpyyKYT`yrEMJPk)i&)zgv_86#!m$QXFcgfySCuH^dAojw<2v1Hu&s;qQD='
    b'tQSH@@=;{5NF5wW)m7K!A~?6?W!lM1Qo?BiHpKjoyB@JhQ|gGgOS-nSI;cmlO?<B?D|4jAMh{MGAw+a}KOW%X^%t5ATNP-h!|{L_'
    b'-QR}p%$w*Ubol6X{M4l$OE{qlcwGz}P`v~^UudXx<EaO%owe*q9ij(^2A0=FYo~}V(V@AKH%Q(cB6-}Jto6Ysm|)7A2S46B_2Zgo'
    b'XFT2`*iR>F=vR+ea4Qii%Sky6dsweI%K2EeIt@_Qo4$s*VUOc6@l-|}T^IxK(d%Di!u3z+NrIm~KNA-#$@N76w&^WU9RwsZ!N6di'
    b'r+y1T`4`qNbFZ-{Dx9}?bOghYV6Ym!g-w77Rx!lE0j>r?`CPcowEa(KfODO5GXju~el;`WKo0-{W4P*8>{Rp5t&$%*-S7y{TNAmo'
    b'b$C*TG`TIiR<_JwYE$aDNGRu%TBM2K2zz_GC`FHdrtekt{0me+`P<xE<`%aiKXrhOvT|}JcH?S6^koJ-_Dt+2prU4^C$t}??b1S^'
    b'YGANfkn=uCb@7V4%n_}4pnyJ~ld60TlR`nz0{g}CLtx^59OE2CIr7mTQF?ckp1Zvt&L6|4=3XZQY*(V~D|lCOx_$KYr<%iM?4ukP'
    b'311e>aFt_j;P((c-RK#m)_Bz;B>2lBp&CeVKlT*DUiP!wVxdE!1!us~$>Im)`5UWV{_k?yN@6o`P@b5)Y9GsjB|wsc>a`aXZ9&uA'
    b'f{{0?hFXe_7_XjN`b$qHb$O*x0lNB9p<8Y+i@0Iz@IE+ri==Wk@6ovp5x`a7%LTi?3dOlr*Z{ps7}8e-I)@N#?>E&1!Uyn0lAhW='
    b'{S1C<yr%X@K=31j;K!^l(B1+1<3h`46tc@D7pS1uPO793pPttQv?fgmRD7caw!`sCcz4P9#a6h0-~R<vS_CBiSg`*B6b*L7u+0NM'
    b'AlKN1@&R)N4K17^<oLL-2%b-RX44D;!K-JAL_6i&<R^!Fum`A0X>mUSLUZ*gYIRIOn^}zMg4h37+ejx1;W99iM2n*+<5y+D_d#v9'
    b'GVYiE>pK+>9%FM^^~wQZ9yi)AOW}grGSZkW;apJ7S-VS|{k2RxnHb-Rm6_a#q#PQ9W>>7n<1FI8pwK!(OAw&knRt-U%`Nu|nU#>5'
    b'e;R)uqJ~tOs(plWSk=3lyf#fGm}&1c@g5ZuC9xQp1Q#O?h#~j6`!giT=ah8KbK6oKm$c0<8GcBrCm!gGc(7<;h(fuSWiu?GAZ`te'
    b'U7s+g>%r({Mi6wKJ;v<y<<HeeX`$YZ(p5&-L4{K7izq=}f^l|M0HjJT^mpbAcaY(ws4uzFF};0Y%0g!o+&2<k^$lJ{TB}8`E5lBj'
    b'XPy7RA9+e19uo$t5~HUvSU~iy6<1^Ksz?OD*@wD$C;$OcpVtBOGcm1q6K_$UQk<L)m+LTE-IMDpSh+aX6m=sJi~K(i8~V$i(n-rX'
    b'HfR|`y0onNjenfEUg;5HKsPl~N=3q4ZNVh{!T+3tf;nvp0e-HjWTjMM<Mxj79VJQIcWB0ktDbv~^-c&q`G+5HCI4+Q5HQDMHeh<+'
    b'gXN)Err_Y>*kM@rW$3JE)CF|j62KwZt@j#y<1qr1$HatKB9((DRc~P(%!4*$|20bmthI?t_P(&k1MVGchRr;*h@cgIA{P_}@JOwS'
    b'@v^Et(#dx~9V%A^_p_lqs^kTyrIvV6yU#0nj$oJCX1eQ^bq*l}%e;fTfxns|!-Nc0*2-57g<!0S3SFDHB(HJy;^`K$K}IEF$|F~i'
    b'Ku?@9v7W(-^u7>~I#6em`BHAqMjiYeZN6c^@I@#qko!gm!A4jtP0!>ls)BcKKQg>Xu?^7f1T3EjMnPl+*ue8jl_Dq$O;8Ayqvc|V'
    b'UN9I^d>N5P&?FxCcg_oJdgf>~(yt>8YLH9oV4v-omQdwMCEKq+K0spzc&Q0$P_SJdPQ};)n>)Fx5YbDr(lGl4MiRDZ%_|_wruiWm'
    b'y2c*3+S$3`%wu==Zv{l}LR(awa!UP2Rzv#f7gZ041yVwzi3MQL`lv>q50~psoo;7ya)phUi4;9+qU^{}r=sir)6^<ZiFpxRe8y=~'
    b'`*!(0<@hzEWW&KsZ00C8b03Vc(B#<}pfnzzSKdv6`-oOHKu-qRvl8n=#pn3k%58H&1aA>KfKuCm)aze1{ZM>F{v>31@9?w6q~f!k'
    b'Y)?4<j-Ws(ufl_zh;F;oz~oovS4UR!zFk<T-%)=0_DF=bb@zXrJQAUtGkVqnPtnSqwOB-?rasZAVAk-U*s7<6SLzBsk}W=;XzC6z'
    b'jG)wVyI)SH+1{s2*)4$hnL<r2z$h4gd(l$?b27VX(n6OGL1DHNqx;#`?T<9ne(P_HAZeZwsdUqK7l>ru;n3>E54fLxh50aLsNyB#'
    b'w23c=?+(K8X8(=Rs>3tJtTa*q3EC4=fq5xStL9Q_EI!32;Rm4C^e2X0H*>}PrxS{fXeSl&mab?W<qst+P7oM->QuifBWIr=Te*ex'
    b'{c+6cU9K*F@Zgo4Qq~hX3EE1}ncjTtK!iC>KRErra09CT6KcpI{)xlgu-z&E>pA?b)@?pal!D*88Y2JfK08d4em;|_<vBXIWpZxO'
    b'qE-G${wATtMK6R%%7%fYh#2YUH|Ws$H>79KF+S%GXaiR;X^%JvlbK2wZg0t!MmSCe@22@1-imOo8ak`|#qn!TGMFyk7fh08eQu77'
    b'H4NyC@m_TKUzZ~9^Nubj-3BwL$`@ijhY2G9u=Up@gIWg>F^WT?Se;cW>7k3$Vq@EM0W&);1(g>PO)!>;ComHD4+NLQ&%~WXHwEc`'
    b'2&w-XFmC?x8$>+L#F}K;3zLByM9VsvQAoJS!qAd&R0RZ)AYLLc+;Nv~5PU*sX`EgnjTn&CbQ%463P{=^_9))iT9q~E(njg7AYjU='
    b'1|T9e$~K^1+!@Gz#X1s32j*L>hul0aoSUtz85dUg({kj&s}@S<_c%1T1xJO-zU;X98KfbYAm;PC4i^0uP<LY)^+|{hs?P@#Wl7Kc'
    b'56Ecq082PsYb+K5kIQRJ`vpo*5aq1^5T%-03{OojPtJoLumIGJlMvzX?wi&C>RJBC9)~>l$emp=1eAj+yYVc3W{#x#RLOO|(~l)n'
    b'xh1*^Vgsv1ll^*&vq}Yt(BuwPs`8E3om$cKnU?$ZmKBRua>E8`%l#r>U$!aMhy<@0hJafaFS~Z(G*Q!hw?jb92MdU$ep2#C@@?JU'
    b'i`!%ZWtAT;P;CLsw6G_tf*Mxr!i#?uf`)OT=m0j67K6WAM~!S<+(9q9J<l-ZzhQRL(n+^FfIQtwS_P2T-=xPrh)Og9V9D@FScyui'
    b'x0cnu&N?IW2#OdC@O9lW^Y2aBz%rt0Db63h4;yRMJHcK}GGIe-PUVhtMK4B;VL`<>SA$kA{b%!-5@rXmOMVmVKz9g(c~khulc#VP'
    b'>LG@X;Byver0oUDS*Nk`+mPu^;!p&9=v}KT06}85C!euc?l?4D-JV$@+w~@^`R$NCc+<RhtJQY3syw{rVkciQ(-Bp9nTrSj(gb?f'
    b'qDwG7`y5c_CqSczxWRUhh{8QcBM0V>cwfpcQc9K-nodfe_4(R~gAZu;;lmPxh~H+3iH<>>xmi6DqPir-g^dIe<T|<s-8jz+vT{p5'
    b'*8@Mx9tcld+~cp6yhT~P<Dn<14sTu`Zrl^M^=%8rELQp7WIH-hx25pl566`+()EpG`fK;z-$+YTMd7M1_G4N25I9s`eV?62SDrhn'
    b'TFvfQ)px0$pe7+1d&|h@_Nu@kE-HGk6{uKgg@ytFQNGZBMx+m|!B+yXQ+NGs;McUtCS*<E$7e|GKAIjt(5Mb8P8$$@=MB#tAmhI5'
    b'%zi}KvJ0G^iTRl2@3{oyG7CTaL1F+1C+1$H_)Mzc(AyY0pJWVG_e6#r=Zv{Xs}yu&s$@Kg7Yu(qpim;&H+B-*esVwlR>dEc|G(6H'
    b'f<vtF6R)1<njv>NDdW75-cTOv=0^OO9sAi^bTy+CtA7AD!Xdp%Q`m_<*B4WRqCT01H&hy!8G7$OEB)r&fX~syhtrSR+z(*D78ktx'
    b'x?Hz?5&3ngroBK|<m=J%OEWYEDq^3JQ@Bk(2L2hrfzD)KKFoV=BWaE>fMXfA=$S=hb)jN$-URl(AUh!FcR$@O=dLXWnR@@l(7a1;'
    b'*pN_Y$HTJQ&v!+z9S~XAoW)FVStmy!M(%R!%wHAuv|?j-6V4lWXrih!oFN6}Egy7fh9tGuKEN?i;+oAcZMrJB>%(=vW@6n>4i~{q'
    b'p5_IpwzX$8x2cw*F#niP`G#i;|7ox3jMU@CE$tQ+ZMyD|63Ac-iRUEBsNAuqKC=eAlowK#$Yf)UR<qrasbtiir`tGzHyBw<MjACQ'
    b'>^w2mVSN&Fp5~Xjs0*tL#C%!~z8dG9y51W&QFzdHF;9CWgZpv_w_S{{SnFMk&d?7FCUuNgJ~S$CF{<^a<5Ad!zWU=`*)lm?&ms&{'
    b'Fe4qmUY9Wax_Ww{%pxl&ex+-s*VZsa@va)X#Sd%?F5I>ltJd(G>jAIiGuIjDv0t#;BK65pnwiHjndW`DzmP}tOE?bV_p=GTa^wI2'
    b'gdOcef?g`n00H|kfPe!4Nm2j@vBYQl0ssI200dcD'
)

_GAMMA_0_RGB_LUTS_B85 = (
    b"{Wp48S^xk9=GL@E0stWa761SMbT8$j;eY>nuU!CtkJBKlgA@>O)g78riQK|$2ycre5-X-~H+3TnxiY8_D&iymF^l@9!=y2(!F}-2"
    b"8@huHWfHgVV%()|xg`wBeZL2878YN2%iACzVNgML!mVJLfMSZcm5lL0<Z=^w9dN;IaGgmkz5h?Hr6eS5A5d|AgZfD98KC}LJ@v&G"
    b"(`?sA2Jk+TXRz|TXy??s%$|L#ITCtMpHJaX0^Fg!ngqBtmM;4ICL&BM13kNppkN8U`9x_g;J0_b?(UB*+vC9849VV_KR6m{nksX+"
    b"VFvh1aYERfrozhVhYMpiK-+G(b4A_V8{xj@E-5$KJbHPqdl)X|0%^2SU)=YfqIraGYl@Q%iOaA;tR#lsEsJAfanq7#|7;|rU#<Lv"
    b"ASa-xsJa&1$0(4P0?%R%yBpr<T{xx-j4%qBUGcB-6_63YGsmjcbD7S77dbH;rNX2(ynG7hrxhQ#-qqSh!JwvEcU?#`yS<|avGN^3"
    b"kl_tkB5>5=h+-=fyQ)EikU&lHHbt9>9P*|I*I(?f=TqP0w82v&3#!{*v)DP-&Uzq+$K!ZM%(@FgVN;OW_E%9A8~{{qPBH$twwDV6"
    b"vXQAb#`laV*4acsOR+D~E<hKkipA}&;EC&%_lGCqUFanqiRJC!4VHjZeIz4GJYC5fFf1E&m3w)4y#(Ho@C{Iqck3Pw>dsHv)i^{6"
    b"vZMFtF}aaalyjgqoeo{{8$f#9WYxZBW-?e7Ey${n7OjG}vj$S_=D5(S*F}T(ma^WJ^i13Lj0!xQ(_13ea2VbIm#v~1%D55}3b|Sm"
    b"T7F*V{$3Ys<_ag`hJ9WkCveEc3}*uGU!g&=^%s>0lsd%OA#yZ{(7r{3x(PaHWB6^gK&Lcu0$_H|yFDTccv0B#V5bjL<v2$-NitLj"
    b"7cpEl%C{N;DKbA1u*3<t(Ow86*-<=xW#{(=8RgMEfPXnWFzH%UNp0s&-_#*xRVvn=d78ZHK|*>>U)#+Y%fmD`E|DaZW~vuYe=J3}"
    b"w^l{OemRC;Rpy+g=TR3?tiCWdi(AuLK=_eE&Z!ktr+@V#SivXX^&)86BXHu5&gGyr@K|!9L&Ax_Y`BFR$NUgq8hkjT%AOl82MtH$"
    b"Iej%LJLBNaLtpJ7FaU}(n2V2#Ga0aYtQU&DZP`ftx<e3n{j%}6^7ylj+8e-=Z=Q|qA+4D~Bg?EWX?z!qmi#$Cycn>5oI%dIDX+Qh"
    b"4-)EGtbMEd6fVJoA1U3Oqtv#e;Ob~3#h1+|LEvw(g~X7fGudhupTLCuoI0;j^XZ>3T}v^|ablNzPz-r9sTCvsbR!**p>G2wy@k}I"
    b"p3$2CH~0uLtvG!P8}%Hux*0uir@Au7Ta<u<Lc(OJJV~i)?d@3x)!7a((2HX7V(MoK03~pd;2FqpObsUB=0SVxu=9w9YyPW!U}3Pa"
    b"u=A}GhOl1yv@G#ss=Fx;&rMiW4uirhz7{z^s#*c0zcEV1H>H0<xbT86=3wG!wpFUVe#Sd(_6X&`wds4!+@g`mxb%As4Wlhh^kQQ("
    b"O2iU3SlP%J%$~1{OrXOCWo*&ayv);t%M;A{LX|hb>tW8E@Q2L+3#LDexqZTpk_fM_6W9Zc!FG_lgbS@^@L!s@UgpV4Y^>(F4-ol7"
    b"<f4f!pkJM97P>h~VMGGGez7thre-@#w(=&EaX$cSGJ-gkNu}(y6Bz4T3xPh?XPeR^0;L4FIlQU_Ko9Jho*Bv1)8dG`H$0Ksi7SAQ"
    b"*yxe#RPu$HO0*I=1AKDS&;<VcjY1hFb{#q`Vm(CW17qtgp*eeqVoH2^K^wzqkTH1@s-<1k_C1^B|E2sd6c-;N#pf84pwY1?VG#g)"
    b"Y?p(&T8<idY<x7TX*yh4#g=irTJsMqdrKlY;YucMZL2RN_T6fx9mjIcc~mVi030r4kjcm({Essy8Gc!8wqR}Sxkm6Zs??$~1fjlz"
    b"{`n)p_$lvXf^c^nGJm_cC!3R(#dz5PDV?H8iwR`bNsRv=8QSHd=CA?Hsa7{TYStlmS5ui$@zc{9Ak${yBW|n#{AGQ71v$WGElAe9"
    b"^Z7cvE|dWWgu^t5OMrp4(+D{H@EL?Phf<HPDVV+a3I0zZN{Rkf;GRFL&JKZ1{?y%<YsV1|bC1{Q1k(GzN1#kJ<=D-VRW*o!181Qa"
    b"fYCx}O`6+>L#gS+8t@t)NVGBYPSL46#c1h2g0+g*neilkvuRKW`clQER&VUq&?Ras@*~^KCK%Hs!qUKOzj?Ma*c<{p8^P%FdwOBu"
    b"R>tq?;-CLi($>6%xf=C~l!LY)2UwI8{Uy~!!!tMr5FNJu&Evt*R7WC}TQi<~mfPk|?#mo@^LilC!~=j%G`6V#_nJv;vV(XVs6iFV"
    b"=!Ng1eSOzP#z4u+c_pxbMqb{>nO4USAPgT8QOWX^ff{-fQsgz$HvGNxT_3Mx)qd*m9&+;h`kc(yV2u<~y)fmaJ#qI<&C!5=tQ(P`"
    b"wUWUc1e1gIpw&__Y6)_%4*CVx@&(+}JdHUXQIGd_<&(L-{#7|gmSt|aE4&~S52hMv+Bo3weji{f2=LUF!3?g~6IlS~?KtzBu}^bU"
    b"_ITcPVJo~(0gdW+H*a}hw~QlNS^p-E(ONCVZOqhQ-iPY6l4f34natz+F9q9ok^Z3GvhdSTMRGVfnv^eaV1-hd_g2{Fz|T09Ef6n+"
    b"HZh4F6(W`GMHLVT<hi(vRrH#gOwT57xS9i);c_|K2VUkgY=1Pk*<;(XWp-CrLPICUPXaC&Ey9d&z|0QHSw2^)E*wowN~rCK3fdO+"
    b"LJN&@^cScCn|u>^WHV|8APxE6=T;x@jqL(4T<&TM`^nxv3*<JhPI1s7r80?@%J;pe+MM6$S^WHMZto+XK_ecb%4$M?3NwaTP)we*"
    b"5x|9Ds*y*|Is^r{Z2mzJ*2Ia(QmM*ti?lc8ZL1MX*Gf?TW!Dpj_<fJ)^8UCOMdyU$DsothFuY(u+^IviyBjz(jfE^%-Q~2L-}nhj"
    b"BL!dJhBH;3d(p5`Fs(*GMZ;yjU*O;s(Vh@2GKEoHbQ((;OiOa)`YIn>eknCkZ~m`E>(fJjYtbG6>Z%pq(2Nd=diR#%*4He}s^7?D"
    b"QoF2&6af#yipk6z-Qr6!{JR-2Zmh8Dewq$0M5L9lg+|gQ3UpFX?$@#XBe|`n8sUlZRWI2_1WcZwQWH83z_EcOKz=SJD@=THC}wKC"
    b"xESI2g8l*1B9lqI6ZhqZp5My9+h;}@R&&ZC=@jPrhI>nc<8M?%xR{>l?#U^ww@38|HjQ^vEoa)*Uh@~`7)ewjhJ2UU@-_^4`%fS`"
    b"nr0g)yzTJ__?Z$MnWaAHapj@I4TG5i#CjANB`#!(Pkk+BT`A3S(jduv{>yEU_p|EUu&&eue``V(AoA>-C~+8}9x>)yPa9x<pUz<k"
    b"M-L#?+Y0f0j0mlY3q~qEaPKzyP9KF4?c;JEKbdswF5rnpqJqa}IBk1WcNi9E%<!A$VgWSoT7dfiy`WUTK~q!dN?YL&^1cM}@5y$Q"
    b"(jsQ=hM(OLqJ$_`f+U+Kq8Fk1+kFF7_LjO!#`hz4ZTYP2C{m6N%<^uJ&>vg<z%|)R`kBzJ*RglA-i`iRoG-E*32icP1xS6Q+Hq{R"
    b"O$M4HMzFtHA-p`%f1YTEKEAE8Y)gCT2HGr$-=+|a$}sT2yo9Xe1s^ad_}=4JyOpWN8YZumDOzg|$%JJwlL)XskGCkVWibyo9e-pt"
    b"Hf!d)#`AHi^-tZ58>)+jmOY6<W$^%qj({ZF`%ecUzR#=5{p-vtm9G}O1TF6PjzL<>qs);djLR|VSX>#dp;*$S34<CVOy#BW@w0nz"
    b"uoIjN0^jzj4=#o6Z%431yeyTIsR!?&Jzg*%cFh6Phtyk^ESJRWp@f0N<IIcgoKsb&L&skFq{UXLAyF}l0@kpCz;<7!si6@eiGS*i"
    b"Z-lzvnm7>wBq={*_)jfF-7X8fwNKtJm@A^!SF!0jBGM@A4z0a?4jyH^U|HPiQLd4na@_?WRr|LkVX%r3<H8xHCyE`q2>E!<JOJVr"
    b"L|5os@+_7DBDdEvAQ5OFVoo4`(r`yw@$}Hozj2O_ieou}I3U_Ih0qKD>^c9BSeP@)b%<=Ww9=#T`-GBHaAM`!An3!u6WFWB0vvHi"
    b"@fUQq;d`6nyu%^hRppB*0z_-?{;lmGEzn}I<Ep76E`qdB&yUMoF^V$Nrn$4AJf0o^42R27A?!(CVsSYELm=7%+Z2uH^gbmnrc<IB"
    b"-+#-=EIC96Q6!P5s!MV6ijO3!9}OB~qc2<#VpaJI2X8xr!EPVa7GY-_1=9Y28-@(fG(7DGddKV7Za^Gcy4YbZ&M8J;RUbJuk%&Ow"
    b"p~a79Bkz|$r(;G&ka-p2L*PB1aPFOjVgta-#-5@40tsEiHkTBahqkdbdb>*=Z?0>7Iphn))^A&lOB|K><z%oX7x{M(>$Y{^G>L*b"
    b"uwsRHJsPhpsJU0WF|o76u_M>CRU!<nQ*@7G#IwOeM(*Esb8+lz5=_K^iffRmGV^BZ^)6f%v+y3msU<9Tfx1qM>{0?a&hC!b`9<c6"
    b"O&vx3{T{88Bx5hj;~1xQQ{BbTtWxwR?9&n!U)k-1lcz8sm4oTCSvV?f!hDAme4=`p%Qxne%ZVS<l5!)OUyClP6`csp)=`Qgbyc3A"
    b"tb0Fe4THN72ZV+Fqm8E*>gRoN1`Bv=R)h&yi+nAWm<5)zrMC<g<}FZsIhBhT>BmQbKaid?q4>43AoP%vxxhBD`Ds~E7|iiwmlt&}"
    b"@GUv4tKLIiBpb=mDQ}hTE+u&>AkO_2rx8Bq1`Awu82qMD!*c}>RBuk$#yFk!?)%Qa17<RL(=ou<`{BLC4eV-2f576}rvZVPw|dZE"
    b"XSMPnHzvZ#O!qXCmu&QAX+0MKLl|{;0*=z_6N0r;3YuUYL#Vo|=FT)HoRS@oDL5`a$QFImU}Wv?`dsC0tmLUe)Y(z38#|WCK^&nZ"
    b"ZTJGlNT#ldM}=5zaS_DYWay9@gNV0ps)_{yd^WHMm$m>%kDVMCm^a#lpVMQDbKgWYP*&dySo;uJr8KG?1znCkg>9jKIS-cU*reo*"
    b"F3s{&dV2B*py$am%66LT>FO}(Z}TW48=axBh-m@08Y_9=ef(uG?O;kK93e3OVC|_rCf+;SjFXJTRe?;YC=S&{h-u<~L3@FYomrMS"
    b"IVt48N_bvRTSR1U0{L^^b0*K2;)5_VZBq#)#^@7jxUKwwzoP#IOGr2ya7+oRAur}$1yjE$8V>)mO|7+^l#%kImxo#qg70(jMtye@"
    b"6n?&rEONN%^fs;7_l^gdjM;~F8@38BiA5&y_`Zt-1^h^DKI(er9gX{)YfQ0U;?V@uB+8>Cn&(q@&m6oV$6x96zVREc#?ikwSaf>E"
    b"tVfuc3IM1AD*d}TuL9p>vd_84f{%6L?EAB0t^pjLB}NPG^x^l<^R(MR?WV8=T-RCY^ZSk6`fHCSDmXVzkD(=9=@o6+0ERlwP1CZ5"
    b"KXa5XYJiY9_?c8*8xLD$k?in)%kW42aRbj<(&ESL6m{$2m7SiOZJ@2bnXtZ49=g8cFu$o5m*lg(Kz}RrAO}^eWpt#un4^qjoH{>#"
    b"nbcQtt_qII+~@)@TS6wq^jk8<sbc{eWRU~b>>pnRC9vEl_UQpbEQ}5WeaEcwa{5yei#3`L=>8%m5Y8a+xJ8*kD0Ajnboy^7pwnv>"
    b"&CEQt4tQ(r+}KS-F7vs48$#v-)f;IpQD3WwazdDdEhGZibRLz9jZ$hq^2q&-{-q6gKme+ZVd@&blL)szT_b4wfkjS7O`GCOwFb{X"
    b"`IzF1VocEc>G(w%Nl_pQNO}00nJOQo5<PG2i&gsJL0y#zc^J#EHuJcuB@AdNqZg3siD2$Qf6g%#<7LEhlu_m5PTE;YT8X%Tn-_&2"
    b"Z{}}VDE|mgQMkGslN9%60xVRk+01H4#B6)oq;E+W1EoFCMKMD+$WX0rl$&d<8Abq#UdvuiFbKIrX6;~n&X@t;Wj(U;h1P)uUd8U^"
    b"Rm-my=`hemmdoJF|3QrgzlPl41g+_c&rNALrW}6u`GBznUf^=Z=>0h?*dzaK1?{~_>S1rmwbfL!iy151v^AYVzn-FOw;A6YurHW3"
    b"{GKIlp!3<YvPJ`rK<r8&{8VnOsnhWS1t%rkzZ7_jjQ&?&@QDONdke2!mEL4u;4PhL2l0Qr1?JM&;^3aI1NQMW`V*OMuG#7~zT^HC"
    b"{S(Z916G2>Px#V>u7RSem+HMdwf2HpEkY_0NkA-VYlq(uK%a)|zBKICAE2yXwuBHS2tz4h%aI#*UTwTNuDC@O4w{wbBs=H1k*E-H"
    b"uMpH)`|N=xvJ=+LZOf4+EW-t^HgXDS-|aIEc4}-j!Z0PwZLR5eFjq?7#Sna@@=(Kix|o*60)Yvn9;=Ft26r^#C=H`LOb-D#70SBo"
    b"m03L+%xpMV^+`fwcYD^`+%&Ze?&0i$;IjM|sv9yq^W&zm)}?~i7sV%iM}3)%cs1NRgww$MU{vNTgao3zLf2DGAqK;qVRU8HHs;L+"
    b"#(Z?Rm-x!*wDjesYJ7aC)Um5ADyUn}u5i=Tp5Bi237^_FYL-1eS?xSRRMdU3{7zstp9fxXgjxC2Rfy}5p}K^jNT8g>v$o;@E*}KJ"
    b"<9><ZMkPSd!^wqK*J!7y=VY^lRj^Z7B~O-g|7YksFtflxQZ*mE%BdHefq2^ex9R~W$?wh%rBl#R<ui8A%ZP6~VB{23%wggcySMZw"
    b"&DeAi9a#}P+A#+=Q7Xc%s?hp@iLf%d@VEnb3e+9x-*V5z672>_?uLaqYJPbO5-?H@V|98AM8nEpkwbSmrrVWXqf>C=!5Pv8RpeI_"
    b"P<hz4$t~d<>mu=bydHz0hXb&uNEGcMbB0&CZZzd}Axx>7laK_Y<R*PXPqL#(6=>h1r;4qnbtK9m2d3GeRk$0K#|m|=JEP#0&%|_r"
    b"=OMGi>eK&hu`O)qZ@HZc7eUZPN^ASo1O<MV^p@{xg=VUAZqJslbswzh_^j`|6o49BrOSOaO0b3#(~c~g`AtPOg=~)^92-x~qZNP1"
    b"o|q-TK@pLY=<58x*KpUv*Kpv)--X4H@P#SnS!y-kJ!*#0I8i?w#z^S4c0^Vyqu2I7<y*@uJP&jT78XX(*az>I30t|=f}^5cC7Op-"
    b"_1d8dxdbU*PWjs_y_2x#=Tk<MjK^sD1M0)j=-%fL^H;NvWKLgRFYu*1oJ7#!nvD^c)j`6CMMfq8N0%};^v;ZIAytX80qW#-&Nvs0"
    b"Tq|3!JMitrt;D;OY3c4+{`h8BEV+r=WzH6al#MxKD>sdoM{dJ-qIHYvSc4iwCzBFwaB3aHiJ$AQebIFa`V~LC<wF*6#V4F7M-ERn"
    b"xy16hk;VSS*_oZ_^4q~#%t}u_tB5$994(Ep;Z?c38xz3&w&HcsyBv46t~8WTKjW+Sd!CYqVyhei(1e!2ctJzHD<z_xlC5zpATp=-"
    b")8_yMM&Zj>YM*NyqA%bmyLwS2^cAv)rBuY=PYNIfbkW7<HhN}k`vz!QgRFu`>Oq~z)M5vk)=>>4d&AA#%<Wg3Wo1T|2<}d-+$7ZN"
    b"4Mp4q*jA<94+jmlsVg<}aNLG&<V#dSv;Bq$gkW5Y2_a_O|I>7Npm~6#IggkuOd0e_hsKlEfz#370@Rh&dLzgu-YN#NU4|qh;g&T("
    b"^cd##iBt1*^bQ>BhDVhSb`A)Ol8@+pe*jQ<6K8NHI?hr~!IWafS@b9kO;1rL*>E$p(O<Om!;ZZ((8p!=({W&Ei#L`35mMumbo)rJ"
    b"%=GY*nTI@9B#s-$130v$ZSfSaq}zT*dZWQ(LipK?!FVw10<aLl4-TA<vndWqsQavn-zh>vS1|^*axKxpyqihj^N{^r0MQ0RGy=-}"
    b"y29V|PZi_}wR%~ML>5AwVp$XI=;H}(($HW<;qv?gbekoEU5GZGQ4qc!1t7ca<nDzkK3d<@!ZbQYuvE(IVT|m}t<x>4np8~f1!jDV"
    b"fHSTtY^(BZ;l){yl(Z85L}s%AuJ^4=5`JtI6*lJi(xt$*r=qchU_i}@GnrVNncTGvBnH(}7LI|LP)0VXx(emAs}sNl;j14!Dhtd<"
    b"Iq<`jVaSyy<4M_t(XqXInQ$B3R-JwNHmN6*r9Cp7Q~9S1KH`iFSfYhsBoCVz^Wx`;b>cvEihP(j2{hDSpu{({GS3^Qw5(V6f{}PA"
    b"P}%`zN~;13B{R}jRCzVyfQM$MP}tgj(uW`%6eOW~*Ywc=cp=r$vd4+3WJ|MGOupH1pM%+*&EtId)qRk0St$;s(Kd_TGN(0Xnsqhz"
    b";#l4C$_AY7nGi(-=q@N10F%vY9#_3j2SADe<6sK0@eWUs+am@Ep`5C86i1VmwrqmG6O6nq7v5tw6W5{;5qfy^JqAKvhd6{2r-y>Y"
    b"3PLnCGtUsUCvLkNiYTjVew6@f9*4$CXuLWLU+-0xH!V`Y_n7@cooo{Dr@MIsEy-RT;Q#uoc%BE%+qkvM{zCn=`qVwWgpJGG$#$KT"
    b"KegH%mnfrsBq$xszSYkq$g)YJw_L8&m)Szt?PFD#MAjz($~{X(7DYm=oPC6#s3c@oRTg=9RU9#$lGBqh{ax_B$z~b?#EGE1f+c^|"
    b"m`D`z<!hW7p_JZbK=F(6VjH0o`cDVY;j33e@y_j;?qLNCS(zH{;0<8Wo&tHZ<r6X9b30KmM-j0FHogs~UNpB2xUH>A32WUXtwpEP"
    b"WyHJ1Lo~<A3F(iJmuShsx>p61@oW9^4SqS!8g_ih0SW^N(_D9iA6TSjxWW#@XQdm-%wW0pEej-O-zB)4%&Tc9o%9ZD2{#Y<S|KNi"
    b"p>&t_V-2^C{QPU2VGJYI$*|4lxLKvHqw{ox>*9-_rf9tcvedxrfH&w)T51H-k{cPBw6+(;%1T9F?!y{Y4_Q563q%gpU8p{6&cS$D"
    b"-L@95QLD3=9cZNtn(N3IbIj>IDo@?+3KYd;ano7aY>SFf-l$c~5Tubddb;0RV@VlmRNNZTlE2w{%hgTRGV2fRSU2wuJRJ&~b_0$B"
    b"Ox>iK_B$vLwZzvI1AzMHt(;c@4~Df?yo5D?vB#76=)IY}o~q)+9w#yE&2^@aN|T2*&RlKMicZYw)D>gqp!+uVCft27&Rk3&o2bWf"
    b"hXw^Ouf>}{G`rargRPKepz5+WQv#pJmO`XlvBc*bFPisvv;{&qlaM33*HVZw>~NT`?Vxf5`Xlz4)XUX6`2_PdW?Fp{ud=tv89sF+"
    b"if}XFmrlT8*cebcT9!dhZlFw@lEsW-%H%FIF=Y16Xd}+fU<`xiSFMqkU!zaDNvXZiTQ@_eciA`B%S0a}o=&IZa`=L!vVV+!7SiEE"
    b"LPV7`HQ-`x{XT2!$4ocy@m$VNgPgMi1OE40)$(X+S^gX4?u6cEMglA_p)P7w;18bC_KJkU*S~&VCLHI{Q|q12qid8M5ATw9n|0s<"
    b"uRjVvl(vWO%Ax@ZRyl|eT)QN(LXm-~hCn+yR0E*}12u^qvyeB?a=X3i%iKxeZ}A*pcvzuE9<(d^E=<6(bmp~+IwOpBX)Ms!DHasy"
    b")-xWL;y{mk05-WxnO;`eDA$9t9*I(AfD)O=!2o!9#m};*<c&8rVJlO)WoRU^l(yBoNZ%gl#*<w-GWVP)LGGci+K1(7Zz+!h#7t;X"
    b"XfR1or=*k;1x|lvJM{%g3O|_E<D7QGyggS}D=-@cE<^#xI7hh6)W<7cY>$i@^4&fyE7k#P$A%_cEm-?&_jhFtHZvu}3hhjM6EHa4"
    b"(Jvc*Yn4Ls!srzyv#(d#+F}Xl57tfJ5A!A&$jqWuE>63;B6jzSu`KA_#)85qi9L7`+XEL2F>@p_pl~<41R<Q7G$iVwR@&U9>?iUj"
    b"tFJbn^SW+^9V%G?(c%}-ORq%S+uRC!#w`k+=@}!reIR~o5jN3DI{*MOuQg0v9VRM|NH*L<n+N`wbCc<SWW#4eQj{puwqz|;Jwlb!"
    b"8Y*pdQ0dxfnuT~<AIBvWn)_^3Ge5`BMoR!#qjM`y8eK=gKnyZ<RL(`k(&C62Nvs#zOZ-JI2&X09th4ckm};+F-3zPrSawETvgY;W"
    b"cOF-=+WglY@t<f4Nr>8U%8(311|5gqSqlER_{&)f+!fN9va{`oxNal839x`h0N1Y(!_YVom>$<Ik`ZYrS1;rm50#xTuZ^Uh6S?i1"
    b"KaSXrwFejd7CS+up{V#7|LlDnHt;gB+}@zcB+6nsYG1uJ_ypoq9_K>NfaQIR^88UoG`Ci!Q7eA328xC=8IkN%WI7Ll>U)bE@U*Bt"
    b"QzHi(V~?-Fy<@X-)uwpzeiX$MWIgLUE~e^LG%uzModZfj@TrfaT_m=$O{EnWTbkq@JcuxfMEsGGfJ)OGEVjH`QH)^a{~SZmlffjP"
    b"#g&#h!#gb7Be$@PV@@35Zt&TFdDu_GlykS+9NyWf`4*sKSjbdG9)a8*GV8DJ)!{-q^w<YDisWGazAl^GKsrEuue}N+jc>X4MrL0G"
    b"Mw!=8UHJ`*G(@%I<lIkBe8hu%m;UTYM*j^o-s_Wft%%vwsS2W~Y@lawAino_o<OW9A2yfCI_lO`hglO%=O7qTsi@{uNPffnmf&>l"
    b"dBELbu?&V#0olwlMocCmq(&Oou2Rqrr?!^;#wqI=jlasac}N_nQ4(t5c;Dp<AfB_n@K5$8XHwm3bq$Zv%VG1hd;^<`1FBe6L+JHL"
    b"Kh#sacQevAPwLg-?Inbx4yQ`IKWI=IPO9aQzh62Rgqp4OJBBDxu=x9I;2r+fBYbP~hQNR#ohQm)DxyldZ6#4<x{%<Kp*z&3s{ips"
    b"XQ#lgKwd)Dk-&XM_|`DVE^nqFsn<En8i*soAg(p}`Uctl?rt=TO^j`MqJ$Bud#W!rAJh=$FvnTvkYl~Ty9bZNt0VEvwEnBVE=_{8"
    b"YT5@n-<@iC5z|VS=~YC!w1hb6%ei|QzSI^CE}j&oq;4HZKi7X^8H{rNaaF27aJMUMTH+8pE^J2M^j_iY?fWYXJ8Z#kx0-{4AKlwz"
    b";e0bS+%8Sd?clWSX+MoTcQz0|DaFE&&~Qv-0L0{q&h@WJp%H8s+aFLO#FFo+<Z@Bcs;Gy@4-4a%{)EN~QCUW|(fEc@&UESq;wi+Z"
    b"yTc|uM||(SrRL#+`~0iJRwyl2L%;y+6jB1D2wnFe$#knGlBd{Q+JnAhAt3aP9bz3vPrrHN^;L{cPd!pvnmv$^Ho1gFSqp7*4SsW("
    b"rA?ECu3E+C8FwV2cgXsesjPQ(o(m&6f?xJD7h^Pi`OHKIF8|>&qOR(Z0GdYnVPEXfjqi*(tPsSJr@mT<JfV$ulBDI)OSoQc5NWyi"
    b"xo*;n2yCr$1|cA=$OBlrx-?1Nv1;qW?A`@YJaPZ@TDizQTwAeig2^>$RHNX#aEY|WN6iflMLey-;IA7|+<L0hEJhnKrYG1|5z`UA"
    b"ePJu^9V0Q#OSnV%1v92ng#D>s8B@^-O#|G5%f?V1+g)Xgwanh@=aQ))Itl_sP1LIo1dE|k8!RT%DcTNvPVI+i%TcgQ0|bX)d-K(T"
    b"WX|M~^X~4@A!W(fU?6BOh}AsWkaEg_ie0K;j4K-QhCqV=LN;Ct=}H$my`@Iotb?&zIlj9O78|!W--5IjjEe^~+``EfatS}q`RGiV"
    b"(0c7K&{n{M&6qsDD$Zs&!$qPJn^|A@t1qP|@U^@By&j|ic2-uft{LXq{S1cv1wtc_9nB^{@h~ep*~q>kRphjtxl8naEZ~f`Yev*g"
    b"520c&C8;fq=F<+C^+wakQyY*{K;gKH)dd?3R!;a78McI(M8;}>LWf3cCE-X506fSOIE~wMhB@9o>LZ!x{r0|H?k5>rOY*YUpcu=f"
    b"BR8u{RrxrfUQp84M&cv4hBK3I|9H2$bN|-n&QktA(;!G1r4;6$D0dWf1u-cYkfyjeefz7ias<cu_8-*o0|$7=ZXs8(3OtxGV2e|J"
    b"UNJLA?9fO00)dvZC6QK0>n_qI<pI3eN7c@A?4fh$i7vYjYFpOT<F~HpWZBG<L=Ah1D}%WIv8z4qnUBFQ{jC2}V=mRk79)RV(dvZi"
    b"bk@m*Iad=p*ZS;#Hue;fU!!F?M1mUa_SO$Wakuh>9!L768tB3v-JtC%TjBo`)AcoVPl%1=?&Rv2o1ETk__Sp#OSh+bJbqW!EJ4Si"
    b"JER`Vg$Nf)QWfmgoGD1j?FD`lZ5i9!yWwVD7B|GdSN=Z)XgvL8Yo`toENUqkYETSDw8eJq?$7d%8)eN51Y#s3+aEs~-^M@uTb0)h"
    b"n;?A+^9}d_eLXWkUb_-nas9g-GwOyX)llj_lMcV<(tAQ!K}=86gSz3pCE{buVg5)FI$<Memu2`BQ?WMU)dD{e$Fjwn(}x;1KF(4n"
    b"ZN2(6d*@@TBp!V`<M;bE)lCFL6Z}J_(K!aeJoCWbXZsE%BMFIU-%3}IFRtSOy5nfbxQ{4px+m~|;)v8&TqTBWo^Tn+ue8kpVIdlL"
    b"j7FoO>MapX8KlaRLH8JgEof4G=6|l-A+Yo9`LAQPIplZk5mAjzeRUZK{jLMqjAE>6t>Hnxg}@%$YgaUd)P^wnZkAKLw`WxfD#E0n"
    b"e;E8N$MHpL(d~?l(AJaIbs&}Q_(&h&RU*K0pMYT)z+VT8UEaRjvB%cMZzZ{O-z35Fee_BuGl1xPV{LEznfup$i5U$?uy3gxsyhls"
    b"ny3s%1sLCC7*41KA+&apgdiNx4%6})#7rp;-_<3?Dx=2t4r81#Xex@H_j9Z*z46AF#pny#($n?4Sx~~XDk?e7%x7FKtt8}Zc{i2W"
    b"+6Ce9B*e-KN)=si&?50i8rBvBt|R0E(TO`MO!0i+Ia7Iu>UEMqr&wl24*D@9-b?-F!&1p;YaMya=k<MVY;(7vO<|}3+nL00L1i7i"
    b"VlG(^mQ&VYK=egM+S7si;w~Qjp}uyv{ywSqq=DZuMfD{n?&49Ow;9tu#%U+O{8OKIHjOsuJwYw(w9W$@mD^VxQ5ThG<iHB+XU(_~"
    b"4}e%}9+sbb&YnQcf!Tlc5fAE^*RB0Q1K|&ENeJT^!Qo&A>>$KtW^D#kjGH5ajn}q@_&{2QyUiiAW)99t&iM7TtflJ&>vtop$;VZp"
    b"7N?QE6FHdusqbsquL_VW(0Isz+7d5dl`FKVj=`w+3qIL_&^4B^yM=6>F6`a&tt^Kd@!A8OODVh(l*pE&*!-N&SMRzxbO^IVpneBw"
    b"H$5nN_a0mrX3L!$=4w>?*g>Qpp4SpQu}!c{kJ2EMZlZ_B+B0sm<l^!k&|Yz!Ya>(m82r2fhBKUt&$A33WUx@0i)$Ja>!rZ;6n7NX"
    b"-zDq)M6lGxKARU*ONb-h_?>pDIbBz6uHTN~mH^-ns}v1v<NRXsM=CGdLEEa5u{x@P=Y@#lQapE_XL~0n8Kj^+u+?}aYUvH@U}jO>"
    b"Ms-FT@f!swVf!U~seJlk3x-W60wqqc&cv;$2~hmM{7QF@qd~l=lC+d&@sH*TuUEhR)1S0&+vAxSY%JfQSZG^rKy5r7KJ9^KP0AKA"
    b"p8RFrx(RJ$=?D<pWc-tM<D=VGop1s=)2VKXC&c+NvOqOiABJ{V0-!1LJ;>q-OR!OOki{`A>;NbvR6j=JBH+Q1r46;Bj;ZrXSY~ZQ"
    b"(`~Yc+U|Aj=Ss)*1PQ3E8x&Q(EgK%t(7r9id9A9R8BZ$0d5{K^A9Bpo-`VrIteGqvnemSCKF9~jdz*ws@_cVJ;9I9(p;?ivekw>C"
    b"XH5j^9L$D7&5Zd4`i<xYi*fz2O<6TCGE<*`kkia=6xz=2<d59x&?S4Z`<F%ZObDsvOKX-wm}3NB^m;jOdgC)CXO_Cyn4R2JZULP_"
    b"dy+Orby%@;Ah9rw`}f$Q7u!F!xk%%Y8>0?d|0>>oyYX7?)G5B`FSe)&W#S+PORwEP5X(E%iWhZf)wxrjzyd@P#^T6gdCa=2lCTWX"
    b"`)sUECFnfUoOyymVr&S)pt?R~;es^#MlY0XF5>$Sn7@xZ$l5}Tn2D2_`5Xm>d5buTnkn)=`*ao9OHR`CR8*qKG0DASnpT1}v?B~~"
    b"4g!IJJbDq~W0Z|ZlhZCxP%HZ&e4iBQ<z2SN@;z-DeaCO{WMKj$7*p3}rT2bZ?f+XpV>AU3C`E3#Kw*!0$yGGHY{Y-v1Zm@`$C&pE"
    b"p$Y#S#tbkyXAF$r=Lwr?-LN=aUSm=dY-LfO%N*sCNn0;i&nKa5XS<tvpL;A}Y>nxm&=vC&v-8s<CB<5aKF!M3EHorqgT#s2a8n65"
    b"@*lQt#V!^uy3iVAd)0!(wr!IIup0%OuMjoOoE`hDfF}%GA5Y+%RapEn1{8(J6_cmJvnVh?+4qb<y{BylZ@<lI_uw4oT6|p3pcpB%"
    b"Xd`5h^PG>#86>iI+ZFY;HDm^21lTWSz%{SI_cO>&M)u}EGJOz0UE~ss+a$T>VS+NqCQvY+z8{>^z#$Rj<XmT6eLp+ne3@E5gfLwU"
    b"VG*Z1qp$U}A(XqH+-mKlm=OGo@pGv&VewEdW9M%R<MbD3BIZhyCKpclaL(vEawMeG?E}A4z!V))Bsbh>7P8GUgrc0Xqt$x4YSsvV"
    b"gNkM$h$AC!phtGkyLZI$Z<PI0*}a9hGHexatPwGb0E_xeykj{;|C=lw*loY~PrPy4StqStH*B>#EnJtb{i`A%D=98|b0)|<NS+Is"
    b"q9i!gpsq<-S$&b?(@&@{hQ_P}ct!^GjFgOzEi|F`OT9FhzsW;82r!B63zyKS4}Gwj;I6frS_0QI`=wfOLK&=6G#FoO<6f^uQN#rx"
    b"yH7#iKE0v&4^?c3Ki#f$&Wir0F-))YE(%+u>|(@hf{HifG_UfKqNj|Q`-)r!IqL!8#3!BT(4?ItDmy9{JoXq#P;@^ORipa53vR%*"
    b"5=3a3Ifzfgep$w|4m$eqYedy=c@%SGIyE&ck`rJs2%!skwmu|swJmPMBL;Hy&~;Yrg29K0G>0UUG4nNR`-wk*rX8B--O>OoZsqb~"
    b"j%zNZF>gH}aR6W+{!To<HTwW|s3Tnq7$Eu)qQ@uTwJZA&dwBqQ_Wwbu{zif^p|l(95^VE4@YoCH?MtvVVk)%Gq35>GNHIJ{IcC!9"
    b"4c>>Pgwxqr1~@b!nuKO&5Gthbl)Bn-n4ihvMsV4eE%!X&*WelGZ_}mHO<lYX7N?hc?4Mbv;OFTeOea4!*SV}h*rpWIxM$LF)yX_T"
    b"n*_plh6H`-|13L`b@J;A0Jdn31GSr;Lo01Q2nI!p#c{;!nD|sU=j3hM8CAVF=RoyT5citQ1(GmnH(1&qLPOej{4n&V{siSFIfPB{"
    b"(o9UUcWY3G2@d>jfo7y|S198^>4tSxWme@qPtgF*fZ5{v9-pD{+s$JiUI6W;I}HQi1U9}OnAw`B-X(34dnZ8oK?OIh$LLUzz0}U3"
    b"@2p0mO>t>XGmOpB*cPTC;c&oI%`&qX7tPee;I`XF$+i$l$(sgRuX~Jq6esPw%6drMNj#qtTuDV=RR*c|qbl=fe_+-foH$^_<}0<k"
    b"4u-`k<Gj9r-2u`KTF)9LQz+|yn}_+Sp*lB6r|-H6Q5m6lsIUR3TEJ0$SzLxqT#4NNZ4DWyv)R?61YFt|Ku<fBou@n4u@OEg$lQ$5"
    b"sadDB?4(&6+I$DqMDDr38^doNRSsNq5YB90Lho7l!=rjaoJ|&W<(bv|<yyH2yESWdAQo-UHS6VS`4fu~f6<y^kOr2apknco;EUvf"
    b"_(E|5cx<F<$Fu1uR&c>KjQt!82@v%;;6*{32nds`l_ddhs7qD?jtQ3l?syJ-n^azjV&&wO=V<L4NN3*x86%xCv6|iOh0fqd6+jPr"
    b"29blD01KM9ZL9o7h$-R|bqR{pYljHKffIFN&rh?@+5i1x#I#RTRMxJJ=Ah}l7#0D1j-D&3PgyHeYz!-$>c$XZ=SyT$wa-~DKi<7M"
    b"=2+AjOhLaM4Dwp1r;T(_>^67GN66b*g8`ncbQelHnps!&rtY%O3RYj9=Ts;TrZ(q)iW$PRlzZFZoxdfL3DRuHlJz}HSkMd9j;gx&"
    b"y)UmEGObW3Sv*4`4X**NO%Nf_&-#L63XoOG>VGE4blhO@DX*+zi0g<j_vl!6{BKiWXq@^mSsb7kHpNx`t|5Nn^Jp;*zM#xJe@ScR"
    b"DDs&qsS##iM0!IaTIub+IGIMaj<%nAttoXNxUK@WMZsbtUhKy+DABvNetd7g<_U;&i-EPz`x$xEru=77-FsH}_g9vcD0&ltH-2Ey"
    b"(hxNfsV{xJq?6dOG}0RnkLl|8-woh-)I~Q_9of0y5VYsN&x%0qQrQTogo`Uy-`siTb5bopi&&vwn~+4>Vs!2e%ArQ#Fi3dMCQo%_"
    b"_SLYvLpDhU+F{Tiu1|hJQ$hxMmk55T2<TP0i9->!QI!HU*&VcZkmh2AU}cV?G(O*&9>IAJiy2n5)>ID8$;%HBCL}u@ml^p)orvvx"
    b"g^x4I*jUG$(T%gh$<#$;_)vlzHF_t9KPROex_yT$pH}}>M01O6W9{?}SCaeLQ((z_QNmFz8i{Z}<FOFthl}`Wo}ol^da!OZz-i-5"
    b"bVL1hz3iV<>^C|+hY`B641W&G${&7!WKR^_kIk2Wnagud1_zMo@8R3!BQL}h@5w}w<<Hp!D(s+#jvt76N7NggMEY-FdnA&40j`sW"
    b"p8}z*g)gh~;$oGMD<YPqDV;7s!LT%-tRTe7#E3GH0|K$Wb{}3U$al}Db>vPA$V8JoIye$Kqlvx$9D_SRWnZ<pyWMQ!UCNstW%;N^"
    b"nf|meZ{~rZe>Gy0R0ln`hZ^dUhK`puA1XUnwN1Z@eP{%uiW0@+#uYv_p`+u3TbcY`nPy64!<<Of@Ko*PeU-9;;5B#vxq}+t1RhNY"
    b"z^Hf_oqNp<#wn~|<JDjliVU34&nN1AV%YV!I8)52o+ngoO32|!89qL{)IX2numo)jG)*zsDK2A<%E$V01N(50^LT^8ScbzP;dZaz"
    b"*yiq?p>U$KF*VM@zys=Eg^rTGaG@aBZR@~0MA*7GmkcFEJ^c8dB(+(|Qpw7u5;jJPaF~f0--8W<I2~qzkB%+y{lb!SV_#F{uDbQ#"
    b"TU?~mIXf7u$wu_@TP?XdRybxX-9GrUUIc%AgZ-lkcUG<K&*NL0b<8}^;NB`%HACuoO}CE-+kd=^^c!Iw@jPEvuMrXZ8lbKteez|9"
    b"yZ22LP@1-j6^p7t(fd1xUrn%mApC&x(*6r3GiXZGc%$om1H;>uZvW3dk^4pqZw1qv*OfS_T3OLB7zFp~@#x0?oGsO&JRO1LEjr1!"
    b"_g<=~rz4hO86VdIz}fm&I!m@^@)T0=_{)!NN<soHl8bE^A0*}voiLdsniV0~%JsLrYIAFJmyhMeng4h3S6pRtv$pq-0-Gt|umWTy"
    b"oo;20H1<8c9^hxT>}F|x(4P_7XmGkQB&7)BJ%x|TzxCN0iu=DTl!jvI>5R5MPSe(t88tSmE1MT~q2{uN2ZZ7O1CG4oCMufm)lB)N"
    b"G6G{(|NI`@(heMHl!JtM%qp0{UnpS50#g4xY30&A!Eja=eADExtmt_fr1XGV@2;E%t1(Ej!d{SYp_O0{If+!b9;>h~gK@`nGxLjq"
    b"Lj7$zv^7^HDbtsGPWf|~p+yeQ)Fg};8QSY|%LZlD;9s_kN)E>*&(N|H#r`RM?^fMgWr^=NH;|h)5cJ~4vzdM|x_ATes`5%&Bs8DG"
    b"b@y2)H7v6=ueA-;%oukmx<R?}C>L6T*M9f?@qA}37@w0)ufgH*#^8OJ7NU3rVKgT7bG>H4`H@$CE)OP0n$r=ISNB9&n0DKeaiBTz"
    b"8>8UdiymI_Yu=BJ)YUV;hXLNG-6-h$1v;hOO=N|Ixf=uvLJrzNcapEWnjvIg@=B=eB&Y&$;I-Lk8JY*FA1JCIh*0&6;jz75Y@T5n"
    b"PGY@iNd1!D&Q%J*fASNp2JHx<-Vp~q+oU^*SP&z{dr7ruGS$$j9xvMCrYd8fdpU(AkMjYEG~sPl%8jzI)a+J5k3q8vX^jjG9qN4M"
    b"BT+1omJt<&$J)BnlKK5{>4l~AzZ)S2%tqOA4_&d%AMhhiwavY1s@bV$hzwkaN8WF(k!fzhwsIr5O}13Wmq8DSxzITxo$)2oNU0X+"
    b"g_eDip;v8b4?5b}@ppl%wM=tg%hq%A<j<HzpN?t%pj#GmZB%0fa_7&)dAt<CMkr~gXl@^f=8&F8`Sp^@&aQj87!u&^KCMG*ZMo&E"
    b"gp32&kAtG><9)fDD;R(J*HGvzIgJIlj~d-I!<w+d`P~xBG|sCh9mP)^@34`#Bc!ZJ1Rsik2x)Lz%CKZtU;v?aq|j;u4SEDU(Pu+K"
    b"j_wSt|J>)NL@V(s+w}qv(3Z`_U4vQ#LAEJU$!)$jMeBYyNw7Vzd$Vw|Yi_ad7+%CUR1GJ#-WMtj<9~Gt6$}Q(I(4EgTPA&(*%)0~"
    b"aCnawQ}g8fZwo`iDgNQ1cWu&V<v|C#;G-EI7ArphE8vwPy1`cTD^BQIVE0et^Le3M{;f4M!D&YOiQMkOseCHalOPqSL(VgpLw6Zx"
    b"w!e|(^XQ$V1UO^sXEu27CN*j#OW3`%G$Uz$_bZ&Bgy?YTv>LhQlQu_qAF*J>nC8`p6XySrY%aRcnpgKO$pbD<s=FFH%A{4Lz|C{b"
    b";tIw1(kTv4HbgJ%Bs-|DyB#lcqY_BN=RNXRB+f{c176MEA;+>=BM)D!I^f7B<ZYa_k#@=ZRd97y)8WFssw(c819H;V%MRnAu`xMw"
    b"2*pL2?)!}H$jt?=EJvAPSZ)$KEw2pCg&p*qx5j;w&$ADmo#9R<4sh8+d9+BlsNo0YhZhpZsg~&aU-V}3O(6e|td2)~!`ZyMauAH+"
    b"eAJ{?U^tj(RuRmEtV@cNFy1R>zY|*NL`Tqsm)+m<iQi6zPPKNjL>|+-*M<tChBESctXH`&mpM)rngkkVo7!++^ZlBygufjV5V&j="
    b"g)!JNK;(*;lkIdsUy!-Bv_cy@5!*sX3oExOWJQc+G+2^6v#MIO$;hMy-br(W%{~A==wbOTPLOsEJZw_5v`!2kWgr#Zp1)QF-wPO)"
    b";-z+ayU`*-V7z6GVOW(o@?v_?C+Upb<0pn);DwJJtbbb?6g0i|;ea|Rzmt)v1CN=)Fe%ShWFM`2OUFxy7MAqtll0AU9nXJAU?}D!"
    b"l=EnW+v44M!?N1adiA|y+7sfrZ5D)4*U8El7d2}l7??}NeaNuACR7n0beW2WW}x(B^ZkjT8#EuCTs0311HL@fBzMZ#$SczCGFa>h"
    b"PB`dlMNEf@$EGcg`J@dtBhL$x(_cSwU<H6QZ4ROIu3AXOKuDlO78uCyw!#H8<3>hb$2mCLy#n^9ykGZ5Bk>voS)S8`y~xyl!oJdM"
    b"da_&(2rMG%+4QlsB)$&mr3t^mI39S1XAXi7d*<yDkpwqWqQF1lrxVs@9LbuM-aEa?@J4C+O`zNauS+JX>Hvc_e}{n^pJ&hh{nc7H"
    b"5<%2m2*_l;KAe9ZAOOHR>#4fS`Ka7Q-ukWsHGeSGTR%ZfTSTwYrT6iTLbSM*{9!ZN5qu=d+}+MPNxmm#{S>p_Qzv%SN#sWO;S*Q{"
    b"{K+-BeLlXoBXnc~0rDBijE|QmfC;O`T2+zGAb{!vH5IRu)r+M@6iLOd)JSxd{+CNzhF~O>2;k}``39QDY1Til!D!x-^_1ll7yKk+"
    b"jeX)j;d=LRaAnyhXus00ARJTEbIdh`8b+bTpd}4VOUSKUwdlst5!d{>Xhb%_%2SOWZ^^uH!6&+H95#PVljVW|TlWDN0T(8(d7kYm"
    b">=t@lJ5ai;3WQCaaGE~qo`<2~dS)0!8`LI)dP`=q2?o@w9PCU(ij*mV$%KJqL4qlf@NUV14~jw%NhUQpg+_Oh`GFHdgo9pBwP^&&"
    b"oz%+2%m&%%%B))6?o<#HO%IhgF~(8GVQ8XM;JY`nGyvsvj{h@xxyd!H2%(}C#FZ$L%FwovlE4E7XHB&{#ZJ)YbN0QTStjn=%z*L-"
    b"bFW}Qg<e1u1u(g~6Bl?$pxMYYU;BrVGKFMFOu%N(<_84^aM)~rcE44}R6SzI%sB#L*cfLcW9LT4E?Wcx0i><H`UhFchku6+A_<BB"
    b"*&K>Ejv`5w+c4^vYcHT50115ZysE5IlmcE9s;ZmlGSE!xD<J*v-%R*v%b42Z+LQb}ax;59U<}Ig{<xA^4aEHMwcKr~ckXG)>ioKG"
    b"Rn55cra2^)p4LO*X)0c9Jw`Q%(KHHGzqr0N5f<HvKa8c^J1<(8XD94{?zvvx87+2Y&lAvtLU0j}b)<;u<+6Efmyu7|4@aG0%WflA"
    b"jHbJq@VJOl@7X%OaxYmKt$fcqD383;XB%=HLvR&cGg6L_*2M)(1q`L?N!<l6?Dj>AmNzFW4*;h*VZwbL72A8RT<}Vg4Do{|1bC#+"
    b"1pY0YP23E|XN37^417n1v$R?zD2WrcpOJ#O4XZ;4`AA|`vr*{M4R$+uC$ui`$&(a9#hd!1bX7zdTEh=o9eJ-z^Q*v$wwZ`A<w|}X"
    b"=VR`!Nj>ljS`ts`jwU(b<aI9v!)RE|x6Vjr1EeSyG>m4S*z5Y3DAke})g4)8Z?}gaVD!s?x!+#tqTvg+1kJ$IY}Tz24C;IGNV}KA"
    b"lxerD#nYZy`oeYCb0ubteS#G-qT((K9&g`H9>>VA9CqgoLNg`JNXJx3^2}~1Hq;d?w-V`xj13_oT7IFiWR2)u=2_o5>3p3OqNdl6"
    b"(Lxb<at!8-qq7EQXbDyVKxiO%`(y+ZYR%1Dn#+WggvW&Sx`I61*1r7+cxOvX-rukPl4WPwbdIL{yXz9MiD9VihG2RqVH_1p5bwyx"
    b"4rZ&QlyA|<zqc|AR}E-o7g+7s**wTj0bj7gK(^&wg|fAn64yWvb&WK}zp|yts8{Iip$!X3mQxQKro#n5^dR-rQiL+>|BbcZd9f~a"
    b"4=#USaRMT@c}5?j_O?1##R#v2l<jV0ES>s;vByCKQqX|fP0qNI&v&^xn++Ew!M-FeffKvl_j*XGJW#~!G^SDGeQ>vLN4KVXEUo-_"
    b"`K=k9H+Se-LB|@kI?-@ormY*J-s5X~ZYWD?G)QSB{mZAY$%t?0Zfg?K#Emb}S=!zLCf_u8E<3nrViKQ2qJ)36Y#!tbxyn5ioUlAz"
    b"*iFD|&K^(n!;bjt2O&o*ZR|~c@CfM7Js0w?<J{o{-SOl~k6+)J+VGWk-t|$kZr&zzAY7AqK}<LW>@A~r4n1NPs9Uri62NJ79fEPd"
    b"4PCm1N;&`I+x|ZpkdcJR+e!p}!tbEfO_xgfk)e?PHdx%%5qDp#y^#<?IZ7ow(LQB3ELtD6FA{&T@uSCs5V$=`hQ}RJ?+;gYMh5Ak"
    b"nsCRD<`fyZBFaG2I85t1?Q1&47y)8Qx0UCGm{M!SHJmIa%+_&$&F*xN@9QVm16XQT7tD-@Di<&~9U_i*mVIqNx3b6kNwcqN?AvBL"
    b"vf=>JG~O|GwZr54HKFtoMv*NN3GkrC<oQO&F$O0@_e`oVh;|obt)II@_LBk1Cke&2sxECAXqR<T<@yVI=YbPeRbXYc2?o(`+K+m("
    b"qPMMcLTdx;3%B<XH$2zn2y551y-x)qS0_PpfZ@eu7Wi>3=6kR4P^$0L6?L4O1JVmi=KTQI=1B6>v!+SHnjkhXC}X+_cd-ErL0~np"
    b"e@vj;-_!&QxGgO!vIBl<QBCVq9Ke>v5QZtEo)=`#$`<bE=+TvfW$RWl@+uEemc;~QXgV+${@FP&d@5f&{zIb5CnGO%d#H_=Fbs%("
    b"76IK{p9dCJU$8B!d};!bl;_DD1ulrXer{|!JVJ+7g>^9FX;f>c8#)3lzd=wZeDV~fX0ZoAJ0|RDcL^()Jt=Cp$V$jNdR6c_quovl"
    b"V9gh_3lWGI+2*jlW~NT=|MxK-%?X!_0$eOrqOP5@y>1KsBdAoupzYp><Qo<hkUv3n(G=og7!i#xM-nA%{Y1`eKsz2ii5S-^sj<wc"
    b"N{ZP76bX>=^#tgv4`c4~PYodF(HQrI#KQHrnnX~VJwmp%gTRQuCA!q1fo>OhYrS_I`pLr$VD#0g-mcT8+{IWP4x0sTRBPQJDB?bH"
    b"*F8z)9po4$p<~6XEEY_LKzC4Y**;gDrk6nwk^HNG^V=Dyt+%~p>U(Dr5KtWk)r^`Z-`=l0r8581M%*1Kr~mqj`$yTH)&yFY)LI8n"
    b"QDO%IN|G~{rFMPIe@8|xBIQ~D%uo9bAXyib$c}TEsjF_RK33^z`UIXUNd)3as94^tQ%iu85d1BWUcR<Nf;5^Bq2C;VX1R9^8_>jD"
    b"Vrm7P!JJ5Hxfcmnfuz{7rDC5KU!ND@vrwVzuCjkOZ6+?eS{B0&=Z{m3G(p6f+Y5&%DSZ}db_@V5t1yGXX`F!%n2td4hnsNh%6_K}"
    b"9S9D*Tx7i`qfx4oXonKH6sutDQZk<rE3{lCf+NYCeIRUM^L2US;p^oNnH0UmVV!C8Qr8x;V6F8632Rh4Z3|PA+vYtu;nz-}9(Q6T"
    b"$|JG{`xPoHn>6!&)xIsy&D-c)L$(BvrGMl(^RSd(dTTg4Q{`vIAMXMSNZdXNge85k@uZx1wU0Vr=Sf}F_MELNwf1wC>(IA)Q)0k_"
    b"3F-q}?=ZQTgo+({eSAsc)aq3R+8nHT0Xcyj!jk$?72%$I3TR;e{fmUCfcF|c@JS_Imi~m+(&Uqi4GqUme1|4&@{Kp|K{*CLcNkTE"
    b"qE>y65#9hiS{`y@hk+`apBpR-w)idsXDs;h@4_R|&+E&gFD63-Jhq$l0Lm?dJZ^7Ba`K<w`q;YTJ(zgs2BuJ)23?C{!2lbEtTa$E"
    b"gMGkO@UU$d+AyqSbpx<iaI6atFKw4Ekg)Vvb{K-|^c9xpxqhooM!~UVrdS{QHT>`1?M8_sUk=CV)G@U|%ExpJ2Y=@?;%+%OLnuFR"
    b"HvFnbzvd<+u+y(g9z);Q<D`PjB58g-8OOTZRJqMJ0L*mNAH4FFjn==pA4ueD44Crey<!7REtZP02E8}^D7~~(bqLlY<jzb^w<1x5"
    b"TAWcrmEO~dc|MrTbzb(Ohd;@c=K_6xNP;a~5pPTXIn1P)n2Ey{aN!(Em)?zG4EM?3rUe$*kq5*m1lHjuX|XXxgg{m0V3`ZJ%mzQ{"
    b"WQ&c_UIF{Tc4;|ee0wXuK?^7f-#M2+clU|wOyh_1rYX?T!!CL!>bLY&xG;=>1P=dnDy^aY-0y&W49Jd&{z$&YoLIKKstnHPf)*Df"
    b"VHDaBNG3eK;Je(1m|a)N&ycGF;oTfVHA8_Rc>4vts%RBLFETPX)X35LbcTk?xvpUPYs_;w5lO^;i?`pr(HAvpzMab5%EWucm<iA@"
    b"ANxTIzPh}pi^OBn9JQmH`D(64E_o~vqld?9mfMJbj*`h#Z(?(8V6FffS(;=QJes@YOdi)>?RrOLgi5x*mQ1%w<hY3`Vb^oecOO`O"
    b"`h|Kn7`O;C6FNuU!QM_K6jMO|P1F2H%Og31rBd4TmcTbu$|^XZhz)g#j77?;mJpvL-dyA`b)N2>#S<<ziGp=w<Qk>{@pvz#L@#!P"
    b"k^?oy?@}jA^xD<Es2VvIWO71t>l<QCK@6QG(YE^6&V-4~gI0GzP+4=VofcWpl|9-!_lPx6PS|%|w_86*_7&^fkhB280AJc~JU2~8"
    b"zx3IVii=dA$d)HUpz!OHIpHNghzOv1$qR>JZ6yYaFychWpn}>BjO9>Ed&YELD|SHDFVz|)1N~9yQo!l0?nP-{vBgZE^j0-PWMzU9"
    b"670E+rI=xr)917@PRTiW@AR31q4~uU&cz7TtdvsTSs`0NC*tWiFvgC&1Bmj^i_ikRaW9ZLCW=7-ZCtIxtCH_@{#V|tEvJ|#yh9tD"
    b"hhP?n5Tl*F%bahK_9Y~kt7t0^^C%V~zRtKOiq%J0nO5nv+>}Du!pR@ZQ&EBK`<SYaVww7Ls*x%zVt%|vcI%H_W)`KXnXthS6b}qV"
    b"P~8$(*{Fl|Oho<g7YcO*XO3!Qx@D0N5%(eH|Fhzp_WJ-?sKTIgw2Tp=c9}Lz>ouLqZ6f@sa^+mou1AOm#7G~=Eux`i^tpIg?~9R<"
    b"kTy9R>M65nZ6c&MD*U=CjXZ|K6-v?-Cl>&2@9>+@J8S|2M#51~exuHw2J3()nVkRyJrIm3vV0s0lZ?8tMD*PhcA?hCi;NC<wB>2s"
    b"`a(d=Kq%B6TSEtZze0OIyF9-iInz^T$3PP+Egct^?^a66srm9LocL#MxWbZ4fVYv0>kD4;n}Oz30UvO;(Ms{?wT%<Us9Pwz7dJ1;"
    b"UW+w@*UG_S#ckcfZoXEBL0Z^i>)Q-t1T^0`kVW5AbDQlvy}WnAjb=^4Rj4NXbO6q%3*HYMvvRb>y{Zk`BciQ#Qw5hZjze9`RRygh"
    b"-~d6BCHydLJZ9QRRntS5Mc>w(i)uA(AQ)1iA-p8EQ!qc2@BcKpDV+0+m=mu0wLf`Ek~AiPEztY~=OkU#Lekj)))SA~jXpw6?SP`A"
    b"3V&XP24+SR--GINhx6(R39B<HVcC(#=b+@P%T|J^O<2saxX77wNKyD1L+%WIYgXVk;)V;@UZR8;V=x2@$wtzr4R?S`cIhVlpmcpN"
    b"Ssv*5Hixsi*M|lap#=CYUfuCfBI%8edU-}EDHb4R<(VJDIO|`{X=MuFtEldla3N>FzrMY=>Vd>>bLG*%pe%+_WN_w7G_JjRzmP4s"
    b"e{zJ41)Crb#eesmbjw-{<j}Ac$-ST4`++o$jU$hXBMzY$?1&#}yD!q_x8IYWh5MIiYxi7%6M<$zckULoY?<G>W}y+y_k+PF5-L?*"
    b"NNh5oSrW7IIbE-_4YoehkZ$idIHZep`JkqlW+AcH))&OPbe>i|ou4@}oJG+EN=DDvaL_1+6XYR`^9v!l0RPbH-(Cf#Iq8*FKt32%"
    b"_1g+{{Q9N)(_TEGU2mz?TCCObyAFo=U1o71-zWUa-Uv!c{nFvr7tvctlxjhHPFX^(vE_9cBr<_)S@&QZ-3*f$uM9c9af;A+;`#Ij"
    b"Dw97tGd(MvCTThgjDg)Q-C%kn-71D^u9{~w#_~qNDZ=~tGg7{vQ&Z7lUyM@COJ)?|Ha)l$1|mV2ml2<8ZaLI7k`L!_sKYbyw@1W#"
    b"=I9f)$gP9(*0W^;?#9)Pa8xB<LYTZt9{wZ3<BF46s+N=c+u_Ck2C(0fXDlagojXFx+A>wG1P=VgYgofmi@=<jg~;nsp%aNg`gzZ4"
    b"<AbU8_dlVp`#Pj8UdtHg_Gf7#|1#09D#}}gBXli<?-cfj)1IP!GdhFKeG>VjKgB|lJMKWNG3<Jn0}>N<!e!An0v*zyC{OJhU<qSp"
    b"pYY<FEjH9nu|0~JRI40*|5AOm6PptrM`z}xvEn}U-?ex$(0S6BhDU6ooxIV731j9*w99wgDP$DHoZQ3!t3e_JmZvFkKldPEGybR8"
    b"c)=aYkFIyS-?tkr*m-G9<MHxs0P+HUrJdeJuYcj;O3I7lv|sO-ePRs0j2+)up)=A);8@xVWxRwIoq7fBPqIQHcVRkAVpyp!#IY)v"
    b"{S2Q6PcjAM%L^SM^1D6)Nz{3%Bf+a-&GDdQC%qTupD|1!Av5Z22zGIg1;$#iSnv6}{#-9!)g!HCePoW^zW&aPY>SS04c?)hI}Xz|"
    b"aO7PXyCy%joN@J&rJid)7PI6w5!458=d7WhaBGdt!|{k;pm0nNum>GRipv*R+iZ<9G|Kso5@Cse+kdfh8wI9AUQ{QuOi(JO<E7SI"
    b"Y1h{%jdFe^R3}(1oe`dwu0+m>N?PrKDs6)|srY|Mknh>>F=kCGK^qShVkG0?PP{?L7l&PH(Ar$MJvct#9e!;DhaUXy*OU+qTL80x"
    b"Mu4O(GB=97ZD7flJ^z1@hseqGvz%eawZF`i#BTmc#$K3JUHrz#;sQ4J8&>^O>{vBT6WRwZ3{(CRY%4@g&<{l(1SYm_9Nlr52wU=x"
    b"Pst$yYOScaQ+BboMp?#NP0xPMS;rdSM4<lKpzYIuhNfC@4|!=!g0V}RuvpVog2gnFQkDLCPaJdu^Ed<$@s#LpW?v!a-v?WX`!u_Y"
    b"u`$AVJgONV{%>Mo`<G%7%+g}lp`y<b`5_7wiXw^StW-HN?*0=W7+Lnf;O)0Jcn(mk0(Dlt`n9nncku*;+&RO)=vDnuQ#Q@Op@DI4"
    b"Yi-Hq4toYIih3MnWbRLQ5_nTS5TLa*CRdIbbEFiSp59hqe<|C5ji_a~sAIp&&<a*7ketHICC=!zF$usz)+VM3uL<Wji9g0j(Bw8K"
    b"6+2I4hoM6w6|4jXk=35X`NbUIg7?ZyS{kee`WqS-fk)5jXsQACp4S6^(u3p@P#ucuY;Qz15vUC4vb$$F>U=TB`mPA5hbWK$f}09q"
    b"&^@1B>D}4#68wx(UAO()yvwrpwZ<0t*=~RF$+Pgn9}uP97bnX$n_!nvwt+&1hxy;Xa9zF;aL3g~_$<``KX<xz9ulG=;y8QYECc#|"
    b"&sf<z33p-8_aAuZLd}c>*RR_)R8S4TY?{L~nZZ?*NHySvD&o+?B%UFc4}y3XVw5dc{zX?cXD&_gbt=bH_=ndWjFe`u5mLT51B8HW"
    b"cgrzub!L5_|4%@5+0BVNAS!kAgEXmSdT9cG)t(HsO>;DK2YD`I(Io=1h$PEBH~66=Ii$FTCId|E?M^eIX#b!xep2Ey?x(x`N&e!u"
    b"=QsS(W`7zl{^(UenFB0!Uq02%w_S2QCQqs*8(5mmBDr>NIGJ(6WtV_af6{t7VFvGx*@+Qr>1K}hsV5rwkT77G56O1F*>Q2OpbUpM"
    b"W(MVrC}QvWzg{zha4U{%X4^?l&h2IjQlux#;V81~#xBEYA)6juE-@M7^i?0;%`weERUbpPxx!Nq5&Q-hza+X%1PY*;`e}BNJesr;"
    b"?TsnqqSSHYl{F?=oR~z`nzvP2!8FphH`KS+`WGB?&L)P<Gw`}P;I~!r8gW&@55YW%PBKaq-uitD_DN>wCS7t2_>)VqSQd$eqv<sF"
    b"6;DGUDhf($@_O80GvBv$K2nbA^<;oM>PM%pcW#OS*CbLJun~6y!OAM+4tTAFD;GJcs+RfI5u2Y5*Pbk#aSe_~kOS_Dpb37u;LU&~"
    b"G($Q0fqF}HSy*jU4YS6J^{hb`{Xw^~1@r%K#&)N!FR-Z<oJQyk481rzxIeoQ@Jcom6O{AOPt;PgX||E_Z24_*`48N;2^cj8O=R;?"
    b"8<8`!V*>S0#K+S<hRmZ8lI^~AYZFKZ3U4450HXme!@uSX$<@3UpD~3gHuET2qp$hleJ$J^j61LNE_x3J5>bwx)4$f}`GoPFCOSF?"
    b"BP{g_Ds;lAlNHO(57&DD^Wy*$M9U8&J)kUYUHXIFl12}SdGpBW5&94V+&^?Tm6L3*mGyC|Vtdfw;Nj)%2G6T1tDm$Hn>Pb!@w`z)"
    b"!Ii<X-O1VGKqn`j>1@=J`SB6goNTWqzk2tlak(htYux*C0P<<`Q-jvfNcrP(!;x`mgiWovjj}vck!!}OP9{FCC2UPt@xerJxU@^s"
    b"KSh7(3=C2tr~7ySspZsjR`6#6eodnqrton;H^=27OWNO7(N(LgH@(@c$T>P(!Ty6oGC{03iG#WeK*PV?1-Bd_R9|mQfO3LGZUH@="
    b"-;&(OwLp5Y#Vv458`47z*u&C-F7cxEPWG`hcLR>~*o>A3N3-4w!LTM|{L9YTf-3-RC+N_xRrX-UsyF_RI~*96^n6maNbrMGhGFf>"
    b"!Nu}F0lRYK%Z2V(MJLG1Fi{IB^+Ass-zGN7sLKbmomM(w1OqU^gO~QB*t^RGpk;ij&SL&>Y)Y|wEZ@(XH-Wum^L;aBaVc`}pxUz0"
    b"jyyO~@;5{`v`;-arbDfzS0ti3RKQN5^U!P<VQ8?bQFn{!6%n2NmSWU-DSS@LO*yI<&HDN4mEWi(0B7>8_S#zQC!^6{@l6;oasLeK"
    b"O{HC%Yc$v7aTFZklmiPjRe}reYlH*0`!WU;)lJ}dg^jlqyCP&~jYOah%;MgEhLw2jn!p@kAVQ6#a8D6AZiN~gJozh!g`Fh99G&p8"
    b"^dLBq+yGK#Alx%k=WH;rKOdmNp}p4eW2xU#X7+k%4n)Tu2aL57IUAs*>Wmw_e+ybgtfbJAcDdjIV*K!(12v=icCl-+nutR13dOfF"
    b"`riGo5NrwJ{}eTHEKkuD#}TyXZJ>6B+9c0*es;S6)OSkIFrCJsgmb|j_#!?&WS2Rgs?>HrFP@ONJWi&wb?SrxYER?psGH|r(<a!0"
    b"<dE3xBVUDRiXz;Xx+jal@ol2l<7;j{tW|uv2tzcPMOY)b3K(x(oPy#fl^9nrs{|5%t1%wvTIgx4qck#dYe#dq!n*3gnZ}tvprQ^-"
    b"LZyJoaq<XWvth29wG+O$qAc>66{k*NOT{n{Y^A+*tnQwa6^VNDqvtii+^zDJYAI3{y)gfQ^8>rB1TB%!0GK%Fmoo-R!%T9r^2d7T"
    b"a_C!2vyyeOgELRpb|OZRN`)NZ5piDHe#g{{EPgtSNT?__m&_v-vbGQ=#9S~8PQ0m6IPQR(ixCq!4sZ1~Pe#$U`>s0X)`D}s-{Rv8"
    b"%cQTbFz|@zSw?vd+O3ep;j#rsw%7CV_gS@%y;3s~x=J*Rc*A<PsGMjShDRQupwd<&7Ni*GAnKw#oQDBuZ-N15`7*YLSx|GH4F}Y}"
    b"wGkb@aheE~8BVFRM~=ND6La^qSnAzW7IHn-hF{ayM0c7vk2aTya@Bds^}7L#Ur$`*M-ii_r3fG=(gR|N?zb><BC%Sf8DvWk2NgI0"
    b"ugJ5D7%o4I0<rwLpUJ`73yts4Al%fnh>o@YzLTAsm6PS_PxmM0QKq~?1%$i3GOxT}>LIV4eRv!POLYOwoT>bq%hgRS#hOh1i%FM-"
    b"878(9Nc&xD{12~qg+9r#BRseItzZKWlanD8IvH9&&sgL*4)Y1bjqKVc)+Kwe28Gi+H%sITc;Kzqy|!3?T-z_a?rMsfa#R~%ri&yv"
    b"8XLbI0MeEH03ez%_Th6+dxn1@&j3OOjQTZi`uit_Hzg@h_ei$~X8!q*;ePmYwcTdO^fVu$9160knq@Dw7I&O1r;B-?)Yc2gAb*|l"
    b"WT*n*><7?E^WNJZf}K2ri7!jkau<l>1=qXROK<W;afgmhp-TvW;U@v4UkRf96<r5A%iJtspB^0Xnf<;&d*fIn3j7W2Qe>4RYZ-pt"
    b"7(Y>ffULisap9{gVTuuz9i_p1j4ps0#5@VRuSq89`45c{5kU~Wxa)6I1|2fbRcb~}C0nW;PPU2Jo*82DigfzaGz8{CJ<Ncx)2LU|"
    b"UYg@GV!8-I8zFs7A6rz%FsZ6b*>TMM!uuc@esfNL+uXr@w72<F@#g|SJGBr)NozLI-L9niN%2J=D^P%sf7bqGT>G`Rx?c+*Zw8XU"
    b"+YME5DqZjLShb=WFb-ph$}eN6mMG-RY|fTy$}CRcpk^E?7HaCcf>&|fz{~zFG`k^%mP>0~uHqHhUpuE{4nzs{1}Sfe{Nbz`z*#GI"
    b"D#i`7kqRI1BVw`qlxsebfDUJoOMHfV9;A`PE<jb23g>XviTLJ+;i5ALKCjX6>X&5S_?MQNE$_$qr`j9)x+7#_7ShI&(Z60@ftuEn"
    b"8ys`$@y%@6@f<U^TT1=h5rAQ=7;q`>52sVGHNMYdX}$d6-+X$&Ols1*<=hOZhDW4h^cz-L3;W*L{y+n$X)3~%P`h_pgUv}jC4pqX"
    b"gn0*iPOUVYXZ6_N91)o0n>70T^4&2J6tP6hpxWb8FH8o(Q3`-*;(%Ek3{G3Cp0Fy@`64`aV9XF3n*JaaTvNX2#pGf$ps!56kBU(e"
    b"zzK_r(-X|$yT|xj9nt1n`3E29Pb-wRA2}guVLpe3=F{8=29fEs3U#DhT>Pn;q#xh$`}Y=87FvCWk3GL6;dXNkCYGOjG`t<m<98=B"
    b")!_tdUnl6Xof%RsKEAeL{pG1(7W4&spB7jK6fQ;FEfu}cD5Xu16c5q2e6WT3jw!XpYgf}Imn*@|pl+A6eeli<JOI%+`osszukvs="
    b"W$xve1U$2^Q|3ZX{7H+SU?<gRuOevfCP%3dNcU86LwPh~RDLb<55mI_6g{@C`|`-ud;oGPjlveQBZvPrw{Z)wnijxBfMqM3d1@`o"
    b"N4bX61rMAh0os23Tr;ECN0TK6d}FNHf$LQMYGGbH`s1zS6S=ZciaG}oGZi8PQ>1yH*V68aDkViSlYGOT)@m)(zNDVhgU6+o1!DNy"
    b"dozO?wb2eO-H57vn(QOE&k@kPD<B!tpBgwvs}5mx+m>3Z`gI<Yu^OXlEf4t-%4@R-rv8UTB+UY*m?d#QXO9<IO}PbnZ~?(LUi_&0"
    b"54_Nn#-o}DZ~UDqcwK*FfMJN-uQ^NwS47dnY1?3ee|eUXv44v}{9_23>=)GN<6`FTqofz_7q}lcW$Ki-O#@cpxtjKN-!2|KCRFmt"
    b"2HU53SsxMzupy9@Z5Q-w-l7wXYLb2Ab4)uyT53+kHX1Dv@M+@{8^E)8EvT&_slg(<Nn1-Yy>vc>z7y^ZTCv5*MvbliRy5ohmD9h&"
    b"LRzNo$v>oPQTy+guiVY{Ko0uWnrCmHOIn0NbfTI{b_u(p6H$sfW?F_ae*W3V5|D$)Ie+k8;uSx<%uuBQlHu<$E60-3V~|G{CG!QZ"
    b";R$hw4g)9?5T4C)AHtPU(aD&3%-4DrcXdhqG}6bG)$IO=6aWJ{je0;X@OVSuTox#&evd)Ud5qT&D0Xz3H>}g%WZqpSZHq<lqlydL"
    b"*DmBG^gOsU`f4Yc-x3OZ@#;Sq96oIK2bWgi$67`+him}jbkEInm@`dA*(YNT{^am_)omubYG9~<l>Ueef}{<vSvv3rVKmH69z-l&"
    b"nriQ=@M}2bm$OV=h$)x$ew!7u{1T#j929&Biy<hGKIsPvJjOgp|BS%w^|S)40z1`T>$g+eDnHO8k8S#if2Q>k-2y||Z+64!>FPVT"
    b"EWKOIPskeM(FpD?)W5?vGP2jAa7pjakz4#G;7$CD`<};)SSK>kt)nK+3%a`IpsMcx=CNTMlgJuF>L<Zh^Z)fNb~h6;@g!`UhE;iQ"
    b"Ro4s0m{19vbLCA`58e!S(glc4X#r6jG`0&S$)Ng|H3*QV#&4RR3$GV@^Qy(VO|Z`^koeSF2HTQ5Z5;+|`ksZ{oa%tI)Nu!#H8Pt("
    b"vF2}lRPlCrMfX52#<v3k0^tr>vibjsPNqM2aq&PG=B+RboT-z|39J9cNkx0k75EbPY*#_C1OmQnhfTi>oqK>CpJ7zYXY>x71^vn!"
    b"1Z?(1ASX>bO#XZ?2jMI6Af^Vx7@+|3yC6!(9+^(;pxpF0Mxsiy7aLHzJ+2(?PqIQB2V=b<;O$n1Zkyr@V%Kmg?1ZlJS}3O|V1uZN"
    b"^!NH>R7&6sqbRxeEec?<5n#>K)%B@ipr*Duhb||1nx<E$FmVS{OJ~;JFhZOZW3w=#tagk_vFGLetMptE*x{k@Adny`B0s-xmuFut"
    b"Cupl<stGl4BfcBxTS+T$G|f&EG1aV@#z1C>U;l78wB_O4@-CNY52(b_vv?qdmhVMzu6JkCH>X0pX;3gal6g;=*cecTy~f_M;zl(<"
    b"xI4xX4tONDIwWHL&3h<P1&CDzhURqDcRU6Y*6$Z<bL7t6))j?UoO*D`C`r;NzBn(#s<3~fCx{5Ee}?ch@+FNUO&=L!2dAs#oKLT>"
    b"MYd1>E<@0M;9iLIfgb8^r6z=yDHky=y+objg6Vr9HldtsK@=37s?5wprM=Z*z0pa;3X@F3$>Wbg*EN1kd+Vu+JJfTWj-3zPxg_fC"
    b"^a3L_Lh!y%2jljSJPuBp+=(A?j|R`b;P+=XH8NiH?(L*m^W<ZD1I?7!S{J$P?JL-}N#c%8(T%`JN%G#lbxe}L#o+y>OiDg?FR5c1"
    b"@Lgto^Ih<PkVF#*6fD^g|2Bi-wX~dl9qm`hSZgyzyOkmrOX(T=D25dHJ9qGg3AZ;L1I#%_^wUVyA(9SEHW8+J9&>1)%y&%Ld9&y|"
    b"3W+TY=QLU?94_j9_`OJr?GPy6;df-_{hdK$DCLGFpxk|sguhc23q!o0;BF%N#5+y&fjj#kOV80bneF(zQ#Vv}kR~v|#@hZbA#_qF"
    b"P-n=r6jH?O{z)FN<$_Abyh_HwlhTp=k^TWfV>NxI3tmBRpJ3C0c$>2@uBrcq>)}80>O+x9I*&4ONP^65amQpsE>E;EE~@^o5K2OJ"
    b"bUosg*HOfopZ8ud=O;IRd|A4Zmgy8Os1&PlpPQukg%4nFv5#i8iVwhwWuC>!-M+OYai>W+8#l0ZRw{DuF`ipgA52rEx%d^=7>IBf"
    b"XT0Z{3ACT!(hmEujG1BNji5|Jp2-eE(@<~&xVTQvE!$_WCtVA^oIv;0g@%?cH(vEp(y5mg>Qf8BAJ|5E-r!BeLe2)H;kQ~U>iHi3"
    b"1|w<*--&39|ENk%_bL8k)ukh0m35)dOZxCk=w$vHZey`&iGHlLa|~J$EPDoova~r6u#py3QOv$AAP9Gkd8n9{$9VW6q?B8@SO{gT"
    b"Y`V~1Yk;V%RNDO^qMx}q-)f@Et`xtFR;KDXUyV!|SPoILjWe@qP3$5x^OZfm3KL5zX<IIufp4@0ykna&7LrjTe@@dtb)oYCFC-jj"
    b"GMM^Y$~Zk%8jae*c$fiA@an}A=-%m>Ml(8RkX<9Lw3|6q@n0QVl+gIeJjmwf^;xqW>EYcd@T`z#!%;m%EV-nz9GT41$Grp803tVW"
    b"1UZ#9%%$!5l?QCDMxfH@;?+M=o)}GI1fU7uvBD12*VtQXf0Tx{WlbK$WlU6Hm-g=*Q#9@H?2UpQ?US}U*pS?{sC4j|x+CLM+&K}+"
    b"Kz#(YoLn&ojAn@QQp4WKqv)i+Z-LC+UOC9aibS?$esbivhbvutzs?V^U}Z^33-Qt^_erWQJr1EaD(w<^k}Dn)Ca1QlJg=oSh@^A$"
    b"l^(HS)fShrYR<O9oR(6eFrjH>>_?1ZO~v^d&|f$v2%=1aj&te~dk`9&#!+rDAmbs4a?t8@EP$c^qolt>m;S#5wkQ_R=dytinD>)|"
    b"pieho)GRgRH<91<491e}w~UMPHAB%f75!N8rVF&*##Ur3YX4zW=7od?V%7G&R|i0}<-Iz>FLR-4vctGys1o^AzTRvQJJFOii6h_@"
    b"UqG>|A@&`BsSSEibX(;9FnnpvM_|qej1mZ?zTb{1K7IpZTP4-48p%3ivq>~KD!pfAb<$BNH<#2$s{q-DGN5XpbJ;5ls`;Z4R~7pf"
    b"tI@RyKLPqcJjpAS+3nG!MSm6}Y}0}?JsHZeOkb;n=7vHHC*eM(TXn%yp!y>}({kN#w0-tVaemh>B>B}#FJeO`vCKj0wosaorTX4a"
    b"D%}2bsk`}xZo{qWQ*QMSGHxb{&S@7$Q&Gtn<E(iKICI_bG|z6(5@eIJ@*du0>+*BAGDJ}Ulj-unhXrNAc6|N+|BZI;=7D~LEx7%W"
    b"bZqc8&h-h5JpBALLvlypQE3qFO(U04UK#o8w^{2>?yu5!TlM4P-NTtcbXZhaG{WD347fc-F+~Y7-Kx<bd3-w8H5WD5e?p)kHKu~A"
    b"Iokm9_~Vb6WzQC|dK76Hp4sJQs{&t~fRzq+VGK5{9?)^BA0uL!dR|)g0fW%+lZl0}5Z)E=#Wj6rq=0yFP~k;*Ce+VdPGN{NmA>o_"
    b"By207%mt|BpAq5RS(=SJAbxTU3t~Jr?XG6yS7D=Mm_)C=D0<izRi43XA+eaOolIGHsjE&=M2|SQWl4qCH0lfDOwPdf3gO`E`ZeYq"
    b"Bq>`hk>!4I@=^Ylw>VBN&PkyWJxWZ{Nfgewtc13Qo3?alZSi@m)9Og!AGu{>rt-~-wn^akg2=lZJoB`@kPa6hwj1he;z-`+i<aC7"
    b"k$$wLqc%4M+bZ*FUHK&QLch(dDw}vKVDID3AGXyKOOIdC>Emmp#sH{Pk%>u#8znNOlF6|Rj#AUc7z1@dzQ5}Su5I=cD4&G7Eej?k"
    b"$M{`$w6WPr<GDhe$Fo8b))dYEb&)U-_!$;zK{bB+DlY7C5Iz^P&~?_eKBFoJBIBdMn6}1Jhg%fl4i<wN;7|c;fgTONR{kXy4E8L@"
    b"6qjq{E~B8u22W$YyZtzZWVsBTQe+B#dYU`fFXIfYmZ7TR`8`Lp0-t(rC226_mgI5fYy*x9sj8{mCUs>YH$aT(2kSV$BKDg13w!cB"
    b"rF~|vyr6xwvm>fXA9XmCk-W9mK>3R3@h-=W3Fm-sUcvQSE&8D$(R5}+V=~@GK*Aicrp~rizT88DV@|Jl8Zsl9B;r8k>60N>N{-Ls"
    b"7TeH@(&^PhRLl_KdLQ=+&jWClaa2YiJxyFCFLJIP@<V6!M-di}Ro1&%J8)B7*HDryFe=ZjT`P633Hjq5kl9THZ^@}ySc$70Z{^iu"
    b"yeZE_>)sOvoqrb^8`!I3Fc?R)i?J-}f9vM>&wqmmu@uDbt9`T-;c7+~xPDT^tpR2Imoh;Q=T1O7NvJK*U`?TxNt9LwQC%;OFs*f3"
    b"?tukJnyV4i|J%%6U8JF7jdPlv0PcjS81y4x=CCT_H%8{t4=8E)ci2gGe8`w4D1@EU->xHsfRuM?#zGxTZ(pQ980a{LYaq=~IoN=D"
    b"qOv_g00I=M?aTOOr9$43Bq9)nP)r%bM!$p5J`JksoKkncM`jNmrzONiklHY@*MV1YZ1hnT69rtOZ&&edSIZ{4je-WV8DdidUb^ty"
    b"&MIJgpai>#{ztgvSAOakrr}D=WmF)e!Uny)P_Hn5@7Hsik!IA@$(21cd7A;Do#G1)?g8w0YmES)Z8|rCHIo_8<HJiWJ{>L&Xhit6"
    b"uAk6swKH$sC+(`wQcI}*G_p#UCKVc8>EYb)`VP)ZrBVw>BXFu{x=~qw7X~?=ZjMQHy@SAQH6}|`P6UhQn9V`is!>L+p-S&>?8tMw"
    b"Un0vB!hfi6!I@)jR-j_(yvMVV2=Ba>^Y$qr{TTaaAr|IBS3b<%8y6pGJf&yP`UP_e?Cm4$UsJuu`~Ph091ax6^)p369+Cv9C|P-*"
    b"jbdUyvaWf-+mph~5C$iBfxFYlZ7%0oxIN&Nfy68dn8RE4?IuWpZHtMnSHMIV7!%rSbp-z#6Yh{tdN+G+Pfhr1;O-8tP*7@aQk=(M"
    b"cDPYBjYxX%N2-|_-F;Pz@qr=Ya)YH#bl4Z(2G-Tbwg6t$5$uq*9CME>N-wf!)H8tIRb1!~qF5Cvan2PZ!@@r88)Ioi*~d#BhH#n8"
    b"C=`H>+B`-*<2s`!uV}l`Y=NMLzAL)?MAvLuf$#QT*0znk9p<SRZIH@i)f)o<hFL%E176J#%!HE->Lz0x>z{Pzw6`DwkDh+oJ9DK>"
    b"U1fK8%tTPI>@l~gf0%w#_DtKz9;XBkG}ozyVkdfi6!y3s`#Fw3Xt>LQp|{j7J)y8{;l<y;BeOJyzt2gTDv6tospUh!<Lf!-??Gl^"
    b"xUlH-_+JIwAh*SWCp6`i_`e5g?9fw8Y^<G-jIh9kd0BG>3*yNj1QjU~%+$WL1|a6MA%NmM$q3V%mQ#aNh`Fy_BM3HvmxPd7jW<I!"
    b"J{$ZhpS{O=-i%CEgn{h3(TmZJgLO1_Hry!@qkZU?mAM7gGxNeQAfjHo<Tv-#pmJ>6n%13N5sQ^$f5~EC7LjE;&4LoEulk;%2^@AF"
    b"!#CiYFOuAdx``xzZ+*60cvxK2e}#4EU`aN%RW2ONj%DC`FK$2};;Oog_(QpD0{ZJCa_Zp1-Pr8@-2IcCofdn0W|GZTiNfniDY%cG"
    b"&=TiqIGCnT-H^*tL@e{zM0(RAR~QCRXM8%RHpH3;jZ#tX7QGLM95cmu)jVdErVk8$JrRr5*wfg6!?FWyV7n+5aBsJ#fZiu*Vtt?r"
    b"3n+SvmU#=v3=_0zd!b}$>AYHyNZaC#av*qL_I&KUQZrMl9b5j$y^_y!RB-q-Xi4bVGfEM`nzrY2MswcTVM@DNvH6r%yOSX9X!$!`"
    b")MVeCEz7rHD+X_g&Q|g2+Q(wtUpOS!8WP@T&(p0ztf1Nn65Vdm#(9sp_6B95$jP0k^kT%Gs~RpUI1E?2v;9x#QSY52N0BW)6q!Wd"
    b"hJH!{a!RvcnkV1;Ny^Vxt$#c@->t0m#81prjL$dbOxdQY?Os(<wAU!HB#d~kf}t&ot^fNB{eOR3g&QJ^$g>@(N*w-LR`5kUwv}VF"
    b"E*kxh$0d+B4|@^R3VEBurfDx8Vq|9~g%JA4-|xY(XNX<b1YN&Xh*{%IY#06yCm72|+);o%#z}_a7`<x9H8^7$pfuG5=#s4$30}C2"
    b"=gv%#0%x=MGX&i*yP%<xiJm%?zl@txugK_1F-n;9Bu}uudNB5|4sd&!)diYWR(#V*?HjoUYo=;6brXWbxU2#GekUmT0&MWGdJFTT"
    b"F#a!}+>Wi+N!mAiBu_D2a1#ydFJNO9@g>B2l+WbPYJ)?_h1nSV9CX9@$pN>!Ffra*h5F<Y_Jgd$cAp8o2Fer~#N*j$au!L%QcFz("
    b"T%O<aY9CjV?!2{F%%!Uv0W7>W*x!t=b`+X*f@`0Hp|#Cpba@}A$BgAWyBx}{9jhrXa^Nt%R~|T3Fo_6Aty5ie@kkL-C&V>mla42s"
    b"pFt}%-DTiVz`DVV@5jh?Qf?bc7-VOa<kVUzD!<y|rOF9@jMTni^{J7F=D&7XilRCI%{*YeElH}4o$(f`QV;M`Y)GlkELX+xUJ!UT"
    b"81c{>FIpW*rD1MaXM1_{V71Ib`uGTc;th(BVa48v#4{7`OyFz;r6d8EpvN+nk~cmwe?x?p>}Cb%V>yV;|2g6yhhlcT+euVgG3<FI"
    b"aAmWBn{XIJj!p|@b<&--bLa2UF0sWhJH5d`#YCdMj)Zag<6!^-RXRBn5<ILZ>pc+X+fT(;`6eBrf+&osx!HTB^uHv$Gwv){_PijJ"
    b"nbmrj%2I2l6%b>``fkokC-2sVsu0Y256TcqZOZ;8a+B!~bfKPA?4<|SnS-)*B7ngD3gUZ>bVmyCywU5PE9}I7;UCQXo@{nV^yN1Z"
    b"CP*)`3@5er2^yXp6v`qVFMpM(kdN#lC5j`RzJ!2Meg1kZ$W9BEe6b%}TJqI~Clq=@LNHq9R}W)i-wQ1JQ+jX@^<W574Dkw}I@`21"
    b"BC^INnKke0=!7q=kq`_l1=Kbz)PqF04ajdkKd%4{i(9zWH3?4HAH}vNAmVTWo5wpj1e(Y+cWfmCIIqR!G&e{>r0M+;_2{YSDIkk1"
    b"(com47;Vi%$J`G6y*ZJNz8HY(LOSr#`m>R$R+n8FZzGHB;HJ`A&h*W_9Z+!-hPh1S@HJFDv}t;q@{(7l`8#XqwWxmCg_KXp$<hu}"
    b"m!l1EW5p5JfBh~Fop387o$kdJVY#gi5!Zz;GycH`eaBCD`Z>}ZD~oN~$6#YLym%IHaU6*Re2p3aqrsZ3`FpF4U|}$F-0O-9I$C_e"
    b"cbJRC`{{Y<RBfF^Ce>%xssT<(%W#XUFK1N>o$%JPICK6{=|xgpQEQs-qBY-t<Ikko$)b*!2KnZ=dwC0~2~S93o$*+6gV@CF?J?h{"
    b"U8XS$<328Q*Mv*J%J+_y@`3FbnbYkyMx%-$(@uH0&z^D(7uc1cqnFbzfvWx>N~YSZOVRzH!mlWd8z<W(RUOe?DghFa4Nnbx4`|pI"
    b"wCcNSR;$?a|J%K(096w-e)$q3@n6e$gr_Ca9u_vs#A4XFcZ4S{;+)O%?ih9HTn*XWuwvH$_GEA!oCIu_PXAel@Cljo3Wwn3W)5W-"
    b"56wTywH#*l3&;)h`JkQbbA~c2$)#^KUzeBzu$M$~-W(ETP+%c_SZ=BRWT#LnWVYg1sE14RlK)V~35BS0x0HJ3^z5ke?r4R&hrBt}"
    b"g_meBZ~D~q#M%YU81%bI8?mT|c$`)=w`aB=jz1M^e!TMTO4<Do)nN>2<71J`1@Vk@bsvb!>Um6JKJb?I&6#C3VmJG8^|#Zdy`)tT"
    b"TLGY__e<s)?@{T(r2Aoy=zJVB_qbicL2P^l5bKG$r%qQCWcKf66OuozfXz}yfE|LRVif}?8Q6{rH#6KMm(>jB0yVvlF0Wk%(V0jS"
    b"=}*g*?ds%1sTOu<38QZ?@OKGpUR88*0p-l50P5ksEHM;O%KI=M0AR!Kzmyzi-eRM19hU+DrI41E$eZF!jp2m-qp=k2*(UDRQC?N*"
    b"wfrYJ)hjEc{ndLz8)OEjH4`+EstJutnb!D#K^1t*?JHBc5^r1n1B6UPT%^yaZ~y1M_)Y@95WScBX_ll{n#$gsN<(3N_n5H1G26b+"
    b"aPUhDu`=V+fL7Y>ok&(C`x<d5T9&WYgt-mP+^D?T=Dl169Yp0Ataz#h^f?!L&TL{a%QQv8pJ&~6#%l^QtMi8XJ|zXL=QKMY`Ljh%"
    b"1)8c`4p7d=tuBhzf|8~ph9`eY{uHfpcb|Sr!9p-FC>WYP05?<N7=cY_E4dDcAmad1%;JBF?Eq&@(BZ_Y*2*SC=okE+u*;FE*l5Md"
    b"zN7=Pwf)RJFD|7BZ_AhipK5K;dPPF_3nFS@c#mg-!n6*=G^o&fkdYB57F}T=oPZ?YHk8VpnhY#1b>49Ijy5aC>gQU8TAsSOC;96^"
    b"^Xj1GXq?npws2@<1c22PWMyy#Mr;3`^^k8@lpdH;r{{h@MNN7lXcpH_39}>m!f`R%nP~P-AY|XQ;l~d7M}D*n=ELW_*EP4w$?S&4"
    b"!?Hky%hVT{avv^Jx`m!<g12&j>65&EPP2hTLff7oiL^rA%bS(y(0QV30sdXnNpE^}-_4%rQM||s2~R-dc+gnq*XdaDaEBCIzvo^j"
    b"l7tY8v{q3r7Pzj#?_O&lF!y1nZcKx^8N8}B3ytJ_dahE5bwHdN$tah4bbZz=I(O{MJYr<=RmGrw_MkdBvyb|BhwWa~uRKRFmrzC+"
    b"NilHy_JB&D$97XRE!y?cKeVq*#21<@CPA&|!F9)}7MkjM`PykZgo%l2Rb5T)WB^amSbU$GBD<~K8NR88axR3`Fgtz2`kg&F-sD9_"
    b"*UH~n@HLJ(BTt9WP@)ix5y8?)K>KnCc8twxU2()acCa~J$>ArIl49opmlFLaJdY#Nl7H5vv^IN;qacXM+oZnPQCD09@3i0<TrjWk"
    b"OGnj7S_o~zm7k~1;6PUg-0zlr(bX{zxCm!LD!geQyc`{y5t3Pnx#f{aE<b~@U5J~p$vy9eKxxpOOhdUm_TWYP2TjYNfPWHR@-8vw"
    b"Eri$X+!iqyxr3?3si+|l()Z9E-*s;2p3d}ih9oa&)I7@Vz}NA?r7||%$?-h?v~P;J7amH{{si`UjB~JqDen*>2x_a1%$ZL6&dU4*"
    b"4hzjJ<9r|4O2td5wmq`7Tel5WX}or3eD`JU-u_n7mBEIU$s`X8;}VndfCa6x3RZKf#0G&31t787%N46o?QKz<)dxyh51^ElHn`Ki"
    b"%mlBZ6$d6}e~nKAKt*DNBf@05#vs8fZV;hhNZ9zMXV;xyqc*%ce{Tr6Gd+#;%OtTM%{T0oY#7Nfr;#f~mThC+-wCJY$4=^{V1p-M"
    b"UPRQxoXF?D(oHIA`;6L`Bpv4G8p1=_eRCisR*;6TZ(m=FuhPK5fp;#_h{9mOsy)r4=h|~dCX2W8+H>8jks=;U_2=rl<lJra_f}#|"
    b"W8HdMp~|!ECTj!k)9|s^xlxty#AcI8<q2^;grhHERF({t#5V2chG7QPN-5~Nz%+ZT6a@NfV2x?2%jznjO#^)zW6AzxOM}Ftn!D?Y"
    b"P9DrMd}gY$>3ab~C`nyWy=QBp`;wFPj5B;lY`Vm1Z`<ca=t5|S?ra)_Qt~GC?brmgYZWPzQ#GNYi-pW;uerOX{+hi)x<*cx&#&>9"
    b"FQ>JftuoI-NmOJ}oQ8fW7VOVaqymXTQsjU-oU45&$$y&%05;mEu%{+c&1G<l#Q7PUs<+C0bzLA42i>3K>X%x=%4K<r;G27c6iIy)"
    b"H1{90g0&`Z9Bp?=96aH96a6SOd5|(3uxHM$QL`C#=43g{<nLjxKFLcb!o8(hd}x|WSoaUKP1k8NVF(;qh9y-zBe3d-6FRW4r2qZ`"
    b"gt74@!Ez}x<!5g>_m=wPjPkMW0m%Bj@mTT4>z7;j+h)VX(EO&!FELW%v`L$n_sU#d(CUlm@sksFdN#l1=&}#T8^W4Q^2ZxqV$a{j"
    b"M;l{#d-GyxJrjM70sWs(@r1;^7uXNcX|J7#lYI24h=LXr?;TAF<MoJ`QIndRbKKA%AAZC^k0^lO*rdCQ9`x&KJ@5Bx@A|t9@NKQ_"
    b"d#4KK+`r{|GkxSK8=7h+0(zcT4scgd*1S8g9kM{-B)8xj9OZ#K%!Gu7JZF={9bN$ae5{nGEEwc?ghs9L%O#6$8v^EsumWCVrY#X<"
    b"Ug@vqRE1ELWTdrw`!d0@IG&{@s<3OkJVC`yR`*J^8yBWUx*#$*p3g}Vtwr}dB;-q@Mi8V$@6R`lUZJL?o-EERr8fOpu#W7jbKR#{"
    b"D+4G8=nm*}qNM;P9fyh2oYD9$515M!Lp#$%>;Fk{rQ>4h?!REb2OP!WHXPnwGR;sIQn^sjM5nx=bl^LR;QR^l10sVWfcfn{Z`KwL"
    b"&HPhTMA%l$f`~rlV8VnpxF*9kWXK#~irWi}to2@(51B>IBCi;AUIG)IK$~qF)p+VQRO8a*l7`uSO>*kFm)+^Fxm-Ngpq3ESQtnj`"
    b";k$^2iSPrjR96Hn6Ko;P?sUV>DoZ<(rx1j*YprUSrupwxA{Pj-mK`i|ry)4!o$`9yU@zmo<>chmt!an!rQk2?u9mK$+6S_cV1fPY"
    b"XN$L9FWxno;Cuouz@k7MgI9X}39Jpm8G_O`B&Q|lfq>>f{X%koT?*W9HMvD&EL$b902WKggQ*jXk1gE04^}GU2Lys`D!v#%+ePXe"
    b"bJLcZu4snr-7c(MF_d+G$nue)|1Z5^L`DO*zDs{?jst5f0mxf>h%s+%5rVaDODpct9d{`pxC07se}u#Zl}awOEgE<RM5efJI)(rM"
    b"b>Oq1K?EP+00GPO0f2x89HhsyvBYQl0ssI200dcD"
)


def fail(message: str) -> None:
    raise UnsupportedFFF(message)


def _c519_usm_mode(correction: dict) -> bool | None:
    """Validate the coherent native-proven USM bundle.

    None denotes the missing-key baseline. False covers the two explicit
    native no-op bundles, and True denotes the one active recovered cell.
    """
    present = tuple(key in correction for key in _C519_USM_KEYS)
    if not any(present):
        return None
    if not all(present):
        fail("exact C519 USM requires the coherent six-key bundle")
    if (
        type(correction["ApplyUSM"]) is not bool
        or any(
            type(correction[key]) is not int
            for key in (
                "USMAmount", "USMRadius", "USMDarkLimit", "USMNoiseLimit",
            )
        )
        or type(correction["USMColFactor"]) is not list
        or len(correction["USMColFactor"]) != 3
        or any(type(value) is not int for value in correction["USMColFactor"])
    ):
        fail("exact C519 USM requires strictly typed six-key values")
    signature = (
        correction["ApplyUSM"],
        correction["USMAmount"],
        correction["USMRadius"],
        correction["USMDarkLimit"],
        correction["USMNoiseLimit"],
        tuple(correction["USMColFactor"]),
    )
    if signature in (_C519_USM_DEFAULT, _C519_USM_ACTIVE_OFF):
        return False
    if signature == _C519_USM_ACTIVE_ON:
        return True
    fail("exact C519 USM supports only the three native-proven bundles")


def _c519_profile_signature(value) -> tuple | None:
    if type(value) is not dict or set(value) != set(_C519_PROFILE_FIELDS):
        return None
    expected_types = (int, int, int, str, str, bool, int, int)
    if any(
        type(value[key]) is not expected
        for key, expected in zip(_C519_PROFILE_FIELDS, expected_types)
    ):
        return None
    return tuple(value[key] for key in _C519_PROFILE_FIELDS)


def validate_supported(fff) -> tuple[int, int, int, int, int, int]:
    """Reject every scanner/render configuration not proven bit-exact."""
    try:
        tags = fff._ifds[0]
    except (AttributeError, IndexError, TypeError):
        tags = {}
    # Native consumes these through its DNG reader; our frozen raw calibration
    # does not model their gain, camera-family, or child-IFD selection effects.
    if any(tag in tags for tag in (0xC628, 0x8769, 0x927C, 0x014A)):
        fail("exact renderer rejects unproven raw calibration metadata")
    selected_correction = (fff.settings or {}).get("ImageCorrection")
    selected_curve = (
        selected_correction.get("FilmCurve")
        if isinstance(selected_correction, dict) else None
    )
    selected_gamma = (
        selected_correction.get("Gamma")
        if isinstance(selected_correction, dict) else None
    )
    selected_mode = (
        selected_correction.get("Mode")
        if isinstance(selected_correction, dict) else None
    )
    historical_container = (
        selected_curve in (1, 3)
        or (fff.width, fff.height) in ((258, 138), (490, 34))
        or all(tags.get(tag, ())[:2] == (3, 1) for tag in (T_IMAGEWIDTH, T_IMAGELENGTH))
    )
    if historical_container and (
        type(selected_curve) is not int
        or type(selected_gamma) is not float
        or type(selected_mode) is not int
        or (fff.width, fff.height, selected_curve, selected_gamma, selected_mode) not in {
            (48, 32, 1, 2.2, 1), (48, 32, 3, 2.2, 1),
            (48, 32, 2, 1.8, 1), (48, 32, 2, 2.4, 1),
            (48, 32, 2, 2.2, 0),
            (258, 138, 2, 2.2, 1), (490, 34, 2, 2.2, 1),
        }
        or selected_correction != {
            **_SUPPORTED_CORRECTION, "FilmCurve": selected_curve,
            "Gamma": selected_gamma, "FilmType": 1, "Mode": selected_mode,
            "Convert": False, "EmbedProfile": True,
        }
    ):
        fail("exact renderer requires its proven plain historical C519 cell")
    required_shapes = {
        T_IMAGEWIDTH: (3 if historical_container else 4, 1),
        T_IMAGELENGTH: (3 if historical_container else 4, 1),
        T_B4C3: (3, fff.width * fff.height),
        T_B4C7: (1, 284 if historical_container else 282),
        T_C519: (1, 400000),
        T_C621: (10, 9),                 # SRATIONAL[9]
    }
    if (
        any(tags.get(tag, ())[:2] != shape for tag, shape in required_shapes.items())
        or tags.get(T_C51A, ())[:2] not in ((1, 42), (1, 180006))
    ):
        fail("exact renderer requires the native IFD0 container signature")
    identity_matrix = b"".join(
        struct.pack(">ii", value, 1) for value in (1, 0, 0, 0, 1, 0, 0, 0, 1)
    )
    if getattr(fff, "color_matrix1_bytes", None) != identity_matrix:
        fail("exact renderer requires the proven identity C621 ColorMatrix1")
    acquisition = fff.acquisition or {}
    keys = ("raw_width", "raw_height", "left", "top", "right", "bottom")
    try:
        geometry = tuple(int(acquisition[key]) for key in keys)
    except (KeyError, TypeError, ValueError):
        fail("exact renderer requires complete B4C7 crop geometry")
    full_w, full_h, left, top, right, bottom = geometry
    active_w, active_h = full_w - left - right, full_h - top - bottom
    if min(full_w, full_h, left, top, right, bottom) < 0 or active_w <= 0 or active_h <= 0:
        fail(f"invalid B4C7 crop geometry {geometry}")
    if (left, top, right, bottom) != (4, 4, 4, 4):
        fail("exact renderer requires four-pixel B4C7 crop margins")
    mosaic = getattr(fff, "mosaic_u16", None)
    if mosaic is None or mosaic.shape != (full_h, full_w):
        fail(f"exact renderer requires a {full_w}x{full_h} B4C3 sample plane")
    active = getattr(fff, "active_mosaic_u16", None)
    if active is None or active.shape != (active_h, active_w):
        fail(f"exact renderer requires a {active_w}x{active_h} active B4C3 crop")
    if (active_w, active_h) not in PROVEN_ACTIVE_SIZES:
        fail(f"exact renderer requires a proven active B4C3 size, got {active_w}x{active_h}")
    for key, expected in (("orientation", 0), ("gains", (1.0, 1.0, 1.0))):
        if acquisition.get(key) != expected:
            fail(f"exact renderer requires B4C7 {key}={expected!r}")
    correction = (fff.settings or {}).get("ImageCorrection")
    if isinstance(correction, dict):
        correction = dict(correction)
        usm_mode = _c519_usm_mode(correction)
        for key in _C519_USM_KEYS:
            correction.pop(key, None)
        has_apply_dust = "ApplyDust" in correction
        apply_dust = correction.pop("ApplyDust", None)
        has_dust_level = "DustLevel" in correction
        dust_level = correction.pop("DustLevel", None)
        has_noise_filter_bias = "NoiseFilterBias" in correction
        noise_filter_bias = correction.pop("NoiseFilterBias", None)
        has_cmyk_profile = "CMYKProfile" in correction
        cmyk_profile = correction.pop("CMYKProfile", None)
        has_gray_profile = "GrayProfile" in correction
        gray_profile = correction.pop("GrayProfile", None)
        convert = correction.pop("Convert", None)
        embed_profile = correction.pop("EmbedProfile", None)
        has_apply_sliders = "ApplySliders" in correction
        apply_sliders = correction.pop("ApplySliders", None)
        has_gradation_sliders = "GradationSliders" in correction
        gradation_sliders = correction.pop("GradationSliders", None)
        has_apply_curves = "ApplyCurves" in correction
        apply_curves = correction.pop("ApplyCurves", None)
        has_apply_histogram = "ApplyHistogram" in correction
        apply_histogram = correction.pop("ApplyHistogram", None)
        has_threshold = "Threshold" in correction
        threshold = correction.pop("Threshold", None)
        has_remove_cast_shadow = "RemoveCastShadow" in correction
        remove_cast_shadow = correction.pop("RemoveCastShadow", None)
        has_remove_cast_highlight = "RemoveCastHighlight" in correction
        remove_cast_highlight = correction.pop("RemoveCastHighlight", None)
        has_apply_cc = "ApplyCC" in correction
        apply_cc = correction.pop("ApplyCC", None)
        has_contrast = "Contrast" in correction
        contrast = correction.pop("Contrast", 0)
        has_brightness = "Brightness" in correction
        brightness = correction.pop("Brightness", 0)
        has_endpoints = "EndPoints" in correction
        endpoints = correction.pop("EndPoints", None)
        has_saturation = "Saturation" in correction
        saturation = correction.pop("Saturation", None)
        has_lightness = "Lightness" in correction
        lightness = correction.pop("Lightness", None)
        has_color_corr = "ColorCorr" in correction
        color_corr = correction.pop("ColorCorr", None)
        has_auto_shadow = "AutoShadow" in correction
        auto_shadow = correction.pop("AutoShadow", None)
        has_auto_highlight = "AutoHighlight" in correction
        auto_highlight = correction.pop("AutoHighlight", None)
        has_dot_color = "DotColor" in correction
        dot_color = correction.pop("DotColor", None)
        has_ev = "EV" in correction
        exposure = correction.pop("EV", None)
        has_color_temperature = "ColorTemperature" in correction
        color_temperature = correction.pop("ColorTemperature", None)
        has_tint = "Tint" in correction
        tint = correction.pop("Tint", None)
        has_color_noise_radius = "ColorNoiseRadius" in correction
        color_noise_radius = correction.pop("ColorNoiseRadius", None)
        has_apply_cn_filter = "ApplyCNFilter" in correction
        apply_cn_filter = correction.pop("ApplyCNFilter", None)
        has_streamable_version = "streamableVersion" in correction
        streamable_version = correction.pop("streamableVersion", None)
        has_color_model = "ColorModel" in correction
        color_model = correction.pop("ColorModel", None)
        has_enhanced_shadow = "EnhancedShadow" in correction
        enhanced_shadow = correction.pop("EnhancedShadow", None)
        has_soft_proof = "SoftProof" in correction
        soft_proof = correction.pop("SoftProof", None)
        has_vignette_amount = "VignetteAmount" in correction
        vignette_amount = correction.pop("VignetteAmount", None)
        film_type = correction.pop("FilmType", None)
        has_gradations = "Gradations" in correction
        gradations = correction.pop("Gradations", None)
        histogram_present = tuple(
            key in correction for key in ("Shadow", "Gray", "Highlight")
        )
        histogram = tuple(
            correction.pop(key, None) for key in ("Shadow", "Gray", "Highlight")
        )
        has_histogram = any(histogram_present)
        mode = correction.pop("Mode", None)
        curve_gamma = (correction.pop("FilmCurve", 0), correction.pop("Gamma", 0.0))
    else:
        usm_mode = None
        has_apply_dust = False
        apply_dust = None
        has_dust_level = False
        dust_level = None
        has_noise_filter_bias = False
        noise_filter_bias = None
        has_cmyk_profile = False
        cmyk_profile = None
        has_gray_profile = False
        gray_profile = None
        convert = None
        embed_profile = None
        has_apply_sliders = False
        apply_sliders = None
        has_gradation_sliders = False
        gradation_sliders = None
        has_apply_curves = False
        apply_curves = None
        has_apply_histogram = False
        apply_histogram = None
        has_threshold = False
        threshold = None
        has_remove_cast_shadow = False
        remove_cast_shadow = None
        has_remove_cast_highlight = False
        remove_cast_highlight = None
        has_apply_cc = False
        apply_cc = None
        has_contrast = False
        contrast = 0
        has_brightness = False
        brightness = 0
        has_endpoints = False
        endpoints = None
        has_saturation = False
        saturation = None
        has_lightness = False
        lightness = None
        has_color_corr = False
        color_corr = None
        has_auto_shadow = False
        auto_shadow = None
        has_auto_highlight = False
        auto_highlight = None
        has_dot_color = False
        dot_color = None
        has_ev = False
        exposure = None
        has_color_temperature = False
        color_temperature = None
        has_tint = False
        tint = None
        has_color_noise_radius = False
        color_noise_radius = None
        has_apply_cn_filter = False
        apply_cn_filter = None
        has_streamable_version = False
        streamable_version = None
        has_color_model = False
        color_model = None
        has_enhanced_shadow = False
        enhanced_shadow = None
        has_soft_proof = False
        soft_proof = None
        has_vignette_amount = False
        vignette_amount = None
        film_type = None
        has_gradations = False
        gradations = None
        histogram_present = (False, False, False)
        histogram = (None, None, None)
        has_histogram = False
        mode = None
        curve_gamma = None
    cmyk_profile_signature = _c519_profile_signature(cmyk_profile)
    gray_profile_signature = _c519_profile_signature(gray_profile)
    inert_c519_signature = (
        has_apply_dust,
        apply_dust,
        has_dust_level,
        dust_level,
        has_cmyk_profile,
        cmyk_profile_signature,
        has_gray_profile,
        gray_profile_signature,
        has_noise_filter_bias,
        noise_filter_bias,
    )
    has_inert_c519 = any((
        has_apply_dust, has_dust_level, has_cmyk_profile, has_gray_profile,
        has_noise_filter_bias,
    ))
    color_noise_signature = (
        has_color_noise_radius,
        color_noise_radius,
        has_apply_cn_filter,
        apply_cn_filter,
    )
    has_color_noise = has_color_noise_radius or has_apply_cn_filter
    neutral_contrast_brightness = (
        has_contrast
        and has_brightness
        and type(contrast) is int
        and contrast == 0
        and type(brightness) is int
        and brightness == 0
    )
    default_field_signature = (
        has_enhanced_shadow,
        enhanced_shadow,
        has_soft_proof,
        soft_proof,
        has_vignette_amount,
        vignette_amount,
    )
    has_default_fields = (
        has_enhanced_shadow or has_soft_proof or has_vignette_amount
    )
    default_field_types_valid = (
        (not has_enhanced_shadow or type(enhanced_shadow) is bool)
        and (not has_soft_proof or type(soft_proof) is bool)
        and (not has_vignette_amount or type(vignette_amount) is int)
    )
    proven_default_field_signature = default_field_types_valid and (
        (
            mode == 1
            and default_field_signature
            in _PROVEN_C519_MODE1_DEFAULT_FIELD_SIGNATURES
        )
        or (
            mode == 0
            and default_field_signature
            in _PROVEN_C519_MODE0_DEFAULT_FIELD_SIGNATURES
        )
    )
    has_remove_cast = has_remove_cast_shadow or has_remove_cast_highlight
    gradation_sliders_signature = None
    if (
        type(gradation_sliders) is list
        and len(gradation_sliders) == 3
        and all(type(value) is int for value in gradation_sliders)
    ):
        gradation_sliders_signature = tuple(gradation_sliders)
    gradations_signature = _gradations_signature(gradations)
    histogram_signature = None
    if (
        histogram_present == (True, True, True)
        and all(type(points) is list and len(points) == 4 for points in histogram)
        and all(type(value) is int for points in histogram for value in points)
    ):
        histogram_signature = tuple(tuple(points) for points in histogram)
    proven_histogram_cell = (
        has_histogram
        and (curve_gamma, histogram_signature) in _PROVEN_C519_HISTOGRAM_CELLS
    )
    dot_color_signature = None
    if (
        type(dot_color) is list
        and len(dot_color) == 14
        and all(type(value) is int for value in dot_color)
    ):
        dot_color_signature = tuple(dot_color)
    disabled_histogram_cell = (
        has_histogram
        and has_apply_histogram
        and apply_histogram is False
        and histogram_signature == _PORTRA_160_NC_HISTOGRAM
        and curve_gamma in ((2, 2.1), (2, 2.2))
    )
    output_controls = (convert, embed_profile, mode)
    if (
        correction != _SUPPORTED_CORRECTION
        or (has_apply_dust and type(apply_dust) is not bool)
        or (has_dust_level and type(dust_level) is not int)
        or (has_noise_filter_bias and type(noise_filter_bias) is not int)
        or inert_c519_signature not in _PROVEN_C519_INERT_SIGNATURES
        or (
            has_color_noise_radius
            and type(color_noise_radius) is not int
        )
        or (has_apply_cn_filter and type(apply_cn_filter) is not bool)
        or (
            has_color_noise
            and color_noise_signature not in _PROVEN_C519_COLOR_NOISE_SIGNATURES
        )
        or (
            has_streamable_version
            and (
                type(streamable_version) is not int
                or streamable_version != 11
            )
        )
        or (
            has_color_model
            and (type(color_model) is not int or color_model != 0)
        )
        or (has_enhanced_shadow and type(enhanced_shadow) is not bool)
        or (has_soft_proof and type(soft_proof) is not bool)
        or (has_vignette_amount and type(vignette_amount) is not int)
        or (has_default_fields and not proven_default_field_signature)
        or type(convert) is not bool
        or type(embed_profile) is not bool
        or type(film_type) is not int
        or film_type not in (1, 2)
        or type(mode) is not int
        or mode not in (0, 1)
        or (
            has_apply_sliders
            and (type(apply_sliders) is not bool or apply_sliders is not True)
        )
        or (
            has_gradation_sliders
            and gradation_sliders_signature
            not in _PROVEN_C519_GRADATION_SLIDER_SIGNATURES
        )
        or (
            has_apply_curves
            and (type(apply_curves) is not bool or apply_curves is not False)
        )
        or (
            has_apply_histogram
            and (type(apply_histogram) is not bool or apply_histogram is not False)
        )
        or (has_threshold and (type(threshold) is not int or threshold != 128))
        or (
            has_remove_cast
            and (
                not (has_remove_cast_shadow and has_remove_cast_highlight)
                or type(remove_cast_shadow) is not bool
                or type(remove_cast_highlight) is not bool
            )
        )
        or (
            has_apply_cc
            and (type(apply_cc) is not bool or apply_cc is not False)
        )
        or (
            has_contrast
            and (
                type(contrast) is not int
                or (
                    contrast not in (10, 20)
                    and not neutral_contrast_brightness
                )
            )
        )
        or (
            has_brightness
            and (
                type(brightness) is not int
                or (
                    brightness not in (10, 20)
                    and not neutral_contrast_brightness
                )
            )
        )
        or (has_contrast and has_brightness and not neutral_contrast_brightness)
        or output_controls not in {
            (False, True, 1),
            (True, True, 1),
            (False, False, 1),
            (False, True, 0),
        }
        or (
            has_endpoints
            and (
                type(endpoints) is not list
                or len(endpoints) != 2
                or any(type(value) is not int for value in endpoints)
                or endpoints not in ([1, 1], [25, 25])
            )
        )
        or (
            has_saturation
            and (type(saturation) is not int or saturation != 15)
        )
        or (
            has_lightness
            and (type(lightness) is not int or lightness not in (8, 15))
        )
        or (
            has_color_corr
            and (
                type(color_corr) is not list
                or len(color_corr) != 36
                or any(type(value) is not int for value in color_corr)
                or tuple(color_corr) != _COLOR_CORR_RED_100
            )
        )
        or (
            has_auto_shadow
            and (type(auto_shadow) is not int or auto_shadow not in (0, 25))
        )
        or (
            has_auto_highlight
            and (
                type(auto_highlight) is not int
                or auto_highlight not in (0, 25)
            )
        )
        or (
            has_dot_color
            and dot_color_signature not in (_DEFAULT_DOT_COLOR, _DOT_COLOR_25_230)
        )
        or (
            has_ev
            and (type(exposure) is not float or exposure not in (1.0, 1.5, 2.0))
        )
        or (
            has_color_temperature
            and (
                type(color_temperature) is not int
                or not (
                    color_temperature in _C519_COLOR_TEMPERATURE_MULTIPLIERS
                    or (
                        color_temperature == 0
                        and has_tint
                        and type(tint) is float
                        and tint.hex() == _C519_ZERO_TINT_HEX
                    )
                )
            )
        )
        or (
            has_tint
            and (
                type(tint) is not float
                or not (
                    (
                        not has_color_temperature
                        and tint.hex() == _C519_INERT_TINT_HEX
                    )
                    or (
                        has_color_temperature
                        and color_temperature == 3200
                        and tint.hex() in _C519_3200_TINT_MULTIPLIERS
                    )
                    or (
                        has_color_temperature
                        and color_temperature == 0
                        and tint.hex() == _C519_ZERO_TINT_HEX
                    )
                )
            )
        )
        or (
            has_gradations
            and gradations_signature != _PORTRA_160_NC_GRADATIONS
        )
        or (
            has_histogram
            and (
                histogram_signature is None
                or not (proven_histogram_cell or disabled_histogram_cell)
            )
        )
        or curve_gamma not in _SUPPORTED_CURVE_GAMMA
        or type(curve_gamma[0]) is not int
        or type(curve_gamma[1]) is not float
    ):
        fail("exact renderer does not support the selected C519 ImageCorrection")
    baseline_controls = output_controls == (False, True, 1)
    has_selected_metadata = has_streamable_version or has_color_model
    if has_default_fields and not (
        (active_w, active_h) == (40, 24)
        and curve_gamma == (2, 2.2)
        and film_type == 1
        and output_controls in ((False, True, 1), (False, True, 0))
        and usm_mode is None
        and not has_inert_c519
        and not has_color_noise
        and not has_selected_metadata
        and not any((
            has_apply_sliders,
            has_gradation_sliders,
            has_apply_curves,
            has_apply_histogram,
            has_threshold,
            has_remove_cast,
            has_apply_cc,
            has_contrast,
            has_brightness,
            has_endpoints,
            has_saturation,
            has_lightness,
            has_color_corr,
            has_auto_shadow,
            has_auto_highlight,
            has_dot_color,
            has_ev,
            has_color_temperature,
            has_tint,
            has_gradations,
            has_histogram,
        ))
    ):
        fail("exact selected C519 default fields require the proven plain 40x24 cell")
    if has_selected_metadata and not (
        (active_w, active_h) == (40, 24)
        and curve_gamma == (2, 2.2)
        and film_type == 1
        and output_controls in ((False, True, 1), (False, True, 0))
        and (not has_streamable_version or mode == 1)
        and usm_mode is None
        and not has_inert_c519
        and not has_color_noise
        and not any((
            has_apply_sliders,
            has_gradation_sliders,
            has_apply_curves,
            has_apply_histogram,
            has_threshold,
            has_remove_cast,
            has_apply_cc,
            has_contrast,
            has_brightness,
            has_endpoints,
            has_saturation,
            has_lightness,
            has_color_corr,
            has_auto_shadow,
            has_auto_highlight,
            has_dot_color,
            has_ev,
            has_color_temperature,
            has_tint,
            has_gradations,
            has_histogram,
        ))
    ):
        fail(
            "exact selected C519 metadata requires the proven plain 40x24 cell"
        )
    if has_threshold and not (
        (active_w, active_h) == (40, 24)
        and curve_gamma == (2, 2.2)
        and film_type == 1
        and baseline_controls
        and usm_mode is None
        and not has_inert_c519
        and not has_color_noise
        and not any((
            has_apply_sliders,
            has_gradation_sliders,
            has_apply_curves,
            has_apply_histogram,
            has_remove_cast,
            has_apply_cc,
            has_contrast,
            has_brightness,
            has_endpoints,
            has_saturation,
            has_lightness,
            has_color_corr,
            has_auto_shadow,
            has_auto_highlight,
            has_dot_color,
            has_ev,
            has_color_temperature,
            has_tint,
            has_gradations,
            has_histogram,
        ))
    ):
        fail("exact Threshold metadata requires the proven plain 40x24 C519 cell")
    if curve_gamma[1] in _NEW_PROVEN_40X24_GAMMAS and not (
        (active_w, active_h) == (40, 24)
        and curve_gamma[0] == 2
        and film_type == 1
        and baseline_controls
        and not any((
            has_apply_sliders,
            has_apply_curves,
            has_apply_histogram,
            has_apply_cc,
            has_contrast,
            has_brightness,
            has_endpoints,
            has_saturation,
            has_lightness,
            has_color_corr,
            has_gradations,
        ))
        and (not has_histogram or proven_histogram_cell)
    ):
        fail("exact generated Gamma renderer requires a proven 40x24 C519 cell")
    film_type_2 = (
        (active_w, active_h) == (40, 24)
        and curve_gamma == (2, 2.2)
        and baseline_controls
    )
    if film_type == 2 and not film_type_2:
        fail("exact FilmType 2 renderer requires the proven 40x24 C519 cell")
    full_source_setting = (
        film_type == 1
        and curve_gamma == (2, 2.2)
        and baseline_controls
    )
    if (active_w, active_h) == (640, 480) and not full_source_setting:
        fail("exact 640x480 renderer requires the proven full-source C519 cell")
    if (active_w, active_h) in (
        (1024, 1024), (1024, 1026), (1024, 1248), (1024, 1250),
        (1024, 2510),
        (1026, 1024), (1026, 1026),
        (1472, 1472),
        (2048, 2510),
    ) and not full_source_setting:
        fail(
            f"exact {active_w}x{active_h} renderer requires the proven "
            "full-source C519 cell"
        )
    if not baseline_controls and not (
        (active_w, active_h) == (40, 24)
        and curve_gamma == (2, 2.2)
        and film_type == 1
    ):
        fail("exact output-control differential requires the proven 40x24 C519 cell")
    if usm_mode is not None and not (
        (active_w, active_h) == (40, 24)
        and curve_gamma == (2, 2.2)
        and film_type == 1
        and baseline_controls
        and not any((
            has_apply_sliders,
            has_apply_curves,
            has_apply_histogram,
            has_apply_cc,
            has_contrast,
            has_brightness,
            has_endpoints,
            has_saturation,
            has_lightness,
            has_color_corr,
            has_auto_shadow,
            has_auto_highlight,
            has_dot_color,
            has_ev,
            has_gradations,
            has_histogram,
        ))
    ):
        fail("exact USM differential requires the proven plain 40x24 C519 cell")
    if has_inert_c519 and not (
        (active_w, active_h) == (40, 24)
        and curve_gamma == (2, 2.2)
        and film_type == 1
        and baseline_controls
        and usm_mode is None
        and not any((
            has_apply_sliders,
            has_apply_curves,
            has_apply_histogram,
            has_apply_cc,
            has_contrast,
            has_brightness,
            has_endpoints,
            has_saturation,
            has_lightness,
            has_color_corr,
            has_auto_shadow,
            has_auto_highlight,
            has_dot_color,
            has_ev,
            has_gradations,
            has_histogram,
        ))
    ):
        fail("exact dust/profile/noise spelling requires the proven plain 40x24 C519 cell")
    if has_apply_sliders and not (
        (active_w, active_h) == (40, 24)
        and curve_gamma == (2, 2.2)
        and film_type == 1
        and baseline_controls
        and not has_gradations
        and not has_endpoints
        and not has_saturation
        and not has_color_corr
        and not has_histogram
    ):
        fail("exact ApplySliders policy requires the proven 40x24 C519 cell")
    if has_gradation_sliders and not (
        has_apply_sliders
        and apply_sliders is True
        and (active_w, active_h) == (40, 24)
        and curve_gamma == (2, 2.2)
        and film_type == 1
        and baseline_controls
        and usm_mode is None
        and not has_inert_c519
        and not has_color_noise
        and not any((
            has_apply_curves,
            has_apply_histogram,
            has_apply_cc,
            has_contrast,
            has_brightness,
            has_endpoints,
            has_saturation,
            has_lightness,
            has_color_corr,
            has_auto_shadow,
            has_auto_highlight,
            has_dot_color,
            has_ev,
            has_color_temperature,
            has_tint,
            has_gradations,
            has_histogram,
        ))
    ):
        fail(
            "exact GradationSliders metadata requires the proven isolated "
            "40x24 C519 cell"
        )
    if (has_contrast or has_brightness) and not (
        (active_w, active_h) == (40, 24)
        and curve_gamma == (2, 2.2)
        and film_type == 1
        and baseline_controls
        and not has_apply_sliders
        and not has_gradations
        and not has_endpoints
        and not has_saturation
        and not has_color_corr
        and not has_histogram
        and not has_lightness
    ):
        fail("exact Contrast/Brightness differential requires the proven 40x24 C519 cell")
    if gradations_signature == _PORTRA_160_NC_GRADATIONS and not (
        (active_w, active_h) == (40, 24)
        and curve_gamma == (2, 2.2)
        and film_type == 1
        and baseline_controls
    ):
        fail("exact Portra Gradations renderer requires the proven 40x24 C519 cell")
    if has_apply_curves and not (
        has_gradations
        and (active_w, active_h) == (40, 24)
        and curve_gamma == (2, 2.2)
        and film_type == 1
        and baseline_controls
        and not has_endpoints
        and not has_saturation
        and not has_color_corr
        and not has_histogram
        and not has_lightness
    ):
        fail("exact ApplyCurves=False policy requires the proven Gradations cell")
    if has_endpoints and not (
        (active_w, active_h) == (40, 24)
        and curve_gamma == (2, 2.2)
        and film_type == 1
        and baseline_controls
        and not has_gradations
    ):
        fail("exact EndPoints differential requires the proven 40x24 C519 cell")
    if has_saturation and not (
        (active_w, active_h) == (40, 24)
        and curve_gamma == (2, 2.2)
        and film_type == 1
        and baseline_controls
        and not has_gradations
        and not has_endpoints
        and not has_color_corr
        and not has_histogram
        and not has_lightness
    ):
        fail("exact Saturation differential requires the proven 40x24 C519 cell")
    if has_color_corr and not (
        (active_w, active_h) == (40, 24)
        and curve_gamma == (2, 2.2)
        and film_type == 1
        and baseline_controls
        and not has_gradations
        and not has_endpoints
        and not has_saturation
        and not has_histogram
        and not has_lightness
    ):
        fail("exact ColorCorr differential requires the proven 40x24 C519 cell")
    if has_apply_cc and not (
        has_color_corr
        and (active_w, active_h) == (40, 24)
        and curve_gamma == (2, 2.2)
        and film_type == 1
        and baseline_controls
        and not has_gradations
        and not has_endpoints
        and not has_saturation
        and not has_histogram
        and not has_lightness
    ):
        fail("exact ApplyCC=False policy requires the proven ColorCorr cell")
    if has_histogram and not (
        (active_w, active_h) == (40, 24)
        and (
            proven_histogram_cell
            or disabled_histogram_cell
        )
        and film_type == 1
        and baseline_controls
        and not has_gradations
        and not has_endpoints
        and not has_saturation
        and not has_color_corr
        and not has_lightness
    ):
        fail("exact histogram differential requires the proven 40x24 C519 cell")
    if has_apply_histogram and not (
        (active_w, active_h) == (40, 24)
        and (
            (not has_histogram and curve_gamma == (2, 2.2))
            or disabled_histogram_cell
        )
        and film_type == 1
        and baseline_controls
        and not has_gradations
        and not has_endpoints
        and not has_saturation
        and not has_color_corr
        and not has_lightness
    ):
        fail("exact ApplyHistogram=False policy requires the proven histogram cell")
    if has_remove_cast and not (
        (active_w, active_h) == (40, 24)
        and curve_gamma == (2, 2.2)
        and film_type == 1
        and baseline_controls
        and histogram_signature == _PORTRA_160_NC_HISTOGRAM
        and not has_apply_histogram
        and usm_mode is None
        and not has_inert_c519
        and not has_color_noise
        and not any((
            has_apply_sliders,
            has_gradation_sliders,
            has_apply_curves,
            has_apply_cc,
            has_contrast,
            has_brightness,
            has_endpoints,
            has_saturation,
            has_lightness,
            has_color_corr,
            has_auto_shadow,
            has_auto_highlight,
            has_dot_color,
            has_ev,
            has_color_temperature,
            has_tint,
            has_gradations,
        ))
    ):
        fail(
            "exact RemoveCastShadow/RemoveCastHighlight metadata requires "
            "the proven stored-histogram 40x24 C519 cell"
        )
    if has_lightness and not (
        (active_w, active_h) == (40, 24)
        and curve_gamma == (2, 2.2)
        and film_type == 1
        and baseline_controls
        and not has_gradations
        and not has_endpoints
        and not has_saturation
        and not has_color_corr
        and not has_histogram
    ):
        fail("exact Lightness differential requires the proven 40x24 C519 cell")
    # Native AutoLevels-off captures prove only these isolated source spellings;
    # they do not alter the selected plain Gamma table in that execution cell.
    if (has_auto_shadow or has_auto_highlight) and not (
        has_auto_shadow != has_auto_highlight
        and (active_w, active_h) == (40, 24)
        and curve_gamma == (2, 2.2)
        and film_type == 1
        and baseline_controls
        and not any((
            has_apply_sliders,
            has_apply_curves,
            has_apply_histogram,
            has_apply_cc,
            has_contrast,
            has_brightness,
            has_endpoints,
            has_saturation,
            has_lightness,
            has_color_corr,
            has_gradations,
            has_histogram,
        ))
    ):
        fail(
            "exact AutoShadow/AutoHighlight spelling requires the proven "
            "AutoLevels-off 40x24 C519 cell"
        )
    if has_dot_color and not (
        (active_w, active_h) == (40, 24)
        and curve_gamma == (2, 2.2)
        and film_type == 1
        and baseline_controls
        and not any((
            has_apply_sliders,
            has_apply_curves,
            has_apply_histogram,
            has_apply_cc,
            has_contrast,
            has_brightness,
            has_endpoints,
            has_saturation,
            has_lightness,
            has_color_corr,
            has_auto_shadow,
            has_auto_highlight,
            has_gradations,
            has_histogram,
        ))
    ):
        fail("exact DotColor differential requires the proven 40x24 C519 cell")
    if has_ev and not (
        (active_w, active_h) == (40, 24)
        and curve_gamma == (2, 2.2)
        and film_type == 1
        and baseline_controls
        and not any((
            has_apply_sliders,
            has_apply_curves,
            has_apply_histogram,
            has_apply_cc,
            has_contrast,
            has_brightness,
            has_endpoints,
            has_saturation,
            has_lightness,
            has_color_corr,
            has_auto_shadow,
            has_auto_highlight,
            has_dot_color,
            has_gradations,
            has_histogram,
        ))
    ):
        fail("exact EV differential requires the proven plain 40x24 C519 cell")
    if (has_color_temperature or has_tint) and not (
        (active_w, active_h) == (40, 24)
        and curve_gamma == (2, 2.2)
        and film_type == 1
        and baseline_controls
        and usm_mode is None
        and not has_inert_c519
        and not any((
            has_apply_sliders,
            has_apply_curves,
            has_apply_histogram,
            has_apply_cc,
            has_contrast,
            has_brightness,
            has_endpoints,
            has_saturation,
            has_lightness,
            has_color_corr,
            has_auto_shadow,
            has_auto_highlight,
            has_dot_color,
            has_ev,
            has_gradations,
            has_histogram,
        ))
    ):
        fail(
            "exact ColorTemperature/Tint differential requires the proven plain "
            "40x24 C519 cell"
        )
    if has_color_noise and not (
        (active_w, active_h) == (40, 24)
        and curve_gamma == (2, 2.2)
        and film_type == 1
        and baseline_controls
        and usm_mode is None
        and not has_inert_c519
        and not any((
            has_apply_sliders,
            has_apply_curves,
            has_apply_histogram,
            has_apply_cc,
            has_contrast,
            has_brightness,
            has_endpoints,
            has_saturation,
            has_lightness,
            has_color_corr,
            has_auto_shadow,
            has_auto_highlight,
            has_dot_color,
            has_ev,
            has_color_temperature,
            has_tint,
            has_gradations,
            has_histogram,
        ))
    ):
        fail(
            "exact ColorNoiseRadius differential requires the proven plain "
            "40x24 C519 cell"
        )
    return geometry


def f32(value: float) -> float:
    """Round one operation result to native IEEE-754 binary32."""
    return struct.unpack("<f", struct.pack("<f", value))[0]


AP_RECIPROCAL = f32(1.0 / 10535.0)
def ap_filter(source: np.ndarray, phase0: int = 0) -> np.ndarray:
    """Exact 0x7057CB80 highlight repair, including float32 rounding."""
    result = np.asarray(source, dtype=np.uint16).copy()
    height, width = result.shape
    if height < 2 or width < 2:
        fail("AP filter needs at least a 2x2 sample plane")

    for y in range(height):
        armed = False
        alpha = 0.0
        for x in range(width):
            phase = (phase0 + (x & 1) - 2 * (y & 1)) & 3
            pixel = int(result[y, x])
            if phase in (0, 3):
                armed = pixel > 55000
                if armed:
                    alpha = f32((pixel - 55000) * AP_RECIPROCAL)
                continue
            if not armed or pixel == 65535:
                continue

            xm = 1 if x == 0 else x - 1
            xp = width - 2 if x == width - 1 else x + 1
            ym = 1 if y == 0 else y - 1
            yp = height - 2 if y == height - 1 else y + 1
            neighbors = [
                int(result[ym, xm]), int(result[yp, xm]),
                int(result[ym, xp]), int(result[yp, xp]),
            ]
            mean = f32(0.25 * sum(neighbors))
            limit = abs(f32(pixel - mean))
            kept = [value for value in neighbors if abs(f32(mean - value)) < limit]
            if kept:
                total = 0.0
                for value in kept:
                    total = f32(total + value)
                average = f32(total / len(kept))
            else:
                average = f32(pixel)

            output = f32((1.0 - alpha) * pixel + alpha * average)
            result[y, x] = 65535 if output >= 65535 else 0 if output <= 0 else int(output)
    return result


def rebuild_native_descriptor(
    full: np.ndarray,
    geometry: tuple[int, int, int, int, int, int],
    active_x: int = 0,
    active_y: int = 0,
    active_width: int | None = None,
    active_height: int | None = None,
) -> np.ndarray:
    """Rebuild and correct the native 16-pixel-halo descriptor from B4C3."""
    full_w, full_h, left, top, right, bottom = geometry
    active_right, active_bottom = full_w - right, full_h - bottom
    active_width = active_right - left if active_width is None else active_width
    active_height = active_bottom - top if active_height is None else active_height
    if not (0 <= active_x <= active_right - left - active_width
            and 0 <= active_y <= active_bottom - top - active_height):
        fail("requested B4C3 tile lies outside the active crop")
    # Native preserves the Bayer phase by processing odd active extents through
    # the next even boundary, then cropping the serialized image back down.
    active_width += active_width & 1
    active_height += active_height & 1
    descriptor = np.empty(
        (active_height + 32, active_width + 32), dtype=np.uint16,
    )
    # B4C3 is a read-only big-endian memmap. Keep this a view so bounded
    # render bands page from the source file instead of copying the full plane.
    flat = np.asarray(full).reshape(-1)
    source_x = np.arange(
        left + active_x - 16,
        left + active_x + active_width + 16,
        dtype=np.int64,
    )
    repair = source_x <= left
    source_x[repair] = left + 1 + ((source_x[repair] - left + 1) & 1)
    source_x_min = int(source_x.min())
    source_x_max = int(source_x.max())
    for output_y, y in enumerate(range(
        top + active_y - 16,
        top + active_y + active_height + 16,
    )):
        if y < top:
            source_y = top + ((y - top) & 1)
        elif y >= active_bottom:
            source_y = active_bottom - 2 + ((y - active_bottom) & 1)
        else:
            source_y = y
        # Native repairs the first same-phase sample from x+2 and extends that
        # two-sample pair leftward.  Its right halo keeps advancing through the
        # contiguous B4C3 allocation rather than clipping x.
        row_offset = source_y * full_w
        if (
            row_offset + source_x_min < 0
            or row_offset + source_x_max >= flat.size
        ):
            fail("B4C3 allocation is too small for the native descriptor halo")
        descriptor[output_y] = flat[row_offset + source_x]
    correct_pixel_plane([memoryview(row) for row in descriptor])
    return descriptor


def _rebuild_color_noise_descriptor(
    full: np.ndarray,
    geometry: tuple[int, int, int, int, int, int],
) -> np.ndarray:
    """Rebuild the captured 102x86 active color-noise descriptor from B4C3."""
    if geometry != (48, 32, 4, 4, 4, 4):
        fail("active color noise requires the proven 40x24 B4C3 cell")
    full_w, full_h, left, top, right, bottom = geometry
    active_bottom = full_h - bottom
    flat = np.asarray(full).reshape(-1)
    descriptor = np.empty((86, 102), dtype=np.uint16)
    # Native expands the active (4,4)-(44,28) owner to the aligned logical
    # rectangle (-28,-28)-(74,58).  Its asymmetric 32/30-pixel halo is then
    # rounded by the slot helper, not by the loader below.
    for output_y, y in enumerate(range(-28, 58)):
        if y < top:
            source_y = top + ((y - top) & 1)
        elif y >= active_bottom:
            source_y = active_bottom - 2 + ((y - active_bottom) & 1)
        else:
            source_y = y
        for output_x, x in enumerate(range(-28, 74)):
            source_x = left + (2 if (x - left) & 1 == 0 else 1) if x <= left else x
            source_index = source_y * full_w + source_x
            if not 0 <= source_index < flat.size:
                fail("B4C3 allocation is too small for the color-noise descriptor halo")
            descriptor[output_y, output_x] = flat[source_index]
    correct_pixel_plane([memoryview(row) for row in descriptor])
    return descriptor


def pavgw(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return ((a.astype(np.uint32) + b.astype(np.uint32) + 1) >> 1).astype(np.uint16)


def replay_prefilters(
    source: np.ndarray, width: int = WIDTH,
) -> tuple[np.ndarray, np.ndarray]:
    """Replay 0x70583040 and 0x70582C60."""
    source = np.asarray(source, dtype=np.uint16)[:, :width]
    height = source.shape[0]
    smooth = np.zeros((height, STRIDE), dtype=np.uint16)
    vertical = pavgw(pavgw(source[1:-1], source[:-2]), pavgw(source[1:-1], source[2:]))
    left = np.pad(vertical[:, :-1], ((0, 0), (1, 0)))
    right = np.pad(vertical[:, 1:], ((0, 0), (0, 1)))
    smooth[1:-1, :width] = pavgw(pavgw(vertical, left), pavgw(vertical, right))

    residual = np.zeros((height, STRIDE), dtype=np.int16)
    vertical = pavgw(smooth[1:-3, :width], smooth[3:-1, :width])
    left = np.pad(vertical[:, :-1], ((0, 0), (1, 0)))
    right = np.pad(vertical[:, 1:], ((0, 0), (0, 1)))
    estimate = pavgw(left, right) >> 1
    residual[2:-2, :width] = (
        (smooth[2:-2, :width] >> 1).astype(np.int32) - estimate.astype(np.int32)
    ).astype(np.int16)
    return smooth, residual


def fadd(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.add(a, b, dtype=np.float32)


def fsub(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.subtract(a, b, dtype=np.float32)


def fmul(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.multiply(a, b, dtype=np.float32)


def fdiv(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.divide(a, b, dtype=np.float32)


def fabsdiff(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return fsub(np.maximum(a, b), np.minimum(a, b))


def rcpps(value: np.ndarray) -> np.ndarray:
    source = np.asarray(value, dtype=np.float32)
    value = source.view(np.uint32)
    sign = value & np.uint32(0x80000000)
    exponent = (value >> np.uint32(23)) & np.uint32(0xFF)
    fraction = value & np.uint32(0x7FFFFF)
    denominator = np.uint32(4097) + np.uint32(2) * (fraction >> np.uint32(12))
    quotient = (
        np.uint32(1 << 25) + denominator // np.uint32(2)
    ) // denominator
    normal = (
        sign
        | ((np.uint32(253) - exponent) << np.uint32(23))
        | ((quotient - np.uint32(4096)) << np.uint32(11))
    )
    bits = np.where(exponent == 0, sign | np.uint32(0x7F800000), normal)
    bits = np.where(exponent >= 253, sign, bits)
    bits = np.where(
        exponent == 0xFF,
        np.where(
            fraction == 0,
            sign,
            sign | np.uint32(0x7F800000) | fraction | np.uint32(0x400000),
        ),
        bits,
    ).astype(np.uint32)
    result = bits.view(np.float32)
    return result[()] if result.ndim == 0 else result


def zero_safe_rcpps(value: np.float32) -> np.float32:
    value = np.asarray(value, dtype=np.float32)
    zero = value == np.float32(0)
    reciprocal = rcpps(fadd(value, zero.astype(np.float32)))
    return np.where(zero, np.float32(0), reciprocal).astype(np.float32)


def zero_safe_divide(numerator: np.float32, denominator: np.float32) -> np.float32:
    numerator = np.asarray(numerator, dtype=np.float32)
    denominator = np.asarray(denominator, dtype=np.float32)
    zero = denominator == np.float32(0)
    quotient = fdiv(numerator, fadd(denominator, zero.astype(np.float32)))
    return np.where(zero, np.float32(0), quotient).astype(np.float32)


def gradient_metric(t: float, u: float, center: float, d: float, b: float) -> np.float32:
    """Replay lanes of 0x7056E790."""
    t, u, center, d, b = (
        np.asarray(value, dtype=np.float32) for value in (t, u, center, d, b)
    )
    top_sum = fadd(center, t)
    top_inverse = zero_safe_rcpps(top_sum)
    top_ratio = fmul(fadd(u, u), top_inverse)
    top_gradient = fmul(fsub(np.maximum(t, center), np.minimum(t, center)), top_inverse)

    bottom_sum = fadd(b, center)
    bottom_inverse = zero_safe_rcpps(bottom_sum)
    bottom_ratio = fmul(fadd(d, d), bottom_inverse)
    bottom_gradient = fmul(
        fsub(np.maximum(b, center), np.minimum(b, center)), bottom_inverse,
    )

    middle_sum = fadd(d, u)
    center_ratio = zero_safe_divide(middle_sum, fadd(center, center))
    middle_gradient = zero_safe_divide(
        fsub(np.maximum(u, d), np.minimum(u, d)), middle_sum,
    )
    gradient_sum = fadd(fadd(middle_gradient, top_gradient), bottom_gradient)
    numerator = fmul(fsub(gradient_sum, middle_gradient), center_ratio)
    ratio_sum = fadd(fadd(center_ratio, top_ratio), bottom_ratio)
    numerator = fadd(numerator, fmul(fsub(gradient_sum, top_gradient), top_ratio))
    numerator = fadd(numerator, fmul(fsub(gradient_sum, bottom_gradient), bottom_ratio))
    high = zero_safe_divide(fadd(gradient_sum, gradient_sum), numerator)
    low = zero_safe_divide(np.float32(3), ratio_sum)
    return np.where(np.float32(0.05) < gradient_sum, high, low).astype(np.float32)


def replay_e790(
    source: np.ndarray, width: int = WIDTH,
) -> tuple[np.ndarray, np.ndarray]:
    """Replay 0x7056E790's compact horizontal and vertical metrics."""
    source = np.asarray(source, dtype=np.float32)
    height = source.shape[0]
    half_width = width // 2
    horizontal = np.zeros((height, STRIDE), dtype=np.float32)
    vertical = np.zeros((height, STRIDE), dtype=np.float32)
    odd = source[:, 1:width:2]
    even = source[:, :width:2]
    vertical[2:height - 2:2, :half_width] = gradient_metric(
        odd[0:height - 4:2], odd[1:height - 3:2], odd[2:height - 2:2],
        odd[3:height - 1:2], odd[4:height:2],
    )
    vertical[3:height - 2:2, :half_width] = gradient_metric(
        even[1:height - 3:2], even[2:height - 2:2], even[3:height - 1:2],
        even[4:height:2], even[5:height + 1:2],
    )

    padded = np.pad(source[:, :width], ((0, 0), (2, 2)))
    rows = padded[2:height - 2:2]
    horizontal[2:height - 2:2, :half_width] = gradient_metric(
        rows[:, 1:width:2], rows[:, 2:width + 1:2], rows[:, 3:width + 2:2],
        rows[:, 4:width + 3:2], rows[:, 5:width + 4:2],
    )
    rows = padded[3:height - 2:2]
    horizontal[3:height - 2:2, :half_width] = gradient_metric(
        rows[:, 0:width - 1:2], rows[:, 1:width:2], rows[:, 2:width + 1:2],
        rows[:, 3:width + 2:2], rows[:, 4:width + 3:2],
    )
    return horizontal, vertical


def _neighbor_clamp_scalar(
    source: np.ndarray, start: int, end: int, width: int,
) -> np.ndarray:
    """Scalar reference for 0x705721D0's eight-neighbor clamp."""
    source = np.asarray(source, dtype=np.float32)
    output = source.copy()
    for y in range(start + 1, end - 1):
        for x in range(1, width - 1):
            neighbors = np.concatenate((
                source[y - 1, x - 1:x + 2],
                source[y, (x - 1, x + 1)],
                source[y + 1, x - 1:x + 2],
            ))
            output[y, x] = np.minimum(
                np.maximum(source[y, x], np.min(neighbors)), np.max(neighbors),
            )
    return output


def neighbor_clamp(
    source: np.ndarray, start: int, end: int, width: int,
) -> np.ndarray:
    """Replay 0x705721D0's immutable-source eight-neighbor clamp."""
    source = np.asarray(source, dtype=np.float32)
    output = source.copy()
    if end - start <= 2 or width <= 2:
        return output

    center = source[start + 1:end - 1, 1:width - 1]
    neighbors = np.stack((
        source[start:end - 2, :width - 2],
        source[start:end - 2, 1:width - 1],
        source[start:end - 2, 2:width],
        source[start + 1:end - 1, :width - 2],
        source[start + 1:end - 1, 2:width],
        source[start + 2:end, :width - 2],
        source[start + 2:end, 1:width - 1],
        source[start + 2:end, 2:width],
    ), axis=-1)
    output[start + 1:end - 1, 1:width - 1] = np.minimum(
        np.maximum(center, np.min(neighbors, axis=-1)),
        np.max(neighbors, axis=-1),
    )
    return output


def replay_phase_conversion(
    a: np.ndarray, b: np.ndarray, c: np.ndarray, width: int = WIDTH,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Replay 0x7029FAC0 and slot0's 0x705721D0 neighbor clamp."""
    a = np.clip(a, np.float32(0), np.float32(65535))
    b = np.clip(b, np.float32(0), np.float32(65535))
    c = np.clip(c, np.float32(0), np.float32(65535))
    height = a.shape[0]
    region = np.s_[8:height - 8, 8:width - 8]
    denominator = fadd(fadd(fadd(fadd(np.float32(1), c[region]), a[region]), a[region]), b[region])
    scale = fmul(rcpps(denominator), np.float32(32767))
    first = np.zeros((height, STRIDE), dtype=np.float32)
    second = np.zeros((height, STRIDE), dtype=np.float32)
    luminance = np.zeros((height, STRIDE), dtype=np.float32)
    first[region] = fmul(fsub(c[region], a[region]), scale)
    second[region] = fmul(fsub(b[region], a[region]), scale)
    luminance[region] = fmul(denominator, np.float32(0.25))

    return neighbor_clamp(luminance, 8, height - 8, width), first, second


def _replay_directional_fill_scalar(
    gradient: np.ndarray,
    source: np.ndarray,
    packed_directions: np.ndarray,
    width: int = WIDTH,
) -> np.ndarray:
    """Scalar reference for 0x702A3450/0x702A3D00."""
    gradient = np.asarray(gradient, dtype=np.float32)
    source = np.asarray(source, dtype=np.float32)
    packed_directions = np.asarray(packed_directions, dtype=np.uint16)
    output = source.copy()
    offsets = ((-1, 0), (1, 0), (0, -1), (0, 1))  # N, S, W, E
    pairs = ((0, 1), (2, 3), (0, 1), (2, 3), (0, 3), (1, 3), (1, 2), (2, 0))
    reciprocals = np.array(
        (0, 0x3F800000, 0x3F000000, 0x3EAAAAAB, 0x3E800000,
         0x3E4CCCCD, 0x3E2AAAAB, 0x3E124924, 0x3E000000),
        dtype=np.uint32,
    ).view(np.float32)

    height = source.shape[0]
    targets = (
        ((y, x) for y in range(8, height - 8, 2) for x in range(9, width - 8, 2)),
        ((y, x) for y in range(9, height - 8, 2) for x in range(8, width - 8, 2)),
    )
    for parity_targets in targets:
        for y, x in parity_targets:
            center = gradient[y, x]
            neighbors = [gradient[y + dy, x + dx] for dy, dx in offsets]
            distances = [
                fadd(
                    np.float32(1),
                    fsub(np.maximum(center, neighbor), np.minimum(center, neighbor)),
                )
                for neighbor in neighbors
            ]
            candidates = []
            for first, second in pairs:
                denominator = fadd(
                    fadd(
                        fmul(distances[first], neighbors[second]),
                        fmul(distances[second], neighbors[first]),
                    ),
                    np.float32(1),
                )
                ratio = fdiv(center, denominator)
                candidates.append(fmul(
                    fadd(
                        fmul(distances[first], source[y + offsets[second][0], x + offsets[second][1]]),
                        fmul(distances[second], source[y + offsets[first][0], x + offsets[first][1]]),
                    ),
                    ratio,
                ))

            packed = int(packed_directions[y, x])
            mask, count = packed & 0xFF, packed >> 8
            if count != mask.bit_count() or not 1 <= count <= 8:
                fail("malformed CGradient direction mask")
            total = np.float32(0)
            for bit, candidate in enumerate(candidates):
                if mask & 1 << bit:
                    total = fadd(total, candidate)
            output[y, x] = fmul(total, reciprocals[count])
    return output


def replay_directional_fill(
    gradient: np.ndarray,
    source: np.ndarray,
    packed_directions: np.ndarray,
    width: int = WIDTH,
) -> np.ndarray:
    """Replay 0x702A3450/0x702A3D00 for one source plane."""
    gradient = np.asarray(gradient, dtype=np.float32)
    source = np.asarray(source, dtype=np.float32)
    packed_directions = np.asarray(packed_directions, dtype=np.uint16)
    output = source.copy()
    offsets = ((-1, 0), (1, 0), (0, -1), (0, 1))  # N, S, W, E
    pairs = (
        (0, 1), (2, 3), (0, 1), (2, 3),
        (0, 3), (1, 3), (1, 2), (2, 0),
    )
    reciprocals = np.array(
        (0, 0x3F800000, 0x3F000000, 0x3EAAAAAB, 0x3E800000,
         0x3E4CCCCD, 0x3E2AAAAB, 0x3E124924, 0x3E000000),
        dtype=np.uint32,
    ).view(np.float32)

    height = source.shape[0]
    for y_start, x_start in ((8, 9), (9, 8)):
        y = np.arange(y_start, height - 8, 2, dtype=np.intp)[:, None]
        x = np.arange(x_start, width - 8, 2, dtype=np.intp)[None, :]
        if not y.size or not x.size:
            continue

        center = gradient[y, x]
        neighbors = [
            gradient[y + dy, x + dx] for dy, dx in offsets
        ]
        values = [source[y + dy, x + dx] for dy, dx in offsets]
        distances = [
            fadd(
                np.float32(1),
                fsub(
                    np.maximum(center, neighbor),
                    np.minimum(center, neighbor),
                ),
            )
            for neighbor in neighbors
        ]
        candidates = []
        for first, second in pairs:
            denominator = fadd(
                fadd(
                    fmul(distances[first], neighbors[second]),
                    fmul(distances[second], neighbors[first]),
                ),
                np.float32(1),
            )
            ratio = fdiv(center, denominator)
            candidates.append(fmul(
                fadd(
                    fmul(distances[first], values[second]),
                    fmul(distances[second], values[first]),
                ),
                ratio,
            ))

        packed = packed_directions[y, x]
        mask, count = packed & np.uint16(0xFF), packed >> np.uint16(8)
        bit_count = np.zeros_like(count)
        for bit in range(8):
            bit_count += (mask >> np.uint16(bit)) & np.uint16(1)
        if np.any(count != bit_count) or np.any((count < 1) | (count > 8)):
            fail("malformed CGradient direction mask")

        total = np.zeros(center.shape, dtype=np.float32)
        for bit, candidate in enumerate(candidates):
            enabled = (mask & np.uint16(1 << bit)) != 0
            total = np.where(enabled, fadd(total, candidate), total)
        output[y, x] = fmul(total, reciprocals[count])
    return output


def _replay_diagonal_chroma_scalar(
    guide: np.ndarray,
    source: np.ndarray,
    packed_directions: np.ndarray,
    width: int = WIDTH,
) -> tuple[np.ndarray, np.ndarray]:
    """Replay 0x702AE330/0x702AE9D0 before the directional fill."""
    guide = np.asarray(guide, dtype=np.float32)
    source = np.asarray(source, dtype=np.float32)
    packed_directions = np.asarray(packed_directions, dtype=np.uint16)
    height = source.shape[0]
    first = np.zeros((height, STRIDE), dtype=np.float32)  # +F4
    second = np.zeros((height, STRIDE), dtype=np.float32)  # +EC
    guide_flat, source_flat = guide.reshape(-1), source.reshape(-1)
    offsets = (-STRIDE - 1, -STRIDE + 1, STRIDE + 1, STRIDE - 1)  # UL, UR, DR, DL
    pairs = ((0, 1), (1, 2), (2, 3), (3, 0), (1, 3), (0, 2), (1, 3), (0, 2))
    reciprocals = np.array(
        (0, 0x3F800000, 0x3F000000, 0x3EAAAAAB, 0x3E800000,
         0x3E4CCCCD, 0x3E2AAAAB, 0x3E124924, 0x3E000000),
        dtype=np.uint32,
    ).view(np.float32)

    def interpolate(y: int, x: int) -> np.float32:
        index = y * STRIDE + x
        center = guide_flat[index]
        neighbors = [guide_flat[index + offset] for offset in offsets]
        values = [source_flat[index + offset] for offset in offsets]
        weights = [
            fadd(
                np.float32(1),
                fsub(np.maximum(center, neighbor), np.minimum(center, neighbor)),
            )
            for neighbor in neighbors
        ]
        candidates = []
        for a, b in pairs:
            denominator = fadd(
                fadd(fmul(weights[a], neighbors[b]), fmul(weights[b], neighbors[a])),
                np.float32(1),
            )
            ratio = fdiv(center, denominator)
            candidates.append(fmul(
                ratio,
                fadd(fmul(weights[a], values[b]), fmul(weights[b], values[a])),
            ))
        packed = int(packed_directions[y, x])
        mask, count = packed & 0xFF, packed >> 8
        if count != mask.bit_count() or not 1 <= count <= 8:
            fail("malformed CGradient direction mask")
        total = np.float32(0)
        for bit, candidate in enumerate(candidates):
            if mask & 1 << bit:
                total = fadd(total, candidate)
        return fmul(total, reciprocals[count])

    for y in range(6, height - 6, 2):
        second[y, :width] = source[y, :width]
        for x in range(0, width, 2):
            first[y, x] = interpolate(y, x)
    for y in range(7, height - 6, 2):
        first[y, :width] = source[y, :width]
        for x in range(1, width, 2):
            second[y, x] = interpolate(y, x)
    return first, second


def replay_diagonal_chroma(
    guide: np.ndarray,
    source: np.ndarray,
    packed_directions: np.ndarray,
    width: int = WIDTH,
) -> tuple[np.ndarray, np.ndarray]:
    """Batch the scalar oracle's two independent parity domains."""
    guide = np.asarray(guide, dtype=np.float32)
    source = np.asarray(source, dtype=np.float32)
    packed_directions = np.asarray(packed_directions, dtype=np.uint16)
    height = source.shape[0]
    first = np.zeros((height, STRIDE), dtype=np.float32)
    second = np.zeros((height, STRIDE), dtype=np.float32)
    guide_flat = guide.reshape(-1)
    source_flat = source.reshape(-1)
    offsets = (
        -STRIDE - 1,
        -STRIDE + 1,
        STRIDE + 1,
        STRIDE - 1,
    )
    pairs = (
        (0, 1), (1, 2), (2, 3), (3, 0),
        (1, 3), (0, 2), (1, 3), (0, 2),
    )
    reciprocals = np.array(
        (
            0,
            0x3F800000,
            0x3F000000,
            0x3EAAAAAB,
            0x3E800000,
            0x3E4CCCCD,
            0x3E2AAAAB,
            0x3E124924,
            0x3E000000,
        ),
        dtype=np.uint32,
    ).view(np.float32)

    first_rows = slice(6, height - 6, 2)
    second_rows = slice(7, height - 6, 2)
    second[first_rows, :width] = source[first_rows, :width]
    first[second_rows, :width] = source[second_rows, :width]

    for y_start, x_start, output in (
        (6, 0, first),
        (7, 1, second),
    ):
        y = np.arange(y_start, height - 6, 2, dtype=np.intp)[:, None]
        x = np.arange(x_start, width, 2, dtype=np.intp)[None, :]
        if not y.size or not x.size:
            continue
        indices = y * STRIDE + x
        center = guide_flat[indices]
        neighbors = [guide_flat[indices + offset] for offset in offsets]
        values = [source_flat[indices + offset] for offset in offsets]
        weights = [
            fadd(
                np.float32(1),
                fsub(
                    np.maximum(center, neighbor),
                    np.minimum(center, neighbor),
                ),
            )
            for neighbor in neighbors
        ]
        candidates = []
        for a, b in pairs:
            denominator = fadd(
                fadd(
                    fmul(weights[a], neighbors[b]),
                    fmul(weights[b], neighbors[a]),
                ),
                np.float32(1),
            )
            ratio = fdiv(center, denominator)
            candidates.append(fmul(
                ratio,
                fadd(
                    fmul(weights[a], values[b]),
                    fmul(weights[b], values[a]),
                ),
            ))

        packed = packed_directions[y, x]
        mask = packed & np.uint16(0xFF)
        count = packed >> np.uint16(8)
        bit_count = np.zeros_like(count)
        for bit in range(8):
            bit_count += (mask >> np.uint16(bit)) & np.uint16(1)
        if np.any(count != bit_count) or np.any((count < 1) | (count > 8)):
            fail("malformed CGradient direction mask")

        total = np.zeros(center.shape, dtype=np.float32)
        for bit, candidate in enumerate(candidates):
            enabled = (mask & np.uint16(1 << bit)) != 0
            if np.any(enabled):
                total[enabled] = fadd(total[enabled], candidate[enabled])
        output[y, x] = fmul(total, reciprocals[count])
    return first, second


def replay_slot1_prefilter(
    source: np.ndarray, weighted: bool, width: int = WIDTH,
) -> np.ndarray:
    """Replay the interior written by 0x70582E10 or 0x70582AF0."""
    source = np.asarray(source, dtype=np.float32)
    height = source.shape[0]
    output = np.zeros((height, STRIDE), dtype=np.float32)
    up = source[8:height - 10, :width]
    center = source[9:height - 9, :width]
    down = source[10:height - 8, :width]
    if weighted:
        vertical = fadd(fadd(fadd(up, center), center), down)
    else:
        vertical = fsub(
            fsub(fadd(fadd(center, up), down), np.maximum(np.maximum(up, down), center)),
            np.minimum(np.minimum(up, down), center),
        )
    left, middle, right = vertical[:, :-2], vertical[:, 1:-1], vertical[:, 2:]
    if weighted:
        horizontal = np.multiply(
            fadd(fadd(fadd(middle, left), middle), right),
            np.float32(0.0625),
            dtype=np.float32,
        )
    else:
        horizontal = fsub(
            fsub(
                fadd(fadd(middle, left), right),
                np.maximum(np.maximum(left, right), middle),
            ),
            np.minimum(np.minimum(left, right), middle),
        )
    output[9:height - 9, 1:width - 1] = horizontal
    return output


def _replay_f470_pre_clamp(
    y_plane: np.ndarray,
    chroma0_plane: np.ndarray,
    chroma1_plane: np.ndarray,
    filtered_y: np.ndarray,
    filtered0: np.ndarray,
    filtered1: np.ndarray,
    directions: np.ndarray,
    width: int = WIDTH,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Replay 0x7056F470 before its two later 0x705721D0 clamps."""
    one, zero = np.float32(1), np.float32(0)
    height = y_plane.shape[0]
    core_end = min(width, STRIDE - 1)
    core = np.s_[10:height - 10, 8:core_end]
    y = y_plane[core]
    chroma0 = chroma0_plane[core]
    chroma1 = chroma1_plane[core]

    def candidate(dy: int, dx: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        y_minus = filtered_y[10 - dy:height - 10 - dy, 8 - dx:core_end - dx]
        y_plus = filtered_y[10 + dy:height - 10 + dy, 8 + dx:core_end + dx]
        c0_minus = filtered0[10 - dy:height - 10 - dy, 8 - dx:core_end - dx]
        c0_plus = filtered0[10 + dy:height - 10 + dy, 8 + dx:core_end + dx]
        c1_minus = filtered1[10 - dy:height - 10 - dy, 8 - dx:core_end - dx]
        c1_plus = filtered1[10 + dy:height - 10 + dy, 8 + dx:core_end + dx]
        pivot = fadd(y, one)
        gradient_minus = fadd(
            fadd(fadd(fabsdiff(chroma0, c0_minus), fabsdiff(pivot, y_minus)),
                 fabsdiff(chroma1, c1_minus)),
            one,
        )
        gradient_plus = fadd(
            fadd(fadd(fabsdiff(chroma0, c0_plus), fabsdiff(pivot, y_plus)),
                 fabsdiff(chroma1, c1_plus)),
            one,
        )
        reciprocal = rcpps(fadd(gradient_plus, gradient_minus))
        interpolated_y = fmul(
            fadd(fmul(gradient_plus, y_minus), fmul(gradient_minus, y_plus)), reciprocal,
        )
        interpolated0 = fmul(
            fadd(fmul(gradient_plus, c0_minus), fmul(gradient_minus, c0_plus)), reciprocal,
        )
        interpolated1 = fmul(
            fadd(fmul(gradient_plus, c1_minus), fmul(gradient_minus, c1_plus)), reciprocal,
        )
        alpha = fdiv(fabsdiff(pivot, interpolated_y), fadd(interpolated_y, pivot))
        alpha = np.minimum(fadd(alpha, alpha), one)
        candidate0 = fadd(fmul(fsub(one, alpha), chroma0), fmul(alpha, interpolated0))
        candidate1 = fadd(fmul(fsub(one, alpha), chroma1), fmul(alpha, interpolated1))
        return candidate0, candidate1, alpha

    axes = (candidate(0, 1), candidate(1, 0), candidate(1, 1), candidate(1, -1))
    candidates = tuple(axes[index] for index in (0, 1, 0, 1, 2, 3, 2, 3))
    direction = np.asarray(directions, dtype=np.uint16)[core]
    sums = [np.zeros(direction.shape, dtype=np.float32) for _ in range(3)]
    for bit, values in enumerate(candidates):
        selected = (direction & 1 << bit) != 0
        for index in range(3):
            sums[index] = fadd(sums[index], np.where(selected, values[index], zero))

    normalizers = np.array(
        (0x3F800000, 0x3F000000, 0x3EAAAAAB, 0x3E800000,
         0x3E4CCCCD, 0x3E2AAAAB, 0x3E124924, 0x3E000000),
        dtype=np.uint32,
    ).view(np.float32)
    direction_count = direction >> 8
    if np.any((direction_count < 1) | (direction_count > 8)):
        fail("malformed CGradient direction mask")
    normalizer = normalizers[direction_count - 1]
    guided0, guided1 = fmul(sums[0], normalizer), fmul(sums[1], normalizer)
    confidence = fmul(fmul(sums[2], normalizer), np.float32(16384))

    minimum_alpha = axes[0][2]
    for axis in axes[1:]:
        minimum_alpha = np.minimum(minimum_alpha, axis[2])
    fade = fmul(minimum_alpha, np.float32(1 / 16384))
    fade = fmul(fade, filtered_y[core])
    fade = np.minimum(np.maximum(fsub(one, fade), zero), one)
    guided0, guided1 = fmul(fade, guided0), fmul(fade, guided1)
    fallback0, fallback1 = filtered0[core], filtered1[core]
    use_fallback = fadd(np.abs(fallback0), np.abs(fallback1)) < fadd(
        np.abs(guided0), np.abs(guided1),
    )

    output0, output1 = chroma0_plane.copy(), chroma1_plane.copy()
    output_confidence = np.zeros_like(chroma0_plane)
    output0[core] = np.where(use_fallback, fallback0, guided0)
    output1[core] = np.where(use_fallback, fallback1, guided1)
    output_confidence[core] = confidence
    return output0, output1, output_confidence


def replay_f470(
    y_plane: np.ndarray,
    chroma0_plane: np.ndarray,
    chroma1_plane: np.ndarray,
    filtered_y: np.ndarray,
    filtered0: np.ndarray,
    filtered1: np.ndarray,
    directions: np.ndarray,
    width: int = WIDTH,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Replay 0x7056F470 and its two following 0x705721D0 clamps."""
    output0, output1, output_confidence = _replay_f470_pre_clamp(
        y_plane,
        chroma0_plane,
        chroma1_plane,
        filtered_y,
        filtered0,
        filtered1,
        directions,
        width,
    )
    height = np.asarray(y_plane).shape[0]
    return (
        neighbor_clamp(output0, 12, height - 12, width),
        neighbor_clamp(output1, 12, height - 12, width),
        output_confidence,
    )


def replay_f118(
    primary: np.ndarray, guide: np.ndarray, width: int = WIDTH,
) -> np.ndarray:
    """Replay 0x7056E610/0x7056E6D0's compact float rows."""
    primary = np.asarray(primary, dtype=np.float32)
    guide = np.asarray(guide, dtype=np.float32)
    height = primary.shape[0]
    half_width = width // 2
    output = np.zeros((height, STRIDE), dtype=np.float32)
    for y in range(3, height - 3):
        center = primary[y, :half_width]
        neighbor = (
            primary[y, 1:half_width + 1]
            if y & 1 else np.pad(primary[y, :half_width - 1], (1, 0))
        )
        above, below = guide[y - 1, :half_width], guide[y + 1, :half_width]
        total = fadd(fadd(fadd(center, above), neighbor), below)
        high = np.maximum(np.maximum(np.maximum(above, center), neighbor), below)
        low = np.minimum(np.minimum(np.minimum(above, center), neighbor), below)
        output[y, :half_width] = np.multiply(
            fsub(fsub(total, high), low), np.float32(0.5), dtype=np.float32,
        )
    return output


def wrap_i32(values: np.ndarray) -> np.ndarray:
    return values.astype(np.uint32).view(np.int32)


def trunc_div2(values: np.ndarray) -> np.ndarray:
    return np.where(values >= 0, values // 2, -((-values) // 2))


def convert_slot1_planes(
    luminance: np.ndarray, chroma0: np.ndarray, chroma1: np.ndarray,
    width: int = WIDTH,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Replay slot1's CVTPS2DQ/packing loops for rows 12..43."""
    values = [
        np.rint(np.asarray(value, dtype=np.float32)).astype(np.int64)
        for value in (luminance, chroma0, chroma1)
    ]
    height = luminance.shape[0]
    region = np.s_[12:height - 12, :width]
    y = np.zeros((height, STRIDE), dtype=np.uint16)
    y[region] = (
        np.clip(values[0][region] >> 1, 0, 32767) * 2
    ).astype(np.uint16)
    signed = []
    for value in values[1:]:
        plane = np.zeros((height, STRIDE), dtype=np.int16)
        plane[region] = np.clip(
            value[region], -32768, 32767,
        ).astype(np.int16)
        signed.append(plane)
    return y, signed[0], signed[1]


def planar_to_rgb(
    y_plane: np.ndarray, cr_plane: np.ndarray, cb_plane: np.ndarray,
    width: int = WIDTH, *, margin: int = 16,
) -> np.ndarray:
    """Replay 0x702EE81F..0x702EE909 for the active crop."""
    height = y_plane.shape[0]
    crop = np.s_[margin:height - margin, margin:width - margin]
    y = np.asarray(y_plane, dtype=np.uint16)[crop].astype(np.int64)
    cr = np.asarray(cr_plane, dtype=np.int16)[crop].astype(np.int64)
    cb = np.asarray(cb_plane, dtype=np.int16)[crop].astype(np.int64)
    half = y >> 1
    red = wrap_i32((3 * cr - cb + 0x8000) * half).astype(np.int64) >> 14
    blue = wrap_i32((3 * cb - cr + 0x8000) * half).astype(np.int64) >> 14
    green = trunc_div2(4 * y - red - blue)
    return np.stack((red, green, blue), axis=-1).clip(0, 65535).astype(np.uint16)


LUT0_SHA256 = "7fcc155dd18bac34dc0ccaa1298282e568cfa14c1aec1f9dd9624bcafe42f8b4"
FILM_CURVE_2_LUT0_SHA256 = "3a240ab6ed68539119cf1712028d21efa7ce81070faef5eb1dda935ff5734b2d"
FILMTYPE_2_GAMMA_2_2_RGB_LUT_SHA256 = (
    "92d443c1030d298f672d4fc07b87ded000e1921d5e7c243723addc2893d10c15"
)
_FILMTYPE_2_GAMMA_2_2_RGB_LUTS_B85 = (
    b"{Wp48S^xk9=GL@E0stWa8~^|S5YJf5;J^O`v0VTF08$MAmFb6wr>ja0DfhQ~9%>sq8r2T6kp>Pu>)JOc>ytNQk+4*)+A-N(U5>RBWH@;9Al1qy"
    b"roL`3mn~^P<jdo$Q6B!yShJ_FVFu|OgmCJ(n#sr|1MF&Iz9S`QP<Q?b+FXC9H2)uZD+=}-<tLqAVVi}Cmw({J&|H*2&l0+(06URLpim-n&{vTa"
    b"$LR>O-aMssQ?Mjvqhd`kkefAqH4a@}4HN(@3=P)wE$2sgEAH*<6s+2P7!p*kx><KcnK-mqw_*2GKY<4%t{6kXi=|+s;}qg|!*j-jrJUUJ<ouhO"
    b"OOwi%r>ghk-`zsgbVERM{`}()ei1=YTLs@1@OH)3F@sUxG@Gs?L~3<d1vyq`k_G_`qHCyZn!|kpmZK=w61?erQ_ti<Zk{A2Ama|iK&nOu?fdr6"
    b"K`VGiQpBF-sHMuQ<jy*9Za7?ENwIN4Wq7hSSw``EU5)wQUjiV_UphsD7lcR$8}Tq<&X2dE>r1i^U-C$;0A%aMhGU^k3hfVX(#^fR>e+6UPggiR"
    b"o4yasPJR-%SUldFJ$Hz@!T=v}4QVd32H;+y2jPZ`DLL*+2u%ttsW9mxeDV5U@|F5=aM%BEFyDA(d+T#+cT!uIo&e*EZ0Ww0EWyvpN^<E}_R3&{"
    b"+@|y9Z;zFklx-!u*XN>+5g9V9g7PYnA*5Xxz7g!3JH-mmKNOL731eus#q{F@mMKK+HUa$1qW>u;h~41+3O5J{0w3df#7~YaE@tzOjr!!m7bh`="
    b"sLX^V*R*~wtodh)NRw<s*3}+$oyxH|ekIWw;N*dJpK+*%P1R)ISHbhU%Ndz1RL;<&!==A%T3T@=Px6a4vOC94mljH|o<jctRUo&H;1lMcxh4E5"
    b"Pm;AlGeg^p_L%Qwaaw475>EMrcC4ouYCMsZ6z%SKx_;Ft!}0%|{|&-dLC4~zK}O!h-t}qHCCj#avHx8!Z|z*#__;{5d!~S^lw2_&-X}iCTOk_W"
    b"-;zU%+w`)(^AX&e){<B6wg{+G@643Zp%=jfnw9SH&J*#2Bop%0eifvlS{|ua0=O3+9J!-ER<lDa;H95-o)5h=LXtq3>;*~KNa;hyVYN!`sF0Co"
    b"XW6$onHpnBst8iK!fmB(*xSbNN}?7gZf2q==V>0^A!SluYEycr>JB4~9IJY(B`{5rg3Nv`?J=^)4heKyO)fc4i|n}pYDwI0$$NLOHYaQABbuYK"
    b"FC9lCJu{bPw|kLJ*r*edtpr7rse*@@lwgLY^<_AgF=dUxA$!269@(}25!b+mDl_yt%TvE;CW}kL28N@@693Yxu`2b{S=lk?`#d_~)6}u?G9h3g"
    b"tfE4qLNMAhIltG$%wIFnATnH&zeli<bq$BlJ+6y$9_S6!Dh4J_8RB6f0E^8Uy4S$+Do9pmU1nqc1MYAMln8Y^4L}i<)Hn^MDrhtNfp8KxNJewi"
    b"hyoA`dR2?u#|wmyJj`ty%5!dMx3D`GYoovSmmh0kp6mFxZ7UN`$mwxyap^}trV-aY4oby8BIJx#n<*+FZ+*kUDd8k$6ZUPUy6|64Bqz#@gDFzM"
    b"uWRc9ov~uxQCW4=io^bHWJuYsNLR#Yc0@er0k~TKc7wr2Qln_Nf;9<g7RXi(5%qo6w{^&WM`CM7ZW&`knl-+%U-%)M)4u>4X{v;!@t|DqHo7Q1"
    b"KB4tk*TM`IO!D(H%!SGuA;peOC4&q#IbkL|8EOBv((o}kjxmsUeo#L67;4xD&G)v%e|&9;%vQB|TsNdJp(zJ36~$PYf?WoO%b-)zhh4Z5NP7kU"
    b"Z}4AN<h!-%<#gdW$Y~$PTEmN~)oj8vu{gJ*-CTviUAlWkW+ye}yfXe)2C>KqS-$|4sQD8Sfb<qgc@J>asa?8jV&R=upir$!C2OZv000004!Q=Y"
    b"+H~$j00GSlfPe!4-WIYxvBYQl0ssI200dcD"
)


PORTRA_GRADATIONS_GAMMA_2_2_RGB_LUT_SHA256 = (
    "54989d3be2676138031b31e53b1096823e71dd2250d3415487929fee27af2b7e"
)
_PORTRA_GRADATIONS_GAMMA_2_2_RGB_LUTS_B85 = (
    b"{Wp48S^xk9=GL@E0stWa761SMbT8$j;J^PMzg++T0G{sI%3c}9g>(a@v18}?WSV1Kpy};}aEy)yap@3LR=gvOWsY`>4EsuSs%HW}vJLo94=xY~"
    b"Xqo{b!2N@wqqG|_6@*m$5>_UZZW2N+KFPW1>8L0XV(xN`sG}AUASLE7k`u(C-HgnU9KuK$6|ME5kM}q7X-k{$z^H80tP-xnVen`Z{ZxYAG8+1;"
    b"O39~y(EC<-4<e#3N1!ieISVsLXxp<DL`#JGWvRx&a>1t+rc=)JI3SF^f_n>^ThRE(WCwaj3W?+MWiNPo%0snXW_sJt3XM?}0q8U;^yAKh$*p}y"
    b"1dpk&TL#;Zg22+3P6#oRNo6m<R2N4&$51Du7w{9j@6{wu(&9u2ZISI0e|*aVotUY7DViO*W3i49{=k1uD)zcrtFAlQ(5dw7b4H-Hmu8NdA(+Fr"
    b"UlX?79MnGm^CsbfPut_RC*#N#CEy-&mlO@=HFZgX(krC{*DXiT%+#B1%5x)=Xv0y~YbHzt-8#R$GOgkQTNv*BA6R(aJzVbJYKEOhTG;~Jdu@N2"
    b"aprH^H6)eie+R6v`TQ1Q(`HI}U2N%db8MEN%dTA_t9?rWB2*`Mv*5D1O0q++h$PWT^N1}Kuz^`ps?<pc9~^v_tajfk=7HqDp%B#ia7GrNiaIUE"
    b"%K+OA%+Vs#_zc|O$9;Y|3S@-So}xReM_^-RG?5rP9}J!-u%P=OxfC>=8{nnZ#JL31OP6Xcg|xMy2Z~MGSzWjN*}W?g9FVN(ZXJ&Gf)dfP>z8iB"
    b"toSCoKgNCcT(!1ft=+>n4KK^_h#2xUEhg{)z#9*&NTXLE)2^$<y-k;&pg4STOx89gi7^gu>#7nfkn%9cvFSNxtXUtAKoGQ?j-7S7rflWR+j?lx"
    b"{#?;R!ejIl68j&bhUg~FRe5rVOImUcaVgi_>0VIy>{c&RULmRO@US#ABHAOkEqQ~oXA$f^4!?kHDjQqE8JE%>blcjmf7aCT@~zYBYh5oRl0pGb"
    b"n}p;_kr|H*wcr2}gw7fAYZTc{UDdastg#_QSISlkV#r~fFvM5$x+}wqr_I8ek$Ee4>XnfIwJ9%z+nRs;8I~iwpQEl|G7&4R)UcNZSja7~b#9@-"
    b"|I_2oVB|6h0GD`!*stdj-ZbHnX(jtapS{#diDAVI#&<5Ukyktb#_DTbxj-KqFdy*i{#coIdQ7;CypP)!fwTbSLXxM#BVy`qdk1xYB})mO!?qs;"
    b"Ux>cw=Wo*#tycF@`%7N9p|C0*@+s;sRho^ka#8nNfmVqGYow02gVoG=zz~rVJ^;jJX-LUsC$1$FjzVpA38mLwb+rIkmFai!UX~o6cFR5`1$T+a"
    b"q$D!=e+$y-L-N@)il!u=m=87)pCrrGGQ~(2+0)30MA?c!GTQ5cJ@gp#*6!wu#X=v5H$m0*ux7nUhaED<<6`qpO~-8nPEXMk6%Z(UWFhBtZ8ddS"
    b"Ea^|}1$|p4U!x20-#|B%dQ%2^USuDeea9wsiwR!!U8x%YWZ!Kt)LmVS{5a-|>)aOXMUBTQXV4UK`%bb|9gHky0^<Fjg6bgTQko#?B|h8(nBqgO"
    b"p7)}p*X))w;|$C4P{%5CoX7eilX{u!zq1f;M(8g_x1G5A7cQ=`>d1RY_HDK$L2D2<Hg;p<JA?VNhX9tkEl}Zrlcl3w3KGf-5nsnEE=JJjU7ziF"
    b"IqCGYH3Y$H?vvfP_1@6XxS~jOP3F*xfHco;;6ZFNAx0g+WgZ={2(AHZ_C2B1;`tuX(SB;6@0T(IrP>;VD_5cU6<YTMCmuzPEw@=HrqJ#@1oFUp"
    b"kEbN=PsTMiYIxblVI{?K30bPz&sB1z*n(Igqh;G2_AlFBh)(x`cG3N13&!8(5ldB*^#sglcX;;T5MnW)t71Tb3UCFpHd$oe6fh|a{XpMFwKT93"
    b";D!1dEP&(~?pe=7S@Pk%HOqdBl9P``j-^?Y!0a)5<<6kDX^3F;`Ne9I`!6X9naqN=T&{*fPCR=3ig2+Q?SLPI*Oo=Ae|VJ72#zcJ?HIX30Z>9M"
    b"FhZ&w0!ib&<zY5X5nNR*5j;29IF|LOukDKg^NDG$2Q_+ik_?6+R8wG@3TDS}n(VESsfr&H$4Ke%qBY@h8E}$U*`04H(t7<Z7k1x29)%utE6&ZV"
    b"ttFn?urMS~=Hz6y61!VHCGd+wxMb7nAwD*$*Z<1!w-&NlsyM1IJi35Bo)3`UFFA^xiPIwknUl{{vYOjfAiSx6y?4RZmR`96srw$&4~v&EeYc&t"
    b"5lU<iv&3j_m3|t*n4vm{wbq$s$FM2KVf<8Gx&{E^<l!(VUG%IiDk_y3AKk1MdAlSqn4k1(I%Bfd-Ee@vjQZ+YV^$dS>KAEKf`p`tNdB^{cyIzB"
    b"1~KM$7Z^GMG#`xJR>K#~pE0Ac0WqjXsVkcXlkXHzVkC|+gJBe3;|?`X0_|MGJdHIfcx)+^_tJ{u-)U~Q<PCU`WVph)C>8%Wj<~gytsPFFqSE$V"
    b"0~<7~rs6)2zm*1zABHptB3?yuk&%l3otv{B+qk>gZKIP@NcWgjQ)nUX-!a}igo6g8i)J<Jx~`1~FOFzij~Ieef(?irOHTF&8x<5}RtRcNb2e4N"
    b"daK4Lb4zvw4*Gn;Z{q)R<?ac5c#C8R9&Dx19<Mrue|jS?_WeBdTS&8Kk<g{BnHJDdu$``F)^HU{l`!2j^#T`4K-sLpjnDZT#KeTZiNV{GD{`l$"
    b"4mj6M5f^I|Fa4T)t-JfBXiM>6l;9e$>7PPRcrjN88l!66_FT-KG4-i1K#B7En~)Ill%x%p;*rbF>w0D~EGFk+F!VjXpb1uztxEl~cj;Iur~tek"
    b"1k`|lbUlMW3lL?APd2`L>fp-@MBl@gQjE`h>Cu&g$1CDd!zdDrQrxrucCrErwlKsgf~ChWVYHkA6YLl^+dsehH!0*_?U~-r=zMaWOse;LEo@05"
    b"2d+*P=FfsO1{8=#2!>h6pv7giw@t@f*zg`jj1n0=p&~|)hu~Hxed68B8l{XfY5$1nU*I(vHR#GIP+?mmTE+yE47Dy1U)RaUHW(jttN73bmaJ#!"
    b"pq<=5i9}}5J{k}Ob;DqGm)R1XK<ID(P-6n~%>vRjN;!|F%2`lPI#ODhL;GvAVkTJ*C<Nv(>6dw=xG=SpHF_W3NaYeFrNdgjI^@uHSJQd#*A{M?"
    b"L<M6I4*d1W13bI1&E1x-Fr6mRnTZe=bKTVnwsP|rhgPlvfrYk_g9WQhP}M;m)3tKvMj)LaK%vDi6s?wDAViFacC-?gRDD47nFNP~+ezNdrQfW~"
    b"e+bYBXBCQIo-(v5>G5Ch*1XGVG`$eMp5_u5!s{h6jVQccaR!J~KZj}}+OCMa5n}W!XkKc3Wo(t&VbJ$N*~unG_))gLiYZR631o?G?mDFHcaR^t"
    b"Y^Aw+e9;Nn%^pVjNntkLXZ<_C)&o5k^cWiuc6?WO#7y`oF%M-}Hq4F0|2C}`azM4{-6{Jl)5)pcTdaEVT%lPf`D<+}AWhFDyf2uD^7$)KX&V<w"
    b"Y%6t(M>HCY<@WkwBE<fH5$zeTL<D220>?<4_$eiJ_FI>E+eZ=N^JHeKwL*2u_~X%{38L5@!E?~{^dR4et0-dPbg<waBP)fNw*>Af#BYJbvy16G"
    b"*wKs;2FUBR!PyyS4k&pR$!Q3_2?R@k#d#94q%B@flp^}FvNg2`G9kR}{!Aul_;Ap<pUFtry;#ROPOI5Z3%9RTVI_zkjV8h~CG5RK^5gu75ApZ5"
    b"Hum7zEcoa^cl2}i^n=5RiyT{76~q`uZ0FAB6dL$AusjsRd<}-GHsLfxQ%OIEQHWf&=F3mjR1?Vt5LRPxl29Ic|F7OvE4>hs7z+;llDL7T?$RuA"
    b"{FkbZGc$pD-jbqK?^Eg|7$yk=U@a5K$2uW|pu1PNliHWDNAN4%!pE=72R>l8`(us>%QHVXE(F-y7h370F)_mz+KH_L0N^OHs10gn?LZTiA0_f+"
    b"oATvgr2o|i%p7ShW5nT&{`9A`hFU>-C*D$DZ}ryHb7_7}lqJZ~rM=vru8M5tb$M2ga@M1iaz{JhtP9zIRN8h$AMbHtr%9YI{wD~Ui4-ilz8i~!"
    b"rQx;HdH6mpw;T;^da3HKZ_Z<N)CpTom~X~iE#;Wx>n{`r-qe2rNvTFcex2~mb|gRTzRU|F#CJO>!*r)X3W10IZ1##D@$2_vRsdyJzYeXT4w-o{"
    b"99MWT>YW!hsw%82aT7m0w0sEk#=9w6QeCl3Ec6AJc(d0QSF?k$7`P&ONkt`Rg)%)smRM)obysbMS>g3D4E%EBaMP;NL0{#Lj9z}17^UPauywq`"
    b"IDYZpnE+I!ncHFPz(10<+ZAWGuO$d&8Q13KxRno~3ap~o!;TS@pRBo|Ek|wJp^zZ(RBYmm%N(V0S@&?i8=3qQ!q<OdBXpI=^T*E@Q0nDtCaYGF"
    b"4WaN-xRYIvy}GFypmPfy59#IO>t$T0xdqgayoCV#C9vGcxR%8@YMTBW=t%ynKN$PSF&$L+gs34;3D0bf!Pf5x9m{DYNH5#D`^h(Cz!apog(p<-"
    b"P-<C@>GX>3jNKD+Ad_DhRV==_9-LK}y_N8nrou6Ma3=Cx$8|gTkG8@!sSRFvr(wei0yzF+8{P%u%A_1h&=7VR>Hs3<vhku=CsJnL7Sv5+X_lS2"
    b"ZDdLD06k(l%Cu(`>%5HTZ0nNWCYT;o==6LHL9dRJb01*i`k3c#Pc5{-7xb90x_uho)tqaGB(ozV_Y9w}x&;Z%NdaBq?OFe0k;;N1d<#mOsAaS^"
    b"6mMf?LYryM_@bIby63FJy;)NzMsd+#x?-Ud`!p%Pw>cT=@a+s@tVA(V|IcaRP~!fW&)Dry8g=}kf2^5~0|f(pVS;Q2vqF$5geM-UDf6wgmV3d9"
    b"|F3HU0P$b`Y&*bD=bh48fr+`&W;FuML|Xn&ypJZ#VL{iX4H+p{*NJXi2JbVzU^lx6E;uoSO4*@vC)$tVPg|IUo4B<UDW+Z$y`=sSu7YU_7@nn!"
    b"Aw`GK=823!R?_cU%O8<610z}E!6#MKPq@Xnrol=N(H4$&u=c|tpD^rQBc7^RJl(>09cMVo)+qX93<Ec-Waa0!$Iv+$fz3Ne&F~Y+g!;tdM5enI"
    b"U7S@6ZyAakI6U%O0Oz$o%?oHpLEO!_>#Oroz&ty_^V_cTr~^((N(tHFAenaDrZjP8zvId#t^G6UxP((;gbi5ugNk(;P5L>9>&L`3LC|r9rXb6o"
    b"m*a_k4&pE|t%M)tYNW=PdnKVYtCZ6NvtnW&_d>hs&m{{L?)@2>J9)u(XUDE59T`>dDn*7PGw0q-f=4K&Cp*&{HPG%2?(Mz-ScW{rME}mamHx?z"
    b"fS5>*^cxCrZ@lTnF_`2zx>6jG`VCnpBLA-rGHNb4S&~|Gk?GfiMS68QXuR-e@uu>P?YvnxL&h#ZL$n%sdMQqJ>ijMIN`@isx=Zv|+h`tE=Y65>"
    b";A_sH_ggC;3HlaxVr8Va(0okU_Ey|Fw9n3G1m!$?F$j-Udz*iVdC)F*gw;o=eu$9JbMXg}{Y~liGMKvR3~$Z5lUTQpxJXB5+Nf0sef}tdqxY-A"
    b"%R-ehL8n&??{GW&00ejSVWlG5m6@}5Mx0Zt>gpk<j00DXIH~dv;ULJxTmlxWHEQu9YECMJME{r>3h1*&i9l!PxDR$-aILA~=_IXz9Tjsh%4f4{"
    b"#`WYjVh4dqZ-O#f#v)$xLxl=|SF5?&)pBd&!h=y~qn=)>nZ<8cg1h|ij1wU56TDh?oDKB}ZOFMS(r6;Bn*1>Plw?x?u3(umYIJBRdE3tWC#U+&"
    b"iCRfx4E)VqX#jK+RcP6%2$|$*<}xRsMe0~!F+s!YUK0jpy?y$PrSC{~&ZpMp5>8(3kbo<J63jxPnjmImuyPWH9r(MHGM@8~?Qpaodj@G|DJw{L"
    b"QkgS2UyJUC-yI~#5fy!B&~fExN4yI5-7KsCkA9zye8PMv%Tc`0VFGO6z6wj7ExV>>5A(7bvO*!x$Jp+D(_jHs<!{Inkxy!am$eo-K_4D9uc>zg"
    b"n+O@?t9-~{<B6<Qq*|BOU7|+X3T;ZvH1vx`>-2lG^iT<7)9jAJ-H}uM0IX+Tmlx#%aq)Ax>G-!+W~wCG1djjpm8|urojdTO*s^rgae{(yg8dT_"
    b"=6@9>J<8EZOovKfL(f6w(gwGQ2=$J$!L=XNzqtuIUL?ghUhCZKa7Lud&Q=JiiB+1V5~9m2`Qv0fkM`a1N5?GDM?P$huNwWZgK6WCAd^>?1}@*v"
    b"llHa*fs#gP7T4J>1b)FNxKnJ)`pXt20aR$S_%ab;tyiUn1;8^FxjN`3Jz%a*N(_5U@Oxwf6irQr4t}Iuuzb1pfPPiP+*^Gs180oZiBH1io--Qv"
    b"euP(0F~B#<uN==@vk)h(VezzE8Sps5b8f~;DOIztTYx{6^*6#X`YB}b(aDeWX20zI>`xZ$+h11tiGAb!&j%WmSk!gotNuU)2eGPsy&wFb>}1^)"
    b"(I&0q3r4w!L_o&>TopMTo!qSBZA9!DJz)AGq31`mPujGz_Ir2M2m%HB3YW1Nf|EUy6)9xKO~ODjqzD#Ekh<En68d8*`$o9^YspL_G)Jx)dL^Yj"
    b"jxO9D5jceA#<*ogu7Y{5Btusqa3VzXj5F>11A3O?yaci%7!sB(8x^Qy^rRraunmtBdDwGxf4V?!m4p@ma_ZuI?VWl?CS>T%83T0!(v-Z7^Ku$v"
    b"YkZfscqgSg4d7rvQqnfOuT<33p<Xo1g0?$90xApx=0?v<t_7Xu5){RF)#}Z|R;&!JX1w-H<1b8Zk=dSR%QXR<{v%A~ovZW~+B_FDU7C`?9sl}0"
    b"uXbM%<CZ{@*?}XadcH_9u|zD(7C|p#2e*?yRME_kl^?ye)eUabBt>8BWeXtYz#NBtKr;}_IA1CcXR&VtbH6ncO`Xk0HuWiHEK>KoV6xU6MNA+x"
    b"kl0c^p=B^~`OO>9Gw?r5{>tHFZo5)|ULEjhrB3>Zi%@2iZKaVxe=UmO6vgE9nO2TWJ%ln$4Dn}Zjy-Fu@&!J@eYv-LqQflSq)O`$1y6&wMcf3f"
    b"H)OEZw>Th})+_1k!n00Gg{Wtde5dj$XD}SPFNxyC+;w1`=l?=%T~HDBIW||6O(5*nLv5^ms%~NtS%2cT3u-lD7%z947SZJ_i^BWS^p>cU{9ucK"
    b"b)3VE&>yn*jrP9iNWBcuJ>#VJh56yf7w2=_T=qkh55u{$9p2kZV#{;iaibCMB$M5?jMV>mc#Xr4sb%!gD27QxMV-@x=+A@x`|zp<h?*#t->${D"
    b"3#Mjuygqw>fR5lpMDKP5h!4xX%A2J7(Ue5ddV#u&J<)$O;<sVkS{8M#<z_M87)Yn4Q0WhL9sOq;Jl+X=>QDzf>^BIDG+i;J^!s_>=_8LL-2l1;"
    b"7#TfrPh)d@gw&U8O7Jr;4EpF`P@yAMBlIlEyV$Ss+Ju^g%(}ul`BQZK{qdz0NyMeE`^-*`99^N}+r&>}!S~jkx&t%!hB*aNEdBV(rIxt2NyGa7"
    b"xS4(~a@a4>#5<|P!>akA-cf?8%g_e<-k=X$L*4tdYc>>KQq%ITU}&YeJu+v0??n|bP`LlRs=NpEb7o777mi+gj^128O%hnVIbA5JN3{r-9h7UC"
    b"u7N~B)5pE6{OSp*J1<{Kyb(?Z!vMm+84MpttGKaGSUm1>2F3A#DNPr2wQ`(lD{t^c83yf?=#7V1vRgSyW*o@d)cor{GN%F>My(jy8MmHNMK=u^"
    b"9Ab*I$i8Q3iFsl!C($BrhW-X|Ipf6Qn&fhyUD-ETlIiWaHP{a*<IiuL2+xV?F-)(tog7D~ib;n_xsbN8?7<=$D7P8)hF@K>EoIk3$r6jvBzgqY"
    b"-hzhs1+F6MKo=L6?kLyYgNyhJ>R9H0GhcE;zM|khrQNJFwF7xl@zba3n$I2PZFHdoj(?~bwu%O#$mA1m@ZWSg%x5LN@wg`~4uyRLwt<S#8peP%"
    b"tbYu+8qLkMX-b3EI7;GW^p2rPz^y^=FxmC^1<I(Kg_7*YMlUXQ`Bl9`_0E!SS3mGd09}wH4%moPtKl)~zX<r;SJVQKelTJAk<^Ay|EYMcD*L~!"
    b"qJ6aY_}#9_4I!HwY6ffc+CMtG#2hLAaZYV4w-)1J5smf~f;Ab{Yu$A0b^0VnJZy=2feX=-Iet&`dbyp~r>y>TZ1$?@*?1Y0WJ#MU&AdXg->^@F"
    b"S(PQ*#H!o9`3SzzTl3DVX6LMRj#ql>z>gtAv{5RkKf3G)aqb7z!ubs>FTn{7d-EF&O*b~D#U06Qluc5Ic^V0OT?Ud)o+u>EdCsoO@lMtt+^^IZ"
    b"*lmbT;?SJRJMx6DWA-b^tJdnO*lfGtF`|Wqa=O%qC;8xAz*?n%dI>8Tc|(*iX(V#qAv&3OkDbuo!B}{S6qVMU=FkfNv9Ei@P&nutQUdO+^~CB<"
    b"Ac|cTu1PHIII7~jTCw1|c#9fsmTTJaCmyGoA<rqL083d2xHNZX3|=aSv1B_(P_3|hcHrVUTJ-Tw&8ZITaH;^~<|C#0CDrA>Bum;HpnbV{19s9*"
    b"xP0{NtsK1WlVPQ2-+g1~I!+_z7=GeWsd&WHxxBJ*>JwRbUK5_?eBKp%wrb9XNznvwl3Y-Y9qy&^<q)acNQCA{k^;A4fd-X{2j4#dN{X0DD^)n|"
    b"0!SYQwqKf8d%)RCA!Q6S=bgMjEYLpK89|81GvEI;TNFwcWIR^KCSRjHB5Xf{W!k`kqLp`5ZI!<uoST`x)tLV`^veXL&(eSNM3)(kT{@o0sm6Cd"
    b"QK7ySa{D_XxSn_}s|6ib(QU@&#*KbsC$7?hGpR(gkPCuL+NVHwp*@Wi%s1~NPC`$FVbY^gt_p4Bc5P0DAC8Y(Ki4|zi@6G{<WvDxJ6_ibUm@w7"
    b"=qlT#pk7;m73nFr{NPC@Isv?oxpQX8Vy+9*2p9#M2Jwzfb*Sv=?6rzgrESvf_$xVgYtYt{2}pvXUUwqOhA%Zj@z-@K!sgL%-fyxFk+0gO#Mn}t"
    b"da9q%yfJo-d46hy5dZ91J5y5+v|^9H+5echM1Hiq6{i@d)IF5SpdFN@L440^%-rkoYHI=)uK2d6IpO3x5XEX)p~_hz7rNIpONfV-K`RU{&F{R1"
    b"5!CUrc_R04j>WI#<EeQ3kw}rh0zFCy?-nyreYbr<Hhp_!OM5;hr7af23g&<VR7uMj%UJj1xh`T^&J{!UW??JK@GiR*FPT{}YsM21S|ViavYo4z"
    b"vsN!Q*XMF+c5b34dnxeFi~I3zc_aoPnSir98peTlWQqZWsho~H6h&?ee;`V>M8~Sl4Ko0}j+HK9qTyUV+vPI}@F(Y@scpsxkfiFEen)_A&5a5U"
    b";JBTg*aneX0irvTs-oCKbwt&Io?Dp_*=Qy;{a`&>)j5WcwcbJIGyUaCU7g4M35uPlOsQCg_#5dNIg)J-XGE6_T6M_13V4+uTz2AO&qoB7a&Tvx"
    b"aWbai0*bF8m>Qo>(T`FlhU9jis88U(0Yp7v(P^CnBy$;S8!m4N(_FzYMC@6kmP8YJLIfD91{O@Q75CIIjMq(>*d{y1{@NaZ0eh`3Pc~Y58mdXZ"
    b"pP;0{Rhz`A0BoFpLx;t{_OCynzZ#*Z9yYwoTd2$}KMyJyk&lj44zOL2fNs0D;DMvtEn;9dlhunRffn%a*7_^p+*cZFT4;Hfoz|TI8>L_H=cvOb"
    b"%RwE10`d;x|5?0AEE(D?VgV0+Ato^-4t#;<qPL59TIIG4bxFMVH-G`ZaLSO&Hmh5ofK&*}xSc9P_;mJ_&XqK-&iW0EBg89GqT-t-vwoW8Tzw_3"
    b"-o%uW=et~3-iOD2r4%;$e5t=Dg!gz{DD*es59DMdsZZ|ngNm9IVo@X)GG~pD@xjoLaSc7E1h{S|XLPD775C5g>^6%qs&XAYjiB;AP4YN&VlYw&"
    b"WjKRj%u8|0r_7uOInB5bZnxM8<{8w<wNJ#}N29ov@;07=OXdoM6o7l1!Q0$f4t5~{O&BU~Q%!kc1TRH~aAh~nyX18Bi3r8sl1ZhEHhuEI5BXp&"
    b"{!B9-KA|)0mCO@r`=72dWCs`bR-2NfToQGBHu?@q3rN~&+39e*c<lxa#$U~L@fRD)wp@mJ*<ajzrxj4k$%Ff=VDXCZ5Y>nr2k6zW$m?^pIxoF1"
    b"a>rMxJj<dp4P@9NRP*xqn>rcOk0|meS?;tPPlXI?Yv|KZ!PSQKtp7<CnVZ-R*1Qo)bpo<_D}k6kUD8FsEAAj*xUHnm7FnsVZ4BypiO-x!tZ<i2"
    b"dJCzK^kK!TpXuG$42Z!X2l>~<;ujDbHdcyPK_ZcuIrvR+2$nx}|A-Ytf5{zJlI9J;L~3c>l@0(Q`E$|sHj%YT13;o~BHZ3IsS%KdZ$L4y0~m<g"
    b">vCxFcMlW4O55gV2{0qi+sIyc2=FHz3S~v&`hU~`%Ik{Nd&hpQn~3&F7+K9~oOe6(PVf1==$yHM;@$h6vZKa#P*;1~<61p7P$<s&q2rl5@N6f1"
    b"Jq&-@s19#vrtY_@DhER*VZiA;Y^#ue2%sgk*+E4SP-kWUTHM>0#o{r`GSZ$i4XQ9}0hW5v5w1k#W9ScAfM|nOReKUd@y1Ia<aQAxt8>O1Z!}|<"
    b"!7d3vZ*b7BNEc}H_xNE>pnkC=|I^c91bzlSJnbocfp<s1!$fc5@ln5dQBVas8ddpqw{`{NtCb}uy{&9y+O~8(r**b?DlzV=J8l!Tk!a7F?q_YJ"
    b"BG)2htu7^<F$Pwz+VQ)R0q0|f^7H&0_y>AG2S#WH)ttKZMpXhC2Y6end?y&YcMH7(PC9~J2-m2^Q-AqMhB**X8va~uRw<y;9_NyYCsU}XOwb4x"
    b"W+WDy2M7xQ@UJ9z)_y#cy|L$^kj8BFv5BopX%Zl3KdrVX9MJ;h4W%0T1LPq$w{dbYDgXcg8mw!OrdK%D00G-UfPe!4u(y8svBYQl0ssI200dcD"
)


HISTOGRAM_EXPOSURE_GAMMA_2_2_RGB_LUT_SHA256 = (
    "0f5664218795c6215447f07554e77375431b5a09c4dd814fc16e395a4c669ee6"
)
HISTOGRAM_RGB_LUT_SHA256 = {
    (1.8, _COMBINED_GAMMA_1_8_HISTOGRAM): (
        "1db61f248f23715f152d884b564cec456e997cd9059237738ab8f0a98953aace"
    ),
    (2.2, _IDENTITY_HISTOGRAM): (
        "9f590679da58edf6fcfc2c7b130c181ac6001e275ebdf370292f3a992f5da743"
    ),
    (2.2, _GRAY_DIFFERENTIAL_HISTOGRAM): (
        "354e46ecdc70b9a2da1e8b9d52b8d5a9e59629951f7bfe7c0b264a11b68853a4"
    ),
    (2.2, _HIGHSHADOW_DIFFERENTIAL_HISTOGRAM): (
        "d4176045aba8bbfbd590a3bcf7b1b2f13cd11465869a330475b2800db1e4d37a"
    ),
    (2.2, _PORTRA_160_NC_HISTOGRAM): (
        HISTOGRAM_EXPOSURE_GAMMA_2_2_RGB_LUT_SHA256
    ),
}
# Parameters used by the two CNegativeCurve objects that remain active between
# the standard Gamma child and the Gray child.  These are the exact float32
# values selected by the proven FilmType-1 profile; older rounded values in the
# research notes do not reproduce the native table.
_C519_GLOBAL_NEGATIVE_POINT = (158.7, 100.6)
_C519_CHANNEL_NEGATIVE_POINTS = (
    (107.5, 145.1),
    (139.9, 124.5),
    (146.7, 90.4),
)
_HISTOGRAM_EXPOSURE_GAMMA_2_2_RGB_LUTS_B85 = (
    b"{Wp48S^xk9=GL@E0stWa761SMbT8$j;J^P9^<4k}Z~g!OqqqM@K1daEIbl(_k|^e*h5P1!F!ErwK_Rl~NeDI$zGbdr*vznsFCbLkt%PiwyBZMk5="
    b">slH98A$ZnA`lTE<NyvBbnyp<FPm!^-<Bw=<~0<{&V$uutI>-d@J8Q+dc^rpl?h*rf%>s5;Z<#rQ2!vxEUTA)FicxeI!Ud|L|<L!!z-k0mdqg1|F"
    b"H{<jZ1S5;~vBbR1dHB*<xG)k4)+q=?S)8FQ4mKj;%7s@vDKq?p;tKPY$N5ZT*=VVgo9bChW?$X5!>(!~c?83w&pHeHfX-b7ImV5vK$?@r?;13|kO"
    b"oczMt+5x~L7FZ5Au6pcAhP~p?v`M)R+1Q4kom$d7esA(G^M#PRKlf{YFeobDUQI}ngF0J5Dr43EF1^C1oJ2I<h?du3Y&|KOU|CAOwE|ilen0Iih^"
    b"6c4NtiU|0?GNuQ%I{rQZ&*8|b(`;4u-c6h9C}26i4Q=^iEa)SQ&>u=bT52usgV*vZG5eQEiP^Q&R0C5sjR(!Zvy**cNu=u&=HR#4#d`@yU;P1Kbw"
    b"&;CpRzawjE)g&7h_;Q3K88NU9NyXR#-yZvq{)Doj86_0IB59IK!?kKN0?>ruACUqw?7b7&7zuk2?$KpC$|}+G2tN$ifM0UK1OBvn?krbc_rN1=Cd"
    b"3pI1AAGq-@2hDYrYU8&f{E%!nO+V$BbjugAt(B$lC;tY42O~az%mx!4i8_FL@Z#pAzOFigvsE%PuUuXt`|ogZVy#DP^o<tqYn6$}YO#F`6o@Sug2"
    b"T?X!7voH6<Y^?r}7!8h?ocA<ol&31l}cmpHMjnJTBt5UriVAmVD_WeX*IU8(0m}olBaA}Ae7Co(3`m42ecX(D7(1b*N_PGiD6Kg-dlnS)*WYrCuc"
    b"isOmB6HOeXy>JlSS}28y~J(`J)khS5U(tpLr;$TVo81)ruRdtNI$^t)PYpU^Ce#%gkdBgTVa7eHSK4}JeugtK&VNI;(G0Ftv<FqP;Ta`ch$sdvnv"
    b"PB+Mqtb_Pi($NyQnvJ!Xm>Q$1)xjN%QFKESxIrs8E5H$WmNK?`baPbZ8^!aS)P7aKQtpQnoPqqKLcvxkThfHNrvWwxhRHy1+fTl%Uj#U~hQ1%$)-"
    b"Uwge4qpdURI>CUTYXP4^VFIL&%pe3D$!hC(8r}WoB=q9{!iK`X#i#DDBxEgH@zX5odV%+jv3+K#%~Z~zM{d&$;iOxBEa#CA712u?12D)Uvak)Nr)"
    b"qaimCq&4wr`E<qMAii8_#stoO!I{AeTF=Q?);|RB%o6k6Q|fcBar|<#?4ILpZcf1G);O=$(#e#~O6<wz*5sb^frO<O=JdB1s?4@r~0lBaX!uS}y<"
    b"a_q8>S(tS}|hyBI?D2vtsv+u-mwit%J>QF~25m~?Sj$<MPoB%hS7r5DTS6BU2C#R54>f6$+^VFVrJMo2{Mr<wyze@iWsii!u%pg6@x7O^8g0Q1S2"
    b"pN$}ORDaM8U!P=j9KpIW$ncR-|8j1+<fo^VYYf{A<%r`LCr!DeUW`xV4qdU*EhU0TsE2IbBXGMXx;1d#HBOMYehovMgJafYW=g?ZDH=5ffpEQ=n$"
    b"Kb)+r!RG6W9_TR;>sq+bA(v#Zqh^lRS#UuJ_-2p3;U;tM!i`{EG0o`Lc}qw$`~uAI$KadhPg%}69GqB1_KhxY&hQRX%xv&*CBDSs^egudX0i+d}d"
    b"Kz{_&yq-0RLv`1gc>Tpoj9=c@o8NNkHai9JfgH_g;RK1Aj`EAc8<5N?ucu>KxTU;_S!Nc$DIsonAU%&Vqh$@M-m2-i(*gm_D_SELozs(Js}~3<yV"
    b"vUlvsfZ-w*g7w+;0`%2Mmo`G*GE1xW5d-G%B+f^4R`z{fUf%`o9Wqg}d267a<7EJddfRAe?W!L-oWn%l9N%1%S1T#Gee3HVGJNHBR$(6n<$lxl5A"
    b"rxQ6?PB;=>jWXL&P0!}ys`=pJzlWx!==8rG`6T1}NH*BKpN4eYb{7fW)g3zka>^joB+kKRBRK@E-`@^+PM|E(H45Men(|4Ph2oVA)Ki|U3A<e^&N"
    b"H6`oXi&P4bBz<kXPFwazZfO--^H=o3c{JRgAXY`h863qGotUt7e1KQ%3DAUxZC=@(^*K^4@5Cgf3EGS64b&era8L$n!}on`~%W_H!R}(icUl34fk"
    b"u`4>H<xPt&lwT0~hW@M~Pg+^o`0Q<`NXcrG6jMuLSSijAt6oV%jg`-7G0nU{9^CACgk6(iyb&Ca*LIQXRE*YfXru-HQ;f|Z=<V^)-=l>8)TcKOgG"
    b"M|LI)+UQu+H_zR<IU3IlrKZ-VeTOSmY0-(x5(-tbeh~boV6S(Kl2C2eKenNi;=U5Uea$?&gR@y}XI;DBUP8&vAaG8xH4vTsTlMd^hU1`tsp6>05@"
    b"2lGRCTy^!L~L+8L5qyq%Jq@4?6s~?Q<_UCLp!`o9(Z3d$yhP;)zjR(1TIq2{)uVG7X|m_)<Xq#BI}FNghT8L3TpNfWNSr`HuOi{y33J0>dGmES0H"
    b"h#2Dql92!Aw{H-j!5(UNK-NpsLJ1CKN6V=Hzwy8=^H?O&I(W6UPqIO8AfgF<HOXfP#aO%sV;4}k?Sk{fUL11g><YDi+0T7#5xE>O3I4XzFqE_q7i"
    b"=p=D8~eyq7;Eb;zOHZDH{eWKe7+ywyLPfsN3y-P#gM)7?!H3<rHh{e2BnNui7?YZD3Lt>YhrTYv&fY-QQC(V8Tt@Z8laZ#EFwDnrKs$*P#`4F-}|"
    b"f*Myz^8C{zuaE5obEqEVusvMI_Br8YO&b`s~%vuP!H7jJ|aExmXBbGS<G53P&PDZyJcNpkgoHyo1z)in*jeiLTI;H~2}$C9v11NE*M4Gf6Z<lq#S"
    b"%c5l`19~cgCZ?i@EYYr;;?PDHB}*$g-urM))7<l?qNXqR>LPET{+r(Q%BXGH0RypGXmxlo;)fD$HYkj!QSZKWJVY7^YT>R#nt@05a!sM5Kb4naMv"
    b"iX(n-Q!ZGRwgg72;5g`eLfY$oXIyiRhCZ9w2;b@!Wau{mMDqJ2fZ9t>{cz-x$Q+(>YR56W5Vj?7*9qVTEVBOy?UZ!y~|y`^>^t-1mUMiI3~)Nw&p"
    b"U;NxEa0=A$GW4dPsA_QJH2dRO8J}>JhfLelmFZ{UcHp3@CHu{cueU`bjm~YX?sdSmONG{<AXNAd5GTR@QhAq8<SX<R7ZW|K|$(B8+q1C<^UM}?WZ"
    b"h83m2lA(MaQoMs-IhG|ph(-N<Y2=|%lI1SbPh)ua;#;vaMtB>ln6>~#_<-_tWwLlsr6?wm3L`(>CRS!Mt+=;-8=dV>}Z1?S1vj*?3g#p@_F>3{VQ"
    b"_aL0y*bD#T#AZZE0QkPAsB=Ltqi{11UkWt8G_hdbkwq8aP3RF^nMEIU)jm4*W4vWn&I=AK_5U=~66WWch`$PO-RP<nFId%kT}1EkB9h}$JqMKY3l"
    b"UmlOYo2dO>9#sW}afsyHAkvD<IL%<@tTK4xli*RfE`X*p=eA|Dpzn}ZW)9{zSF9AAIXgJT2LbPNw$oQny0{7LYgBK#{JgHsMWO>6@2Km3XGvOx=Q"
    b"a7P$psQH6`A0`h&ozs0GzQPq!7I`1A6O^O33hTtu!z4c8{OgRDEc1*dI>*<Qq*k7q`ly1J}<Tsr!#Tr7p8}E9Yy(Et8KLD@Ho<^F9)V9l>nA$on#"
    b"C^daFEHoNh~-30b29LFSyHEE1u*fsce@q}c7rX0A>7x>Cf5|N)L>9466{3+~9M4y6t29c>l8#jd<d;Uaku}rT`v)Tij=Q}M?o5&R~LhX1Z8bF?!+"
    b"^jFe?5C4KH}QWL#@!d`S)D$Pj$7#*tU{3ub+WNQRpeEFXg_(X)ddNIOS9Ejl(2h(K~y$V{v(LMYSPURTz2p6<UTA`Br<XI4-5BCnp%HXoDNB8;T@"
    b"M^roj(&cqaxsx*jkAP-VkaA9A?^_hS^padKd6f3rL*7Y=vN^W&3@vS>IRC1>V8TlCfojO0wss(4~SOS>+KbbOepsXa9+TBrx`z^7%d8UJIN^{m&_"
    b"Q6Ebz7=L)+(`Qxzp7FE0m#k+^1O^C~_u>9l1D4n<0J5zg*8K}I_+aZ1`vDwGJg(m`^a91dHro3K=sM+z5-@yRv_eV9#cazW)V0%R6^9U>%hf(Wnq"
    b"u8#)maDj`UFo@>Zn%q+((Rya0NBiHE5%xxDaS|)A1@p1;FymtXbv%+=61Ir8t$qa6fAGMcxR)PwNu)TB3F09AJLZ?HfucyYfq#b&`@OsU+|&MZ5b"
    b"%9C#JLhn(8O3;5mHuJ=_i$@)}0a4f7r$9fwKEL25AylXC;(;kbYeM4R=O>vwz0>qU93k1PamtVl)hS1+qg8n+hGA@4q;X(2Hms28Ed~p9dd_IY<C"
    b"=jCu#3EuocDoYrMXkRZzh+VI1@Wxx5VSj;$34XOG+$r37v6Be?Bf-Jb(ymFv&_Y7_F~C%>kq3NFjlO`&Qu8mzwA-jDmYH%4?0vX_PS=lA-fcf3CL"
    b"2x`YI;ftJt(g<?yhcH+^?$Z0`%omWEr>8cVbvXEYC9CxpYJ8vWMn78d9)Fg3Hbm|szw7Dr)Q%e1^~2)oR+@-NX@hDrc2dEh#5qPc<9ix#!BxqGht"
    b"Ru0gs!4<&H*m$P#Gz1jhVPb`DwU0fiXt%}$$4#D}PlWIQ9}95a$eEq2SNIn-@PDxJW~L|V-8tD|t>+4$9CZx<Cv(xh(Lqw5wARs02gtZ(L=5~|GN"
    b"o)d#AgC0zzvTjSJ}xRaB35Y**3WgV2ouG<+Iv{@dEK5yezaS`Qr8RUNAO$VjzN+8gAstS<xXY^}x5T&bP&o7vG{qcm%`&k4PI0Py}+a$8M_@q5;&"
    b"_0}9n^K`ilW%>XR^25BNe1f$mli927omiDQ6wy?q%J3BL;Yw={52SJsZIfwMT9AF8Uyt!gM<;bSOZ=giTUnVeE>Qn-K4aTkFAm?2HH+xHrAc$hxo"
    b"EIm-?O?=uuHxD!SA%njF*L0Lc}*M2#`Bp<|3#4i!LSGvM5oLSbtv|hrLkWZkEzw%J?;d^mRF1ywwmfPZfn79BX8PI2fhCnud59=ItSI?2PmexgcY"
    b"Xv@#dsnmEBJ3N^?=K%)x=)pg9;dy(IO2;c_JH>8&0e`52Dk^03y~V9xOG#A(%Y8X%`d5zKr25i!_2B&<~Vl$sY6NtZsw@j?!x1)=>O&dO1)(lVE>"
    b"L;Yi7?$D+o!sB9=0*AaUc#N0<LN!kvNqlZNl92y@r?*DB1s<*UNgSS;WyrU@!ftHb{58yU0U3Bwz=V3rSWq1HAW7OByKT4I>|VX>@pj@RqW=EtMV"
    b"UY6hr@tL@|}>v2O~}FGaz#DW!hYv8sX)(Mdm>LEo?fLMRv~vr7)hG$lQx9;vYy>gQ`$!x>DkTF-HV(JHiG6e?js}aEhiLwT)x@qT=0upvvnqQQr%"
    b"frNw|C0*B)Q$h&EaF^uS>N}Q-0L+_vA;qHWJ=mOm)doO5rxJqp7{em()b?qo(r<heZ`_vER$xWYti#q(QAeI{<7`EzoSaS999wXsYvxcSh5HLL?Y"
    b"Wu5s2@{!@!}P>-GLQn+>0nb06BSN5D&Cc9cP7UY?^O8>A<DmskTJ2Ii!3r+7jRzbJq#9<f1emY`H@j)&Em_{;JywX;Jl2WZk+0==<h+z(FgBfI2a"
    b"nPqr?gr6(O@0<eROTjHE=0Xvj&!sNzN=`*hQ{SY_Idl#2CNwWngd4&|FViyWSY)rM|m$OG=+7*puOh<U<0$04<PgB;Y)RNU8UY2LEUcb&pau$o+S"
    b"e_Y**@!okpb}Dz|T6^cr7FyI3=cOwqMioN7PWcque7c8d)I&M#1BiPGXgvmM#-!M1DQUP16rAVaT#JVq!Rw`&Z@t&TV^`#@*}D1PyOs%esgG~6UD"
    b")u1M?&Q;72PZra!t6b#+{F>Z#WGcy4wsEkyaM818-JS`Fmc-TP;*^s;Z6&2bVwB?BPYO0Ly1ic_4;cM=5awi86zxSZs_;ay<nHvEAHt`fTdux&<~"
    b"Tw|5y81>hSJmL3s$TzbjL9&RYCnbfeqg4DlusVsP9!(Eg;nzN$XZXTUF@T%h{1H^Gc?)f!^a9bZC4;nOKc)r3n6vS(Cf1b>Wnn}iM`{6jxNPerKn"
    b"vBasrxHG{hTz+SU1^tafe_5-9NFz2o)(^<@u$6Q&;UvG>jYV1fIN-x6UxwwW<jbf<%{7An7KV#jw{CH&T}P?TJq;4_0PzWSPjhtPSeAE)Cf0+yJ}"
    b"f$XPJm?YiiMm7daR$y^KPZ{xl0@FKV-p5s_4sMc;t99|)z;V*~rqkiB+ltn3-DtK`@h4dwGOUTV^Wqx^FgoB}#tUFKTZ_euiLj(B$<9I>63z*ntU"
    b"-*>P-w1!XZ5%@p&`dS7SGaB?f2TM%q91&hjB3I|M0cR2H0-GMIm=#7Vm`IL=Gg4#^{g9>YPqy>@Wedlt4k<B#3S&Qol2QoX73R%*)|xJD(0X}Lpr"
    b"sGf4FjQM*K|L5zfuGwCvL3LEx@ykW*CkSTkj9%dz0Azm|ysM%3N&h9vzrXy}7Tl$Gu9f#ieP98TxmT60qq<@lVl?_h2BhHG^NebWfj7V`eIBqqGc"
    b"Y4ruMZuto={PX`mIRMkC)Z-HR8J7-)>nhKJrs2iOC00000Tu<DNnS;eI00EIGfPe!4hKrxWvBYQl0ssI200dcD"
)


def _hf(value: str) -> float:
    return float.fromhex(value)


def decode_lut0(encoded: str | bytes) -> np.ndarray:
    """Decode the exact 2,060-byte xz / 2,575-char Base85 LUT payload."""
    packed = base64.b85decode(encoded)
    increments = np.frombuffer(lzma.decompress(packed), dtype=np.uint8)
    if increments.shape != (65536,):
        raise ValueError(f"bad LUT0 increment count: {increments.size}")
    lut = np.cumsum(increments, dtype=np.uint32).astype(np.uint16)
    digest = hashlib.sha256(lut.astype("<u2", copy=False).tobytes()).hexdigest()
    if digest != LUT0_SHA256:
        raise ValueError(f"bad LUT0 sha256: {digest}")
    return lut


def decode_film_curve_2_lut0() -> np.ndarray:
    """Decode the exact FilmCurve=2 correction LUT."""
    increments = np.frombuffer(
        lzma.decompress(base64.b85decode(_FILM_CURVE_2_LUT0_B85)), dtype="<u2",
    )
    if increments.shape != (65536,):
        raise ValueError(f"bad FilmCurve=2 LUT0 increment count: {increments.size}")
    expanded = np.cumsum(increments, dtype=np.uint32)
    if expanded[-1] > 65535:
        raise ValueError("bad FilmCurve=2 LUT0 range")
    lut = expanded.astype(np.uint16)
    digest = hashlib.sha256(lut.astype("<u2", copy=False).tobytes()).hexdigest()
    if digest != FILM_CURVE_2_LUT0_SHA256:
        raise ValueError(f"bad FilmCurve=2 LUT0 sha256: {digest}")
    return lut


def decode_rgb_luts(
    encoded: bytes, expected_sha256: str, *, signed_deltas: bool = False,
) -> np.ndarray:
    """Decode three exact 16,384-entry native serializer LUTs."""
    dtype = np.int8 if signed_deltas else np.uint8
    deltas = np.frombuffer(lzma.decompress(base64.b85decode(encoded)), dtype=dtype)
    if deltas.shape != (3 * 16384,):
        raise ValueError(f"bad RGB LUT delta count: {deltas.size}")
    expanded = 16383 - np.cumsum(
        deltas.reshape(3, 16384), axis=1, dtype=np.int32,
    )
    if expanded.min() < 0 or expanded.max() > 16383:
        raise ValueError("bad RGB LUT range")
    lut = expanded.astype(np.uint16)
    digest = hashlib.sha256(lut.astype("<u2", copy=False).tobytes()).hexdigest()
    if digest != expected_sha256:
        raise ValueError(f"bad RGB LUT sha256: {digest}")
    return lut


def decode_raw_rgb_luts(encoded: bytes, expected_sha256: str) -> np.ndarray:
    """Decode an exact captured serializer table without monotonicity assumptions."""
    lut = np.frombuffer(lzma.decompress(base64.b85decode(encoded)), dtype="<u2")
    if lut.shape != (3 * 16384,):
        raise ValueError(f"bad RGB LUT entry count: {lut.size}")
    lut = lut.reshape(3, 16384)
    digest = hashlib.sha256(lut.astype("<u2", copy=False).tobytes()).hexdigest()
    if digest != expected_sha256:
        raise ValueError(f"bad RGB LUT sha256: {digest}")
    return lut


def _correct_x5_949_simd(
    rgb16: np.ndarray, lut0: np.ndarray, *, calibration: tuple | None = None,
) -> np.ndarray:
    """Replay native SSE2 groups, optionally using a captured matrix/bounds/grid.

    The optional calibration is a research boundary. Selecting it from file
    metadata, and its scalar remainder, are not proven by this SIMD replay.
    """
    original_shape = rgb16.shape
    pixels = np.asarray(rgb16, dtype=np.uint16).reshape(-1, 3).astype(np.float32)
    if pixels.shape[0] % 4:
        raise ValueError("native SIMD correction requires a multiple of four RGB pixels")
    if np.asarray(lut0).shape != (65536,):
        raise ValueError("LUT0 must contain exactly 65536 uint16 entries")

    def f(value) -> np.ndarray:
        return np.asarray(value, dtype=np.float32)

    def add(a, b) -> np.ndarray:
        return np.add(a, b, dtype=np.float32)

    def sub(a, b) -> np.ndarray:
        return np.subtract(a, b, dtype=np.float32)

    def mul(a, b) -> np.ndarray:
        return np.multiply(a, b, dtype=np.float32)

    def div(a, b) -> np.ndarray:
        return np.divide(a, b, dtype=np.float32)

    red, green, blue = pixels.T
    one_third = struct.unpack("<f", bytes.fromhex("abaaaa3e"))[0]
    mean = mul(add(add(green, red), blue), f(one_third))
    spread = np.maximum(
        np.maximum(np.abs(sub(red, mean)), np.abs(sub(green, mean))),
        np.abs(sub(blue, mean)),
    )

    matrix = f([
        [_hf("0x1.e825ef3e40f7cp-5"), _hf("0x1.bd1982c6b9fb6p-1"), _hf("0x1.6b838eb96d7eep-4")],
        [_hf("-0x1.d491c21cb610cp-7"), _hf("-0x1.167cc8bdf46cdp-1"), _hf("0x1.5a37a6bed3e26p-1")],
        [_hf("0x1.37e7e1676de04p+0"), _hf("-0x1.f05b3c03efd75p-1"), _hf("-0x1.fd7e640c8396ep-3")],
    ])
    if calibration is not None:
        matrix, bounds, grid = calibration
        matrix, grid = f(matrix), f(grid)
        if (
            matrix.shape != (3, 3) or not np.all(np.isfinite(matrix))
            or len(bounds) != 5 or any(type(value) is not int for value in bounds)
        ):
            raise ValueError("invalid captured correction matrix or grid bounds")
        x0, x1, y0, y1, scale = bounds
        if (
            x1 <= x0 or y1 <= y0 or scale <= 0
            or grid.shape != (y1 - y0 + 1, x1 - x0 + 1, 2)
            or not np.all(np.isfinite(grid))
        ):
            raise ValueError("invalid captured correction grid")
    q0 = add(add(mul(green, matrix[0, 1]), mul(red, matrix[0, 0])), mul(blue, matrix[0, 2]))
    q1 = add(add(mul(green, matrix[1, 1]), mul(red, matrix[1, 0])), mul(blue, matrix[1, 2]))
    q2 = add(add(mul(green, matrix[2, 1]), mul(red, matrix[2, 0])), mul(blue, matrix[2, 2]))
    q0 = np.maximum(q0, f(1.0))

    threshold0 = _hf("0x1.1eb851eb851ecp-4")
    threshold1 = _hf("0x1.47ae147ae147bp-8")
    saturation = mul(
        div(spread, sub(mean, f(threshold1))),
        f(1.0 / (threshold0 - threshold1)),
    )
    saturation = np.where(
        spread < mul(mean, f(threshold0)), saturation, f(1.0),
    ).astype(np.float32)

    low = _hf("0x1.4500000000000p+9")
    high = _hf("0x1.e460000000000p+13")
    c0 = _hf("-0x1.19b49d629e004p-31")
    c1 = _hf("0x1.0a818ea4bbd9ep-16")
    c2 = _hf("0x1.c0f7e3b761e23p-1")
    c3 = _hf("0x1.65b9c9cb4e792p-10")
    curve = mul(mul(q0, q0), f(c0))
    curve = add(add(curve, mul(q0, f(c1))), f(c2))
    cap = np.where(
        q0 < f(low),
        mul(q0, f(c3)),
        np.where(q0 < f(high), curve, f(1.0)),
    ).astype(np.float32)
    saturation = np.minimum(saturation, cap)

    # Keep the native four-tap bilinear path. Algebraically replacing this
    # identity-coordinate grid changes float32 rounding on general inputs.
    if calibration is None:
        x0, x1, y0, y1, scale = -13, 54, -19, 35, 20
        grid = np.stack(
            np.meshgrid(
                np.arange(x0, x1 + 1, dtype="<f8"),
                np.arange(y0, y1 + 1, dtype="<f8"),
            ),
            axis=-1,
        ).astype(np.float32)
    ratio = div(f(scale), q0)
    u = np.minimum(np.maximum(sub(mul(ratio, q1), f(x0)), f(0)), f(x1 - x0 - 1))
    v = np.minimum(np.maximum(sub(mul(ratio, q2), f(y0)), f(0)), f(y1 - y0 - 1))
    iu, iv = np.trunc(u).astype(np.int32), np.trunc(v).astype(np.int32)
    fu, fv = sub(u, iu.astype(np.float32)), sub(v, iv.astype(np.float32))

    def interpolate(component: int) -> np.ndarray:
        top = add(
            mul(grid[iv, iu, component], sub(f(1.0), fu)),
            mul(grid[iv, iu + 1, component], fu),
        )
        bottom = add(
            mul(grid[iv + 1, iu, component], sub(f(1.0), fu)),
            mul(grid[iv + 1, iu + 1, component], fu),
        )
        return add(mul(top, sub(f(1.0), fv)), mul(bottom, fv))

    delta0 = mul(mul(interpolate(0), q0), saturation)
    delta1 = mul(mul(interpolate(1), q0), saturation)
    inverse_scale = f(1.0 / scale)
    coefficients = (
        (_hf("-0x1.f75104d551d69p-14"), _hf("0x1.66f9335d249e4p+0")),
        (_hf("-0x1.61ecd4aa10e02p-2"), _hf("-0x1.6dd052934acb0p-1")),
        (_hf("0x1.c56191148fda0p+0"), _hf("-0x1.3a92a30553261p-13")),
    )
    channels = []
    for delta0_coefficient, delta1_coefficient in coefficients:
        channel = add(
            add(
                mul(delta1, f(float(inverse_scale) * delta1_coefficient)),
                mul(delta0, f(float(inverse_scale) * delta0_coefficient)),
            ),
            q0,
        )
        channel = np.maximum(np.minimum(channel, f(65535.0)), f(0.0))
        channels.append(lut0[np.rint(channel).astype(np.int32)])
    return np.stack(channels, axis=1).reshape(original_shape)


def _correct_x5_949_scalar(rgb16: np.ndarray, lut0: np.ndarray) -> np.ndarray:
    """Replay 0x704FCFB0 for the final one to three RGB pixels."""
    source = np.asarray(rgb16, dtype=np.uint16).reshape(-1, 3)
    output = np.empty_like(source)

    # FPCW=0x027f gives this x87 path a 53-bit significand.  Keeping every
    # operation in a separate Python float expression therefore reproduces
    # its double-precision instruction boundaries on all supported hosts.
    def add(a: float, b: float) -> float:
        return float(a + b)

    def sub(a: float, b: float) -> float:
        return float(a - b)

    def mul(a: float, b: float) -> float:
        return float(a * b)

    def div(a: float, b: float) -> float:
        return float(a / b)

    matrix = (
        (_hf("0x1.e825ef3e40f7cp-5"), _hf("0x1.bd1982c6b9fb6p-1"), _hf("0x1.6b838eb96d7eep-4")),
        (_hf("-0x1.d491c21cb610cp-7"), _hf("-0x1.167cc8bdf46cdp-1"), _hf("0x1.5a37a6bed3e26p-1")),
        (_hf("0x1.37e7e1676de04p+0"), _hf("-0x1.f05b3c03efd75p-1"), _hf("-0x1.fd7e640c8396ep-3")),
    )
    threshold0 = _hf("0x1.1eb851eb851ecp-4")
    threshold1 = _hf("0x1.47ae147ae147bp-8")
    low = _hf("0x1.4500000000000p+9")
    high = _hf("0x1.e460000000000p+13")
    curve0 = _hf("-0x1.19b49d629e004p-31")
    curve1 = _hf("0x1.0a818ea4bbd9ep-16")
    curve2 = _hf("0x1.c0f7e3b761e23p-1")
    curve3 = _hf("0x1.65b9c9cb4e792p-10")
    x0, y0, scale = -13, -19, 20
    x_limit, y_limit = 66.0, 53.0
    inverse_scale = div(1.0, float(scale))
    coefficients = (
        (_hf("-0x1.f75104d551d69p-14"), _hf("0x1.66f9335d249e4p+0")),
        (_hf("-0x1.61ecd4aa10e02p-2"), _hf("-0x1.6dd052934acb0p-1")),
        (_hf("0x1.c56191148fda0p+0"), _hf("-0x1.3a92a30553261p-13")),
    )
    scaled_coefficients = tuple(
        (mul(inverse_scale, first), mul(inverse_scale, second))
        for first, second in coefficients
    )

    for pixel_index, pixel in enumerate(source):
        red, green, blue = (float(value) for value in pixel)
        mean = div(add(add(green, red), blue), 3.0)
        spread = max(
            abs(sub(red, mean)),
            abs(sub(green, mean)),
            abs(sub(blue, mean)),
        )
        q0, q1, q2 = (
            add(add(mul(green, row[1]), mul(red, row[0])), mul(blue, row[2]))
            for row in matrix
        )
        if q0 <= 0.0:
            output[pixel_index] = 0
            continue

        if spread < mul(mean, threshold0):
            saturation = div(
                sub(div(spread, mean), threshold1),
                sub(threshold0, threshold1),
            )
        else:
            saturation = 1.0
        if q0 < low:
            cap = mul(q0, curve3)
        elif q0 < high:
            cap = mul(curve0, q0)
            cap = mul(cap, q0)
            cap = add(cap, mul(curve1, q0))
            cap = add(cap, curve2)
        else:
            cap = 1.0
        saturation = max(0.0, min(saturation, cap))

        ratio = div(float(scale), q0)
        u = min(max(sub(mul(ratio, q1), float(x0)), 0.0), x_limit)
        v = min(max(sub(mul(ratio, q2), float(y0)), 0.0), y_limit)
        iu, iv = math.trunc(u), math.trunc(v)
        fu, fv = sub(u, float(iu)), sub(v, float(iv))

        def interpolate(component: int) -> float:
            corner00 = float((x0 + iu, y0 + iv)[component])
            corner10 = float((x0 + iu + 1, y0 + iv)[component])
            corner01 = float((x0 + iu, y0 + iv + 1)[component])
            corner11 = float((x0 + iu + 1, y0 + iv + 1)[component])
            bottom = add(mul(corner01, sub(1.0, fu)), mul(corner11, fu))
            bottom = mul(bottom, fv)
            top = add(mul(corner10, fu), mul(corner00, sub(1.0, fu)))
            top = mul(top, sub(1.0, fv))
            return add(top, bottom)

        delta0 = mul(interpolate(0), saturation)
        delta0 = mul(delta0, q0)
        delta1 = mul(interpolate(1), saturation)
        delta1 = mul(delta1, q0)
        for channel, (first, second) in enumerate(scaled_coefficients):
            value = mul(delta0, first)
            value = add(value, q0)
            value = add(value, mul(delta1, second))
            index = min(max(math.trunc(value), 0), 65535)
            output[pixel_index, channel] = lut0[index]
    return output.reshape(np.asarray(rgb16).shape)


def correct_x5_949(rgb16: np.ndarray, lut0: np.ndarray) -> np.ndarray:
    """Replay native mode-0 CRawColorCorrection and its scalar remainder."""
    source = np.asarray(rgb16, dtype=np.uint16)
    pixels = source.reshape(-1, 3)
    if np.asarray(lut0).shape != (65536,):
        raise ValueError("LUT0 must contain exactly 65536 uint16 entries")
    vector_count = pixels.shape[0] & ~3
    output = np.empty_like(pixels)
    if vector_count:
        output[:vector_count] = _correct_x5_949_simd(
            pixels[:vector_count], lut0,
        )
    if vector_count != pixels.shape[0]:
        output[vector_count:] = _correct_x5_949_scalar(
            pixels[vector_count:], lut0,
        )
    return output.reshape(source.shape)


def finish_demosaic(
    descriptor: np.ndarray,
    f0: np.ndarray,
    packed_directions: np.ndarray,
) -> np.ndarray:
    """Finish CGradient after the selector's F0/direction outputs."""
    descriptor = np.asarray(descriptor, dtype=np.uint16)
    f0 = np.asarray(f0, dtype=np.float32)
    packed_directions = np.asarray(packed_directions, dtype=np.uint16)
    height, width = descriptor.shape
    if f0.shape != (height, STRIDE):
        fail(f"selector F0 shape {f0.shape} != {(height, STRIDE)}")
    if packed_directions.shape != (height, STRIDE):
        fail(
            f"selector direction shape {packed_directions.shape} "
            f"!= {(height, STRIDE)}"
        )

    source = np.zeros((height, STRIDE), dtype=np.float32)
    source[:, :width] = np.maximum(descriptor, 1).astype(np.float32)
    diagonal0, diagonal1 = replay_diagonal_chroma(
        f0, source, packed_directions, width,
    )
    filled0 = replay_directional_fill(f0, diagonal0, packed_directions, width)
    filled1 = replay_directional_fill(f0, diagonal1, packed_directions, width)
    luminance, chroma0, chroma1 = replay_phase_conversion(
        f0, filled0, filled1, width,
    )
    filtered_y = replay_slot1_prefilter(luminance, True, width)
    filtered0 = replay_slot1_prefilter(chroma0, False, width)
    filtered1 = replay_slot1_prefilter(chroma1, False, width)
    chroma0, chroma1, _ = replay_f470(
        luminance,
        chroma0,
        chroma1,
        filtered_y,
        filtered0,
        filtered1,
        packed_directions,
        width,
    )
    return planar_to_rgb(
        *convert_slot1_planes(luminance, chroma0, chroma1, width), width
    )


@cache
def x5_949_lut0(film_curve: int = 4) -> np.ndarray:
    """Generate the selected hash-verified native raw correction LUT."""
    if film_curve in (0, 4):
        # The admitted FilmCurve=0 cell selects the same table as 4.
        lut = raw_lut(4)
        expected = LUT0_SHA256
    elif film_curve == 2:
        lut = raw_lut(2)
        expected = FILM_CURVE_2_LUT0_SHA256
    elif film_curve in (1, 3):
        lut = raw_lut(film_curve)
        expected = {
            1: "d79dcd674d326d0f337f09be49fd12292aaf8cad967c56badd560beecb31b1cc",
            3: "f11febec4df5ef24b516e376a2381df87289ba68b1d85d0b158b290b8a80619f",
        }[film_curve]
    else:
        raise ValueError(f"unsupported FilmCurve: {film_curve}")
    digest = hashlib.sha256(lut.astype("<u2", copy=False).tobytes()).hexdigest()
    if digest != expected:
        raise ValueError(f"generated FilmCurve {film_curve} differs from native reference: {digest}")
    lut.flags.writeable = False
    return lut


def correct_rgb16(
    rgb16: np.ndarray, film_curve: int = 4, *, rows_per_call: int | None = None,
) -> np.ndarray:
    """Apply the exact X5/949 correction, optionally preserving native row calls."""
    source = np.asarray(rgb16, dtype=np.uint16)
    lut0 = x5_949_lut0(film_curve)
    if rows_per_call is None:
        return correct_x5_949(source, lut0)
    if source.ndim != 3 or source.shape[2] != 3:
        raise ValueError("row-chunked correction requires an HxWx3 RGB array")
    if type(rows_per_call) is not int or rows_per_call <= 0:
        raise ValueError("rows_per_call must be a positive integer")
    output = np.empty_like(source)
    for start in range(0, source.shape[0], rows_per_call):
        stop = min(start + rows_per_call, source.shape[0])
        output[start:stop] = correct_x5_949(source[start:stop], lut0)
    return output


@cache
def _build_c519_portra_rgb_luts() -> np.ndarray:
    """Reconstruct the proven Portra master curve before negative shaping."""
    points = _PORTRA_160_NC_GRADATIONS[0]
    gradations = _c519_four_point_lut(
        tuple(point[0] for point in points), tuple(point[1] for point in points),
    )
    lookup = gradations[_c519_gamma_lut(2.2)[_c519_outer_negative_lut()]]
    global_negative = _c519_single_point_lut(*_C519_GLOBAL_NEGATIVE_POINT)
    result = np.stack([
        _c519_limit_rising_slope(
            _c519_single_point_lut(*point)[global_negative[lookup]]
        )
        for point in _C519_CHANNEL_NEGATIVE_POINTS
    ])
    digest = hashlib.sha256(result.astype("<u2", copy=False).tobytes()).hexdigest()
    if digest != PORTRA_GRADATIONS_GAMMA_2_2_RGB_LUT_SHA256:
        raise ValueError(f"generated Portra LUT differs from native reference: {digest}")
    result.flags.writeable = False
    return result


@cache
def _build_c519_histogram_rgb_luts(
    gamma: float,
    histogram: tuple[tuple[int, int, int, int], ...],
) -> np.ndarray:
    """Generate one native-proven Histogram/Gamma serializer table.

    Index zero in each four-value field is UI state; evaluation consumes RGB
    indices 1..3.  The inactive manager compensation leaves GrayOut at the
    truncated mean of the three RGB Gray values in all admitted captures.
    """
    expected_sha256 = HISTOGRAM_RGB_LUT_SHA256.get((gamma, histogram))
    if expected_sha256 is None:
        raise ValueError("unsupported Histogram/Gamma cell")

    shadow, gray, highlight = histogram
    gray_out = sum(gray[1:]) // 3
    outer_negative = _c519_outer_negative_lut()
    standard_gamma = _c519_gamma_lut(gamma)
    global_negative = _c519_single_point_lut(*_C519_GLOBAL_NEGATIVE_POINT)

    tables = []
    for channel, channel_point in enumerate(_C519_CHANNEL_NEGATIVE_POINTS):
        normalized = _c519_highshadow_input(
            outer_negative, shadow[channel + 1], highlight[channel + 1],
        )
        channel_negative = _c519_single_point_lut(*channel_point)
        downstream = channel_negative[global_negative]
        nested = downstream[standard_gamma[normalized]]
        gray_curve = _c519_single_point_lut(
            gray[channel + 1], gray_out,
        )
        tables.append(_c519_limit_rising_slope(gray_curve[nested]))

    result = np.stack(tables)
    digest = hashlib.sha256(
        result.astype("<u2", copy=False).tobytes()
    ).hexdigest()
    if digest != expected_sha256:
        raise ValueError(f"bad generated histogram RGB LUT sha256: {digest}")
    result.flags.writeable = False
    return result


def _c519_dot_color_output(
    child: np.ndarray,
    highshadow_source: np.ndarray,
    low_byte: int,
    high_byte: int,
) -> np.ndarray:
    """Apply CHighShadow's output endpoints for the default input range."""
    low = low_byte * 0x3FFF // 255
    high = high_byte * 0x3FFF // 255
    scale = np.float32((high - low) / 16383.0)
    result = _c519_truncate_u14(
        child.astype(np.float64) * np.float64(scale) + low
    )
    # 0x70267772 takes the endpoint-mode branch before evaluating the child.
    result[highshadow_source >= 0x3FFF] = high
    return result


@cache
def _build_c519_dot_color_rgb_luts(
    gamma: float,
    dot_color: tuple[int, ...],
) -> np.ndarray:
    """Generate the native-proven isolated DotColor serializer table."""
    expected_sha256 = DOT_COLOR_RGB_LUT_SHA256.get(dot_color)
    if gamma != 2.2 or expected_sha256 is None:
        raise ValueError("unsupported DotColor/Gamma cell")

    outer_negative = _c519_outer_negative_lut()
    standard_gamma = _c519_gamma_lut(gamma)
    global_negative = _c519_single_point_lut(*_C519_GLOBAL_NEGATIVE_POINT)
    normalized = _c519_highshadow_input(outer_negative, 0, 0x3FFF)

    tables = []
    for channel, channel_point in enumerate(_C519_CHANNEL_NEGATIVE_POINTS):
        channel_negative = _c519_single_point_lut(*channel_point)
        downstream = channel_negative[global_negative]
        nested = downstream[standard_gamma[normalized]]
        gray_curve = _c519_single_point_lut(128, 128)
        child = gray_curve[nested]
        mapped = _c519_dot_color_output(
            child,
            outer_negative,
            dot_color[channel + 1],
            dot_color[channel + 8],
        )
        tables.append(_c519_limit_rising_slope(mapped))

    result = np.stack(tables)
    digest = hashlib.sha256(
        result.astype("<u2", copy=False).tobytes()
    ).hexdigest()
    if digest != expected_sha256:
        raise ValueError(f"bad DotColor RGB LUT sha256: {digest}")
    result.flags.writeable = False
    return result


def _build_c519_histogram_exposure_rgb_luts() -> np.ndarray:
    """Compatibility wrapper for the original admitted Portra capture."""
    return _build_c519_histogram_rgb_luts(2.2, _PORTRA_160_NC_HISTOGRAM)


def _apply_c519_contrast_brightness(
    baseline: np.ndarray, contrast: int, brightness: int,
) -> np.ndarray:
    """Replay native CContrastCurve composition and final slope limiter."""
    key = (contrast, brightness)
    expected_sha256 = CONTRAST_BRIGHTNESS_RGB_LUT_SHA256.get(key)
    if expected_sha256 is None:
        raise ValueError(f"unsupported Contrast/Brightness: {key}")

    source = np.asarray(baseline, dtype=np.float64)
    low = source < 8192.0
    c = (contrast / 50.0) * 2.0
    b = brightness / 50.0
    s = b * 8192.0
    q = np.empty_like(source)
    q[low] = (
        (source[low] - 8192.0) * c * source[low]
    ) / 16384.0
    q[~low] = (
        (source[~low] - 8192.0) * c * (16384.0 - source[~low])
    ) / 16384.0
    bright = np.empty_like(source)
    if b > 0.0:
        bright[low] = s * (source[low] / 8192.0)
        bright[~low] = s
    else:
        bright[low] = s
        bright[~low] = s * ((16383.0 - source[~low]) / 8192.0)
    result = np.clip(np.trunc(source + q + bright), 0, 16383).astype(np.uint16)
    for table in result:
        for index in range(1, 16384):
            limit = int(table[index - 1]) + 64
            if table[index] > limit:
                table[index] = limit

    digest = hashlib.sha256(result.astype("<u2", copy=False).tobytes()).hexdigest()
    if digest != expected_sha256:
        raise ValueError(f"bad Contrast/Brightness RGB LUT sha256: {digest}")
    result.flags.writeable = False
    return result


@cache
def c519_rgb_luts(
    gamma: float = 2.0,
    film_type: int = 1,
    portra_gradations: bool = False,
    histogram_exposure: _HistogramSelection = False,
    contrast: int = 0,
    brightness: int = 0,
    dot_color: _DotColorSelection = None,
    *,
    enhanced_shadow: bool = False,
) -> np.ndarray:
    """Return the selected exact native three-channel serializer LUTs."""
    if type(enhanced_shadow) is not bool:
        raise ValueError(f"unsupported EnhancedShadow: {enhanced_shadow!r}")
    if enhanced_shadow:
        if (
            (film_type, gamma) != (1, 2.2)
            or portra_gradations
            or histogram_exposure
            or contrast
            or brightness
            or dot_color is not None
        ):
            raise ValueError("unsupported combined EnhancedShadow controls")
        return _build_c519_plain_rgb_luts(gamma, enhanced_shadow=True)
    if dot_color is not None:
        if (
            type(dot_color) is not tuple
            or (film_type, gamma) != (1, 2.2)
            or portra_gradations
            or histogram_exposure
            or contrast
            or brightness
        ):
            raise ValueError("unsupported combined DotColor controls")
        if dot_color == _DEFAULT_DOT_COLOR:
            return _build_c519_plain_rgb_luts(gamma)
        return _build_c519_dot_color_rgb_luts(gamma, dot_color)
    if contrast or brightness:
        if (
            (film_type, gamma) != (1, 2.2)
            or portra_gradations
            or histogram_exposure
        ):
            raise ValueError("unsupported combined Contrast/Brightness controls")
        return _apply_c519_contrast_brightness(
            c519_rgb_luts(gamma, film_type), contrast, brightness,
        )
    if histogram_exposure:
        if portra_gradations or film_type != 1:
            raise ValueError(
                "unsupported histogram FilmType/Gamma or Gradations combination"
            )
        histogram = (
            _PORTRA_160_NC_HISTOGRAM
            if histogram_exposure is True
            else histogram_exposure
        )
        return _build_c519_histogram_rgb_luts(gamma, histogram)
    if portra_gradations:
        if (film_type, gamma) != (1, 2.2):
            raise ValueError(
                f"unsupported Portra Gradations FilmType/Gamma: {film_type}/{gamma}"
            )
        return _build_c519_portra_rgb_luts()
    if film_type == 2:
        if gamma != 2.2:
            raise ValueError(f"unsupported FilmType 2 Gamma: {gamma}")
        # The proven monochrome tail omits the global/channel color shaping.
        channel = _c519_gamma_lut(gamma)[_c519_outer_negative_lut()]
        lut = np.stack([channel] * 3)
        digest = hashlib.sha256(lut.astype("<u2", copy=False).tobytes()).hexdigest()
        if digest != FILMTYPE_2_GAMMA_2_2_RGB_LUT_SHA256:
            raise ValueError(f"generated FilmType 2 LUT differs from native reference: {digest}")
        lut.flags.writeable = False
        return lut
    if film_type != 1:
        raise ValueError(f"unsupported FilmType: {film_type}")
    if gamma == 0.0:
        # Native indexes past its 14-bit child table. One captured heap state
        # cannot establish exact output; retain the frozen table for research.
        raise ValueError("unsupported Gamma=0: native output depends on unowned memory")
    if gamma not in _PROVEN_GENERATED_GAMMAS:
        raise ValueError(f"unsupported Gamma: {gamma}")
    return _build_c519_plain_rgb_luts(gamma)


def rgb8_tail(
    corrected_rgb16: np.ndarray,
    gamma: float = 2.0,
    film_type: int = 1,
    portra_gradations: bool = False,
    histogram_exposure: _HistogramSelection = False,
    saturation: int = 0,
    color_corr: tuple[int, ...] | list[int] | None = None,
    lightness: int = 0,
    contrast: int = 0,
    brightness: int = 0,
    dot_color: _DotColorSelection = None,
    apply_usm: bool = False,
    *,
    enhanced_shadow: bool = False,
) -> np.ndarray:
    """Apply the proven native RGB16-to-RGB8 serializer tail."""
    source = np.asarray(corrected_rgb16, dtype=np.uint16)
    if type(apply_usm) is not bool:
        raise ValueError(f"unsupported ApplyUSM: {apply_usm!r}")
    if type(enhanced_shadow) is not bool:
        raise ValueError(f"unsupported EnhancedShadow: {enhanced_shadow!r}")
    if enhanced_shadow and (
        saturation or color_corr is not None or lightness or apply_usm
    ):
        raise ValueError("unsupported combined EnhancedShadow controls")
    if dot_color is not None and (
        saturation or color_corr is not None or lightness
    ):
        raise ValueError("unsupported combined DotColor controls")
    if (contrast or brightness) and (
        portra_gradations
        or histogram_exposure
        or saturation
        or color_corr is not None
        or lightness
    ):
        raise ValueError("unsupported combined Contrast/Brightness controls")
    if saturation not in (0, 15):
        raise ValueError(f"unsupported Saturation: {saturation}")
    if color_corr is not None and tuple(color_corr) != _COLOR_CORR_RED_100:
        raise ValueError("unsupported ColorCorr")
    if saturation and color_corr is not None:
        raise ValueError("unsupported combined Saturation and ColorCorr")
    if histogram_exposure and (saturation or color_corr is not None):
        raise ValueError("unsupported combined histogram and color controls")
    if lightness not in (0, 8, 15):
        raise ValueError(f"unsupported Lightness: {lightness}")
    if lightness and (
        (film_type, gamma) != (1, 2.2)
        or portra_gradations
        or histogram_exposure
        or saturation
        or color_corr is not None
    ):
        raise ValueError("unsupported combined Lightness controls")
    encoded = apply_c519_rgb14_tail(
        source >> 2,
        c519_rgb_luts(
            gamma, film_type, portra_gradations, histogram_exposure,
            contrast, brightness, dot_color,
            enhanced_shadow=enhanced_shadow,
        ),
        saturation=saturation,
        color_corr=color_corr,
        lightness=lightness,
    )
    if apply_usm:
        if (
            source.shape != (24, 40, 3)
            or (film_type, gamma) != (1, 2.2)
            or portra_gradations
            or histogram_exposure
            or saturation
            or color_corr is not None
            or lightness
            or contrast
            or brightness
            or dot_color is not None
        ):
            raise ValueError("unsupported combined or non-40x24 C519 USM cell")
        encoded = _apply_usm_rgb14_rows(
            encoded,
            halo_start=0,
            output_start=0,
            output_rows=24,
            image_height=24,
        )
    return (encoded >> 6).astype(np.uint8)


def finish_rgb8(
    descriptor: np.ndarray,
    f0: np.ndarray,
    packed_directions: np.ndarray,
    film_curve: int = 4,
    gamma: float = 2.0,
    film_type: int = 1,
    portra_gradations: bool = False,
    histogram_exposure: _HistogramSelection = False,
    saturation: int = 0,
    color_corr: tuple[int, ...] | list[int] | None = None,
    lightness: int = 0,
    contrast: int = 0,
    brightness: int = 0,
    dot_color: _DotColorSelection = None,
) -> np.ndarray:
    """Finish demosaic, correction, and RGB8 encoding after the selector."""
    return rgb8_tail(correct_rgb16(finish_demosaic(
        descriptor, f0, packed_directions,
    ), film_curve), gamma, film_type, portra_gradations, histogram_exposure,
        saturation, color_corr, lightness, contrast, brightness, dot_color)


def _apply_c519_ev(descriptor: np.ndarray, exposure: float) -> np.ndarray:
    """Replay the proven equal-gain EV precondition before CGradient."""
    source = np.asarray(descriptor, dtype=np.uint16)
    if type(exposure) is not float or exposure not in (1.0, 1.5, 2.0):
        raise ValueError(f"unsupported EV: {exposure!r}")
    if exposure == 1.0:
        return source
    # These are the captured native 12-bit multipliers, not a general EV rule.
    multiplier = 6144 if exposure == 1.5 else 8192
    return np.clip(
        source.astype(np.uint32) * multiplier >> 12, 1, 65535,
    ).astype(np.uint16)


def _apply_c519_color_temperature(
    descriptor: np.ndarray, color_temperature: int | None,
    tint: float | None = None,
) -> np.ndarray:
    """Replay proven native Kelvin/Tint Bayer-phase gains before CGradient."""
    source = np.asarray(descriptor, dtype=np.uint16)
    if color_temperature is None:
        if tint is None or (
            type(tint) is float and tint.hex() == _C519_INERT_TINT_HEX
        ):
            return source
        raise ValueError(f"unsupported Tint without ColorTemperature: {tint!r}")
    if color_temperature == 0:
        if (
            type(color_temperature) is int
            and type(tint) is float
            and tint.hex() == _C519_ZERO_TINT_HEX
        ):
            return source
        raise ValueError(
            f"unsupported ColorTemperature/Tint: {color_temperature!r}, {tint!r}"
        )
    if (
        type(color_temperature) is not int
        or color_temperature not in _C519_COLOR_TEMPERATURE_MULTIPLIERS
    ):
        raise ValueError(f"unsupported ColorTemperature: {color_temperature!r}")
    if tint is None:
        red, green, blue = _C519_COLOR_TEMPERATURE_MULTIPLIERS[color_temperature]
    elif (
        type(tint) is float
        and color_temperature == 3200
        and tint.hex() in _C519_3200_TINT_MULTIPLIERS
    ):
        red, green, blue = _C519_3200_TINT_MULTIPLIERS[tint.hex()]
    else:
        raise ValueError(
            f"unsupported ColorTemperature/Tint: {color_temperature!r}, {tint!r}"
        )
    scaled = source.astype(np.uint32)
    for row_phase, column_phase, multiplier in (
        (0, 0, red),
        (0, 1, green),
        (1, 0, green),
        (1, 1, blue),
    ):
        scaled[row_phase::2, column_phase::2] *= multiplier
    return np.clip(scaled >> 12, 1, 65535).astype(np.uint16)


def _render_descriptor_rgb16(
    descriptor: np.ndarray, exposure: float = 1.0,
    color_temperature: int | None = None,
    tint: float | None = None,
) -> np.ndarray:
    """Render one CGradient descriptor through its raw demosaic boundary."""
    descriptor = _apply_c519_ev(descriptor, exposure)
    descriptor = _apply_c519_color_temperature(
        descriptor, color_temperature, tint,
    )
    height, width = descriptor.shape
    source = np.zeros((height, STRIDE), dtype=np.uint16)
    source[:, :width] = np.maximum(descriptor, 1)
    _, residual = replay_prefilters(source, width)
    source_float = source.astype(np.float32)
    horizontal, vertical = replay_e790(source_float, width)
    compact = replay_f118(horizontal, vertical, width)
    f0, directions = replay_selector(
        source, residual, source_float, horizontal, vertical, compact, width,
    )
    return finish_demosaic(descriptor, f0, directions)


def _render_color_noise_rgb16(
    fff, geometry: tuple[int, int, int, int, int, int], radius: int,
) -> np.ndarray:
    """Render a captured active color-noise 40x24 CGradient owner."""
    from . import scanner_color_noise

    logical = ap_filter(
        _rebuild_color_noise_descriptor(fff.mosaic_u16, geometry)
    )
    if logical.shape != (
        scanner_color_noise.LOGICAL_HEIGHT,
        scanner_color_noise.LOGICAL_WIDTH,
    ):
        fail("color-noise descriptor geometry drift")

    # The helper rounds 102x86 to a 104x88 slot.  Native leaves the two tail
    # rows/columns stale; deterministic zeroes reproduce every value observed
    # by H1/H2 and keep those unowned cells from becoming an accidental input.
    source = np.zeros(
        (scanner_color_noise.CAPTURED_HEIGHT, STRIDE), dtype=np.uint16,
    )
    source[
        :scanner_color_noise.LOGICAL_HEIGHT,
        :scanner_color_noise.LOGICAL_WIDTH,
    ] = np.maximum(logical, 1)
    width = scanner_color_noise.CAPTURED_WIDTH
    _, residual = replay_prefilters(source, width)
    source_float = source.astype(np.float32)
    horizontal, vertical = replay_e790(source_float, width)
    compact = replay_f118(horizontal, vertical, width)
    f0, directions = replay_selector(
        source, residual, source_float, horizontal, vertical, compact, width,
    )
    diagonal0, diagonal1 = replay_diagonal_chroma(
        f0, source_float, directions, width,
    )
    filled0 = replay_directional_fill(f0, diagonal0, directions, width)
    filled1 = replay_directional_fill(f0, diagonal1, directions, width)
    luminance, chroma0, chroma1 = replay_phase_conversion(
        f0, filled0, filled1, width,
    )
    filtered_y = replay_slot1_prefilter(luminance, True, width)
    filtered0 = replay_slot1_prefilter(chroma0, False, width)
    filtered1 = replay_slot1_prefilter(chroma1, False, width)
    chroma0, chroma1, amount = _replay_f470_pre_clamp(
        luminance,
        chroma0,
        chroma1,
        filtered_y,
        filtered0,
        filtered1,
        directions,
        width,
    )

    def full_slot(plane: np.ndarray, dtype: str) -> np.ndarray:
        result = np.zeros(
            (
                scanner_color_noise.CAPTURED_FULL_ROWS,
                scanner_color_noise.CAPTURED_STRIDE,
            ),
            dtype=dtype,
        )
        result[:scanner_color_noise.CAPTURED_HEIGHT] = plane
        return result

    direction_slot = full_slot(directions, "<u2")
    luminance_slot = full_slot(luminance, "<f4")
    chroma0_slot = full_slot(chroma0, "<f4")
    chroma1_slot = full_slot(chroma1, "<f4")
    scratch0_slot = full_slot(filtered0, "<f4")
    scratch1_slot = full_slot(filtered1, "<f4")
    amount_slot = full_slot(amount, "<f4")
    work_slot = np.zeros_like(amount_slot)
    scanner_color_noise.apply_color_noise(
        direction_slot,
        luminance_slot,
        chroma0_slot,
        chroma1_slot,
        scratch0_slot,
        scratch1_slot,
        amount_slot,
        work_slot,
        radius=radius,
    )

    height = scanner_color_noise.CAPTURED_HEIGHT
    luminance = luminance_slot[:height]
    chroma0 = neighbor_clamp(chroma0_slot[:height], 12, height - 12, width)
    chroma1 = neighbor_clamp(chroma1_slot[:height], 12, height - 12, width)
    rgb16 = planar_to_rgb(
        *convert_slot1_planes(luminance, chroma0, chroma1, width),
        width,
        margin=32,
    )
    if rgb16.shape != (24, 40, 3):
        fail(f"color-noise owner geometry drift: {rgb16.shape}")
    return rgb16


def _correct_x5_rgb14(rgb16: np.ndarray, film_curve: int) -> np.ndarray:
    """Return the corrected X5 boundary in native-endian 14-bit codes."""
    return (correct_rgb16(rgb16, film_curve) >> 2).astype(np.uint16, copy=False)


def _tile_starts(length: int, size: int) -> list[int]:
    starts = list(range(0, length - size + 1, size))
    if starts[-1] != length - size:
        starts.append(length - size)
    return starts


def _render_tiles_rgb16(
    descriptor: np.ndarray, active_w: int, active_h: int,
    output_shape: tuple[int, int] | None = None,
    exposure: float = 1.0,
    color_temperature: int | None = None,
    tint: float | None = None,
) -> np.ndarray:
    output = np.empty((active_h, active_w, 3), dtype=np.uint16)
    for y in _tile_starts(active_h, ACTIVE_HEIGHT):
        for x in _tile_starts(active_w, ACTIVE_WIDTH):
            output[y:y + ACTIVE_HEIGHT, x:x + ACTIVE_WIDTH] = (
                _render_descriptor_rgb16(
                    descriptor[y:y + HEIGHT, x:x + WIDTH],
                    exposure,
                    color_temperature,
                    tint,
                )
            )
    if output_shape is not None:
        output_h, output_w = output_shape
        output = output[:output_h, :output_w]
    return output


def _finish_1026_tail(
    rgb16: np.ndarray, finish, first_owner_rows: int,
) -> np.ndarray:
    """Finish the proven 66-pixel tail at the native vertical ownership split."""
    return np.concatenate((
        finish(rgb16[:first_owner_rows], rows_per_call=9),
        finish(rgb16[first_owner_rows:], rows_per_call=10),
    ))


def _render_geometry(
    fff, geometry: tuple[int, int, int, int, int, int], finish,
    output_dtype, pointer_output: str, exposure: float = 1.0,
    color_temperature: int | None = None,
    tint: float | None = None,
    *, color_noise_radius: int | None = None,
) -> np.ndarray:
    """Run the shared exact B4C3 geometry and finish each native buffer."""
    full_w, full_h, left, top, right, bottom = geometry
    active_w, active_h = full_w - left - right, full_h - top - bottom
    processing_w = active_w + (active_w & 1)
    processing_h = active_h + (active_h & 1)
    width = processing_w + 32
    full640 = (active_w, active_h) == (640, 480)
    full_tiled = (active_w, active_h) in {
        (1024, 1024), (1024, 1026), (1024, 1248), (1024, 1250),
        (1024, 2510),
        (1026, 1024), (1026, 1026),
        (1472, 1472),
        (2048, 2510),
    }
    full1026 = (active_w, active_h) in ((1026, 1024), (1026, 1026))
    if color_noise_radius is not None:
        if (
            color_noise_radius not in (2, 10)
            or (active_w, active_h) != (40, 24)
            or exposure != 1.0
            or color_temperature is not None
            or tint is not None
        ):
            fail("active color noise requires a proven radius-2/radius-10 40x24 cell")
        return finish(_render_color_noise_rgb16(fff, geometry, color_noise_radius))
    if (
        not (full640 or full_tiled)
        and not width & 7
        and width not in _EXACT_ALIGNED_NOISE_WIDTHS
    ):
        fail(f"aligned native noise branch is not exact for descriptor width {width}")
    if full640:
        # Native uses two 260-row windows with a 40-row processing overlap.
        # Keep rows 0:220 from the first and all 260 rows from the second.
        output = np.empty((active_h, active_w, 3), dtype=output_dtype)
        for y, kept_height in ((0, 220), (220, 260)):
            descriptor = ap_filter(rebuild_native_descriptor(
                fff.mosaic_u16, geometry, active_y=y,
                active_width=active_w, active_height=260,
            ))
            for x in (0, 320):
                rendered = finish(_render_descriptor_rgb16(
                    descriptor[:, x:x + 352],
                    exposure,
                    color_temperature,
                    tint,
                ))
                output[y:y + kept_height, x:x + 320] = rendered[:kept_height]
        return output
    descriptor = rebuild_native_descriptor(fff.mosaic_u16, geometry)
    if (active_w, active_h) in ((250, 130), (482, 26)):
        descriptor = ap_filter(reduce_unaligned(descriptor))
        output = np.empty((active_h, active_w, 3), dtype=output_dtype)
        for x in range(0, active_w, 480):
            rgb16 = _render_descriptor_rgb16(
                descriptor[:, x:x + 512], exposure, color_temperature, tint,
            )
            output[:, x:x + rgb16.shape[1]] = finish(rgb16)
        return output
    if full_tiled:
        # Native's overlapping vertical windows agree exactly, so retain the
        # complete vertical halo and split only at its fixed 512-wide state.
        descriptor = ap_filter(descriptor)
        output = np.empty((active_h, active_w, 3), dtype=output_dtype)
        for x in range(0, active_w, 480):
            tile_w = min(512, descriptor.shape[1] - x)
            rgb16 = _render_descriptor_rgb16(
                descriptor[:, x:x + tile_w], exposure,
                color_temperature,
                tint,
            )
            if full1026 and x == 960:
                # The callback path corrects the packed 66-pixel top tail in
                # nine-row calls.  Each call has two scalar remainder pixels;
                # the stitcher keeps the height-dependent first owner, then
                # later bands use ten-row calls and remain entirely SIMD.
                first_owner_rows = {1024: 204, 1026: 205}[active_h]
                rendered = _finish_1026_tail(
                    rgb16, finish, first_owner_rows,
                )
            else:
                rendered = finish(rgb16)
            output[:, x:x + tile_w - 32] = rendered
        return output
    if width & 7:
        return finish(_render_tiles_rgb16(
            ap_filter(reduce_unaligned(descriptor)), processing_w, processing_h,
            output_shape=(active_h, active_w),
            exposure=exposure,
            color_temperature=color_temperature,
            tint=tint,
        ))

    aligned_descriptor = ap_filter(reduce_aligned(descriptor))
    unaligned_descriptor = ap_filter(reduce_unaligned(descriptor))
    if np.array_equal(aligned_descriptor, unaligned_descriptor):
        if (active_w, active_h) == (320, 240):
            return finish(_render_descriptor_rgb16(
                aligned_descriptor, exposure, color_temperature,
                tint,
            ))
        return finish(_render_tiles_rgb16(
            aligned_descriptor, processing_w, processing_h,
            output_shape=(active_h, active_w),
            exposure=exposure,
            color_temperature=color_temperature,
            tint=tint,
        ))
    aligned = finish(_render_tiles_rgb16(
        aligned_descriptor, processing_w, processing_h,
        output_shape=(active_h, active_w),
        exposure=exposure,
        color_temperature=color_temperature,
        tint=tint,
    ))
    unaligned = finish(_render_tiles_rgb16(
        unaligned_descriptor, processing_w, processing_h,
        output_shape=(active_h, active_w),
        exposure=exposure,
        color_temperature=color_temperature,
        tint=tint,
    ))
    if not np.array_equal(aligned, unaligned):
        fail(f"native noise branches produce pointer-dependent {pointer_output} output")
    return aligned


def render_x5_rgb14(fff) -> np.ndarray:
    """Render corrected X5 RGB14 before C519 output controls.

    The result is native-endian uint16 HxWx3 with values in [0, 16383].
    """
    geometry = validate_supported(fff)
    full_w, full_h, left, top, right, bottom = geometry
    active_size = (full_w - left - right, full_h - top - bottom)
    from . import scanner_mosaic_stream
    if active_size in scanner_mosaic_stream.PROVEN_STREAMING_SIZES:
        return np.concatenate(list(scanner_mosaic_stream.iter_x5_rgb14(fff)))
    correction = fff.settings["ImageCorrection"]
    film_curve = correction.get("FilmCurve", 0)
    exposure = correction.get("EV", 1.0)
    color_temperature = correction.get("ColorTemperature")
    tint = correction.get("Tint")
    color_noise_radius = (
        correction.get("ColorNoiseRadius")
        if correction.get("ColorNoiseRadius") in (2, 10)
        and "ApplyCNFilter" not in correction
        else None
    )

    def finish(
        rgb16: np.ndarray, *, rows_per_call: int | None = None,
    ) -> np.ndarray:
        return (
            correct_rgb16(
                rgb16, film_curve, rows_per_call=rows_per_call,
            ) >> 2
        ).astype(np.uint16, copy=False)

    return _render_geometry(
        fff, geometry, finish, np.uint16, "corrected X5 RGB14", exposure,
        color_temperature, tint, color_noise_radius=color_noise_radius,
    )


def render_rgb8(fff) -> np.ndarray:
    """Render a supported scanner FFF through the exact recovered RGB8 path."""
    geometry = validate_supported(fff)
    full_w, full_h, left, top, right, bottom = geometry
    active_size = (full_w - left - right, full_h - top - bottom)
    from . import scanner_mosaic_stream
    if active_size in scanner_mosaic_stream.PROVEN_STREAMING_SIZES:
        return np.concatenate(list(scanner_mosaic_stream.iter_rgb8(fff)))
    correction = fff.settings["ImageCorrection"]
    apply_usm = _c519_usm_mode(correction) is True
    enhanced_shadow = correction.get("EnhancedShadow", False)
    film_curve, gamma = correction.get("FilmCurve", 0), correction.get("Gamma", 0.0)
    if correction.get("ApplyHistogram") is False:
        gamma = 2.0
    film_type = correction["FilmType"]
    saturation = correction.get("Saturation", 0)
    color_corr = (
        None if correction.get("ApplyCC") is False else correction.get("ColorCorr")
    )
    lightness = correction.get("Lightness", 0)
    contrast = correction.get("Contrast", 0)
    brightness = correction.get("Brightness", 0)
    dot_color = (
        tuple(correction["DotColor"]) if "DotColor" in correction else None
    )
    exposure = correction.get("EV", 1.0)
    color_temperature = correction.get("ColorTemperature")
    tint = correction.get("Tint")
    color_noise_radius = (
        correction.get("ColorNoiseRadius")
        if correction.get("ColorNoiseRadius") in (2, 10)
        and "ApplyCNFilter" not in correction
        else None
    )
    portra_gradations = (
        correction.get("ApplyCurves") is not False
        and _gradations_signature(correction.get("Gradations"))
        == _PORTRA_160_NC_GRADATIONS
    )
    histogram_exposure = False
    if (
        all(key in correction for key in ("Shadow", "Gray", "Highlight"))
        and correction.get("ApplyHistogram") is not False
    ):
        histogram_exposure = tuple(
            tuple(correction[key]) for key in ("Shadow", "Gray", "Highlight")
        )

    def finish(
        rgb16: np.ndarray, *, rows_per_call: int | None = None,
    ) -> np.ndarray:
        return rgb8_tail(
            correct_rgb16(
                rgb16, film_curve, rows_per_call=rows_per_call,
            ), gamma, film_type,
            portra_gradations, histogram_exposure, saturation, color_corr,
            lightness, contrast, brightness, dot_color, apply_usm,
            enhanced_shadow=enhanced_shadow,
        )

    return _render_geometry(
        fff, geometry, finish, np.uint8, "RGB8", exposure, color_temperature,
        tint, color_noise_radius=color_noise_radius,
    )
