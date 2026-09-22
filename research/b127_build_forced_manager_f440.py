#!/usr/bin/env python3
"""Construct the skipped SaveFrom3f manager on the live Scan3f handler."""

import os
import shutil
import struct
import sys

import pefile


WP = os.environ.get("FC_WINEPREFIX", "/var/folders/yz/mbmwcy7d7_g48ygg02__vdtw0000gp/T/opencode/fcre/wineprefix")
DLL_DIR = f"{WP}/drive_c/FlexColor/DLLS"
LIVE = f"{DLL_DIR}/FlexColor.dll"
PRISTINE = f"{DLL_DIR}/FlexColor.dll.prehook"
OUTPUT = os.environ.get("FC_HOOK_OUTPUT", os.path.join(os.path.dirname(os.path.abspath(__file__)), "b127_hooked.dll"))

BASE = 0x70000000
SCAN_HOOK = 0x703E79F0
SCAN_RETURN = 0x703E79F5
SCAN_BYTES = bytes.fromhex("8b54240450")
BLOCKING_CALLBACK = 0x702459AC
BASE_CUTOFF = 0x702459BB
FORMAT_QUERY = 0x704383E7
TAIL_INIT_CALL = 0x70438608
LAUNCH_TASK = 0x70138050
TASK_REGISTER = 0x703960D0
REGISTER_VALUE_1 = 0x703960EF
REGISTER_VALUE_2 = 0x703960FB
REGISTER_ACCEPT = 0x7039611A
REGISTER_LINK = 0x7039611C
TAIL_CUTOFF = 0x70438C3D
BRIDGE_POST = 0x7024F3F5
GRAPH_RUN = 0x7039630A
FORCE_RESOLVE = 0x7039627B
SOURCE_INDEX = 0x70397AA5
TRACE_SOURCE_CALL = 0x70398A0A
TRACE_CONVERT_CALL = 0x70398A5A
SOURCE_VALIDATE_BRANCH = 0x70398A0F
PIXEL_BUFFER_SIZE = 0x70398A18
PIXEL_BUFFER_SIZE_BYTES = bytes.fromhex("68b01e0400")
STRIP_SIZE_CALL = 0x7033E249
STRIP_ALLOC_CALL = 0x7033E25B
PIXEL_ALLOC_CALL = 0x7033EF32
DIMENSION_CAP_BRANCH = 0x7033E310
DIMENSION_CAP_BRANCH_BYTES = bytes.fromhex("0f86b9000000")
DIMENSION_CAP_CONTINUE = 0x7033E3CF
CACHE_BUFFER_SIZE = 0x7033E6D9
CACHE_BUFFER_SIZE_BYTES = bytes.fromhex("68b41e0400")
WIDTH_WRITE = 0x7033E2C8
HEIGHT_READ = 0x7033E2D0
OPERATOR_NEW = 0x704A47FA
CONVERT_CALL = 0x70398A58
TASK_RUN = 0x70394B20
TASK_RUN_RETURN = TASK_RUN + 6
TASK_RUN_BYTES = bytes.fromhex("558bec83e4f8")
SERVER_WAKE = 0x70438940
SERVER_WAKE_BYTES = bytes.fromhex("803d06ac997000")
SAVE_PAYLOAD_SETTER = 0x70397594
SAVE_PAYLOAD_SETTER_BYTES = bytes.fromhex("8b4c242c8b168b4220894e188bceffd0")
SAVE_COUNT_BRANCH = 0x70397E9A
SAVE_COUNT_BRANCH_BYTES = bytes.fromhex("6683f9010f8ea2030000")
SAVE_SOURCE_GATE = 0x70399381
SAVE_SOURCE_GATE_BYTES = bytes.fromhex("e87a53faff84c07471")
SAVE_SERIALIZER_GATE = 0x703993CE
SAVE_SERIALIZER_GATE_BYTES = bytes.fromhex("66399ed0040000760c")
SAVE_WRITE_CALL = 0x703993D7
SAVE_WRITE_BYTES = bytes.fromhex("578d8eb4040000e87d5af5ff")
SAVE_EMITTER_CALL = 0x703993E3
SAVE_EMITTER_BYTES = bytes.fromhex("57e867d5f4ff")
SAVE_TASK_GATE = 0x70137560
SAVE_TASK_GATE_BYTES = bytes.fromhex("51558be98b4d18")
SAVE_FORMAT_DNG_BRANCH = 0x70398291
SAVE_FORMAT_DNG_BRANCH_BYTES = bytes.fromhex("84c00f84b9000000")
SAVE_FORMAT_JPG_BRANCH = 0x70398363
SAVE_FORMAT_JPG_BRANCH_BYTES = bytes.fromhex("84c00f848e010000")
SAVE_PREPARE_CALL = 0x70399021
SAVE_PREPARE_BYTES = bytes.fromhex("e84ac1e3ff")
RENDER_READY_BRANCH = 0x7027320D
RENDER_READY_BYTES = bytes.fromhex("807de3000f84000d000084c90f84f80c0000")

CAVE = 0x70AEAED4
SCAN_CAVE = CAVE
SOURCE = CAVE + 0x280
DESTINATION = CAVE + 0x2B0
ENTRY_MARKER = CAVE + 0x200
APP_MARKER = CAVE + 0x210
MANAGER_MARKER = CAVE + 0x220
RETURN_MARKER = CAVE + 0x230
ALLOC_MARKER = CAVE + 0x240
OWNER_MARKER = CAVE + 0x250
SINGLETON_MARKER = CAVE + 0x260
MANAGER = CAVE + 0x2E4
GUARD = CAVE + 0x2E8
TASK = CAVE + 0x2EC
WORKER = CAVE + 0x300
LAUNCH_CAVE = CAVE + 0x370
WORKER_MARKER = CAVE + 0x460
TAIL_MARKER = CAVE + 0x470
TRACE_SOURCE = CAVE + 0x480
TRACE_CONVERT = CAVE + 0x4A0
TRACE_SOURCE_MARKER = CAVE + 0x4C0
TRACE_CONVERT_MARKER = CAVE + 0x4D0
STRIP_SIZE_STUB = CAVE + 0x4E0
STRIP_COUNT_STUB = CAVE + 0x500
FULL_SOURCE_STAGING_STUB = CAVE + 0x1520
FULL_SOURCE_CACHE_STUB = CAVE + 0x1550
STRIP_COUNT_PATH = CAVE + 0x620
STRIP_COUNT_HEX_TABLE = CAVE + 0x640
STRIP_ALLOC_PROBE = CAVE + 0x600
PIXEL_ALLOC_PROBE = CAVE + 0x640
STRIP_ALLOC_MARKER = CAVE + 0x680
PIXEL_ALLOC_MARKER = CAVE + 0x690
STRIP_ALLOC_RETURN_MARKER = CAVE + 0x6A0
PIXEL_ALLOC_RETURN_MARKER = CAVE + 0x6B0
PIXEL_ALLOC_FAILURE_MARKER = CAVE + 0x6C0
GRAPH_RUN_CAVE = CAVE + 0x6E0
TASK_RUN_TRACE = CAVE + 0x700
SERVER_WAKE_TRACE = CAVE + 0x700
SERVER_WAKE_MARKER = CAVE + 0x740
SAVE_PAYLOAD_TRACE = CAVE + 0x700
SAVE_PAYLOAD_MARKER = CAVE + 0x7E0
SAVE_COUNT_TRACE = CAVE + 0x700
SAVE_COUNT_ONE_MARKER = CAVE + 0x780
SAVE_COUNT_MANY_MARKER = CAVE + 0x7A0
SAVE_SOURCE_GATE_TRACE = CAVE + 0x700
SAVE_SOURCE_GATE_PASS_MARKER = CAVE + 0x780
SAVE_SOURCE_GATE_FAIL_MARKER = CAVE + 0x7A0
SAVE_SERIALIZER_GATE_TRACE = CAVE + 0x740
SAVE_SERIALIZER_GATE_PASS_MARKER = CAVE + 0x7C0
SAVE_SERIALIZER_GATE_FAIL_MARKER = CAVE + 0x7E0
SAVE_WRITE_TRACE = CAVE + 0x740
SAVE_WRITE_MARKER = CAVE + 0x7C0
SAVE_EMITTER_TRACE = CAVE + 0x700
SAVE_EMITTER_NOT_READY_MARKER = CAVE + 0x780
SAVE_EMITTER_READY_MARKER = CAVE + 0x7A0
SAVE_EMITTER_SUCCESS_MARKER = CAVE + 0x7C0
SAVE_EMITTER_FAILURE_MARKER = CAVE + 0x7E0
SAVE_TASK_GATE_TRACE = CAVE + 0x700
SAVE_TASK_PAYLOAD_FAIL_MARKER = CAVE + 0x780
SAVE_TASK_CONFIG_FAIL_MARKER = CAVE + 0x7A0
SAVE_TASK_STATE_FAIL_MARKER = CAVE + 0x7C0
SAVE_TASK_PASS_MARKER = CAVE + 0x7E0
SAVE_FORMAT_DNG_TRACE = CAVE + 0x700
SAVE_FORMAT_JPG_TRACE = CAVE + 0x740
SAVE_FORMAT_DNG_MARKER = CAVE + 0x780
SAVE_FORMAT_NOT_DNG_MARKER = CAVE + 0x7A0
SAVE_FORMAT_JPG_MARKER = CAVE + 0x7C0
SAVE_FORMAT_TIFF_MARKER = CAVE + 0x7E0
SAVE_PREPARE_TRACE = CAVE + 0x700
SAVE_PREPARE_PASS_MARKER = CAVE + 0x780
SAVE_PREPARE_FAIL_MARKER = CAVE + 0x7A0
RENDER_READY_TRACE = CAVE + 0x700
RENDER_READY_PASS_MARKER = CAVE + 0x780
RENDER_READY_METADATA_FAIL_MARKER = CAVE + 0x7A0
RENDER_READY_BOUNDS_FAIL_MARKER = CAVE + 0x7C0
BOUNDS_TRACE = CAVE + 0x500
BOUNDS_SOURCE_PATH = CAVE + 0x620
BOUNDS_PERIOD_PATH = CAVE + 0x640
BOUNDS_LOWER_PATH = CAVE + 0x660
BOUNDS_UPPER_PATH = CAVE + 0x680
BOUNDS_HEX_TABLE = CAVE + 0x6C0
TASK_RUN_MARKER = CAVE + 0x750
TASK_RUN_ZERO_MARKER = CAVE + 0x760
TASK_RUN_NONZERO_MARKER = CAVE + 0x770
WIDTH_CLAMP_STUB = CAVE + 0x560
HEIGHT_CLAMP_STUB = CAVE + 0x580
LARGE_ALLOC_HOOK = CAVE + 0x700
LARGE_ALLOC_PATH = CAVE + 0x780
HEX_TABLE = CAVE + 0x7A0
CONVERT_CLAMP_STUB = CAVE + 0x700
PIPELINE_DUMP = CAVE + 0x500
PIPELINE_DUMP_PATH = CAVE + 0x600
CONVERTER_DUMP = CAVE + 0x800
CONVERTER_DUMP_PATH = CAVE + 0x900
MOSAIC_DUMP = CAVE + 0xA00
MOSAIC_DUMP_PATH = CAVE + 0xB00
RAW_LOAD_DUMP = CAVE + 0xC00
RAW_LOAD_DUMP_PATH = CAVE + 0xD00
RAW_LINK_DUMP = RAW_LOAD_DUMP
RAW_LINK_PATH = RAW_LOAD_DUMP_PATH
DEMOSAIC_POST_PATH = CAVE + 0xE00
PIPELINE_RGB16_DUMP = CAVE + 0xF00
PIPELINE_RGB16_DUMP_PATH = CAVE + 0xFA0
FINAL_RGB8_DUMP = CAVE + 0x104C
FINAL_RGB8_DUMP_PATH = CAVE + 0x10EC
ROW_PRE_LUT_DUMP = CAVE + 0x1120
ROW_PRE_LUT_DUMP_PATH = CAVE + 0x1190
ROW_POST_LUT_DUMP = CAVE + 0x11D0
ROW_POST_LUT_DUMP_PATH = CAVE + 0x1240
ROW_SOURCE_OBJECT_DUMP = CAVE + 0x1280
ROW_SOURCE_OBJECT_DUMP_PATH = CAVE + 0x1310
ROW_PROVIDER_OBJECT_DUMP = CAVE + 0x1360
ROW_PROVIDER_OBJECT_DUMP_PATH = CAVE + 0x13F0
ROW_CALLER_DUMP = CAVE + 0x1440
ROW_CALLER_DUMP_PATH = CAVE + 0x14D0
CAVE_SIZE = 0x1580
LINE_TARGET_DUMP = ROW_CALLER_DUMP
LINE_TARGET_DUMP_PATH = ROW_CALLER_DUMP_PATH

ALLOCATE = 0x704A48DE
GET_MODULE_STATE = 0x704A45A2
GET_SINGLETON = 0x703F96B0
OWNER_CTOR = 0x7044DC90
MANAGER_CTOR = 0x70438340
CFILESPEC_CTOR = 0x70274C70
SAVE_FROM_3F = 0x7024F440
CONTEXT_FACTORY = 0x70395A30
SCHEDULE_CONTEXT = 0x7024F360
RAW_IMAGE_CTOR = 0x7033B8A0
RAW_IMAGE_OPEN = 0x7033E700
RAW_IMAGE_PARSE_SETTINGS = 0x7033C620
RAW_IMAGE_CURRENT_SETTING = 0x7033E9C0
CLONE_IMAGE_SETTING = 0x702ECAC0
IAT_CREATE_FILE_W = 0x706B329C
IAT_CLOSE_HANDLE = 0x706B328C
IAT_WRITE_FILE = 0x706B339C
IAT_SLEEP = 0x706B31F4
FINAL_RGB8_HOOK = 0x702E0E31
FINAL_RGB8_HOOK_BYTES = bytes.fromhex("8d044033d2")
ROW_PRE_LUT_HOOK = 0x702F42F6
ROW_PRE_LUT_HOOK_BYTES = bytes.fromhex("8b57288b771c")
ROW_POST_LUT_HOOK = 0x702F4342
ROW_POST_LUT_HOOK_BYTES = bytes.fromhex("8b472c8b4f28")
ROW_SOURCE_OBJECT_HOOK = 0x702F42E4
ROW_SOURCE_OBJECT_HOOK_BYTES = bytes.fromhex("8b572852ffd0")
ROW_PROVIDER_OBJECT_HOOK = 0x702F42A3
ROW_PROVIDER_OBJECT_HOOK_BYTES = bytes.fromhex("e8b88afeff")
ROW_CALLER_HOOK = 0x702E01E0
ROW_CALLER_HOOK_BYTES = bytes.fromhex("8b44240456")
LINE_TARGET_HOOK = 0x702E0E10
LINE_TARGET_HOOK_BYTES = bytes.fromhex("568bf18b4604")
LINE_TARGET_MODES = ("--dry-native-live-f440-line-target", "--native-live-f440-line-target")
STRIP_COUNT_MODES = ("--dry-native-live-f440-strip-count", "--native-live-f440-strip-count")
NATIVE_STRIP_MODES = ("--dry-native-live-f440-native-strip", "--native-live-f440-native-strip")
FULL_SOURCE_MODES = ("--dry-native-live-f440-full-source", "--native-live-f440-full-source")
FULL_SOURCE_DUMP_MODES = ("--dry-native-live-f440-full-source-dump", "--native-live-f440-full-source-dump")
SOURCE_ROW_HOOK = 0x702DA211
SOURCE_ROW_HOOK_BYTES = bytes.fromhex("57e8699c0100")
SOURCE_ROW_MODES = ("--dry-native-live-f440-source-row", "--native-live-f440-source-row")
SATURATION_STATE_HOOK = 0x702F4356
SATURATION_STATE_HOOK_BYTES = bytes.fromhex("8b4f2c8b5708")
SATURATION_STATE_MODES = (
    "--dry-native-live-f440-saturation-state",
    "--native-live-f440-saturation-state",
)
LIGHTNESS_STATE_HOOK = 0x702F4364
LIGHTNESS_STATE_HOOK_BYTES = bytes.fromhex("e8b703feff")
LIGHTNESS_STATE_MODES = (
    "--dry-native-live-f440-lightness-state",
    "--native-live-f440-lightness-state",
)
# True 0x703386E0 epilogue, after its in-place CRawColorCorrection pass.
OUTER_FINAL_HOOK = 0x70339C01
OUTER_FINAL_HOOK_BYTES = bytes.fromhex("8b8c2478050000")
RGB_PAIR_MODES = ("--dry-native-live-f440-rgb-pair", "--native-live-f440-rgb-pair")
RGB_CHAIN_FIRST_ONLY = os.environ.get("FC_RGB_CHAIN_FIRST_ONLY") == "1"
C519_RENDER_SETTINGS = os.environ.get("FC_C519_RENDER_SETTINGS") == "1"
RGB8_EXPORT = os.environ.get("FC_RGB8_EXPORT") == "1"
RGB_LUT_HOOK = 0x702F3F96
RGB_LUT_HOOK_BYTES = bytes.fromhex("ff1510396b70")
RGB_LUT_MODES = ("--dry-native-live-f440-rgb-luts", "--native-live-f440-rgb-luts")
# Exact valid-fixture chunk path, immediately after 0x70320210 prepares the
# correction state. Hooking the shared dispatcher also catches boot-time calls.
RAW_CORRECTION_HOOK = 0x70339B6C
RAW_CORRECTION_HOOK_BYTES = bytes.fromhex("8b43608b10")
RAW_CORRECTION_MODES = (
    "--dry-native-live-f440-raw-correction",
    "--native-live-f440-raw-correction",
)
GRADIENT_SLOT0_HOOK = 0x70571EF2
GRADIENT_SLOT0_HOOK_BYTES = bytes.fromhex("8b4c24208b54241c")
GRADIENT_SLOT1_HOOK = 0x70571F07
GRADIENT_SLOT1_HOOK_BYTES = bytes.fromhex("ff15fc316b70")
GRADIENT_STATE_MODES = (
    "--dry-native-live-f440-gradient-state",
    "--native-live-f440-gradient-state",
)
GRADIENT_7E60_HOOK = 0x702AAF32
GRADIENT_7E60_HOOK_BYTES = bytes.fromhex("660f7f8c2430020000")
GRADIENT_7E60_MODES = (
    "--dry-native-live-f440-gradient-7e60",
    "--native-live-f440-gradient-7e60",
)
AP_CALL_HOOK = 0x70338CA6
AP_CALL_HOOK_BYTES = bytes.fromhex("e8d53e2400")
AP_ALT_HOOK = 0x70338B5D
AP_ALT_HOOK_BYTES = bytes.fromhex("e81e402400")
AP_CALL_MODES = (
    "--dry-native-live-f440-ap-call",
    "--native-live-f440-ap-call",
)
DEFECT_CALL_HOOK = 0x70273F12
DEFECT_CALL_HOOK_BYTES = bytes.fromhex("e889930c00")
DEFECT_CALL_MODES = (
    "--dry-native-live-f440-defect-call",
    "--native-live-f440-defect-call",
)
HOTPIX_CALL_HOOK = 0x7052DCA0
HOTPIX_CALL_HOOK_BYTES = bytes.fromhex("e89b4a0300")
HOTPIX_CALL_HOOK_2 = 0x7052DCE8
HOTPIX_CALL_HOOK_2_BYTES = bytes.fromhex("e8534a0300")
HOTPIX_CALL_MODES = (
    "--dry-native-live-f440-hotpix-call",
    "--native-live-f440-hotpix-call",
)
FILTER_CALL_HOOK = 0x7052DD42
FILTER_CALL_HOOK_BYTES = bytes.fromhex("8b4e408b018b5004ffd2")
FILTER_CALL_MODES = (
    "--dry-native-live-f440-filter-call",
    "--native-live-f440-filter-call",
)
POST_LOAD_HOOK = 0x701D563B
POST_LOAD_HOOK_BYTES = bytes.fromhex("dd434083bdd8fbffff00")
OUTER_ENTRY_HOOK = 0x701D5CA3
OUTER_ENTRY_HOOK_BYTES = bytes.fromhex("e8382a1600")
OUTER_ENTRY_HOOK_2 = 0x701D5D5E
OUTER_ENTRY_HOOK_2_BYTES = bytes.fromhex("e87d291600")
CORRECTION_CALL_HOOK = 0x70338AFB
CORRECTION_CALL_HOOK_BYTES = bytes.fromhex("e860c22500")
CORRECTION_POST_HOOK = 0x70338B00
CORRECTION_POST_HOOK_BYTES = bytes.fromhex("c7842480050000ffffffff")
CORRECTION_CALL_MODES = (
    "--dry-native-live-f440-correction-call",
    "--native-live-f440-correction-call",
)
PIPELINE_LUT_CALL = 0x7033F02B
CONVERTER_CALL = 0x7033EDED
DEMOSAIC_CALL = 0x70338FC0
RAW_LOAD_HOOK = 0x70273DC1
RAW_LOAD_BYTES = bytes.fromhex("e89a210700")
PIPELINE_RGB16_HOOK = 0x70265350
PIPELINE_RGB16_BYTES = bytes.fromhex("b818500000")
SOURCE_ROW_DUMP = CAVE + 0x800
SOURCE_ROW_DUMP_PATH = CAVE + 0x900
SATURATION_STATE_DUMP = SOURCE_ROW_DUMP
SATURATION_STATE_DUMP_PATH = SOURCE_ROW_DUMP_PATH
LIGHTNESS_STATE_DUMP = CAVE + 0x800
LIGHTNESS_STATE_DUMP_PATH = CAVE + 0xA00
LIGHTNESS_STATE_PRE_ROW = CAVE + 0xB00
RGB_LUT_DUMP = CAVE + 0x800
RGB_LUT_DUMP_PATH = CAVE + 0x900
RGB_CHAIN_PATH = MOSAIC_DUMP_PATH
RGB_CHAIN_HEX_TABLE = RGB_CHAIN_PATH + 0x30
RGB_CHAIN_FINISH = RAW_LOAD_DUMP
RAW_CORRECTION_DUMP = SOURCE_ROW_DUMP
RAW_CORRECTION_DUMP_PATH = MOSAIC_DUMP
GRADIENT_SLOT0_DUMP = CAVE + 0x800
GRADIENT_SLOT0_PATH = CAVE + 0xA00
GRADIENT_SLOT1_DUMP = CAVE + 0xB00
GRADIENT_SLOT1_PATH = CAVE + 0xD00
GRADIENT_7E60_DUMP = CAVE + 0x800
GRADIENT_7E60_FLAG = CAVE + 0x13F0
GRADIENT_7E60_PATH = CAVE + 0x1400
AP_CALL_DUMP = CAVE + 0x800
AP_CALL_PATH = CAVE + 0xA00
AP_ALT_DUMP = CAVE + 0xB00
DEFECT_CALL_DUMP = CAVE + 0xE00
DEFECT_CALL_PATH = CAVE + 0xFA0
HOTPIX_CALL_DUMP = CAVE + 0x800
HOTPIX_CALL_PATH = CAVE + 0xA00
FILTER_CALL_DUMP = CAVE + 0x800
FILTER_CALL_PATH = CAVE + 0xA10
MID_OUTER_HOOK = 0x703389C6
MID_OUTER_HOOK_BYTES = bytes.fromhex("8db424cc020000")
MID_OUTER_DUMP = DEFECT_CALL_DUMP
MID_OUTER_PATH = DEFECT_CALL_PATH
POST_LOAD_DUMP = CAVE + 0x1000
POST_LOAD_PATH = CAVE + 0x1190
OUTER_ENTRY_DUMP = CAVE + 0x1200
OUTER_ENTRY_PATH = CAVE + 0x13F0
CORRECTION_CALL_DUMP = AP_CALL_DUMP
CORRECTION_CALL_PATH = AP_CALL_PATH
CORRECTION_POST_DUMP = CAVE + 0xB00
SOURCE_PATH = os.environ.get("FC_SOURCE_PATH", "C:\\users\\rohan\\Pictures\\Scratchpad\\small4.fff")
SOURCE_BYTES = SOURCE_PATH.encode() + b"\0"
DESTINATION_BYTES = b"C:\\ox_oracle.tif\0"
FILTER_CAPTURE_WIDTH = int(os.environ.get("FC_FILTER_WIDTH", "72"))
FILTER_CAPTURE_HEIGHT = int(os.environ.get("FC_FILTER_HEIGHT", "56"))
FILTER_CAPTURE_BYTES = 2 * FILTER_CAPTURE_WIDTH * FILTER_CAPTURE_HEIGHT
FILTER_HEADER_ONLY = os.environ.get("FC_FILTER_HEADER_ONLY") == "1"
AP_CAPTURE_WIDTH = int(os.environ.get("FC_AP_WIDTH", "72"))
AP_CAPTURE_HEIGHT = int(os.environ.get("FC_AP_HEIGHT", "56"))
AP_CAPTURE_BYTES = 2 * AP_CAPTURE_WIDTH * AP_CAPTURE_HEIGHT
RGB_CAPTURE_WIDTH = int(os.environ.get("FC_RGB_WIDTH", "40"))
RGB_CAPTURE_HEIGHT = int(os.environ.get("FC_RGB_HEIGHT", "24"))
RGB_CAPTURE_BYTES = 6 * RGB_CAPTURE_WIDTH * RGB_CAPTURE_HEIGHT


def marker_bytes(name):
    return f"C:\\{name}\0".encode("utf-16le")


def rel32(source, target):
    return struct.pack("<i", target - (source + 5))


