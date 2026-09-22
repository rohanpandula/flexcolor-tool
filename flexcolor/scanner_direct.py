"""Exact direct-RGB scanner FFF adapter for admitted native cells."""

from __future__ import annotations

from dataclasses import dataclass
from functools import cache
import hashlib
import os
from pathlib import Path
import plistlib
import tempfile

import numpy as np

from .inversion import (
    _C519_CHANNEL_NEGATIVE_POINTS,
    _C519_GLOBAL_NEGATIVE_POINT,
    _c519_four_point_lut,
    _c519_gamma_lut,
    _c519_highshadow_input,
    _c519_limit_rising_slope,
    _c519_outer_negative_lut,
    _c519_single_point_lut,
    apply_c519_post_lut_color_controls,  # noqa: F401
    apply_c519_rgb14_tail,
    c519_plain_rgb_luts,
    map_rgb14_luts,  # noqa: F401
)
from .scanner_curves import highshadow_curve_lut, point_curve_lut
from .scanner_fff import UnsupportedFFF


_DIRECT_USM_OFF_CORRECTION_SHA256 = (
    "18b5dbe4cfd873929f1fe0771946a94a0a107c51c5d2900a1a26e754c124e7b1"
)
_DIRECT_USM_ON_CORRECTION_SHA256 = (
    "dc1863861caa11eb52b416e74b398e4b4c601f88838742a00b4d5198a34ed925"
)
_DIRECT_LENS_CORRECTION_ZERO_SHA256 = (
    "f5aed345dc43c22def0f33c09a0fdbe4a665aa3bb993c8a921b11d9da5c251a4"
)
_DIRECT_CN_FILTER_OFF_CORRECTION_SHA256 = (
    "bbed2e5796333d113a15e2e422500fd4b32b272111eaf3e17186ca4261fd4b22"
)
_DIRECT_CC_OFF_CORRECTION_SHA256 = (
    "5a403df50a795ffc0bef575d2f8f8c7606cdf84facf3b3accb97b719cce09f97"
)
_DIRECT_SLIDERS_OFF_CORRECTION_SHA256 = (
    "e671aa7e6242ceee439888b47b92ddb73412ab600038ed0f9cc1e8ab8ee73305"
)
_DIRECT_CURVES_OFF_CORRECTION_SHA256 = (
    "70fd7593e0c3925ca0149f0184a3c262b64372fda4bb5fa3575c841750d1a808"
)
_DIRECT_HISTOGRAM_OFF_CORRECTION_SHA256 = (
    "533352cb9bcdf6bbcf6bfd6fd7c3fb01bf12e093fea300f6c31c9d19a90768d1"
)
_DIRECT_HISTOGRAM_USM_OFF_CORRECTION_SHA256 = (
    "a1da0312fabd9bd64c120f9514c130438e6318df6580d16590ef987f4d20110e"
)
_DIRECT_LUT_SHA256 = (
    "24bc416c50a954398bc41db178ea8f61e67e38a8e2d39d97857098eb44a71599"
)
_LEGACY_DIRECT_CORRECTION_SHA256 = (
    "a3a5a2206a7e6dce40ffd72a655434c5303a752aa8d28ba8c87cd7274efd1a22"
)
_LEGACY_DIRECT_LUT_SHA256 = (
    "f0e501cfbd89cf96816070a1042152948f5d96db4202190d0df8030ac37791ca"
)
_POSITIVE_DIRECT_LUT_SHA256 = (
    "3b8eb3547107bd438261c69a6d524c75adf9ff65fdd52e508d0ebbba1ffa3b33"
)
_POSITIVE_DIRECT_LINEAR_MASTER_LUT_SHA256 = (
    "2fa0cb110776a37357fa9ccb0e676733d100dfc38aca2d82afa7d354599ca703"
)
_POSITIVE_DIRECT_USM_TONE_SHA256 = (
    "0bfd64fc07111dc583462da3b5a32be0532a892cd6f3055af12d0e33c507d513"
)
_POSITIVE_DIRECT_USM_GATE_SHA256 = (
    "ce0a37f660c1bb6ed8740765595f9eb1575179ee2a9b54372f1d8138db49fee7"
)
_BW_DIRECT_LUT_CHANNEL_SHA256 = (
    "33649f9777f739754f754e9aa322906b76b577495963a55d01f4210a65a21e44"
)
_BW_DIRECT_LUT_SHA256 = (
    "d63d2f13f99728e13adcdb5d6ea71b32bba46338d6c4c3a2abc5aa4da471dfab"
)
_BW_SHADOW0_DIRECT_LUT_CHANNEL_SHA256 = (
    "233eb0f779dccdbd0365337268cd6ee25d9de82cacb15c448ebf417aa6efe124"
)
_BW_SHADOW0_DIRECT_LUT_SHA256 = (
    "f563ef3f9f5ddfe4f6f4d5ed7e937f6b90baf6d6f4830eae355762a6e57dd1ed"
)
_BW_MODE5_GRADATIONS_LUT_SHA256 = (
    "e8c0b674e3b1bc6370b4119c68dbadacf3f01dfda1342727c02934e019d127cd"
)
_BW_SHADOW0_GRAY127_GB_LUT_SHA256 = (
    "63177d9e98cb8b01dee634899c3af1b85614a2986c727ad31f75d3cca2f1bb86"
)
_BW_SHADOW0_GRAY127_DIRECT_LUT_SHA256 = (
    "9af941549f6e4eaf8bbce1727e8055ad6982ad064ef4fc9dcb082944038035cb"
)
_BW_SHADOW0_GRAY2_127_DIRECT_LUT_SHA256 = (
    "43982da66499a17c76bbb3580c10cf30e575973e7d27dee477d5d1d9d191cb4c"
)
_BW_SHADOW0_HIGHLIGHT15104_R_LUT_SHA256 = (
    "de378467cdeae1f91e12148fe0433c6ca59636148e556272fb455daffabb8af1"
)
_BW_SHADOW0_HIGHLIGHT15104_DIRECT_LUT_SHA256 = (
    "519f37fbaf2b38232b31594572a207d86563907a9fb70b66bfa67b63dc6b739e"
)
_BW_MIXED_ANCHORS_R_LUT_SHA256 = (
    "89ece370622555bf433b5505527c395fb057d9d36b68ac97cc721349f2125593"
)
_BW_MIXED_ANCHORS_B_LUT_SHA256 = (
    "3ee0c5ddc3dfd03940dc21a5c16e678af5cf44f3a677a1420cb3160359f62847"
)
_BW_MIXED_ANCHORS_DIRECT_LUT_SHA256 = (
    "b4f1eb8ebad77bac57798e38a5fa60df1813757d86af8bb6c7df0138fa3ab915"
)
_LEGACY_NEGATIVE_DIRECT_CELL = (
    4877,
    4916,
    2198,
    101,
    _LEGACY_DIRECT_CORRECTION_SHA256,
)
_POSITIVE_DIRECT_CELL = (
    4233,
    5269,
    1097,
    114,
    "5d3d26ffb8e705c8b9cc36c52682a8a722de2421b93711e0c401a5954a4b5f01",
)
_POSITIVE_DIRECT_LINEAR_MASTER_CELL = (
    4233,
    5269,
    1097,
    114,
    "af3d3f131c50d4e5bfcde1f1f00751ef5ad84d4eb814b9fe3f5a6fd0c6215bc6",
)
_POSITIVE_DIRECT_DESCRIPTION_SHA256 = (
    "71647172750737c544f822cdf8305d06aa72458e0469a4391798d8f474693ff0"
)
_BW_DIRECT_CELL = (
    3356,
    5035,
    3279,
    138,
    "e2be9c48847d51fe57347b8c19c829b77bdce2c1d48fb68f8a6d221d36d414d6",
)
_BW_DIRECT_USM_CELL = (
    3356,
    5035,
    3279,
    138,
    "5a740d7df1c502a5b734b84c61b6f0aa4b635f8f2512680ccf0ce5743a051460",
)
_BW_SHADOW0_DIRECT_USM_CELL = (
    3356,
    5035,
    3279,
    138,
    "713bad6fca54c43d27fd472bb6e3f77215a7ad10864b484d7ef4117cb500c714",
)
_BW_SHADOW0_GRAY127_DIRECT_USM_CELL = (
    3356,
    5035,
    3279,
    138,
    "2d844ffc62117f74f94feeb8611d62fb359f2cbf7101cd1d0be7e64f75ed9acd",
)
_BW_SHADOW0_GRAY2_127_DIRECT_USM_CELL = (
    3356,
    5035,
    3279,
    138,
    "5d61cf21b07d59e831aba4d0e6b1707036fa4af7c716047ee714852f266d62bb",
)
_BW_SHADOW0_HIGHLIGHT15104_DIRECT_USM_CELL = (
    3356,
    5035,
    3279,
    138,
    "a97eda402bc75cd71b21d8dd5cc1c541fe4960032b934325b8e3177f19583af5",
)
_BW_MIXED_ANCHORS_DIRECT_USM_CELL = (
    3356,
    5035,
    3279,
    138,
    "76c2bbc11c49940cb90a88fe5f38b240edcab8e5ba885832f890508b7ecaae3c",
)
_BW_DIRECT_DESCRIPTION_SHA256 = (
    "84f05e16cf092b5b7bd0679d4454b4703266798401a578019d9b4a3a772beb11"
)
_BW_DIRECT_ENVELOPE_SHA256 = (
    "c8198fddab9e562914676e6688df9c6c736442bfaa45a06c884002f9034f00be"
)
_BW_DIRECT_USM_ENVELOPE_SHA256 = (
    "089b3e7eac1e29019ea4fac08d42ffa3ef3293026e431e363b5a6f9a07a8d499"
)
_BW_SHADOW0_DIRECT_USM_ENVELOPE_SHA256 = (
    "dce0d8d5c6c809be0ed386617edbd7c3be4ec41278deac969937d1cdaa1189af"
)
_BW_SHADOW0_GRAY127_DIRECT_USM_ENVELOPE_SHA256 = (
    "b8fac0fc1c7cf50185737b9a357d01f39e12e17bd88fcd54e262417acf4ff885"
)
_BW_SHADOW0_GRAY2_127_DIRECT_USM_ENVELOPE_SHA256 = (
    "6a0b8856295fa3e58334444dcad1b633dd33d7f2c7aa6a7a1e3e58deea736e5e"
)
_BW_SHADOW0_HIGHLIGHT15104_DIRECT_USM_ENVELOPE_SHA256 = (
    "49ad77e43b3d33a1af1ed584e82444b3c8307ab8bd0245636f05c8f441f985b0"
)
_BW_MIXED_ANCHORS_DIRECT_USM_ENVELOPE_SHA256 = (
    "c02e8e040c07e5b9351ea86d15ad8c8fc54cddb8bfc2450c6f844a1159f53b0b"
)
_DIRECT_USM_TONE_SHA256 = (
    "3dc0fb8288fa368d20d12476fda206af6963356a0ce6efc3e6ae6fcb1faf90b4"
)
_DIRECT_CELLS = {
    (1859, 1400, 2000, 59, _DIRECT_USM_OFF_CORRECTION_SHA256): False,
    (1859, 1400, 2000, 59, _DIRECT_USM_ON_CORRECTION_SHA256): True,
    (1859, 1400, 2000, 59, _DIRECT_LENS_CORRECTION_ZERO_SHA256): True,
    (1859, 1400, 2000, 59, _DIRECT_CN_FILTER_OFF_CORRECTION_SHA256): True,
    (1859, 1400, 2000, 59, _DIRECT_CC_OFF_CORRECTION_SHA256): True,
    (1859, 1400, 2000, 59, _DIRECT_SLIDERS_OFF_CORRECTION_SHA256): True,
    (1859, 1400, 2000, 59, _DIRECT_CURVES_OFF_CORRECTION_SHA256): True,
    (1865, 8905, 2000, 59, _DIRECT_USM_ON_CORRECTION_SHA256): True,
    (1871, 8919, 2000, 59, _DIRECT_USM_ON_CORRECTION_SHA256): True,
    (1905, 2930, 2000, 60, _DIRECT_USM_ON_CORRECTION_SHA256): True,
    (1905, 3000, 2000, 60, _DIRECT_USM_ON_CORRECTION_SHA256): True,
    (1911, 2950, 2000, 60, _DIRECT_USM_ON_CORRECTION_SHA256): True,
    (1945, 3007, 2000, 60, _DIRECT_USM_ON_CORRECTION_SHA256): True,
    (1951, 2927, 2000, 60, _DIRECT_USM_ON_CORRECTION_SHA256): True,
    (1961, 2963, 2000, 59, _DIRECT_USM_ON_CORRECTION_SHA256): True,
    (3816, 5940, 4000, 60, _DIRECT_USM_ON_CORRECTION_SHA256): True,
    (3823, 6027, 4000, 60, _DIRECT_USM_ON_CORRECTION_SHA256): True,
    (3856, 5900, 4000, 60, _DIRECT_USM_ON_CORRECTION_SHA256): True,
    (3876, 6014, 4000, 60, _DIRECT_USM_ON_CORRECTION_SHA256): True,
    (3889, 5892, 4000, 59, _DIRECT_USM_ON_CORRECTION_SHA256): True,
    (3889, 5807, 4000, 60, _DIRECT_USM_ON_CORRECTION_SHA256): True,
    (7652, 12078, 8000, 60, _DIRECT_USM_ON_CORRECTION_SHA256): True,
    (7725, 11867, 8000, 60, _DIRECT_USM_ON_CORRECTION_SHA256): True,
    (7739, 11801, 8000, 60, _DIRECT_USM_ON_CORRECTION_SHA256): True,
    (7805, 11974, 8000, 60, _DIRECT_USM_ON_CORRECTION_SHA256): True,
    (7845, 11681, 8000, 60, _DIRECT_USM_ON_CORRECTION_SHA256): True,
    (7912, 11918, 8000, 59, _DIRECT_USM_ON_CORRECTION_SHA256): True,
}
_DIRECT_PLAIN_GAMMA20_CELLS = {
    (1859, 1400, 2000, 59, _DIRECT_HISTOGRAM_OFF_CORRECTION_SHA256): True,
    (1859, 1400, 2000, 59, _DIRECT_HISTOGRAM_USM_OFF_CORRECTION_SHA256): False,
}
_USM_WING = 3678
_USM_CENTER = 10000
_USM_WEIGHT_SUM = 17356


@dataclass(frozen=True)
class _DirectCell:
    lut_family: str
    apply_usm: bool
    usm_amount: int = 0
    usm_noise_limit: int = 0
    saturation: int = 0
    lightness: int = 0
    allowed_low_bits: int = 0
    rotation_k: int = 0
    grayscale: bool = False


