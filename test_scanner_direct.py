import base64
import hashlib
import lzma
import mmap
import os
import re
import shutil
import struct
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from PIL import Image
import pytest

from flexcolor import scanner_direct
from flexcolor._scanner_positive_data import (
    POSITIVE_DIRECT_LINEAR_MASTER_RGB_LUTS_B85,
    POSITIVE_DIRECT_RGB_LUTS_B85,
    POSITIVE_DIRECT_USM_GATE_B85,
    POSITIVE_DIRECT_USM_TONE_B85,
)
from flexcolor.scanner_direct import (
    _apply_usm_rgb14_rows,
    _rgb14_to_gray14,
    bw_direct_rgb_luts,
    bw_mixed_anchors_direct_rgb_luts,
    bw_shadow0_direct_rgb_luts,
    bw_shadow0_gray2_127_direct_rgb_luts,
    bw_shadow0_gray127_direct_rgb_luts,
    bw_shadow0_highlight15104_direct_rgb_luts,
    direct_rgb_luts,
    direct_usm_tone_lut,
    iter_x5_rgb14,
    legacy_direct_rgb_luts,
    positive_direct_linear_master_rgb_luts,
    positive_direct_rgb_luts,
    positive_direct_usm_gate_lut,
    render_blocks,
    validate_supported,
    write_rgb8,
    write_x5_rgb14,
)
from flexcolor.scanner_fff import UnsupportedFFF, read_scanner_fff
from research.build_c519_variants import c519_allocation, read_c519, replace_c519
from test_scanner_fff import build_synthetic_fff


def test_histogram_gray_mean_truncates_two_thirds(monkeypatch):
    from flexcolor import scanner_render

    # Native 0x702D4840 stores a float mean then calls the truncating helper;
    # the retained B&W Gray[2]=127 graph independently uses GrayOut=127.
    histogram = ((0, 0, 0, 0), (128, 128, 127, 128), (16383,) * 4)
    monkeypatch.setitem(scanner_render.HISTOGRAM_RGB_LUT_SHA256, (2.2, histogram), "test-only")
    original = scanner_render._c519_single_point_lut

    class GrayObserved(Exception):
        pass

    def observe(point_in, point_out):
        if point_in == 128:
            assert point_out == 127
            raise GrayObserved
        return original(point_in, point_out)

    monkeypatch.setattr(scanner_render, "_c519_single_point_lut", observe)
    with pytest.raises(GrayObserved):
        scanner_render._build_c519_histogram_rgb_luts(2.2, histogram)


_GENUINE_SOURCE = Path(
    "/Users/rohan/Downloads/20200606-01-01-Superia800/"
    "20200606-01-01-05-Superia800-base-2000PPI.fff"
)
_GENUINE_SOURCE_SHA256 = (
    "8963af3399320524acf9e49db330b3d652d8f3c96babbb6e51699b0217a6922d"
)
_PUBLIC_SAMPLES = Path(os.environ.get("FC_PUBLIC_SAMPLES", "/private/tmp/3f-public-samples"))
_DIRECT_FIXTURES = Path(os.environ.get("FC_DIRECT_FIXTURES", "/private/tmp"))
_LEGACY_PUBLIC_SOURCE = _PUBLIC_SAMPLES / "color_negative.fff"
_LEGACY_PUBLIC_SOURCE_SHA256 = (
    "e15fbef9a35c8647860ef0fdbfb63a7cca27669cfd3377e397d32ddc99f7a976"
)
_LEGACY_PUBLIC_NATIVE_RGB8_SHA256 = (
    "c2fcdd746e460c7f384769643bfc9860c9d540131fae7d6a41a678aaf2bd673e"
)
_POSITIVE_PUBLIC_SOURCE = _PUBLIC_SAMPLES / "color_positive.fff"
_POSITIVE_PUBLIC_SOURCE_SHA256 = (
    "17ad0258bf6f3da2d8e821b60b79d2f9b0957c29ab6c7e454566d3b1fc3517bb"
)
_POSITIVE_PUBLIC_NATIVE = _DIRECT_FIXTURES / (
    "public-3f-positive-usm-state-v2/native.tif"
)
_POSITIVE_PUBLIC_NATIVE_SHA256 = (
    "32830a50ae7024b4a629bd994e140e18e761a348b9768fc871c7d88b93877168"
)
_POSITIVE_PUBLIC_X5_SHA256 = (
    "6dac3fc71f4a97e860bf617a6b81cbf621a0b138231dfb3b02e670fd28340854"
)
_POSITIVE_PUBLIC_SOURCE_ORIENTED_RGB8_SHA256 = (
    "5397710ef36d21864acf775299cd1d994183ec2cad0f6ea9c864e80ab58da2a0"
)
_POSITIVE_PUBLIC_NATIVE_PIXEL_SHA256 = (
    "cc191ebccdd77b2a361a6c7d5b71e88a0d6e483354cd9039b09c0b81f26fb717"
)
_POSITIVE_LINEAR_MASTER_PUBLIC_SOURCE = _DIRECT_FIXTURES / (
    "public-3f-positive-history-index9/"
    "color-positive-history-index9.fff"
)
_POSITIVE_LINEAR_MASTER_PUBLIC_SOURCE_SHA256 = (
    "ae5eb27d01e8d0f4f928f3f77999893df3bdefc7f5d279c1f5968b9f2b4d3dce"
)
_POSITIVE_LINEAR_MASTER_PUBLIC_NATIVE = _DIRECT_FIXTURES / (
    "public-3f-positive-history-index9/native.tif"
)
_POSITIVE_LINEAR_MASTER_PUBLIC_NATIVE_SHA256 = (
    "706feb57488f87d12d63c60ea419f01f3b052e4c76c76c0ab13be41594185b82"
)
_POSITIVE_LINEAR_MASTER_SOURCE_ORIENTED_RGB8_SHA256 = (
    "54369654afeece028ae702271033d07aee4d3d82c1e9407e0258ebe85cab8f50"
)
_POSITIVE_LINEAR_MASTER_NATIVE_PIXEL_SHA256 = (
    "7bd61dfc59b136dded2dd0155c937f1ca11e625975d7461145aa53a0d6a3b918"
)
_BW_PUBLIC_SOURCE = _PUBLIC_SAMPLES / "black&white.fff"
_BW_PUBLIC_SOURCE_SHA256 = (
    "c1d8c860377587e538d9dc1ab73fa1bce0bf52bc5467f13dae12dbf491c1af39"
)
_BW_PUBLIC_NATIVE = _DIRECT_FIXTURES / (
    "public-3f-bw-gray-boundary-v2/native-original.tif"
)
_BW_PUBLIC_NATIVE_SHA256 = (
    "8b77a7c16da3d1132dd26743215040d89407894c1163980004599b835e5dd2a9"
)
_BW_PUBLIC_X5_SHA256 = (
    "913b1e09c0b03704816407c91c821827a2ace5dc269aade39d87cc93460b188e"
)
_BW_PUBLIC_RGB8_SHA256 = (
    "f26e6e32120a997681585e7326c86f84f4b6969cc36c4a4492f62606fdc5cda3"
)
_BW_USM_PUBLIC_SOURCE = _DIRECT_FIXTURES / (
    "public-3f-bw-history-index18-v2/"
    "black-and-white-history-index18.fff"
)
_BW_USM_PUBLIC_SOURCE_SHA256 = (
    "2758eba3c58c8e33d312c85d9c7e8436f4bd8c2f53368c01b475414f6b240ce0"
)
_BW_USM_PUBLIC_NATIVE = _DIRECT_FIXTURES / (
    "public-3f-bw-history-index18-v2/native.tif"
)
_BW_USM_PUBLIC_NATIVE_SHA256 = (
    "97e43a60b9f8642ecb661f9b353377cbe3d853917b8223d9234a2ace05276d94"
)
_BW_USM_PRE_RGB14_SHA256 = (
    "a43150fe38fe2c6404376179624fef56c4a3a582c1e69b44b1703fd9b1aa7912"
)
_BW_USM_POST_RGB14_SHA256 = (
    "5e31615f178dd9f32d5d402283b3983c2837b5f21b03906e9fabee69aead02ce"
)
_BW_USM_GRAY14_SHA256 = (
    "f77435d7a4b40b41f96db4032ee468b3869067c599bf65bfd60547989bf8294f"
)
_BW_USM_NATIVE_WORDS_SHA256 = (
    "ff0058d0bbbbe8e96eb594f4e8f164e640911619e050402de83a1c8138319c3e"
)
_BW_USM_GRAY8_SHA256 = (
    "88ea2c8a02e4496887381ae7ef565bf587daacf4ea53718c7ef2793f07da5119"
)
_BW_USM_RGB8_SHA256 = (
    "e1d21f5c5cc352ab9c648b2c6594de3db46c1292c8287f88d0a39d0594f46279"
)
_BW_SHADOW0_PUBLIC_SOURCE = _DIRECT_FIXTURES / (
    "public-3f-bw-shadow-boundary-v1/"
    "black-and-white-history-index17-shadow0.fff"
)
_BW_SHADOW0_PUBLIC_SOURCE_SHA256 = (
    "a662ce82eee5865778a94c44346c494cfa7d4c25d08e9f8f5b73d9fc494ed835"
)
_BW_SHADOW0_PUBLIC_NATIVE = _DIRECT_FIXTURES / (
    "public-3f-bw-shadow-boundary-v1/shadow0-reference-native.tif"
)
_BW_SHADOW0_PUBLIC_NATIVE_SHA256 = (
    "351883c0158b8b214720d3fff5db1bf2d5b65eae22f3c62c5b68f1c2472ca43e"
)
_BW_SHADOW0_GRAY14_SHA256 = (
    "b7b1191bb92c4cc6bfb0e5ea0a6e0b2d76b58fa5b0632f83d9ce18608d49e89f"
)
_BW_SHADOW0_NATIVE_WORDS_SHA256 = (
    "0773b89aa6da4eb1453fb1b946580592153e3d2ff90a3ab601747e2dffb41cb5"
)
_BW_SHADOW0_GRAY8_SHA256 = (
    "8f992d4df48bf87615654c9d820043a01f8f2796b6ffaacd892ae6797c1258de"
)
_BW_SHADOW0_RGB8_SHA256 = (
    "799539364f5dc2a1e89b0ef1e16aa379479a0204e4d5c0037cd41bbfcfc2fea7"
)
_BW_SHADOW0_GRAY127_PUBLIC_SOURCE = _DIRECT_FIXTURES / (
    "public-3f-c519-next-gray127-v1/"
    "black-and-white-index17-shadow0-gray-r127.fff"
)
_BW_SHADOW0_GRAY127_PUBLIC_SOURCE_SHA256 = (
    "9e975200eb3e24395a063e75aa506cf9f9a933902d381cadb5e175e82bbf9d83"
)
_BW_SHADOW0_GRAY127_PUBLIC_NATIVE = _DIRECT_FIXTURES / (
    "public-3f-c519-next-gray127-v1/gray127-reference-native.tif"
)
_BW_SHADOW0_GRAY127_HOOKED_NATIVE = _DIRECT_FIXTURES / (
    "public-3f-c519-next-gray127-v1/gray127-hooked-native.tif"
)
_BW_SHADOW0_GRAY127_PUBLIC_NATIVE_SHA256 = (
    "6989793d3867eb072848004471f4ea252767918657f752b0d49b6b54628549b1"
)
_BW_SHADOW0_GRAY127_GRAY14_SHA256 = (
    "0bc35ec43920cc389c1e297b63ef5f46fdf6320138714dae272386d0b9c27822"
)
_BW_SHADOW0_GRAY127_NATIVE_WORDS_SHA256 = (
    "85eaa1257e2b94c6a2cecb046be29105e1b5dc90037b15e4ac9f78e6ca4cb4a4"
)
_BW_SHADOW0_GRAY127_GRAY8_SHA256 = (
    "ca103a97b26df007fddb6a40340f6d29acb852a62a22e4eb03f1cb91346c901c"
)
_BW_SHADOW0_GRAY127_RGB8_SHA256 = (
    "23238349230086b041466bd3dc027346f901b9a2abea9f99f5aa124c2556b08e"
)
_BW_SHADOW0_GRAY2_127_PUBLIC_SOURCE = _DIRECT_FIXTURES / (
    "public-3f-c519-next-gray2-127-v1/"
    "black-and-white-index17-shadow0-gray-g127.fff"
)
_BW_SHADOW0_GRAY2_127_PUBLIC_SOURCE_SHA256 = (
    "bc5b0cbfcffb642d8c2c8abe9f0834586df78b9be5df018b2aec7ca0e507e615"
)
_BW_SHADOW0_GRAY2_127_PUBLIC_NATIVE = _DIRECT_FIXTURES / (
    "public-3f-c519-next-gray2-127-v1/gray2-reference-native.tif"
)
_BW_SHADOW0_GRAY2_127_HOOKED_NATIVE = _DIRECT_FIXTURES / (
    "public-3f-c519-next-gray2-127-v1/gray2-hooked-native.tif"
)
_BW_SHADOW0_GRAY2_127_PUBLIC_NATIVE_SHA256 = (
    "22b888f84821f3f9aad1c2d6d6bb7a39c8a795e8f1a0ae5f9066f46a557ccad2"
)
_BW_SHADOW0_GRAY2_127_GRAY14_SHA256 = (
    "84888f0d1716be69972ace869ac26f5ddcf6b22c80c80850aa0188b5e7ad59a3"
)
_BW_SHADOW0_GRAY2_127_NATIVE_WORDS_SHA256 = (
    "e9b5291cd04a405f15a585a876ea4a21a71c2374b7d4d86cc9e3186d108b3294"
)
_BW_SHADOW0_GRAY2_127_GRAY8_SHA256 = (
    "1140fe8d263ae1d4678bf39bdbea6b57d189b760a2c20147547e9aca5b683b5a"
)
_BW_SHADOW0_GRAY2_127_RGB8_SHA256 = (
    "e7189a07d3d1b0921dbbf663f157fa88273bba326711435e4048ceef4ffa86a5"
)
_BW_SHADOW0_HIGHLIGHT15104_PUBLIC_SOURCE = _DIRECT_FIXTURES / (
    "public-3f-c519-next-highlight15104-v1/"
    "black-and-white-index17-shadow0-gray128-highlight-r15104.fff"
)
_BW_SHADOW0_HIGHLIGHT15104_PUBLIC_SOURCE_SHA256 = (
    "74f3646f4acbddcb49f8a60f1fafac68db962d4a0387bdfa947537bcd43d008b"
)
_BW_SHADOW0_HIGHLIGHT15104_PUBLIC_NATIVE = _DIRECT_FIXTURES / (
    "public-3f-c519-next-highlight15104-v1/"
    "highlight15104-reference-native.tif"
)
_BW_SHADOW0_HIGHLIGHT15104_HOOKED_NATIVE = _DIRECT_FIXTURES / (
    "public-3f-c519-next-highlight15104-v1/"
    "highlight15104-hooked-native.tif"
)
_BW_SHADOW0_HIGHLIGHT15104_PUBLIC_NATIVE_SHA256 = (
    "b56009e10656c90fdf7e188939007da0848013e91722b3098cddf7e8c383d3cf"
)
_BW_SHADOW0_HIGHLIGHT15104_GRAY14_SHA256 = (
    "e314a6c19eb1b43026ed9b4df7a7dded99281a015d112852e1049169eba72a0d"
)
_BW_SHADOW0_HIGHLIGHT15104_NATIVE_WORDS_SHA256 = (
    "e4076a135301421ce504118d67c42a6b08e25b4a996debf88e6cca914828e3ed"
)
_BW_SHADOW0_HIGHLIGHT15104_GRAY8_SHA256 = (
    "88502fc017d1973f0a7902840abb35d71bb8c8e3e997c765f9c13f20a697ee18"
)
_BW_SHADOW0_HIGHLIGHT15104_RGB8_SHA256 = (
    "b2758fb68c91f2783515f6c29f4f0abdfbd0545fdf86eef3c202894fbadc5dce"
)
_BW_MIXED_ANCHORS_PUBLIC_SOURCE = _DIRECT_FIXTURES / (
    "public-3f-c519-mixed-anchors-v1/"
    "black-and-white-index17-mixed-anchors.fff"
)
_BW_MIXED_ANCHORS_PUBLIC_SOURCE_SHA256 = (
    "5ab0a70e3642edd515dc822b5d56077ad220b5813661fd78b9b44b36b1b06f20"
)
_BW_MIXED_ANCHORS_PUBLIC_NATIVE = _DIRECT_FIXTURES / (
    "public-3f-c519-mixed-anchors-v1/"
    "mixed-anchors-reference-native.tif"
)
_BW_MIXED_ANCHORS_HOOKED_NATIVE = _DIRECT_FIXTURES / (
    "public-3f-c519-mixed-anchors-v1/"
    "mixed-anchors-hooked-native.tif"
)
_BW_MIXED_ANCHORS_PUBLIC_NATIVE_SHA256 = (
    "5e348580bd1074d785fd026db849ec47e18401386fb5617f0f24026340e3145c"
)
_BW_MIXED_ANCHORS_GRAY14_SHA256 = (
    "42746199d79eabeaca5c8d3acde3878e8915e449d9bc606ef8f8ad7154aeb2f9"
)
_BW_MIXED_ANCHORS_NATIVE_WORDS_SHA256 = (
    "3a9fe3b4d152a235ba15f84a9680b26eb6d1df69d019b7bed6dcfe34c802d193"
)
_BW_MIXED_ANCHORS_GRAY8_SHA256 = (
    "bb8879440efeabebfafc050abb200186874669238b29fa60494dbe9d966d7979"
)
_BW_MIXED_ANCHORS_RGB8_SHA256 = (
    "3a8f190793c02e7ca87d0161c9a7d1cc070af41e58076db703ca868a2c3c0a81"
)
_USM_OFF_NATIVE_RGB8_SHA256 = (
    "a5645768e5bb4cebb463ac363f5cfbe571d6af675f1e14ccb6cc8aef3cf2eda3"
)
_USM_ON_NATIVE_RGB8_SHA256 = (
    "78eb01ea24a7d439d4013a40172d23e88278707e29db253813fbeac6b98e07fc"
)
_SUPERIA_NOOP_GATE_CELLS = (
    (
        "ApplyCNFilter",
        "e27fc2364ce9dc8556c06e152abf6ff288e5e7b1f5227b2239bfa7e8a401cdbb",
        "bbed2e5796333d113a15e2e422500fd4b32b272111eaf3e17186ca4261fd4b22",
    ),
    (
        "ApplyCC",
        "37168b5c47f7b0d7bedf737bd2ca63ea89668ae2d44c455b374f72c5034fac80",
        "5a403df50a795ffc0bef575d2f8f8c7606cdf84facf3b3accb97b719cce09f97",
    ),
    (
        "ApplySliders",
        "2e6c670f28e05def080a756f2e40b3bf0e5b0963d6ea2c09703a42569c5baf23",
        "e671aa7e6242ceee439888b47b92ddb73412ab600038ed0f9cc1e8ab8ee73305",
    ),
    (
        "ApplyCurves",
        "c382b5d36d44304caad5dc508227d40a8f9d528b9ef16aeb4798c3140cbc1310",
        "70fd7593e0c3925ca0149f0184a3c262b64372fda4bb5fa3575c841750d1a808",
    ),
)
_SUPERIA_HISTOGRAM_OFF_CELLS = (
    (
        True,
        "96848d1545cef7bfe4d46db0cd98a5f9f1e8630117261f31d03c92e06c59c8a5",
        "533352cb9bcdf6bbcf6bfd6fd7c3fb01bf12e093fea300f6c31c9d19a90768d1",
        "0ec851d6951240cc9ec9e9528b10ccb50a45e8fa7d593c3a62c57532a6e992f3",
    ),
    (
        False,
        "24ed74e7467add6a45ed112d205ece8074be429c171ad4c4a173373accc53b8d",
        "a1da0312fabd9bd64c120f9514c130438e6318df6580d16590ef987f4d20110e",
        "fe72f29543d0b960a1650d7e1bb82b6e70838c1959f93487b84ef19a36cb1011",
    ),
)
_F06_SOURCE = Path(
    "/Users/rohan/Downloads/20200606-01-01-Superia800/"
    "20200606-01-01-06-Superia800-F06-2000PPI.fff"
)
_F06_SOURCE_SHA256 = (
    "17bd0ee2f46ae3c36a3df93d13b4ccb7d7bad9cbf6d9fe06094d7021f63a09e3"
)
_F06_NATIVE_RGB8_SHA256 = (
    "54d339ca7ef0f57a560d7f8c73da55d83a78a162ebf3ee8fd9808f6e1e0c0b6a"
)
_F04_F05_F06_STRIP_SOURCE = Path(
    "/Users/rohan/Downloads/20200606-01-01-Superia800/"
    "20200606-01-01-05-Superia800-F04-F05-F06-2000PPI.fff"
)
_F04_F05_F06_STRIP_SOURCE_SHA256 = (
    "170cf242f55915848c25bcfdac5efc277cfdcdf51de0f36251aebe140daa6901"
)
_F04_F05_F06_STRIP_NATIVE_RGB8_SHA256 = (
    "1f3d6ddef8118874d190f44685cd36fd0bd83e8c2c774a697f6d9c176ab0840a"
)
_F04_SOURCE = Path(
    "/Users/rohan/Downloads/20200606-01-01-Superia800/"
    "20200606-01-01-06-Superia800-F04-2000PPI.fff"
)
_F04_SOURCE_SHA256 = (
    "1ebbbc98f0621049ac7eef9355154ecbe0879d3ff6cc09c80dfcc9193e1346cb"
)
_F04_NATIVE_RGB8_SHA256 = (
    "8a019719f6f5469f7c26fa75046906d93023fd8338ba47ac57a1958b67be949b"
)
_F04_4000_SOURCE = Path(
    "/Users/rohan/Downloads/20200606-01-01-Superia800/"
    "20200606-01-01-06-Superia800-F04-4000PPI.fff"
)
_F04_4000_SOURCE_SHA256 = (
    "061172ceadd8816c6d16a5d121644598c002d779a3304b1457c5d224341849c8"
)
_F04_4000_NATIVE_RGB8_SHA256 = (
    "6f84395dbeae530edcbb064371af3e6af3ddcd003f420bd8b8ca69b7e90642bc"
)
_F04_8000_SOURCE = Path(
    "/Users/rohan/Downloads/20200606-01-01-Superia800/"
    "20200606-01-01-06-Superia800-F04-8000PPI.fff"
)
_F04_8000_SOURCE_SHA256 = (
    "2fe66e3835802b58db8b635aec294c6f82a216a601ccb08046b1c5c15badaede"
)
_F04_8000_NATIVE_RGB8_SHA256 = (
    "743ddb98b353af3b6d1fd046a17881ced685db279f5a248f259de7a992f3d2c4"
)
_F06_4000_SOURCE = Path(
    "/Users/rohan/Downloads/20200606-01-01-Superia800/"
    "20200606-01-01-06-Superia800-F06-4000PPI.fff"
)
_F06_4000_SOURCE_SHA256 = (
    "89f6a9cca953d2924e9dce8e43aa844901dc07421d7416d95e1e174ab51568f8"
)
_F06_4000_NATIVE_RGB8_SHA256 = (
    "b36e1ed694169451201839fe36dd6301191f3312cb6a0eacb73eb98629152be1"
)
_F06_8000_SOURCE = Path(
    "/Users/rohan/Downloads/20200606-01-01-Superia800/"
    "20200606-01-01-06-Superia800-F06-8000PPI.fff"
)
_F06_8000_SOURCE_SHA256 = (
    "6dc0b0b0ebd881e62ebbe87cecc2223441d1fcbbc097e68d6b8771264c53b560"
)
_F06_8000_NATIVE_RGB8_SHA256 = (
    "5dac85ff2fddf551dde6817e82ceb2ff8a89239007c740f861a8f7e263abbd86"
)
_EXACT_4000PPI_CELLS = (
    (
        "F01",
        Path(
            "/Users/rohan/Downloads/20200606-01-01-Superia800/"
            "20200606-01-01-06-Superia800-F01-4000PPI.fff"
        ),
        "cc62a7c854d2d7010236465cd0d6f9373f77ea15eec79722814a3cc6d72b04b2",
        5807,
        "bbe1515316467ced70a5652c70c7c3b5b31b788a7609ae79bacf6b21790ab45f",
    ),
    (
        "F02",
        Path(
            "/Users/rohan/Downloads/20200606-01-01-Superia800/"
            "20200606-01-01-06-Superia800-F02-4000PPI.fff"
        ),
        "45dc82a28753f18f2d62d51058f14707e48cd907df2ef4bdb16f370a41855666",
        5900,
        "f6e5a0109c6f828fbeafd7e553ebbbdae979cd7deeea0f7623a35bfe08efcea9",
    ),
    (
        "F05",
        Path(
            "/Users/rohan/Downloads/20200606-01-01-Superia800/"
            "20200606-01-01-06-Superia800-F05-4000PPI.fff"
        ),
        "41cf29e35c10541d64376d2d76c820f69cc51d8e991d62e7f84250327dd72bf6",
        6027,
        "4be5d343aab43fe530f86ad5e4b37b7d5f17fa66faad7b603f5ba23fc4cfec7d",
    ),
)
_EXACT_8000PPI_CELLS = (
    (
        "F01",
        Path(
            "/Users/rohan/Downloads/20200606-01-01-Superia800/"
            "20200606-01-01-06-Superia800-F01-8000PPI.fff"
        ),
        "842672945a6a998107cd15c8b38fad09d7adcfabcc92d18888248010846f1ce9",
        11681,
        "9f2acf6281c2847206874dfe80df112a5c863b6f07ca4d8a0ced6e139554781f",
    ),
    (
        "F02",
        Path(
            "/Users/rohan/Downloads/20200606-01-01-Superia800/"
            "20200606-01-01-06-Superia800-F02-8000PPI.fff"
        ),
        "ed6b1c58e6e3fa9756f51474c935cd8028e227107d29a1f04f6c2cdb8547e689",
        11801,
        "953656ecd9b49c3c70868b8b665a03ab16ce5fea6cac988d8284b8dd4439d03c",
    ),
    (
        "F05",
        Path(
            "/Users/rohan/Downloads/20200606-01-01-Superia800/"
            "20200606-01-01-06-Superia800-F05-8000PPI.fff"
        ),
        "57dff8faf66a1ac4be8fe8f2a1598a3afaf805eaf38364cbd698ead6d73b6f67",
        12078,
        "0688b922f6d37a26c8af8a804b7496bbcae17d35a6ea6e271d6314d6cce7f3c2",
    ),
)
_FINAL_EXACT_CORPUS_CELLS = (
    (
        "F01-F02-F03-strip-2000",
        Path(
            "/Users/rohan/Downloads/20200606-01-01-Superia800/"
            "20200606-01-01-05-Superia800-F01-F02-F03-2000PPI.fff"
        ),
        "e9b2be8ca9ad91f1e40f45d97ab38095713a7dcc431c88a7ae2a8f1a0871254e",
        8905,
        "ae00f92bbe05ddb46afc3162f651d405f853d26bb106aea921e7553f7cf98619",
    ),
    (
        "F01-2000",
        Path(
            "/Users/rohan/Downloads/20200606-01-01-Superia800/"
            "20200606-01-01-06-Superia800-F01-2000PPI.fff"
        ),
        "ca09c6d299f1b974b47424a2bc7a8f41d15c7c644c969c6b085281c26f3d44a8",
        2927,
        "4fb294d0aea8c4b8ac628c146ad7fbb534c5442472903b02de7f6cf6ca6516b4",
    ),
    (
        "F02-2000",
        Path(
            "/Users/rohan/Downloads/20200606-01-01-Superia800/"
            "20200606-01-01-06-Superia800-F02-2000PPI.fff"
        ),
        "844dbe950dc87f9fb698c76d244bd6fc39b90fa3c9b8fcb041dfcdd7a558e0f5",
        2950,
        "d5a2daa89a6d51a8e8c1fc7d1c43e88b209e80283ee08fb32447308acf07d1dd",
    ),
    (
        "F03-2000",
        Path(
            "/Users/rohan/Downloads/20200606-01-01-Superia800/"
            "20200606-01-01-06-Superia800-F03-2000PPI.fff"
        ),
        "b68e0156fb8f76d4ad171ef8f02e4d040b8d7d69b2aedef247bc15af4df64ae2",
        3007,
        "66645347bd0596988c8d74ad77de4f40e45d26ce1bd469a083042f03a0ab0c03",
    ),
    (
        "F05-2000",
        Path(
            "/Users/rohan/Downloads/20200606-01-01-Superia800/"
            "20200606-01-01-06-Superia800-F05-2000PPI.fff"
        ),
        "173dd4421359902686406b91939935b30d2b64bdc4b3733114d9c9396b451b6e",
        3000,
        "59f185b84b7c730399d1e3f90c720334081d724cf8325f6ea6a8b8fd92dd84b6",
    ),
    (
        "F03-4000",
        Path(
            "/Users/rohan/Downloads/20200606-01-01-Superia800/"
            "20200606-01-01-06-Superia800-F03-4000PPI.fff"
        ),
        "e8d0d71865d1319642d72784542381a48b6baa4cffa38a912b3d4bef0bc76252",
        6014,
        "b27915c28a01b69bb8ca3f26296e88245263dd52f599d8cb3c1562b387c2a40d",
    ),
    (
        "F03-8000",
        Path(
            "/Users/rohan/Downloads/20200606-01-01-Superia800/"
            "20200606-01-01-06-Superia800-F03-8000PPI.fff"
        ),
        "82a528ef7b60123bc812def1ed55d6c25fcd9fb8cb9536870f702172996c1633",
        11974,
        "b4b17c8a45bcb84f1d805169c713d5b874dee476cbd8114ec2311e2063f82be0",
    ),
)