def build_scan_hook(native_f440=False, live_manager=False, native_dispatch=False):
    code = bytearray()
    done_fixups = []
    touch_fixups = []

    def emit(data):
        code.extend(data)

    def call(target):
        call_va = SCAN_CAVE + len(code)
        emit(b"\xE8" + rel32(call_va, target))

    def jump_done(condition=0x84):
        emit(b"\x0F" + bytes([condition]) + b"\x00\x00\x00\x00")
        done_fixups.append(len(code) - 4)

    def touch(path):
        emit(b"\x68" + struct.pack("<I", path))
        emit(b"\xE8\x00\x00\x00\x00")
        touch_fixups.append(len(code) - 4)

    def call_native_f440(manager_load):
        if C519_RENDER_SETTINGS:
            emit(b"\x68\x30\x05\x00\x00")
            call(ALLOCATE)
            emit(b"\x83\xC4\x04\x85\xC0")
            jump_done()
            emit(b"\x89\xC3")
            emit(b"\x81\xEC\x24\x04\x00\x00\x89\xE0")
            emit(b"\xB9" + struct.pack("<I", SOURCE))
            emit(b"\x6A\x00\x6A\x00")
            call(CFILESPEC_CTOR)
            emit(b"\x53")
            call(RAW_IMAGE_CTOR)
            emit(b"\x89\xC3\x89\xD9")
            call(RAW_IMAGE_OPEN)
            emit(b"\x84\xC0")
            jump_done()
            emit(b"\x89\xDE")
            call(RAW_IMAGE_PARSE_SETTINGS)
            emit(b"\x6A\x70")
            call(ALLOCATE)
            emit(b"\x83\xC4\x04\x85\xC0")
            jump_done()
            emit(b"\x89\xC5\x89\xD9")
            call(RAW_IMAGE_CURRENT_SETTING)
            emit(b"\x85\xC0")
            jump_done()
            emit(b"\x55\x89\xC7")
            call(CLONE_IMAGE_SETTING)
            emit(b"\x89\xC5")
            if RGB8_EXPORT:
                # Change only the export clone's serializer depth.
                emit(b"\x8B\x45\x68\x85\xC0")
                jump_done()
                emit(b"\xC7\x80\x70\x09\x00\x00\x00\x00\x00\x00")
        emit(b"\x6A\x01\x6A\x00\x6A\x00")
        emit(b"\x55" if C519_RENDER_SETTINGS else b"\x6A\x00")
        for path in (DESTINATION, SOURCE):
            emit(b"\x81\xEC\x24\x04\x00\x00\x89\xE0")
            emit(b"\xB9" + struct.pack("<I", path))
            emit(b"\x6A\x00\x6A\x00")
            call(CFILESPEC_CTOR)
        emit(b"\x31\xD2")
        emit(manager_load)
        call(SAVE_FROM_3F)
        # SaveFrom3F retains the parsed source/settings owner asynchronously for
        # full-size files.  The isolated oracle process owns it until shutdown.

    emit(SCAN_BYTES)
    emit(b"\x9C\x60")
    emit(b"\x80\x3D\x06\xAC\x99\x70\x01")
    jump_done(0x85)
    touch(ENTRY_MARKER)
    emit(b"\x80\x3D" + struct.pack("<I", GUARD) + b"\x00")
    jump_done(0x85)
    call(GET_MODULE_STATE)
    emit(b"\x8B\x58\x04")
    emit(b"\x85\xDB")
    jump_done()
    touch(APP_MARKER)
    emit(b"\xC6\x05" + struct.pack("<I", GUARD) + b"\x01")

    if live_manager:
        emit(b"\x8B\x35\xA4\xB4\x99\x70\x85\xF6")
        jump_done()
        emit(b"\x8B\xB6\x18\x92\x00\x00\x85\xF6")
        jump_done()
        emit(b"\x8B\x86\xBC\x15\x00\x00\x85\xC0")
        jump_done()
        emit(b"\x8B\x86\x0C\x1A\x00\x00\x85\xC0")
        jump_done()
        emit(b"\x81\x38\xDC\x86\x70\x70")
        jump_done(0x85)
        emit(b"\x89\x35" + struct.pack("<I", MANAGER))
        touch(MANAGER_MARKER)
        if native_dispatch:
            emit(b"\xC6\x05\x06\xAC\x99\x70\x00")
        call_native_f440(b"\x8B\x0D" + struct.pack("<I", MANAGER))
        if native_dispatch:
            # ponytail: restart the boot-suppressed SaveFrom3f worker; remove when Wine boot wake is reliable.
            touch(WORKER_MARKER)
            emit(b"\xA1" + struct.pack("<I", MANAGER))
            emit(b"\x8B\x88\xBC\x15\x00\x00\x85\xC9")
            jump_done()
            emit(b"\x8B\x80\x0C\x1A\x00\x00\x85\xC0")
            jump_done()
            emit(b"\x50")
            call(LAUNCH_TASK)
    else:
        emit(b"\x68\xD0\x0E\x00\x00")
        call(ALLOCATE)
        emit(b"\x83\xC4\x04\x85\xC0")
        jump_done()
        emit(b"\x6A\x00\x50")
        call(OWNER_CTOR)
        emit(b"\x89\x83\x24\x92\x00\x00")
        emit(b"\x85\xC0")
        jump_done()
        touch(OWNER_MARKER)

        emit(b"\x68\x10\x1A\x00\x00")
        call(ALLOCATE)
        emit(b"\x83\xC4\x04\x85\xC0")
        jump_done()
        emit(b"\x89\xC6")
        touch(ALLOC_MARKER)
        if native_f440:
            emit(b"\x8B\xBB\x04\x05\x00\x00\x85\xFF")
            jump_done()
        else:
            call(GET_SINGLETON)
            emit(b"\x85\xC0")
            jump_done()
            emit(b"\x89\xC7")
        touch(SINGLETON_MARKER)

        emit(b"\x53")
        # ponytail: boot-only arg4 crashes when reconstructed at runtime; keep the tested zero path.
        emit(b"\x6A\x00")
        emit(b"\x57")
        emit(b"\xFF\xB3\x70\x91\x00\x00")
        emit(b"\x8B\x93\xF0\x91\x00\x00")
        emit(b"\x8B\x8B\x24\x92\x00\x00")
        emit(b"\x56")
        if native_dispatch:
            emit(b"\xC6\x05\x06\xAC\x99\x70\x00")
        call(MANAGER_CTOR)
        emit(b"\xA3" + struct.pack("<I", MANAGER))
        emit(b"\x89\x83\x18\x92\x00\x00")
        emit(b"\x85\xC0")
        jump_done()
        touch(MANAGER_MARKER)
        if native_f440:
            call_native_f440(b"\x8B\x0D" + struct.pack("<I", MANAGER))
        else:
            emit(b"\x68\x6C\x04\x00\x00")
            call(ALLOCATE)
            emit(b"\x83\xC4\x04\x85\xC0")
            jump_done()
            emit(b"\x89\xC6")
            emit(b"\x6A\x00" * 6)
            for path in (DESTINATION, SOURCE):
                emit(b"\x81\xEC\x24\x04\x00\x00\x89\xE0")
                emit(b"\xB9" + struct.pack("<I", path))
                emit(b"\x6A\x00\x6A\x00")
                call(CFILESPEC_CTOR)
            call(CONTEXT_FACTORY)
            emit(b"\x85\xC0")
            jump_done()
            emit(b"\x66\xC7\x80\x64\x04\x00\x00\x01\x00")
            emit(b"\x68" + struct.pack("<I", DESTINATION))
            emit(b"\xFF\x35" + struct.pack("<I", MANAGER))
            emit(b"\x89\xC1")
            call(SCHEDULE_CONTEXT)
    touch(RETURN_MARKER)

    done = len(code)
    emit(b"\x61\x9D")
    jump_va = SCAN_CAVE + len(code)
    emit(b"\xE9" + rel32(jump_va, SCAN_RETURN))
    touch_routine = len(code)
    emit(b"\x8B\x44\x24\x04")
    emit(b"\x6A\x00\x68\x80\x00\x00\x00\x6A\x02\x6A\x00\x6A\x03")
    emit(b"\x68\x00\x00\x00\x40\x50")
    emit(b"\xFF\x15" + struct.pack("<I", IAT_CREATE_FILE_W))
    emit(b"\x50\xFF\x15" + struct.pack("<I", IAT_CLOSE_HANDLE))
    emit(b"\xC2\x04\x00")
    for offset in done_fixups:
        instruction_end = SCAN_CAVE + offset + 4
        code[offset:offset + 4] = struct.pack("<i", SCAN_CAVE + done - instruction_end)
    for offset in touch_fixups:
        instruction_end = SCAN_CAVE + offset + 4
        code[offset:offset + 4] = struct.pack("<i", SCAN_CAVE + touch_routine - instruction_end)
    assert len(code) <= SOURCE - SCAN_CAVE
    assert len(SOURCE_BYTES) <= DESTINATION - SOURCE
    return bytes(code), SCAN_CAVE + touch_routine


def build_trace_stub(address, original, marker, touch_routine):
    code = bytearray()
    code += b"\xE8" + rel32(address, original)
    code += b"\x9C\x60\x68" + struct.pack("<I", marker)
    call_va = address + len(code)
    code += b"\xE8" + rel32(call_va, touch_routine)
    code += b"\x61\x9D\xC3"
    return bytes(code)


def build_trace_convert_stub(address, original, marker, touch_routine):
    code = bytearray(b"\xFF\x74\x24\x08\xFF\x74\x24\x08")
    code += b"\xE8" + rel32(address + len(code), original)
    code += b"\x9C\x60\x68" + struct.pack("<I", marker)
    code += b"\xE8" + rel32(address + len(code), touch_routine)
    code += b"\x61\x9D\xC2\x08\x00"
    return bytes(code)


def build_strip_size_stub():
    code = bytearray(b"\xE8" + rel32(STRIP_SIZE_STUB, 0x702E41A0))
    code += b"\xC7\x45\x08\x80\x16\x00\x00\xC3"
    return bytes(code)


def build_strip_count_stub(touch_routine):
    """Record the native strip count, then exit before allocation and copy."""
    code = bytearray(b"\xE8" + rel32(STRIP_COUNT_STUB, 0x702E41A0))
    code += b"\x9C\x60\x8B\x55\x08\xB9\x08\x00\x00\x00"
    code += b"\xBF" + struct.pack("<I", STRIP_COUNT_PATH + 8)
    loop = STRIP_COUNT_STUB + len(code)
    code += b"\xC1\xC2\x04\x89\xD0\x83\xE0\x0F\x8A\x80"
    code += struct.pack("<I", STRIP_COUNT_HEX_TABLE)
    code += b"\x88\x07\xC6\x47\x01\x00\x83\xC7\x02\x49\x75"
    code += struct.pack("<b", loop - (STRIP_COUNT_STUB + len(code) + 1))
    code += b"\x68" + struct.pack("<I", STRIP_COUNT_PATH)
    code += b"\xE8" + rel32(STRIP_COUNT_STUB + len(code), touch_routine)
    code += b"\x61\x9D\xC7\x45\x08\x00\x00\x00\x00\xC3"
    return bytes(code)


def build_full_source_staging_stub():
    """Push raw width × height × RGB8 while preserving the replaced instruction's context."""
    code = bytearray(b"\x9c\x60\x8b\x8b\x7c\x04\x00\x00")
    code += b"\x0f\xaf\x8b\x80\x04\x00\x00\x8d\x0c\x49\x89\x4c\x24\xfc"
    code += b"\x61\x9d\xff\x74\x24\xd8"
    code += b"\xe9" + rel32(FULL_SOURCE_STAGING_STUB + len(code), PIXEL_BUFFER_SIZE + 5)
    return bytes(code)


def build_full_source_cache_stub():
    """Push the cache header plus raw width × height × RGB8 without changing context."""
    code = bytearray(b"\x9c\x60\x8b\x8e\x7c\x04\x00\x00")
    code += b"\x0f\xaf\x8e\x80\x04\x00\x00\x8d\x0c\x49\x83\xc1\x04\x89\x4c\x24\xfc"
    code += b"\x61\x9d\xff\x74\x24\xd8"
    code += b"\xe9" + rel32(FULL_SOURCE_CACHE_STUB + len(code), CACHE_BUFFER_SIZE + 5)
    return bytes(code)


def build_pipeline_dump():
    code = bytearray(b"\xFF\x74\x24\x08\xFF\x74\x24\x08")
    code += b"\xE8" + rel32(PIPELINE_DUMP + len(code), 0x702D7500)
    code += b"\x9C\x60"
    code += b"\x6A\x00\x68\x80\x00\x00\x00\x6A\x02\x6A\x00\x6A\x00"
    code += b"\x68\x00\x00\x00\x40\x68" + struct.pack("<I", PIPELINE_DUMP_PATH)
    code += b"\xFF\x15" + struct.pack("<I", IAT_CREATE_FILE_W)
    code += b"\x83\xF8\xFF\x74\x00"
    failure_fixup = len(code) - 1
    code += b"\x83\xEC\x04\x89\xE7"
    code += b"\x8B\x74\x24\x30\x8B\x6C\x24\x2C"
    for source, size in ((b"\x56", 0x300), (b"\x55", 0x1244)):
        code += b"\x6A\x00\x57\x68" + struct.pack("<I", size) + source + b"\x53"
        code += b"\xFF\x15" + struct.pack("<I", IAT_WRITE_FILE)
    # Append the copied RGB8 render input.  At this call site the enclosing
    # converter keeps it at stack +0x50 and its dimensions in EBX/stack +0x1c.
    code += b"\x8B\xB4\x24\x84\x00\x00\x00"
    code += b"\x8B\x4C\x24\x14\x8B\x01\x8B\x54\x24\x50\x8B\x12\x0F\xAF\xC2\x8D\x2C\x40"
    code += b"\x6A\x00\x57\x55\x56\x53"
    code += b"\xFF\x15" + struct.pack("<I", IAT_WRITE_FILE)
    code += b"\x53\xFF\x15" + struct.pack("<I", IAT_CLOSE_HANDLE) + b"\x83\xC4\x04"
    failure = len(code)
    code[failure_fixup] = failure - (failure_fixup + 1)
    code += b"\x61\x9D\xC2\x08\x00"
    return bytes(code)


def build_converter_dump():
    code = bytearray()
    for _ in range(5):
        code += b"\xFF\x74\x24\x14"
    code += b"\xE8" + rel32(CONVERTER_DUMP + len(code), 0x7033EEB0)
    code += b"\x9C\x60"
    code += b"\x6A\x00\x68\x80\x00\x00\x00\x6A\x02\x6A\x00\x6A\x00"
    code += b"\x68\x00\x00\x00\x40\x68" + struct.pack("<I", CONVERTER_DUMP_PATH)
    code += b"\xFF\x15" + struct.pack("<I", IAT_CREATE_FILE_W)
    code += b"\x83\xF8\xFF\x74\x00"
    failure_fixup = len(code) - 1
    code += b"\x89\xC3\x83\xEC\x04\x89\xE7"
    code += b"\x8B\x74\x24\x04\x8B\x44\x24\x30\x8B\x00"
    code += b"\x8B\x54\x24\x34\x0F\xAF\x02\x8D\x2C\x40"
    code += b"\x6A\x00\x57\x55\x56\x53"
    code += b"\xFF\x15" + struct.pack("<I", IAT_WRITE_FILE)
    code += b"\x53\xFF\x15" + struct.pack("<I", IAT_CLOSE_HANDLE) + b"\x83\xC4\x04"
    failure = len(code)
    code[failure_fixup] = failure - (failure_fixup + 1)
    code += b"\x61\x9D\xC2\x14\x00"
    return bytes(code)


def build_mosaic_dump():
    code = bytearray(b"\x9C\x60")
    code += b"\x6A\x00\x68\x80\x00\x00\x00\x6A\x02\x6A\x00\x6A\x00"
    code += b"\x68\x00\x00\x00\x40\x68" + struct.pack("<I", MOSAIC_DUMP_PATH)
    code += b"\xFF\x15" + struct.pack("<I", IAT_CREATE_FILE_W)
    code += b"\x83\xF8\xFF\x74\x00"
    failure_fixup = len(code) - 1
    code += b"\x89\xC3\x83\xEC\x04\x89\xE7"
    code += b"\x8B\x74\x24\x14"
    code += b"\x6A\x00\x57\x68\x00\x01\x00\x00\x56\x53"
    code += b"\xFF\x15" + struct.pack("<I", IAT_WRITE_FILE)
    code += b"\x8B\x2E"
    code += b"\x8B\x46\x40\x2B\x46\x38\x8B\x56\x44\x2B\x56\x3C"
    code += b"\x0F\xAF\xC2\x01\xC0\x89\xC6"
    code += b"\x6A\x00\x57\x56\x55\x53"
    code += b"\xFF\x15" + struct.pack("<I", IAT_WRITE_FILE)
    code += b"\x53\xFF\x15" + struct.pack("<I", IAT_CLOSE_HANDLE) + b"\x83\xC4\x04"
    failure = len(code)
    code[failure_fixup] = failure - (failure_fixup + 1)
    code += b"\x61\x9D"
    # Keep the caller's complete 0x70-byte frame and replace only its return
    # address, so the post-call dump cannot perturb CGradient's ABI.
    post = MOSAIC_DUMP + len(code) + 11
    code += b"\x58\x68" + struct.pack("<I", post)
    code += b"\xE9" + rel32(MOSAIC_DUMP + len(code), 0x702EDE60)
    assert MOSAIC_DUMP + len(code) == post
    code += b"\x9C\x60"
    code += b"\x8B\x74\x24\x04\x8B\x6C\x24\x10"
    code += b"\x8B\x45\x28\x2B\x45\x20\x8B\x55\x2C\x2B\x55\x24"
    code += b"\x0F\xAF\xC2\x8D\x04\x40\x03\xC0\x8B\xE8"
    code += b"\x6A\x00\x68\x80\x00\x00\x00\x6A\x02\x6A\x00\x6A\x00"
    code += b"\x68\x00\x00\x00\x40\x68" + struct.pack("<I", DEMOSAIC_POST_PATH)
    code += b"\xFF\x15" + struct.pack("<I", IAT_CREATE_FILE_W)
    code += b"\x83\xF8\xFF\x74\x00"
    post_failure_fixup = len(code) - 1
    code += b"\x89\xC3\x83\xEC\x04\x89\xE7"
    code += b"\x6A\x00\x57\x55\x56\x53"
    code += b"\xFF\x15" + struct.pack("<I", IAT_WRITE_FILE)
    code += b"\x53\xFF\x15" + struct.pack("<I", IAT_CLOSE_HANDLE) + b"\x83\xC4\x04"
    post_failure = len(code)
    code[post_failure_fixup] = post_failure - (post_failure_fixup + 1)
    code += b"\x61\x9D"
    code += b"\xE9" + rel32(MOSAIC_DUMP + len(code), DEMOSAIC_CALL + 5)
    return bytes(code)


def build_raw_load_dump():
    code = bytearray(b"\x51\x50")
    code += b"\xE8" + rel32(RAW_LOAD_DUMP + len(code), 0x702E5F60)
    code += b"\x9C\x60"
    code += b"\x8B\x74\x24\x28\x8B\x54\x24\x24"
    code += b"\x6A\x00\x68\x80\x00\x00\x00\x6A\x02\x6A\x00\x6A\x00"
    code += b"\x68\x00\x00\x00\x40\x68" + struct.pack("<I", RAW_LOAD_DUMP_PATH)
    code += b"\xFF\x15" + struct.pack("<I", IAT_CREATE_FILE_W)
    code += b"\x83\xF8\xFF\x74\x00"
    create_failure_fixup = len(code) - 1
    code += b"\x89\xC3\x83\xEC\x04\x89\xE7"
    code += b"\x8B\x54\x24\x28"
    code += b"\x6A\x00\x57\x52\x56\x53"
    code += b"\xFF\x15" + struct.pack("<I", IAT_WRITE_FILE)
    code += b"\x53\xFF\x15" + struct.pack("<I", IAT_CLOSE_HANDLE) + b"\x83\xC4\x04"
    create_failure = len(code)
    code[create_failure_fixup] = create_failure - (create_failure_fixup + 1)
    code += b"\x61\x9D"
    code += b"\x83\xC4\x08\xC3"
    return bytes(code)


def build_raw_link_dump():
    """Append descriptor-sized post-swap loader buffers with their pointers."""
    code = bytearray(b"\x51\x50")
    code += b"\xE8" + rel32(RAW_LINK_DUMP + len(code), 0x702E5F60)
    code += b"\x9C\x60\x81\x7C\x24\x24\x80\x1F\x00\x00"
    skip = [_near_jcc(code, 0x85)]
    code += b"\x8B\x74\x24\x28\x85\xF6"
    skip.append(_near_jcc(code, 0x84))
    code += b"\x6A\x00\x68\x80\x00\x00\x00\x6A\x04\x6A\x00\x6A\x00\x6A\x04"
    code += b"\x68" + struct.pack("<I", RAW_LINK_PATH)
    code += b"\xFF\x15" + struct.pack("<I", IAT_CREATE_FILE_W)
    code += b"\x83\xF8\xFF"
    skip.append(_near_jcc(code, 0x84))
    code += b"\x89\xC3\x83\xEC\x10\x89\x3C\x24"
    code += b"\xC7\x44\x24\x04RAWO\x89\x74\x24\x08"
    code += b"\x8B\x44\x24\x34\x89\x44\x24\x0C\x8D\x54\x24\x04\x89\xE7"
    for source, size in ((b"\x52", 12), (b"\x56", 0x1F80)):
        code += b"\x6A\x00\x57\x68" + struct.pack("<I", size) + source + b"\x53"
        code += b"\xFF\x15" + struct.pack("<I", IAT_WRITE_FILE)
    code += b"\x53\xFF\x15" + struct.pack("<I", IAT_CLOSE_HANDLE) + b"\x83\xC4\x10"
    _patch_near(code, skip, len(code))
    code += b"\x61\x9D\x83\xC4\x08\xC3"
    return bytes(code)


def build_pipeline_rgb16_dump():
    code = bytearray(b"\x9C\x60")
    code += b"\x81\x7C\x24\x30\x40\x0B\x00\x00\x75\x00"
    count_mismatch_fixup = len(code) - 1
    code += b"\x8B\x74\x24\x2C\x8B\x6C\x24\x30\x01\xED"
    code += b"\x6A\x00\x68\x80\x00\x00\x00\x6A\x02\x6A\x00\x6A\x00"
    code += b"\x68\x00\x00\x00\x40\x68" + struct.pack("<I", PIPELINE_RGB16_DUMP_PATH)
    code += b"\xFF\x15" + struct.pack("<I", IAT_CREATE_FILE_W)
    code += b"\x83\xF8\xFF\x74\x00"
    failure_fixup = len(code) - 1
    code += b"\x89\xC3\x83\xEC\x04\x89\xE7\x8D\x44\x24\x28"
    code += b"\x6A\x00\x57\x6A\x04\x50\x53"
    code += b"\xFF\x15" + struct.pack("<I", IAT_WRITE_FILE)
    code += b"\x6A\x00\x57\x55\x56\x53"
    code += b"\xFF\x15" + struct.pack("<I", IAT_WRITE_FILE)
    code += b"\x53\xFF\x15" + struct.pack("<I", IAT_CLOSE_HANDLE) + b"\x83\xC4\x04"
    done = len(code)
    code[count_mismatch_fixup] = done - (count_mismatch_fixup + 1)
    code[failure_fixup] = done - (failure_fixup + 1)
    code += b"\x61\x9D" + PIPELINE_RGB16_BYTES
    code += b"\xE9" + rel32(
        PIPELINE_RGB16_DUMP + len(code), PIPELINE_RGB16_HOOK + len(PIPELINE_RGB16_BYTES)
    )
    return bytes(code)


def build_final_rgb8_dump():
    # Capture the immediate RGB16 input to the final value >> 6 loop.
    code = bytearray(b"\x9C\x60\x89\xFE\x6A\x00\x68\x80\x00\x00\x00\x6A\x02\x6A\x00\x6A\x00")
    code += b"\x68\x00\x00\x00\x40\x68" + struct.pack("<I", FINAL_RGB8_DUMP_PATH)
    code += b"\xFF\x15" + struct.pack("<I", IAT_CREATE_FILE_W)
    code += b"\x83\xF8\xFF\x74\x00"
    failure_fixup = len(code) - 1
    code += b"\x89\xC3\x83\xEC\x04\x89\xE7"
    code += b"\x6A\x00\x57\x68\xF0\x00\x00\x00\x56\x53"
    code += b"\xFF\x15" + struct.pack("<I", IAT_WRITE_FILE)
    code += b"\x53\xFF\x15" + struct.pack("<I", IAT_CLOSE_HANDLE) + b"\x83\xC4\x04"
    done = len(code)
    code[failure_fixup] = done - (failure_fixup + 1)
    code += b"\x61\x9D" + FINAL_RGB8_HOOK_BYTES
    code += b"\xE9" + rel32(FINAL_RGB8_DUMP + len(code), FINAL_RGB8_HOOK + 5)
    return bytes(code)


def build_row_stage_dump(routine, path, hook, original, source_offset=0x28, size=0xF0):
    """Capture data from the active 40-pixel row adapter."""
    code = bytearray(b"\x9C\x60\x83\x7F\x2C\x28\x75\x00")
    width_mismatch_fixup = len(code) - 1
    code += b"\x8B\x77" + bytes((source_offset,))
    code += b"\x6A\x00\x68\x80\x00\x00\x00\x6A\x02\x6A\x00\x6A\x00"
    code += b"\x68\x00\x00\x00\x40\x68" + struct.pack("<I", path)
    code += b"\xFF\x15" + struct.pack("<I", IAT_CREATE_FILE_W)
    code += b"\x83\xF8\xFF\x74\x00"
    failure_fixup = len(code) - 1
    code += b"\x89\xC3\x83\xEC\x04\x89\xE7"
    code += b"\x6A\x00\x57\x68" + struct.pack("<I", size) + b"\x56\x53"
    code += b"\xFF\x15" + struct.pack("<I", IAT_WRITE_FILE)
    code += b"\x53\xFF\x15" + struct.pack("<I", IAT_CLOSE_HANDLE) + b"\x83\xC4\x04"
    done = len(code)
    code[width_mismatch_fixup] = done - (width_mismatch_fixup + 1)
    code[failure_fixup] = done - (failure_fixup + 1)
    code += b"\x61\x9D" + original
    code += b"\xE9" + rel32(routine + len(code), hook + len(original))
    return bytes(code)


