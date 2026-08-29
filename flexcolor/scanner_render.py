"""Bit-exact FlexColor 4.8.9 scanner renderer for the proven X5/949 path."""

from __future__ import annotations

import base64
from functools import cache
import hashlib
import lzma
import struct

import numpy as np

from .scanner_fff import UnsupportedFFF
from .scanner_noise import reduce_aligned, reduce_unaligned
from .scanner_preprocess import correct_pixel_plane
from .scanner_selector import replay_selector


WIDTH = 72
HEIGHT = 56
STRIDE = 512
ACTIVE_WIDTH = 40
ACTIVE_HEIGHT = 24
PROVEN_ACTIVE_SIZES = {
    (ACTIVE_WIDTH, ACTIVE_HEIGHT),
    (42, 26),
    (80, 48),
    (96, 80),
    (104, 80),
    (320, 240),
}
_EXACT_ALIGNED_NOISE_WIDTHS = frozenset((72, 112, 128, 136, 352))

_SUPPORTED_CORRECTION = {
    "Convert": False,
    "FilmType": 1,
    "InputProfile": "Flextight X5 & 949",
    "Mode": 1,
    "RGBProfile": "sRGB Color Space Profile.icm",
}
_SUPPORTED_CURVE_GAMMA = {
    (2, 2.0), (2, 2.1), (2, 2.2), (4, 2.0), (4, 2.2),
}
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

def fail(message: str) -> None:
    raise UnsupportedFFF(message)


def validate_supported(fff) -> tuple[int, int, int, int, int, int]:
    """Reject every scanner/render configuration not proven bit-exact."""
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
        correction = {key: value for key, value in correction.items() if key != "EmbedProfile"}
        curve_gamma = (correction.pop("FilmCurve", None), correction.pop("Gamma", None))
    else:
        curve_gamma = None
    if correction != _SUPPORTED_CORRECTION or curve_gamma not in _SUPPORTED_CURVE_GAMMA:
        fail("exact renderer does not support the selected C519 ImageCorrection")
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
    descriptor = np.empty(
        (active_height + 32, active_width + 32), dtype=np.uint16,
    )
    flat = np.asarray(full, dtype=np.uint16).reshape(-1)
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
        for output_x, x in enumerate(range(
            left + active_x - 16,
            left + active_x + active_width + 16,
        )):
            # Native repairs the first same-phase sample from x+2 and extends
            # that two-sample pair leftward.  Its right halo keeps advancing
            # through the contiguous B4C3 allocation rather than clipping x.
            source_x = left + (2 if (x - left) & 1 == 0 else 1) if x <= left else x
            source_index = source_y * full_w + source_x
            if not 0 <= source_index < flat.size:
                fail("B4C3 allocation is too small for the native descriptor halo")
            descriptor[output_y, output_x] = flat[source_index]
    pixels = descriptor.tolist()
    correct_pixel_plane(pixels)
    return np.asarray(pixels, dtype=np.uint16)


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


def neighbor_clamp(source: np.ndarray, start: int, end: int, width: int) -> np.ndarray:
    """Replay 0x705721D0's immutable-source eight-neighbor clamp."""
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