_MODERN_USM_OFF_CELL = _DirectCell("modern", False)
_MODERN_USM_ON_CELL = _DirectCell("modern", True, usm_amount=250)
_MODERN_PLAIN_GAMMA20_USM_OFF_CELL = _DirectCell("modern-plain-gamma20", False)
_MODERN_PLAIN_GAMMA20_USM_ON_CELL = _DirectCell(
    "modern-plain-gamma20", True, usm_amount=250,
)
_LEGACY_NEGATIVE_CELL = _DirectCell(
    "legacy", True, usm_amount=-60, saturation=15, lightness=8,
)
_LEGACY_POSITIVE_CELL = _DirectCell(
    "positive", True, usm_amount=50, usm_noise_limit=3,
    saturation=6, allowed_low_bits=2, rotation_k=1,
)
_LEGACY_POSITIVE_LINEAR_MASTER_CELL = _DirectCell(
    "positive-linear-master", True, usm_amount=50, usm_noise_limit=3,
    saturation=6, allowed_low_bits=2, rotation_k=1,
)
_LEGACY_BW_CELL = _DirectCell(
    "bw", False, lightness=13, allowed_low_bits=2, grayscale=True,
)
_LEGACY_BW_USM_CELL = _DirectCell(
    "bw", True, usm_amount=-60, lightness=13,
    allowed_low_bits=2, grayscale=True,
)
_LEGACY_BW_SHADOW0_USM_CELL = _DirectCell(
    "bw-shadow0", True, usm_amount=-60, lightness=13,
    allowed_low_bits=2, grayscale=True,
)
_LEGACY_BW_SHADOW0_GRAY127_USM_CELL = _DirectCell(
    "bw-shadow0-gray127", True, usm_amount=-60, lightness=13,
    allowed_low_bits=2, grayscale=True,
)
_LEGACY_BW_SHADOW0_GRAY2_127_USM_CELL = _DirectCell(
    "bw-shadow0-gray2-127", True, usm_amount=-60, lightness=13,
    allowed_low_bits=2, grayscale=True,
)
_LEGACY_BW_SHADOW0_HIGHLIGHT15104_USM_CELL = _DirectCell(
    "bw-shadow0-highlight15104", True, usm_amount=-60, lightness=13,
    allowed_low_bits=2, grayscale=True,
)
_LEGACY_BW_MIXED_ANCHORS_USM_CELL = _DirectCell(
    "bw-mixed-anchors", True, usm_amount=-60, lightness=13,
    allowed_low_bits=2, grayscale=True,
)
_DIRECT_RGB_LUTS_B85 = (
    b"{Wp48S^xk9=GL@E0stWa8~^|S5YJf5;eY=>JY4{PkL&y$|M&mYfeN2=bA<XZ5vFL(R0`E(>MV=P;+2<v)PK86@i{2CTHc&<5{^0J"
    b"n&{*8*k6syfR;DeeHp7OZ%6!G)fQ;Zt09^h4n|cky`w4Fs#6^2bqGoKMJ0P@%15xU4w?u=(M<L#h{j)7BIOvRgwyo3DIXeHq=@1a"
    b"_aZE27Ju)9@HOIXWvMC8G(t=b8^9TgQcEqZzE#a!M01^ZPMwi&^YPC{n_-O#hNAZ~tY+h=H4ARg<3K2lKy(|1g=bu?h%smQ%TLrR"
    b"{1S&^J(Yna*dqe%LwS5Iotz1DxIWtph=G>1oQCn3f$GI-8~pu5iPu{Df@@!9Thc<gcFq&3CF46mi;K4ZRd(Z@7q4J;{Ziw?A~q8J"
    b"11CJAL|8%ESQi6QI@WlOJxg+4&D&HArQ9F;LGgKf0Rh?5!jF(9u{D)!-DzsrI<IPZ64NKYwz@h~`rHVGDHAm>nzAFao}$<WZp#mB"
    b"=wQ`)5CDQ&2nRA7uD{6cMhqtktZ&rLqQx^)9%tLW$*%ATI`5P#<KlExbTcHD3bKgWNEKYPp>pPu;d+h>H;DH)#pfeb7PQhkKIllR"
    b"49SIOs~q&PT<nA>^E4C1P@TXG@JZ2{|Af4iKlB9zMd;u>QCna2?NEni-_WDS@&?Do+oA^EjJ>+x;nCV|k7LVa39zE{#R%Xq+51oK"
    b"xPU}J<Px<N;t%0dUt+T90JweS?+fB=Jh9(ZMg@8CxDRnR9t?q*3iE#%0D@MFYSLLWf$THQ?LhoeE}X^0Grs!W1yy)L(Y#UbkV|=?"
    b"hLJzICkwha<mbCut&6=4dT>Kd^y)~YAQi&aY@p~Qb+5JOB3{bx`9$p+PJz*UBJD_lM5TOTx52lAo>oN=kZB?fd}rgig^{}808Y^#"
    b"=+g+x$o*am`tA~nxC`Ce3@+)0yZnj+J`m+@+g3OAHfKCam2?O`QFLj))PAL*j%&RhDzZ}ME&;<=LAt!#$=XUbmTr5FIxZpFOYktw"
    b"Ul{=it|>awb?JDUVhjmq&z7O7r_KJ;;5Nf)cBo14c1!WeN_g1qDzucSnj|JxrB24%5x&}o5!T35SmYTxYsx1K2DXv&MYLbhz3U8E"
    b"kVt>-N^TCz#-vznTt)dv+3(h339)Apea^u(M~)NZM^L<nsBuUE-KaVmU{BE$Ayp%I%69S2|3RSA`zjVr<gP+ZhoYtR0d7NLjjD*~"
    b"Z~AI%;zH}ho2^hmfV@OO%$ZLZ8A&}J3LG^P*CpS;&&9}d1;#oMrqVZoT*E<|eK;Vqpd_@O)3KJf;<hW+q%=|B{J!cu;ZpXRZO!4b"
    b"&JOFle}Y4bI;?ZDGuWZ_joa2|wKb2AO{V{)lj&^6WyvewOTKKqF6v9d9GNw21(2pGK@;wQavG|7jdU<6A9Xm9_(r$IfmW;um%9p-"
    b"SW7^%t+2Fd?_dzfyV5dJk%Kl_rl)&D=>VC}E9T?x{E|ttHcB<`KFx>`#-_)+*K34q7&oRZ_Ts%mlfREPl_elGjbS&3l(-+lK6_6i"
    b"B9g{G&|KzF;|P9cvJj!l=Ar6+=HBq(-8FLc#SGtjk-nj-?sp1*w*<LY6JO)Z93*9rcXTXoaC>erKWxIko5q}1yLcu-KF%LTzW!bA"
    b"^Gx`!BhlZ+0`RyR?zbB6vfft5<9E~`+f*e>ukZ}C<jdO%9|T9pIa=Fuz18VJ_rX4kwhdF-XG0yU6^LMhR-tEvWy2s+1A3P^%HTSm"
    b"R2vJ%B{4l8LlCg3(LjZ$OEgJt6f5%+5Paz?(*1m-lW%jNB`=%ddDq<SI6-W0dfZh${3On)FUbhzNyx<WS-jGORP*neR9TGIX^^SX"
    b"J?;kv*M3@%$BETix0}$2z%iT80gn(m56f#kzj+>e_aCf)f?-nJ*l&1=TDr~~i~T&eYc+zTKG~<~qNy}#U5jYcR7g4xPx1VK7Va+c"
    b"S7o~(7<u<~Q5Cy8N;%S+78Q$$L3XJNPL=!Sl;gA=#E(hUn`*hvq6^&~`Co$kKopr0*uaC#|B(b`lC8ynBDIhv{J883nvvmx@m2U5"
    b"Cyr(~2_uv2iHW<e`HT)wrQGo5585&{*m>ig-^n_eOsw8rv1c^^cbE5+I{)~tk^5{QED*?5mlm{8v;`0Lw?lhd!17G1TBqpc!EjVz"
    b"$P#_;Ft)22#aW97f9iXjZw})YyYd-?<me1*Md633!o9B6c^|w=H@{$<bmX+1_;0a>{p+=EvhPm}%r(F)C$QR!O^**#m`!Tb^>23U"
    b"8(phR&s~k;{Q931_TvM#yEvGB{c$${i<mmy-xDya*q+z!{*u!b2-3Ye3~Hvu6^K<h0ktC8fRN8+;4(J~7QBNMKEXLS<=Zk%u=?JY"
    b"w1&bBM<MKg>GRj4uXHZJ;_sdnD*N>~jMC=kS`kgH5{H{$pATdY$UQZpL56Ue4n)dV&aHOFDpUh+*2MPv27I`ZCIR!DgSCjY`9O=9"
    b"H;l$7JEudy9|yF^x$k8%cY5KBoZmAj*;`8`lRs+3UjCm<E@Ib);;sm(wkAdIy!CwgCigdy0Gm^2MbY$U8(i(!UZURLPzo1Q60v>+"
    b"3vzik$$(4iY!WMtN|A7+S<U%}7J?*uUEnGT5yKHhre)D2<@9bDl`16z%_j*pSgPb~<v($t-MWTteRt)wZaAv44fZ^|-hd@Bnj*QM"
    b"26@zv2(i8<Ej8AvIBL-ZnPC+dkG3Fbjv=EWJ*;Pxd+r_d-;xedPg1uh8(5}Br7i68y%%bxbI=>t#Nb=$1{ia&6LRhdHhHGtVK?ox"
    b"@s2H!y*-nNHdB)0vJJ8(f1W0gI+YMrCPc-V!N&qx74S8?94Sqs30*@_k*1jt^Qu&_h`ht4=p|KlO^i&*N55p0G7XJ_*;stw%jJK@"
    b"!GR1hx_+@Wb-O>TZx@98om{0!(OBSnzmxWtU4j0HY{THa%V9?spB7WYJK4tw0=z2r`ItJ(Y3$nluPhl<W|=M?!2&OAv##tZ@o&g>"
    b"a$A~axC>)QIy0u_ndcdUDj)R<sa1g{cdO<z*;)s9#`9BsNWgJpWnYj;#d?`v4KBmc({+?+0cOnJq@UkE-1t7l;eZL?`~8=a?**dn"
    b"INhbBG3%1^3GXB~7H>pUL70GpnbkiCBVy$*)Qcbl%7guNbwc3k77GxF$LXF<#B{9HXkj_|@gpgqB&FY12K}0U&eBIvf244>MT`7M"
    b"<ddz)IhMu3iT_9*eFOwLKdVH+BW1&#`|VjX;3DMv1D_}2HW)cIYHZGz-rLtBZXr_F6aK5P1&5M;s~9H!+}zB%k2uEri&Fr1r4S1@"
    b"%U1$0d%U-607;5`o+V+#8{|E;i_I<`$d7&yRr*-mt68r<%ySRoYg`lj8s996s#N-OF=|n!S;!OCF4Y@%tD<8U)nc9Wd|AO%<KWkl"
    b"b~j+kK);F0!QlKw0L~&<bOc<cLPDKr`v?H9TJT)iA3AUz+pW_c*7!aD<O)oWMFU|@;k-xL)SXvjRGZPTakN$uqDt)kPe_W8)Tlvn"
    b"Gj=K>Y><zD2-_YRo!a6d@@lo=B}r1ox@w<^!@aeHMW>r6L4j}50BDsb>U#FW2@(T7kllkegps3=@{XpXS#QnQIP7-=7FL9b_b*#Y"
    b"eTH8mXW8J9cxyeADpVuZS|Tx_GwGm)!F+KbsHDJF`IQ(>mT5ZH&|r?J#@QqiQtRopYPn^T+O+JRgsJ~P9_Pas93s}})h`Eipp9ws"
    b"YtdGVvi_Ezc+Zz2K?ZUiw<?d8Yv0uXbmJV^<jY48rV#{B)sEpWis7p`3OMZ!ji6TiIWDCQgKMbziTy8KZjG`LZ=Dga<^NPXT=*PQ"
    b"@Y_Ee4rmB^Fx9uv6kNe9DyL}vni)!2g2SO37_1v#z@DD-VU~mdOqywqeN<B_yG@^5{2g?`@N`gWW&{xhn<a4n|ISR-HA=)r2Jvsn"
    b"=}`oBB{{e2az{sul4V_<XB|a8?)-6M2RZh%$gm&bt<419A3ISI4mUF5ZBs$oTu;1bLeF=v^cZ2DP+DL;uNE^Sl3c$<x#tC?s@;72"
    b"&i^Q3QjO(ef`i3k*hUOmYBs$gr6`#}1vdI6M4@(YV<I~|Hb?!U_83(C5Xju?&e{dCFEIL&n_zC+QC7mAmw@d=40J~%z0Aav9@Tvq"
    b"RW`3VhCDo-scY~bA{|a7vhGZ0uelpeas7;Ht~78_dey6LU6=s>RjjA`5B{?4;e~wpp&#<MR6F^P13sTsgP6bBZ;vNhcCTE5tJ*Xa"
    b"fz>?zKXBqo4%be!Kh$d~uojvf6wH!-BG0G5N*+S?Lf3uVP&FM>47y**C6wKA?iE64I(Qpr3$V|cYjGdySEC@Df2wHzhN$X(w?$=d"
    b"Ma>X>m*yRBJV3utfGA?Z<$&O&HDc5-kc>2^xX|Q@HNf=AUmB4dS*6%n)KqAzQBVs6e^6!i<CVZ?d6U@6U5$nXFtlP($*E>3@CKQP"
    b"+$d}yBpvx|{7t`dDY}7EK3sYVjDwijuZJ;UIm485IgOlrktPg|9A)~unS5HD$V7;!cCQMDAPUt?HLs<e>d#!Jd}CKZ!I$7CZs#ET"
    b"Sa$MUMQJ0e9ndI`-2_|X2YAC4$*?OpGfI9JkdJ5^KlZg2YdeS|fvTEsH}YHWPd)~Str9_@M^-4vpZJAc-17P&uEd3Nn73uR^xESL"
    b"_m~zUIKIva)+LH4@P_}j;wWB6OGyy<q)v6eF^Bo0(VP&|d_30p5QRj{vi5&%rh$&r;x;m(T`a@(eo{%|g5+4G(5x;gVzwa9{C52+"
    b"Mn^gLPif?uFN4T;gjMnp{V#e3(|oxQO_7P^y@)Ug<<!W-485nVLTaWKP1%>73*B0+)-`zv1T9PBp~P5{-3z}_JjpnHUiIC@#G={o"
    b"{nR2wzlLk4?XcFG*0(IF1E8gT>?PKZ&J6qoO}7PHIuc6Ly!n^YS9>Txs==PYdFxcxWi+S)Akv1LBu*&==09|pOhQE*j<8lKhnP-e"
    b")(S(9J&_ByUqT6@$9zt3^3X0$YV8~44`(yRJdI7I`|t1ojVD<6{WOq>)Fw7kpD&%HjwWm>500ah%o!i>iljY73A-cdOrfYe0}a@Q"
    b"1zve`n1a4Rql3<G<G>ol9jSNX3yX2Q{;sqMW$6WvkS#gVbZ(7YcE^*)bWR`OCH3E4<lV<U049P!h$+~S%c6A0GP+>qQ<<krennu7"
    b"VM#0Z=O{xXt*G=~?(yW7&2N`00dgQ|^wk;-qBo%$a07)uWD-2$4R{F9N2qA=K0EJ2<^S*Hba=`rQX8nyN=YOgn-<Oh6#n<yXciLS"
    b"t*HVOhrP%XnTjzRI<rNwwVT4RL5{PQ6Dw@YQ}YnOB?7m=@gcb?4~Lz?r<Zh97UP{an%62EBqQ_4?P{O%+&fUK->YcT+R>c0B1Hwi"
    b"okYLWd8h{Qs}5jSmv3ae$cqYPV1NY}#<nrlU0tUv4*rSrxgvDBNeo%*tbQkW4k%8#zHtG@S8svW7i%Vp<o)%8(y@sFF_Wi2T|6E>"
    b"y(aT0DHIe=*DI0$T*g|+VE$7?EDX~WKN1b%TWk_7sfHIPk_(rMq0i$GKxUAdK}28B)Mj^|M)j(A-{xN2#+sh?&Gm^!R*W)SHY6h5"
    b";0}f6DFqJy511-N(VXuNV#SHf&Ra}7$SJo{V|Gx+j|gB|k=-|4ncIh?grjjXFOFSHLjS|?J_M@n`AEDqFS%wL0@FN^REU$|;i>yL"
    b"VQCtR4bQh~>~)Sq%U$f4zc9L>pnMZbxb|WK%kxbpB_y>lfspFeBw750Si!gQA|<)y>|7imziAm<R<j(nNF|49?+lU@HfE$V_7mIL"
    b"@|+WH;M@z^dBva;%Nd0=!7Ap77=TMY2`?!ujPWV{nI}(lOpff-hS2WM5{-xn44?Hg7nb@P*TEHsFVV@T%5}@6`sTFSz#7$JTa~u~"
    b"us$uQe~9rx#+k$A+xU1bhE&$PdHq4`A(^eE?`L@$1swLtyQg|R)#{3OUS-q}Tpk)7o}x-s9m&b4`YExb!SR6q>q-=|+ijpJx}<8?"
    b"Kp>G<f6h(I%IiIrh#G(x5To;|FNM|R4=2H;u#Ic2V9J&??~;F<LbpGhLl7x=3PLCwj$kA}KUz0cUYBj)Z3oqGUPiGzAoC^0(x+xd"
    b"t{ROJ+hsg&#;qH5!qjE_5aS0f)Aq~HoK=BLWQvAo%bgno#@YHk5fR7;_tyDW;6ruDm~*R4yXYz@{HIVVzOOG~_Y2v=-<yed_1CfB"
    b"%~SZN9tvEUxyTn2!Z39gJ$8K$PWO_!Z67I7!L9kF9fdAN6%=rq?pUK$)|S9xk{5{n__t<hFa2J{pUZT*^+*l{{>;IkKiXpk8c#fY"
    b"$>mC&?U#eGs5=Vjr$_c0%R{Ra32WoDg${z|yC-*H`;T{6TB|9tJ*_M&g;m=69l5vL4W{ZfF(ZFfZ<>mzIg*j_Te8OTUdO~kS<;B;"
    b"!-wDU%V<Y~9RHj>9q<Z^Y3Er#eB;Yy`$#GnV$ua{>Z=4|wjY6JBk6Hy^E8lq5z<~7vz+p@wZ3Vm(2(5ML!68;2anMs3p_2f88+wS"
    b"7ll%%Qc56A9&IHt5pypxobmb=j;tkk9Z-qa&4Sv}Lr}1hY3Kk3Y*b;JKo+3iL>Tn3CXAYrureu|+iGvF5%YX8qAyzi#fv$yZTs`?"
    b"Ri4-=?P@WK;({=thXIuPd)@Y=<qvIuv#G<cZ@c9$6neO4O*~Mv0%MKppq7)56+4uwj<nh#1PP%(_~}mCtz=f@)Q|QE$%e&76klnV"
    b"F$+E>i=8MIX~tMZXx_`Y1f+XcyiReZ)KgD@u@(j&S0owmv;+W+;auFzU&vn#_0Jb>cC~at35H|X2lObUFpB-~*Js)7a`W%U*@}}f"
    b"$zlX4e@QC4rZKe0P@MXL*nkmvIJDNACedX}zK}pWEvSkT0g&$jR_+%wVw)hRo{4F}`lF+<{scvha7NYAYx_WDkA*$m_BYm{jN6rQ"
    b"I_(bQ+1Lgrh-g%v`Kp^~F^k-%_61cr_>d}uh8XHnk&Ve}L}D9?L)X|zchcU~$X@MtHr0`g1XPCFZ|MkAI)of{!@Zeeaj&dlKpV;x"
    b"uU-%(n0zE;Dy2QE{4Cv2T<i&+yMe?~sJJSl$vIIHp?O@|=4nJ<nM?C#q}Dgq=Npr6iX6hTN?*zYvKM~UDoBvJobso6L?@1a*UrE*"
    b";<n#l9zv*I&zD%zmJ+adUUD?5ZC_0a{shJASm=G<r@Q)BP4n98)tOkfEO~vEJs3isYDiB}kkD~0P#O#Mk)&3U)n!E<U{gSti+Dr-"
    b"R-ht9qMtefIB~G4qEnlTn712Bc8HWz8!{{l961{XLdM&Po*1pWvJ2AB<c~HcaPgkBjiiFw6tp@>mqeh|hOO1{yTQ52W@h5hEdO}`"
    b"NmOwt2<zk3aFJ@}!!KV~wd89Oa{HYCDjjr)1uce==z&9H=`e-o=#rC3qfgf(iY|%!vXfe}`i`x$rlwl)g!`Z+m7^*|X$B23N@b}S"
    b"XU2u>s*0(r+Y@AM19?>Ar#{XSm>0(W3)UnQb<;F&ScuH-pOd-oU2yMnK-`iA(=eDOyuUCMeSKc+dDutSRuc$U8r+-8d*m{+O7a4I"
    b"5zFQzIK?7n$IOvJpo65eWVF0wkHRtF>O@$$NFRL9AAn!6xBI^*zRv#~jw*&3keskwBzpa!bQMs1nu{%LKGAQnxN70(@|hw0=rMBk"
    b"xLq>FYd$uksx0BragxN|mEVu+sG{=*5*Xr(yfyA5&@A1J;^<{S?ocQk45Y@It^V+jzfCfimQ9dEbAf_|$|;jiV=x`q3`6!DIct@d"
    b"sn_uT38oQ!>^V$J-_!waw$idcZYucZe9QYdr5>aZNA#9nf0BhLjD6xE99WDbA2AVpv(^%mvxOLK08o^QklB6t_I2qzUI%t#I%~YA"
    b"iCQ>4AhQ+&;Kefz%WW`9c1^g4fEFvx0BaTGWEw4OwJ7~)EzzxW3eV|zRI@p`j8Ht@JhCneth`nmcsH1w3>^@=*pyr8>zmmq8_#2U"
    b"!Fjj)%!HX9rVJw>x{*zh{@JwK#{8?lZLAN{?N}q=LL#{XAs^^*N|m`B=(1xPK^^@=REvr`IbHx`=`jxCGdLTQn1cycb`~F_3kWKi"
    b"%zeR{ZL&Twrb(msn|*R@i$0?1Og8yWzjeyoZU8~SSZN~1P(UXG<-g$44DS%!lr$5V1XM9*_cyF%`rack6?1PT(7*<x%ZR2zvfQm="
    b"MM<ex!^nXGmVrx`f6mN<Q=rnlRwl)u(*qu~tX4gnTXAn{$=LbMdwf%$Mc-T)$0^H-IOUiBszvqFDr4bl;lUZTp?V*~&!;k4s-!~l"
    b"l){pOO|<4jH6+?7XXW;9VC9)YhF(_cobQ=|tNgp=&_AQOyS3ACh=ba*44Cwm*EqJR99^gYK0hou{;4=z0$8vn41V}XnOX%2pfcN%"
    b"Dg-7l@(`xJ?WosGw9)~&|6joJ!iCnUbPq*iKh~tVvQ>kZi(Yk4Azg=jXnPk-E5Lhfsu1H*Xi;gGeGOCv*mLLzMUGrknw$J!Uo~El"
    b"z5GnyaWG=v{^^p+k&B*81kNLF2!#aD7(ctc5#ucs2B@CS0iEo7iWsLV5N^jizZALB1e+1X^n9{YOaexlFw61wVeKpEFp@?*=*wWO"
    b"XoAuRj}8-QZQr18mfYjCv)<m7aEPsM69@gnEb|4yuIvq&Vx7aWm3$1O1uEw%w<xeKzgTAO6LOF2FZ3gOM1n{#FM)Ywz-!UGBzy`I"
    b"Z9sDTMuA*i(X&NaeKkIGozwbE!jXU=*P9-S{_i?~);<&A=|d-9s2O3h@citC4d7!wxT;eoqTkzCZ%JFZ5JPM@N9OFo`tlBC0E8+;"
    b"vU;A0tg-2R<$+P+HH<MIEmu+2TC6TDs*P#AV`?1TPT5fZ@{h5A9pOpN;VMTU%UMXbBtWXGB4=}6tiLkcRDP;c(E;1qY3gPA>uiQw"
    b"_JxG+3U#*F5Y0WoG5smYWt#?}*H*{o)VM(p1mdw@FQg^?9mLGx`7ZDP;}Ocgiq`MlEcy9%K7El@uU%@xY65dD;wW@-*xu{QOCUQa"
    b"e`VFRmL^z?kOqN%Uw))grJ)bHx%f=%H~=my55$sLh!q~G>s6;=@zt#fFT`eClMqQV$!^LLAbB#1E**aQ@ehji@@Jb7w0h|G-NeET"
    b"dY+4n2`w<L(>a+tuV(IGos0;i7>>HkP1c#DQ!HTKLM{vt42Q}V$2E_Um`sf;mmQX^%dZHHLrYa^#E57j@yD-Df(*$As0jI<I_%U="
    b"#Y|3{h4=cTK4sO+58C>mtN>3K9=-vmHXd;s3j;)MGNJw&m4Fwh7w>^haxnoQqFsGfPYmDtYz5<oQ%B6`NU^;m=?#BJs>j(+_BscE"
    b"qU1}%ywnd-vGydHECW%r<=SpeXw0w1Ex1VJAwATud|9_X5|};Osh5lDvqUode^r11Hl5#}ga9p@xdJrY%e#m_%L)~i9-o;~u5~<t"
    b"C7`{ciqc|Pknsb+5dVkm9tR~xxd^dF&MH>De@Bd$VE%HEUtrM*o5K`1U|C+V5*^LP|9pm|C}NVN=s1J)N2~%buB?H>`6C_Giv?uw"
    b"n^g<`Ni_`d0N8WDe2mohc6YD#wg9{IJs6WrZ<Y-sCP4ZbgEDglFW#LL!e(W`Am;&$7U=gDf&!%`e}8!gc(W(4hZ^UBL`Q8?R<FvJ"
    b"m(P6Y>s0I$D~Vfd^(RZ0d_H}E$yeK0we&GhT_|1boJHC-=&GRq1x;X$L*4Y6+(v2O3x@;p6p4q?)-7LZNz5)~(El88<}*KG{2nDv"
    b"(NX!~3b_7}`mr~|y4@GWLhRzUSL6>b6Qb?^BzAI27+kUTEx?mh#SdKN6^!#1JdHye-&%Sy^e55z4{B8hmclgj)bEc`7hA3#fkJ;("
    b"wM%9NPZGNWUIFFF%yz10-jn6FWeN0>j)rv!GthQ<mKHP+ISvq1WCbQlaJTCgV$aD+PmnnTw{F^e#MObJo;$n2Ge9%LLbJ^%e8D18"
    b"Vn6<H2Txhsi18k#1=sX7`bCRnI&BBx+C=CDz-rQN{M?DJJAgkck<=!v)UdMuEfG^dK07>?3z!`WBi?2y&q4NWK$c1hX)IAlO|`>T"
    b"E7Aj$1mLE&M_?BgY7|ckoSTn?68~5A_?|CFk{+N~`VB9)bY?Hf3q7#aC()T5ywtf$DnNKuzRRKbWr~JH{~u3!M(>2J4Mw;Rpab(0"
    b"5M~a;w!fM801Nj9zZ=yK=>Q4$T~k|lt{7h+rL+$_{@1+k9RuRPKDW2K_{wPeg*ec}vyWeK`$fsy>ND@}uU<0QF?h1L2)Bffq+5C!"
    b"{*h3v-%eG9X4ZeG=TrG$$flN)&(|4npXy$FLTeH>U+EA{q&(1u;@@c^9B-_(LEzL+$;`03Kjt?JpKHE{hwZvZJ=)_X0T4dTY_7b6"
    b"w1f~mz_<@=hvAH1vn353=qNwn`(*y<pi}Ja$nYK!ycROOf3b1z;I36kw<>DoC4r)x$x$_RwtH>lDo3eqVoo1ZMPGUl8@QM8EN1Nl"
    b">w;-c96;QQZ~+sF;-TfetJ>3bbl%`;L0pR}E{4*CrVYdcaX7HibI$z>-sbKhua`qr`{OCYGbDRftQyH>|GeNVsTj55%g_C(spnE|"
    b"4-~iz>Mlquj)W=e15(_CIkmYeUeQ6=b6<e~t1`w=XuyWy`@VTZtxx<9QpzgY%xnOUd%ccs?rQUg&snJ#q+ZeuFsuC?ZBGmxf$T|h"
    b"nP%r>Q=?ZcE}BcMdy(##C!d?A%Y&40T{^)x;d~vikT^q7X$xNlp~VBcq^~B<xEq73^DSp;NE;nFg>eoOH~?h1U7!)~6VtxjWcfHU"
    b"fCHe#P{-<Al>*6Ct^eC>8Noa`1l^^pWjSzBl_}1Ojlb<tbvcPg8~(4=?3*8jIuU$%r6~ln-%kO|`J93hdKN?a{EfqG^P}3vQ)D%-"
    b"U-iI@ZXkQy7sq~2*Dr~VH`DU7q@ULu<I!bMSjn1p@sk8fB{hv}pOTqVI<IomtWb5Ck9BLmE8n>gO*!+%tboWuY#@x(tjw|}P*dd@"
    b"B*h4~7bjoni9?g-lv;rqym3mdD}~$`!L}07lZ8vWX){7A<gspuD%OW9y9>@&NtH7>ib0lIx~P{ZQ$Nd;UVB=BsBvMNyas8ARwU1G"
    b"<|-$l=G?=g2FP>UnN-;VevAC4mzxX`x!k`em<%iye7Fa;v5^i=R<L&_5=eOz@FbhW!(KyQf;cdBQva<!p`tapcjDC7^b>+U#<}TR"
    b"e#D;BZFxJG2Uv%F+jY!(9N-V&an>=soo7l80k0lZTx{9aazT<gCInJPaiO%NGQI=i2qNI6ka>nK^#ig4iNbkVh;0l^;C3-0ZL$=}"
    b"RYfI=H5+UPSj{RD3<fq2!PuwfYeE~7Mh;7(MId8h^Ezm8QLpp-zBNH-XGV{KB*WM)^R(8_XBA&edA704u4GqwMxmIi!Ob>wBk#t<"
    b"i<x9@(kJUcJ_!nGoYPa*2k)k)9!kz1E(|X`&Q2spRGPBY{l7vpLCr4{yKk}|gLV1ZPtVXH=TX2p(bd>orcxI$Q`dwDzO>M8)_H=!"
    b"H0ZEdjI8eJ1Os+W%g$miotM$u?{JSaa4#jjNVWFRpJUICymCNc@Kwrou<D&0QO~TGL`xSS#yplB`sxvbAqN?jX9I(`NBhZGW=n-?"
    b"GpwJbEsL(#!zO?F8gXh`?x_7*X6TCx?23NK)e(06qLC!wdtk%2z?;}&$ry}2wz3EP;u&AmSl3e*2k6E|&}2pg!Qai}A@ccZE=n*%"
    b"c{P3lYn_lnh3E3T?F7Ei44fepDf?3-kmhxAG!%}6QxMpQIM4zI`wZ`8?k=Q%A|E_3QDaeyF-KgLpy&`TNQzfk_=CQj*uObj5u3JI"
    b"7IQ;W_1^SG@eNP?#z;Y+)YKj4R&nn}@qKAdSq1rs?6rR*{o&B>VIp*(`rmtYN%+UOC1(r00GD1tGGE7B*GSusTtWO+r~eQOEJ}=l"
    b";O>si_+1^)0&r?uzcs--HKS%(u=)zcIg=C_VPiCiKa6_nC_YTom#^q&QrX9j^@CcWVVn$DF|TjHSb=Ir<Ug0c8)KBJZeF$p<tf<;"
    b"<3%pEfvC5nf)Euw#z0<@V$QrFjaj3SsStR=E??-TFqP>@dy9f`oK13wAF6g~k&+F`DtW!^H<~Xta2G1y?S$_K+LUG2c;yX@XVL+_"
    b"rgu6uB$J8`9sB4b1gd2*_vQPYXSSLxEGm}FF!PoD8Gqf@2ob+R2Ulo$?D9V1C(5J{YEaxmZE0!5<IzgLDbiEX4(bAea7~tzDyY=Y"
    b"$40o{BGaF-dgvHQvn=4-tA4;Q<f<FczJlpt!mg~w3t|DY&OGpleg`g)a$+j?>)^P9IpjwCTgqFKq0d_I-xt3RlAf6}buyXFa<XOM"
    b"*v30`n|*}Lg$+|wMONpj%~y5id#HD7nOMDszKOl+wTc2u3qFyEs=X@ed>w%wy-W*;_*3%8ZdS%Ql@YA9N#WJrP%80%jEd*}d5+LE"
    b"lRcQ2;M3$KttI!t{p%x_s^h95nXR(US9Om5C;op?IBiXsoGqr?2o#kfW`Bk;IN{o`KM3^z+KVi({#fj}R-BYbj0EEb!Uf+Izq6WA"
    b"VABdlz94U>H|&fOx1#?7R(!>7`f3p=&t9C`ECiHHG0o*w$eXABd|Zn#x0w|CyZVubZ}>lxn1(s~-1rb*AnC7!Nw_0PQCgC^fZ?RY"
    b"#HN>`N`R-NZfCPf^+~GF9e)rNI=e0H(=x;p5so68;9#Nb(9u4anM%r=+n24HCQ@YDf?6lJ4{9NH$g2#8to-(R3sgV&;Z>MB?w7yv"
    b"jkp)?1-eA!yJ#mml56ty8Gs;;S&g#;ZK+SWqQMbJVNQXU`<Zj|Bqs4Qn+<e7QNkE+eq}~!<I?~@Ips}r?>X;9A|=Q;U4ErGcmrFd"
    b"mg2F@=>fbt<9RnUIH%IaOLx+_GW<~_aGaXu7bm$c=Dm>^qmODBOH=yHD4JBp6~9TG1LzAX0Z5mzM%~?tz_;{?91SMqAhQ|^%_<6X"
    b"f0<Q?ZOeqW)P2a^+zZr?-=SD){!U!(UL43^7@la_u?lKMmEGZz7C(&+T`2NRj^?1U{-jd1V>;~EoLEC$B8*86Vco-<PIArIxxK*$"
    b"#~?NB{F(nId>S+J5uLD_i1L&SA%>}IU~9nl*YC6W801oIn+$VzKbY$#t`qd?+LE?LYYGjaPndNxwmJuW@wbO-3Q%F^$oiSL(aoKC"
    b"-Q7VZ%Zm>2(NgY1n<a-I^1jIycYY0Rv<aEUHu(fn2VR>?59S;0Jfm4i^|ocYxwHAh$sq{!g+<Xuoa?^nYs?j6+Uy*>5S|Z-DqYy`"
    b"Zp4p3nR$!Vk&76n+l(J2Cx@nc`m683Kc0QQR87btlrqDqiQ3t&ch<s8|JpJ|vxl#&c4j(8ELgh<8$v1=VwYnTb4hfO4hgSvhhs_`"
    b"M<ESX!86eCE+IN_^CzPErb07xc2RZL3n%bQPaJB{zZ`O8_FPj-NoTPGBAToHkB=`Ids>5w#1KK!7VC8oudo^(e7ua+MbxxNUynGn"
    b"r3Us0WuGhoR^>Ek7X;+$S)J5MmgNGde`a;xwW8vEslWQ^0aILA)B1T3kLNg!1>g__yhz>IFjb?UwLhxm4K@ThJ<QiN101GkLH1YY"
    b"L@ISg!msMdxt!_>I^kuxp~w9-^u1L{Vum9q9-%c4zv+#aF&RFcA}UmWoYib>9@3b4)7BBiRjJxCOS}`3(1~pTh(NTa+vB%c4J%8="
    b"&G(83rR$jqNtZ1X5oZ>j;I_`MA8%&O6SC74fI>wwtJZQsR3Qv?9L!gpJ;(`rlt_+fI}gw-;ShoNLc|n@)Whdhde$~!{B`rjqSU8#"
    b"q1gXkavA<gZn-&k&QHHHsl_a>de0Cx`XwM4Ad+WnylI+r^3ZA_H)XoPy71MX**VK?aM{>Rg~RSf;gnJ|Q>_54fm@gQ_#A-GO@Q;y"
    b"XE_x@O5mxEc(Sm1b7k)>q8WZri0T=!d$X_a>ac{;zJ+K7B889eQoW6{y`JFQ!T*fFgp-Ixlvm{}5wko<De^vTs2Vh)`K2(NUHK(P"
    b"(R8r2);o550{oQ%k~9FqW3c7@$SQjg2#$)b!UCSrT_L!M;APFL#8{i<$%peCO|4Hj1b~)Cn}$k#z0nkTwyieU)Mr><xdW&3&kT62"
    b"rC<&eHX~BrX^|@vrnl0#9!5v4B8%>o0+4dJf2J)$iWV0ij%>$>mp-BpX=ETo{b*|^TJT;~g}Q|r{kj6*Q#6e}H4X;Dwef_tFSi@="
    b"=2$7Z66L5ZZSs}?le?_BmnPxJ&%-G}EKToayN@T&E%^EvFG!$yQH~6MiZ}TID!Y_SV~~<y4Hf+jimHJcxiC=XoSgjZMPP@TxqgAQ"
    b"A7UtX5)3`|d-N+AFr%|>tj{kC0koBR6^3M5!4q%0+633Ci|qtSUyj7pF5PTwa4JMo?RS4(ILdF3@6jw;8I#1$0ia7mEV<K$<Wz>S"
    b"MoZk(7GjL4#)@DO#fE5A8C-k~6__qxnMcj3n(KGHhaK-<tc%VFaPce4oTAgRSq51sDd};V>-HAtkNfI0_DIBR=HW=k$evlb#XQe4"
    b"+8R{c=c%5xeKlc$q3F>_9(D7^6=x;h88Rn`!YFoWBi<xBzi<pdy*UJNF!f=81pEGYe8xg8It0k+6X+hw#tBR*H8c`fmVBQsa3j5r"
    b"Q>RrJ250*tYI+D`n10XqfxDogAs)yxlQ%JWOY(z|r{f}e0oK44E@mo^6*iR2y%|N_v+gY}<SnTICJ<5Q(D+6>0r%LCHL`=#B4|^="
    b"if*JHaNspcvUX{AiHHBXT;}+PEd?WKLd##RFT^gr>o+j1veCTU=0U~k;%s-TYFEU?1qK&HA=cA}c+>frY>?M;e$WAcSIlXd6@v3h"
    b"%#f}vQl^wD1|!BT0mr%$sZ7LEJT$J$HL%mI_--SY05B5TWIKe6V#TKX)71!9U;*lEA_U7Z57VKtOD9OZdnw?_zlB2`|9@MV;P_!h"
    b"o<6TT@YY*6`C0=33GXsU3WF{(h3TLk{H5e1!Py#B!Ym(e>PRAFz)HZXDgsM_HQF?j$!cDUhg)-<T)i7JKI5ZS#l;C0005ZeJh&Mk"
    b"=UwJ461#|pPNFfitraWQi@YoS$`WR#5Rii!h<6Nby+dS*O?vlCf{&GUYZPzcTya2k<Q!tWXI$JZ;cZL^Gk;{zIsDk*rkrOXGMhJ6"
    b"V^7m?)4rX~?*R);*bU$%IXzU~z1Z-VV%VDhsE_hnv<#jEpuFUG`-a7Ev^Hq7cIcldNsN=>iNSj))pAtECn#t&M}mib6<iQ*!mlS<"
    b"jga`^Ib7JDt0Rif7=f*S2Qw38HcCJW;tzz~-U`-Wz5^c4|BLRw^zjYlpitGoHLVS?fn=mPN<OHuql7>PtD}LFaHkb=^UOV<YYV`-"
    b"`#pt7H02qrO)^>qz^IL)34}APd%1s30o8sprcd8sOim3&?sT3Vdeb5&%jflv$_;X!TRX%?DDB6Gre&R;9qu!XUj>6=?+9g58$6Ce"
    b"kbb0|aYu{qDtY3g{i1u`<alsWsrrWjU)R|*3=U=B#I7v?!qxj_K;h!>T{4~uun>1<NzrH`1;fxdAe18^D#CY|g9?kJCv<qp@?f~s"
    b"OfVgX?pX3qOr)=de`+$>BDYb@5f^E8QCYG#T1WXQ<^v6G>e>%)>;jT{kzu_PI0XqjZ@A+1sN|hIbJUNSxu$#p>Co-CokM)q%gwPY"
    b"9L)zi==QVm!m7VE_<3ZTBvG+V(N6U<q7ADeDUIL)p#ZI1`JM>$8ICYuvt{GzEdm0Z`f!r_ONPfiSo?fAUTw>w_1tbo4uP8Gnm3-;"
    b"eBLqppMy)_oz*LvqI$jcVJRUw&a)jiKyP?+pi6rg7eG9}J^$t1;P&f;E;Qc>?4mL2Jk~s+)Tf7X3jV+0WV$MifJjT1gZ}lC=L!YZ"
    b"z@C)H*}X#4<>q}|g?VB;FU6#Qb!jy?Zd8_!1>;`U4lss^tj_HbbEiuWO)ksz_~Dr{3J^oK{6L~eHioe90PJ~LMxW_GFp`by&ONQm"
    b"cNe06@NSm?+U1D;Yvz?#z~Z3V>y0#qhfa;K$Txp^kel-YO3q|?jqiP4Ys42G|DKVan8FL&Z4j=l+DK~J_E0(vJ~2T9M32Httht5}"
    b"uv!WVhY7_xx`zfT@1)Th7oS^7)2{#_{j7r+vO_fA0@IN|zdxnWxpQ^D;#y3{w%_)boRjd|JZKmqhm|EXPGR`stdr2q=p=Tb2J9hw"
    b"G@-3OVB~_m5*k$_z8`QSHMI63=__{7yQit^lZOd)MC;&K{+u1~hS{FW3SS#<%!0kRgvV$Zv#XMiyMYouPzemcrHTA}?k7MKE3_fO"
    b"oWsE3kc1B3x>|$AxpCO(4hXtWOy2~iUf(AGr(>-X8Adq)z5Jd4>}y0j(ll}G?{<&gL&d`As-DR=BY>Q4C1_|T11AIu@7usuFURmq"
    b"vzok{z+YuxLt#4^=T9Xu28<F`aa4IK`tAX*8urmX`@YM1QB-a%ZJ5LqQyqc9p&;*yOwhgN8S>;6aor)^h%5<rvwTarA4xwWIiIbW"
    b"p^OFkolbzD!Byxh5WJnUBC$$Aqs0mo(@yYw-p=M;joutr1SK?XN73*)=usm-ar{Q2dIal)m@K}st(-@pTnr-YXncSQ%+*=<2`05s"
    b"U>ktqT6t^YMX&2(`}p5|8V)uJ=YMV7X;(Qmi1kNpszyNYKRHF(D3|4PxjW>zi4)luS)a|7#oDQ_y8S-Ka_|8mTU^{Vwtmb6Z!EUW"
    b"3WQ#uSREmn)t&p~i_jngY%i~bK>86Ns;2eEAd#%@AcN!``%+CN?-=w?3PVcp8*Zsg;^9=W#X5YWKJ)9O00hyv%Y4L(qHyWZSkmx9"
    b")6g!u6X8jBPYZ_KJ>&rj;e<{9$`aPU#~2{=<tKp&Du^7HVNyp&s~+UQJzLf;%MQq(Q<MVKL$Ms~vsd@DZvnMcc%3foBuzf9P^bqS"
    b"5rAZ`YXhe>#K0X$)0u=faj%msFMEOk*!~E_VNCwa2G$KR{Xbpy8+I6GI_?lfS#b$PIcZS!Z!yG?_lvL&H>S7xX)x`E)*G8O0mfn+"
    b"&h&K!pjMkCx9s|N>bY(D22i&$QX2E6NBq@8u;v!QEd>+j`d3utK12F*M0{nxF@0dj9N8FLh6nmksyJjaU3p-%MKg~;>~w%omGTM<"
    b"dD9U&vZ7&eLjm=fv<*owrhc#SBfXL>K7Jm^#-8KAaxD^YJ~Q0MWP>Pqi8!*tDo^D;icsrw64kROxyvo>MR()J=E_01(Nl|3f7uf^"
    b";W*OL1(mdB=;5i~Rog!nmY2@Vg%_3>S8bj0WD~AOeDFqg3HRWw{X}FrE6TQNyF^bqH^*z9ZX+oZl!~zBMm>6<c4?c=8_&}OCWLmI"
    b"K-j)P)cWP3sY~J&*<~|(?AL}tEvA9(8+yifIg(RP-VocQ{Hlg*j5`iJ(&ZqF%46{e`r6p0gp->1$sX|=gew_P_2}yKl5;WAzS?DN"
    b"J%%f94`ev@+J}EC7wv|hwBBZHn&c+<n6?8Kee=HHX!BUM|GDpb0AMe(Umg1}X<)!0Jg35QEFqY8)#VZLmfO;F4l2%V{k!mlNjSF-"
    b"@yXI=jp}Nb{Ht;bV_MC)2n6Noipe568{IEn+C7Ucx=H;JddP8uZl9eTnO`*ZpN-lu<`rDz3#$QFWaFYdx~$-x0Fmq#HP?tQP<_K<"
    b"VDsMj|2JGCAz!6bzv;bB5cz6oY@B{w>J8b<M9;;cHE$JeWDVKX*E$fr9=kgOugcLvqWzD%lq(gWP=DMjwS5}CLYiv5#_z8<5v6bO"
    b"{54~4`)<?x&ojDNOKkH*Y)!gzHmt@-C9Gbo%7<7oI##5<N+t^TV;UNbgzIPey8+S}T#d^Da%wf)_iAN1sMzHZq<gggL}QvGsn{2z"
    b"2v}by+My*Ch}^C-ia;+;xqz4)O85!Pxj>&U4^Bgkn<N2uYC~TPW~BCWlP}Ki!v6J^mJg}q2$)YB@vqs?VgdPX^}`m=0Gj&z$=xxy"
    b"q-pG9OEd6|TFCcyTYcgqcR=$D2$hh){k`|GxI6tTJ(B|ni`X_I+!VqW2;`C3cx6=7QrOA3k4@!X7#-*<$6%#u&oMIF6S%XTS2<HD"
    b"=;#}=m=QtW-BM0Tc+9JTPlRP8qcVc{KA=|y#Vq;1lztuG{Iri^E_NrcJZ_S`MoIl2G2#N)qe147H|N)7_QxkZfE6Gz3ZGD%9nX5k"
    b"(F0U>81x*l$HA2DpBmx8r<XTU4b!C2vjbiyC%!w>x@Wo)MNyFeJ?hy>`1QkIz2w1;N6yF58VcxDRqFkBAe|Y8Fv@+93^6oT;+-Sr"
    b"1iL{wXt^WyZ0om53>txj=D!HF>TSUa<^4X4=(ut`hx96cqPDvJQn*ZIz!v@IMTSXiqheHK2wH>@a&FZ`io9KDKLttoRH+lALYJ0Q"
    b"BF_)26ykIi_M;J2p)L{usTri4x(x+r`zD6^yy)*-soiqyc@M5_X^G(+oKc~3jgbfNY*s0X8tUf*57-?9s3`0y6f^d?9#oC9P1-FH"
    b"8W3r{1UT6)2!%DBAb^w`liq@wI9_FeA%Jd*GOx1yNc_W`oeKHb1Od8{w7VX2pf2Ba-6}fAAvd?KbO<8a+%M$z8qt%{_Z??`)rD7Z"
    b"vxs)2($8t5!)UGcTV@`=Q4gE`boL_G@NdpOF=)4D2>@C#U2+CU*Qs2Nw^C4!n&|PpycFR^XfM<mZ{6dnBf;tcGW6%0doCUOHI`f2"
    b"BY>mea?0@m9H3zcEibQ}4^ay=T_ACdfJgzbaeuXq_k^TF!bUUT0)w`n0Uk;`(horU<Xbe`M9xEWz>n=A$SJ>UVV~W2sWk6rnA1vz"
    b"l3%S=GZN^tcvU)IkSHiRrZNjin^@(j?{BH{*8y@YGPZO98jC9d9c1t40Vh%YZuX<DXT9|@z;%N?bwL@kf18X+?DS6ulSZd9Jwu!H"
    b"tmc|uKRE0>X0@WBzl0JaJfZ{~S8roFfyb*P-ye&#i$c0!1nKaNI}$wfHK`P)`1x9n*yp=4S~S$}PIFbv?`G)5mctW$B@EYM>Nz|d"
    b"JhEauBC6~alT(t6#436#t=)7@*842frKupIjv2SEbfA6%`}%kt&X0$q3MPV(Thwexv=FMNtzS4Kw6_&8QDv+}fduZ=k#5Ea>31|g"
    b"A8ipi!lDya?^it6#oth+<X$X-WC<jV!5%oviTUi-bs9{hj%R*QWM6v8XpjkWvyxev;CmF;Ofp}bB1WKA^y*~lVI@Y$E=Yx9#Pq{8"
    b"YPV9XXk;LPSd9#4GA}a-$0~p|BspgPm^)S0XqRM5DEv+>taih?3k+YT7VWX=ip|>B99(=pEV66NGOtS~&cBFfAME@?<J+tQz^w<I"
    b"FO8y0r|Bxaqe;R^m;`uq^Jqd7n3(L;&a63JlIJ=tuG>n^A1E<348b!ViwqX~vuz!(pyL<qLreW2IRnWL&}_-=S_8WV5N2gc#I6Qy"
    b")YD_>Lh%WzGst}F7<&|z+Arw<;N#u<ZV1<FT?1}YBL+C%4nQG1zbLuhG^kQwIZ793#&viNijnRyWa$76HA2GpP@XLAoF-=F-v?x@"
    b"9EtVVc08;5;i5eIayeGnOo_h_%kA;+d6moQsSLKV3uLB;U%oH95XASalR|Re!I}LIZp5C;N)ShA76c*Qw6@V~H^7WO;6x>3!xX<P"
    b"mT_;i51AiO5Vsou?)W_IvE<Ww6Btqn-e*a{CnW88S1E4RlA3*16fI(Of}l&kR4u~q7#2D(D$E&`46^x1R^l4)BH8j~9{vYb#+b=a"
    b"0$qzD3UVRx?3YP_YIaC_PtNGlxMr4%8O<PWm6!*_PnMo+bRo&2WS#obg#G7ap3fWuV@K~WsFjs%B8@6ATQE`m<dwAZTy>~@X)FFH"
    b"B=L^l81JQXWv6`~sL@SN{)>cS@&VKU>O<YI9>&H^(95Jj+_GpV?T_?5^BdO)f&@fWg5|%mkOP|c)qT9Y_&6lC&T8tT&`e;nS-}Zr"
    b"e@y*+wGafqY5FL0=|}Ew{m4MUhEfanIKq)P%8?_ml`}HtC=FpHn^LH2tqDZ||4vrAV}LxT0|S0FM@1AqgJU~YgOUT9I6?jXXb4_h"
    b"6n#w8C<p;3!!K<$1HCkpTm{<>Ok!{x%_1uv_Ug)wW(1_jZ8c<(4NHJ6&A^E1qh<1lyW$DJaWON2usiQ2!`EGvT5FS*sxmTQjhIpW"
    b"q;l!Q`&OS(Ha16k{{aB!U1IXfs1j$<1|@3}qkv0maWpx<hGWJVJL0m*QRuE>_A)4%NyD>_s#PO<>S-+np+G5bT`i&;;0>S`awx@H"
    b"1bE<xV@mikX6<-F?u|0)3r<28OcKm4B}BFR0kM?4keD~9_LK$hUdG|Hyz}R_3#UFLuEhg3*<OaNG>i)Y(pU0%#=mlWFPxeB<(l!w"
    b">)uJzJu4MvN<Z(jHQroh6MW6pP=rRhbLd+A)_yTj?;hpXP`2Yj;F{lYH}@c0CkMxV3dM=M7qct$Klyk-pVAMYl`$jrxcjE-Ti+?;"
    b"b5<DvzSH88{5T9!-advZ-ts~A_#gp(CcNK)LmDLd(XM(p+M98PVd?Eplyf)54qmu+q!KCB(matoWg?YzeM+36i)_K%r66F0Ont2N"
    b"ioxv%Q~`jyr-NoHVo|mR^=?Gd=bz!$eY;5QCTVi7>kNGre8Ozq6^dCnstsi5iDSFG5xpS~18T{iwmZUhd^n6am<qE9$Ib}P8@J(M"
    b"z-a)H%}=*TXwHidf^rK_=aT9<W3mzWFP7jQv|YgsEwB-_Z?e2bTu!MMX=xm$RO{vGyH<c6cR`mC<(hyx?vu^W>k^E|t&L7OigaBv"
    b"O2Fp^17dFRs6tWu+0B;$Auv(IO?K<2*{bv_nD~5cRaUjCg`?+C??kv7M(1A^r+_$W4qOT3#BsffrA`C6^dk-@$YnukvCCXM%~ze5"
    b"9jPk7cS%L>heN7Gomz@C40k`&ub7V)h=>}+_2zBLj!+WG-G#B+SpS1&n%0Hei3VP+J~<`%<pxmFj_M_rAH=cN4S%-1Vw21B(1LAC"
    b"#_GJt7(w!v)9T3Of@@n5^|@dVpoat*{U4?s?h*`iCeE;=WQNeJhx;RzbW7+0s%5fAc1k2s>kt3{c65it>3?=`00G#3fPe-73?A$u"
    b"vBYQl0ssI200dcD"
)