@pytest.fixture
def genuine_usm_off(tmp_path):
    if not _GENUINE_SOURCE.is_file():
        pytest.skip("genuine Superia direct-RGB corpus is not installed")
    data = _GENUINE_SOURCE.read_bytes()
    assert hashlib.sha256(data).hexdigest() == _GENUINE_SOURCE_SHA256
    settings = read_c519(data)
    correction = settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"]
    correction["ApplyUSM"] = False
    path = tmp_path / "superia-usm-off.fff"
    path.write_bytes(replace_c519(data, settings))
    return path


def test_direct_rgb_lut_capture_has_durable_native_hash():
    payload = direct_rgb_luts().astype("<u2", copy=False).tobytes()
    assert hashlib.sha256(payload).hexdigest() == (
        "24bc416c50a954398bc41db178ea8f61e67e38a8e2d39d97857098eb44a71599"
    )


def test_legacy_direct_rgb_lut_capture_has_durable_native_hashes():
    tables = legacy_direct_rgb_luts()
    payload = tables.astype("<u2", copy=False).tobytes()

    assert tables.shape == (3, 16384)
    assert tables.dtype == np.dtype("uint16")
    assert not tables.flags.writeable
    assert hashlib.sha256(payload).hexdigest() == (
        "f0e501cfbd89cf96816070a1042152948f5d96db4202190d0df8030ac37791ca"
    )
    assert tuple(
        hashlib.sha256(payload[channel * 32768:(channel + 1) * 32768]).hexdigest()
        for channel in range(3)
    ) == (
        "7fd99453f249524a6ae819b3c1719c3f430158137a6a65cf98801063c0b04c0f",
        "6c25d3616d8148c87e8323f7fcfc72ab38f5e1454e8cf570ff060ebe032641c0",
        "4005740cd4eaa20ba48657658a80ca6c6c1b7a3ffbd0bfa594bba8cebc2ffbc1",
    )


def test_positive_direct_capture_assets_have_durable_native_hashes():
    tables = positive_direct_rgb_luts()
    table_payload = tables.astype("<u2", copy=False).tobytes()
    tone = direct_usm_tone_lut(50)
    tone_payload = tone.astype("<i4", copy=False).tobytes()
    gate = positive_direct_usm_gate_lut()

    assert tables.shape == (3, 16384)
    assert tables.dtype == np.dtype("uint16")
    assert not tables.flags.writeable
    assert hashlib.sha256(table_payload).hexdigest() == (
        "3b8eb3547107bd438261c69a6d524c75adf9ff65fdd52e508d0ebbba1ffa3b33"
    )
    assert tuple(
        hashlib.sha256(table_payload[channel * 32768:(channel + 1) * 32768]).hexdigest()
        for channel in range(3)
    ) == (
        "decabcf88806765921896d1538175685ef9b3c76a74d25d7ce89260757e7e716",
        "b4a9ac54e7a309b591b4219aea7c723a09e660d4f9440c7282be403056cca922",
        "5013359a549630a28da7cab5627a8e0fd4bf54dd78e3a0daf0888d190758a99b",
    )
    assert tone.shape == (16384,)
    assert tone.dtype == np.dtype("int32")
    assert not tone.flags.writeable
    assert hashlib.sha256(tone_payload).hexdigest() == (
        "0bfd64fc07111dc583462da3b5a32be0532a892cd6f3055af12d0e33c507d513"
    )
    assert (int(tone.min()), int(tone.max()), np.unique(tone).size) == (-100, 50, 151)
    assert gate.shape == (16384,)
    assert gate.dtype == np.dtype("uint8")
    assert not gate.flags.writeable
    assert hashlib.sha256(gate.tobytes()).hexdigest() == (
        "ce0a37f660c1bb6ed8740765595f9eb1575179ee2a9b54372f1d8138db49fee7"
    )
    assert np.all(gate[:65] == 0)
    np.testing.assert_array_equal(gate[65:193], np.arange(1, 256, 2, dtype=np.uint8))
    assert np.all(gate[192:] == 255)