def replay_diagonal_chroma(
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
    one, zero = np.float32(1), np.float32(0)
    height = y_plane.shape[0]
    core = np.s_[10:height - 10, 8:width]
    y = y_plane[core]
    chroma0 = chroma0_plane[core]
    chroma1 = chroma1_plane[core]

    def candidate(dy: int, dx: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        y_minus = filtered_y[10 - dy:height - 10 - dy, 8 - dx:width - dx]
        y_plus = filtered_y[10 + dy:height - 10 + dy, 8 + dx:width + dx]
        c0_minus = filtered0[10 - dy:height - 10 - dy, 8 - dx:width - dx]
        c0_plus = filtered0[10 + dy:height - 10 + dy, 8 + dx:width + dx]
        c1_minus = filtered1[10 - dy:height - 10 - dy, 8 - dx:width - dx]
        c1_plus = filtered1[10 + dy:height - 10 + dy, 8 + dx:width + dx]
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
    width: int = WIDTH,
) -> np.ndarray:
    """Replay 0x702EE81F..0x702EE909 for the active crop."""
    height = y_plane.shape[0]
    crop = np.s_[16:height - 16, 16:width - 16]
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
RGB_LUT_SHA256 = {
    2.0: "ef4730daa2c9354b5651d94e30a58e849925d14a86d98a44996f0b83d1c67532",
    2.1: "7c54f64cf2f5759fa7e9e1d19d81fd84d65c143ad69b38368fb9ed9007cfff29",
    2.2: "9f590679da58edf6fcfc2c7b130c181ac6001e275ebdf370292f3a992f5da743",
}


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


def decode_rgb_luts(encoded: bytes, expected_sha256: str) -> np.ndarray:
    """Decode three exact descending 16,384-entry native serializer LUTs."""
    deltas = np.frombuffer(lzma.decompress(base64.b85decode(encoded)), dtype=np.uint8)
    if deltas.shape != (3 * 16384,):
        raise ValueError(f"bad RGB LUT delta count: {deltas.size}")
    lut = (16383 - np.cumsum(
        deltas.reshape(3, 16384), axis=1, dtype=np.uint32,
    )).astype(np.uint16)
    digest = hashlib.sha256(lut.astype("<u2", copy=False).tobytes()).hexdigest()
    if digest != expected_sha256:
        raise ValueError(f"bad RGB LUT sha256: {digest}")
    return lut


def correct_x5_949(rgb16: np.ndarray, lut0: np.ndarray) -> np.ndarray:
    """Replay native mode-0 CRawColorCorrection with exact float32 op ordering."""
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

    x0, x1, y0, y1, scale = -13, 54, -19, 35, 20
    # Keep the native four-tap bilinear path. Algebraically replacing this
    # identity-coordinate grid changes float32 rounding on general inputs.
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
    """Return the selected verified native 65,536-entry correction LUT."""
    if film_curve == 4:
        lut = decode_lut0(_LUT0_B85)
    elif film_curve == 2:
        lut = decode_film_curve_2_lut0()
    else:
        raise ValueError(f"unsupported FilmCurve: {film_curve}")
    lut.flags.writeable = False
    return lut


def correct_rgb16(rgb16: np.ndarray, film_curve: int = 4) -> np.ndarray:
    """Apply the state-free exact X5/949 CRawColorCorrection boundary."""
    return correct_x5_949(rgb16, x5_949_lut0(film_curve))


@cache
def c519_rgb_luts(gamma: float = 2.0) -> np.ndarray:
    """Return the selected exact native three-channel serializer LUTs."""
    encoded = {
        2.0: _GAMMA_2_0_RGB_LUTS_B85,
        2.1: _GAMMA_2_1_RGB_LUTS_B85,
        2.2: _GAMMA_2_2_RGB_LUTS_B85,
    }.get(gamma)
    if encoded is None:
        raise ValueError(f"unsupported Gamma: {gamma}")
    lut = decode_rgb_luts(encoded, RGB_LUT_SHA256[gamma])
    lut.flags.writeable = False
    return lut


def rgb8_tail(corrected_rgb16: np.ndarray, gamma: float = 2.0) -> np.ndarray:
    """Apply the proven native RGB16-to-RGB8 serializer tail."""
    source = np.asarray(corrected_rgb16, dtype=np.uint16)
    return (c519_rgb_luts(gamma)[np.arange(3), source >> 2] >> 6).astype(np.uint8)


def finish_rgb8(
    descriptor: np.ndarray,
    f0: np.ndarray,
    packed_directions: np.ndarray,
    film_curve: int = 4,
    gamma: float = 2.0,
) -> np.ndarray:
    """Finish demosaic, correction, and RGB8 encoding after the selector."""
    return rgb8_tail(correct_rgb16(finish_demosaic(
        descriptor, f0, packed_directions,
    ), film_curve), gamma)


def _render_descriptor_rgb8(
    descriptor: np.ndarray, film_curve: int, gamma: float,
) -> np.ndarray:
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
    return finish_rgb8(descriptor, f0, directions, film_curve, gamma)


def _tile_starts(length: int, size: int) -> list[int]:
    starts = list(range(0, length - size + 1, size))
    if starts[-1] != length - size:
        starts.append(length - size)
    return starts


def _render_tiles(
    descriptor: np.ndarray, active_w: int, active_h: int,
    film_curve: int, gamma: float,
) -> np.ndarray:
    output = np.empty((active_h, active_w, 3), dtype=np.uint8)
    for y in _tile_starts(active_h, ACTIVE_HEIGHT):
        for x in _tile_starts(active_w, ACTIVE_WIDTH):
            output[y:y + ACTIVE_HEIGHT, x:x + ACTIVE_WIDTH] = (
                _render_descriptor_rgb8(
                    descriptor[y:y + HEIGHT, x:x + WIDTH], film_curve, gamma,
                )
            )
    return output


def render_rgb8(fff) -> np.ndarray:
    """Render a supported scanner FFF through the exact recovered RGB8 path."""
    full_w, full_h, left, top, right, bottom = validate_supported(fff)
    correction = fff.settings["ImageCorrection"]
    film_curve, gamma = correction["FilmCurve"], correction["Gamma"]
    active_w, active_h = full_w - left - right, full_h - top - bottom
    width = active_w + 32
    if not width & 7 and width not in _EXACT_ALIGNED_NOISE_WIDTHS:
        fail(f"aligned native noise branch is not exact for descriptor width {width}")
    descriptor = rebuild_native_descriptor(
        fff.mosaic_u16,
        (full_w, full_h, left, top, right, bottom),
    )
    if width & 7:
        return _render_tiles(
            ap_filter(reduce_unaligned(descriptor)), active_w, active_h,
            film_curve, gamma,
        )

    aligned_descriptor = ap_filter(reduce_aligned(descriptor))
    unaligned_descriptor = ap_filter(reduce_unaligned(descriptor))
    if np.array_equal(aligned_descriptor, unaligned_descriptor):
        if (active_w, active_h) == (320, 240):
            return _render_descriptor_rgb8(aligned_descriptor, film_curve, gamma)
        return _render_tiles(
            aligned_descriptor, active_w, active_h, film_curve, gamma,
        )
    aligned = _render_tiles(
        aligned_descriptor, active_w, active_h, film_curve, gamma,
    )
    unaligned = _render_tiles(
        unaligned_descriptor, active_w, active_h, film_curve, gamma,
    )
    if not np.array_equal(aligned, unaligned):
        fail("native noise branches produce pointer-dependent RGB8 output")
    return aligned