_LEGACY_DIRECT_RGB_LUTS_B85 = (
    b"{Wp48S^xk9=GL@E0stWa761SMbT8$j;eY=xCS3r3kL&y$|M&mYfeN2=bA<XZ5vFOUkC6-HMWjQv8YgM6?(@>AA>7q?VN|zz5PZRE"
    b"+AKC=)vh!MI~h!=PaSkrCA+E3WQ9Y@zl<$bNe(@D;QrCw6T0U^@5t=6{a2ZOo6A-;I6VIIUi)7@nwzaLT6e(sHPpV0_GrC^GoW{T"
    b"4)SubJ7zzDD#YcW21R|oX~KO;b?QDR5uDxY`{I!V9e~_E9??Fp*t^cekKZ+R#B@1kB&Vf6@W*(|FG!}j1|3)IqaBBakV@#o;r{E+"
    b";@XZTyE#~h75O?D^X@WiXZf%kBHo=Gy(ZjAlTgx^7om)cUT@6m!bl)U4XJ?hA`RTq0%g8Hvx_NJG68bn`>LDB`;vDkjKE`9(%KI<"
    b"`3X;2QS)l^C6zM&7NG>~uygjU$fK@6s4#SiVTtkuu84kvIRqoKKfOU11B=cHwn<;~B8bnTEQJDux{VHF<NA+UWsHI05nx6~?aOGM"
    b"WyM%%O9WO3byxf#Xj>XlQ51u%l~h#_`)!NmJ;?IBJj~<4!>gUH|3@ZHpnd?;J-u0xAkdqjoH!8A9lU%cOqcm>AAWZqbbsmA*6-l7"
    b"M4%p)R_~+oquaRBQM{n!gQqd{+sy?eYMvPe>0HNbNu@OCM9O$O*$;7;a^U6W)Wk>C`4rRX;hrEY2wXxdxRzg#=ek}qGcjv(HyHPO"
    b"hvJHQxi-;o#|34eBNp}vAh5#N6;5(#=if_kXO>^K@AU3WK0^W}=SA!wmnAPx_!HMSCQtQ#Ha@AF2Hf@?;ln!Z@k2DMm8Z|gtdegx"
    b"KC8V4g0F3z_E3yM;O}igT;T;{%TlIt+os984*m>LUM;Ui-W3bI*;9SKN@_B2gTsa#2suA6!6c-MV#-u79QP>0Ru2<P#1BA1h_@S-"
    b"nf5SimB(A4jVf9bIuDss<}^~nBsdYjOVT8ecD2Noyz!2aFMCd4DmmFUm?01+@OHTt9xVEf$K5dd9R2iXdtLn#S_cp?b!s9kT-f;_"
    b"@`8g=eRv&M#NMs4@U9t*@FCCfCXgGvJTT(mk8>Il&(ll3w4x0G0&XpC14EN`1wA4!LBiE6tHFCYK)hiFIEUWA+k;GM*3d5>pnc@G"
    b"LK@n-*(iMZd&pB-6Zu+M*8t+|PwW0VWeWX04^j7b&Ppc_71+$-O&xLM<Ajr+G_7}PuC-E;2alO6yFK6TnJV1Ok3<KTnR8S)Yt6EF"
    b"$gk0V+nMVs4Z+|d?XvD3#pOcC^-`^*cAQ7h?@LJTXr!^St6hpNs#(hBgTTDyY8B|S)F^GzP~j}i!pwj2pcYLilCBVKHiV#4HOOl5"
    b">(oR}P@A;gU){i35H#AfE8{m0?;8f7Bel|EDB&lFOE1^BrGW-}tQp%z&5H6c)#<^|f!;{9U#DoS<{TA2m+P3K1zdU0ZUpY+&nsHt"
    b"R^@x^xzZ9OUzJqB$A?!HmSlEVKo$+3w&twN`G*u2K`_q&1_Tv=wlk?jkG(-VJg>`MqX30$&+!`=2kHl$i6aeMFJ~Euyz_TeDQ8jW"
    b"brdO%bneB+%lbsEHOY;4y?mJH6Un6A!J%@WYSvfs&Y!(ugw9E#U2`QV!tp*cWr#?D@jEFn?SE&aS0xi9?7W=n2J=;XificUoQ#z|"
    b"Cq}lamon)q0NE>OYl=OgMV~q(<`t6qmRP;oL}D-6K9Z??fowZxEb-j}*TbhJoyLC1wZ&*cBlln@2<=|nrBgbO4=7~?|M@+d6}4Ui"
    b"(DVgRUl`Cd-mrrZE842WEjr>otL+k;pT9V4`qb1UQ-KBr2Ur04<-fDoL&9rLPp=~8X`G|9o&tbXqu~poxj%}&pUP8cbukf_Gs=RL"
    b"PTipJ_F#UqmHgTikHcs4SBW#5q)fTK<X{zip-SkG!p!A0U!`#DNHFelHT%5BvSR|&m}1dBU~8!49P287Z=3sYLDAB2w9^01IKK9z"
    b"D<kFK9$p0mv$y3^RQ7sHY&f$MF*~PK4E8)Ehb1NwbEEcyi8b2V5$D!VX^D;eR(s)kQXAmORK+N(uai?<m6Mz>3L+@vq!RI!o71|@"
    b"PmLxOo_(Ny{7VE-x_2bJTKAlEYp&=BrYI4}4kgWM#;-+<=ZN@lV&clJ99&sWw!ZI$%eLct7Zy~~;6w6HJv&qTJzQLl_8$=tirBAi"
    b"b5!7*>KF*JNhFHM@=&J_Aa$QP<w7)7Vh2X?@H)aMDIq^;Zt5`JhX|dlWd5B?LB*kkTXiqfeP1q5I+9x}5+mGeTiOXvv7tCp^`f8+"
    b"ZZ$~K877xLN|d}k#129wZOURNRrks5p8c=gKe%HAhhd4xcz~Soh#2L1&^c&vaHPCVUhVs_iHbTPUsXvBLG^<N9$iWsjT=Y+4QA#B"
    b"=X7JyZtPu+MFk=BZNrEs{I?W^bK*KChV=867$e!|C$UnJTSj6z*g++MlYgh-8N>0Lcx@L*Uba00P@kbe>Z+d~6N!^AhqCRH1L>`q"
    b";WwSAqqt=$-7-=I(<+}}0kA~%Eg8Cn4xE=??W2I^t1Fog`K35(eOj?TlwI5!3)nXLvWtnSXpv`8EVqJ8h-P@TGHK@jQbLd{cC7vs"
    b"J~(e4;;E=cMg9E<7bIeg;jVwK9|p8I8x$#~@uBXFjv`2hG8EZ-ELPvH0<a;$fhQQC@_{y0`bri6vuL7m;>79qZ0sZ6U{e5lI(7Si"
    b"5Hq2MDUUeP|0fIi*z1t+eWU_sqiWt?ZCCzni9G;(Lmpc`uCHpwuia;IDwXX6Z{*Y3u8zo-i+RC(e%e?B()IyaoW=qa#aHrY6+RAY"
    b"G#v5xUjcRW&>LO>Xz1QhQqp5=(MpFEtP#8|wts*6L)1BXhvXVX7FS0+Xu|D<_l-pO3GM@>eWw5TfkUQEjB_Xz<v7Tn4iNbO=SBT!"
    b"L6E1Hl%ALOH{S6|1#?;5N>^?viT(}cHwXqfb)@rg_D6^e*iIQ-Vh~=bX=yvxM?ogK0zF}=#(LtfA2kNHF&(UjdNd0Cnm0Cdxv$i;"
    b"x*thoujI){&H&{8An~kb<rwcbYm55h5V}PO)Lye%OJT*~@vD8Qah8||b4Q0p6J|Z4eA!2H9=SUE4fDOfTClUQ7{60(5M9By)iecb"
    b"TORx}Aa!WS@oG@>5Dv5apz{#JG5mE82pR4Ka6}ZB+M>4)4{Z*+X&z}5b>~ZT_iBRB#pdZoLQ!f*NJRAKaD<$cErh>OAGzV01+>#B"
    b"OjjcEh%nxBioj7(o`RAnaf=Ysf-@p8>nK~|?JSl}^W0;`DFfCHs~W@rns>bCyLDo6ifXh{t=z^+1f~{tj#&5F1#6}wIqojGR3F~k"
    b"qt~MHj8mdESxP+1EYw6`pFhxNxlMOjGDt5*?*d-uOo(3Ub!uqO+7T5RO3Ym;4U1pf1V_1bez<|syl&ej$bpOTYx8&|UU?(V0cE+c"
    b"nw>#|#ZuUjpU!mj{tL5~g*q#n@xeEs^>`#jqMae;ihD0h_IDlw6A74LPTYvhtRa>yka@)6?ELOxPlSVfjGGPzPh2$ah1HM~{m&r|"
    b"*4LJGuPEOqjw;Xpd0(X<E3iGtv0zPEn@|+@*D8kN@0#Gxs=aY=aOKb(>-6mrz@UU0_8_&}#)~hDPVmDbZ4EgYXI|p0|G}1ErJBzV"
    b"?E$>v>+yBQTLVklifI|(eX~Q4DFBC|+`V|?1TTBSwE~3dq+dq9_d3mHEm^gzr*4RM%`%ov*+2=a+w{3myHUB2YjI3zp|-hk_-3Qa"
    b"?w9rvpLYDY<}MoFp_hM8@<6~W@SipPq1WBbc&MpN4IqA2eR3}WB=ucWcb$(BJdV?OD%VoFK#?Wz>vp;ePqLr9?E*Gl3gs3KoxWP1"
    b"(eW=5r^zY?b|iUxp0(^FpmSWrXCenqFx~p(T+~U59&>~q%zG>($Tjg31ol$!LO2ph`d5Ho>v=}JCIgjK_uW43Ub;zw9=P!H(J?JT"
    b"OyXBVh~ad)QSR<L1w-yj%rDvK16kv_CHx}O-ZhvFzS2IP&U>XuA*P$4a;T1g^EZxp1$DAQqsgWHg16r@mcENO8h}bd-vtwy1TV?^"
    b"@{_;e+OFQ1_)cUW>P9P<-fdjHcRFdTek?dfd>H&z=&qd7oqxn9&mPtXDC+i0c?l#>{026OE?tl~zf^55orgMu3e*FF4bNGM;DGke"
    b"Vw$WNet2|8ot74U5|#I>k%fu`uve)iQ_1kVBC~mP(u3;Us8e{zk)$cHGs5jXJX}I(czgs#!jcHhw0dmPfcu3r@nt$j;+l*-;Sdik"
    b"&r|ji-MyUU63sYbDKet})DwcQ92!hFmF`k2mQh(eRIoutnVvu644&QE$T@AJ;K{7UMC7#rQMp)=+CoT@GoXOEGW8@AlPoD0zj~bi"
    b"^Q^EWKZ_K0u5alJPB_{uXSAk4#~hC#LJ9ew4Km!`Qrc?MGU0zwmu$YRWbh2Baz45S`_m~2p@35H)3UO_t}(DPB%;7Pe*bb;gO)N7"
    b"502*eTbMRYRJINsi<m9{ZL5#=kkSoCr#WJ-5i<jVPWU(xng+yrKzr|aQrKNWg@Rt~tK}=ly({{FNCe7^&On>R43+DHj>t2eVB8yc"
    b"jXw0aQ%s%1Cyu$IPyyT)Txt+b6w`B$Q@ZTK8Rv;0d09enV#<OY?I~737Avxyx$<r%=a+)yr>VDscITq0yL7sDd1EjjYAlmi1QeJP"
    b"q<P2LJBJxL=uh2==S%9?7lXSX;6Z3D%2-YWNd>-0?Wf7FEAAutxlzbV#HWH_a7;d*vCsNER`YZc%rvlY1Lr5UK<Cbs#x^Qb;pTIM"
    b"QC4G**Ews3%+In<0fd>M$NgG>u`yBX*qR@t@>x_QcV59Aq#e;6yya{S6p`MoB;y;%r-zP{I&g3ahk$ke&1g4-)0np0p=rf^!bZKe"
    b"Jp4%nj?)3I%e3Gl?`&e#qz<uXs?ChQ<0y2Mx##N#*po|A?d)Yf>^DO5c`K!=AK8GP7pVeqcQA90e;gu?Mj#qCzCQBG6#QX_lu1MF"
    b"H7M1Phfb7>=`)Z>#qGvhyyEQRET-&fZ07Go`KiisvxJ2qTE_aPmX3|qif}8H_3W41E}t!uq--cJw6HBneeME6y?G#WcBb}B;W$mr"
    b"4Cg4$5RMo1YdxT}Ua}+9h4&i*Y=t&{gQDB?2zKW|F;MB1MXVll5<!b4LP6+@g$%#i22{Yj7G$NfgZc+SgB61)7cc|&A%<TWXY{Hd"
    b"Yd5uyH^n3dd7G<i0JGOee~tZL<K5Do+-Rlhhcq8?630kC52?pWy6dx%&hW1D6Me*gDj|@l&!u2fIdf=v-$Iu&hy0X)h^FS&8&t6E"
    b"q)sP$7W&X^ZIl}rLB+CN`LRcdr*}M$&H6e#9x_;JEa!;M<)evut?#iigx%=x)#froBi4ni5%hUcXi{{CZ>zS`B_6EVeW|r7D@0Nc"
    b"e1B=ayQOgx3iEZbq87wE#B6kvm8mcF3SSag9Rf)IB@Ac9*`0$l>Tu2ybvaEJ`UC?V<W1{F&O#M_h)w<#fEc5{nFJb{hN?>waKD$X"
    b"@Qs%Qra6ZoB26}81<f#0P=lK>;gO1>#8&|QJ__>Ra?L;w(3uV6T<yiLZ4&RvZw$y~gP4rNI58vaVxCwy#bP~(nuYVw7%k2dGsH|%"
    b"W(XQeas}F%JpWPxpFeWmSeke%Lg?b}Umhp7#Vi&_2G~11Kp<k6AE#g!x0cZE$X79NeE`*!`&Vyj!!6uVsw+%=w9km%sAt!z#b0c2"
    b"EAqNI2#sL}mxE$`?5_BpuPF>db+sK@w2D@bD%&~<y6YR+{_~|(_1*!SOVXs~2kqGq#8zJWWXlfVLK3)K49iMD$QCVWpFae5d$efu"
    b"HS#1w00S^=7H1h82ANn8kdRe%+-PaBKC)yCtV`!GvzsnnxXEW*p+<w>@EY_Zm%|*#0nIxo<&z`(35y}C4_RZEom-mnq`=po-w8!7"
    b"j=gV3i$4~wJvZaWhxz{x+M7M4$!Zm+S{Q=oXAYbb#2Jz$8bvQNHjZ|}ZZ)lekIj`s0GXf#NOl{GCRs@&Jz(ggjt~R&Nq4THY7$#|"
    b"eT5oGe)@cbh{HX1{tZuCy{*azLY8Fee~T3XbHYl$D(R8-L+R-E%*;ir!k(C7RCfeBug6g>={NXjg!#>n$-SM%yKJ{SJ5l8aC)f}B"
    b")MI`0m9QvF+>x17<UaiDf4*{k(N6ny2>$zW9FzGhu|rOhPiKBPHC>g$Wnyiw?hV$-S5X|L`HAU_ox6P@z!ra+O^FpF1w-aq^XtOb"
    b"Sp+lPv)D*rXU(wgJ;B1k_AZDd!JeRLEskx?@bhm1<OiBraVO%-27nu1A758s{}GJ8zE0o-vr&9;;G-wT*ozyKi)Q}ZYans=8MMDQ"
    b"un$1>3DtF^JyY4mB__!_>)`nXtSC!4C#gjvcjD!2DCOmHY5)Y(U7&S6uqiD}u|QWZffA-@Xr=WafLFfoGfGUpmZ$(tcXIqM^Wr(7"
    b"ON&v{>rdE`&CI=F+;!JiywK`q!UCyL&%o6rT+Wgcei%7{K>g0`*9(3h!g%+kk`4UoEPq2qap3>2Lp<t3cM2PYMjBSLS{HC~_VS^a"
    b"jF70B$<@XpGu-MqpWe*FP}B`MAqf$wrZd}QW!UD69Ld*LR>|qKnSznKA!3}Vj)!kMHUv@mY*MZsP+R>T<(4vMia{C5R}Fl(sbr1c"
    b"W<WWq*lB*sNhOgR(~BzhOeM{rg{1@*5OIekXNYCS0%X3WDsBPkWcv<8V9aMj)Yk>3wnLg50;iQWXOh4gI548Dx7snsa?&+V<o4+I"
    b"ekLD7$)-TzgR%mhsi1GGpJX19<+DacsV6@j6RMUn6X)-j4lMCmkCCIY3P9IrihcDv8+t^j!>jh_k6P$UghqBT3#*3)B>Xv67VM@!"
    b"f?z?Uj;m?oKc&*v)-F<t^vk24=+prlS<j8X{Y^2Icf5#5TD)m3MdFL*hHPsZ0Zb(xhDM(sKMpox=iuk8Duk;i-3?WNX3iugCj6ib"
    b"JaWJtE5mNoL!M`bP@j|5Mh&tVbfd5{J`y!!8dFs}XGR&YF`)y|h*~)jmLrq6ro|8FkwPu8Iot$hN}p3RJC6~WL&uOs78K7yo<y{R"
    b"Iult7#zfpN#SS$a_x@QR85p}xPhu>3GzxsCXj-D#mXdi)OLm1#XXX7AukIW?`K+-*QsMhR;-0n4g2&My#9fz^@6I=+=xKArUG2<5"
    b"u~Ro~(mWQd0diySt?3^IxR=??9h>g%FA20~+yBMY95*f(_C^_ozHWgqebZ!t>~AN%M@bH)JI$M^(&DDM;5O~O7fmF6&BfiW^?wa6"
    b"t$tDFqd}}_vb(Sb>M(@`dVTLVU^=sdsYYuUJl&858+z23uOFb{YrOuhcZ3gE(yO50y}%pkw$}T>)o#ldq(o%@V5|c)!XBLb4hV(`"
    b"*mqFI9^mgnj$Zq8_+idQb-Kw(WBtnQLpW+6!($~+rtamVC03@Zk^Tgk5gny52e6C#_&pM%kKu~;q-A{-hjKrA!slq|x{_Xw8GKB2"
    b"T$O9%U3$Tl`U(KV-6-DjW7>lVI4jaK%lH4?o?62>5gHSIG$oP61O5{hOD8EXw5{F)kp-u(m~VlZk$DITB!l<|qQ<dunQ*alZX-`X"
    b"W=jiIgIC@0w|$<USbx`qv%aHiwxhgWA|f4ltg6p7@BL9<C4#;KIAXvj96Db$%^VEAC|ny$pOx^F<k-pJIgAS4AJe2U^gK;9HI;nq"
    b"2J8u#J0cUevt!7KU`jNvaN&~lPE{2t++w$DYb5v9#|zfIO^_22#P}GO;#7jtFHDHM>%K>Qn7h+GoYF^&mvFL@L>Kk6)6e}1mk6uV"
    b"VjO}WHlT*~Twaf5)1P#E+D<k=ttm1uKX}>Gr>Z0aS!6&RkxxQl!Aa6NUS@TJ&=*f$VfsK01(1k=fMNrdY=TahEhbY04(Yai-L*+5"
    b"?^KgaOGBqWmkb-})4IsPe06O3cxB>{Uq5@ztu4^aL2q`k#J@SjH@$$7-te;@suWI%;VcXdo6*b`ph%CFo7%j-J+7wIh+>S_6mYcI"
    b"_Bg47PFo#u-jtBT*#^1`+!9!fDJhhTw3e2!p;+m61G=CdKjdeM+*MBM%JYW@Wt3d-H(27RILI!@Cq5RbH*x^H{bcr^-TGb39Y&><"
    b"kgv3M@q`GkfYG_4n_z);D9Kr>m)y!e^5OX0zhl~lVqd|!R^nPngd>VLgk|$uWy?tlF%1~pGj+R`*LPn`FA)QYnP&s0<WiikqUpd+"
    b"ugg#e%TPm3kkT{nI!)gL;4zDwDCfX}7)3^MpEli7u64gJu>rw~&G{m!21dvItOZu@$zKIfAk7oFa8t5)IQSbg;Xspac*)i?0fcDH"
    b"P5q?*R@(1MIHr~R!UpS&vZmGVhF`8oEu`wyT(uN}3W|1^<6LaD-PP8y0E1R?7_<UIbv+|VJ`Az@;+zIN0nf184Mbh;&HL!&19kYi"
    b"(QZ2okL$Akp}P{uZp_EJ<$&0|z9v22waCIJsv*c~F57qpoex}&a=6uAfmD0Uk}_Z`*k0m%LJ`f~x=(`r1OBC8?12OSG^cEJnn{fm"
    b"Be;4nyb>4<J2U$YvyDpHy87Dk5EJd^_f5+DSzv-rOj=f9z?0clZeq;+5)%e6zPQ9ERf;e#k?pzpm}=6#+Usr7u8lAlGH^Pi%-5Z$"
    b"f>6yYD#Tbgnrz9OXQ+_$Rgxs^!zzb*kyJ0RFtbyiRyRk8lG-l`#mfRD7^gi)k2JSjSv%<}P{a}7Dk@B1beAWz`A7CvmNhD$pWwAq"
    b"q5C4}dlNS&GD7nq0E~N?2EYlhP4rss%j9i`EE)kz))8EpZ*9^SGeICHGMfz`LI3Y3{wR|;YmDs;?RCsL(Pg;nbAEG#GQSPnNz#2d"
    b"`wPK3mAmlOu?pDaqYHQ<Q#kwQet#K^KZWq|d=CoV_MA5`p`qaMw;eE^6jS)I>x8atMu_@jRDyakG$Ke-i6~`+$0A~h;r(CrV%{Rc"
    b"?Ih%ZaN!QxB8Y`d51m5WPvz;$_Ecl99feEhp6^~EhrwRiW|R(PC4Z)H)a4M<P3(*^S#YTaeJU4i4ayj^K?)p@COf!`+nMyv`kKG_"
    b"a-_p(66Ekm*F$l`$KEk-z_BkI!i`x23TlmQ`68}7JSC&K>#&vvdj-m}WHS$s27{<TkAe3fVY6@Zo|nrv#Z{Pka-OT%+TH8i*)E1M"
    b"gIH#fOO#3=o-U2ejiC`BDV7A#Qwcrqqs=5$=F@a&!<vG&HqLK#?)U-rwlyL57DW;K>NI~&m_=&H&f0Th0KpVK<Vv}nlh)m?)E+Yh"
    b"J^z%2mNp&0=CYzDb(%7y-(-&i>pTV3CowmwfJF<pJ2ISefiwS{`llr_<dh()Wl9Ox4gaZEI*AEkpOM5Ewm3tP5S>40-Fl~DBL{>*"
    b"l0-uR)xii0m@d8ZUk8N14U;!mtd`vW=<F*q6fv1gu<rnnOfX^b`d~8^S$BeWqf~;MjhF8$JNBH|OPqI{(|$3ZMv@$u5Q42#x_^NL"
    b"VBo}lq%7uVS$@7Q_3=d0rO<umkMdNi5r~gD3k{!F3tnkfj3+gPry#*nyFPwa8!J=EJt$%QnCKScaorBM^&E0~6%ooi2D63Dft-6|"
    b"K7Kss*NKAvsYu6R`=S*ANu{or5}3Q0u8c}m9yhQBB`8*aA5zJz5o+U~e4*rmPpYAV26P*b(vdjFV_FaoE}>n3kyPcC!_GU2%u34)"
    b"2m@oILqIn?mfp?=+n8>7W{cdCfsX{~M-8W2c8r3wEFIIHh)cMOo6myr4xG@v`{I1Bpv(17^BK&4;kYyHT5#+^j&lrR_H-qCjZ~>E"
    b"J*TG2cGW~n4ZTx$jHJk8`16&9;ltL=@i=AfC}Y2y!K;nEPY}UzF_2&@VpuXlavphGX)Gk?rd@Yt>ccRH<Af|Ru|oavGj`N6NMVzk"
    b"W9uFM)<Q*2G+z=3#5iS4fely!C7VYKL5X?EYSP@w!9#q|lgIKDi=J|yj2hnX#TqQO?Kd0(q1nQq#RPOKiI~ry{s-;<bj(YAK;EP#"
    b"BwSsyZht6?`@U49&}*v-7sG%ssw@SZDaNg$t_cLO_)OH3pd8P+u*T@GzC4NW^O%OB3Q-Bk(6Z(*e+0>~=zk@_r*2UCjWq?Gxso-N"
    b"7sdDx(XG95Uwl?F(|fV>n2Lzs5$OhpK#Qa`4C@r~Ew5PS*mLD{2g-Mr<>XNI>i1#eT9;e={>%di4r*SAj#l=Ld1KO1p8+VAxAYem"
    b"o^<#yIXN}#Ky!?iP&{xmxTS2cQ+~osjQ$TQRYyyr`GpW*bgZhGE4c@?5?9(&ERq#bN{eDTAyQv1xgP=s8JZ(+GCdK1ddzg-5|>Cr"
    b"A_+0oSf-oke7#?b@^i;<T6~2Q3_d!>^1JP8IhbSB1V!lDiRems1B-d0BCSv2hFT)B7XzWnlFv=($M^J<MyJsLo**@uZz%n_5ve7x"
    b"Ub&0`P8+uz@Dc$W(#rvQ6SX?Dpyf?5o(!C0WRc=0ARE{I#&JqjRbOUeuQP`g+w^qIz@_dAxw3P8!r@0xz!=vwkyz$)G{2=z@=(m`"
    b"RblYnG!sK7vGrDmn|n=qi0xk6sy_0rz%L0KmZn#&aAXOm92C^Eai`t)Hn*b{^KvZ)0W6HnqeFuqgzh@nCO>XQy3P9g5PY^hqPi&c"
    b"m>CT#R#i^VPu?KxZ%10xV1F{ep6PNXe+!(X+nh*>PO_@bkjQo&5}QARYq(bIZBcJ#p*LGe6y!#)bSuh8ew#+n^`*I(Fj9EC4&oAy"
    b"Q})OXNT>|d&Ly}QxI7G-D9_;4FyHPIYeRUq`cMA}Dj=;13d)z4gM*sFhgdG0(K;|>&A42BrI`Sz{OqM~krhkuY8$Wo$O<_qPi|$)"
    b"CF`K%RqIx>mz(TmXY}-^E&h%bVEb6q{^>0i44JLoL(NDw4QCU5bL^y$T^1fJHBCy`C_~q+@?MD!79~_P*4Gkk&*(gsHzMffPoS4z"
    b"wU~W_8~~SdZs#i2hw?=(#W+?9Ab$8C0$d+fa<SL3Vc%fv<i0=cN9lPuD!dUnB)fq+ZArYvBYh;PdYfrC^Jt9m6eC&Kbt1(~zgVNF"
    b"624>^W4$dUb_W9`A-?NFoTcYL5&nCQh^})Dt}KN`W8w3wZ)yLR4v;}GF}HtLD0;m0J?**5?3+;h2T1$#65bQ{SiDlkyf?;HoOjA&"
    b">SF63KkWEi*;)IC8PMR|3@KPSW&Ql}e|)g!o<LSe)>@TdZA-&da1eLJ(3Rls=!!36#l9u?+y$^+qF0T_<1o@#Ub_3(vK`_I5(~(("
    b";KLz5GX48@BJAHM^c)_Jx^wRKJ5gy@{imU1uFb{I{#d7nW*l(d{YR6V^0@}nBQ`cdmzmWI5I^pl(j1=Q;aGz@r`dNC$zn{BBJIMD"
    b"oM0)>=sZUxR0ML4Rs`cyhH=EOfF#IBCAVd*4=7;~e){Uq-IdWN(w=UVZGut|-LSP{&AtYy$XUvkxB~P5GhX@?eOit?^BP=%4;T@G"
    b"h&%i|4Q_q(wQ1Flp}@8-51rQ@Qd}owlm8^iey`r9Gdgg(63`vZ;K9Z{@(7s0(_jG+eI%<mou8^9m{I|Qv7QNl)Zw7PwhQwt`V1i_"
    b"gW?H%#V$}d#C9JiT@Ts%55Iriz&6ZUl{23pDGYuNMmH`Uu>Pj&9McDa+8c~(e}B^*V!7$*X9y+a>8ueMwMU=uz%<y%3as&f>AD8-"
    b"+m14(*z!L5tzx$ozGaH+8=VuGM-R?e_t)0MQ3o0JYd5AQsBZr<Xm_}X1OV_DT_Y_Q>{F0`efkNgavuS%BDy{KEC9BH6bAJNM#*E#"
    b"@)z2K>rxbA_%Z%gyR~N@zIj?CkbN{9!bi#SpzTQWUQidYkJn13J_YR!{W~<8cs);_A$z-Jrip6*d<EIbiyCi;gx`|fYksMl8`eb_"
    b"L;UabAxqiKwYz;)I&<JgZ$oGB)kFul5m7)<Q7^CNE1nn%P1VdB8a@9(m%mZE(}6-go?B?ASm@BL^hp+4Y|tX)hES^NcQpu0-KJLE"
    b"w!bS&(y>{{yP@9|e8!QI7c;|2I0Fb5XE0kbx=-0Pq($*{IKG;sh7g5IA7yZgkWARFD8kyk1|}pN%c&Ni{4$wIrvuLx6M)M|kL&7#"
    b"QcTVIpBV&>P7Ki>y^=a3i9Dj-=-9<i=sW571lVRTUwK|aWaBaz7a(Ks)Q)k_U+#MrgZp^z1oQlHoPeO)PS3OG;`PvL2DanglDx~!"
    b"u;$P#Ae?{c77~qiEiDF2R&pjH$$Vb?rp+>4sTjzdkvquQbAU^A`WK+tY`FqZ1EoSB?&r+mTS!7mn05RvabmQ*n8^C~1#eCCjJnHF"
    b"p<GM34J6UE*qGpDR2OB*azQ6hC0?aOP!Yo2%vsbM*S)>k@MNvp*-qRYlpsR!G%!_?GQDkihP;M;`^{3po?5eKD<CdHs)2@u`HKn1"
    b"WpJ|ot_$;0i8G7dJE0O_*iY01EQ{M#@Zi17X<1JQO7{WOA&JFr#6iW@5!@X<zjR?YXEU$Hre$*=&*aV@^a!>TugQgO7qa9)H~Gzd"
    b"wJtnr4n#__p$8Jj0M{^*h&fBvLk)Th^GQ?>TN^$}zJSys(G5X<Eyv#KIP%`>e+(^ARrgsF;Yodii@7IF@bFN1&L*YvwT(NSW53l9"
    b"ndcz@?SyvKbX5ocQRL+8_S*3VER(rL>RW?>b62E^Y?M2lydsPgGPbeJYR!n+n)sLgaSTN0o7X;7M%|K1ZZqwSd2*$`?1El#Jou=r"
    b"J%xM5mJ<?e@lGyixmm85zX^%BkE51=?_JTVMqQtlTnT~k5=x}_?e1F*<J0j30!u~c)|sML7KCvz1PnR`5B$Gb1F+!!237#thMw<g"
    b"rk|FmUM}+vm`HB7`H#Bzi0$Tk7X^(o4-<!KPDK9(>Z8K5o2%XiDpN{9Iv<+e*O0vR{0yxQNRrx|z@t&P-y6!aw~Hsn(QXVC2m84p"
    b"Vi=?@4*`R<^>%n+0taT(>caexhJ$MXK<F)sL3#%zU^}@RIh%$Pn)_vH4De|m=L_D$8-`93-BsCtuLWS(Sqa#25|b=N3GU{Nx81bd"
    b"2{*Hv^y0AVrZ#Zwh4X7o(N^uXw-mT(K4VA`>KZ?wKEuK~uIr(yjApU|RS%6gyOP9<s)`mB(bFk%{CKNTt#!DxTm(7b9Tes>s}R&D"
    b"A03k3@m}9hHgsJqsJoDv><S40NTZ{*gQDx#p;$p*B~Q-e1OQLyYh19k0e(r`kThRgZH?9WA$Qk&n1eV*!fOlRe)f%__+`|VX)WO!"
    b"+|f=59pt2zbPk5SafjQXSu6xH3)n~B_Z$LB|0)Nuf%j)ZHlke_(PuOyeWgRbAdfGN)xqnnxt;i2G;?>3F|@e>u5~iCdJfM038VA>"
    b"?Kf_?3+CHh3!#$?x{D5F9I*+(E5{z-lWPrPr?L{Q7~vKLvd9TK0Q)EQ40S^N{lVW+qiF~q<wJU^X>5ktc2u4L<dJLvNmT&Jk~^sI"
    b"JT`nG=pjp~(&XE!KsT^Y>DpvVY*ztKd@8vHem2B>)7bZoA)7}$QH4R!nIn;MPCp(>1S~@9SFGT8u(7J)E15ku7~!E_jYY#&k$zLY"
    b"hXxNkV0AAyblwmit(FJ-AW?IvQd&FhZp|@u-xfvHNF0GQ`7TjYFg(vo)h^eXWpvlaB7Dl_LYS7zsaR_{Nynka&wyvQye<?d@|P)i"
    b"cvoiB`m=bkxp#BYd$W)|CPB8J0H{~qdp-a?TxzH_5J{pE8|Bham>!pi^ZeA}KLEs;fPZKbz(f#O6p8610*z|7$RDY55|RdqCSVoz"
    b"&JpMgL&s`Gq~kq04$gg_^klkG*;Y&kg{xubgAA+>uDU`-_)tf`kkQaerxO<@6_QZC{!tAEFbgUD*SC*^?=)|$O@Twf#V+j|G>I6W"
    b"cT?Z1X-PTUoc=%4EDlYIyj`ep8yZ}F(#h--wV-L6<L``n*pTPuC<x2#fU&DPV|2WVPpHX%=z(ZasZwjzRAgo&J{<E1nQU94<|&Zm"
    b"^l;|5NVC5ERxB^-KjO2l<~Wlm+$s^1W^gdO$;T4M;)MUll-n22l?3^cpKcmWN+)1Ma$)a0?@Z3FvZ-+!k?1`lKg?jF%qIhdw?9Mm"
    b"M$@b?U*;fJ{y<KOjYA@1MiHK76Q_6JA~TC}bMWQB=7>w4+W)Ty?$~5%OU+%1UrL<6riAWG(gIX2V>l$-5Ase*_q1P0>))R)Lze*-"
    b"B~x`R4f(8V+RL)mXCvauGN2Q|1;UPIkm1b;8Cjo^jp5Qll1B$$w~0F}@6sV)Nme?q)0QzjGwmfigB^1#s;4|;&4=%kqLJ(Kt~oOq"
    b"y3h{a=L_nCd3NJlg}ik#KDH+E|1#@zsmG)6$(IK@y$$%Hc!S92$e|w_lkx)byy19#s?qxgyYK{lp|$g~>N~vo4mqDg3krHmLoR%#"
    b"L7f;_!n4#w5H}nj`@X8Pow3Pr2Nj*(e;EXc8b3deIu<GHotYfQt}9(Q;P@g$_F+b`zB%d|^INup<ClintJVj;AdT*P422)#=(>dC"
    b"SFh4N{~R?|9CWRcX#&w>`i*7!-OF&Jd|MV&?X@woilseyyBnY9MrqnBC!BBEYx<9@y(t`z){3(Un{l$Ux*YGsS0LFh?2&_Dwe%@h"
    b"Cpe4!bRxsIG0`aBzJx09xV8rY&{}uwm1NCZ6IDwRN0|QgZU4#Q4sw0Z%c5vl!%JHG_-Ol+<rQK>1V6BIUL`D=#k^;kQ@~kb5rTcA"
    b"N1NqOc%gmhhSxy2!Zzg|3BAE%1ssD1%ePC}1f<4o@TY>&f4|fX$CKO9I5<mDPljR^i{ydiaB%}4RP8$dUFFg+1WA$uUv<#zq|E|h"
    b"EJ)BRDmbH{;v9UC8NQ&e=vG1R=$DXH|Kp%Xo#fEL-M;wS!7ozM04jwD)K}poPRMD-@|&|4#2>*wF2*k|^RH7L)ppGZrNk+5YOfr$"
    b"z<HdUc-!5bs!-srP7@LYf7h3i_n2Dgw2WFAIVm5+XaQLz91KxEIR_Xo5@_0Y9={$#(bm$%5$$3P{@5iEfaKC-TN-unh2_9y)WN5x"
    b"2I_d~n7P|?wqbWR3INn319i?5LSR$oUZr=jzwo~xX*%Xbg7&@ToO#C<g&fz-gHV)dJ#cJgdX;o=(jx{+gXKD*ZNr3i0l9J|f>4AW"
    b"3F$52UM!wkD&N|9EhvG03+~ZFT8{J09k7kc=m=CxA|wOA1QH&8azQ9cT!E<W=)1&Qh{*3>JQXWaKnzz}Kj0}oPwPT?#ue=B#6}lx"
    b"E_j9k=|RL3mO2{HKlM%ggIjVTwWtNg0r4?i?lGHorSn+}h8GxX$khK&?R+G}9%rEIW(Cpk4LB;K?x%z!u>UasxLKMFyl-u6lKdPt"
    b"CZuwqjytFVgm!b#pl~kLjd(H6dqV&4@p|sI@((}BSyjbO5ZWrZ8%{eeuu*vlvWF;A?qO|54(Pb&qzL~bUe5kLp#s~WCMZ9UxAOh$"
    b"+oH*YVXm8MkvUq6dS%c(-f)arCnH(aDk6imG?AJZjaUV2{7|EXTO^4kGrXOv{p<2l+6H=j;dZBKga2n5Aohm07)=LI2KgMo1Gw9v"
    b"7+&pV%_fVKy&_?pN!`i10@y#HMFsd<inOg_&s5;Q8k?5&`w{h&bK!WsmlX8>c=LyU3LfqJHfyLFO%agS4})%$4jrDau%l)}(~*H;"
    b"s9m*TDRoHx<;%?$ng-yz!o8m{SkRYEtP|zqohdS~5Fc8~eya2Zi+bUJ#9c`DM#<>GHK9T(^^l-6%WSc=t;t3SoYE^i_)?<VdgJnq"
    b"3Tff1fmPzbaPngRo9?mW`>S^V000001rGdSQ}0VM00F{YfPe-7^$=h}vBYQl0ssI200dcD"
)