def test_positive_linear_master_capture_asset_has_durable_native_hashes():
    tables = positive_direct_linear_master_rgb_luts()
    payload = tables.astype("<u2", copy=False).tobytes()

    assert tables.shape == (3, 16384)
    assert tables.dtype == np.dtype("uint16")
    assert not tables.flags.writeable
    assert hashlib.sha256(payload).hexdigest() == (
        "2fa0cb110776a37357fa9ccb0e676733d100dfc38aca2d82afa7d354599ca703"
    )
    assert tuple(
        hashlib.sha256(payload[channel * 32768:(channel + 1) * 32768]).hexdigest()
        for channel in range(3)
    ) == (
        "98145c70b1fda70a4ad5dace258c6664454dacdca03a2775741de252d6e3a5c2",
        "fdb50bf47bd96f16ef26cbcab64db86e43a02dcc7ceaa4ccac99d18c47c68d05",
        "0200c416d6e69b77709123404ac081b31a1235232a66808c4f77bc120a660ac3",
    )
    assert [np.unique(tables[channel]).size for channel in range(3)] == [
        13633, 12929, 12225,
    ]
    np.testing.assert_array_equal(tables[:, (0, -1)], [[0, 16383]] * 3)


def test_positive_usm_constructors_match_complete_frozen_captures(monkeypatch):
    expected_tone = np.frombuffer(
        lzma.decompress(base64.b85decode(POSITIVE_DIRECT_USM_TONE_B85)), dtype="<i4",
    )
    expected_gate = np.frombuffer(
        lzma.decompress(base64.b85decode(POSITIVE_DIRECT_USM_GATE_B85)), dtype="u1",
    )
    direct_usm_tone_lut.cache_clear()
    positive_direct_usm_gate_lut.cache_clear()
    def reject_capture_decode(*args):
        raise AssertionError("USM constructors must not decode captured tables")
    monkeypatch.setattr(base64, "b85decode", reject_capture_decode)
    np.testing.assert_array_equal(direct_usm_tone_lut(50), expected_tone)
    np.testing.assert_array_equal(positive_direct_usm_gate_lut(), expected_gate)


@pytest.mark.parametrize(("builder", "capture"), [
    (direct_rgb_luts, scanner_direct._DIRECT_RGB_LUTS_B85),
    (legacy_direct_rgb_luts, scanner_direct._LEGACY_DIRECT_RGB_LUTS_B85),
    (positive_direct_rgb_luts, POSITIVE_DIRECT_RGB_LUTS_B85),
    (positive_direct_linear_master_rgb_luts, POSITIVE_DIRECT_LINEAR_MASTER_RGB_LUTS_B85),
])
def test_direct_rgb_constructors_match_complete_frozen_captures(
    builder, capture, monkeypatch,
):
    expected = np.frombuffer(lzma.decompress(base64.b85decode(capture)), dtype="<u2")
    builder.cache_clear()
    def reject_capture_decode(*args):
        raise AssertionError("direct constructors must not decode captured tables")
    monkeypatch.setattr(base64, "b85decode", reject_capture_decode)
    np.testing.assert_array_equal(builder().ravel(), expected)


def test_positive_rgb_constructor_rejects_wrong_master(monkeypatch):
    positive_direct_rgb_luts.cache_clear()
    monkeypatch.setattr(
        scanner_direct, "_c519_four_point_lut", lambda *args: np.arange(16384),
    )
    with pytest.raises(ValueError, match="SHA-256"):
        positive_direct_rgb_luts()


@pytest.mark.parametrize("builder", [direct_rgb_luts, legacy_direct_rgb_luts])
def test_negative_direct_rgb_constructor_rejects_wrong_channel(builder, monkeypatch):
    builder.cache_clear()
    monkeypatch.setattr(scanner_direct, "_C519_CHANNEL_NEGATIVE_POINTS", ((128, 128),) * 3)
    with pytest.raises(ValueError, match="SHA-256"):
        builder()


@pytest.mark.parametrize(("builder", "fingerprint"), [
    (lambda: direct_usm_tone_lut(50), "_POSITIVE_DIRECT_USM_TONE_SHA256"),
    (positive_direct_usm_gate_lut, "_POSITIVE_DIRECT_USM_GATE_SHA256"),
])
def test_positive_usm_constructors_reject_native_hash_mismatch(
    builder, fingerprint, monkeypatch,
):
    direct_usm_tone_lut.cache_clear()
    positive_direct_usm_gate_lut.cache_clear()
    monkeypatch.setattr(scanner_direct, fingerprint, "0" * 64)
    with pytest.raises(ValueError, match="SHA-256"):
        builder()


def test_bw_direct_generated_luts_match_native_capture_hashes():
    tables = bw_direct_rgb_luts()
    payload = tables.astype("<u2", copy=False).tobytes()

    assert tables.shape == (3, 16384)
    assert tables.dtype == np.dtype("uint16")
    assert not tables.flags.writeable
    assert np.array_equal(tables[0], tables[1])
    assert np.array_equal(tables[1], tables[2])
    assert hashlib.sha256(payload).hexdigest() == (
        "d63d2f13f99728e13adcdb5d6ea71b32bba46338d6c4c3a2abc5aa4da471dfab"
    )
    assert tuple(
        hashlib.sha256(payload[channel * 32768:(channel + 1) * 32768]).hexdigest()
        for channel in range(3)
    ) == (
        "33649f9777f739754f754e9aa322906b76b577495963a55d01f4210a65a21e44",
        "33649f9777f739754f754e9aa322906b76b577495963a55d01f4210a65a21e44",
        "33649f9777f739754f754e9aa322906b76b577495963a55d01f4210a65a21e44",
    )


def test_bw_shadow0_generated_luts_match_native_capture_hashes():
    tables = bw_shadow0_direct_rgb_luts()
    payload = tables.astype("<u2", copy=False).tobytes()

    assert tables.shape == (3, 16384)
    assert tables.dtype == np.dtype("uint16")
    assert not tables.flags.writeable
    assert np.array_equal(tables[0], tables[1])
    assert np.array_equal(tables[1], tables[2])
    assert hashlib.sha256(payload).hexdigest() == (
        "f563ef3f9f5ddfe4f6f4d5ed7e937f6b90baf6d6f4830eae355762a6e57dd1ed"
    )
    assert tuple(
        hashlib.sha256(payload[channel * 32768:(channel + 1) * 32768]).hexdigest()
        for channel in range(3)
    ) == (
        "233eb0f779dccdbd0365337268cd6ee25d9de82cacb15c448ebf417aa6efe124",
        "233eb0f779dccdbd0365337268cd6ee25d9de82cacb15c448ebf417aa6efe124",
        "233eb0f779dccdbd0365337268cd6ee25d9de82cacb15c448ebf417aa6efe124",
    )


def test_bw_shadow0_gray127_generated_luts_match_native_capture_hashes():
    tables = bw_shadow0_gray127_direct_rgb_luts()
    payload = tables.astype("<u2", copy=False).tobytes()

    assert tables.shape == (3, 16384)
    assert tables.dtype == np.dtype("uint16")
    assert not tables.flags.writeable
    assert not np.array_equal(tables[0], tables[1])
    assert np.array_equal(tables[1], tables[2])
    assert hashlib.sha256(payload).hexdigest() == (
        "9af941549f6e4eaf8bbce1727e8055ad6982ad064ef4fc9dcb082944038035cb"
    )
    assert tuple(
        hashlib.sha256(payload[channel * 32768:(channel + 1) * 32768]).hexdigest()
        for channel in range(3)
    ) == (
        "233eb0f779dccdbd0365337268cd6ee25d9de82cacb15c448ebf417aa6efe124",
        "63177d9e98cb8b01dee634899c3af1b85614a2986c727ad31f75d3cca2f1bb86",
        "63177d9e98cb8b01dee634899c3af1b85614a2986c727ad31f75d3cca2f1bb86",
    )


def test_bw_shadow0_gray2_127_generated_luts_match_native_capture_hashes():
    tables = bw_shadow0_gray2_127_direct_rgb_luts()
    payload = tables.astype("<u2", copy=False).tobytes()

    assert tables.shape == (3, 16384)
    assert tables.dtype == np.dtype("uint16")
    assert not tables.flags.writeable
    assert not np.array_equal(tables[0], tables[1])
    assert np.array_equal(tables[0], tables[2])
    assert hashlib.sha256(payload).hexdigest() == (
        "43982da66499a17c76bbb3580c10cf30e575973e7d27dee477d5d1d9d191cb4c"
    )
    assert tuple(
        hashlib.sha256(payload[channel * 32768:(channel + 1) * 32768]).hexdigest()
        for channel in range(3)
    ) == (
        "63177d9e98cb8b01dee634899c3af1b85614a2986c727ad31f75d3cca2f1bb86",
        "233eb0f779dccdbd0365337268cd6ee25d9de82cacb15c448ebf417aa6efe124",
        "63177d9e98cb8b01dee634899c3af1b85614a2986c727ad31f75d3cca2f1bb86",
    )


def test_bw_shadow0_highlight15104_generated_luts_match_native_capture_hashes():
    tables = bw_shadow0_highlight15104_direct_rgb_luts()
    payload = tables.astype("<u2", copy=False).tobytes()

    assert tables.shape == (3, 16384)
    assert tables.dtype == np.dtype("uint16")
    assert not tables.flags.writeable
    assert not np.array_equal(tables[0], tables[1])
    assert np.array_equal(tables[1], tables[2])
    assert hashlib.sha256(payload).hexdigest() == (
        "519f37fbaf2b38232b31594572a207d86563907a9fb70b66bfa67b63dc6b739e"
    )
    assert tuple(
        hashlib.sha256(payload[channel * 32768:(channel + 1) * 32768]).hexdigest()
        for channel in range(3)
    ) == (
        "de378467cdeae1f91e12148fe0433c6ca59636148e556272fb455daffabb8af1",
        "233eb0f779dccdbd0365337268cd6ee25d9de82cacb15c448ebf417aa6efe124",
        "233eb0f779dccdbd0365337268cd6ee25d9de82cacb15c448ebf417aa6efe124",
    )


def test_bw_mixed_anchors_generated_luts_match_native_capture_hashes():
    tables = bw_mixed_anchors_direct_rgb_luts()
    payload = tables.astype("<u2", copy=False).tobytes()

    assert tables.shape == (3, 16384)
    assert tables.dtype == np.dtype("uint16")
    assert not tables.flags.writeable
    assert not np.array_equal(tables[0], tables[1])
    assert not np.array_equal(tables[1], tables[2])
    assert not np.array_equal(tables[0], tables[2])
    assert hashlib.sha256(payload).hexdigest() == (
        "b4f1eb8ebad77bac57798e38a5fa60df1813757d86af8bb6c7df0138fa3ab915"
    )
    assert tuple(
        hashlib.sha256(payload[channel * 32768:(channel + 1) * 32768]).hexdigest()
        for channel in range(3)
    ) == (
        "89ece370622555bf433b5505527c395fb057d9d36b68ac97cc721349f2125593",
        "233eb0f779dccdbd0365337268cd6ee25d9de82cacb15c448ebf417aa6efe124",
        "3ee0c5ddc3dfd03940dc21a5c16e678af5cf44f3a677a1420cb3160359f62847",
    )


def test_bw_rgb_to_gray_preserves_native_binary64_weighting():
    source = np.array([[[1771, 1719, 1219]]], dtype=np.uint16)

    np.testing.assert_array_equal(
        _rgb14_to_gray14(source), np.array([[1693]], dtype=np.uint16),
    )


def _legacy_direct_stub():
    width, height = 4877, 4916
    return SimpleNamespace(
        has_b4c3_tag=False,
        byteorder=False,
        compression=1,
        photometric=2,
        ifd0_bits_per_sample=(16, 16, 16),
        ifd0_samples_per_pixel=3,
        ifd0_planar_config=None,
        ifd0_rows_per_strip=height,
        ifd0_strip_byte_count=width * height * 6,
        width=width,
        height=height,
        acquisition={
            "payload_length": 49,
            "fx_id": "FX02111002",
            "software": "3.9.3 Mac",
            "ppi": 2198,
            "frame_holder": 101,
        },
        current_ix=3,
        settings={"ImageCorrection": {}, "ImageDescription": {"Rotation": 0}},
    )


def test_legacy_direct_cell_preserves_boolean_validation_contract(monkeypatch):
    fff = _legacy_direct_stub()
    monkeypatch.setattr(
        scanner_direct,
        "correction_fingerprint",
        lambda record: (
            "6c1b4d227eb1603e3452f59e2576862f5799c4fa93837d201ca52c3855d1573e"
            if "Rotation" in record else
            "a3a5a2206a7e6dce40ffd72a655434c5303a752aa8d28ba8c87cd7274efd1a22"
        ),
    )

    assert validate_supported(fff) is True


@pytest.mark.parametrize(("scope", "field", "value", "message"), (
    ("layout", "byteorder", True, "TIFF layout"),
    ("layout", "ifd0_bits_per_sample", (8, 8, 8), "TIFF layout"),
    ("layout", "ifd0_planar_config", 2, "TIFF layout"),
    ("acquisition", "payload_length", 48, "acquisition cell"),
    ("acquisition", "fx_id", "FX02111003", "acquisition cell"),
    ("acquisition", "software", "3.9.3 PC", "acquisition cell"),
    ("acquisition", "ppi", 2199, "geometry/holder/C519 cell"),
    ("acquisition", "frame_holder", 100, "geometry/holder/C519 cell"),
    ("geometry", "width", 4878, "geometry/holder/C519 cell"),
    ("geometry", "height", 4915, "geometry/holder/C519 cell"),
    ("fingerprint", "correction", None, "geometry/holder/C519 cell"),
))
def test_legacy_direct_cell_rejects_every_unproven_boundary(
    monkeypatch, scope, field, value, message,
):
    fff = _legacy_direct_stub()
    fingerprint = (
        "a3a5a2206a7e6dce40ffd72a655434c5303a752aa8d28ba8c87cd7274efd1a22"
    )
    if scope == "layout":
        setattr(fff, field, value)
    elif scope == "acquisition":
        fff.acquisition[field] = value
    elif scope == "geometry":
        setattr(fff, field, value)
        fff.ifd0_rows_per_strip = fff.height
        fff.ifd0_strip_byte_count = fff.width * fff.height * 6
    else:
        fingerprint = "0" * 64
    monkeypatch.setattr(
        scanner_direct, "correction_fingerprint", lambda _correction: fingerprint,
    )

    with pytest.raises(UnsupportedFFF, match=message):
        validate_supported(fff)


def test_legacy_direct_pipeline_is_block_invariant(monkeypatch):
    height, width = 9, 11
    rgb14 = (
        (np.arange(height * width * 3, dtype=np.uint32) * 137 + 17) % 16384
    ).astype(np.uint16).reshape(height, width, 3)
    stored = (rgb14 << 2).astype(">u2")
    fff = SimpleNamespace(
        height=height,
        mapped_ifd0_u16=lambda: stored,
    )
    monkeypatch.setattr(
        scanner_direct,
        "_validated_direct_cell",
        lambda _fff: scanner_direct._LEGACY_NEGATIVE_CELL,
    )

    digests = []
    for rows_per_block in (1, 2, 4, height):
        digest = hashlib.sha256()
        for block in render_blocks(fff, rows_per_block=rows_per_block):
            digest.update(block.tobytes())
        digests.append(digest.hexdigest())

    assert len(set(digests)) == 1


@pytest.mark.parametrize("source,index", (
    (_LEGACY_PUBLIC_SOURCE, 3), (_POSITIVE_PUBLIC_SOURCE, 12), (_BW_PUBLIC_SOURCE, 20),
))
def test_legacy_selected_history_must_match_both_output_paths(source, index):
    if not source.is_file():
        pytest.skip("public legacy source is not installed")
    fff = read_scanner_fff(source, load_ifd0_pixels=False)
    assert fff.current_ix == index
    validate_supported(fff)
    for wrong in (index - 1, float(index), True):
        fff.current_ix = wrong
        for iterator in (iter_x5_rgb14, render_blocks):
            with pytest.raises(UnsupportedFFF, match="C519 history index"):
                next(iterator(fff))


@pytest.mark.parametrize("orientation", [2, 3, 4, 5, 6, 7, 8])
def test_direct_tiff_orientation_rejected_before_mapping(orientation):
    fff = _legacy_direct_stub()
    fff._ifds = [{274: (3, 1, struct.pack(">HH", orientation, 0))}]
    for iterator in (iter_x5_rgb14, render_blocks):
        with pytest.raises(UnsupportedFFF, match="TIFF Orientation"):
            next(iterator(fff))