def build_row_provider_object_dump():
    code = bytearray(b"\x9C\x60\x83\x7F\x2C\x28\x75\x00")
    width_mismatch_fixup = len(code) - 1
    code += b"\x8B\x77\x0C\x8B\x76\x58\x85\xF6\x74\x00"
    no_provider_fixup = len(code) - 1
    code += b"\x6A\x00\x68\x80\x00\x00\x00\x6A\x02\x6A\x00\x6A\x00"
    code += b"\x68\x00\x00\x00\x40\x68" + struct.pack("<I", ROW_PROVIDER_OBJECT_DUMP_PATH)
    code += b"\xFF\x15" + struct.pack("<I", IAT_CREATE_FILE_W)
    code += b"\x83\xF8\xFF\x74\x00"
    failure_fixup = len(code) - 1
    code += b"\x89\xC3\x83\xEC\x04\x89\xE7"
    code += b"\x6A\x00\x57\x68\x00\x01\x00\x00\x56\x53"
    code += b"\xFF\x15" + struct.pack("<I", IAT_WRITE_FILE)
    code += b"\x53\xFF\x15" + struct.pack("<I", IAT_CLOSE_HANDLE) + b"\x83\xC4\x04"
    done = len(code)
    for fixup in (width_mismatch_fixup, no_provider_fixup, failure_fixup):
        code[fixup] = done - (fixup + 1)
    code += b"\x61\x9D"
    call_va = ROW_PROVIDER_OBJECT_DUMP + len(code)
    code += b"\xE8" + rel32(call_va, 0x702DCD60)
    code += b"\xE9" + rel32(
        ROW_PROVIDER_OBJECT_DUMP + len(code), ROW_PROVIDER_OBJECT_HOOK + len(ROW_PROVIDER_OBJECT_HOOK_BYTES)
    )
    return bytes(code)


def build_row_caller_dump():
    code = bytearray(b"\x9C\x60\x8D\x74\x24\x24")
    code += b"\x6A\x00\x68\x80\x00\x00\x00\x6A\x02\x6A\x00\x6A\x00"
    code += b"\x68\x00\x00\x00\x40\x68" + struct.pack("<I", ROW_CALLER_DUMP_PATH)
    code += b"\xFF\x15" + struct.pack("<I", IAT_CREATE_FILE_W)
    code += b"\x83\xF8\xFF\x74\x00"
    failure_fixup = len(code) - 1
    code += b"\x89\xC3\x83\xEC\x04\x89\xE7"
    code += b"\x6A\x00\x57\x6A\x08\x56\x53"
    code += b"\xFF\x15" + struct.pack("<I", IAT_WRITE_FILE)
    code += b"\x53\xFF\x15" + struct.pack("<I", IAT_CLOSE_HANDLE) + b"\x83\xC4\x04"
    done = len(code)
    code[failure_fixup] = done - (failure_fixup + 1)
    code += b"\x61\x9D" + ROW_CALLER_HOOK_BYTES
    code += b"\xE9" + rel32(
        ROW_CALLER_DUMP + len(code), ROW_CALLER_HOOK + len(ROW_CALLER_HOOK_BYTES)
    )
    return bytes(code)


def build_line_target_dump():
    """Dump return,row,owner,producer,vptr,target,width before RGB8 production."""
    code = bytearray(b"\x9C\x60\x83\xEC\x1C")
    # Stack after the 28-byte local record: return/+0x40, row/+0x44,
    # and saved entry ECX (CRGBLineHandler)/+0x34.
    code += b"\x8B\x44\x24\x40\x89\x04\x24"
    code += b"\x8B\x44\x24\x44\x89\x44\x24\x04"
    code += b"\x8B\x4C\x24\x34\x8B\x41\x04\x89\x44\x24\x08"
    code += b"\x8B\x40\x04\x89\x44\x24\x0C"
    code += b"\x8B\x10\x89\x54\x24\x10"
    code += b"\x8B\x52\x10\x89\x54\x24\x14"
    code += b"\x8B\x41\x0C\x89\x44\x24\x18"
    code += b"\x6A\x00\x68\x80\x00\x00\x00\x6A\x02\x6A\x00\x6A\x00"
    code += b"\x68\x00\x00\x00\x40\x68" + struct.pack("<I", LINE_TARGET_DUMP_PATH)
    code += b"\xFF\x15" + struct.pack("<I", IAT_CREATE_FILE_W)
    code += b"\x83\xF8\xFF\x74\x00"
    failure_fixup = len(code) - 1
    code += b"\x89\xC3\x83\xEC\x04\x89\xE7\x8D\x44\x24\x04"
    code += b"\x6A\x00\x57\x6A\x1C\x50\x53"
    code += b"\xFF\x15" + struct.pack("<I", IAT_WRITE_FILE)
    code += b"\x53\xFF\x15" + struct.pack("<I", IAT_CLOSE_HANDLE) + b"\x83\xC4\x04"
    done = len(code)
    code[failure_fixup] = done - (failure_fixup + 1)
    code += b"\x83\xC4\x1C\x61\x9D" + LINE_TARGET_HOOK_BYTES
    code += b"\xE9" + rel32(LINE_TARGET_DUMP + len(code), LINE_TARGET_HOOK + len(LINE_TARGET_HOOK_BYTES))
    return bytes(code)


def build_source_row_dump():
    """Capture one source RGB16 row, its producer, and the upstream object."""
    code = bytearray(b"\x9C\x60\x83\x7C\x24\x58\x28\x75\x00")
    width_mismatch_fixup = len(code) - 1
    code += b"\x89\xFE\x8B\x6C\x24\x10\x8B\x6D\x28"
    code += b"\x6A\x00\x68\x80\x00\x00\x00\x6A\x02\x6A\x00\x6A\x00"
    code += b"\x68\x00\x00\x00\x40\x68" + struct.pack("<I", SOURCE_ROW_DUMP_PATH)
    code += b"\xFF\x15" + struct.pack("<I", IAT_CREATE_FILE_W)
    code += b"\x83\xF8\xFF\x74\x00"
    failure_fixup = len(code) - 1
    code += b"\x89\xC3\x83\xEC\x04\x89\xE7"
    for source, size in ((b"\x56", 0xF0), (b"\x55", 0x600)):
        code += b"\x6A\x00\x57\x68" + struct.pack("<I", size) + source + b"\x53"
        code += b"\xFF\x15" + struct.pack("<I", IAT_WRITE_FILE)
    code += b"\x8B\xAD\xA8\x04\x00\x00"
    code += b"\x6A\x00\x57\x68\x00\x06\x00\x00\x55\x53"
    code += b"\xFF\x15" + struct.pack("<I", IAT_WRITE_FILE)
    code += b"\x53\xFF\x15" + struct.pack("<I", IAT_CLOSE_HANDLE) + b"\x83\xC4\x04"
    done = len(code)
    for fixup in (width_mismatch_fixup, failure_fixup):
        code[fixup] = done - (fixup + 1)
    code += b"\x61\x9D\x57"
    code += b"\xE8" + rel32(SOURCE_ROW_DUMP + len(code), 0x702F3E80)
    code += b"\xE9" + rel32(SOURCE_ROW_DUMP + len(code), SOURCE_ROW_HOOK + len(SOURCE_ROW_HOOK_BYTES))
    return bytes(code)


def build_saturation_state_dump():
    """Append selected C519 color controls, derived coefficients, and output rows."""
    code = bytearray(b"\x9C\x60\x83\x7F\x2C\x28")
    skip = [_near_jcc(code, 0x85)]
    code += b"\x8B\x77\x08\x85\xF6"
    skip.append(_near_jcc(code, 0x84))

    code += b"\x8B\x6F\x28"
    code += b"\x6A\x00\x68\x80\x00\x00\x00\x6A\x04\x6A\x00\x6A\x00"
    code += b"\x68\x04\x00\x00\x00\x68" + struct.pack("<I", SATURATION_STATE_DUMP_PATH)
    code += b"\xFF\x15" + struct.pack("<I", IAT_CREATE_FILE_W)
    code += b"\x83\xF8\xFF"
    skip.append(_near_jcc(code, 0x84))
    code += b"\x89\xC3\x83\xEC\x04\x89\xE7"
    for setup, source, size in (
        (b"\x8D\x86\x80\x00\x00\x00", b"\x50", 0x10),
        (b"\x8D\x86\xB4\x04\x00\x00", b"\x50", 0x4A),
        (b"\x8D\x86\x76\x09\x00\x00", b"\x50", 0x24),
        (b"", b"\x55", 0xF0),
    ):
        code += setup
        code += b"\x6A\x00\x57\x68" + struct.pack("<I", size) + source + b"\x53"
        code += b"\xFF\x15" + struct.pack("<I", IAT_WRITE_FILE)
    code += b"\x53\xFF\x15" + struct.pack("<I", IAT_CLOSE_HANDLE) + b"\x83\xC4\x04"
    done = len(code)
    _patch_near(code, skip, done)
    code += b"\x61\x9D" + SATURATION_STATE_HOOK_BYTES
    code += b"\xE9" + rel32(
        SATURATION_STATE_DUMP + len(code),
        SATURATION_STATE_HOOK + len(SATURATION_STATE_HOOK_BYTES),
    )
    return bytes(code)


def build_lightness_state_dump():
    """Append Lightness config plus pre/post rows around 0x702D4720."""
    code = bytearray(b"\x9C\x60\x83\x7F\x2C\x28")
    pre_skip = [_near_jcc(code, 0x85)]
    code += b"\x8B\x77\x28\xBF" + struct.pack("<I", LIGHTNESS_STATE_PRE_ROW)
    code += b"\xB9\x3C\x00\x00\x00\xF3\xA5"
    _patch_near(code, pre_skip, len(code))
    code += b"\x61\x9D"
    code += b"\xE8" + rel32(LIGHTNESS_STATE_DUMP + len(code), 0x702D4720)

    code += b"\x9C\x60\x83\x7F\x2C\x28"
    skip = [_near_jcc(code, 0x85)]
    code += b"\x8B\x77\x08\x85\xF6"
    skip.append(_near_jcc(code, 0x84))

    code += b"\x8B\x6F\x28"
    code += b"\x6A\x00\x68\x80\x00\x00\x00\x6A\x04\x6A\x00\x6A\x00"
    code += b"\x68\x04\x00\x00\x00\x68" + struct.pack("<I", LIGHTNESS_STATE_DUMP_PATH)
    code += b"\xFF\x15" + struct.pack("<I", IAT_CREATE_FILE_W)
    code += b"\x83\xF8\xFF"
    skip.append(_near_jcc(code, 0x84))
    code += b"\x89\xC3\x83\xEC\x04\x89\xE7"
    for setup, source, size in (
        (b"\x8D\x86\x80\x00\x00\x00", b"\x50", 0x10),
        (b"\x8D\x86\x60\x09\x00\x00", b"\x50", 0x20),
        (b"\x8D\x86\x00\x12\x00\x00", b"\x50", 0x20),
        (b"", b"\x68" + struct.pack("<I", LIGHTNESS_STATE_PRE_ROW), 0xF0),
        (b"", b"\x55", 0xF0),
    ):
        code += setup
        code += b"\x6A\x00\x57\x68" + struct.pack("<I", size) + source + b"\x53"
        code += b"\xFF\x15" + struct.pack("<I", IAT_WRITE_FILE)
    code += b"\x53\xFF\x15" + struct.pack("<I", IAT_CLOSE_HANDLE) + b"\x83\xC4\x04"
    _patch_near(code, skip, len(code))
    code += b"\x61\x9D"
    code += b"\xE9" + rel32(
        LIGHTNESS_STATE_DUMP + len(code),
        LIGHTNESS_STATE_HOOK + len(LIGHTNESS_STATE_HOOK_BYTES),
    )
    return bytes(code)


def _near_jcc(code, opcode):
    code += b"\x0F" + bytes((opcode,)) + b"\x00\x00\x00\x00"
    return len(code) - 4


def _patch_near(code, fixups, target):
    for fixup in fixups:
        struct.pack_into("<i", code, fixup, target - (fixup + 4))


def build_ap_call_dump(base, before_magic, after_magic, metadata_only=False):
    """Append the configured CB80 input and output from one invocation."""
    code = bytearray()

    def snapshot(magic):
        code.extend(b"\x9C\x60\x8B\x74\x24\x28\x85\xF6")
        skip = [_near_jcc(code, 0x84)]
        code.extend(b"\x8B\x2E\x85\xED")
        skip.append(_near_jcc(code, 0x84))
        if not metadata_only:
            for offset, value in (
                (0x08, AP_CAPTURE_WIDTH),
                (0x0C, AP_CAPTURE_HEIGHT),
                (0x18, 2 * AP_CAPTURE_WIDTH),
            ):
                code.extend(b"\x81\x7D" + bytes((offset,)) + struct.pack("<I", value))
                skip.append(_near_jcc(code, 0x85))
        code.extend(b"\x6A\x00\x68\x80\x00\x00\x00\x6A\x04\x6A\x00\x6A\x00\x6A\x04")
        code.extend(b"\x68" + struct.pack("<I", AP_CALL_PATH))
        code.extend(b"\xFF\x15" + struct.pack("<I", IAT_CREATE_FILE_W))
        code.extend(b"\x83\xF8\xFF")
        skip.append(_near_jcc(code, 0x84))
        code.extend(b"\x89\xC3\x83\xEC\x0C\x89\x3C\x24")
        code.extend(b"\xC7\x44\x24\x04" + magic + b"\x89\x74\x24\x08")
        code.extend(b"\x8D\x54\x24\x04\x89\xE7")
        for source, size in ((b"\x52", 8), (b"\x55", 0x30)):
            code.extend(b"\x6A\x00\x57\x68" + struct.pack("<I", size) + source + b"\x53")
            code.extend(b"\xFF\x15" + struct.pack("<I", IAT_WRITE_FILE))
        if not metadata_only:
            code.extend(b"\x8B\x55\x04\x6A\x00\x57\x68" + struct.pack("<I", AP_CAPTURE_BYTES) + b"\x52\x53")
            code.extend(b"\xFF\x15" + struct.pack("<I", IAT_WRITE_FILE))
        code.extend(b"\x53\xFF\x15" + struct.pack("<I", IAT_CLOSE_HANDLE) + b"\x83\xC4\x0C")
        _patch_near(code, skip, len(code))
        code.extend(b"\x61\x9D")

    snapshot(before_magic)
    code.extend(b"\xFF\x74\x24\x04")
    code.extend(b"\xE8" + rel32(base + len(code), 0x7057CB80))
    snapshot(after_magic)
    code.extend(b"\xC2\x04\x00")
    return bytes(code)


def build_defect_call_dump():
    """Append the exact loader buffer before and after its defect-map call."""
    code = bytearray()

    def snapshot(magic):
        code.extend(b"\x9C\x60\x8B\x74\x24\x28\x85\xF6")
        skip = [_near_jcc(code, 0x84)]
        code.extend(b"\x8B\x2E\x85\xED")
        skip.append(_near_jcc(code, 0x84))
        code.extend(b"\x6A\x00\x68\x80\x00\x00\x00\x6A\x04\x6A\x00\x6A\x00\x6A\x04")
        code.extend(b"\x68" + struct.pack("<I", DEFECT_CALL_PATH))
        code.extend(b"\xFF\x15" + struct.pack("<I", IAT_CREATE_FILE_W))
        code.extend(b"\x83\xF8\xFF")
        skip.append(_near_jcc(code, 0x84))
        code.extend(b"\x89\xC3\x83\xEC\x0C\x89\x3C\x24")
        code.extend(b"\xC7\x44\x24\x04" + magic + b"\x89\x74\x24\x08")
        code.extend(b"\x8D\x54\x24\x04\x89\xE7")
        for source, size in ((b"\x52", 8), (b"\x56", 0xA0), (b"\x55", 0x1F80)):
            code.extend(b"\x6A\x00\x57\x68" + struct.pack("<I", size) + source + b"\x53")
            code.extend(b"\xFF\x15" + struct.pack("<I", IAT_WRITE_FILE))
        code.extend(b"\x53\xFF\x15" + struct.pack("<I", IAT_CLOSE_HANDLE) + b"\x83\xC4\x0C")
        _patch_near(code, skip, len(code))
        code.extend(b"\x61\x9D")

    snapshot(b"DFPR")
    code.extend(b"\xFF\x74\x24\x04")
    code.extend(b"\xE8" + rel32(DEFECT_CALL_DUMP + len(code), 0x7033D2A0))
    snapshot(b"DFPO")
    code.extend(b"\xC2\x04\x00")
    return bytes(code)


def build_hotpix_call_dump():
    """Append the outer state plus exact 0x70562740 input and output."""
    code = bytearray(b"\x56\x57\x8B\xFE\x8B\xF1")

    def snapshot(magic):
        code.extend(b"\x9C\x60\x8B\x74\x24\x04\x85\xF6")
        skip = [_near_jcc(code, 0x84)]
        code.extend(b"\x8B\xAE\xD0\x00\x00\x00\x85\xED")
        skip.append(_near_jcc(code, 0x84))
        for offset, value in ((0x08, 72), (0x0C, 56), (0x18, 144)):
            code.extend(b"\x81\x7D" + bytes((offset,)) + struct.pack("<I", value))
            skip.append(_near_jcc(code, 0x85))
        code.extend(b"\x6A\x00\x68\x80\x00\x00\x00\x6A\x04\x6A\x00\x6A\x00\x6A\x04")
        code.extend(b"\x68" + struct.pack("<I", HOTPIX_CALL_PATH))
        code.extend(b"\xFF\x15" + struct.pack("<I", IAT_CREATE_FILE_W))
        code.extend(b"\x83\xF8\xFF")
        skip.append(_near_jcc(code, 0x84))
        code.extend(b"\x89\xC3\x83\xEC\x14\x89\x3C\x24")
        code.extend(b"\xC7\x44\x24\x04" + magic)
        code.extend(b"\x89\x74\x24\x08\x89\x6C\x24\x0C")
        code.extend(b"\x8B\x44\x24\x14\x89\x44\x24\x10")
        # Preserve the record size; the low half of the diagnostic fourth
        # header word records the x87 control word at the native call boundary.
        code.extend(b"\xD9\x7C\x24\x10")
        code.extend(b"\x8D\x54\x24\x04\x89\xE7")
        for source, size in (
            (b"\x52", 16),
            (b"\x56", 0xD4),
            (b"\xFF\x74\x24\x1C", 0x54),
            (b"\x55", 0x30),
        ):
            code.extend(b"\x6A\x00\x57\x68" + struct.pack("<I", size) + source + b"\x53")
            code.extend(b"\xFF\x15" + struct.pack("<I", IAT_WRITE_FILE))
        code.extend(b"\x8B\x55\x04\x6A\x00\x57\x68\x80\x1F\x00\x00\x52\x53")
        code.extend(b"\xFF\x15" + struct.pack("<I", IAT_WRITE_FILE))
        code.extend(b"\x53\xFF\x15" + struct.pack("<I", IAT_CLOSE_HANDLE) + b"\x83\xC4\x14")
        _patch_near(code, skip, len(code))
        code.extend(b"\x61\x9D")

    snapshot(b"HPRE")
    code.extend(b"\xE8" + rel32(HOTPIX_CALL_DUMP + len(code), 0x70562740))
    snapshot(b"HPPO")
    code.extend(b"\x5F\x5E\xC3")
    return bytes(code)


def build_filter_call_dump():
    """Append filter metadata and, unless requested otherwise, both buffers."""
    code = bytearray(b"\x56\x57\x8B\xFE\x8B\x76\x40")

    def snapshot(magic):
        code.extend(b"\x9C\x60\x85\xF6")
        skip = [_near_jcc(code, 0x84)]
        code.extend(b"\x8B\x6E\x1C\x85\xED")
        skip.append(_near_jcc(code, 0x84))
        code.extend(b"\x8B\x46\x24\x85\xC0")
        skip.append(_near_jcc(code, 0x84))
        if not FILTER_HEADER_ONLY:
            for offset, value in (
                (0x30, FILTER_CAPTURE_BYTES),
                (0x34, FILTER_CAPTURE_WIDTH),
                (0x38, FILTER_CAPTURE_HEIGHT),
            ):
                code.extend(b"\x81\x7E" + bytes((offset,)) + struct.pack("<I", value))
                skip.append(_near_jcc(code, 0x85))
        code.extend(b"\x6A\x00\x68\x80\x00\x00\x00\x6A\x04\x6A\x00\x6A\x00\x6A\x04")
        code.extend(b"\x68" + struct.pack("<I", FILTER_CALL_PATH))
        code.extend(b"\xFF\x15" + struct.pack("<I", IAT_CREATE_FILE_W))
        code.extend(b"\x83\xF8\xFF")
        skip.append(_near_jcc(code, 0x84))
        code.extend(b"\x89\xC3\x83\xEC\x24")
        code.extend(b"\xC7\x44\x24\x04" + magic)
        code.extend(b"\x89\x74\x24\x08\x89\x6C\x24\x0C")
        code.extend(b"\x8B\x46\x24\x89\x44\x24\x10")
        for stack_offset, object_offset in ((0x14, 0x30), (0x18, 0x34), (0x1C, 0x38)):
            code.extend(b"\x8B\x46" + bytes((object_offset,)))
            code.extend(b"\x89\x44\x24" + bytes((stack_offset,)))
        code.extend(b"\x8B\x06\x8B\x40\x04\x89\x44\x24\x20")
        code.extend(b"\x0F\xAE\x5C\x24\x20")  # stmxcsr diagnostic header word
        code.extend(b"\x8D\x54\x24\x04\x89\xE7")
        fields = [
            (b"\x52", 32),
            (b"\x56", 0x1CC),
        ]
        if not FILTER_HEADER_ONLY:
            fields.extend((
                (b"\xFF\x76\x24", FILTER_CAPTURE_BYTES),
                (b"\x55", FILTER_CAPTURE_BYTES),
            ))
        for source, size in fields:
            code.extend(b"\x6A\x00\x57\x68" + struct.pack("<I", size) + source + b"\x53")
            code.extend(b"\xFF\x15" + struct.pack("<I", IAT_WRITE_FILE))
        code.extend(b"\x53\xFF\x15" + struct.pack("<I", IAT_CLOSE_HANDLE) + b"\x83\xC4\x24")
        _patch_near(code, skip, len(code))
        code.extend(b"\x61\x9D")

    snapshot(b"FLRE")
    code.extend(b"\x8B\xCE\x8B\x01\xFF\x50\x04")
    snapshot(b"FLPO")
    code.extend(b"\x5F\x5E\xC3")
    return bytes(code)


def build_post_load_dump():
    """Append the target caller's descriptor immediately after raw loading."""
    code = bytearray(b"\x9C\x60\x8B\x6C\x24\x08\x8D\xB5\x78\xFB\xFF\xFF\x8B\x3E\x85\xFF")
    skip = [_near_jcc(code, 0x84)]
    code.extend(b"\x8B\x46\x40\x2B\x46\x38\x83\xF8\x48")
    skip.append(_near_jcc(code, 0x85))
    code.extend(b"\x8B\x46\x44\x2B\x46\x3C\x83\xF8\x38")
    skip.append(_near_jcc(code, 0x85))
    code.extend(b"\x6A\x00\x68\x80\x00\x00\x00\x6A\x04\x6A\x00\x6A\x00\x6A\x04")
    code.extend(b"\x68" + struct.pack("<I", POST_LOAD_PATH))
    code.extend(b"\xFF\x15" + struct.pack("<I", IAT_CREATE_FILE_W))
    code.extend(b"\x83\xF8\xFF")
    skip.append(_near_jcc(code, 0x84))
    code.extend(b"\x89\xC3\x83\xEC\x0C\x89\x2C\x24")
    code.extend(b"\xC7\x44\x24\x04LDPO\x89\x74\x24\x08\x8D\x54\x24\x04\x89\xE5")
    for source, size in ((b"\x52", 8), (b"\x56", 0xA0), (b"\x57", 0x1F80)):
        code.extend(b"\x6A\x00\x55\x68" + struct.pack("<I", size) + source + b"\x53")
        code.extend(b"\xFF\x15" + struct.pack("<I", IAT_WRITE_FILE))
    code.extend(b"\x53\xFF\x15" + struct.pack("<I", IAT_CLOSE_HANDLE) + b"\x83\xC4\x0C")
    _patch_near(code, skip, len(code))
    code.extend(b"\x61\x9D" + POST_LOAD_HOOK_BYTES)
    code.extend(b"\xE9" + rel32(POST_LOAD_DUMP + len(code), POST_LOAD_HOOK + len(POST_LOAD_HOOK_BYTES)))
    return bytes(code)


def build_outer_entry_dump():
    """Append the descriptor immediately before the outer renderer call."""
    code = bytearray(b"\x9C\x60\x8B\x74\x24\x2C\x85\xF6")
    skip = [_near_jcc(code, 0x84)]
    code.extend(b"\x8B\x3E\x85\xFF")
    skip.append(_near_jcc(code, 0x84))
    code.extend(b"\x8B\x46\x40\x2B\x46\x38\x83\xF8\x48")
    skip.append(_near_jcc(code, 0x85))
    code.extend(b"\x8B\x46\x44\x2B\x46\x3C\x83\xF8\x38")
    skip.append(_near_jcc(code, 0x85))
    code.extend(b"\x6A\x00\x68\x80\x00\x00\x00\x6A\x04\x6A\x00\x6A\x00\x6A\x04")
    code.extend(b"\x68" + struct.pack("<I", OUTER_ENTRY_PATH))
    code.extend(b"\xFF\x15" + struct.pack("<I", IAT_CREATE_FILE_W))
    code.extend(b"\x83\xF8\xFF")
    skip.append(_near_jcc(code, 0x84))
    code.extend(b"\x89\xC3\x83\xEC\x0C\x89\x2C\x24")
    code.extend(b"\xC7\x44\x24\x04OTPR\x89\x74\x24\x08\x8D\x54\x24\x04\x89\xE5")
    for source, size in ((b"\x52", 8), (b"\x56", 0xA0), (b"\x57", 0x1F80)):
        code.extend(b"\x6A\x00\x55\x68" + struct.pack("<I", size) + source + b"\x53")
        code.extend(b"\xFF\x15" + struct.pack("<I", IAT_WRITE_FILE))
    code.extend(b"\x53\xFF\x15" + struct.pack("<I", IAT_CLOSE_HANDLE) + b"\x83\xC4\x0C")
    _patch_near(code, skip, len(code))
    code.extend(b"\x61\x9D")
    code.extend(b"\xE9" + rel32(OUTER_ENTRY_DUMP + len(code), 0x703386E0))
    return bytes(code)