def correction_fingerprint(correction) -> str:
    """Return the canonical selected ImageCorrection fingerprint."""
    payload = plistlib.dumps(
        correction, fmt=plistlib.FMT_BINARY, sort_keys=True,
    )
    return hashlib.sha256(payload).hexdigest()


@cache
def direct_rgb_luts() -> np.ndarray:
    """Generate the proven direct-RGB Histogram-on/Gamma-2.0 tables."""
    return _build_negative_direct_rgb_luts(legacy=False)


@cache
def legacy_direct_rgb_luts() -> np.ndarray:
    """Generate the proven FlexColor 3.9.3 legacy channel tables."""
    return _build_negative_direct_rgb_luts(legacy=True)


def _build_negative_direct_rgb_luts(*, legacy: bool) -> np.ndarray:
    source = _c519_outer_negative_lut()
    gamma = _c519_gamma_lut(2.2 if legacy else 2.0)
    master = (
        _c519_four_point_lut((0, 91, 187, 255), (0, 69, 189, 255))
        if legacy else np.arange(16384, dtype=np.uint16)
    )
    global_negative = _c519_single_point_lut(*_C519_GLOBAL_NEGATIVE_POINT)
    endpoints = (
        ((256, 14400), (2368, 15488), (4288, 15616))
        if legacy else ((0, 15680),) * 3
    )
    tables = []
    for channel, (shadow, highlight) in enumerate(endpoints):
        channel_negative = _c519_single_point_lut(*_C519_CHANNEL_NEGATIVE_POINTS[channel])
        values = channel_negative[global_negative[master[gamma]]]
        if legacy:
            if channel:
                x, y = ((123, 126), (116, 145))[channel - 1]
                correction = point_curve_lut((0, x, 255), (0, y, 255))
                # CAggregateCurve operations 1/2 add the identity child then
                # subtract this curve, both evaluated at the prior value.
                values = np.clip(
                    2 * values.astype(np.int32) - correction[values], 0, 16383,
                ).astype(np.uint16)
            gray = _c519_single_point_lut((133, 143, 124)[channel], 133)
            values = gray[values]
        wrapped = highshadow_curve_lut(values, shadow, highlight)
        tables.append(_c519_limit_rising_slope(wrapped[source]))
    result = np.stack(tables)
    expected = _LEGACY_DIRECT_LUT_SHA256 if legacy else _DIRECT_LUT_SHA256
    if hashlib.sha256(result.astype("<u2", copy=False).tobytes()).hexdigest() != expected:
        raise ValueError("generated negative direct RGB LUT failed SHA-256 validation")
    result.flags.writeable = False
    return result