def test_negative_serialized_rotation_rejected_before_output(tmp_path):
    from flexcolor.cli import main

    if not _LEGACY_PUBLIC_SOURCE.is_file():
        pytest.skip("public legacy negative is not installed")
    original = read_scanner_fff(_LEGACY_PUBLIC_SOURCE, load_ifd0_pixels=False)
    changed = tmp_path / "rotate.fff"
    shutil.copyfile(_LEGACY_PUBLIC_SOURCE, changed)
    with changed.open("r+b") as stream, mmap.mmap(stream.fileno(), 0) as data:
        offset, size = c519_allocation(data)
        length, = struct.unpack_from(">I", data, offset)
        xml = data[offset + 4:offset + 4 + length]
        rotations = list(re.finditer(rb"<key>Rotation</key>\s*<integer>(\d+)</integer>", xml))
        start, end = rotations[original.current_ix].span(1)
        assert xml[start:end] == b"0"
        payload = xml[:start] + b"90" + xml[end:]
        assert len(payload) + 4 <= size
        data[offset:offset + 4 + len(payload)] = struct.pack(">I", len(payload)) + payload
    mutated = read_scanner_fff(changed, load_ifd0_pixels=False)
    assert mutated.settings["ImageCorrection"] == original.settings["ImageCorrection"]
    assert mutated.settings["ImageDescription"] == {
        **original.settings["ImageDescription"], "Rotation": 90,
    }
    for option in ("-o", "--x5-out"):
        destination = tmp_path / "existing.tif"
        destination.write_bytes(b"preserve")
        with pytest.raises(SystemExit, match="ImageDescription/rotation"):
            main(["fff", str(changed), option, str(destination)])
        assert destination.read_bytes() == b"preserve"
    assert not list(tmp_path.glob("*.tmp.tif"))


def test_public_legacy_direct_rgb_matches_native_zero_tolerance():
    if not _LEGACY_PUBLIC_SOURCE.is_file():
        pytest.skip("public FlexColor 3.9.3 direct-RGB fixture is not installed")
    source_digest = hashlib.sha256()
    with _LEGACY_PUBLIC_SOURCE.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            source_digest.update(chunk)
    assert source_digest.hexdigest() == _LEGACY_PUBLIC_SOURCE_SHA256
    fff = read_scanner_fff(_LEGACY_PUBLIC_SOURCE, load_ifd0_pixels=False)

    assert validate_supported(fff) is True
    decoded_digest = hashlib.sha256()
    rows = 0
    for block in render_blocks(fff, rows_per_block=64):
        decoded_digest.update(block.tobytes())
        rows += len(block)

    assert rows == 4916
    assert decoded_digest.hexdigest() == _LEGACY_PUBLIC_NATIVE_RGB8_SHA256


def test_public_positive_x5_boundary_preserves_only_proven_low_bit_residue():
    if not _POSITIVE_PUBLIC_SOURCE.is_file():
        pytest.skip("public FlexColor 3.9.3 positive fixture is not installed")
    source_digest = hashlib.sha256()
    with _POSITIVE_PUBLIC_SOURCE.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            source_digest.update(chunk)
    assert source_digest.hexdigest() == _POSITIVE_PUBLIC_SOURCE_SHA256
    fff = read_scanner_fff(_POSITIVE_PUBLIC_SOURCE, load_ifd0_pixels=False)

    assert validate_supported(fff) is True
    decoded_digest = hashlib.sha256()
    rows = 0
    for block in iter_x5_rgb14(fff, rows_per_block=64):
        decoded_digest.update(block.astype("<u2", copy=False).tobytes())
        rows += len(block)

    assert rows == 5269
    assert decoded_digest.hexdigest() == _POSITIVE_PUBLIC_X5_SHA256


def test_public_positive_source_oriented_stream_is_block_invariant():
    if not _POSITIVE_PUBLIC_SOURCE.is_file():
        pytest.skip("public FlexColor 3.9.3 positive fixture is not installed")
    fff = read_scanner_fff(_POSITIVE_PUBLIC_SOURCE, load_ifd0_pixels=False)

    for rows_per_block in (17, 64, 257):
        decoded_digest = hashlib.sha256()
        rows = 0
        for block in render_blocks(fff, rows_per_block=rows_per_block):
            decoded_digest.update(block.tobytes())
            rows += len(block)
        assert rows == 5269
        assert decoded_digest.hexdigest() == (
            _POSITIVE_PUBLIC_SOURCE_ORIENTED_RGB8_SHA256
        )


@pytest.mark.parametrize(("linear_master", "expected_sha256"), [
    (False, _POSITIVE_PUBLIC_NATIVE_PIXEL_SHA256),
    (True, _POSITIVE_LINEAR_MASTER_NATIVE_PIXEL_SHA256),
])
def test_public_positive_generated_tables_match_saved_native_pixel_hash(
    linear_master, expected_sha256, tmp_path,
):
    if not _POSITIVE_PUBLIC_SOURCE.is_file():
        pytest.skip("public FlexColor 3.9.3 positive fixture is not installed")
    import tifffile

    assert hashlib.sha256(_POSITIVE_PUBLIC_SOURCE.read_bytes()).hexdigest() == (
        _POSITIVE_PUBLIC_SOURCE_SHA256
    )
    fff = read_scanner_fff(_POSITIVE_PUBLIC_SOURCE, load_ifd0_pixels=False)
    if linear_master:
        fff.current_ix = 9
        fff.settings = fff.all_settings[9]
    output = tmp_path / "positive-generated.tif"
    assert write_rgb8(fff, output, rows_per_block=257) == (5269, 4233)
    pixels = tifffile.memmap(output)
    assert pixels.shape == (4233, 5269, 3)
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == expected_sha256


def test_public_positive_rotated_tiff_matches_native_zero_tolerance(tmp_path):
    if not _POSITIVE_PUBLIC_SOURCE.is_file() or not _POSITIVE_PUBLIC_NATIVE.is_file():
        pytest.skip("public positive source/native evidence is not installed")
    import tifffile

    assert hashlib.sha256(_POSITIVE_PUBLIC_NATIVE.read_bytes()).hexdigest() == (
        _POSITIVE_PUBLIC_NATIVE_SHA256
    )
    fff = read_scanner_fff(_POSITIVE_PUBLIC_SOURCE, load_ifd0_pixels=False)
    output = tmp_path / "positive-exact.tif"

    assert write_rgb8(fff, output, rows_per_block=257) == (5269, 4233)
    actual = tifffile.memmap(output)
    native = tifffile.memmap(_POSITIVE_PUBLIC_NATIVE)
    assert actual.shape == native.shape == (4233, 5269, 3)
    assert actual.dtype == native.dtype == np.uint8
    actual_digest = hashlib.sha256()
    different = 0
    for start in range(0, 4233, 64):
        block = np.asarray(actual[start:start + 64])
        actual_digest.update(np.ascontiguousarray(block).tobytes())
        different += int(np.count_nonzero(block != native[start:start + 64]))
    assert actual_digest.hexdigest() == _POSITIVE_PUBLIC_NATIVE_PIXEL_SHA256
    assert different == 0
    with tifffile.TiffFile(output) as container:
        assert 274 not in container.pages[0].tags


def test_public_positive_linear_master_history_cell_is_strictly_admitted():
    if not _POSITIVE_LINEAR_MASTER_PUBLIC_SOURCE.is_file():
        pytest.skip("public positive linear-master fixture is not installed")
    source_digest = hashlib.sha256()
    with _POSITIVE_LINEAR_MASTER_PUBLIC_SOURCE.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            source_digest.update(chunk)
    assert source_digest.hexdigest() == (
        _POSITIVE_LINEAR_MASTER_PUBLIC_SOURCE_SHA256
    )
    fff = read_scanner_fff(
        _POSITIVE_LINEAR_MASTER_PUBLIC_SOURCE, load_ifd0_pixels=False,
    )

    assert fff.current_ix == 9
    assert len(fff.all_settings) == 13
    assert fff.settings["Name"] == "1462_43 #4"
    assert scanner_direct.correction_fingerprint(
        fff.settings["ImageCorrection"]
    ) == "af3d3f131c50d4e5bfcde1f1f00751ef5ad84d4eb814b9fe3f5a6fd0c6215bc6"
    assert scanner_direct.correction_fingerprint(
        fff.settings["ImageDescription"]
    ) == "71647172750737c544f822cdf8305d06aa72458e0469a4391798d8f474693ff0"
    assert {
        key
        for key in fff.settings["ImageCorrection"]
        if fff.settings["ImageCorrection"].get(key)
        != fff.all_settings[12]["ImageCorrection"].get(key)
    } == {"Gradations"}
    assert fff.settings["ImageCorrection"]["Gradations"][0]["Points"] == [
        {"DY": 1, "X": 0, "Y": 0},
        {"DY": 1, "X": 255, "Y": 255},
    ]
    assert scanner_direct._validated_direct_cell(fff) == (
        scanner_direct._LEGACY_POSITIVE_LINEAR_MASTER_CELL
    )
    assert validate_supported(fff) is True

    for current_ix in range(len(fff.all_settings)):
        if current_ix == 9:
            continue
        fff.current_ix = current_ix
        with pytest.raises(UnsupportedFFF, match="C519 history index"):
            validate_supported(fff)


def test_public_positive_linear_master_matches_native_zero_tolerance(tmp_path):
    if (
        not _POSITIVE_LINEAR_MASTER_PUBLIC_SOURCE.is_file()
        or not _POSITIVE_LINEAR_MASTER_PUBLIC_NATIVE.is_file()
    ):
        pytest.skip("public positive linear-master native evidence is not installed")
    import tifffile

    assert hashlib.sha256(
        _POSITIVE_LINEAR_MASTER_PUBLIC_NATIVE.read_bytes()
    ).hexdigest() == _POSITIVE_LINEAR_MASTER_PUBLIC_NATIVE_SHA256
    fff = read_scanner_fff(
        _POSITIVE_LINEAR_MASTER_PUBLIC_SOURCE, load_ifd0_pixels=False,
    )
    output = tmp_path / "positive-linear-master-exact.tif"

    assert write_rgb8(fff, output, rows_per_block=257) == (5269, 4233)
    actual = tifffile.memmap(output)
    native = tifffile.memmap(_POSITIVE_LINEAR_MASTER_PUBLIC_NATIVE)
    assert actual.shape == native.shape == (4233, 5269, 3)
    assert actual.dtype == native.dtype == np.uint8
    actual_digest = hashlib.sha256()
    source_oriented_digest = hashlib.sha256()
    different = 0
    for start in range(0, 4233, 64):
        block = np.asarray(actual[start:start + 64])
        actual_digest.update(np.ascontiguousarray(block).tobytes())
        different += int(np.count_nonzero(block != native[start:start + 64]))
    for block in render_blocks(fff, rows_per_block=257):
        source_oriented_digest.update(block.tobytes())
    assert actual_digest.hexdigest() == (
        _POSITIVE_LINEAR_MASTER_NATIVE_PIXEL_SHA256
    )
    assert source_oriented_digest.hexdigest() == (
        _POSITIVE_LINEAR_MASTER_SOURCE_ORIENTED_RGB8_SHA256
    )
    assert (different, actual.size) == (0, 66_911_031)
    with tifffile.TiffFile(output) as container:
        assert 274 not in container.pages[0].tags


@pytest.mark.parametrize(("scope", "field", "value", "message"), (
    ("description", "Rotation", 0, "ImageDescription/rotation cell"),
    ("description", "Mirror", True, "ImageDescription/rotation cell"),
    ("acquisition", "ppi", 1098, "geometry/holder/C519 cell"),
    ("acquisition", "frame_holder", 101, "geometry/holder/C519 cell"),
    ("correction", "Saturation", 7, "geometry/holder/C519 cell"),
))
def test_public_positive_rejects_unproven_metadata(
    scope, field, value, message,
):
    if not _POSITIVE_PUBLIC_SOURCE.is_file():
        pytest.skip("public FlexColor 3.9.3 positive fixture is not installed")
    fff = read_scanner_fff(_POSITIVE_PUBLIC_SOURCE, load_ifd0_pixels=False)
    if scope == "description":
        fff.settings["ImageDescription"][field] = value
    elif scope == "correction":
        fff.settings["ImageCorrection"][field] = value
    else:
        fff.acquisition[field] = value

    with pytest.raises(UnsupportedFFF, match=message):
        validate_supported(fff)


def test_positive_low_bit_policy_accepts_only_zero_and_binary_10():
    stored = np.array([[[0, 2, 4], [6, 8, 10]]], dtype=np.uint16)
    expected = np.array([[[0, 0, 1], [1, 2, 2]]], dtype=np.uint16)
    np.testing.assert_array_equal(
        scanner_direct._source_rgb14_block(
            stored, 0, 1, allowed_low_bits=2,
        ),
        expected,
    )

    for residue in (1, 3):
        invalid = stored.copy()
        invalid[0, 0, 0] = residue
        with pytest.raises(UnsupportedFFF, match="1 components have unsupported low bits"):
            scanner_direct._source_rgb14_block(
                invalid, 0, 1, allowed_low_bits=2,
            )


def test_rotated_direct_write_preserves_destination_on_stream_failure(
    tmp_path, monkeypatch,
):
    fff = SimpleNamespace(width=3, height=2)
    destination = tmp_path / "existing.tif"
    destination.write_bytes(b"preserved")

    def fail_after_one_block(_fff, _rows_per_block):
        yield np.zeros((1, 3, 3), dtype=np.uint8)
        raise RuntimeError("injected render failure")

    monkeypatch.setattr(
        scanner_direct,
        "_validated_direct_cell",
        lambda _fff: scanner_direct._LEGACY_POSITIVE_CELL,
    )
    monkeypatch.setattr(scanner_direct, "render_blocks", fail_after_one_block)

    with pytest.raises(RuntimeError, match="injected render failure"):
        write_rgb8(fff, destination, rows_per_block=1)
    assert destination.read_bytes() == b"preserved"
    assert list(tmp_path.glob(f".{destination.name}.*.tmp.tif")) == []


def test_public_bw_x5_boundary_matches_captured_source_rgb14():
    if not _BW_PUBLIC_SOURCE.is_file():
        pytest.skip("public FlexColor 3.5.1 B&W fixture is not installed")
    source_digest = hashlib.sha256()
    with _BW_PUBLIC_SOURCE.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            source_digest.update(chunk)
    assert source_digest.hexdigest() == _BW_PUBLIC_SOURCE_SHA256
    fff = read_scanner_fff(_BW_PUBLIC_SOURCE, load_ifd0_pixels=False)

    assert validate_supported(fff) is False
    decoded_digest = hashlib.sha256()
    rows = 0
    for block in iter_x5_rgb14(fff, rows_per_block=64):
        decoded_digest.update(block.astype("<u2", copy=False).tobytes())
        rows += len(block)

    assert rows == 5035
    assert decoded_digest.hexdigest() == _BW_PUBLIC_X5_SHA256


def test_public_bw_rgb8_stream_is_block_invariant():
    if not _BW_PUBLIC_SOURCE.is_file():
        pytest.skip("public FlexColor 3.5.1 B&W fixture is not installed")
    fff = read_scanner_fff(_BW_PUBLIC_SOURCE, load_ifd0_pixels=False)

    for rows_per_block in (17, 64, 257):
        decoded_digest = hashlib.sha256()
        rows = 0
        for block in render_blocks(fff, rows_per_block=rows_per_block):
            decoded_digest.update(block.tobytes())
            rows += len(block)
        assert rows == 5035
        assert decoded_digest.hexdigest() == _BW_PUBLIC_RGB8_SHA256


def test_public_bw_tiff_matches_native_decoded_rgb8_zero_tolerance(tmp_path):
    if not _BW_PUBLIC_SOURCE.is_file() or not _BW_PUBLIC_NATIVE.is_file():
        pytest.skip("public B&W source/native evidence is not installed")
    import tifffile

    assert hashlib.sha256(_BW_PUBLIC_NATIVE.read_bytes()).hexdigest() == (
        _BW_PUBLIC_NATIVE_SHA256
    )
    fff = read_scanner_fff(_BW_PUBLIC_SOURCE, load_ifd0_pixels=False)
    output = tmp_path / "bw-exact.tif"

    assert write_rgb8(fff, output, rows_per_block=257) == (3356, 5035)
    actual = tifffile.memmap(output)
    native = tifffile.memmap(_BW_PUBLIC_NATIVE)
    assert actual.shape == (5035, 3356, 3)
    assert native.shape == (5035, 3356)
    actual_digest = hashlib.sha256()
    different = 0
    for start in range(0, 5035, 64):
        block = np.asarray(actual[start:start + 64])
        reference = np.repeat(
            (np.asarray(native[start:start + 64], dtype=np.uint16) >> 8)[..., None],
            3,
            axis=2,
        ).astype(np.uint8)
        actual_digest.update(np.ascontiguousarray(block).tobytes())
        different += int(np.count_nonzero(block != reference))
    assert actual_digest.hexdigest() == _BW_PUBLIC_RGB8_SHA256
    assert different == 0