def build_mid_outer_dump():
    """Append the descriptor after preprocessing-context construction."""
    code = bytearray(b"\x9C\x60\x8B\x74\x24\x10\x85\xF6")
    skip = [_near_jcc(code, 0x84)]
    code.extend(b"\x8B\x3E\x85\xFF")
    skip.append(_near_jcc(code, 0x84))
    code.extend(b"\x8B\x46\x40\x2B\x46\x38\x83\xF8\x48")
    skip.append(_near_jcc(code, 0x85))
    code.extend(b"\x8B\x46\x44\x2B\x46\x3C\x83\xF8\x38")
    skip.append(_near_jcc(code, 0x85))
    code.extend(b"\x6A\x00\x68\x80\x00\x00\x00\x6A\x04\x6A\x00\x6A\x00\x6A\x04")
    code.extend(b"\x68" + struct.pack("<I", MID_OUTER_PATH))
    code.extend(b"\xFF\x15" + struct.pack("<I", IAT_CREATE_FILE_W))
    code.extend(b"\x83\xF8\xFF")
    skip.append(_near_jcc(code, 0x84))
    code.extend(b"\x89\xC3\x83\xEC\x0C\x89\x2C\x24")
    code.extend(b"\xC7\x44\x24\x04MDPO\x89\x74\x24\x08\x8D\x54\x24\x04\x89\xE5")
    for source, size in ((b"\x52", 8), (b"\x56", 0xA0), (b"\x57", 0x1F80)):
        code.extend(b"\x6A\x00\x55\x68" + struct.pack("<I", size) + source + b"\x53")
        code.extend(b"\xFF\x15" + struct.pack("<I", IAT_WRITE_FILE))
    code.extend(b"\x53\xFF\x15" + struct.pack("<I", IAT_CLOSE_HANDLE) + b"\x83\xC4\x0C")
    _patch_near(code, skip, len(code))
    code.extend(b"\x61\x9D" + MID_OUTER_HOOK_BYTES)
    code.extend(b"\xE9" + rel32(MID_OUTER_DUMP + len(code), MID_OUTER_HOOK + len(MID_OUTER_HOOK_BYTES)))
    return bytes(code)


def build_correction_call_dump():
    """Append the exact 72x56 0x70594D60 input and output."""
    def snapshot(magic):
        code = bytearray(b"\x9C\x60\x8B\x6C\x24\x10\x85\xED")
        skip = [_near_jcc(code, 0x84)]
        code.extend(b"\x8B\x75\x00\x85\xF6")
        skip.append(_near_jcc(code, 0x84))
        code.extend(b"\x6A\x00\x68\x80\x00\x00\x00\x6A\x04\x6A\x00\x6A\x00\x6A\x04")
        code.extend(b"\x68" + struct.pack("<I", CORRECTION_CALL_PATH))
        code.extend(b"\xFF\x15" + struct.pack("<I", IAT_CREATE_FILE_W))
        code.extend(b"\x83\xF8\xFF")
        skip.append(_near_jcc(code, 0x84))
        code.extend(b"\x89\xC3\x83\xEC\x10\x89\x3C\x24")
        code.extend(b"\xC7\x44\x24\x04" + magic)
        code.extend(b"\x89\x6C\x24\x08\x89\x74\x24\x0C\x8D\x54\x24\x04\x89\xE7")
        code.extend(b"\x6A\x00\x57\x6A\x0C\x52\x53")
        code.extend(b"\xFF\x15" + struct.pack("<I", IAT_WRITE_FILE))
        code.extend(b"\x6A\x00\x57\x68\x00\x01\x00\x00\x55\x53")
        code.extend(b"\xFF\x15" + struct.pack("<I", IAT_WRITE_FILE))
        code.extend(b"\x53\xFF\x15" + struct.pack("<I", IAT_CLOSE_HANDLE) + b"\x83\xC4\x10")
        _patch_near(code, skip, len(code))
        code.extend(b"\x61\x9D")
        return code

    before = snapshot(b"CRPR")
    before.extend(b"\xE9" + rel32(
        CORRECTION_CALL_DUMP + len(before), 0x70594D60,
    ))
    after = snapshot(b"CRPO")
    after.extend(CORRECTION_POST_HOOK_BYTES)
    after.extend(b"\xE9" + rel32(
        CORRECTION_POST_DUMP + len(after),
        CORRECTION_POST_HOOK + len(CORRECTION_POST_HOOK_BYTES),
    ))
    return bytes(before), bytes(after)


def _emit_rgb_snapshot(code, base, access, creation):
    """Append one RGB buffer to the file named for its pointer in EBP."""
    code += b"\x89\xEA\x83\xEC\x28\x89\xE3"
    code += b"\xBE" + struct.pack("<I", RGB_CHAIN_PATH) + b"\x89\xDF"
    code += b"\xB9\x09\x00\x00\x00\xF3\xA5\x8D\x7B\x08"
    code += b"\xB9\x08\x00\x00\x00"
    loop = base + len(code)
    code += b"\xC1\xC2\x04\x89\xD0\x83\xE0\x0F"
    code += b"\x8A\x80" + struct.pack("<I", RGB_CHAIN_HEX_TABLE)
    code += b"\x88\x07\x83\xC7\x02\x49\x75"
    code += struct.pack("<b", loop - (base + len(code) + 1))
    code += b"\x6A\x00\x68\x80\x00\x00\x00\x68" + struct.pack("<I", creation)
    code += b"\x6A\x00\x6A\x00\x68" + struct.pack("<I", access) + b"\x53"
    code += b"\xFF\x15" + struct.pack("<I", IAT_CREATE_FILE_W)
    code += b"\x83\xF8\xFF"
    failure = _near_jcc(code, 0x84)
    code += b"\x89\xC3\x83\xEC\x04\x89\xE7"
    code += b"\x6A\x00\x57\x68" + struct.pack("<I", RGB_CAPTURE_BYTES) + b"\x55\x53"
    code += b"\xFF\x15" + struct.pack("<I", IAT_WRITE_FILE)
    code += b"\x53\xFF\x15" + struct.pack("<I", IAT_CLOSE_HANDLE) + b"\x83\xC4\x04"
    _patch_near(code, [failure], len(code))
    code += b"\x83\xC4\x28"


def build_rgb_chain_start():
    """Run demosaic, then create the RGB record named for its destination."""
    code = bytearray()
    post = MOSAIC_DUMP + 11
    code += b"\x58\x68" + struct.pack("<I", post)
    code += b"\xE9" + rel32(MOSAIC_DUMP + len(code), 0x702EDE60)
    assert MOSAIC_DUMP + len(code) == post

    code += b"\x83\xC4\x70\x9C\x60"
    skip = []
    code += b"\x80\x7C\x24\x54\x00"
    skip.append(_near_jcc(code, 0x85))
    code += b"\x8B\x45\x04\x3D\xA8\x5C\x1D\x70"
    accepted = _near_jcc(code, 0x84)
    code += b"\x3D\x63\x5D\x1D\x70"
    skip.append(_near_jcc(code, 0x85))
    _patch_near(code, [accepted], len(code))
    code += b"\x3B\x75\x08"
    skip.append(_near_jcc(code, 0x85))
    code += b"\x8B\x43\x28\x2B\x43\x20\x3D" + struct.pack("<I", RGB_CAPTURE_WIDTH)
    skip.append(_near_jcc(code, 0x85))
    code += b"\x8B\x53\x2C\x2B\x53\x24\x81\xFA" + struct.pack("<I", RGB_CAPTURE_HEIGHT)
    skip.append(_near_jcc(code, 0x85))
    code += b"\x89\xF5"
    _emit_rgb_snapshot(code, MOSAIC_DUMP, 0x40000000, 2)
    cleanup = len(code)
    _patch_near(code, skip, cleanup)
    code += b"\x61\x9D"
    code += b"\xE9" + rel32(MOSAIC_DUMP + len(code), 0x703390A1)
    return bytes(code)


def build_outer_final_dump():
    """Append the outer call's destination to its pointer-qualified record."""
    code = bytearray(b"\x9C\x60")
    skip = []
    code += b"\x8B\x45\x04\x3D\xA8\x5C\x1D\x70"
    accepted = _near_jcc(code, 0x84)
    code += b"\x3D\x63\x5D\x1D\x70"
    skip.append(_near_jcc(code, 0x85))
    _patch_near(code, [accepted], len(code))
    code += b"\x8B\x6D\x08\x85\xED"
    skip.append(_near_jcc(code, 0x84))
    _emit_rgb_snapshot(code, SOURCE_ROW_DUMP, 4, 3)
    cleanup = len(code)
    _patch_near(code, skip, cleanup)
    code += b"\x61\x9D" + OUTER_FINAL_HOOK_BYTES
    code += b"\xE9" + rel32(
        SOURCE_ROW_DUMP + len(code), OUTER_FINAL_HOOK + len(OUTER_FINAL_HOOK_BYTES)
    )
    return bytes(code)


def build_rgb_chain_finish():
    """Append the serializer source to the record named for its pointer."""
    code = bytearray(b"\x9C\x60")
    skip = []
    code += b"\x81\x7C\x24\x24\x71\x5F\x1D\x70"
    skip.append(_near_jcc(code, 0x85))
    code += b"\x8B\x44\x24\x30\x01\xC0\x3D" + struct.pack("<I", RGB_CAPTURE_BYTES)
    skip.append(_near_jcc(code, 0x85))
    code += b"\x8B\x6C\x24\x2C\x85\xED"
    skip.append(_near_jcc(code, 0x84))
    _emit_rgb_snapshot(code, RGB_CHAIN_FINISH, 4, 3)
    cleanup = len(code)
    _patch_near(code, skip, cleanup)
    code += b"\x61\x9D" + PIPELINE_RGB16_BYTES
    code += b"\xE9" + rel32(
        RGB_CHAIN_FINISH + len(code), PIPELINE_RGB16_HOOK + len(PIPELINE_RGB16_BYTES)
    )
    return bytes(code)


def build_raw_correction_dump():
    """Capture the exact CRawColorCorrection state used for this fixture."""
    code = bytearray(RAW_CORRECTION_HOOK_BYTES + b"\x9C\x60")
    reject = []
    code += b"\x8B\x74\x24\x1C\x81\x3E\x30\xD8\x71\x70"
    reject.append(_near_jcc(code, 0x85))
    code += b"\x8B\x6E\x40\x85\xED"
    reject.append(_near_jcc(code, 0x84))
    code += b"\x89\xE0\x81\xEC\x20\x02\x00\x00\x83\xE4\xF0"
    code += b"\x89\x84\x24\x14\x02\x00\x00\x0F\xAE\x04\x24"

    code += b"\x6A\x00\x68\x80\x00\x00\x00\x6A\x02\x6A\x00\x6A\x00"
    code += b"\x68\x00\x00\x00\x40\x68" + struct.pack("<I", RAW_CORRECTION_DUMP_PATH)
    code += b"\xFF\x15" + struct.pack("<I", IAT_CREATE_FILE_W)
    code += b"\x83\xF8\xFF"
    failure = _near_jcc(code, 0x84)
    code += b"\x89\xC3\x83\xEC\x04\x89\xE7"

    def write_register(source, size):
        code.extend(b"\x6A\x00\x57\x68" + struct.pack("<I", size) + source + b"\x53")
        code.extend(b"\xFF\x15" + struct.pack("<I", IAT_WRITE_FILE))

    code += b"\x8B\x94\x24\x18\x02\x00\x00"
    write_register(b"\x52", 0x40)
    write_register(b"\x56", 0x560)
    write_register(b"\x55", 0x150)
    for offset in (0x10C, 0x110):
        code += b"\x8B\x95" + struct.pack("<I", offset)
        write_register(b"\x52", 0x20000)

    grid_skip = []
    code += b"\x8B\x85\xF0\x00\x00\x00\x2B\x85\xEC\x00\x00\x00\x40"
    code += b"\x8B\x95\xF8\x00\x00\x00\x2B\x95\xF4\x00\x00\x00\x42"
    code += b"\x0F\xAF\xC2\xC1\xE0\x04\x3D\x00\x00\x10\x00"
    grid_skip.append(_near_jcc(code, 0x87))
    code += b"\x8B\x95\x00\x01\x00\x00\x85\xD2"
    grid_skip.append(_near_jcc(code, 0x84))
    code += b"\x6A\x00\x57\x50\x52\x53"
    code += b"\xFF\x15" + struct.pack("<I", IAT_WRITE_FILE)
    _patch_near(code, grid_skip, len(code))
    code += b"\x53\xFF\x15" + struct.pack("<I", IAT_CLOSE_HANDLE) + b"\x83\xC4\x04"

    cleanup = len(code)
    _patch_near(code, [failure], cleanup)
    code += b"\x0F\xAE\x0C\x24\x8B\xA4\x24\x14\x02\x00\x00"
    done = len(code)
    _patch_near(code, reject, done)
    code += b"\x61\x9D"
    code += b"\xE9" + rel32(
        RAW_CORRECTION_DUMP + len(code),
        RAW_CORRECTION_HOOK + len(RAW_CORRECTION_HOOK_BYTES),
    )
    return bytes(code)


def build_gradient_state_dump(base, path, hook, original):
    """Dump FPU state, object header, and every allocated image buffer."""
    code = bytearray()
    reject = []
    for check in (
        b"\x83\xFF\x48", b"\x83\xFD\x38", b"\x81\xFB\xC0\x0F\x00\x00",
        b"\x81\x3E\x74\xA7\x71\x70",
        b"\x81\x7C\x24\x10\x9E\xE6\x2E\x70",
    ):
        code += check
        reject.append(_near_jcc(code, 0x85))
    code += b"\x9C\x60\x89\xE0\x81\xEC\x20\x02\x00\x00\x83\xE4\xF0"
    code += b"\x89\x84\x24\x14\x02\x00\x00\x0F\xAE\x04\x24"
    code += b"\x6A\x00\x68\x80\x00\x00\x00\x6A\x02\x6A\x00\x6A\x00"
    code += b"\x68\x00\x00\x00\x40\x68" + struct.pack("<I", path)
    code += b"\xFF\x15" + struct.pack("<I", IAT_CREATE_FILE_W)
    code += b"\x83\xF8\xFF"
    failure = _near_jcc(code, 0x84)
    code += b"\x89\xC3\x8D\xBC\x24\x10\x02\x00\x00"

    def write(source, size):
        code.extend(b"\x6A\x00\x57\x68" + struct.pack("<I", size) + source + b"\x53")
        code.extend(b"\xFF\x15" + struct.pack("<I", IAT_WRITE_FILE))

    code += b"\x89\xE2"
    write(b"\x52", 0x200)
    write(b"\x56", 0x12C)
    for start, end in ((0x04, 0x2C), (0x44, 0x80), (0xE8, 0x12C)):
        code += b"\x89\xF5"
        if start < 0x80:
            code += b"\x83\xC5" + bytes((start,))
        else:
            code += b"\x81\xC5" + struct.pack("<I", start)
        loop = len(code)
        code += b"\x8B\x55\x00"
        write(b"\x52", 0x1C000)
        code += b"\x83\xC5\x04"
        if end < 0x80:
            code += b"\x8D\x46" + bytes((end,))
        else:
            code += b"\x8D\x86" + struct.pack("<I", end)
        code += b"\x39\xC5"
        branch = _near_jcc(code, 0x85)
        _patch_near(code, [branch], loop)
    code += b"\x53\xFF\x15" + struct.pack("<I", IAT_CLOSE_HANDLE)
    _patch_near(code, [failure], len(code))
    code += b"\x0F\xAE\x0C\x24\x8B\xA4\x24\x14\x02\x00\x00\x61\x9D"
    _patch_near(code, reject, len(code))
    code += original
    code += b"\xE9" + rel32(base + len(code), hook + len(original))
    return bytes(code)


def build_gradient_metadata_dump(base, path, hook, original, magic):
    """Append registers, MXCSR, and the CGradient object header for every call."""
    code = bytearray(b"\x81\x3E\x74\xA7\x71\x70")
    reject = _near_jcc(code, 0x85)
    code += b"\x9C\x60\x89\xE0\x81\xEC\x80\x03\x00\x00\x83\xE4\xF0"
    code += b"\x89\x84\x24\x7C\x03\x00\x00\x0F\xAE\x04\x24"
    code += b"\x8D\xAC\x24\x00\x02\x00\x00"
    code += b"\xC7\x45\x00" + magic
    code += b"\x8B\xB4\x24\x7C\x03\x00\x00\x8D\x7D\x04\xB9\x09\x00\x00\x00\xF3\xA5"
    code += b"\x8B\x44\x24\x18\x89\x45\x28"
    code += b"\x8B\x75\x08\x8D\x7D\x2C\xB9\x4B\x00\x00\x00\xF3\xA5"
    code += b"\x6A\x00\x68\x80\x00\x00\x00\x6A\x04\x6A\x00\x6A\x00\x6A\x04"
    code += b"\x68" + struct.pack("<I", path)
    code += b"\xFF\x15" + struct.pack("<I", IAT_CREATE_FILE_W)
    code += b"\x83\xF8\xFF"
    failure = _near_jcc(code, 0x84)
    code += b"\x89\xC3\x83\xEC\x04\x89\xE7"
    code += b"\x6A\x00\x57\x68\x58\x01\x00\x00\x55\x53"
    code += b"\xFF\x15" + struct.pack("<I", IAT_WRITE_FILE)
    code += b"\x83\xC4\x04\x53\xFF\x15" + struct.pack("<I", IAT_CLOSE_HANDLE)
    _patch_near(code, [failure], len(code))
    code += b"\x0F\xAE\x0C\x24\x8B\xA4\x24\x7C\x03\x00\x00\x61\x9D"
    _patch_near(code, [reject], len(code))
    code += original
    code += b"\xE9" + rel32(base + len(code), hook + len(original))
    return bytes(code)


def build_gradient_7e60_dump():
    """Capture one interior 0x702A7E60 selector block before its second half."""
    code = bytearray()
    reject = []
    for check in (
        b"\x81\x3F\x74\xA7\x71\x70",
        b"\x83\x7D\x08\x04",
        b"\x83\x7D\x10\x48",
        b"\x83\x7C\x24\x1C\x07",
        b"\x80\x3D" + struct.pack("<I", GRADIENT_7E60_FLAG) + b"\x00",
    ):
        code += check
        reject.append(_near_jcc(code, 0x85))
    code += b"\xC6\x05" + struct.pack("<I", GRADIENT_7E60_FLAG) + b"\x01"
    code += b"\x9C\x60\x89\xE0\x81\xEC\xA0\x03\x00\x00\x83\xE4\xF0"
    code += b"\x89\x84\x24\x84\x03\x00\x00\x0F\xAE\x04\x24"
    code += b"\x8B\xB4\x24\x84\x03\x00\x00"

    def store_eax(destination):
        code.extend(b"\x89\x84\x24" + struct.pack("<I", 0x200 + destination))

    for destination, saved_offset in enumerate((0x1C, 0x10, 0x18, 0x14, 0x04, 0x00, 0x08)):
        code.extend(b"\x8B\x46" + bytes((saved_offset,)))
        store_eax(destination * 4)
    code += b"\x8B\x46\x0C\x83\xC0\x04"
    store_eax(0x1C)
    code += b"\x8B\x6E\x08"
    for destination, source_offset in enumerate((0x08, 0x0C, 0x10, 0x1C), start=8):
        if source_offset == 0x1C:
            code += b"\x8B\x46\x40"
        else:
            code += b"\x8B\x45" + bytes((source_offset,))
        store_eax(destination * 4)
    code += b"\x8B\x3E"
    for destination, source_offset in enumerate((0x58, 0x70, 0xE8, 0xF0), start=12):
        if source_offset < 0x80:
            code += b"\x8B\x47" + bytes((source_offset,))
        else:
            code += b"\x8B\x87" + struct.pack("<I", source_offset)
        store_eax(destination * 4)

    code += b"\x33\xC0\x8D\xBC\x24\x40\x02\x00\x00\xB9\x50\x00\x00\x00\xF3\xAB"
    code += b"\x89\xE5"
    code += b"\x6A\x00\x68\x80\x00\x00\x00\x6A\x02\x6A\x00\x6A\x00"
    code += b"\x68\x00\x00\x00\x40\x68" + struct.pack("<I", GRADIENT_7E60_PATH)
    code += b"\xFF\x15" + struct.pack("<I", IAT_CREATE_FILE_W)
    code += b"\x83\xF8\xFF"
    failure = _near_jcc(code, 0x84)
    code += b"\x89\xC3\x8D\xBD\x80\x03\x00\x00"

    def write(source, size):
        code.extend(b"\x6A\x00\x57\x68" + struct.pack("<I", size) + source + b"\x53")
        code.extend(b"\xFF\x15" + struct.pack("<I", IAT_WRITE_FILE))

    write(b"\x55", 0x380)
    code += b"\x8B\xB5\x84\x03\x00\x00\x8D\x56\x24"
    write(b"\x52", 0x880)
    code += b"\x8B\x46\x08\x8B\x50\x0C"
    write(b"\x52", 0x1C000)
    for source_offset in (0x58, 0x70, 0xE8, 0xF0, 0x110, 0x114, 0x118):
        code += b"\x8B\x06"
        if source_offset < 0x80:
            code += b"\x8B\x50" + bytes((source_offset,))
        else:
            code += b"\x8B\x90" + struct.pack("<I", source_offset)
        write(b"\x52", 0x1C000)
    code += b"\x53\xFF\x15" + struct.pack("<I", IAT_CLOSE_HANDLE)
    _patch_near(code, [failure], len(code))
    code += b"\x8B\x85\x84\x03\x00\x00\x0F\xAE\x4D\x00\x89\xC4\x61\x9D"
    replay = len(code)
    _patch_near(code, reject, replay)
    code += GRADIENT_7E60_HOOK_BYTES
    code += b"\xE9" + rel32(
        GRADIENT_7E60_DUMP + len(code),
        GRADIENT_7E60_HOOK + len(GRADIENT_7E60_HOOK_BYTES),
    )
    return bytes(code)


def build_rgb_lut_dump():
    """Capture the three 16384-entry RGB lookup tables."""
    code = bytearray(b"\x81\xFB" + struct.pack("<I", RGB_CAPTURE_WIDTH) + b"\x74\x00")
    trace_fixup = len(code) - 1
    replay = len(code)
    code += RGB_LUT_HOOK_BYTES
    code += b"\xE9" + rel32(RGB_LUT_DUMP + len(code), RGB_LUT_HOOK + len(RGB_LUT_HOOK_BYTES))
    trace = len(code)
    code[trace_fixup] = trace - (trace_fixup + 1)
    code += b"\x9C\x60\x89\xFD"
    code += b"\x6A\x00\x68\x80\x00\x00\x00\x6A\x02\x6A\x00\x6A\x00"
    code += b"\x68\x00\x00\x00\x40\x68" + struct.pack("<I", RGB_LUT_DUMP_PATH)
    code += b"\xFF\x15" + struct.pack("<I", IAT_CREATE_FILE_W)
    code += b"\x83\xF8\xFF\x74\x00"
    failure_fixup = len(code) - 1
    code += b"\x89\xC3\x83\xEC\x04\x89\xE7"
    for lut_offset in (0x1C, 0x20, 0x24):
        code += b"\x8B\x75" + bytes((lut_offset,))
        code += b"\x6A\x00\x57\x68\x00\x80\x00\x00\x56\x53"
        code += b"\xFF\x15" + struct.pack("<I", IAT_WRITE_FILE)
    code += b"\x53\xFF\x15" + struct.pack("<I", IAT_CLOSE_HANDLE) + b"\x83\xC4\x04"
    done = len(code)
    code[failure_fixup] = done - (failure_fixup + 1)
    code += b"\x61\x9D"
    code += b"\xE9" + rel32(RGB_LUT_DUMP + len(code), RGB_LUT_DUMP + replay)
    return bytes(code)


def build_call_probe(address, register_push, target, marker, return_marker, continuation, touch_routine):
    code = bytearray(b"\x9C\x60\x68" + struct.pack("<I", marker))
    call_va = address + len(code)
    code += b"\xE8" + rel32(call_va, touch_routine)
    code += b"\x61\x9D" + register_push
    call_va = address + len(code)
    code += b"\xE8" + rel32(call_va, target)
    code += b"\x9C\x60\x68" + struct.pack("<I", return_marker)
    call_va = address + len(code)
    code += b"\xE8" + rel32(call_va, touch_routine)
    code += b"\x61\x9D"
    jump_va = address + len(code)
    code += b"\xE9" + rel32(jump_va, continuation)
    return bytes(code)


def build_result_probe(address, register_push, target, marker, success_marker, failure_marker, continuation, touch_routine):
    code = bytearray()

    def touch(path):
        code.extend(b"\x9C\x60\x68" + struct.pack("<I", path))
        call_va = address + len(code)
        code.extend(b"\xE8" + rel32(call_va, touch_routine))
        code.extend(b"\x61\x9D")

    touch(marker)
    code += register_push
    call_va = address + len(code)
    code += b"\xE8" + rel32(call_va, target)
    code += b"\x85\xC0\x74\x00"
    failure_fixup = len(code) - 1
    touch(success_marker)
    jump_va = address + len(code)
    code += b"\xE9" + rel32(jump_va, continuation)
    failure = address + len(code)
    displacement = failure - (address + failure_fixup + 1)
    assert -128 <= displacement <= 127
    code[failure_fixup] = displacement & 0xFF
    touch(failure_marker)
    jump_va = address + len(code)
    code += b"\xE9" + rel32(jump_va, continuation)
    return bytes(code)


def build_large_alloc_hook(touch_routine):
    code = bytearray(b"\x9C\x81\x7C\x24\x08\x00\x00\x00\x01\x72\x00\x60")
    normal_fixup = 10
    code += b"\x8B\x54\x24\x24\xB9\x08\x00\x00\x00"
    code += b"\xBF" + struct.pack("<I", LARGE_ALLOC_PATH + 8)
    loop = LARGE_ALLOC_HOOK + len(code)
    code += b"\xC1\xC2\x04\x89\xD0\x83\xE0\x0F"
    code += b"\x8A\x80" + struct.pack("<I", HEX_TABLE)
    code += b"\x88\x07\xC6\x47\x01\x00\x83\xC7\x02\x49\x75"
    code += struct.pack("<b", loop - (LARGE_ALLOC_HOOK + len(code) + 1))
    code += b"\x68" + struct.pack("<I", LARGE_ALLOC_PATH)
    call_va = LARGE_ALLOC_HOOK + len(code)
    code += b"\xE8" + rel32(call_va, touch_routine)
    code += b"\x61"
    normal = LARGE_ALLOC_HOOK + len(code)
    code[normal_fixup] = (normal - (LARGE_ALLOC_HOOK + normal_fixup + 1)) & 0xFF
    code += b"\x9D\xFF\x25\xB8\x4A\x6B\x70"
    assert len(code) <= LARGE_ALLOC_PATH - LARGE_ALLOC_HOOK
    return bytes(code)