@cache
def positive_direct_rgb_luts() -> np.ndarray:
    """Generate the proven FlexColor 3.9.3 positive channel tables."""
    return _build_positive_direct_rgb_luts(linear_master=False)


@cache
def positive_direct_linear_master_rgb_luts() -> np.ndarray:
    """Generate the proven positive tables for the linear master curve."""
    return _build_positive_direct_rgb_luts(linear_master=True)


def _build_positive_direct_rgb_luts(*, linear_master: bool) -> np.ndarray:
    master = (
        np.arange(16384, dtype=np.uint16) if linear_master else
        _c519_four_point_lut((0, 50, 206, 255), (0, 124, 189, 255))
    )
    tables = []
    for shadow, highlight in ((1472, 15104), (1472, 14400), (1600, 13824)):
        channel = highshadow_curve_lut(master, shadow, highlight)
        tables.append(_c519_limit_rising_slope(channel))
    result = np.stack(tables)
    expected = (
        _POSITIVE_DIRECT_LINEAR_MASTER_LUT_SHA256 if linear_master
        else _POSITIVE_DIRECT_LUT_SHA256
    )
    if hashlib.sha256(result.astype("<u2", copy=False).tobytes()).hexdigest() != expected:
        raise ValueError(
            "generated positive direct RGB LUT failed SHA-256 validation"
        )
    result.flags.writeable = False
    return result