def test_public_bw_usm_pipeline_has_durable_native_hashes():
    if not _BW_USM_PUBLIC_SOURCE.is_file():
        pytest.skip("public B&W history-index-18 fixture is not installed")
    source_digest = hashlib.sha256()
    with _BW_USM_PUBLIC_SOURCE.open("rb") as source_file:
        for chunk in iter(lambda: source_file.read(1024 * 1024), b""):
            source_digest.update(chunk)
    assert source_digest.hexdigest() == _BW_USM_PUBLIC_SOURCE_SHA256

    fff = read_scanner_fff(_BW_USM_PUBLIC_SOURCE, load_ifd0_pixels=False)
    assert fff.current_ix == 18
    assert validate_supported(fff) is True
    source = fff.mapped_ifd0_u16()
    tables = bw_direct_rgb_luts()
    pre_usm = hashlib.sha256()
    post_usm = hashlib.sha256()
    gray14_digest = hashlib.sha256()
    native_words = hashlib.sha256()
    gray8_digest = hashlib.sha256()
    rgb8_digest = hashlib.sha256()
    low_bits = np.zeros(4, dtype=np.int64)
    gray_codes = np.zeros(16384, dtype=bool)
    rows = 0
    try:
        for output_start in range(0, 5035, 64):
            output_stop = min(5035, output_start + 64)
            halo_start = max(0, output_start - 1)
            halo_stop = min(5035, output_stop + 1)
            stored = np.asarray(source[halo_start:halo_stop])
            checked = stored[
                output_start - halo_start:output_stop - halo_start
            ]
            low_bits += np.bincount((checked & 3).ravel(), minlength=4)
            rgb14 = scanner_direct._source_rgb14_block(
                source,
                halo_start,
                halo_stop,
                checked_start=output_start,
                checked_stop=output_stop,
                allowed_low_bits=2,
            )
            mapped = scanner_direct.map_rgb14_luts(rgb14, tables)
            mapped = scanner_direct.apply_c519_post_lut_color_controls(
                mapped, saturation=0, lightness=13,
            )
            center = mapped[
                output_start - halo_start:output_stop - halo_start
            ]
            pre_usm.update(center.astype("<u2", copy=False).tobytes())
            sharpened = _apply_usm_rgb14_rows(
                mapped,
                halo_start=halo_start,
                output_start=output_start,
                output_rows=output_stop - output_start,
                image_height=5035,
                amount=-60,
                noise_limit=0,
            )
            post_usm.update(sharpened.astype("<u2", copy=False).tobytes())
            gray14 = _rgb14_to_gray14(sharpened)
            gray14_digest.update(gray14.astype("<u2", copy=False).tobytes())
            gray_codes[gray14] = True
            native_words.update(
                (gray14 << 2).astype("<u2", copy=False).tobytes()
            )
            gray8 = (gray14 >> 6).astype(np.uint8)
            gray8_digest.update(gray8.tobytes())
            rgb8_digest.update(
                np.repeat(gray8[..., None], 3, axis=2).tobytes()
            )
            rows += len(gray14)
    finally:
        del source

    assert rows == 5035
    assert low_bits.tolist() == [50_533_386, 0, 158_994, 0]
    assert pre_usm.hexdigest() == _BW_USM_PRE_RGB14_SHA256
    assert post_usm.hexdigest() == _BW_USM_POST_RGB14_SHA256
    assert gray14_digest.hexdigest() == _BW_USM_GRAY14_SHA256
    assert native_words.hexdigest() == _BW_USM_NATIVE_WORDS_SHA256
    assert gray8_digest.hexdigest() == _BW_USM_GRAY8_SHA256
    assert rgb8_digest.hexdigest() == _BW_USM_RGB8_SHA256
    np.testing.assert_array_equal(np.flatnonzero(~gray_codes), np.arange(16))


def test_public_bw_usm_rgb8_stream_is_block_invariant():
    if not _BW_USM_PUBLIC_SOURCE.is_file():
        pytest.skip("public B&W history-index-18 fixture is not installed")
    fff = read_scanner_fff(_BW_USM_PUBLIC_SOURCE, load_ifd0_pixels=False)

    for rows_per_block in (17, 64, 257):
        decoded_digest = hashlib.sha256()
        rows = 0
        for block in render_blocks(fff, rows_per_block=rows_per_block):
            decoded_digest.update(block.tobytes())
            rows += len(block)
        assert rows == 5035
        assert decoded_digest.hexdigest() == _BW_USM_RGB8_SHA256


def test_public_bw_usm_tiff_matches_native_zero_tolerance(tmp_path):
    if (
        not _BW_USM_PUBLIC_SOURCE.is_file()
        or not _BW_USM_PUBLIC_NATIVE.is_file()
    ):
        pytest.skip("public B&W history-index-18 native evidence is not installed")
    import tifffile

    assert hashlib.sha256(_BW_USM_PUBLIC_NATIVE.read_bytes()).hexdigest() == (
        _BW_USM_PUBLIC_NATIVE_SHA256
    )
    fff = read_scanner_fff(_BW_USM_PUBLIC_SOURCE, load_ifd0_pixels=False)
    output = tmp_path / "bw-usm-exact.tif"
    assert write_rgb8(fff, output, rows_per_block=257) == (3356, 5035)

    actual = tifffile.memmap(output)
    native = tifffile.memmap(_BW_USM_PUBLIC_NATIVE)
    assert actual.shape == (5035, 3356, 3)
    assert native.shape == (5035, 3356)
    actual_digest = hashlib.sha256()
    native_words = hashlib.sha256()
    native_gray14 = hashlib.sha256()
    native_gray8 = hashlib.sha256()
    native_low_bits = np.zeros(4, dtype=np.int64)
    different = 0
    maximum = 0
    for start in range(0, 5035, 64):
        block = np.asarray(actual[start:start + 64])
        words = np.asarray(native[start:start + 64], dtype=np.uint16)
        gray8 = (words >> 8).astype(np.uint8)
        reference = np.repeat(gray8[..., None], 3, axis=2)
        delta = np.abs(block.astype(np.int16) - reference.astype(np.int16))
        actual_digest.update(np.ascontiguousarray(block).tobytes())
        native_words.update(words.astype("<u2", copy=False).tobytes())
        native_gray14.update((words >> 2).astype("<u2", copy=False).tobytes())
        native_gray8.update(gray8.tobytes())
        native_low_bits += np.bincount((words & 3).ravel(), minlength=4)
        different += int(np.count_nonzero(delta))
        maximum = max(maximum, int(delta.max()))

    assert actual_digest.hexdigest() == _BW_USM_RGB8_SHA256
    assert native_words.hexdigest() == _BW_USM_NATIVE_WORDS_SHA256
    assert native_gray14.hexdigest() == _BW_USM_GRAY14_SHA256
    assert native_gray8.hexdigest() == _BW_USM_GRAY8_SHA256
    assert native_low_bits.tolist() == [16_897_460, 0, 0, 0]
    assert (different, actual.size, maximum) == (0, 50_692_380, 0)


@pytest.mark.parametrize(("source", "source_sha256", "rgb8_sha256"), (
    (_BW_SHADOW0_PUBLIC_SOURCE, _BW_SHADOW0_PUBLIC_SOURCE_SHA256, _BW_SHADOW0_RGB8_SHA256),
    (_BW_SHADOW0_GRAY127_PUBLIC_SOURCE, _BW_SHADOW0_GRAY127_PUBLIC_SOURCE_SHA256,
     _BW_SHADOW0_GRAY127_RGB8_SHA256),
    (_BW_SHADOW0_GRAY2_127_PUBLIC_SOURCE, _BW_SHADOW0_GRAY2_127_PUBLIC_SOURCE_SHA256,
     _BW_SHADOW0_GRAY2_127_RGB8_SHA256),
    (_BW_SHADOW0_HIGHLIGHT15104_PUBLIC_SOURCE, _BW_SHADOW0_HIGHLIGHT15104_PUBLIC_SOURCE_SHA256,
     _BW_SHADOW0_HIGHLIGHT15104_RGB8_SHA256),
    (_BW_MIXED_ANCHORS_PUBLIC_SOURCE, _BW_MIXED_ANCHORS_PUBLIC_SOURCE_SHA256,
     _BW_MIXED_ANCHORS_RGB8_SHA256),
), ids=("shadow0", "gray-r127", "gray-g127", "highlight-r15104", "mixed-anchors"))
def test_public_bw_controlled_variant_matches_saved_native_rgb8_hash(
    source, source_sha256, rgb8_sha256,
):
    if not source.is_file():
        pytest.skip("public B&W controlled source fixture is not installed")
    digest = hashlib.sha256()
    with source.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    assert digest.hexdigest() == source_sha256
    fff = read_scanner_fff(source, load_ifd0_pixels=False)
    pixels = hashlib.sha256()
    rows = 0
    for block in render_blocks(fff, rows_per_block=257):
        assert block.dtype == np.uint8 and block.shape[1:] == (3356, 3)
        pixels.update(block.tobytes())
        rows += len(block)
    assert rows == 5035
    assert pixels.hexdigest() == rgb8_sha256


def test_public_bw_shadow0_full_output_matches_native_zero_tolerance():
    if (
        not _BW_SHADOW0_PUBLIC_SOURCE.is_file()
        or not _BW_SHADOW0_PUBLIC_NATIVE.is_file()
    ):
        pytest.skip("public B&W Shadow-0 native evidence is not installed")
    import tifffile

    assert hashlib.sha256(_BW_SHADOW0_PUBLIC_SOURCE.read_bytes()).hexdigest() == (
        _BW_SHADOW0_PUBLIC_SOURCE_SHA256
    )
    assert hashlib.sha256(_BW_SHADOW0_PUBLIC_NATIVE.read_bytes()).hexdigest() == (
        _BW_SHADOW0_PUBLIC_NATIVE_SHA256
    )
    fff = read_scanner_fff(_BW_SHADOW0_PUBLIC_SOURCE, load_ifd0_pixels=False)
    assert fff.current_ix == 17
    assert fff.settings["ImageCorrection"]["Shadow"] == [0, 0, 0, 0]
    assert scanner_direct.correction_fingerprint(
        fff.settings["ImageCorrection"]
    ) == "713bad6fca54c43d27fd472bb6e3f77215a7ad10864b484d7ef4117cb500c714"
    assert scanner_direct._validated_direct_cell(fff) == (
        scanner_direct._LEGACY_BW_SHADOW0_USM_CELL
    )

    native = tifffile.memmap(_BW_SHADOW0_PUBLIC_NATIVE)
    assert native.shape == (5035, 3356)
    actual_rgb8 = hashlib.sha256()
    native_words = hashlib.sha256()
    native_gray14 = hashlib.sha256()
    native_gray8 = hashlib.sha256()
    native_low_bits = np.zeros(4, dtype=np.int64)
    different = 0
    maximum = 0
    rows = 0
    for block in render_blocks(fff, rows_per_block=257):
        stop = rows + len(block)
        words = np.asarray(native[rows:stop], dtype=np.uint16)
        gray8 = (words >> 8).astype(np.uint8)
        reference = np.repeat(gray8[..., None], 3, axis=2)
        delta = np.abs(block.astype(np.int16) - reference.astype(np.int16))
        actual_rgb8.update(block.tobytes())
        native_words.update(words.astype("<u2", copy=False).tobytes())
        native_gray14.update((words >> 2).astype("<u2", copy=False).tobytes())
        native_gray8.update(gray8.tobytes())
        native_low_bits += np.bincount((words & 3).ravel(), minlength=4)
        different += int(np.count_nonzero(delta))
        maximum = max(maximum, int(delta.max(initial=0)))
        rows = stop

    assert rows == 5035
    assert actual_rgb8.hexdigest() == _BW_SHADOW0_RGB8_SHA256
    assert native_words.hexdigest() == _BW_SHADOW0_NATIVE_WORDS_SHA256
    assert native_gray14.hexdigest() == _BW_SHADOW0_GRAY14_SHA256
    assert native_gray8.hexdigest() == _BW_SHADOW0_GRAY8_SHA256
    assert native_low_bits.tolist() == [16_897_460, 0, 0, 0]
    assert (different, rows * 3356 * 3, maximum) == (0, 50_692_380, 0)


def test_public_bw_shadow0_gray127_full_output_matches_native_zero_tolerance(
    monkeypatch,
):
    if not all(path.is_file() for path in (
        _BW_SHADOW0_GRAY127_PUBLIC_SOURCE,
        _BW_SHADOW0_GRAY127_PUBLIC_NATIVE,
        _BW_SHADOW0_GRAY127_HOOKED_NATIVE,
    )):
        pytest.skip("public B&W Shadow-0 Gray-127 native evidence is not installed")
    import tifffile

    assert hashlib.sha256(
        _BW_SHADOW0_GRAY127_PUBLIC_SOURCE.read_bytes()
    ).hexdigest() == _BW_SHADOW0_GRAY127_PUBLIC_SOURCE_SHA256
    assert {
        hashlib.sha256(path.read_bytes()).hexdigest()
        for path in (
            _BW_SHADOW0_GRAY127_PUBLIC_NATIVE,
            _BW_SHADOW0_GRAY127_HOOKED_NATIVE,
        )
    } == {_BW_SHADOW0_GRAY127_PUBLIC_NATIVE_SHA256}

    fff = read_scanner_fff(
        _BW_SHADOW0_GRAY127_PUBLIC_SOURCE, load_ifd0_pixels=False,
    )
    assert fff.current_ix == 17
    assert fff.settings["ImageCorrection"]["Gray"] == [128, 127, 128, 128]
    assert scanner_direct.correction_fingerprint(
        fff.settings["ImageCorrection"]
    ) == "2d844ffc62117f74f94feeb8611d62fb359f2cbf7101cd1d0be7e64f75ed9acd"
    assert scanner_direct.correction_fingerprint(
        fff.settings["ImageDescription"]
    ) == "84f05e16cf092b5b7bd0679d4454b4703266798401a578019d9b4a3a772beb11"
    assert scanner_direct._validated_direct_cell(fff) == (
        scanner_direct._LEGACY_BW_SHADOW0_GRAY127_USM_CELL
    )

    native = tifffile.memmap(_BW_SHADOW0_GRAY127_PUBLIC_NATIVE)
    assert native.shape == (5035, 3356)
    native_words = hashlib.sha256()
    native_gray14 = hashlib.sha256()
    native_gray8 = hashlib.sha256()
    actual_gray14 = hashlib.sha256()
    actual_rgb8 = hashlib.sha256()
    native_low_bits = np.zeros(4, dtype=np.int64)
    checked_rows = 0
    different = 0
    maximum = 0
    original_to_gray = scanner_direct._rgb14_to_gray14

    def checked_to_gray(rgb14):
        nonlocal checked_rows, different, maximum
        actual = original_to_gray(rgb14)
        stop = checked_rows + len(actual)
        words = np.asarray(native[checked_rows:stop], dtype=np.uint16)
        reference = words >> 2
        delta = np.abs(actual.astype(np.int32) - reference.astype(np.int32))
        actual_gray14.update(actual.astype("<u2", copy=False).tobytes())
        native_words.update(words.astype("<u2", copy=False).tobytes())
        native_gray14.update(reference.astype("<u2", copy=False).tobytes())
        native_gray8.update((words >> 8).astype(np.uint8).tobytes())
        native_low_bits[:] += np.bincount((words & 3).ravel(), minlength=4)
        different += int(np.count_nonzero(delta))
        maximum = max(maximum, int(delta.max(initial=0)))
        checked_rows = stop
        return actual

    monkeypatch.setattr(scanner_direct, "_rgb14_to_gray14", checked_to_gray)
    output_rows = 0
    for block in render_blocks(fff, rows_per_block=257):
        actual_rgb8.update(block.tobytes())
        output_rows += len(block)

    assert checked_rows == output_rows == 5035
    assert actual_gray14.hexdigest() == _BW_SHADOW0_GRAY127_GRAY14_SHA256
    assert native_words.hexdigest() == _BW_SHADOW0_GRAY127_NATIVE_WORDS_SHA256
    assert native_gray14.hexdigest() == _BW_SHADOW0_GRAY127_GRAY14_SHA256
    assert native_gray8.hexdigest() == _BW_SHADOW0_GRAY127_GRAY8_SHA256
    assert actual_rgb8.hexdigest() == _BW_SHADOW0_GRAY127_RGB8_SHA256
    assert native_low_bits.tolist() == [16_897_460, 0, 0, 0]
    assert (different, checked_rows * 3356, maximum) == (0, 16_897_460, 0)