def build_converter_clamp_stub():
    code = bytearray(b"\x57\xBF\x18\x00\x00\x00\xBA\x28\x00\x00\x00\x55\x52")
    call_va = CONVERT_CLAMP_STUB + len(code)
    code += b"\xE8" + rel32(call_va, TRACE_CONVERT)
    code += b"\x5F"
    jump_va = CONVERT_CLAMP_STUB + len(code)
    code += b"\xE9" + rel32(jump_va, CONVERT_CALL + 7)
    assert len(code) <= LARGE_ALLOC_PATH - CONVERT_CLAMP_STUB
    return bytes(code)


def build_graph_run_stub(probe_save=False, native_dispatch=False):
    code = bytearray(bytes.fromhex("8b4c24188b118b423456ffd0"))
    if probe_save:
        code += bytes.fromhex("8b4c24188b118b4220ffd0")
    elif not native_dispatch:
        code += b"\x56\x8B\xCF"
        call_va = GRAPH_RUN_CAVE + len(code)
        code += b"\xE8" + rel32(call_va, LAUNCH_TASK)
    jump_va = GRAPH_RUN_CAVE + len(code)
    code += b"\xE9" + rel32(jump_va, GRAPH_RUN + 12)
    assert len(code) <= LARGE_ALLOC_HOOK - GRAPH_RUN_CAVE
    return bytes(code)


def build_task_run_trace(touch_routine):
    code = bytearray(b"\x80\x3D" + struct.pack("<I", GUARD) + b"\x01\x75\x00")
    skip_touch = len(code) - 1

    def touch(path):
        code.extend(b"\x68" + struct.pack("<I", path))
        code.extend(b"\xE8" + rel32(TASK_RUN_TRACE + len(code), touch_routine))

    code += b"\x9C\x60"
    touch(TASK_RUN_MARKER)
    code += b"\x8B\x4C\x24\x18"
    code += b"\x83\x79\x14\x00\x75\x00"
    nonzero = len(code) - 1
    touch(TASK_RUN_ZERO_MARKER)
    code += b"\xEB\x00"
    done = len(code) - 1
    code[nonzero] = len(code) - nonzero - 1
    touch(TASK_RUN_NONZERO_MARKER)
    code[done] = len(code) - done - 1
    code += b"\x61\x9D"
    code[skip_touch] = len(code) - skip_touch - 1
    code += TASK_RUN_BYTES
    jump_va = TASK_RUN_TRACE + len(code)
    code += b"\xE9" + rel32(jump_va, TASK_RUN_RETURN)
    assert len(code) <= LARGE_ALLOC_PATH - TASK_RUN_TRACE
    return bytes(code)


def build_server_wake_trace(touch_routine):
    code = bytearray(b"\x9C\x60")
    code += b"\x68" + struct.pack("<I", SERVER_WAKE_MARKER)
    code += b"\xE8" + rel32(SERVER_WAKE_TRACE + len(code), touch_routine)
    code += b"\x61\x9D" + SERVER_WAKE_BYTES
    jump_va = SERVER_WAKE_TRACE + len(code)
    code += b"\xE9" + rel32(jump_va, SERVER_WAKE + len(SERVER_WAKE_BYTES))
    assert len(code) <= SERVER_WAKE_MARKER - SERVER_WAKE_TRACE
    return bytes(code)


def build_save_payload_trace(touch_routine):
    code = bytearray(b"\x9C\x60\x68" + struct.pack("<I", SAVE_PAYLOAD_MARKER))
    code += b"\xE8" + rel32(SAVE_PAYLOAD_TRACE + len(code), touch_routine)
    code += b"\x61\x9D" + SAVE_PAYLOAD_SETTER_BYTES
    jump_va = SAVE_PAYLOAD_TRACE + len(code)
    code += b"\xE9" + rel32(jump_va, SAVE_PAYLOAD_SETTER + len(SAVE_PAYLOAD_SETTER_BYTES))
    assert len(code) <= SERVER_WAKE_MARKER - SAVE_PAYLOAD_TRACE
    return bytes(code)


def build_save_count_trace(touch_routine):
    code = bytearray(b"\x66\x83\xF9\x01\x0F\x8E\x00\x00\x00\x00")
    one_fixup = len(code) - 4

    def touch(path):
        code.extend(b"\x9C\x60\x68" + struct.pack("<I", path))
        code.extend(b"\xE8" + rel32(SAVE_COUNT_TRACE + len(code), touch_routine))
        code.extend(b"\x61\x9D")

    touch(SAVE_COUNT_MANY_MARKER)
    jump_va = SAVE_COUNT_TRACE + len(code)
    code += b"\xE9" + rel32(jump_va, SAVE_COUNT_BRANCH + len(SAVE_COUNT_BRANCH_BYTES))
    one = SAVE_COUNT_TRACE + len(code)
    code[one_fixup:one_fixup + 4] = struct.pack("<i", one - (SAVE_COUNT_TRACE + len(SAVE_COUNT_BRANCH_BYTES)))
    touch(SAVE_COUNT_ONE_MARKER)
    jump_va = SAVE_COUNT_TRACE + len(code)
    code += b"\xE9" + rel32(jump_va, 0x70398246)
    assert len(code) <= SERVER_WAKE_MARKER - SAVE_COUNT_TRACE
    return bytes(code)


def build_save_source_gate_trace(touch_routine):
    code = bytearray(b"\xE8" + rel32(SAVE_SOURCE_GATE_TRACE, 0x7033E700))
    code += b"\x84\xC0\x74\x00"
    fail_fixup = len(code) - 1

    def touch(path):
        code.extend(b"\x9C\x60\x68" + struct.pack("<I", path))
        code.extend(b"\xE8" + rel32(SAVE_SOURCE_GATE_TRACE + len(code), touch_routine))
        code.extend(b"\x61\x9D")

    touch(SAVE_SOURCE_GATE_PASS_MARKER)
    jump_va = SAVE_SOURCE_GATE_TRACE + len(code)
    code += b"\xE9" + rel32(jump_va, SAVE_SOURCE_GATE + len(SAVE_SOURCE_GATE_BYTES))
    fail = SAVE_SOURCE_GATE_TRACE + len(code)
    code[fail_fixup] = fail - (SAVE_SOURCE_GATE_TRACE + fail_fixup + 1)
    touch(SAVE_SOURCE_GATE_FAIL_MARKER)
    jump_va = SAVE_SOURCE_GATE_TRACE + len(code)
    code += b"\xE9" + rel32(jump_va, 0x703993FB)
    assert len(code) <= SERVER_WAKE_MARKER - SAVE_SOURCE_GATE_TRACE
    return bytes(code)


def build_save_serializer_gate_trace(touch_routine):
    code = bytearray(SAVE_SERIALIZER_GATE_BYTES[:7] + b"\x76\x00")
    fail_fixup = len(code) - 1

    def touch(path):
        code.extend(b"\x9C\x60\x68" + struct.pack("<I", path))
        code.extend(b"\xE8" + rel32(SAVE_SERIALIZER_GATE_TRACE + len(code), touch_routine))
        code.extend(b"\x61\x9D")

    touch(SAVE_SERIALIZER_GATE_PASS_MARKER)
    jump_va = SAVE_SERIALIZER_GATE_TRACE + len(code)
    code += b"\xE9" + rel32(jump_va, SAVE_SERIALIZER_GATE + len(SAVE_SERIALIZER_GATE_BYTES))
    fail = SAVE_SERIALIZER_GATE_TRACE + len(code)
    code[fail_fixup] = fail - (SAVE_SERIALIZER_GATE_TRACE + fail_fixup + 1)
    touch(SAVE_SERIALIZER_GATE_FAIL_MARKER)
    jump_va = SAVE_SERIALIZER_GATE_TRACE + len(code)
    code += b"\xE9" + rel32(jump_va, 0x703993E3)
    assert len(code) <= SAVE_COUNT_ONE_MARKER - SAVE_SERIALIZER_GATE_TRACE
    return bytes(code)


def build_save_write_trace(touch_routine):
    code = bytearray(b"\x9C\x60")
    code += b"\x68" + struct.pack("<I", SAVE_WRITE_MARKER)
    code += b"\xE8" + rel32(SAVE_WRITE_TRACE + len(code), touch_routine)
    code += b"\x61\x9D\x57\x8D\x8E\xB4\x04\x00\x00"
    call_va = SAVE_WRITE_TRACE + len(code)
    code += b"\xE8" + rel32(call_va, 0x702EEE60)
    jump_va = SAVE_WRITE_TRACE + len(code)
    code += b"\xE9" + rel32(jump_va, SAVE_WRITE_CALL + len(SAVE_WRITE_BYTES))
    assert len(code) <= SAVE_WRITE_MARKER - SAVE_WRITE_TRACE
    return bytes(code)


def build_save_emitter_trace(touch_routine):
    code = bytearray(b"\x85\xFF\x74\x00\x80\x7F\x61\x00\x74\x00")
    not_ready_fixups = (3, 9)

    def touch(path):
        code.extend(b"\x9C\x60\x68" + struct.pack("<I", path))
        code.extend(b"\xE8" + rel32(SAVE_EMITTER_TRACE + len(code), touch_routine))
        code.extend(b"\x61\x9D")

    touch(SAVE_EMITTER_READY_MARKER)
    jump_va = SAVE_EMITTER_TRACE + len(code)
    code += b"\xE9\x00\x00\x00\x00"
    call_emitter_fixup = len(code) - 4
    not_ready = SAVE_EMITTER_TRACE + len(code)
    for fixup in not_ready_fixups:
        code[fixup] = not_ready - (SAVE_EMITTER_TRACE + fixup + 1)
    touch(SAVE_EMITTER_NOT_READY_MARKER)
    call_emitter = SAVE_EMITTER_TRACE + len(code)
    code[call_emitter_fixup:call_emitter_fixup + 4] = rel32(jump_va, call_emitter)
    code += b"\x57"
    code += b"\xE8" + rel32(SAVE_EMITTER_TRACE + len(code), 0x702E6950)
    code += b"\x84\xC0\x74\x00"
    failure_fixup = len(code) - 1
    touch(SAVE_EMITTER_SUCCESS_MARKER)
    jump_va = SAVE_EMITTER_TRACE + len(code)
    code += b"\xE9" + rel32(jump_va, SAVE_EMITTER_CALL + len(SAVE_EMITTER_BYTES))
    failure = SAVE_EMITTER_TRACE + len(code)
    code[failure_fixup] = failure - (SAVE_EMITTER_TRACE + failure_fixup + 1)
    touch(SAVE_EMITTER_FAILURE_MARKER)
    jump_va = SAVE_EMITTER_TRACE + len(code)
    code += b"\xE9" + rel32(jump_va, SAVE_EMITTER_CALL + len(SAVE_EMITTER_BYTES))
    assert len(code) <= SAVE_EMITTER_NOT_READY_MARKER - SAVE_EMITTER_TRACE
    return bytes(code)


def build_save_task_gate_trace(touch_routine):
    code = bytearray(SAVE_TASK_GATE_BYTES + b"\x85\xC9\x74\x00")
    payload_fixup = len(code) - 1
    code += b"\x8B\x85\xC8\x00\x00\x00\x85\xC0\x74\x00"
    config_fixup = len(code) - 1
    code += b"\x83\x78\x1C\x00\x74\x00"
    state_fixup = len(code) - 1

    def touch(path):
        code.extend(b"\x9C\x60\x68" + struct.pack("<I", path))
        code.extend(b"\xE8" + rel32(SAVE_TASK_GATE_TRACE + len(code), touch_routine))
        code.extend(b"\x61\x9D")

    touch(SAVE_TASK_PASS_MARKER)
    jump_va = SAVE_TASK_GATE_TRACE + len(code)
    code += b"\xE9" + rel32(jump_va, 0x70137587)
    payload = SAVE_TASK_GATE_TRACE + len(code)
    touch(SAVE_TASK_PAYLOAD_FAIL_MARKER)
    jump_va = SAVE_TASK_GATE_TRACE + len(code)
    code += b"\xE9" + rel32(jump_va, 0x70137646)
    config = SAVE_TASK_GATE_TRACE + len(code)
    touch(SAVE_TASK_CONFIG_FAIL_MARKER)
    jump_va = SAVE_TASK_GATE_TRACE + len(code)
    code += b"\xE9" + rel32(jump_va, 0x70137646)
    state = SAVE_TASK_GATE_TRACE + len(code)
    touch(SAVE_TASK_STATE_FAIL_MARKER)
    jump_va = SAVE_TASK_GATE_TRACE + len(code)
    code += b"\xE9" + rel32(jump_va, 0x70137646)
    for fixup, target in ((payload_fixup, payload), (config_fixup, config), (state_fixup, state)):
        displacement = target - (SAVE_TASK_GATE_TRACE + fixup + 1)
        assert -128 <= displacement <= 127
        code[fixup] = displacement & 0xFF
    assert len(code) <= SAVE_TASK_PAYLOAD_FAIL_MARKER - SAVE_TASK_GATE_TRACE
    return bytes(code)


def build_save_format_trace(address, match_marker, no_match_marker, match_target, no_match_target, touch_routine):
    code = bytearray(b"\x84\xC0\x74\x00")
    no_match_fixup = len(code) - 1

    def touch(path):
        code.extend(b"\x9C\x60\x68" + struct.pack("<I", path))
        code.extend(b"\xE8" + rel32(address + len(code), touch_routine))
        code.extend(b"\x61\x9D")

    touch(match_marker)
    jump_va = address + len(code)
    code += b"\xE9" + rel32(jump_va, match_target)
    no_match = address + len(code)
    displacement = no_match - (address + no_match_fixup + 1)
    assert -128 <= displacement <= 127
    code[no_match_fixup] = displacement & 0xFF
    touch(no_match_marker)
    jump_va = address + len(code)
    code += b"\xE9" + rel32(jump_va, no_match_target)
    return bytes(code)


def build_save_prepare_trace(touch_routine):
    code = bytearray(b"\xE8" + rel32(SAVE_PREPARE_TRACE, 0x701D5170) + b"\x84\xC0\x74\x00")
    fail_fixup = len(code) - 1

    def touch(path):
        code.extend(b"\x9C\x60\x68" + struct.pack("<I", path))
        code.extend(b"\xE8" + rel32(SAVE_PREPARE_TRACE + len(code), touch_routine))
        code.extend(b"\x61\x9D")

    touch(SAVE_PREPARE_PASS_MARKER)
    jump_va = SAVE_PREPARE_TRACE + len(code)
    code += b"\xE9" + rel32(jump_va, SAVE_PREPARE_CALL + len(SAVE_PREPARE_BYTES))
    failure = SAVE_PREPARE_TRACE + len(code)
    displacement = failure - (SAVE_PREPARE_TRACE + fail_fixup + 1)
    assert -128 <= displacement <= 127
    code[fail_fixup] = displacement & 0xFF
    touch(SAVE_PREPARE_FAIL_MARKER)
    jump_va = SAVE_PREPARE_TRACE + len(code)
    code += b"\xE9" + rel32(jump_va, SAVE_PREPARE_CALL + len(SAVE_PREPARE_BYTES))
    assert len(code) <= SAVE_PREPARE_PASS_MARKER - SAVE_PREPARE_TRACE
    return bytes(code)


def build_render_ready_trace(touch_routine):
    code = bytearray(b"\x80\x7D\xE3\x00\x74\x00\x84\xC9\x74\x00")
    metadata_fixup, bounds_fixup = 5, 9

    def touch(path):
        code.extend(b"\x9C\x60\x68" + struct.pack("<I", path))
        code.extend(b"\xE8" + rel32(RENDER_READY_TRACE + len(code), touch_routine))
        code.extend(b"\x61\x9D")

    touch(RENDER_READY_PASS_MARKER)
    jump_va = RENDER_READY_TRACE + len(code)
    code += b"\xE9" + rel32(jump_va, RENDER_READY_BRANCH + len(RENDER_READY_BYTES))
    metadata = RENDER_READY_TRACE + len(code)
    touch(RENDER_READY_METADATA_FAIL_MARKER)
    jump_va = RENDER_READY_TRACE + len(code)
    code += b"\xE9" + rel32(jump_va, 0x70273F17)
    bounds = RENDER_READY_TRACE + len(code)
    touch(RENDER_READY_BOUNDS_FAIL_MARKER)
    jump_va = RENDER_READY_TRACE + len(code)
    code += b"\xE9" + rel32(jump_va, 0x70273F17)
    for fixup, target in ((metadata_fixup, metadata), (bounds_fixup, bounds)):
        displacement = target - (RENDER_READY_TRACE + fixup + 1)
        assert -128 <= displacement <= 127
        code[fixup] = displacement & 0xFF
    assert len(code) <= RENDER_READY_PASS_MARKER - RENDER_READY_TRACE
    return bytes(code)


def build_bounds_trace(touch_routine):
    code = bytearray()

    def record(source, path):
        code.extend(b"\x9C\x60" + source + b"\xB9\x08\x00\x00\x00\xBF" + struct.pack("<I", path + 8))
        loop = BOUNDS_TRACE + len(code)
        code.extend(b"\xC1\xC2\x04\x89\xD0\x83\xE0\x0F\x8A\x80" + struct.pack("<I", BOUNDS_HEX_TABLE))
        code.extend(b"\x88\x07\xC6\x47\x01\x00\x83\xC7\x02\x49\x75")
        code.extend(struct.pack("<b", loop - (BOUNDS_TRACE + len(code) + 1)))
        code.extend(b"\x68" + struct.pack("<I", path))
        code.extend(b"\xE8" + rel32(BOUNDS_TRACE + len(code), touch_routine) + b"\x61\x9D")

    record(b"\x8B\x55\xCC", BOUNDS_SOURCE_PATH)
    record(b"\x8B\x57\x60", BOUNDS_PERIOD_PATH)
    record(b"\x8B\x55\xC0", BOUNDS_LOWER_PATH)
    record(b"\x8B\x55\xC4", BOUNDS_UPPER_PATH)
    jcc = BOUNDS_TRACE + len(code) + 4
    code.extend(b"\x80\x7D\xE3\x00\x0F\x84" + struct.pack("<i", 0x70273F17 - (jcc + 6)))
    jcc = BOUNDS_TRACE + len(code) + 2
    code.extend(b"\x84\xC9\x0F\x84" + struct.pack("<i", 0x70273F17 - (jcc + 6)))
    code.extend(b"\xE9" + rel32(BOUNDS_TRACE + len(code), RENDER_READY_BRANCH + len(RENDER_READY_BYTES)))
    assert len(code) <= BOUNDS_SOURCE_PATH - BOUNDS_TRACE
    return bytes(code)


def build_width_clamp_stub():
    code = bytearray(b"\xC7\x03\x28\x00\x00\x00")
    code += bytes.fromhex("8b8758040000")
    jump_va = WIDTH_CLAMP_STUB + len(code)
    code += b"\xE9" + rel32(jump_va, HEIGHT_READ)
    return bytes(code)


def build_height_clamp_stub():
    code = bytearray(b"\xB8\x18\x00\x00\x00\x8B\x55\xEC")
    jump_va = HEIGHT_CLAMP_STUB + len(code)
    code += b"\xE9" + rel32(jump_va, HEIGHT_READ + 6)
    return bytes(code)


def build_worker():
    code = bytearray()

    def emit(data):
        code.extend(data)

    def call(target):
        call_va = WORKER + len(code)
        emit(b"\xE8" + rel32(call_va, target))

    emit(b"\x56\x8B\x74\x24\x08")
    emit(b"\x8B\x47\x20\x8D\x50\x01\x89\x57\x20\x89\x46\x04")
    emit(b"\x8B\xCF")
    call(0x70137C10)
    emit(b"\x89\x46\x0C\x8B\xCF")
    call(0x70137C10)
    emit(b"\x89\x46\x08")
    emit(b"\x8B\x47\x28\x89\x86\xC0\x00\x00\x00")
    emit(b"\x8B\x47\x2C\x89\x86\xC4\x00\x00\x00")
    emit(b"\x89\xBE\xB4\x00\x00\x00")
    emit(b"\x89\x35" + struct.pack("<I", TASK))
    emit(b"\xC6\x47\x24\x01\xC6\x47\x25\x01")
    emit(b"\x6A\x0C")
    call_va = WORKER + len(code)
    emit(b"\xE8" + rel32(call_va, ALLOCATE))
    emit(b"\x83\xC4\x04\x85\xC0\x74\x10")
    emit(b"\x8B\x57\x18\x89\x10\x89\x50\x04\x89\x70\x08")
    emit(b"\x89\x02\x89\x42\x04")
    emit(b"\x89\xF0\x5E\xC2\x04\x00")
    assert len(code) <= LAUNCH_CAVE - WORKER
    return bytes(code)