def _build_c519_bw_mode5_rgb_luts(
    shadow: tuple[int, int, int, int],
    gray: tuple[int, int, int, int],
    highlight: tuple[int, int, int, int],
    expected_component_sha256: tuple[str, str, str],
    expected_sha256: str,
) -> np.ndarray:
    """Generate one native-proven Mode-5 B&W constructor table exactly."""
    for name, values, maximum in (
        ("Shadow", shadow, 16383),
        ("Gray", gray, 255),
        ("Highlight", highlight, 16383),
    ):
        if (
            type(values) is not tuple
            or len(values) != 4
            or any(type(value) is not int for value in values)
            or any(value < 0 or value > maximum for value in values)
        ):
            raise ValueError(f"unsupported Mode-5 {name}")
    if any(
        shadow[channel] >= highlight[channel]
        for channel in range(1, 4)
    ) or any(gray[channel] == 0 for channel in range(1, 4)):
        raise ValueError("unsupported Mode-5 channel endpoints")

    gradations = _c519_four_point_lut(
        (0, 93, 216, 255), (0, 124, 187, 255),
    )
    gradations_sha256 = hashlib.sha256(
        gradations.astype("<u2", copy=False).tobytes()
    ).hexdigest()
    if gradations_sha256 != _BW_MODE5_GRADATIONS_LUT_SHA256:
        raise ValueError(
            f"bad generated Mode-5 Gradations LUT sha256: {gradations_sha256}"
        )

    outer_negative = _c519_outer_negative_lut()
    # Gamma 2.0 is identity, but retaining it records the recovered child order.
    standard_gamma = _c519_gamma_lut(2.0)
    # 0x702D4840 divides the RGB sum by 3.0, then uses CVTTSD2SI.
    gray_out = sum(gray[1:]) // 3
    tables = []
    for channel in range(1, 4):
        normalized = _c519_highshadow_input(
            outer_negative, shadow[channel], highlight[channel],
        )
        graded = gradations[standard_gamma[normalized]]
        gray_curve = _c519_single_point_lut(gray[channel], gray_out)
        tables.append(_c519_limit_rising_slope(gray_curve[graded]))

    # Lightness is a proven post-LUT stage and is deliberately not folded here.
    result = np.stack(tables)
    component_sha256 = tuple(
        hashlib.sha256(channel.astype("<u2", copy=False).tobytes()).hexdigest()
        for channel in result
    )
    if component_sha256 != expected_component_sha256:
        raise ValueError(
            f"bad generated Mode-5 component LUT sha256: {component_sha256}"
        )
    digest = hashlib.sha256(
        result.astype("<u2", copy=False).tobytes()
    ).hexdigest()
    if digest != expected_sha256:
        raise ValueError(f"bad generated Mode-5 RGB LUT sha256: {digest}")
    result.flags.writeable = False
    return result