def test_public_bw_shadow0_gray2_127_matches_native_before_quantization(
    monkeypatch,
):
    evidence = (
        _BW_SHADOW0_GRAY2_127_PUBLIC_SOURCE,
        _BW_SHADOW0_GRAY2_127_PUBLIC_NATIVE,
        _BW_SHADOW0_GRAY2_127_HOOKED_NATIVE,
    )
    if not all(path.is_file() for path in evidence):
        pytest.skip("public B&W Gray[2]-127 native evidence is not installed")
    import tifffile

    assert hashlib.sha256(
        _BW_SHADOW0_GRAY2_127_PUBLIC_SOURCE.read_bytes()
    ).hexdigest() == _BW_SHADOW0_GRAY2_127_PUBLIC_SOURCE_SHA256
    assert {
        hashlib.sha256(path.read_bytes()).hexdigest()
        for path in (
            _BW_SHADOW0_GRAY2_127_PUBLIC_NATIVE,
            _BW_SHADOW0_GRAY2_127_HOOKED_NATIVE,
        )
    } == {_BW_SHADOW0_GRAY2_127_PUBLIC_NATIVE_SHA256}

    fff = read_scanner_fff(
        _BW_SHADOW0_GRAY2_127_PUBLIC_SOURCE, load_ifd0_pixels=False,
    )
    assert fff.current_ix == 17
    assert fff.settings["ImageCorrection"]["Gray"] == [128, 128, 127, 128]
    assert scanner_direct.correction_fingerprint(
        fff.settings["ImageCorrection"]
    ) == "5d61cf21b07d59e831aba4d0e6b1707036fa4af7c716047ee714852f266d62bb"
    assert scanner_direct.correction_fingerprint(
        fff.settings["ImageDescription"]
    ) == "84f05e16cf092b5b7bd0679d4454b4703266798401a578019d9b4a3a772beb11"
    assert scanner_direct._validated_direct_cell(fff) == (
        scanner_direct._LEGACY_BW_SHADOW0_GRAY2_127_USM_CELL
    )

    native = tifffile.memmap(_BW_SHADOW0_GRAY2_127_PUBLIC_NATIVE)
    assert native.shape == (5035, 3356)
    native_words = hashlib.sha256()
    native_gray14 = hashlib.sha256()
    native_gray8 = hashlib.sha256()
    actual_gray14 = hashlib.sha256()
    actual_rgb8 = hashlib.sha256()
    native_low_bits = np.zeros(4, dtype=np.int64)
    checked_rows = 0
    different = 0
    maximum = 0
    original_to_gray = scanner_direct._rgb14_to_gray14

    def checked_to_gray(rgb14):
        nonlocal checked_rows, different, maximum
        actual = original_to_gray(rgb14)
        stop = checked_rows + len(actual)
        words = np.asarray(native[checked_rows:stop], dtype=np.uint16)
        reference = words >> 2
        delta = np.abs(actual.astype(np.int32) - reference.astype(np.int32))
        actual_gray14.update(actual.astype("<u2", copy=False).tobytes())
        native_words.update(words.astype("<u2", copy=False).tobytes())
        native_gray14.update(reference.astype("<u2", copy=False).tobytes())
        native_gray8.update((words >> 8).astype(np.uint8).tobytes())
        native_low_bits[:] += np.bincount((words & 3).ravel(), minlength=4)
        different += int(np.count_nonzero(delta))
        maximum = max(maximum, int(delta.max(initial=0)))
        checked_rows = stop
        return actual

    monkeypatch.setattr(scanner_direct, "_rgb14_to_gray14", checked_to_gray)
    output_rows = 0
    for block in render_blocks(fff, rows_per_block=257):
        actual_rgb8.update(block.tobytes())
        output_rows += len(block)

    assert checked_rows == output_rows == 5035
    assert actual_gray14.hexdigest() == _BW_SHADOW0_GRAY2_127_GRAY14_SHA256
    assert native_words.hexdigest() == _BW_SHADOW0_GRAY2_127_NATIVE_WORDS_SHA256
    assert native_gray14.hexdigest() == _BW_SHADOW0_GRAY2_127_GRAY14_SHA256
    assert native_gray8.hexdigest() == _BW_SHADOW0_GRAY2_127_GRAY8_SHA256
    assert actual_rgb8.hexdigest() == _BW_SHADOW0_GRAY2_127_RGB8_SHA256
    assert native_low_bits.tolist() == [16_897_460, 0, 0, 0]
    assert (different, checked_rows * 3356, maximum) == (0, 16_897_460, 0)


def test_public_bw_shadow0_highlight15104_matches_native_before_quantization(
    monkeypatch,
):
    evidence = (
        _BW_SHADOW0_HIGHLIGHT15104_PUBLIC_SOURCE,
        _BW_SHADOW0_HIGHLIGHT15104_PUBLIC_NATIVE,
        _BW_SHADOW0_HIGHLIGHT15104_HOOKED_NATIVE,
    )
    if not all(path.is_file() for path in evidence):
        pytest.skip("public B&W Highlight-15104 native evidence is not installed")
    import tifffile

    assert hashlib.sha256(
        _BW_SHADOW0_HIGHLIGHT15104_PUBLIC_SOURCE.read_bytes()
    ).hexdigest() == _BW_SHADOW0_HIGHLIGHT15104_PUBLIC_SOURCE_SHA256
    assert {
        hashlib.sha256(path.read_bytes()).hexdigest()
        for path in (
            _BW_SHADOW0_HIGHLIGHT15104_PUBLIC_NATIVE,
            _BW_SHADOW0_HIGHLIGHT15104_HOOKED_NATIVE,
        )
    } == {_BW_SHADOW0_HIGHLIGHT15104_PUBLIC_NATIVE_SHA256}

    fff = read_scanner_fff(
        _BW_SHADOW0_HIGHLIGHT15104_PUBLIC_SOURCE, load_ifd0_pixels=False,
    )
    assert fff.current_ix == 17
    assert fff.settings["ImageCorrection"]["Highlight"] == [
        15040, 15104, 15040, 15040,
    ]
    assert scanner_direct.correction_fingerprint(
        fff.settings["ImageCorrection"]
    ) == "a97eda402bc75cd71b21d8dd5cc1c541fe4960032b934325b8e3177f19583af5"
    assert scanner_direct.correction_fingerprint(
        fff.settings["ImageDescription"]
    ) == "84f05e16cf092b5b7bd0679d4454b4703266798401a578019d9b4a3a772beb11"
    assert scanner_direct._validated_direct_cell(fff) == (
        scanner_direct._LEGACY_BW_SHADOW0_HIGHLIGHT15104_USM_CELL
    )

    native = tifffile.memmap(_BW_SHADOW0_HIGHLIGHT15104_PUBLIC_NATIVE)
    assert native.shape == (5035, 3356)
    native_words = hashlib.sha256()
    native_gray14 = hashlib.sha256()
    native_gray8 = hashlib.sha256()
    actual_gray14 = hashlib.sha256()
    actual_rgb8 = hashlib.sha256()
    native_low_bits = np.zeros(4, dtype=np.int64)
    checked_rows = 0
    different = 0
    maximum = 0
    original_to_gray = scanner_direct._rgb14_to_gray14

    def checked_to_gray(rgb14):
        nonlocal checked_rows, different, maximum
        actual = original_to_gray(rgb14)
        stop = checked_rows + len(actual)
        words = np.asarray(native[checked_rows:stop], dtype=np.uint16)
        reference = words >> 2
        delta = np.abs(actual.astype(np.int32) - reference.astype(np.int32))
        actual_gray14.update(actual.astype("<u2", copy=False).tobytes())
        native_words.update(words.astype("<u2", copy=False).tobytes())
        native_gray14.update(reference.astype("<u2", copy=False).tobytes())
        native_gray8.update((words >> 8).astype(np.uint8).tobytes())
        native_low_bits[:] += np.bincount((words & 3).ravel(), minlength=4)
        different += int(np.count_nonzero(delta))
        maximum = max(maximum, int(delta.max(initial=0)))
        checked_rows = stop
        return actual

    monkeypatch.setattr(scanner_direct, "_rgb14_to_gray14", checked_to_gray)
    output_rows = 0
    for block in render_blocks(fff, rows_per_block=257):
        actual_rgb8.update(block.tobytes())
        output_rows += len(block)

    assert checked_rows == output_rows == 5035
    assert actual_gray14.hexdigest() == _BW_SHADOW0_HIGHLIGHT15104_GRAY14_SHA256
    assert native_words.hexdigest() == _BW_SHADOW0_HIGHLIGHT15104_NATIVE_WORDS_SHA256
    assert native_gray14.hexdigest() == _BW_SHADOW0_HIGHLIGHT15104_GRAY14_SHA256
    assert native_gray8.hexdigest() == _BW_SHADOW0_HIGHLIGHT15104_GRAY8_SHA256
    assert actual_rgb8.hexdigest() == _BW_SHADOW0_HIGHLIGHT15104_RGB8_SHA256
    assert native_low_bits.tolist() == [16_897_460, 0, 0, 0]
    assert (different, checked_rows * 3356, maximum) == (0, 16_897_460, 0)


def test_public_bw_mixed_anchors_matches_native_before_quantization(
    monkeypatch,
):
    evidence = (
        _BW_MIXED_ANCHORS_PUBLIC_SOURCE,
        _BW_MIXED_ANCHORS_PUBLIC_NATIVE,
        _BW_MIXED_ANCHORS_HOOKED_NATIVE,
    )
    if not all(path.is_file() for path in evidence):
        pytest.skip("public B&W mixed-anchor native evidence is not installed")
    import tifffile

    assert hashlib.sha256(
        _BW_MIXED_ANCHORS_PUBLIC_SOURCE.read_bytes()
    ).hexdigest() == _BW_MIXED_ANCHORS_PUBLIC_SOURCE_SHA256
    assert {
        hashlib.sha256(path.read_bytes()).hexdigest()
        for path in (
            _BW_MIXED_ANCHORS_PUBLIC_NATIVE,
            _BW_MIXED_ANCHORS_HOOKED_NATIVE,
        )
    } == {_BW_MIXED_ANCHORS_PUBLIC_NATIVE_SHA256}

    fff = read_scanner_fff(
        _BW_MIXED_ANCHORS_PUBLIC_SOURCE, load_ifd0_pixels=False,
    )
    correction = fff.settings["ImageCorrection"]
    assert fff.current_ix == 17
    assert correction["Shadow"] == [0, 0, 0, 9]
    assert correction["Gray"] == [128, 128, 127, 128]
    assert correction["Highlight"] == [15040, 15104, 15040, 15040]
    assert scanner_direct.correction_fingerprint(correction) == (
        "76c2bbc11c49940cb90a88fe5f38b240edcab8e5ba885832f890508b7ecaae3c"
    )
    assert scanner_direct.correction_fingerprint(
        fff.settings["ImageDescription"]
    ) == "84f05e16cf092b5b7bd0679d4454b4703266798401a578019d9b4a3a772beb11"
    assert scanner_direct._source_file_envelope_sha256(fff) == (
        "c02e8e040c07e5b9351ea86d15ad8c8fc54cddb8bfc2450c6f844a1159f53b0b"
    )
    assert scanner_direct._validated_direct_cell(fff) == (
        scanner_direct._LEGACY_BW_MIXED_ANCHORS_USM_CELL
    )

    native = tifffile.memmap(_BW_MIXED_ANCHORS_PUBLIC_NATIVE)
    assert native.shape == (5035, 3356)
    native_words = hashlib.sha256()
    native_gray14 = hashlib.sha256()
    native_gray8 = hashlib.sha256()
    actual_gray14 = hashlib.sha256()
    actual_rgb8 = hashlib.sha256()
    native_low_bits = np.zeros(4, dtype=np.int64)
    checked_rows = 0
    different = 0
    maximum = 0
    original_to_gray = scanner_direct._rgb14_to_gray14

    def checked_to_gray(rgb14):
        nonlocal checked_rows, different, maximum
        actual = original_to_gray(rgb14)
        stop = checked_rows + len(actual)
        words = np.asarray(native[checked_rows:stop], dtype=np.uint16)
        reference = words >> 2
        delta = np.abs(actual.astype(np.int32) - reference.astype(np.int32))
        actual_gray14.update(actual.astype("<u2", copy=False).tobytes())
        native_words.update(words.astype("<u2", copy=False).tobytes())
        native_gray14.update(reference.astype("<u2", copy=False).tobytes())
        native_gray8.update((words >> 8).astype(np.uint8).tobytes())
        native_low_bits[:] += np.bincount((words & 3).ravel(), minlength=4)
        different += int(np.count_nonzero(delta))
        maximum = max(maximum, int(delta.max(initial=0)))
        checked_rows = stop
        return actual

    monkeypatch.setattr(scanner_direct, "_rgb14_to_gray14", checked_to_gray)
    output_rows = 0
    for block in render_blocks(fff, rows_per_block=257):
        actual_rgb8.update(block.tobytes())
        output_rows += len(block)

    assert checked_rows == output_rows == 5035
    assert actual_gray14.hexdigest() == _BW_MIXED_ANCHORS_GRAY14_SHA256
    assert native_words.hexdigest() == _BW_MIXED_ANCHORS_NATIVE_WORDS_SHA256
    assert native_gray14.hexdigest() == _BW_MIXED_ANCHORS_GRAY14_SHA256
    assert native_gray8.hexdigest() == _BW_MIXED_ANCHORS_GRAY8_SHA256
    assert actual_rgb8.hexdigest() == _BW_MIXED_ANCHORS_RGB8_SHA256
    assert native_low_bits.tolist() == [16_897_460, 0, 0, 0]
    assert (different, checked_rows * 3356, maximum) == (0, 16_897_460, 0)


@pytest.mark.parametrize(("source", "correction_source"), (
    (_BW_SHADOW0_HIGHLIGHT15104_PUBLIC_SOURCE, _BW_SHADOW0_PUBLIC_SOURCE),
    (_BW_SHADOW0_PUBLIC_SOURCE, _BW_SHADOW0_HIGHLIGHT15104_PUBLIC_SOURCE),
    (_BW_SHADOW0_HIGHLIGHT15104_PUBLIC_SOURCE, _BW_SHADOW0_GRAY127_PUBLIC_SOURCE),
    (_BW_SHADOW0_GRAY127_PUBLIC_SOURCE, _BW_SHADOW0_HIGHLIGHT15104_PUBLIC_SOURCE),
    (_BW_SHADOW0_GRAY2_127_PUBLIC_SOURCE, _BW_SHADOW0_PUBLIC_SOURCE),
    (_BW_SHADOW0_PUBLIC_SOURCE, _BW_SHADOW0_GRAY2_127_PUBLIC_SOURCE),
    (_BW_SHADOW0_GRAY2_127_PUBLIC_SOURCE, _BW_SHADOW0_GRAY127_PUBLIC_SOURCE),
    (_BW_SHADOW0_GRAY127_PUBLIC_SOURCE, _BW_SHADOW0_GRAY2_127_PUBLIC_SOURCE),
    (
        _BW_SHADOW0_GRAY2_127_PUBLIC_SOURCE,
        _BW_SHADOW0_HIGHLIGHT15104_PUBLIC_SOURCE,
    ),
    (
        _BW_SHADOW0_HIGHLIGHT15104_PUBLIC_SOURCE,
        _BW_SHADOW0_GRAY2_127_PUBLIC_SOURCE,
    ),
    (_BW_MIXED_ANCHORS_PUBLIC_SOURCE, _BW_SHADOW0_PUBLIC_SOURCE),
    (_BW_SHADOW0_PUBLIC_SOURCE, _BW_MIXED_ANCHORS_PUBLIC_SOURCE),
    (_BW_MIXED_ANCHORS_PUBLIC_SOURCE, _BW_SHADOW0_GRAY127_PUBLIC_SOURCE),
    (_BW_SHADOW0_GRAY127_PUBLIC_SOURCE, _BW_MIXED_ANCHORS_PUBLIC_SOURCE),
    (_BW_MIXED_ANCHORS_PUBLIC_SOURCE, _BW_SHADOW0_GRAY2_127_PUBLIC_SOURCE),
    (_BW_SHADOW0_GRAY2_127_PUBLIC_SOURCE, _BW_MIXED_ANCHORS_PUBLIC_SOURCE),
    (
        _BW_MIXED_ANCHORS_PUBLIC_SOURCE,
        _BW_SHADOW0_HIGHLIGHT15104_PUBLIC_SOURCE,
    ),
    (
        _BW_SHADOW0_HIGHLIGHT15104_PUBLIC_SOURCE,
        _BW_MIXED_ANCHORS_PUBLIC_SOURCE,
    ),
))
def test_public_bw_index17_rejects_cross_pairs(
    source, correction_source,
):
    if not source.is_file() or not correction_source.is_file():
        pytest.skip("public B&W C519 pair fixtures are not installed")
    fff = read_scanner_fff(source, load_ifd0_pixels=False)
    other = read_scanner_fff(correction_source, load_ifd0_pixels=False)
    fff.settings["ImageCorrection"] = other.settings["ImageCorrection"]

    with pytest.raises(UnsupportedFFF, match="exact B&W source payload"):
        validate_supported(fff)