def build_launch_task(leave_wake_open=False):
    code = bytearray()

    def touch(path):
        code.extend(b"\x6A\x00\x68\x80\x00\x00\x00\x6A\x02\x6A\x00\x6A\x03")
        code.extend(b"\x68\x00\x00\x00\x40")
        code.extend(b"\x68" + struct.pack("<I", path))
        code.extend(b"\xFF\x15" + struct.pack("<I", IAT_CREATE_FILE_W))
        code.extend(b"\x50\xFF\x15" + struct.pack("<I", IAT_CLOSE_HANDLE))

    code += b"\x51"
    touch(WORKER_MARKER)
    code += b"\x59\x83\xEC\x10\x89\x0C\x24"
    code += b"\x8B\x44\x24\x14\x89\x44\x24\x04"
    code += b"\x33\xC0\x89\x44\x24\x08\x89\x44\x24\x0C"
    code += b"\xC6\x05\x06\xAC\x99\x70\x00"
    code += b"\x89\xE0\x50"
    call_va = LAUNCH_CAVE + len(code)
    code += b"\xE8" + rel32(call_va, 0x70138360)
    code += b"\x83\xC4\x04"
    if not leave_wake_open:
        code += b"\xC6\x05\x06\xAC\x99\x70\x01"
    code += b"\x83\xC4\x10"
    touch(TAIL_MARKER)
    code += b"\x33\xC0\xC2\x04\x00"
    assert len(code) <= WORKER_MARKER - LAUNCH_CAVE
    return bytes(code)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "--dry"
    if mode == "--restore":
        shutil.copyfile(PRISTINE, LIVE)
        print("restored prehook DLL")
        return
    if mode not in ("--dry", "--dry-probe", "--dry-dimensions", "--dry-global-alloc", "--dry-converter", "--dry-native-wake", "--dry-probe-save", "--dry-native-f440", "--dry-native-f440-save", "--dry-native-live-f440", "--dry-native-live-f440-dump", "--dry-native-live-f440-save", "--dry-native-live-f440-count", "--dry-native-live-f440-gates", "--dry-native-live-f440-emitter", "--dry-native-live-f440-task-gates", "--dry-native-live-f440-format", "--dry-native-live-f440-prepare", "--dry-native-live-f440-render-ready", "--deploy", "--trace-task-run", "--native-wake", "--probe-save", "--native-f440", "--native-f440-save", "--native-live-f440", "--native-live-f440-dump", "--native-live-f440-save", "--native-live-f440-count", "--native-live-f440-gates", "--native-live-f440-emitter", "--native-live-f440-task-gates", "--native-live-f440-format", "--native-live-f440-prepare", "--native-live-f440-render-ready", "--probe-alloc", "--clamp-dimensions", "--probe-global-alloc", "--clamp-converter", "--dry-native-live-f440-bounds", "--native-live-f440-bounds", *LINE_TARGET_MODES, *STRIP_COUNT_MODES, *NATIVE_STRIP_MODES, *FULL_SOURCE_MODES, *FULL_SOURCE_DUMP_MODES, *SOURCE_ROW_MODES, *SATURATION_STATE_MODES, *LIGHTNESS_STATE_MODES, *RGB_PAIR_MODES, *RGB_LUT_MODES, *RAW_CORRECTION_MODES, *GRADIENT_STATE_MODES, *GRADIENT_7E60_MODES, *AP_CALL_MODES, *DEFECT_CALL_MODES, *HOTPIX_CALL_MODES, *FILTER_CALL_MODES, *CORRECTION_CALL_MODES):
        raise SystemExit("usage: b127_build_forced_manager_f440.py [--dry|...|--dry-native-live-f440-line-target|--native-live-f440-line-target|--dry-native-live-f440-source-row|--native-live-f440-source-row|--dry-native-live-f440-saturation-state|--native-live-f440-saturation-state|--dry-native-live-f440-lightness-state|--native-live-f440-lightness-state|--dry-native-live-f440-rgb-luts|--native-live-f440-rgb-luts|--restore]")
    probe_alloc = mode in ("--dry-probe", "--probe-alloc")
    clamp_dimensions = mode in ("--dry-dimensions", "--clamp-dimensions")
    probe_global_alloc = mode in ("--dry-global-alloc", "--probe-global-alloc")
    clamp_converter = mode in ("--dry-converter", "--clamp-converter")
    trace_task_run = mode == "--trace-task-run"
    native_wake = mode in ("--dry-native-wake", "--native-wake")
    direct_probe_save = mode in ("--dry-probe-save", "--probe-save", "--dry-native-f440-save", "--native-f440-save")
    trace_save_write = direct_probe_save or mode in ("--dry-native-live-f440-save", "--native-live-f440-save")
    trace_save_count = mode in ("--dry-native-live-f440-count", "--native-live-f440-count")
    trace_save_gates = mode in ("--dry-native-live-f440-gates", "--native-live-f440-gates")
    trace_save_emitter = mode in ("--dry-native-live-f440-emitter", "--native-live-f440-emitter")
    trace_save_task_gates = mode in ("--dry-native-live-f440-task-gates", "--native-live-f440-task-gates")
    trace_save_format = mode in ("--dry-native-live-f440-format", "--native-live-f440-format")
    trace_save_prepare = mode in ("--dry-native-live-f440-prepare", "--native-live-f440-prepare")
    trace_render_ready = mode in ("--dry-native-live-f440-render-ready", "--native-live-f440-render-ready")
    trace_bounds = mode in ("--dry-native-live-f440-bounds", "--native-live-f440-bounds")
    trace_strip_count = mode in STRIP_COUNT_MODES
    full_source = mode in FULL_SOURCE_MODES or mode in FULL_SOURCE_DUMP_MODES
    full_source_trace = os.environ.get("FC_FULL_SOURCE_TRACE", "") if full_source else ""
    if full_source_trace not in (
        "", "filter", "ap", "ap-meta", "gradient-meta", "raw-correction", "rgb-luts",
    ):
        raise SystemExit(
            "FC_FULL_SOURCE_TRACE accepts filter, ap, ap-meta, gradient-meta, "
            "raw-correction, or rgb-luts"
        )
    if full_source and not C519_RENDER_SETTINGS:
        raise SystemExit(
            "full-source modes require FC_C519_RENDER_SETTINGS=1 so the "
            "selected C519 record reaches SaveFrom3f"
        )
    native_strip = mode in NATIVE_STRIP_MODES or full_source
    dump_pipeline = mode in ("--dry-native-live-f440-dump", "--native-live-f440-dump") or mode in FULL_SOURCE_DUMP_MODES
    if dump_pipeline and full_source_trace:
        raise SystemExit("FC_FULL_SOURCE_TRACE cannot be combined with the pipeline dump")
    trace_line_target = mode in LINE_TARGET_MODES
    trace_source_row = mode in SOURCE_ROW_MODES
    trace_saturation_state = mode in SATURATION_STATE_MODES
    trace_lightness_state = mode in LIGHTNESS_STATE_MODES
    trace_rgb_pair = mode in RGB_PAIR_MODES
    trace_rgb_luts = mode in RGB_LUT_MODES or full_source_trace == "rgb-luts"
    trace_raw_correction = mode in RAW_CORRECTION_MODES or full_source_trace == "raw-correction"
    gradient_metadata_only = full_source_trace == "gradient-meta"
    trace_gradient_state = mode in GRADIENT_STATE_MODES or gradient_metadata_only
    trace_gradient_7e60 = mode in GRADIENT_7E60_MODES
    trace_ap_call = mode in AP_CALL_MODES or full_source_trace in ("ap", "ap-meta")
    trace_defect_call = mode in DEFECT_CALL_MODES
    trace_hotpix_call = mode in HOTPIX_CALL_MODES
    trace_filter_call = mode in FILTER_CALL_MODES or full_source_trace == "filter"
    trace_correction_call = mode in CORRECTION_CALL_MODES
    native_f440 = native_wake or mode in ("--dry-native-f440", "--native-f440", "--dry-native-f440-save", "--native-f440-save")
    native_live_f440 = trace_bounds or trace_strip_count or dump_pipeline or trace_line_target or trace_source_row or trace_saturation_state or trace_lightness_state or trace_rgb_pair or trace_rgb_luts or trace_raw_correction or trace_gradient_state or trace_gradient_7e60 or trace_ap_call or trace_defect_call or trace_hotpix_call or trace_filter_call or trace_correction_call or mode in ("--dry-native-live-f440", "--native-live-f440", "--dry-native-live-f440-save", "--native-live-f440-save", "--dry-native-live-f440-count", "--native-live-f440-count", "--dry-native-live-f440-gates", "--native-live-f440-gates", "--dry-native-live-f440-emitter", "--native-live-f440-emitter", "--dry-native-live-f440-task-gates", "--native-live-f440-task-gates", "--dry-native-live-f440-format", "--native-live-f440-format", "--dry-native-live-f440-prepare", "--native-live-f440-prepare", "--native-live-f440-render-ready", "--native-live-f440-render-ready")
    if native_strip:
        native_live_f440 = True
    native_pipeline = native_wake or native_live_f440

    image = bytearray(open(PRISTINE, "rb").read())
    pe = pefile.PE(data=image, fast_load=True)
    offset = lambda va: pe.get_offset_from_rva(va - BASE)
    assert image[offset(SCAN_HOOK):offset(SCAN_HOOK) + len(SCAN_BYTES)] == SCAN_BYTES
    assert image[offset(BLOCKING_CALLBACK):offset(BLOCKING_CALLBACK) + 9] == bytes.fromhex("8b178b42088bcfffd0")
    assert image[offset(BASE_CUTOFF):offset(BASE_CUTOFF) + 5] == b"\xE8" + rel32(BASE_CUTOFF, 0x70247D00)
    assert image[offset(FORMAT_QUERY):offset(FORMAT_QUERY) + 5] == b"\xE8" + rel32(FORMAT_QUERY, 0x70427CB0)
    assert image[offset(TAIL_INIT_CALL):offset(TAIL_INIT_CALL) + 5] == b"\xE8" + rel32(TAIL_INIT_CALL, 0x70438AA0)
    assert image[offset(LAUNCH_TASK):offset(LAUNCH_TASK) + 5] == bytes.fromhex("558bec6aff")
    assert image[offset(TASK_REGISTER):offset(TASK_REGISTER) + 6] == bytes.fromhex("8b472083ec14")
    for address in (REGISTER_VALUE_1, REGISTER_VALUE_2, REGISTER_ACCEPT):
        assert image[offset(address):offset(address) + 2] == b"\xFF\xD0"
    assert image[offset(REGISTER_LINK):offset(REGISTER_LINK) + 9] == bytes.fromhex("6685c00f85b7000000")
    assert image[offset(TAIL_CUTOFF):offset(TAIL_CUTOFF) + 7] == b"\x8B\xCE\xE8" + rel32(TAIL_CUTOFF + 2, 0x7024E4A0)
    assert image[offset(BRIDGE_POST):offset(BRIDGE_POST) + 5] == bytes.fromhex("83fe057410")
    assert image[offset(GRAPH_RUN):offset(GRAPH_RUN) + 12] == bytes.fromhex("8b4c24188b118b423456ffd0")
    assert image[offset(FORCE_RESOLVE):offset(FORCE_RESOLVE) + 8] == bytes.fromhex("578bc6e8bd000000")
    assert image[offset(SOURCE_INDEX):offset(SOURCE_INDEX) + 3] == bytes.fromhex("0fbfff")
    assert image[offset(TRACE_SOURCE_CALL):offset(TRACE_SOURCE_CALL) + 5] == b"\xE8" + rel32(TRACE_SOURCE_CALL, 0x7033E700)
    assert image[offset(TRACE_CONVERT_CALL):offset(TRACE_CONVERT_CALL) + 5] == b"\xE8" + rel32(TRACE_CONVERT_CALL, 0x703950B0)
    assert image[offset(SOURCE_VALIDATE_BRANCH):offset(SOURCE_VALIDATE_BRANCH) + 4] == bytes.fromhex("84c07455")
    assert image[offset(PIXEL_BUFFER_SIZE):offset(PIXEL_BUFFER_SIZE) + 5] == PIXEL_BUFFER_SIZE_BYTES
    assert image[offset(STRIP_SIZE_CALL):offset(STRIP_SIZE_CALL) + 5] == b"\xE8" + rel32(STRIP_SIZE_CALL, 0x702E41A0)
    assert image[offset(STRIP_ALLOC_CALL):offset(STRIP_ALLOC_CALL) + 6] == (
        b"\x50\xE8" + rel32(STRIP_ALLOC_CALL + 1, 0x704A47FA)
    )
    assert image[offset(PIXEL_ALLOC_CALL):offset(PIXEL_ALLOC_CALL) + 6] == (
        b"\x51\xE8" + rel32(PIXEL_ALLOC_CALL + 1, 0x704A47FA)
    )
    assert image[offset(WIDTH_WRITE):offset(WIDTH_WRITE) + 8] == bytes.fromhex("89138b8758040000")
    assert image[offset(HEIGHT_READ):offset(HEIGHT_READ) + 6] == bytes.fromhex("8b40788b55ec")
    assert image[offset(OPERATOR_NEW):offset(OPERATOR_NEW) + 6] == bytes.fromhex("ff25b84a6b70")
    assert image[offset(CONVERT_CALL):offset(CONVERT_CALL) + 7] == (
        b"\x55\x52\xE8" + rel32(CONVERT_CALL + 2, 0x703950B0)
    )
    assert image[offset(DIMENSION_CAP_BRANCH):offset(DIMENSION_CAP_BRANCH) + 6] == DIMENSION_CAP_BRANCH_BYTES
    assert image[offset(CACHE_BUFFER_SIZE):offset(CACHE_BUFFER_SIZE) + 5] == CACHE_BUFFER_SIZE_BYTES
    assert image[offset(TASK_RUN):offset(TASK_RUN) + len(TASK_RUN_BYTES)] == TASK_RUN_BYTES
    assert image[offset(SERVER_WAKE):offset(SERVER_WAKE) + len(SERVER_WAKE_BYTES)] == SERVER_WAKE_BYTES
    assert image[offset(SAVE_PAYLOAD_SETTER):offset(SAVE_PAYLOAD_SETTER) + len(SAVE_PAYLOAD_SETTER_BYTES)] == SAVE_PAYLOAD_SETTER_BYTES
    assert image[offset(SAVE_COUNT_BRANCH):offset(SAVE_COUNT_BRANCH) + len(SAVE_COUNT_BRANCH_BYTES)] == SAVE_COUNT_BRANCH_BYTES
    assert image[offset(SAVE_SOURCE_GATE):offset(SAVE_SOURCE_GATE) + len(SAVE_SOURCE_GATE_BYTES)] == SAVE_SOURCE_GATE_BYTES
    assert image[offset(SAVE_SERIALIZER_GATE):offset(SAVE_SERIALIZER_GATE) + len(SAVE_SERIALIZER_GATE_BYTES)] == SAVE_SERIALIZER_GATE_BYTES
    assert image[offset(SAVE_WRITE_CALL):offset(SAVE_WRITE_CALL) + len(SAVE_WRITE_BYTES)] == SAVE_WRITE_BYTES
    assert image[offset(SAVE_EMITTER_CALL):offset(SAVE_EMITTER_CALL) + len(SAVE_EMITTER_BYTES)] == SAVE_EMITTER_BYTES
    assert image[offset(SAVE_TASK_GATE):offset(SAVE_TASK_GATE) + len(SAVE_TASK_GATE_BYTES)] == SAVE_TASK_GATE_BYTES
    assert image[offset(SAVE_FORMAT_DNG_BRANCH):offset(SAVE_FORMAT_DNG_BRANCH) + len(SAVE_FORMAT_DNG_BRANCH_BYTES)] == SAVE_FORMAT_DNG_BRANCH_BYTES
    assert image[offset(SAVE_FORMAT_JPG_BRANCH):offset(SAVE_FORMAT_JPG_BRANCH) + len(SAVE_FORMAT_JPG_BRANCH_BYTES)] == SAVE_FORMAT_JPG_BRANCH_BYTES
    assert image[offset(SAVE_PREPARE_CALL):offset(SAVE_PREPARE_CALL) + len(SAVE_PREPARE_BYTES)] == SAVE_PREPARE_BYTES
    assert image[offset(RENDER_READY_BRANCH):offset(RENDER_READY_BRANCH) + len(RENDER_READY_BYTES)] == RENDER_READY_BYTES
    assert image[offset(PIPELINE_LUT_CALL):offset(PIPELINE_LUT_CALL) + 5] == (
        b"\xE8" + rel32(PIPELINE_LUT_CALL, 0x702D7500)
    )
    assert image[offset(CONVERTER_CALL):offset(CONVERTER_CALL) + 5] == (
        b"\xE8" + rel32(CONVERTER_CALL, 0x7033EEB0)
    )
    assert image[offset(DEMOSAIC_CALL):offset(DEMOSAIC_CALL) + 5] == (
        b"\xE8" + rel32(DEMOSAIC_CALL, 0x702EDE60)
    )
    assert image[offset(RAW_LOAD_HOOK):offset(RAW_LOAD_HOOK) + len(RAW_LOAD_BYTES)] == RAW_LOAD_BYTES
    assert image[offset(PIPELINE_RGB16_HOOK):offset(PIPELINE_RGB16_HOOK) + len(PIPELINE_RGB16_BYTES)] == PIPELINE_RGB16_BYTES
    assert not any(image[offset(CAVE):offset(CAVE) + CAVE_SIZE])
    assert image[offset(FINAL_RGB8_HOOK):offset(FINAL_RGB8_HOOK) + len(FINAL_RGB8_HOOK_BYTES)] == FINAL_RGB8_HOOK_BYTES
    assert image[offset(ROW_PRE_LUT_HOOK):offset(ROW_PRE_LUT_HOOK) + len(ROW_PRE_LUT_HOOK_BYTES)] == ROW_PRE_LUT_HOOK_BYTES
    assert image[offset(ROW_POST_LUT_HOOK):offset(ROW_POST_LUT_HOOK) + len(ROW_POST_LUT_HOOK_BYTES)] == ROW_POST_LUT_HOOK_BYTES
    assert image[offset(ROW_SOURCE_OBJECT_HOOK):offset(ROW_SOURCE_OBJECT_HOOK) + len(ROW_SOURCE_OBJECT_HOOK_BYTES)] == ROW_SOURCE_OBJECT_HOOK_BYTES
    assert image[offset(ROW_PROVIDER_OBJECT_HOOK):offset(ROW_PROVIDER_OBJECT_HOOK) + len(ROW_PROVIDER_OBJECT_HOOK_BYTES)] == ROW_PROVIDER_OBJECT_HOOK_BYTES
    assert image[offset(ROW_CALLER_HOOK):offset(ROW_CALLER_HOOK) + len(ROW_CALLER_HOOK_BYTES)] == ROW_CALLER_HOOK_BYTES
    assert image[offset(LINE_TARGET_HOOK):offset(LINE_TARGET_HOOK) + len(LINE_TARGET_HOOK_BYTES)] == LINE_TARGET_HOOK_BYTES
    assert image[offset(SOURCE_ROW_HOOK):offset(SOURCE_ROW_HOOK) + len(SOURCE_ROW_HOOK_BYTES)] == SOURCE_ROW_HOOK_BYTES
    assert image[offset(SATURATION_STATE_HOOK):offset(SATURATION_STATE_HOOK) + len(SATURATION_STATE_HOOK_BYTES)] == SATURATION_STATE_HOOK_BYTES
    assert image[offset(LIGHTNESS_STATE_HOOK):offset(LIGHTNESS_STATE_HOOK) + len(LIGHTNESS_STATE_HOOK_BYTES)] == LIGHTNESS_STATE_HOOK_BYTES
    assert image[offset(OUTER_FINAL_HOOK):offset(OUTER_FINAL_HOOK) + len(OUTER_FINAL_HOOK_BYTES)] == OUTER_FINAL_HOOK_BYTES
    assert image[offset(RGB_LUT_HOOK):offset(RGB_LUT_HOOK) + len(RGB_LUT_HOOK_BYTES)] == RGB_LUT_HOOK_BYTES
    assert image[offset(RAW_CORRECTION_HOOK):offset(RAW_CORRECTION_HOOK) + len(RAW_CORRECTION_HOOK_BYTES)] == RAW_CORRECTION_HOOK_BYTES
    assert image[offset(GRADIENT_SLOT0_HOOK):offset(GRADIENT_SLOT0_HOOK) + len(GRADIENT_SLOT0_HOOK_BYTES)] == GRADIENT_SLOT0_HOOK_BYTES
    assert image[offset(GRADIENT_SLOT1_HOOK):offset(GRADIENT_SLOT1_HOOK) + len(GRADIENT_SLOT1_HOOK_BYTES)] == GRADIENT_SLOT1_HOOK_BYTES
    assert image[offset(GRADIENT_7E60_HOOK):offset(GRADIENT_7E60_HOOK) + len(GRADIENT_7E60_HOOK_BYTES)] == GRADIENT_7E60_HOOK_BYTES
    assert image[offset(AP_CALL_HOOK):offset(AP_CALL_HOOK) + len(AP_CALL_HOOK_BYTES)] == AP_CALL_HOOK_BYTES
    assert image[offset(AP_ALT_HOOK):offset(AP_ALT_HOOK) + len(AP_ALT_HOOK_BYTES)] == AP_ALT_HOOK_BYTES
    assert image[offset(DEFECT_CALL_HOOK):offset(DEFECT_CALL_HOOK) + len(DEFECT_CALL_HOOK_BYTES)] == DEFECT_CALL_HOOK_BYTES
    assert image[offset(HOTPIX_CALL_HOOK):offset(HOTPIX_CALL_HOOK) + len(HOTPIX_CALL_HOOK_BYTES)] == HOTPIX_CALL_HOOK_BYTES
    assert image[offset(HOTPIX_CALL_HOOK_2):offset(HOTPIX_CALL_HOOK_2) + len(HOTPIX_CALL_HOOK_2_BYTES)] == HOTPIX_CALL_HOOK_2_BYTES
    assert image[offset(FILTER_CALL_HOOK):offset(FILTER_CALL_HOOK) + len(FILTER_CALL_HOOK_BYTES)] == FILTER_CALL_HOOK_BYTES
    assert image[offset(MID_OUTER_HOOK):offset(MID_OUTER_HOOK) + len(MID_OUTER_HOOK_BYTES)] == MID_OUTER_HOOK_BYTES
    assert image[offset(POST_LOAD_HOOK):offset(POST_LOAD_HOOK) + len(POST_LOAD_HOOK_BYTES)] == POST_LOAD_HOOK_BYTES
    assert image[offset(OUTER_ENTRY_HOOK):offset(OUTER_ENTRY_HOOK) + len(OUTER_ENTRY_HOOK_BYTES)] == OUTER_ENTRY_HOOK_BYTES
    assert image[offset(OUTER_ENTRY_HOOK_2):offset(OUTER_ENTRY_HOOK_2) + len(OUTER_ENTRY_HOOK_2_BYTES)] == OUTER_ENTRY_HOOK_2_BYTES
    assert image[offset(CORRECTION_CALL_HOOK):offset(CORRECTION_CALL_HOOK) + len(CORRECTION_CALL_HOOK_BYTES)] == CORRECTION_CALL_HOOK_BYTES
    assert image[offset(CORRECTION_POST_HOOK):offset(CORRECTION_POST_HOOK) + len(CORRECTION_POST_HOOK_BYTES)] == CORRECTION_POST_HOOK_BYTES

    scan_hook, touch_routine = build_scan_hook(
        native_f440=native_f440, live_manager=native_live_f440, native_dispatch=native_pipeline,
    )
    worker = build_worker()
    launch_task = build_launch_task(leave_wake_open=native_wake)
    trace_source = build_trace_stub(TRACE_SOURCE, 0x7033E700, TRACE_SOURCE_MARKER, touch_routine)
    trace_convert = build_trace_convert_stub(TRACE_CONVERT, 0x703950B0, TRACE_CONVERT_MARKER, touch_routine)
    strip_size_stub = build_strip_size_stub()
    strip_count_stub = build_strip_count_stub(touch_routine)
    full_source_staging_stub = build_full_source_staging_stub()
    full_source_cache_stub = build_full_source_cache_stub()
    pipeline_dump = build_pipeline_dump()
    converter_dump = build_converter_dump()
    mosaic_dump = build_mosaic_dump()
    rgb_chain_start = build_rgb_chain_start()
    raw_load_dump = build_raw_load_dump()
    raw_link_dump = build_raw_link_dump()
    pipeline_rgb16_dump = build_pipeline_rgb16_dump()
    final_rgb8_dump = build_final_rgb8_dump()
    row_pre_lut_dump = build_row_stage_dump(
        ROW_PRE_LUT_DUMP, ROW_PRE_LUT_DUMP_PATH, ROW_PRE_LUT_HOOK, ROW_PRE_LUT_HOOK_BYTES,
    )
    row_post_lut_dump = build_row_stage_dump(
        ROW_POST_LUT_DUMP, ROW_POST_LUT_DUMP_PATH, ROW_POST_LUT_HOOK, ROW_POST_LUT_HOOK_BYTES,
    )
    row_source_object_dump = build_row_stage_dump(
        ROW_SOURCE_OBJECT_DUMP, ROW_SOURCE_OBJECT_DUMP_PATH,
        ROW_SOURCE_OBJECT_HOOK, ROW_SOURCE_OBJECT_HOOK_BYTES, source_offset=0x38, size=0x600,
    )
    row_provider_object_dump = build_row_provider_object_dump()
    row_caller_dump = build_row_caller_dump()
    line_target_dump = build_line_target_dump()
    source_row_dump = build_source_row_dump()
    saturation_state_dump = build_saturation_state_dump()
    lightness_state_dump = build_lightness_state_dump()
    outer_final_dump = build_outer_final_dump()
    rgb_chain_finish = build_rgb_chain_finish()
    rgb_lut_dump = build_rgb_lut_dump()
    raw_correction_dump = build_raw_correction_dump()
    gradient_builder = build_gradient_metadata_dump if gradient_metadata_only else build_gradient_state_dump
    gradient_slot0_dump = gradient_builder(
        GRADIENT_SLOT0_DUMP, GRADIENT_SLOT0_PATH,
        GRADIENT_SLOT0_HOOK, GRADIENT_SLOT0_HOOK_BYTES,
        *( (b"GS0M",) if gradient_metadata_only else () ),
    )
    gradient_slot1_dump = gradient_builder(
        GRADIENT_SLOT1_DUMP, GRADIENT_SLOT1_PATH,
        GRADIENT_SLOT1_HOOK, GRADIENT_SLOT1_HOOK_BYTES,
        *( (b"GS1M",) if gradient_metadata_only else () ),
    )
    gradient_7e60_dump = build_gradient_7e60_dump()
    ap_metadata_only = full_source_trace == "ap-meta"
    ap_call_dump = build_ap_call_dump(
        AP_CALL_DUMP, b"APRE", b"APPO", ap_metadata_only,
    )
    ap_alt_dump = build_ap_call_dump(
        AP_ALT_DUMP, b"AMRE", b"AMPO", ap_metadata_only,
    )
    defect_call_dump = build_defect_call_dump()
    hotpix_call_dump = build_hotpix_call_dump()
    filter_call_dump = build_filter_call_dump()
    mid_outer_dump = build_mid_outer_dump()
    post_load_dump = build_post_load_dump()
    outer_entry_dump = build_outer_entry_dump()
    correction_call_dump, correction_post_dump = build_correction_call_dump()
    strip_alloc_probe = build_call_probe(
        STRIP_ALLOC_PROBE, b"\x50", 0x704A47FA, STRIP_ALLOC_MARKER, STRIP_ALLOC_RETURN_MARKER,
        STRIP_ALLOC_CALL + 6, touch_routine,
    )
    pixel_alloc_probe = build_result_probe(
        PIXEL_ALLOC_PROBE, b"\x51", 0x704A47FA, PIXEL_ALLOC_MARKER, PIXEL_ALLOC_RETURN_MARKER,
        PIXEL_ALLOC_FAILURE_MARKER,
        PIXEL_ALLOC_CALL + 6, touch_routine,
    )
    width_clamp_stub = build_width_clamp_stub()
    height_clamp_stub = build_height_clamp_stub()
    large_alloc_hook = build_large_alloc_hook(touch_routine)
    converter_clamp_stub = build_converter_clamp_stub()
    graph_run_stub = build_graph_run_stub(probe_save=direct_probe_save, native_dispatch=native_pipeline)
    task_run_trace = build_task_run_trace(touch_routine)
    server_wake_trace = build_server_wake_trace(touch_routine)
    save_payload_trace = build_save_payload_trace(touch_routine)
    save_count_trace = build_save_count_trace(touch_routine)
    save_source_gate_trace = build_save_source_gate_trace(touch_routine)
    save_serializer_gate_trace = build_save_serializer_gate_trace(touch_routine)
    save_write_trace = build_save_write_trace(touch_routine)
    save_emitter_trace = build_save_emitter_trace(touch_routine)
    save_task_gate_trace = build_save_task_gate_trace(touch_routine)
    save_format_dng_trace = build_save_format_trace(
        SAVE_FORMAT_DNG_TRACE, SAVE_FORMAT_DNG_MARKER, SAVE_FORMAT_NOT_DNG_MARKER,
        SAVE_FORMAT_DNG_BRANCH + len(SAVE_FORMAT_DNG_BRANCH_BYTES), 0x70398352, touch_routine,
    )
    save_format_jpg_trace = build_save_format_trace(
        SAVE_FORMAT_JPG_TRACE, SAVE_FORMAT_JPG_MARKER, SAVE_FORMAT_TIFF_MARKER,
        SAVE_FORMAT_JPG_BRANCH + len(SAVE_FORMAT_JPG_BRANCH_BYTES), 0x703984F9, touch_routine,
    )
    save_prepare_trace = build_save_prepare_trace(touch_routine)
    render_ready_trace = build_render_ready_trace(touch_routine)
    bounds_trace = build_bounds_trace(touch_routine)
    assert len(strip_alloc_probe) <= PIXEL_ALLOC_PROBE - STRIP_ALLOC_PROBE
    assert len(pixel_alloc_probe) <= STRIP_ALLOC_MARKER - PIXEL_ALLOC_PROBE
    assert len(trace_source) <= TRACE_CONVERT - TRACE_SOURCE
    assert len(trace_convert) <= TRACE_SOURCE_MARKER - TRACE_CONVERT
    assert len(save_format_dng_trace) <= SAVE_FORMAT_JPG_TRACE - SAVE_FORMAT_DNG_TRACE
    assert len(save_format_jpg_trace) <= SAVE_FORMAT_DNG_MARKER - SAVE_FORMAT_JPG_TRACE
    assert len(save_prepare_trace) <= SAVE_PREPARE_PASS_MARKER - SAVE_PREPARE_TRACE
    assert len(render_ready_trace) <= RENDER_READY_PASS_MARKER - RENDER_READY_TRACE
    assert len(strip_size_stub) <= BOUNDS_TRACE - STRIP_SIZE_STUB
    assert len(strip_count_stub) <= STRIP_ALLOC_PROBE - STRIP_COUNT_STUB
    assert len(full_source_staging_stub) <= FULL_SOURCE_CACHE_STUB - FULL_SOURCE_STAGING_STUB
    assert len(full_source_cache_stub) <= CAVE + CAVE_SIZE - FULL_SOURCE_CACHE_STUB
    assert len(pipeline_dump) <= PIPELINE_DUMP_PATH - PIPELINE_DUMP
    assert len(converter_dump) <= CONVERTER_DUMP_PATH - CONVERTER_DUMP
    assert len(mosaic_dump) <= MOSAIC_DUMP_PATH - MOSAIC_DUMP
    assert len(rgb_chain_start) <= MOSAIC_DUMP_PATH - MOSAIC_DUMP
    assert len(raw_load_dump) <= RAW_LOAD_DUMP_PATH - RAW_LOAD_DUMP
    assert len(raw_link_dump) <= RAW_LINK_PATH - RAW_LINK_DUMP
    assert len(pipeline_rgb16_dump) <= PIPELINE_RGB16_DUMP_PATH - PIPELINE_RGB16_DUMP
    assert len(final_rgb8_dump) <= FINAL_RGB8_DUMP_PATH - FINAL_RGB8_DUMP
    assert len(row_pre_lut_dump) <= ROW_PRE_LUT_DUMP_PATH - ROW_PRE_LUT_DUMP
    assert len(row_post_lut_dump) <= ROW_POST_LUT_DUMP_PATH - ROW_POST_LUT_DUMP
    assert len(row_source_object_dump) <= ROW_SOURCE_OBJECT_DUMP_PATH - ROW_SOURCE_OBJECT_DUMP
    assert len(row_provider_object_dump) <= ROW_PROVIDER_OBJECT_DUMP_PATH - ROW_PROVIDER_OBJECT_DUMP
    assert len(row_caller_dump) <= ROW_CALLER_DUMP_PATH - ROW_CALLER_DUMP
    assert len(line_target_dump) <= LINE_TARGET_DUMP_PATH - LINE_TARGET_DUMP
    assert len(source_row_dump) <= SOURCE_ROW_DUMP_PATH - SOURCE_ROW_DUMP
    assert len(saturation_state_dump) <= SATURATION_STATE_DUMP_PATH - SATURATION_STATE_DUMP
    assert len(lightness_state_dump) <= LIGHTNESS_STATE_DUMP_PATH - LIGHTNESS_STATE_DUMP
    assert len(outer_final_dump) <= SOURCE_ROW_DUMP_PATH - SOURCE_ROW_DUMP
    assert len(rgb_chain_finish) <= DEMOSAIC_POST_PATH - RGB_CHAIN_FINISH
    assert len("C:\\R00000000.bin\0".encode("utf-16le")) <= RGB_CHAIN_HEX_TABLE - RGB_CHAIN_PATH
    assert len(rgb_lut_dump) <= RGB_LUT_DUMP_PATH - RGB_LUT_DUMP
    assert len(raw_correction_dump) <= RAW_CORRECTION_DUMP_PATH - RAW_CORRECTION_DUMP
    assert len(gradient_slot0_dump) <= GRADIENT_SLOT0_PATH - GRADIENT_SLOT0_DUMP
    assert len(gradient_slot1_dump) <= GRADIENT_SLOT1_PATH - GRADIENT_SLOT1_DUMP
    assert len(gradient_7e60_dump) <= GRADIENT_7E60_FLAG - GRADIENT_7E60_DUMP
    assert len(ap_call_dump) <= AP_CALL_PATH - AP_CALL_DUMP
    assert len(ap_alt_dump) <= CAVE + 0xD00 - AP_ALT_DUMP
    assert len(defect_call_dump) <= DEFECT_CALL_PATH - DEFECT_CALL_DUMP
    assert len(hotpix_call_dump) <= HOTPIX_CALL_PATH - HOTPIX_CALL_DUMP
    assert len(filter_call_dump) <= FILTER_CALL_PATH - FILTER_CALL_DUMP
    assert len(mid_outer_dump) <= MID_OUTER_PATH - MID_OUTER_DUMP
    assert len(post_load_dump) <= POST_LOAD_PATH - POST_LOAD_DUMP
    assert len(outer_entry_dump) <= OUTER_ENTRY_PATH - OUTER_ENTRY_DUMP
    assert len(correction_call_dump) <= CORRECTION_CALL_PATH - CORRECTION_CALL_DUMP
    assert len(correction_post_dump) <= CAVE + 0xC00 - CORRECTION_POST_DUMP
    assert len(bounds_trace) <= BOUNDS_SOURCE_PATH - BOUNDS_TRACE
    assert len(width_clamp_stub) <= HEIGHT_CLAMP_STUB - WIDTH_CLAMP_STUB
    assert len(height_clamp_stub) <= CAVE + CAVE_SIZE - HEIGHT_CLAMP_STUB
    cave = bytearray(CAVE_SIZE)
    cave[SCAN_CAVE - CAVE:SCAN_CAVE - CAVE + len(scan_hook)] = scan_hook
    cave[WORKER - CAVE:WORKER - CAVE + len(worker)] = worker
    cave[LAUNCH_CAVE - CAVE:LAUNCH_CAVE - CAVE + len(launch_task)] = launch_task
    cave[TRACE_SOURCE - CAVE:TRACE_SOURCE - CAVE + len(trace_source)] = trace_source
    cave[TRACE_CONVERT - CAVE:TRACE_CONVERT - CAVE + len(trace_convert)] = trace_convert
    cave[STRIP_SIZE_STUB - CAVE:STRIP_SIZE_STUB - CAVE + len(strip_size_stub)] = strip_size_stub
    if trace_strip_count:
        cave[STRIP_COUNT_STUB - CAVE:STRIP_COUNT_STUB - CAVE + len(strip_count_stub)] = strip_count_stub
        value = "C:\\S00000000\0".encode("utf-16le")
        cave[STRIP_COUNT_PATH - CAVE:STRIP_COUNT_PATH - CAVE + len(value)] = value
        cave[STRIP_COUNT_HEX_TABLE - CAVE:STRIP_COUNT_HEX_TABLE - CAVE + 16] = b"0123456789ABCDEF"
    if full_source:
        cave[FULL_SOURCE_STAGING_STUB - CAVE:FULL_SOURCE_STAGING_STUB - CAVE + len(full_source_staging_stub)] = full_source_staging_stub
        cave[FULL_SOURCE_CACHE_STUB - CAVE:FULL_SOURCE_CACHE_STUB - CAVE + len(full_source_cache_stub)] = full_source_cache_stub
    cave[GRAPH_RUN_CAVE - CAVE:GRAPH_RUN_CAVE - CAVE + len(graph_run_stub)] = graph_run_stub
    if trace_task_run:
        cave[TASK_RUN_TRACE - CAVE:TASK_RUN_TRACE - CAVE + len(task_run_trace)] = task_run_trace
    if native_pipeline and not trace_save_count and not trace_save_gates and not trace_save_emitter and not trace_save_task_gates and not trace_save_format and not trace_save_prepare and not trace_render_ready:
        cave[SAVE_PAYLOAD_TRACE - CAVE:SAVE_PAYLOAD_TRACE - CAVE + len(save_payload_trace)] = save_payload_trace
    if trace_save_count:
        cave[SAVE_COUNT_TRACE - CAVE:SAVE_COUNT_TRACE - CAVE + len(save_count_trace)] = save_count_trace
    if trace_save_gates:
        cave[SAVE_SOURCE_GATE_TRACE - CAVE:SAVE_SOURCE_GATE_TRACE - CAVE + len(save_source_gate_trace)] = save_source_gate_trace
        cave[SAVE_SERIALIZER_GATE_TRACE - CAVE:SAVE_SERIALIZER_GATE_TRACE - CAVE + len(save_serializer_gate_trace)] = save_serializer_gate_trace
    if trace_save_emitter:
        cave[SAVE_EMITTER_TRACE - CAVE:SAVE_EMITTER_TRACE - CAVE + len(save_emitter_trace)] = save_emitter_trace
    if trace_save_task_gates:
        cave[SAVE_TASK_GATE_TRACE - CAVE:SAVE_TASK_GATE_TRACE - CAVE + len(save_task_gate_trace)] = save_task_gate_trace
    if trace_save_format:
        cave[SAVE_FORMAT_DNG_TRACE - CAVE:SAVE_FORMAT_DNG_TRACE - CAVE + len(save_format_dng_trace)] = save_format_dng_trace
        cave[SAVE_FORMAT_JPG_TRACE - CAVE:SAVE_FORMAT_JPG_TRACE - CAVE + len(save_format_jpg_trace)] = save_format_jpg_trace
    if trace_save_prepare:
        cave[SAVE_PREPARE_TRACE - CAVE:SAVE_PREPARE_TRACE - CAVE + len(save_prepare_trace)] = save_prepare_trace
    if trace_render_ready:
        cave[RENDER_READY_TRACE - CAVE:RENDER_READY_TRACE - CAVE + len(render_ready_trace)] = render_ready_trace
    if trace_bounds:
        cave[BOUNDS_TRACE - CAVE:BOUNDS_TRACE - CAVE + len(bounds_trace)] = bounds_trace
        for address, prefix in (
            (BOUNDS_SOURCE_PATH, "L"), (BOUNDS_PERIOD_PATH, "M"),
            (BOUNDS_LOWER_PATH, "N"), (BOUNDS_UPPER_PATH, "O"),
        ):
            value = f"C:\\{prefix}00000000\0".encode("utf-16le")
            cave[address - CAVE:address - CAVE + len(value)] = value
        cave[BOUNDS_HEX_TABLE - CAVE:BOUNDS_HEX_TABLE - CAVE + 16] = b"0123456789ABCDEF"
    if dump_pipeline:
        cave[PIPELINE_DUMP - CAVE:PIPELINE_DUMP - CAVE + len(pipeline_dump)] = pipeline_dump
        value = "C:\\pipeline.bin\0".encode("utf-16le")
        cave[PIPELINE_DUMP_PATH - CAVE:PIPELINE_DUMP_PATH - CAVE + len(value)] = value
        cave[CONVERTER_DUMP - CAVE:CONVERTER_DUMP - CAVE + len(converter_dump)] = converter_dump
        value = "C:\\render.bin\0".encode("utf-16le")
        cave[CONVERTER_DUMP_PATH - CAVE:CONVERTER_DUMP_PATH - CAVE + len(value)] = value
        cave[MOSAIC_DUMP - CAVE:MOSAIC_DUMP - CAVE + len(mosaic_dump)] = mosaic_dump
        value = "C:\\mosaic.bin\0".encode("utf-16le")
        cave[MOSAIC_DUMP_PATH - CAVE:MOSAIC_DUMP_PATH - CAVE + len(value)] = value
        cave[RAW_LOAD_DUMP - CAVE:RAW_LOAD_DUMP - CAVE + len(raw_load_dump)] = raw_load_dump
        value = "C:\\raw-load.bin\0".encode("utf-16le")
        cave[RAW_LOAD_DUMP_PATH - CAVE:RAW_LOAD_DUMP_PATH - CAVE + len(value)] = value
        value = "C:\\demosaic.bin\0".encode("utf-16le")
        cave[DEMOSAIC_POST_PATH - CAVE:DEMOSAIC_POST_PATH - CAVE + len(value)] = value
        cave[PIPELINE_RGB16_DUMP - CAVE:PIPELINE_RGB16_DUMP - CAVE + len(pipeline_rgb16_dump)] = pipeline_rgb16_dump
        value = "C:\\pipeline-rgb16.bin\0".encode("utf-16le")
        cave[PIPELINE_RGB16_DUMP_PATH - CAVE:PIPELINE_RGB16_DUMP_PATH - CAVE + len(value)] = value
        cave[FINAL_RGB8_DUMP - CAVE:FINAL_RGB8_DUMP - CAVE + len(final_rgb8_dump)] = final_rgb8_dump
        value = "C:\\final-rgb16-row.bin\0".encode("utf-16le")
        cave[FINAL_RGB8_DUMP_PATH - CAVE:FINAL_RGB8_DUMP_PATH - CAVE + len(value)] = value
        cave[ROW_PRE_LUT_DUMP - CAVE:ROW_PRE_LUT_DUMP - CAVE + len(row_pre_lut_dump)] = row_pre_lut_dump
        value = "C:\\row-pre-lut.bin\0".encode("utf-16le")
        cave[ROW_PRE_LUT_DUMP_PATH - CAVE:ROW_PRE_LUT_DUMP_PATH - CAVE + len(value)] = value
        cave[ROW_POST_LUT_DUMP - CAVE:ROW_POST_LUT_DUMP - CAVE + len(row_post_lut_dump)] = row_post_lut_dump
        value = "C:\\row-post-lut.bin\0".encode("utf-16le")
        cave[ROW_POST_LUT_DUMP_PATH - CAVE:ROW_POST_LUT_DUMP_PATH - CAVE + len(value)] = value
        cave[ROW_SOURCE_OBJECT_DUMP - CAVE:ROW_SOURCE_OBJECT_DUMP - CAVE + len(row_source_object_dump)] = row_source_object_dump
        value = "C:\\row-provider-live.bin\0".encode("utf-16le")
        cave[ROW_SOURCE_OBJECT_DUMP_PATH - CAVE:ROW_SOURCE_OBJECT_DUMP_PATH - CAVE + len(value)] = value
        cave[ROW_PROVIDER_OBJECT_DUMP - CAVE:ROW_PROVIDER_OBJECT_DUMP - CAVE + len(row_provider_object_dump)] = row_provider_object_dump
        value = "C:\\row-provider-object.bin\0".encode("utf-16le")
        cave[ROW_PROVIDER_OBJECT_DUMP_PATH - CAVE:ROW_PROVIDER_OBJECT_DUMP_PATH - CAVE + len(value)] = value
        cave[ROW_CALLER_DUMP - CAVE:ROW_CALLER_DUMP - CAVE + len(row_caller_dump)] = row_caller_dump
        value = "C:\\row-caller.bin\0".encode("utf-16le")
        cave[ROW_CALLER_DUMP_PATH - CAVE:ROW_CALLER_DUMP_PATH - CAVE + len(value)] = value
    if trace_line_target:
        cave[LINE_TARGET_DUMP - CAVE:LINE_TARGET_DUMP - CAVE + len(line_target_dump)] = line_target_dump
        value = "C:\\line-target.bin\0".encode("utf-16le")
        cave[LINE_TARGET_DUMP_PATH - CAVE:LINE_TARGET_DUMP_PATH - CAVE + len(value)] = value
    if trace_source_row:
        cave[SOURCE_ROW_DUMP - CAVE:SOURCE_ROW_DUMP - CAVE + len(source_row_dump)] = source_row_dump
        value = "C:\\source-rgb16-row.bin\0".encode("utf-16le")
        cave[SOURCE_ROW_DUMP_PATH - CAVE:SOURCE_ROW_DUMP_PATH - CAVE + len(value)] = value
    if trace_saturation_state:
        cave[SATURATION_STATE_DUMP - CAVE:SATURATION_STATE_DUMP - CAVE + len(saturation_state_dump)] = saturation_state_dump
        value = "C:\\saturation-state.bin\0".encode("utf-16le")
        cave[SATURATION_STATE_DUMP_PATH - CAVE:SATURATION_STATE_DUMP_PATH - CAVE + len(value)] = value
    if trace_lightness_state:
        cave[LIGHTNESS_STATE_DUMP - CAVE:LIGHTNESS_STATE_DUMP - CAVE + len(lightness_state_dump)] = lightness_state_dump
        value = "C:\\lightness-state.bin\0".encode("utf-16le")
        cave[LIGHTNESS_STATE_DUMP_PATH - CAVE:LIGHTNESS_STATE_DUMP_PATH - CAVE + len(value)] = value
    if trace_rgb_pair:
        cave[SOURCE_ROW_DUMP - CAVE:SOURCE_ROW_DUMP - CAVE + len(outer_final_dump)] = outer_final_dump
        cave[MOSAIC_DUMP - CAVE:MOSAIC_DUMP - CAVE + len(rgb_chain_start)] = rgb_chain_start
        value = "C:\\R00000000.bin\0".encode("utf-16le")
        cave[RGB_CHAIN_PATH - CAVE:RGB_CHAIN_PATH - CAVE + len(value)] = value
        cave[RGB_CHAIN_HEX_TABLE - CAVE:RGB_CHAIN_HEX_TABLE - CAVE + 16] = b"0123456789ABCDEF"
        cave[RGB_CHAIN_FINISH - CAVE:RGB_CHAIN_FINISH - CAVE + len(rgb_chain_finish)] = rgb_chain_finish
    if trace_rgb_luts:
        cave[RGB_LUT_DUMP - CAVE:RGB_LUT_DUMP - CAVE + len(rgb_lut_dump)] = rgb_lut_dump
        value = "C:\\rgb-luts.bin\0".encode("utf-16le")
        cave[RGB_LUT_DUMP_PATH - CAVE:RGB_LUT_DUMP_PATH - CAVE + len(value)] = value
    if trace_raw_correction:
        cave[RAW_CORRECTION_DUMP - CAVE:RAW_CORRECTION_DUMP - CAVE + len(raw_correction_dump)] = raw_correction_dump
        value = "C:\\raw-correction-state.bin\0".encode("utf-16le")
        cave[RAW_CORRECTION_DUMP_PATH - CAVE:RAW_CORRECTION_DUMP_PATH - CAVE + len(value)] = value
    if trace_gradient_state:
        cave[GRADIENT_SLOT0_DUMP - CAVE:GRADIENT_SLOT0_DUMP - CAVE + len(gradient_slot0_dump)] = gradient_slot0_dump
        value = "C:\\gradient-slot0.bin\0".encode("utf-16le")
        cave[GRADIENT_SLOT0_PATH - CAVE:GRADIENT_SLOT0_PATH - CAVE + len(value)] = value
        cave[GRADIENT_SLOT1_DUMP - CAVE:GRADIENT_SLOT1_DUMP - CAVE + len(gradient_slot1_dump)] = gradient_slot1_dump
        value = "C:\\gradient-slot1.bin\0".encode("utf-16le")
        cave[GRADIENT_SLOT1_PATH - CAVE:GRADIENT_SLOT1_PATH - CAVE + len(value)] = value
    if trace_gradient_7e60:
        cave[GRADIENT_7E60_DUMP - CAVE:GRADIENT_7E60_DUMP - CAVE + len(gradient_7e60_dump)] = gradient_7e60_dump
        value = "C:\\gradient-7e60-check.bin\0".encode("utf-16le")
        cave[GRADIENT_7E60_PATH - CAVE:GRADIENT_7E60_PATH - CAVE + len(value)] = value
    if trace_ap_call:
        cave[AP_CALL_DUMP - CAVE:AP_CALL_DUMP - CAVE + len(ap_call_dump)] = ap_call_dump
        cave[AP_ALT_DUMP - CAVE:AP_ALT_DUMP - CAVE + len(ap_alt_dump)] = ap_alt_dump
        value = "C:\\ap-chain.bin\0".encode("utf-16le")
        cave[AP_CALL_PATH - CAVE:AP_CALL_PATH - CAVE + len(value)] = value
        cave[RAW_LINK_DUMP - CAVE:RAW_LINK_DUMP - CAVE + len(raw_link_dump)] = raw_link_dump
        value = "C:\\raw-chain.bin\0".encode("utf-16le")
        cave[RAW_LINK_PATH - CAVE:RAW_LINK_PATH - CAVE + len(value)] = value
    if trace_defect_call:
        cave[AP_CALL_DUMP - CAVE:AP_CALL_DUMP - CAVE + len(ap_call_dump)] = ap_call_dump
        value = "C:\\ap-chain.bin\0".encode("utf-16le")
        cave[AP_CALL_PATH - CAVE:AP_CALL_PATH - CAVE + len(value)] = value
        cave[RAW_LINK_DUMP - CAVE:RAW_LINK_DUMP - CAVE + len(raw_link_dump)] = raw_link_dump
        value = "C:\\raw-chain.bin\0".encode("utf-16le")
        cave[RAW_LINK_PATH - CAVE:RAW_LINK_PATH - CAVE + len(value)] = value
        cave[MID_OUTER_DUMP - CAVE:MID_OUTER_DUMP - CAVE + len(mid_outer_dump)] = mid_outer_dump
        value = "C:\\mid-chain.bin\0".encode("utf-16le")
        cave[MID_OUTER_PATH - CAVE:MID_OUTER_PATH - CAVE + len(value)] = value
        cave[POST_LOAD_DUMP - CAVE:POST_LOAD_DUMP - CAVE + len(post_load_dump)] = post_load_dump
        value = "C:\\load-chain.bin\0".encode("utf-16le")
        cave[POST_LOAD_PATH - CAVE:POST_LOAD_PATH - CAVE + len(value)] = value
        cave[OUTER_ENTRY_DUMP - CAVE:OUTER_ENTRY_DUMP - CAVE + len(outer_entry_dump)] = outer_entry_dump
        value = "C:\\outer-chain.bin\0".encode("utf-16le")
        cave[OUTER_ENTRY_PATH - CAVE:OUTER_ENTRY_PATH - CAVE + len(value)] = value
    if trace_hotpix_call:
        cave[HOTPIX_CALL_DUMP - CAVE:HOTPIX_CALL_DUMP - CAVE + len(hotpix_call_dump)] = hotpix_call_dump
        value = "C:\\hotpix-chain.bin\0".encode("utf-16le")
        cave[HOTPIX_CALL_PATH - CAVE:HOTPIX_CALL_PATH - CAVE + len(value)] = value
    if trace_filter_call:
        cave[FILTER_CALL_DUMP - CAVE:FILTER_CALL_DUMP - CAVE + len(filter_call_dump)] = filter_call_dump
        value = "C:\\filter-chain.bin\0".encode("utf-16le")
        cave[FILTER_CALL_PATH - CAVE:FILTER_CALL_PATH - CAVE + len(value)] = value
    if trace_correction_call:
        cave[CORRECTION_CALL_DUMP - CAVE:CORRECTION_CALL_DUMP - CAVE + len(correction_call_dump)] = correction_call_dump
        cave[CORRECTION_POST_DUMP - CAVE:CORRECTION_POST_DUMP - CAVE + len(correction_post_dump)] = correction_post_dump
        value = "C:\\correction-chain.bin\0".encode("utf-16le")
        cave[CORRECTION_CALL_PATH - CAVE:CORRECTION_CALL_PATH - CAVE + len(value)] = value
    if trace_save_write:
        cave[SAVE_WRITE_TRACE - CAVE:SAVE_WRITE_TRACE - CAVE + len(save_write_trace)] = save_write_trace
    if probe_alloc:
        cave[STRIP_ALLOC_PROBE - CAVE:STRIP_ALLOC_PROBE - CAVE + len(strip_alloc_probe)] = strip_alloc_probe
        cave[PIXEL_ALLOC_PROBE - CAVE:PIXEL_ALLOC_PROBE - CAVE + len(pixel_alloc_probe)] = pixel_alloc_probe
    if clamp_dimensions:
        cave[WIDTH_CLAMP_STUB - CAVE:WIDTH_CLAMP_STUB - CAVE + len(width_clamp_stub)] = width_clamp_stub
        cave[HEIGHT_CLAMP_STUB - CAVE:HEIGHT_CLAMP_STUB - CAVE + len(height_clamp_stub)] = height_clamp_stub
    if probe_global_alloc:
        cave[LARGE_ALLOC_HOOK - CAVE:LARGE_ALLOC_HOOK - CAVE + len(large_alloc_hook)] = large_alloc_hook
        cave[LARGE_ALLOC_PATH - CAVE:LARGE_ALLOC_PATH - CAVE + len("C:\\l00000000\0".encode("utf-16le"))] = "C:\\l00000000\0".encode("utf-16le")
        cave[HEX_TABLE - CAVE:HEX_TABLE - CAVE + 16] = b"0123456789ABCDEF"
    if clamp_converter:
        cave[CONVERT_CLAMP_STUB - CAVE:CONVERT_CLAMP_STUB - CAVE + len(converter_clamp_stub)] = converter_clamp_stub
    cave[SOURCE - CAVE:SOURCE - CAVE + len(SOURCE_BYTES)] = SOURCE_BYTES
    cave[DESTINATION - CAVE:DESTINATION - CAVE + len(DESTINATION_BYTES)] = DESTINATION_BYTES
    for address, name in (
        (ENTRY_MARKER, "e"), (APP_MARKER, "a"), (OWNER_MARKER, "o"), (ALLOC_MARKER, "n"),
        (SINGLETON_MARKER, "s"),
        (WORKER_MARKER, "w"), (TAIL_MARKER, "t"),
        (MANAGER_MARKER, "m"), (RETURN_MARKER, "q"),
        (TRACE_SOURCE_MARKER, "x"), (TRACE_CONVERT_MARKER, "c"),
        (SAVE_WRITE_MARKER, "y"), (SAVE_PAYLOAD_MARKER, "p"),
    ):
        value = marker_bytes(name)
        cave[address - CAVE:address - CAVE + len(value)] = value
    if trace_task_run:
        for address, name in (
            (TASK_RUN_MARKER, "i"), (TASK_RUN_ZERO_MARKER, "z"),
            (TASK_RUN_NONZERO_MARKER, "j"),
        ):
            value = marker_bytes(name)
            cave[address - CAVE:address - CAVE + len(value)] = value
    if trace_save_count:
        for address, name in ((SAVE_COUNT_ONE_MARKER, "f"), (SAVE_COUNT_MANY_MARKER, "k")):
            value = marker_bytes(name)
            cave[address - CAVE:address - CAVE + len(value)] = value
    if trace_save_gates:
        for address, name in (
            (SAVE_SOURCE_GATE_PASS_MARKER, "g"), (SAVE_SOURCE_GATE_FAIL_MARKER, "l"),
            (SAVE_SERIALIZER_GATE_PASS_MARKER, "r"), (SAVE_SERIALIZER_GATE_FAIL_MARKER, "h"),
        ):
            value = marker_bytes(name)
            cave[address - CAVE:address - CAVE + len(value)] = value
    if trace_save_emitter:
        for address, name in (
            (SAVE_EMITTER_NOT_READY_MARKER, "b"), (SAVE_EMITTER_READY_MARKER, "u"),
            (SAVE_EMITTER_SUCCESS_MARKER, "d"), (SAVE_EMITTER_FAILURE_MARKER, "h"),
        ):
            value = marker_bytes(name)
            cave[address - CAVE:address - CAVE + len(value)] = value
    if trace_save_task_gates:
        for address, name in (
            (SAVE_TASK_PAYLOAD_FAIL_MARKER, "i"), (SAVE_TASK_CONFIG_FAIL_MARKER, "z"),
            (SAVE_TASK_STATE_FAIL_MARKER, "j"), (SAVE_TASK_PASS_MARKER, "v"),
        ):
            value = marker_bytes(name)
            cave[address - CAVE:address - CAVE + len(value)] = value
    if trace_save_format:
        for address, name in (
            (SAVE_FORMAT_DNG_MARKER, "d"), (SAVE_FORMAT_NOT_DNG_MARKER, "n"),
            (SAVE_FORMAT_JPG_MARKER, "j"), (SAVE_FORMAT_TIFF_MARKER, "t"),
        ):
            value = marker_bytes(name)
            cave[address - CAVE:address - CAVE + len(value)] = value
    if trace_save_prepare:
        for address, name in ((SAVE_PREPARE_PASS_MARKER, "g"), (SAVE_PREPARE_FAIL_MARKER, "l")):
            value = marker_bytes(name)
            cave[address - CAVE:address - CAVE + len(value)] = value
    if trace_render_ready:
        for address, name in (
            (RENDER_READY_PASS_MARKER, "g"), (RENDER_READY_METADATA_FAIL_MARKER, "l"),
            (RENDER_READY_BOUNDS_FAIL_MARKER, "h"),
        ):
            value = marker_bytes(name)
            cave[address - CAVE:address - CAVE + len(value)] = value
    if probe_alloc:
        for address, name in (
            (STRIP_ALLOC_MARKER, "r"), (PIXEL_ALLOC_MARKER, "u"),
            (STRIP_ALLOC_RETURN_MARKER, "b"), (PIXEL_ALLOC_RETURN_MARKER, "d"),
            (PIXEL_ALLOC_FAILURE_MARKER, "h"),
        ):
            value = marker_bytes(name)
            cave[address - CAVE:address - CAVE + len(value)] = value
    image[offset(CAVE):offset(CAVE) + CAVE_SIZE] = cave

    reloc = next(section for section in pe.sections if section.Name.rstrip(b"\0") == b".reloc")
    assert reloc.Characteristics == 0x42000040
    struct.pack_into("<I", image, reloc.get_file_offset() + 36, 0xE0000040)
    image[offset(SCAN_HOOK):offset(SCAN_HOOK) + len(SCAN_BYTES)] = (
        b"\xE9" + rel32(SCAN_HOOK, SCAN_CAVE) + b"\x90" * (len(SCAN_BYTES) - 5)
    )
    image[offset(BLOCKING_CALLBACK):offset(BLOCKING_CALLBACK) + 9] = b"\x33\xC0" + b"\x90" * 7
    image[offset(BASE_CUTOFF):offset(BASE_CUTOFF) + 5] = b"\x90" * 5
    image[offset(FORMAT_QUERY):offset(FORMAT_QUERY) + 5] = b"\x33\xC0" + b"\x90" * 3
    if not native_pipeline:
        image[offset(LAUNCH_TASK):offset(LAUNCH_TASK) + 5] = b"\xE9" + rel32(LAUNCH_TASK, LAUNCH_CAVE)
        image[offset(TASK_REGISTER):offset(TASK_REGISTER) + 6] = b"\xE9" + rel32(TASK_REGISTER, WORKER) + b"\x90"
        for address in (REGISTER_VALUE_1, REGISTER_VALUE_2, REGISTER_ACCEPT):
            image[offset(address):offset(address) + 2] = b"\x33\xC0"
        image[offset(REGISTER_LINK):offset(REGISTER_LINK) + 9] = (
            b"\xE9" + rel32(REGISTER_LINK, 0x703961A5) + b"\x90" * 4
        )
    if not native_pipeline:
        image[offset(TAIL_CUTOFF):offset(TAIL_CUTOFF) + 7] = (
            b"\xE9" + rel32(TAIL_CUTOFF, 0x70438C44) + b"\x90" * 2
        )
    if not native_pipeline:
        image[offset(BRIDGE_POST):offset(BRIDGE_POST) + 5] = b"\xE9" + rel32(BRIDGE_POST, 0x7024F40A)
        image[offset(FORCE_RESOLVE):offset(FORCE_RESOLVE) + 8] = (
            b"\xA1" + struct.pack("<I", TASK) + b"\x90" * 3
        )
    if not native_pipeline:
        image[offset(SOURCE_INDEX):offset(SOURCE_INDEX) + 3] = b"\x33\xFF\x90"
    else:
        assert image[offset(SOURCE_INDEX):offset(SOURCE_INDEX) + 3] == bytes.fromhex("0fbfff")
    image[offset(TRACE_SOURCE_CALL):offset(TRACE_SOURCE_CALL) + 5] = b"\xE8" + rel32(TRACE_SOURCE_CALL, TRACE_SOURCE)
    image[offset(TRACE_CONVERT_CALL):offset(TRACE_CONVERT_CALL) + 5] = b"\xE8" + rel32(TRACE_CONVERT_CALL, TRACE_CONVERT)
    if not native_strip:
        strip_size_target = STRIP_COUNT_STUB if trace_strip_count else STRIP_SIZE_STUB
        image[offset(STRIP_SIZE_CALL):offset(STRIP_SIZE_CALL) + 5] = b"\xE8" + rel32(STRIP_SIZE_CALL, strip_size_target)
    if full_source:
        image[offset(PIXEL_BUFFER_SIZE):offset(PIXEL_BUFFER_SIZE) + 5] = (
            b"\xE9" + rel32(PIXEL_BUFFER_SIZE, FULL_SOURCE_STAGING_STUB)
        )
        image[offset(DIMENSION_CAP_BRANCH):offset(DIMENSION_CAP_BRANCH) + 6] = (
            b"\xE9" + rel32(DIMENSION_CAP_BRANCH, DIMENSION_CAP_CONTINUE) + b"\x90"
        )
        image[offset(CACHE_BUFFER_SIZE):offset(CACHE_BUFFER_SIZE) + 5] = (
            b"\xE9" + rel32(CACHE_BUFFER_SIZE, FULL_SOURCE_CACHE_STUB)
        )
    if dump_pipeline:
        image[offset(PIPELINE_LUT_CALL):offset(PIPELINE_LUT_CALL) + 5] = (
            b"\xE8" + rel32(PIPELINE_LUT_CALL, PIPELINE_DUMP)
        )
        image[offset(CONVERTER_CALL):offset(CONVERTER_CALL) + 5] = (
            b"\xE8" + rel32(CONVERTER_CALL, CONVERTER_DUMP)
        )
        image[offset(DEMOSAIC_CALL):offset(DEMOSAIC_CALL) + 5] = (
            b"\xE8" + rel32(DEMOSAIC_CALL, MOSAIC_DUMP)
        )
        image[offset(RAW_LOAD_HOOK):offset(RAW_LOAD_HOOK) + len(RAW_LOAD_BYTES)] = (
            b"\xE8" + rel32(RAW_LOAD_HOOK, RAW_LOAD_DUMP)
            + b"\x90" * (len(RAW_LOAD_BYTES) - 5)
        )
        image[offset(PIPELINE_RGB16_HOOK):offset(PIPELINE_RGB16_HOOK) + len(PIPELINE_RGB16_BYTES)] = (
            b"\xE9" + rel32(PIPELINE_RGB16_HOOK, PIPELINE_RGB16_DUMP)
            + b"\x90" * (len(PIPELINE_RGB16_BYTES) - 5)
        )
        image[offset(FINAL_RGB8_HOOK):offset(FINAL_RGB8_HOOK) + len(FINAL_RGB8_HOOK_BYTES)] = (
            b"\xE9" + rel32(FINAL_RGB8_HOOK, FINAL_RGB8_DUMP)
        )
        image[offset(ROW_PRE_LUT_HOOK):offset(ROW_PRE_LUT_HOOK) + len(ROW_PRE_LUT_HOOK_BYTES)] = (
            b"\xE9" + rel32(ROW_PRE_LUT_HOOK, ROW_PRE_LUT_DUMP) + b"\x90"
        )
        image[offset(ROW_POST_LUT_HOOK):offset(ROW_POST_LUT_HOOK) + len(ROW_POST_LUT_HOOK_BYTES)] = (
            b"\xE9" + rel32(ROW_POST_LUT_HOOK, ROW_POST_LUT_DUMP) + b"\x90"
        )
        image[offset(ROW_SOURCE_OBJECT_HOOK):offset(ROW_SOURCE_OBJECT_HOOK) + len(ROW_SOURCE_OBJECT_HOOK_BYTES)] = (
            b"\xE9" + rel32(ROW_SOURCE_OBJECT_HOOK, ROW_SOURCE_OBJECT_DUMP) + b"\x90"
        )
        image[offset(ROW_PROVIDER_OBJECT_HOOK):offset(ROW_PROVIDER_OBJECT_HOOK) + len(ROW_PROVIDER_OBJECT_HOOK_BYTES)] = (
            b"\xE9" + rel32(ROW_PROVIDER_OBJECT_HOOK, ROW_PROVIDER_OBJECT_DUMP)
        )
        image[offset(ROW_CALLER_HOOK):offset(ROW_CALLER_HOOK) + len(ROW_CALLER_HOOK_BYTES)] = (
            b"\xE9" + rel32(ROW_CALLER_HOOK, ROW_CALLER_DUMP)
        )
    if trace_line_target:
        image[offset(LINE_TARGET_HOOK):offset(LINE_TARGET_HOOK) + len(LINE_TARGET_HOOK_BYTES)] = (
            b"\xE9" + rel32(LINE_TARGET_HOOK, LINE_TARGET_DUMP) + b"\x90"
        )
    if trace_source_row:
        image[offset(SOURCE_ROW_HOOK):offset(SOURCE_ROW_HOOK) + len(SOURCE_ROW_HOOK_BYTES)] = (
            b"\xE9" + rel32(SOURCE_ROW_HOOK, SOURCE_ROW_DUMP) + b"\x90"
        )
    if trace_saturation_state:
        image[offset(SATURATION_STATE_HOOK):offset(SATURATION_STATE_HOOK) + len(SATURATION_STATE_HOOK_BYTES)] = (
            b"\xE9" + rel32(SATURATION_STATE_HOOK, SATURATION_STATE_DUMP) + b"\x90"
        )
    if trace_lightness_state:
        image[offset(LIGHTNESS_STATE_HOOK):offset(LIGHTNESS_STATE_HOOK) + len(LIGHTNESS_STATE_HOOK_BYTES)] = (
            b"\xE9" + rel32(LIGHTNESS_STATE_HOOK, LIGHTNESS_STATE_DUMP)
        )
    if trace_rgb_pair:
        image[offset(DEMOSAIC_CALL):offset(DEMOSAIC_CALL) + 5] = (
            b"\xE8" + rel32(DEMOSAIC_CALL, MOSAIC_DUMP)
        )
        if not RGB_CHAIN_FIRST_ONLY:
            image[offset(OUTER_FINAL_HOOK):offset(OUTER_FINAL_HOOK) + len(OUTER_FINAL_HOOK_BYTES)] = (
                b"\xE9" + rel32(OUTER_FINAL_HOOK, SOURCE_ROW_DUMP)
                + b"\x90" * (len(OUTER_FINAL_HOOK_BYTES) - 5)
            )
            image[offset(PIPELINE_RGB16_HOOK):offset(PIPELINE_RGB16_HOOK) + len(PIPELINE_RGB16_BYTES)] = (
                b"\xE9" + rel32(PIPELINE_RGB16_HOOK, RGB_CHAIN_FINISH)
            )
    if trace_rgb_luts:
        image[offset(RGB_LUT_HOOK):offset(RGB_LUT_HOOK) + len(RGB_LUT_HOOK_BYTES)] = (
            b"\xE9" + rel32(RGB_LUT_HOOK, RGB_LUT_DUMP) + b"\x90"
        )
    if trace_raw_correction:
        image[offset(RAW_CORRECTION_HOOK):offset(RAW_CORRECTION_HOOK) + len(RAW_CORRECTION_HOOK_BYTES)] = (
            b"\xE9" + rel32(RAW_CORRECTION_HOOK, RAW_CORRECTION_DUMP)
            + b"\x90" * (len(RAW_CORRECTION_HOOK_BYTES) - 5)
        )
    if trace_gradient_state:
        image[offset(GRADIENT_SLOT0_HOOK):offset(GRADIENT_SLOT0_HOOK) + len(GRADIENT_SLOT0_HOOK_BYTES)] = (
            b"\xE9" + rel32(GRADIENT_SLOT0_HOOK, GRADIENT_SLOT0_DUMP)
            + b"\x90" * (len(GRADIENT_SLOT0_HOOK_BYTES) - 5)
        )
        image[offset(GRADIENT_SLOT1_HOOK):offset(GRADIENT_SLOT1_HOOK) + len(GRADIENT_SLOT1_HOOK_BYTES)] = (
            b"\xE9" + rel32(GRADIENT_SLOT1_HOOK, GRADIENT_SLOT1_DUMP)
            + b"\x90" * (len(GRADIENT_SLOT1_HOOK_BYTES) - 5)
        )
    if trace_gradient_7e60:
        image[offset(GRADIENT_7E60_HOOK):offset(GRADIENT_7E60_HOOK) + len(GRADIENT_7E60_HOOK_BYTES)] = (
            b"\xE9" + rel32(GRADIENT_7E60_HOOK, GRADIENT_7E60_DUMP)
            + b"\x90" * (len(GRADIENT_7E60_HOOK_BYTES) - 5)
        )
    if trace_ap_call:
        image[offset(AP_CALL_HOOK):offset(AP_CALL_HOOK) + len(AP_CALL_HOOK_BYTES)] = (
            b"\xE8" + rel32(AP_CALL_HOOK, AP_CALL_DUMP)
        )
        image[offset(AP_ALT_HOOK):offset(AP_ALT_HOOK) + len(AP_ALT_HOOK_BYTES)] = (
            b"\xE8" + rel32(AP_ALT_HOOK, AP_ALT_DUMP)
        )
        image[offset(RAW_LOAD_HOOK):offset(RAW_LOAD_HOOK) + len(RAW_LOAD_BYTES)] = (
            b"\xE8" + rel32(RAW_LOAD_HOOK, RAW_LINK_DUMP)
            + b"\x90" * (len(RAW_LOAD_BYTES) - 5)
        )
    if trace_defect_call:
        image[offset(AP_CALL_HOOK):offset(AP_CALL_HOOK) + len(AP_CALL_HOOK_BYTES)] = (
            b"\xE8" + rel32(AP_CALL_HOOK, AP_CALL_DUMP)
        )
        image[offset(RAW_LOAD_HOOK):offset(RAW_LOAD_HOOK) + len(RAW_LOAD_BYTES)] = (
            b"\xE8" + rel32(RAW_LOAD_HOOK, RAW_LINK_DUMP)
            + b"\x90" * (len(RAW_LOAD_BYTES) - 5)
        )
        image[offset(MID_OUTER_HOOK):offset(MID_OUTER_HOOK) + len(MID_OUTER_HOOK_BYTES)] = (
            b"\xE9" + rel32(MID_OUTER_HOOK, MID_OUTER_DUMP)
            + b"\x90" * (len(MID_OUTER_HOOK_BYTES) - 5)
        )
        image[offset(POST_LOAD_HOOK):offset(POST_LOAD_HOOK) + len(POST_LOAD_HOOK_BYTES)] = (
            b"\xE9" + rel32(POST_LOAD_HOOK, POST_LOAD_DUMP)
            + b"\x90" * (len(POST_LOAD_HOOK_BYTES) - 5)
        )
        image[offset(OUTER_ENTRY_HOOK):offset(OUTER_ENTRY_HOOK) + len(OUTER_ENTRY_HOOK_BYTES)] = (
            b"\xE8" + rel32(OUTER_ENTRY_HOOK, OUTER_ENTRY_DUMP)
        )
        image[offset(OUTER_ENTRY_HOOK_2):offset(OUTER_ENTRY_HOOK_2) + len(OUTER_ENTRY_HOOK_2_BYTES)] = (
            b"\xE8" + rel32(OUTER_ENTRY_HOOK_2, OUTER_ENTRY_DUMP)
        )
    if trace_correction_call:
        image[offset(CORRECTION_CALL_HOOK):offset(CORRECTION_CALL_HOOK) + len(CORRECTION_CALL_HOOK_BYTES)] = (
            b"\xE8" + rel32(CORRECTION_CALL_HOOK, CORRECTION_CALL_DUMP)
        )
        image[offset(CORRECTION_POST_HOOK):offset(CORRECTION_POST_HOOK) + len(CORRECTION_POST_HOOK_BYTES)] = (
            b"\xE9" + rel32(CORRECTION_POST_HOOK, CORRECTION_POST_DUMP)
            + b"\x90" * (len(CORRECTION_POST_HOOK_BYTES) - 5)
        )
    if trace_hotpix_call:
        for hook, original in (
            (HOTPIX_CALL_HOOK, HOTPIX_CALL_HOOK_BYTES),
            (HOTPIX_CALL_HOOK_2, HOTPIX_CALL_HOOK_2_BYTES),
        ):
            image[offset(hook):offset(hook) + len(original)] = (
                b"\xE8" + rel32(hook, HOTPIX_CALL_DUMP)
            )
    if trace_filter_call:
        image[offset(FILTER_CALL_HOOK):offset(FILTER_CALL_HOOK) + len(FILTER_CALL_HOOK_BYTES)] = (
            b"\xE8" + rel32(FILTER_CALL_HOOK, FILTER_CALL_DUMP)
            + b"\x90" * (len(FILTER_CALL_HOOK_BYTES) - 5)
        )
    if not native_live_f440:
        image[offset(GRAPH_RUN):offset(GRAPH_RUN) + 12] = (
            b"\xE9" + rel32(GRAPH_RUN, GRAPH_RUN_CAVE) + b"\x90" * 7
        )
    if trace_task_run:
        image[offset(TASK_RUN):offset(TASK_RUN) + len(TASK_RUN_BYTES)] = (
            b"\xE9" + rel32(TASK_RUN, TASK_RUN_TRACE) + b"\x90"
        )
    if native_pipeline and not trace_save_count and not trace_save_gates and not trace_save_emitter and not trace_save_task_gates and not trace_save_format and not trace_save_prepare and not trace_render_ready:
        image[offset(SAVE_PAYLOAD_SETTER):offset(SAVE_PAYLOAD_SETTER) + len(SAVE_PAYLOAD_SETTER_BYTES)] = (
            b"\xE9" + rel32(SAVE_PAYLOAD_SETTER, SAVE_PAYLOAD_TRACE) + b"\x90" * (len(SAVE_PAYLOAD_SETTER_BYTES) - 5)
        )
    if trace_save_count:
        image[offset(SAVE_COUNT_BRANCH):offset(SAVE_COUNT_BRANCH) + len(SAVE_COUNT_BRANCH_BYTES)] = (
            b"\xE9" + rel32(SAVE_COUNT_BRANCH, SAVE_COUNT_TRACE) + b"\x90" * (len(SAVE_COUNT_BRANCH_BYTES) - 5)
        )
    if trace_save_gates:
        image[offset(SAVE_SOURCE_GATE):offset(SAVE_SOURCE_GATE) + len(SAVE_SOURCE_GATE_BYTES)] = (
            b"\xE9" + rel32(SAVE_SOURCE_GATE, SAVE_SOURCE_GATE_TRACE) + b"\x90" * (len(SAVE_SOURCE_GATE_BYTES) - 5)
        )
        image[offset(SAVE_SERIALIZER_GATE):offset(SAVE_SERIALIZER_GATE) + len(SAVE_SERIALIZER_GATE_BYTES)] = (
            b"\xE9" + rel32(SAVE_SERIALIZER_GATE, SAVE_SERIALIZER_GATE_TRACE) + b"\x90" * (len(SAVE_SERIALIZER_GATE_BYTES) - 5)
        )
    if trace_save_emitter:
        image[offset(SAVE_EMITTER_CALL):offset(SAVE_EMITTER_CALL) + len(SAVE_EMITTER_BYTES)] = (
            b"\xE9" + rel32(SAVE_EMITTER_CALL, SAVE_EMITTER_TRACE) + b"\x90"
        )
    if trace_save_task_gates:
        image[offset(SAVE_TASK_GATE):offset(SAVE_TASK_GATE) + len(SAVE_TASK_GATE_BYTES)] = (
            b"\xE9" + rel32(SAVE_TASK_GATE, SAVE_TASK_GATE_TRACE) + b"\x90" * (len(SAVE_TASK_GATE_BYTES) - 5)
        )
    if trace_save_format:
        image[offset(SAVE_FORMAT_DNG_BRANCH):offset(SAVE_FORMAT_DNG_BRANCH) + len(SAVE_FORMAT_DNG_BRANCH_BYTES)] = (
            b"\xE9" + rel32(SAVE_FORMAT_DNG_BRANCH, SAVE_FORMAT_DNG_TRACE) + b"\x90" * (len(SAVE_FORMAT_DNG_BRANCH_BYTES) - 5)
        )
        image[offset(SAVE_FORMAT_JPG_BRANCH):offset(SAVE_FORMAT_JPG_BRANCH) + len(SAVE_FORMAT_JPG_BRANCH_BYTES)] = (
            b"\xE9" + rel32(SAVE_FORMAT_JPG_BRANCH, SAVE_FORMAT_JPG_TRACE) + b"\x90" * (len(SAVE_FORMAT_JPG_BRANCH_BYTES) - 5)
        )
    if trace_save_prepare:
        image[offset(SAVE_PREPARE_CALL):offset(SAVE_PREPARE_CALL) + len(SAVE_PREPARE_BYTES)] = (
            b"\xE9" + rel32(SAVE_PREPARE_CALL, SAVE_PREPARE_TRACE)
        )
    if trace_render_ready:
        image[offset(RENDER_READY_BRANCH):offset(RENDER_READY_BRANCH) + len(RENDER_READY_BYTES)] = (
            b"\xE9" + rel32(RENDER_READY_BRANCH, RENDER_READY_TRACE) + b"\x90" * (len(RENDER_READY_BYTES) - 5)
        )
    if trace_bounds:
        image[offset(RENDER_READY_BRANCH):offset(RENDER_READY_BRANCH) + len(RENDER_READY_BYTES)] = (
            b"\xE9" + rel32(RENDER_READY_BRANCH, BOUNDS_TRACE) + b"\x90" * (len(RENDER_READY_BYTES) - 5)
        )
    if trace_save_write:
        image[offset(SAVE_WRITE_CALL):offset(SAVE_WRITE_CALL) + len(SAVE_WRITE_BYTES)] = (
            b"\xE9" + rel32(SAVE_WRITE_CALL, SAVE_WRITE_TRACE) + b"\x90" * 7
        )
    if probe_alloc:
        image[offset(STRIP_ALLOC_CALL):offset(STRIP_ALLOC_CALL) + 6] = (
            b"\xE9" + rel32(STRIP_ALLOC_CALL, STRIP_ALLOC_PROBE) + b"\x90"
        )
        image[offset(PIXEL_ALLOC_CALL):offset(PIXEL_ALLOC_CALL) + 6] = (
            b"\xE9" + rel32(PIXEL_ALLOC_CALL, PIXEL_ALLOC_PROBE) + b"\x90"
        )
    if clamp_dimensions:
        image[offset(WIDTH_WRITE):offset(WIDTH_WRITE) + 8] = (
            b"\xE9" + rel32(WIDTH_WRITE, WIDTH_CLAMP_STUB) + b"\x90" * 3
        )
        image[offset(HEIGHT_READ):offset(HEIGHT_READ) + 6] = (
            b"\xE9" + rel32(HEIGHT_READ, HEIGHT_CLAMP_STUB) + b"\x90"
        )
    if probe_global_alloc:
        image[offset(OPERATOR_NEW):offset(OPERATOR_NEW) + 6] = (
            b"\xE9" + rel32(OPERATOR_NEW, LARGE_ALLOC_HOOK) + b"\x90"
        )
    if clamp_converter:
        image[offset(CONVERT_CALL):offset(CONVERT_CALL) + 7] = (
            b"\xE9" + rel32(CONVERT_CALL, CONVERT_CLAMP_STUB) + b"\x90" * 2
        )
    with open(OUTPUT, "wb") as output:
        output.write(image)
    print(f"wrote {OUTPUT}; scan={len(scan_hook):#x}; worker={len(worker):#x}")
    if mode in ("--native-live-f440-native-strip", "--native-live-f440-full-source", "--native-live-f440-full-source-dump"):
        shutil.copyfile(OUTPUT, LIVE)
        print(f"deployed forced-manager Scan3f hook ({mode})")
        return
    if mode == "--native-live-f440-bounds" or mode in ("--deploy", "--trace-task-run", "--native-wake", "--probe-save", "--native-f440", "--native-f440-save", "--native-live-f440", "--native-live-f440-dump", "--native-live-f440-save", "--native-live-f440-count", "--native-live-f440-count", "--native-live-f440-gates", "--native-live-f440-gates", "--native-live-f440-emitter", "--native-live-f440-emitter", "--native-live-f440-task-gates", "--native-live-f440-task-gates", "--native-live-f440-format", "--native-live-f440-format", "--native-live-f440-prepare", "--native-live-f440-prepare", "--native-live-f440-render-ready", "--native-live-f440-render-ready", "--native-live-f440-line-target", "--native-live-f440-line-target", "--native-live-f440-source-row", "--native-live-f440-source-row", "--native-live-f440-saturation-state", "--native-live-f440-lightness-state", "--native-live-f440-rgb-pair", "--native-live-f440-rgb-luts", "--native-live-f440-raw-correction", "--native-live-f440-gradient-state", "--native-live-f440-gradient-7e60", "--native-live-f440-ap-call", "--native-live-f440-defect-call", "--native-live-f440-hotpix-call", "--native-live-f440-filter-call", "--native-live-f440-correction-call", "--probe-alloc", "--clamp-dimensions", "--probe-global-alloc", "--clamp-converter", "--native-live-f440-strip-count"):
        shutil.copyfile(OUTPUT, LIVE)
        print(f"deployed forced-manager Scan3f hook ({mode})")


if __name__ == "__main__":
    main()