@cache
def bw_direct_rgb_luts() -> np.ndarray:
    """Generate the native-proven Mode-5 Shadow-960 channel tables."""
    return _build_c519_bw_mode5_rgb_luts(
        (960, 960, 960, 960),
        (128, 128, 128, 128),
        (15040, 15040, 15040, 15040),
        (_BW_DIRECT_LUT_CHANNEL_SHA256,) * 3,
        _BW_DIRECT_LUT_SHA256,
    )


@cache
def bw_shadow0_direct_rgb_luts() -> np.ndarray:
    """Generate the native-proven Mode-5 Shadow-0 channel tables."""
    return _build_c519_bw_mode5_rgb_luts(
        (0, 0, 0, 0),
        (128, 128, 128, 128),
        (15040, 15040, 15040, 15040),
        (_BW_SHADOW0_DIRECT_LUT_CHANNEL_SHA256,) * 3,
        _BW_SHADOW0_DIRECT_LUT_SHA256,
    )


@cache
def bw_shadow0_gray127_direct_rgb_luts() -> np.ndarray:
    """Generate the proven Shadow-0 Gray=[128,127,128,128] tables."""
    return _build_c519_bw_mode5_rgb_luts(
        (0, 0, 0, 0),
        (128, 127, 128, 128),
        (15040, 15040, 15040, 15040),
        (
            _BW_SHADOW0_DIRECT_LUT_CHANNEL_SHA256,
            _BW_SHADOW0_GRAY127_GB_LUT_SHA256,
            _BW_SHADOW0_GRAY127_GB_LUT_SHA256,
        ),
        _BW_SHADOW0_GRAY127_DIRECT_LUT_SHA256,
    )


@cache
def bw_shadow0_gray2_127_direct_rgb_luts() -> np.ndarray:
    """Generate the proven Shadow-0 Gray=[128,128,127,128] tables."""
    return _build_c519_bw_mode5_rgb_luts(
        (0, 0, 0, 0),
        (128, 128, 127, 128),
        (15040, 15040, 15040, 15040),
        (
            _BW_SHADOW0_GRAY127_GB_LUT_SHA256,
            _BW_SHADOW0_DIRECT_LUT_CHANNEL_SHA256,
            _BW_SHADOW0_GRAY127_GB_LUT_SHA256,
        ),
        _BW_SHADOW0_GRAY2_127_DIRECT_LUT_SHA256,
    )


@cache
def bw_shadow0_highlight15104_direct_rgb_luts() -> np.ndarray:
    """Generate the proven Shadow-0 Highlight=[15040,15104,15040,15040] tables."""
    return _build_c519_bw_mode5_rgb_luts(
        (0, 0, 0, 0),
        (128, 128, 128, 128),
        (15040, 15104, 15040, 15040),
        (
            _BW_SHADOW0_HIGHLIGHT15104_R_LUT_SHA256,
            _BW_SHADOW0_DIRECT_LUT_CHANNEL_SHA256,
            _BW_SHADOW0_DIRECT_LUT_CHANNEL_SHA256,
        ),
        _BW_SHADOW0_HIGHLIGHT15104_DIRECT_LUT_SHA256,
    )


@cache
def bw_mixed_anchors_direct_rgb_luts() -> np.ndarray:
    """Generate the proven mixed Shadow/Gray/Highlight Mode-5 tables."""
    return _build_c519_bw_mode5_rgb_luts(
        (0, 0, 0, 9),
        (128, 128, 127, 128),
        (15040, 15104, 15040, 15040),
        (
            _BW_MIXED_ANCHORS_R_LUT_SHA256,
            _BW_SHADOW0_DIRECT_LUT_CHANNEL_SHA256,
            _BW_MIXED_ANCHORS_B_LUT_SHA256,
        ),
        _BW_MIXED_ANCHORS_DIRECT_LUT_SHA256,
    )


@cache
def direct_usm_tone_lut(amount: int = 250) -> np.ndarray:
    """Generate the USM tone table for one admitted direct-RGB cell."""
    if type(amount) is not int:
        raise ValueError(f"USM amount must be an integer, got {amount!r}")
    if amount <= 0:
        table = np.full(16384, amount, dtype=np.int32)
        table.flags.writeable = False
        return table
    if amount not in (50, 250):
        raise ValueError(f"unsupported positive USM amount: {amount}")

    pivot = 640.0
    # 0x7036D613..0x7036D65B clamps the native tone anchor to [1000, 10000].
    q = np.float32(np.clip(1638400.0 / (amount + 100), 1000, 10000))
    scale = np.float32((amount + 100) / 16384.0)
    left_a = np.float32((3.0 * pivot - q) / (pivot * pivot))
    left_b = np.float32(3.0 - (6.0 * pivot - 2.0 * q) / pivot)
    span = 16383.0 - pivot
    right_a = np.float32(
        ((16383.0 - q) - 3.0 * span) / (span * span)
    )

    x = np.arange(16384, dtype=np.float64)
    raw = np.where(
        x < pivot,
        left_a * x * x + left_b * x,
        q + 3.0 * (x - pivot) + right_a * (x - pivot) * (x - pivot),
    )
    # 0x7036D6E3/0x7036D785 store each expression to float before scaling.
    raw = raw.astype(np.float32).astype(np.float64)
    table = np.where(
        (raw > 0.0) & (raw < 16384.0),
        np.trunc(raw * scale - 100.0),
        np.where(x < pivot, -100, amount),
    ).astype(np.int32)
    if amount == 250:
        table = table[::-1]
    payload = table.astype("<i4", copy=False).tobytes()
    expected = (
        _POSITIVE_DIRECT_USM_TONE_SHA256 if amount == 50
        else _DIRECT_USM_TONE_SHA256
    )
    if hashlib.sha256(payload).hexdigest() != expected:
        raise ValueError("direct USM tone LUT failed SHA-256 validation")
    table.flags.writeable = False
    return table