@pytest.mark.parametrize(("scope", "message"), (
    ("history", "C519 history index"),
    ("description", "ImageDescription/rotation cell"),
    ("highlight", "geometry/holder/C519 cell"),
))
def test_public_bw_highlight15104_rejects_unproven_identity(scope, message):
    if not _BW_SHADOW0_HIGHLIGHT15104_PUBLIC_SOURCE.is_file():
        pytest.skip("public B&W Highlight-15104 fixture is not installed")
    fff = read_scanner_fff(
        _BW_SHADOW0_HIGHLIGHT15104_PUBLIC_SOURCE, load_ifd0_pixels=False,
    )
    if scope == "history":
        fff.current_ix = 18
    elif scope == "description":
        fff.settings["ImageDescription"]["Rotation"] = 90
    else:
        fff.settings["ImageCorrection"]["Highlight"][1] = 15105

    with pytest.raises(UnsupportedFFF, match=message):
        validate_supported(fff)


@pytest.mark.parametrize(("scope", "message"), (
    ("history", "C519 history index"),
    ("description", "ImageDescription/rotation cell"),
    ("gray", "geometry/holder/C519 cell"),
))
def test_public_bw_gray2_127_rejects_unproven_identity(scope, message):
    if not _BW_SHADOW0_GRAY2_127_PUBLIC_SOURCE.is_file():
        pytest.skip("public B&W Gray[2]-127 fixture is not installed")
    fff = read_scanner_fff(
        _BW_SHADOW0_GRAY2_127_PUBLIC_SOURCE, load_ifd0_pixels=False,
    )
    if scope == "history":
        fff.current_ix = 18
    elif scope == "description":
        fff.settings["ImageDescription"]["Rotation"] = 90
    else:
        fff.settings["ImageCorrection"]["Gray"][2] = 126

    with pytest.raises(UnsupportedFFF, match=message):
        validate_supported(fff)


@pytest.mark.parametrize(("scope", "message"), (
    ("history", "C519 history index"),
    ("description", "ImageDescription/rotation cell"),
    ("shadow", "geometry/holder/C519 cell"),
    ("gray", "geometry/holder/C519 cell"),
    ("highlight", "geometry/holder/C519 cell"),
))
def test_public_bw_mixed_anchors_rejects_unproven_identity(scope, message):
    if not _BW_MIXED_ANCHORS_PUBLIC_SOURCE.is_file():
        pytest.skip("public B&W mixed-anchor fixture is not installed")
    fff = read_scanner_fff(
        _BW_MIXED_ANCHORS_PUBLIC_SOURCE, load_ifd0_pixels=False,
    )
    if scope == "history":
        fff.current_ix = 18
    elif scope == "description":
        fff.settings["ImageDescription"]["Rotation"] = 90
    elif scope == "shadow":
        fff.settings["ImageCorrection"]["Shadow"][3] = 8
    elif scope == "gray":
        fff.settings["ImageCorrection"]["Gray"][2] = 126
    else:
        fff.settings["ImageCorrection"]["Highlight"][1] = 15105

    with pytest.raises(UnsupportedFFF, match=message):
        validate_supported(fff)


def test_public_bw_shadow0_rejects_wrong_history_and_cross_pair():
    if not _BW_SHADOW0_PUBLIC_SOURCE.is_file():
        pytest.skip("public B&W Shadow-0 fixture is not installed")
    fff = read_scanner_fff(_BW_SHADOW0_PUBLIC_SOURCE, load_ifd0_pixels=False)
    fff.current_ix = 18
    with pytest.raises(UnsupportedFFF, match="C519 history index"):
        validate_supported(fff)

    fff = read_scanner_fff(_BW_SHADOW0_PUBLIC_SOURCE, load_ifd0_pixels=False)
    fff.settings = fff.all_settings[18]
    with pytest.raises(UnsupportedFFF, match="exact B&W source payload"):
        validate_supported(fff)


def test_public_bw_shadow0_gray127_rejects_wrong_history_and_cross_pair():
    if not _BW_SHADOW0_GRAY127_PUBLIC_SOURCE.is_file():
        pytest.skip("public B&W Shadow-0 Gray-127 fixture is not installed")
    fff = read_scanner_fff(
        _BW_SHADOW0_GRAY127_PUBLIC_SOURCE, load_ifd0_pixels=False,
    )
    fff.current_ix = 18
    with pytest.raises(UnsupportedFFF, match="C519 history index"):
        validate_supported(fff)

    fff = read_scanner_fff(
        _BW_SHADOW0_GRAY127_PUBLIC_SOURCE, load_ifd0_pixels=False,
    )
    fff.settings["ImageCorrection"]["Gray"][1] = 128
    with pytest.raises(UnsupportedFFF, match="exact B&W source payload"):
        validate_supported(fff)


def test_public_bw_shadow0_gray127_rejects_wrong_description_fingerprint():
    if not _BW_SHADOW0_GRAY127_PUBLIC_SOURCE.is_file():
        pytest.skip("public B&W Shadow-0 Gray-127 fixture is not installed")
    fff = read_scanner_fff(
        _BW_SHADOW0_GRAY127_PUBLIC_SOURCE, load_ifd0_pixels=False,
    )
    fff.settings["ImageDescription"]["Rotation"] = 90

    with pytest.raises(UnsupportedFFF, match="ImageDescription/rotation cell"):
        validate_supported(fff)


def test_public_bw_usm_rejects_wrong_history_index():
    if not _BW_USM_PUBLIC_SOURCE.is_file():
        pytest.skip("public B&W history-index-18 fixture is not installed")
    fff = read_scanner_fff(_BW_USM_PUBLIC_SOURCE, load_ifd0_pixels=False)
    fff.current_ix = 20

    with pytest.raises(UnsupportedFFF, match="C519 history index"):
        validate_supported(fff)


def test_public_bw_usm_rejects_an_unpinned_source_payload(tmp_path):
    if not _BW_USM_PUBLIC_SOURCE.is_file():
        pytest.skip("public B&W history-index-18 fixture is not installed")
    fff = read_scanner_fff(_BW_USM_PUBLIC_SOURCE, load_ifd0_pixels=False)
    replacement = tmp_path / "different.fff"
    replacement.write_bytes(b"not the admitted source")
    fff.path = replacement

    with pytest.raises(UnsupportedFFF, match="exact B&W source payload"):
        validate_supported(fff)


def test_public_bw_usm_rejects_source_correction_cross_pair():
    if not _BW_USM_PUBLIC_SOURCE.is_file():
        pytest.skip("public B&W history-index-18 fixture is not installed")
    fff = read_scanner_fff(_BW_USM_PUBLIC_SOURCE, load_ifd0_pixels=False)
    fff.settings = fff.all_settings[20]

    with pytest.raises(UnsupportedFFF, match="exact B&W source payload"):
        validate_supported(fff)


@pytest.mark.parametrize(("field", "value"), (
    ("ApplyUSM", False),
    ("USMAmount", -59),
    ("USMNoiseLimit", 1),
))
def test_public_bw_usm_rejects_unproven_correction(field, value):
    if not _BW_USM_PUBLIC_SOURCE.is_file():
        pytest.skip("public B&W history-index-18 fixture is not installed")
    fff = read_scanner_fff(_BW_USM_PUBLIC_SOURCE, load_ifd0_pixels=False)
    fff.settings["ImageCorrection"][field] = value

    with pytest.raises(UnsupportedFFF, match="geometry/holder/C519 cell"):
        validate_supported(fff)


@pytest.mark.parametrize(("scope", "field", "value", "message"), (
    ("description", "Rotation", 90, "ImageDescription/rotation cell"),
    ("acquisition", "frame_holder", 101, "geometry/holder/C519 cell"),
    ("correction", "Lightness", 12, "geometry/holder/C519 cell"),
))
def test_public_bw_rejects_unproven_metadata(scope, field, value, message):
    if not _BW_PUBLIC_SOURCE.is_file():
        pytest.skip("public FlexColor 3.5.1 B&W fixture is not installed")
    fff = read_scanner_fff(_BW_PUBLIC_SOURCE, load_ifd0_pixels=False)
    if scope == "description":
        fff.settings["ImageDescription"][field] = value
    elif scope == "correction":
        fff.settings["ImageCorrection"][field] = value
    else:
        fff.acquisition[field] = value

    with pytest.raises(UnsupportedFFF, match=message):
        validate_supported(fff)


def test_public_bw_rejects_an_unpinned_source_payload(tmp_path):
    if not _BW_PUBLIC_SOURCE.is_file():
        pytest.skip("public FlexColor 3.5.1 B&W fixture is not installed")
    fff = read_scanner_fff(_BW_PUBLIC_SOURCE, load_ifd0_pixels=False)
    replacement = tmp_path / "different.fff"
    replacement.write_bytes(b"not the admitted source")
    fff.path = replacement

    with pytest.raises(UnsupportedFFF, match="exact B&W source payload"):
        validate_supported(fff)


@pytest.mark.parametrize(
    "source",
    (
        _BW_PUBLIC_SOURCE,
        _BW_USM_PUBLIC_SOURCE,
        _BW_SHADOW0_PUBLIC_SOURCE,
        _BW_SHADOW0_GRAY127_PUBLIC_SOURCE,
        _BW_SHADOW0_GRAY2_127_PUBLIC_SOURCE,
        _BW_SHADOW0_HIGHLIGHT15104_PUBLIC_SOURCE,
        _BW_MIXED_ANCHORS_PUBLIC_SOURCE,
    ),
)
def test_public_bw_accepts_a_different_pixel_strip_with_the_pinned_envelope(
    source, tmp_path,
):
    if not source.is_file():
        pytest.skip("public B&W source fixture is not installed")
    original = read_scanner_fff(source, load_ifd0_pixels=False)
    replacement = tmp_path / source.name
    with source.open("rb") as incoming, replacement.open("wb") as outgoing:
        outgoing.write(incoming.read(original.ifd0_strip_offset))
        outgoing.seek(original.ifd0_strip_byte_count, os.SEEK_CUR)
        incoming.seek(original.ifd0_strip_byte_count, os.SEEK_CUR)
        outgoing.write(incoming.read())
    replacement.touch()

    candidate = read_scanner_fff(replacement, load_ifd0_pixels=False)
    assert validate_supported(candidate) == (source != _BW_PUBLIC_SOURCE)


@pytest.mark.parametrize(
    "source",
    (
        _BW_PUBLIC_SOURCE,
        _BW_USM_PUBLIC_SOURCE,
        _BW_SHADOW0_PUBLIC_SOURCE,
        _BW_SHADOW0_GRAY127_PUBLIC_SOURCE,
        _BW_SHADOW0_GRAY2_127_PUBLIC_SOURCE,
        _BW_SHADOW0_HIGHLIGHT15104_PUBLIC_SOURCE,
        _BW_MIXED_ANCHORS_PUBLIC_SOURCE,
    ),
)
def test_public_bw_rejects_a_changed_non_pixel_envelope(source, tmp_path):
    if not source.is_file():
        pytest.skip("public B&W source fixture is not installed")
    original = read_scanner_fff(source, load_ifd0_pixels=False)
    replacement = tmp_path / source.name
    with source.open("rb") as incoming, replacement.open("wb") as outgoing:
        prefix = bytearray(incoming.read(original.ifd0_strip_offset))
        prefix[-1] ^= 1
        outgoing.write(prefix)
        outgoing.seek(original.ifd0_strip_byte_count, os.SEEK_CUR)
        incoming.seek(original.ifd0_strip_byte_count, os.SEEK_CUR)
        outgoing.write(incoming.read())

    original.path = replacement
    with pytest.raises(UnsupportedFFF, match="exact B&W source payload"):
        validate_supported(original)


def test_direct_usm_tone_lut_has_durable_native_hash():
    table = direct_usm_tone_lut()
    assert table.shape == (16384,)
    assert table.dtype == np.dtype("int32")
    assert not table.flags.writeable
    assert hashlib.sha256(table.astype("<i4", copy=False).tobytes()).hexdigest() == (
        "3dc0fb8288fa368d20d12476fda206af6963356a0ce6efc3e6ae6fcb1faf90b4"
    )
    assert table[-1] == -100
    assert (298 + 587 + 114) * 16383 // 1000 < 16383


def test_direct_usm_negative_tone_lut_has_durable_native_hash():
    table = direct_usm_tone_lut(-60)
    assert table.shape == (16384,)
    assert table.dtype == np.dtype("int32")
    assert not table.flags.writeable
    assert np.all(table == -60)
    assert hashlib.sha256(table.astype("<i4", copy=False).tobytes()).hexdigest() == (
        "32d950362bd901475c514588e83893b3e3a11b77d9bd87e9eb6c14da841f4669"
    )


@pytest.mark.parametrize("amount", [-100, 0])
def test_direct_usm_nonpositive_tone_lut_is_safe_and_constant(amount):
    table = direct_usm_tone_lut(amount)
    assert np.all(table == amount)
    assert table.dtype == np.dtype("int32")
    assert not table.flags.writeable


@pytest.mark.parametrize("amount", [True, -60.0, 249, 251])
def test_direct_usm_tone_lut_rejects_unproven_types_and_positive_amounts(amount):
    with pytest.raises(ValueError):
        direct_usm_tone_lut(amount)


def test_genuine_direct_rgb_usm_off_matches_native_zero_tolerance(
    genuine_usm_off, tmp_path,
):
    fff = read_scanner_fff(genuine_usm_off, load_ifd0_pixels=False)
    output = tmp_path / "actual.tif"

    assert validate_supported(fff) is False
    write_rgb8(fff, output)

    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert pixels.shape == (1400, 1859, 3)
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        _USM_OFF_NATIVE_RGB8_SHA256
    )


def test_genuine_direct_rgb_usm_on_matches_native_zero_tolerance(tmp_path):
    if not _GENUINE_SOURCE.is_file():
        pytest.skip("genuine Superia direct-RGB corpus is not installed")
    fff = read_scanner_fff(_GENUINE_SOURCE, load_ifd0_pixels=False)
    output = tmp_path / "actual.tif"

    assert validate_supported(fff) is True
    write_rgb8(fff, output)

    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert pixels.shape == (1400, 1859, 3)
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        _USM_ON_NATIVE_RGB8_SHA256
    )


def test_genuine_direct_lens_correction_zero_matches_native_zero_tolerance(
    tmp_path,
):
    if not _GENUINE_SOURCE.is_file():
        pytest.skip("genuine Superia direct-RGB corpus is not installed")
    data = _GENUINE_SOURCE.read_bytes()
    assert hashlib.sha256(data).hexdigest() == _GENUINE_SOURCE_SHA256
    settings = read_c519(data)
    correction = settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"]
    correction["LensCorrection"] = 0
    variant = tmp_path / "superia-lens-correction-zero.fff"
    variant.write_bytes(replace_c519(data, settings))
    assert hashlib.sha256(variant.read_bytes()).hexdigest() == (
        "cb1ded71a447dcb52e8f7736e4e89df688306c462556288c68a008e3b42b5ba4"
    )

    fff = read_scanner_fff(variant, load_ifd0_pixels=False)
    assert validate_supported(fff) is True
    output_hash = hashlib.sha256()
    components = 0
    for block in render_blocks(fff):
        output_hash.update(block.tobytes())
        components += block.size

    assert components == 7_807_800
    assert output_hash.hexdigest() == _USM_ON_NATIVE_RGB8_SHA256


@pytest.mark.parametrize(
    ("key", "source_sha256", "fingerprint"),
    _SUPERIA_NOOP_GATE_CELLS,
    ids=[cell[0] for cell in _SUPERIA_NOOP_GATE_CELLS],
)
def test_genuine_direct_noop_policy_gate_matches_native_zero_tolerance(
    tmp_path, key, source_sha256, fingerprint,
):
    if not _GENUINE_SOURCE.is_file():
        pytest.skip("genuine Superia direct-RGB corpus is not installed")
    data = _GENUINE_SOURCE.read_bytes()
    assert hashlib.sha256(data).hexdigest() == _GENUINE_SOURCE_SHA256
    settings = read_c519(data)
    correction = settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"]
    assert correction[key] is True
    correction[key] = False
    variant = tmp_path / f"superia-{key}-false.fff"
    variant.write_bytes(replace_c519(data, settings))
    assert hashlib.sha256(variant.read_bytes()).hexdigest() == source_sha256

    fff = read_scanner_fff(variant, load_ifd0_pixels=False)
    assert scanner_direct.correction_fingerprint(
        fff.settings["ImageCorrection"]
    ) == fingerprint
    assert validate_supported(fff) is True
    output_hash = hashlib.sha256()
    components = 0
    for block in render_blocks(fff):
        output_hash.update(block.tobytes())
        components += block.size

    assert components == 7_807_800
    assert output_hash.hexdigest() == _USM_ON_NATIVE_RGB8_SHA256


