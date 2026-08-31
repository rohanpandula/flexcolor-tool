"""Exact direct-RGB scanner FFF adapter for admitted native cells."""

from __future__ import annotations

import base64
from functools import cache
import hashlib
import lzma
import os
from pathlib import Path
import plistlib
import tempfile

import numpy as np

from .inversion import map_rgb14_luts
from .scanner_fff import UnsupportedFFF


_DIRECT_USM_OFF_CORRECTION_SHA256 = (
    "18b5dbe4cfd873929f1fe0771946a94a0a107c51c5d2900a1a26e754c124e7b1"
)
_DIRECT_USM_ON_CORRECTION_SHA256 = (
    "dc1863861caa11eb52b416e74b398e4b4c601f88838742a00b4d5198a34ed925"
)
_DIRECT_LUT_SHA256 = (
    "24bc416c50a954398bc41db178ea8f61e67e38a8e2d39d97857098eb44a71599"
)
_DIRECT_USM_TONE_SHA256 = (
    "54ce96e113f1483bbf53a4df544034f5bb57aa68a1eb5d6654df9ed57c5f6e9e"
)
_DIRECT_CELLS = {
    (1859, 1400, 2000, 59, _DIRECT_USM_OFF_CORRECTION_SHA256): False,
    (1859, 1400, 2000, 59, _DIRECT_USM_ON_CORRECTION_SHA256): True,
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
_USM_WING = 3678
_USM_CENTER = 10000
_USM_WEIGHT_SUM = 17356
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


def correction_fingerprint(correction) -> str:
    """Return the canonical selected ImageCorrection fingerprint."""
    payload = plistlib.dumps(
        correction, fmt=plistlib.FMT_BINARY, sort_keys=True,
    )
    return hashlib.sha256(payload).hexdigest()


@cache
def direct_rgb_luts() -> np.ndarray:
    """Return the captured direct-RGB Histogram-on/Gamma-2.0 native tables."""
    payload = lzma.decompress(base64.b85decode(_DIRECT_RGB_LUTS_B85))
    if hashlib.sha256(payload).hexdigest() != _DIRECT_LUT_SHA256:
        raise ValueError("direct RGB LUT payload failed SHA-256 validation")
    tables = np.frombuffer(payload, dtype="<u2").reshape(3, 16384)
    tables.flags.writeable = False
    return tables


@cache
def direct_usm_tone_lut() -> np.ndarray:
    """Return the exact reversed USM tone table for the admitted native cell."""
    amount = 250
    pivot = 640.0
    q = np.float32(1638400.0 / (amount + 100))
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
    table = np.where(
        (raw > 0.0) & (raw < 16384.0),
        np.trunc(raw * scale - 100.0),
        amount,
    ).astype(np.int32)[::-1]
    payload = table.astype("<i4", copy=False).tobytes()
    if hashlib.sha256(payload).hexdigest() != _DIRECT_USM_TONE_SHA256:
        raise ValueError("direct USM tone LUT failed SHA-256 validation")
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
) -> np.ndarray:
    """Sharpen output rows from a mapped RGB14 block and one-row halo."""
    rgb14 = np.asarray(rgb14_halo, dtype=np.int32)
    if rgb14.ndim != 3 or rgb14.shape[2] != 3:
        raise ValueError(f"RGB14 halo shape must be HxWx3, got {rgb14.shape}")
    if output_rows <= 0 or image_height <= 0:
        raise ValueError("output_rows and image_height must be positive")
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
    numerator = high_pass * direct_usm_tone_lut()[center_luma]
    delta = np.where(
        numerator >= 0,
        numerator // 100,
        -((-numerator) // 100),
    )
    corrected = np.clip(
        rgb14[center_ix] + delta[..., None], 0, 16383,
    )
    return corrected.astype(np.uint16)


def validate_supported(fff) -> bool:
    """Validate the admitted direct-RGB cell and return its ApplyUSM mode."""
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
    if (
        acquisition.get("payload_length") != 63
        or acquisition.get("fx_id") != "FX04096013"
        or acquisition.get("software") != "English v. 4.8.9 (PC)"
    ):
        raise UnsupportedFFF("unsupported direct-RGB acquisition cell")
    correction = (fff.settings or {}).get("ImageCorrection")
    if not isinstance(correction, dict):
        raise UnsupportedFFF(
            "unsupported direct-RGB C519 settings; only exact captured "
            "ApplyUSM=true/false cells are admitted"
        )
    fingerprint = correction_fingerprint(correction)
    cell = (
        fff.width,
        fff.height,
        acquisition.get("ppi"),
        acquisition.get("frame_holder"),
        fingerprint,
    )
    if cell in _DIRECT_CELLS:
        return _DIRECT_CELLS[cell]
    raise UnsupportedFFF(
        "unsupported exact direct-RGB geometry/holder/C519 cell"
    )


def _source_rgb14_block(
    source: np.ndarray,
    start: int,
    stop: int,
    *,
    checked_start: int | None = None,
    checked_stop: int | None = None,
) -> np.ndarray:
    """Load stored direct RGB and validate the rows exposed by this block."""
    stored = np.asarray(source[start:stop])
    checked_start = start if checked_start is None else checked_start
    checked_stop = stop if checked_stop is None else checked_stop
    checked = stored[checked_start - start:checked_stop - start]
    bad = int(np.count_nonzero(checked & 3))
    if bad:
        raise UnsupportedFFF(f"IFD 0: {bad} components have non-zero low bits")
    return (stored >> 2).astype(np.uint16)


def iter_x5_rgb14(fff, rows_per_block: int = 64):
    """Yield ordered corrected-X5 RGB14 blocks from an admitted direct FFF."""
    if rows_per_block <= 0:
        raise ValueError("rows_per_block must be positive")
    validate_supported(fff)
    source = fff.mapped_ifd0_u16()
    try:
        for y in range(0, fff.height, rows_per_block):
            stop = min(y + rows_per_block, fff.height)
            yield _source_rgb14_block(source, y, stop)
    finally:
        del source


def render_blocks(fff, rows_per_block: int = 64):
    """Yield exact RGB8 row blocks while validating scanner low bits."""
    if rows_per_block <= 0:
        raise ValueError("rows_per_block must be positive")
    apply_usm = validate_supported(fff)
    source = fff.mapped_ifd0_u16()
    tables = direct_rgb_luts()
    try:
        for y in range(0, fff.height, rows_per_block):
            output_stop = min(y + rows_per_block, fff.height)
            halo_start = max(0, y - 1) if apply_usm else y
            halo_stop = (
                min(fff.height, output_stop + 1) if apply_usm else output_stop
            )
            rgb14 = _source_rgb14_block(
                source,
                halo_start,
                halo_stop,
                checked_start=y,
                checked_stop=output_stop,
            )
            mapped = map_rgb14_luts(rgb14, tables)
            if apply_usm:
                mapped = _apply_usm_rgb14_rows(
                    mapped,
                    halo_start=halo_start,
                    output_start=y,
                    output_rows=output_stop - y,
                    image_height=fff.height,
                )
            yield (mapped >> 6).astype(np.uint8)
    finally:
        del source


def write_rgb8(fff, destination, rows_per_block: int = 64) -> None:
    """Stream one exact direct-RGB TIFF to an atomic destination."""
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
            data=render_blocks(fff, rows_per_block),
            shape=(fff.height, fff.width, 3),
            dtype=np.uint8,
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