@cache
def positive_direct_usm_gate_lut() -> np.ndarray:
    """Generate the native noise-limit-3 USM gate (0x7036D9A0)."""
    # threshold=3<<6=192; default transition width=max(threshold>>2,128).
    table = np.clip((np.arange(16384) - 64) * 255 // 128, 0, 255).astype(np.uint8)
    if hashlib.sha256(table.tobytes()).hexdigest() != _POSITIVE_DIRECT_USM_GATE_SHA256:
        raise ValueError("positive direct USM gate LUT failed SHA-256 validation")
    table.flags.writeable = False
    return table


def _horizontal_blur(luma: np.ndarray) -> np.ndarray:
    """Apply native's floor-divided horizontal blur with replicated edges."""
    height, width = luma.shape
    blurred = np.empty((height, width), dtype=np.int32)
    if width == 1:
        blurred[:] = luma
        return blurred
    blurred[:, 1:-1] = (
        _USM_WING * luma[:, :-2]
        + _USM_CENTER * luma[:, 1:-1]
        + _USM_WING * luma[:, 2:]
    ) // _USM_WEIGHT_SUM
    blurred[:, 0] = (
        (_USM_WING + _USM_CENTER) * luma[:, 0]
        + _USM_WING * luma[:, 1]
    ) // _USM_WEIGHT_SUM
    blurred[:, -1] = (
        _USM_WING * luma[:, -2]
        + (_USM_WING + _USM_CENTER) * luma[:, -1]
    ) // _USM_WEIGHT_SUM
    return blurred


def _apply_usm_rgb14_rows(
    rgb14_halo: np.ndarray,
    *,
    halo_start: int,
    output_start: int,
    output_rows: int,
    image_height: int,
    amount: int = 250,
    noise_limit: int = 0,
) -> np.ndarray:
    """Sharpen output rows from a mapped RGB14 block and one-row halo."""
    rgb14 = np.asarray(rgb14_halo, dtype=np.int32)
    if rgb14.ndim != 3 or rgb14.shape[2] != 3:
        raise ValueError(f"RGB14 halo shape must be HxWx3, got {rgb14.shape}")
    if output_rows <= 0 or image_height <= 0:
        raise ValueError("output_rows and image_height must be positive")
    if type(noise_limit) is not int or noise_limit not in (0, 3):
        raise ValueError(f"unsupported USM noise limit: {noise_limit!r}")
    if (amount == 50) != (noise_limit == 3):
        raise ValueError(
            "USM amount 50 and noise limit 3 are admitted only as one native pair"
        )
    output_stop = output_start + output_rows
    required_start = max(0, output_start - 1)
    required_stop = min(image_height, output_stop + 1)
    if (
        output_start < 0
        or output_stop > image_height
        or halo_start < 0
        or halo_start + len(rgb14) > image_height
        or halo_start > required_start
        or halo_start + len(rgb14) < required_stop
    ):
        raise ValueError("RGB14 block does not contain the required USM halo")

    luma = (
        298 * rgb14[..., 0]
        + 587 * rgb14[..., 1]
        + 114 * rgb14[..., 2]
    ) // 1000
    horizontal = _horizontal_blur(luma)
    rows = np.arange(output_start, output_stop, dtype=np.intp)
    center_ix = rows - halo_start
    previous_ix = np.maximum(rows - 1, 0) - halo_start
    next_ix = np.minimum(rows + 1, image_height - 1) - halo_start
    vertical = (
        _USM_WING * horizontal[previous_ix]
        + _USM_CENTER * horizontal[center_ix]
        + _USM_WING * horizontal[next_ix]
    ) // _USM_WEIGHT_SUM
    center_luma = luma[center_ix]
    high_pass = center_luma - vertical
    numerator = (
        high_pass.astype(np.int64)
        * direct_usm_tone_lut(amount)[center_luma].astype(np.int64)
    )
    divisor = 100
    if noise_limit == 3:
        numerator *= positive_direct_usm_gate_lut()[np.abs(high_pass)]
        divisor = 25500
    delta = np.where(
        numerator >= 0,
        numerator // divisor,
        -((-numerator) // divisor),
    )
    corrected = np.clip(
        rgb14[center_ix] + delta[..., None], 0, 16383,
    )
    return corrected.astype(np.uint16)


def _rgb14_to_gray14(rgb14: np.ndarray) -> np.ndarray:
    """Replay native's x87 RGB-to-gray conversion for the admitted B&W cell."""
    source = np.asarray(rgb14)
    if source.ndim != 3 or source.shape[2] != 3:
        raise ValueError(f"RGB14 source shape must be HxWx3, got {source.shape}")
    if source.dtype.kind not in "ui":
        raise ValueError("RGB14 source must use an integer dtype")
    if source.size and (int(source.min()) < 0 or int(source.max()) > 16383):
        raise ValueError("RGB14 source is outside [0, 16383]")
    widened = source.astype(np.float64)
    gray = np.trunc(
        (widened[..., 1] * 0.7154 + widened[..., 0] * 0.2125)
        + widened[..., 2] * 0.0721
    ).astype(np.int32)
    return np.minimum(gray, 16383).astype(np.uint16)


@cache
def _path_envelope_sha256(
    path: Path,
    size: int,
    mtime_ns: int,
    pixel_offset: int,
    pixel_length: int,
) -> str:
    """Hash every source byte except the admitted direct-RGB pixel strip."""
    if (
        pixel_offset < 0
        or pixel_length < 0
        or pixel_offset + pixel_length > size
    ):
        raise UnsupportedFFF("exact direct-RGB pixel strip is outside its source")
    digest = hashlib.sha256()
    with path.open("rb") as source:
        remaining = pixel_offset
        while remaining:
            chunk = source.read(min(1024 * 1024, remaining))
            if not chunk:
                raise UnsupportedFFF(
                    "exact direct-RGB source ended before its pixel strip"
                )
            digest.update(chunk)
            remaining -= len(chunk)
        source.seek(pixel_length, os.SEEK_CUR)
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    current = path.stat()
    if (current.st_size, current.st_mtime_ns) != (size, mtime_ns):
        raise UnsupportedFFF("exact direct-RGB source changed while hashing")
    return digest.hexdigest()


def _source_file_envelope_sha256(fff) -> str:
    """Hash the exact source envelope while permitting proven pixel values."""
    path = getattr(fff, "path", None)
    if not isinstance(path, Path):
        raise UnsupportedFFF("exact direct-RGB cell requires a source path")
    try:
        stat = path.stat()
        return _path_envelope_sha256(
            path,
            stat.st_size,
            stat.st_mtime_ns,
            fff.ifd0_strip_offset,
            fff.ifd0_strip_byte_count,
        )
    except OSError as error:
        raise UnsupportedFFF(f"cannot hash exact direct-RGB source: {error}") from error


def _validated_direct_cell(fff) -> _DirectCell:
    """Return the complete processing contract for one admitted direct cell."""
    if getattr(fff, "has_b4c3_tag", False):
        raise UnsupportedFFF("B4C3-tagged files belong to the mosaic adapter")
    facts = (
        fff.byteorder is False,
        fff.compression == 1,
        fff.photometric == 2,
        fff.ifd0_bits_per_sample == (16, 16, 16),
        fff.ifd0_samples_per_pixel == 3,
        fff.ifd0_planar_config in (None, 1),
        fff.ifd0_rows_per_strip == fff.height,
        fff.ifd0_strip_byte_count == fff.width * fff.height * 6,
    )
    if not all(facts):
        raise UnsupportedFFF("unsupported direct-RGB TIFF layout")
    acquisition = fff.acquisition or {}
    modern = (
        acquisition.get("payload_length") == 63
        and acquisition.get("fx_id") == "FX04096013"
        and acquisition.get("software") == "English v. 4.8.9 (PC)"
    )
    legacy = (
        acquisition.get("payload_length") == 49
        and acquisition.get("fx_id") == "FX02111002"
        and acquisition.get("software") == "3.9.3 Mac"
    )
    legacy_bw = (
        acquisition.get("payload_length") == 49
        and acquisition.get("fx_id") == "FX02111002"
        and acquisition.get("software") == "3.5.1 Mac"
    )
    if not (modern or legacy or legacy_bw):
        raise UnsupportedFFF("unsupported direct-RGB acquisition cell")
    correction = (fff.settings or {}).get("ImageCorrection")
    if not isinstance(correction, dict):
        raise UnsupportedFFF(
            "unsupported direct-RGB C519 settings; only exact captured cells "
            "are admitted"
        )
    fingerprint = correction_fingerprint(correction)
    cell = (
        fff.width,
        fff.height,
        acquisition.get("ppi"),
        acquisition.get("frame_holder"),
        fingerprint,
    )
    if modern and cell in _DIRECT_PLAIN_GAMMA20_CELLS:
        return (
            _MODERN_PLAIN_GAMMA20_USM_ON_CELL
            if _DIRECT_PLAIN_GAMMA20_CELLS[cell]
            else _MODERN_PLAIN_GAMMA20_USM_OFF_CELL
        )
    if modern and cell in _DIRECT_CELLS:
        return _MODERN_USM_ON_CELL if _DIRECT_CELLS[cell] else _MODERN_USM_OFF_CELL
    if legacy and cell == _LEGACY_NEGATIVE_DIRECT_CELL:
        return _LEGACY_NEGATIVE_CELL
    if legacy and cell in (
        _POSITIVE_DIRECT_CELL,
        _POSITIVE_DIRECT_LINEAR_MASTER_CELL,
    ):
        if (
            cell == _POSITIVE_DIRECT_LINEAR_MASTER_CELL
            and getattr(fff, "current_ix", None) != 9
        ):
            raise UnsupportedFFF(
                "unsupported exact direct-RGB C519 history index"
            )
        description = (fff.settings or {}).get("ImageDescription")
        if (
            not isinstance(description, dict)
            or correction_fingerprint(description)
            != _POSITIVE_DIRECT_DESCRIPTION_SHA256
        ):
            raise UnsupportedFFF(
                "unsupported exact direct-RGB ImageDescription/rotation cell"
            )
        return (
            _LEGACY_POSITIVE_LINEAR_MASTER_CELL
            if cell == _POSITIVE_DIRECT_LINEAR_MASTER_CELL
            else _LEGACY_POSITIVE_CELL
        )
    if legacy_bw and cell in (
        _BW_DIRECT_CELL,
        _BW_DIRECT_USM_CELL,
        _BW_SHADOW0_DIRECT_USM_CELL,
        _BW_SHADOW0_GRAY127_DIRECT_USM_CELL,
        _BW_SHADOW0_GRAY2_127_DIRECT_USM_CELL,
        _BW_SHADOW0_HIGHLIGHT15104_DIRECT_USM_CELL,
        _BW_MIXED_ANCHORS_DIRECT_USM_CELL,
    ):
        if cell == _BW_DIRECT_USM_CELL:
            expected_envelope = _BW_DIRECT_USM_ENVELOPE_SHA256
            expected_ix = 18
            direct_cell = _LEGACY_BW_USM_CELL
        elif cell == _BW_SHADOW0_GRAY127_DIRECT_USM_CELL:
            expected_envelope = _BW_SHADOW0_GRAY127_DIRECT_USM_ENVELOPE_SHA256
            expected_ix = 17
            direct_cell = _LEGACY_BW_SHADOW0_GRAY127_USM_CELL
        elif cell == _BW_SHADOW0_GRAY2_127_DIRECT_USM_CELL:
            expected_envelope = _BW_SHADOW0_GRAY2_127_DIRECT_USM_ENVELOPE_SHA256
            expected_ix = 17
            direct_cell = _LEGACY_BW_SHADOW0_GRAY2_127_USM_CELL
        elif cell == _BW_SHADOW0_HIGHLIGHT15104_DIRECT_USM_CELL:
            expected_envelope = (
                _BW_SHADOW0_HIGHLIGHT15104_DIRECT_USM_ENVELOPE_SHA256
            )
            expected_ix = 17
            direct_cell = _LEGACY_BW_SHADOW0_HIGHLIGHT15104_USM_CELL
        elif cell == _BW_MIXED_ANCHORS_DIRECT_USM_CELL:
            expected_envelope = _BW_MIXED_ANCHORS_DIRECT_USM_ENVELOPE_SHA256
            expected_ix = 17
            direct_cell = _LEGACY_BW_MIXED_ANCHORS_USM_CELL
        elif cell == _BW_SHADOW0_DIRECT_USM_CELL:
            expected_envelope = _BW_SHADOW0_DIRECT_USM_ENVELOPE_SHA256
            expected_ix = 17
            direct_cell = _LEGACY_BW_SHADOW0_USM_CELL
        else:
            expected_envelope = _BW_DIRECT_ENVELOPE_SHA256
            expected_ix = None
            direct_cell = _LEGACY_BW_CELL
        try:
            actual_envelope = _source_file_envelope_sha256(fff)
        except UnsupportedFFF as error:
            raise UnsupportedFFF("unsupported exact B&W source payload") from error
        if actual_envelope != expected_envelope:
            raise UnsupportedFFF("unsupported exact B&W source payload")
        if expected_ix is not None and getattr(fff, "current_ix", None) != expected_ix:
            raise UnsupportedFFF(
                "unsupported exact direct-RGB C519 history index"
            )
        description = (fff.settings or {}).get("ImageDescription")
        if (
            not isinstance(description, dict)
            or correction_fingerprint(description) != _BW_DIRECT_DESCRIPTION_SHA256
        ):
            raise UnsupportedFFF(
                "unsupported exact direct-RGB ImageDescription/rotation cell"
            )
        return direct_cell
    raise UnsupportedFFF(
        "unsupported exact direct-RGB geometry/holder/C519 cell"
    )


def validate_supported(fff) -> bool:
    """Validate the admitted direct-RGB cell and return its ApplyUSM mode."""
    return _validated_direct_cell(fff).apply_usm


def _source_rgb14_block(
    source: np.ndarray,
    start: int,
    stop: int,
    *,
    checked_start: int | None = None,
    checked_stop: int | None = None,
    allowed_low_bits: int = 0,
) -> np.ndarray:
    """Load stored direct RGB and validate the rows exposed by this block."""
    stored = np.asarray(source[start:stop])
    checked_start = start if checked_start is None else checked_start
    checked_stop = stop if checked_stop is None else checked_stop
    checked = stored[checked_start - start:checked_stop - start]
    if type(allowed_low_bits) is not int or allowed_low_bits not in (0, 2):
        raise ValueError(f"unsupported direct-RGB low-bit policy: {allowed_low_bits!r}")
    low_bits = checked & 3
    bad = int(np.count_nonzero(low_bits & (3 ^ allowed_low_bits)))
    if bad:
        label = "non-zero" if allowed_low_bits == 0 else "unsupported"
        raise UnsupportedFFF(f"IFD 0: {bad} components have {label} low bits")
    return (stored >> 2).astype(np.uint16)


def iter_x5_rgb14(fff, rows_per_block: int = 64):
    """Yield ordered corrected-X5 RGB14 blocks from an admitted direct FFF."""
    if rows_per_block <= 0:
        raise ValueError("rows_per_block must be positive")
    cell = _validated_direct_cell(fff)
    source = fff.mapped_ifd0_u16()
    try:
        for y in range(0, fff.height, rows_per_block):
            stop = min(y + rows_per_block, fff.height)
            yield _source_rgb14_block(
                source, y, stop, allowed_low_bits=cell.allowed_low_bits,
            )
    finally:
        del source


def render_blocks(fff, rows_per_block: int = 64):
    """Yield exact RGB8 row blocks while validating scanner low bits."""
    if rows_per_block <= 0:
        raise ValueError("rows_per_block must be positive")
    cell = _validated_direct_cell(fff)
    source = fff.mapped_ifd0_u16()
    if cell.lut_family == "modern":
        tables = direct_rgb_luts()
    elif cell.lut_family == "modern-plain-gamma20":
        tables = c519_plain_rgb_luts(2.0)
    elif cell.lut_family == "legacy":
        tables = legacy_direct_rgb_luts()
    elif cell.lut_family == "positive":
        tables = positive_direct_rgb_luts()
    elif cell.lut_family == "positive-linear-master":
        tables = positive_direct_linear_master_rgb_luts()
    elif cell.lut_family == "bw":
        tables = bw_direct_rgb_luts()
    elif cell.lut_family == "bw-shadow0":
        tables = bw_shadow0_direct_rgb_luts()
    elif cell.lut_family == "bw-shadow0-gray127":
        tables = bw_shadow0_gray127_direct_rgb_luts()
    elif cell.lut_family == "bw-shadow0-gray2-127":
        tables = bw_shadow0_gray2_127_direct_rgb_luts()
    elif cell.lut_family == "bw-shadow0-highlight15104":
        tables = bw_shadow0_highlight15104_direct_rgb_luts()
    elif cell.lut_family == "bw-mixed-anchors":
        tables = bw_mixed_anchors_direct_rgb_luts()
    else:
        raise ValueError(f"unknown direct-RGB LUT family: {cell.lut_family!r}")
    try:
        for y in range(0, fff.height, rows_per_block):
            output_stop = min(y + rows_per_block, fff.height)
            halo_start = max(0, y - 1) if cell.apply_usm else y
            halo_stop = (
                min(fff.height, output_stop + 1)
                if cell.apply_usm else output_stop
            )
            rgb14 = _source_rgb14_block(
                source,
                halo_start,
                halo_stop,
                checked_start=y,
                checked_stop=output_stop,
                allowed_low_bits=cell.allowed_low_bits,
            )
            mapped = apply_c519_rgb14_tail(
                rgb14,
                tables,
                saturation=cell.saturation,
                lightness=cell.lightness,
            )
            if cell.apply_usm:
                mapped = _apply_usm_rgb14_rows(
                    mapped,
                    halo_start=halo_start,
                    output_start=y,
                    output_rows=output_stop - y,
                    image_height=fff.height,
                    amount=cell.usm_amount,
                    noise_limit=cell.usm_noise_limit,
                )
            if cell.grayscale:
                gray = _rgb14_to_gray14(mapped)
                mapped = np.repeat(gray[..., None], 3, axis=2)
            yield (mapped >> 6).astype(np.uint8)
    finally:
        del source


def write_rgb8(
    fff, destination, rows_per_block: int = 64,
) -> tuple[int, int]:
    """Stream one exact direct-RGB TIFF and return output ``(width, height)``."""
    try:
        import tifffile
    except ImportError as error:
        raise ImportError("direct scanner output needs tifffile") from error
    cell = _validated_direct_cell(fff)
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(
        prefix=f".{destination.name}.", suffix=".tmp.tif",
        dir=destination.parent, delete=False,
    )
    temporary = Path(handle.name)
    handle.close()
    rotated = None
    try:
        if cell.rotation_k == 0:
            tifffile.imwrite(
                temporary,
                data=render_blocks(fff, rows_per_block),
                shape=(fff.height, fff.width, 3),
                dtype=np.uint8,
                photometric="rgb",
                planarconfig="contig",
                rowsperstrip=rows_per_block,
                compression=None,
                metadata=None,
            )
            output_size = (fff.width, fff.height)
        elif cell.rotation_k == 1:
            rotated = tifffile.memmap(
                temporary,
                shape=(fff.width, fff.height, 3),
                dtype=np.uint8,
                photometric="rgb",
                planarconfig="contig",
                metadata=None,
            )
            source_row = 0
            for block in render_blocks(fff, rows_per_block):
                stop = source_row + len(block)
                if (
                    block.ndim != 3
                    or block.shape[1:] != (fff.width, 3)
                    or stop > fff.height
                ):
                    raise ValueError(
                        f"invalid direct-RGB render block at row {source_row}: "
                        f"{block.shape}"
                    )
                rotated[:, source_row:stop] = block[:, ::-1].transpose(1, 0, 2)
                source_row = stop
            if source_row != fff.height:
                raise ValueError(
                    f"direct-RGB render produced {source_row}/{fff.height} rows"
                )
            rotated.flush()
            rotated = None
            output_size = (fff.height, fff.width)
        else:
            raise ValueError(f"unsupported direct-RGB output rotation: {cell.rotation_k}")
        os.replace(temporary, destination)
        return output_size
    except Exception:
        rotated = None
        temporary.unlink(missing_ok=True)
        raise


def write_x5_rgb14(fff, destination, rows_per_block: int = 64) -> None:
    """Stream corrected-X5 RGB14 codes to an atomic uint16 TIFF."""
    try:
        import tifffile
    except ImportError as error:
        raise ImportError("direct scanner output needs tifffile") from error
    validate_supported(fff)
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(
        prefix=f".{destination.name}.", suffix=".tmp.tif",
        dir=destination.parent, delete=False,
    )
    temporary = Path(handle.name)
    handle.close()
    try:
        tifffile.imwrite(
            temporary,
            data=iter_x5_rgb14(fff, rows_per_block),
            shape=(fff.height, fff.width, 3),
            dtype=np.uint16,
            photometric="rgb",
            planarconfig="contig",
            rowsperstrip=rows_per_block,
            compression=None,
            metadata=None,
        )
        os.replace(temporary, destination)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