@pytest.mark.parametrize(
    ("apply_usm", "source_sha256", "fingerprint", "native_rgb8_sha256"),
    _SUPERIA_HISTOGRAM_OFF_CELLS,
    ids=("usm-on", "usm-off"),
)
def test_genuine_direct_histogram_off_matches_native_zero_tolerance(
    tmp_path,
    apply_usm,
    source_sha256,
    fingerprint,
    native_rgb8_sha256,
):
    if not _GENUINE_SOURCE.is_file():
        pytest.skip("genuine Superia direct-RGB corpus is not installed")
    data = _GENUINE_SOURCE.read_bytes()
    assert hashlib.sha256(data).hexdigest() == _GENUINE_SOURCE_SHA256
    settings = read_c519(data)
    correction = settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"]
    correction["ApplyHistogram"] = False
    correction["ApplyUSM"] = apply_usm
    variant = tmp_path / f"superia-histogram-off-usm-{apply_usm}.fff"
    variant.write_bytes(replace_c519(data, settings))
    assert hashlib.sha256(variant.read_bytes()).hexdigest() == source_sha256

    fff = read_scanner_fff(variant, load_ifd0_pixels=False)
    assert scanner_direct.correction_fingerprint(
        fff.settings["ImageCorrection"]
    ) == fingerprint
    assert validate_supported(fff) is apply_usm
    output_hash = hashlib.sha256()
    components = 0
    for block in render_blocks(fff):
        output_hash.update(block.tobytes())
        components += block.size

    assert components == 7_807_800
    assert output_hash.hexdigest() == native_rgb8_sha256


def test_genuine_direct_x5_boundary_is_block_invariant():
    if not _GENUINE_SOURCE.is_file():
        pytest.skip("genuine Superia direct-RGB corpus is not installed")
    fff = read_scanner_fff(_GENUINE_SOURCE, load_ifd0_pixels=False)

    for rows_per_block in (17, 64, 257):
        digest = hashlib.sha256()
        rows = 0
        for block in iter_x5_rgb14(fff, rows_per_block=rows_per_block):
            assert block.dtype == np.uint16
            assert int(block.max()) <= 16383
            digest.update(block.astype("<u2", copy=False).tobytes())
            rows += len(block)
        assert rows == 1400
        assert digest.hexdigest() == (
            "5869552c0e793e1654657c4f4692fb2eab749094b25b82d4eb5f5b47fbdb842c"
        )


def test_genuine_direct_x5_boundary_writes_uint16_codes(tmp_path):
    if not _GENUINE_SOURCE.is_file():
        pytest.skip("genuine Superia direct-RGB corpus is not installed")
    import tifffile

    fff = read_scanner_fff(_GENUINE_SOURCE, load_ifd0_pixels=False)
    output = tmp_path / "x5-rgb14.tif"
    write_x5_rgb14(fff, output, rows_per_block=257)
    pixels = tifffile.memmap(output)
    assert pixels.shape == (1400, 1859, 3)
    assert pixels.dtype == np.uint16
    assert int(pixels.max()) <= 16383
    assert hashlib.sha256(
        pixels.astype("<u2", copy=False).tobytes()
    ).hexdigest() == (
        "5869552c0e793e1654657c4f4692fb2eab749094b25b82d4eb5f5b47fbdb842c"
    )


def test_direct_x5_boundary_rejects_nonzero_low_bits(monkeypatch):
    class StubFFF:
        height = 2

        @staticmethod
        def mapped_ifd0_u16():
            pixels = np.zeros((2, 3, 3), dtype=np.uint16)
            pixels[1, 2, 1] = 1
            return pixels

    monkeypatch.setattr(
        scanner_direct,
        "_validated_direct_cell",
        lambda _fff: scanner_direct._MODERN_USM_OFF_CELL,
    )
    with pytest.raises(UnsupportedFFF, match="1 components have non-zero low bits"):
        list(iter_x5_rgb14(StubFFF(), rows_per_block=1))


def test_full_size_f06_direct_rgb_matches_native_zero_tolerance(tmp_path):
    if not _F06_SOURCE.is_file():
        pytest.skip("genuine Superia direct-RGB corpus is not installed")
    assert hashlib.sha256(_F06_SOURCE.read_bytes()).hexdigest() == _F06_SOURCE_SHA256
    fff = read_scanner_fff(_F06_SOURCE, load_ifd0_pixels=False)
    output = tmp_path / "actual.tif"

    assert validate_supported(fff) is True
    write_rgb8(fff, output)

    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert pixels.shape == (2963, 1961, 3)
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        _F06_NATIVE_RGB8_SHA256
    )


def test_full_size_f06_rejects_unproven_usm_off_cross_pair():
    if not _F06_SOURCE.is_file():
        pytest.skip("genuine Superia direct-RGB corpus is not installed")
    fff = read_scanner_fff(_F06_SOURCE, load_ifd0_pixels=False)
    fff.settings["ImageCorrection"]["ApplyUSM"] = False

    with pytest.raises(UnsupportedFFF, match="geometry/holder/C519 cell"):
        validate_supported(fff)


def test_full_height_strip_stream_matches_native_zero_tolerance():
    if not _F04_F05_F06_STRIP_SOURCE.is_file():
        pytest.skip("genuine Superia direct-RGB corpus is not installed")
    source_hash = hashlib.sha256()
    with _F04_F05_F06_STRIP_SOURCE.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            source_hash.update(chunk)
    assert source_hash.hexdigest() == _F04_F05_F06_STRIP_SOURCE_SHA256
    fff = read_scanner_fff(
        _F04_F05_F06_STRIP_SOURCE, load_ifd0_pixels=False,
    )

    assert validate_supported(fff) is True
    decoded_hash = hashlib.sha256()
    rows = 0
    for block in render_blocks(fff, rows_per_block=64):
        decoded_hash.update(block.tobytes())
        rows += len(block)

    assert rows == 8919
    assert decoded_hash.hexdigest() == _F04_F05_F06_STRIP_NATIVE_RGB8_SHA256


def test_holder60_f04_direct_rgb_matches_native_zero_tolerance(tmp_path):
    if not _F04_SOURCE.is_file():
        pytest.skip("genuine Superia direct-RGB corpus is not installed")
    assert hashlib.sha256(_F04_SOURCE.read_bytes()).hexdigest() == _F04_SOURCE_SHA256
    fff = read_scanner_fff(_F04_SOURCE, load_ifd0_pixels=False)
    output = tmp_path / "actual.tif"

    assert validate_supported(fff) is True
    write_rgb8(fff, output)

    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert pixels.shape == (2930, 1905, 3)
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        _F04_NATIVE_RGB8_SHA256
    )


def test_f06_4000ppi_direct_rgb_matches_native_zero_tolerance(tmp_path):
    if not _F06_4000_SOURCE.is_file():
        pytest.skip("genuine Superia direct-RGB corpus is not installed")
    source_hash = hashlib.sha256()
    with _F06_4000_SOURCE.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            source_hash.update(chunk)
    assert source_hash.hexdigest() == _F06_4000_SOURCE_SHA256
    fff = read_scanner_fff(_F06_4000_SOURCE, load_ifd0_pixels=False)
    output = tmp_path / "actual.tif"

    assert validate_supported(fff) is True
    write_rgb8(fff, output)

    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert pixels.shape == (5892, 3889, 3)
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        _F06_4000_NATIVE_RGB8_SHA256
    )


def test_f04_4000ppi_stream_matches_native_zero_tolerance():
    if not _F04_4000_SOURCE.is_file():
        pytest.skip("genuine Superia direct-RGB corpus is not installed")
    source_hash = hashlib.sha256()
    with _F04_4000_SOURCE.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            source_hash.update(chunk)
    assert source_hash.hexdigest() == _F04_4000_SOURCE_SHA256
    fff = read_scanner_fff(_F04_4000_SOURCE, load_ifd0_pixels=False)

    assert validate_supported(fff) is True
    decoded_hash = hashlib.sha256()
    rows = 0
    for block in render_blocks(fff, rows_per_block=64):
        decoded_hash.update(block.tobytes())
        rows += len(block)

    assert rows == 5940
    assert decoded_hash.hexdigest() == _F04_4000_NATIVE_RGB8_SHA256


@pytest.mark.parametrize(
    ("_frame", "path", "source_sha256", "height", "native_rgb8_sha256"),
    _EXACT_4000PPI_CELLS,
    ids=[cell[0] for cell in _EXACT_4000PPI_CELLS],
)
def test_additional_4000ppi_stream_matches_native_zero_tolerance(
    _frame, path, source_sha256, height, native_rgb8_sha256,
):
    if not path.is_file():
        pytest.skip("genuine Superia direct-RGB corpus is not installed")
    source_hash = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            source_hash.update(chunk)
    assert source_hash.hexdigest() == source_sha256
    fff = read_scanner_fff(path, load_ifd0_pixels=False)

    assert validate_supported(fff) is True
    decoded_hash = hashlib.sha256()
    rows = 0
    for block in render_blocks(fff, rows_per_block=64):
        decoded_hash.update(block.tobytes())
        rows += len(block)

    assert rows == height
    assert decoded_hash.hexdigest() == native_rgb8_sha256


def test_f06_8000ppi_stream_matches_native_zero_tolerance():
    if not _F06_8000_SOURCE.is_file():
        pytest.skip("genuine Superia direct-RGB corpus is not installed")
    source_hash = hashlib.sha256()
    with _F06_8000_SOURCE.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            source_hash.update(chunk)
    assert source_hash.hexdigest() == _F06_8000_SOURCE_SHA256
    fff = read_scanner_fff(_F06_8000_SOURCE, load_ifd0_pixels=False)

    assert validate_supported(fff) is True
    decoded_hash = hashlib.sha256()
    rows = 0
    for block in render_blocks(fff, rows_per_block=64):
        decoded_hash.update(block.tobytes())
        rows += len(block)

    assert rows == 11918
    assert decoded_hash.hexdigest() == _F06_8000_NATIVE_RGB8_SHA256


def test_f04_8000ppi_stream_matches_native_zero_tolerance():
    if not _F04_8000_SOURCE.is_file():
        pytest.skip("genuine Superia direct-RGB corpus is not installed")
    source_hash = hashlib.sha256()
    with _F04_8000_SOURCE.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            source_hash.update(chunk)
    assert source_hash.hexdigest() == _F04_8000_SOURCE_SHA256
    fff = read_scanner_fff(_F04_8000_SOURCE, load_ifd0_pixels=False)

    assert validate_supported(fff) is True
    decoded_hash = hashlib.sha256()
    rows = 0
    for block in render_blocks(fff, rows_per_block=64):
        decoded_hash.update(block.tobytes())
        rows += len(block)

    assert rows == 11867
    assert decoded_hash.hexdigest() == _F04_8000_NATIVE_RGB8_SHA256


@pytest.mark.parametrize(
    ("_frame", "path", "source_sha256", "height", "native_rgb8_sha256"),
    _EXACT_8000PPI_CELLS,
    ids=[cell[0] for cell in _EXACT_8000PPI_CELLS],
)
def test_additional_8000ppi_stream_matches_native_zero_tolerance(
    _frame, path, source_sha256, height, native_rgb8_sha256,
):
    if not path.is_file():
        pytest.skip("genuine Superia direct-RGB corpus is not installed")
    source_hash = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            source_hash.update(chunk)
    assert source_hash.hexdigest() == source_sha256
    fff = read_scanner_fff(path, load_ifd0_pixels=False)

    assert validate_supported(fff) is True
    decoded_hash = hashlib.sha256()
    rows = 0
    for block in render_blocks(fff, rows_per_block=64):
        decoded_hash.update(block.tobytes())
        rows += len(block)

    assert rows == height
    assert decoded_hash.hexdigest() == native_rgb8_sha256


@pytest.mark.parametrize(
    ("_cell", "path", "source_sha256", "height", "native_rgb8_sha256"),
    _FINAL_EXACT_CORPUS_CELLS,
    ids=[cell[0] for cell in _FINAL_EXACT_CORPUS_CELLS],
)
def test_final_corpus_cells_match_native_zero_tolerance(
    _cell, path, source_sha256, height, native_rgb8_sha256,
):
    if not path.is_file():
        pytest.skip("genuine Superia direct-RGB corpus is not installed")
    source_hash = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            source_hash.update(chunk)
    assert source_hash.hexdigest() == source_sha256
    fff = read_scanner_fff(path, load_ifd0_pixels=False)

    assert validate_supported(fff) is True
    decoded_hash = hashlib.sha256()
    rows = 0
    for block in render_blocks(fff, rows_per_block=64):
        decoded_hash.update(block.tobytes())
        rows += len(block)

    assert rows == height
    assert decoded_hash.hexdigest() == native_rgb8_sha256


def test_direct_usm_stream_is_invariant_to_row_block_boundaries():
    if not _GENUINE_SOURCE.is_file():
        pytest.skip("genuine Superia direct-RGB corpus is not installed")
    fff = read_scanner_fff(_GENUINE_SOURCE, load_ifd0_pixels=False)

    for rows_per_block in (1, 17, 64, 257, 1400):
        digest = hashlib.sha256()
        row_count = 0
        for block in render_blocks(fff, rows_per_block=rows_per_block):
            digest.update(block.tobytes())
            row_count += len(block)
        assert row_count == 1400
        assert digest.hexdigest() == _USM_ON_NATIVE_RGB8_SHA256


def test_direct_usm_replicates_all_image_edges_exactly():
    rgb14 = np.array([
        [[100, 500, 900], [2000, 1000, 3000], [6000, 5000, 4000],
         [16000, 15000, 14000]],
        [[1200, 2500, 3200], [8000, 7000, 6000], [900, 1400, 1900],
         [12000, 4000, 8000]],
        [[300, 700, 1100], [4500, 9000, 13500], [15000, 10000, 5000],
         [16383, 12000, 2000]],
    ], dtype=np.uint16)
    expected = np.array([
        [[0, 0, 0], [0, 0, 160], [4130, 3130, 2130],
         [16383, 16289, 15289]],
        [[473, 1773, 2473], [14040, 13040, 12040], [0, 0, 0],
         [7720, 0, 3720]],
        [[0, 0, 0], [8245, 12745, 16383], [16383, 14224, 9224],
         [16383, 15009, 5009]],
    ], dtype=np.uint16)

    actual = _apply_usm_rgb14_rows(
        rgb14,
        halo_start=0,
        output_start=0,
        output_rows=3,
        image_height=3,
    )

    np.testing.assert_array_equal(actual, expected)


def test_direct_usm_negative_amount_uses_native_truncation_formula():
    rgb14 = np.array([
        [[100, 500, 900], [2000, 1000, 3000], [6000, 5000, 4000],
         [16000, 15000, 14000]],
        [[1200, 2500, 3200], [8000, 7000, 6000], [900, 1400, 1900],
         [12000, 4000, 8000]],
        [[300, 700, 1100], [4500, 9000, 13500], [15000, 10000, 5000],
         [16383, 12000, 2000]],
    ], dtype=np.uint16)
    high_pass = np.array([
        [-781, -1136, -748, 3684],
        [-291, 2416, -4464, -1712],
        [-1814, 1498, 1775, 1584],
    ], dtype=np.int32)
    expected_delta = np.trunc(-3 * high_pass / 5).astype(np.int32)
    expected = np.clip(
        rgb14.astype(np.int32) + expected_delta[..., None], 0, 16383,
    ).astype(np.uint16)

    actual = _apply_usm_rgb14_rows(
        rgb14,
        halo_start=0,
        output_start=0,
        output_rows=3,
        image_height=3,
        amount=-60,
    )

    np.testing.assert_array_equal(actual, expected)
    assert hashlib.sha256(actual.astype("<u2", copy=False).tobytes()).hexdigest() == (
        "d8fcaedee896e1193dbd76f3bcdc6c236cf470d686dded3762882c9233624ccb"
    )


@pytest.mark.parametrize(("field", "value"), [
    ("USMAmount", 251),
    ("USMRadius", 11),
    ("USMDarkLimit", 11),
    ("USMNoiseLimit", 1),
    ("USMColFactor", [100, 99, 100]),
])
def test_direct_adapter_rejects_altered_usm_parameters(field, value):
    if not _GENUINE_SOURCE.is_file():
        pytest.skip("genuine Superia direct-RGB corpus is not installed")
    fff = read_scanner_fff(_GENUINE_SOURCE, load_ifd0_pixels=False)
    fff.settings["ImageCorrection"][field] = value
    with pytest.raises(UnsupportedFFF, match="geometry/holder/C519 cell"):
        validate_supported(fff)


def test_direct_adapter_never_falls_through_from_b4c3(tmp_path):
    source = tmp_path / "mosaic.fff"
    build_synthetic_fff(source)
    fff = read_scanner_fff(source, load_ifd0_pixels=False)
    assert fff.has_b4c3_tag
    with pytest.raises(UnsupportedFFF, match="mosaic adapter"):
        validate_supported(fff)
