#!/usr/bin/env python3
"""Typed research graph capture through the serialized restoring oracle wrapper.

The artifact retains the legacy name rgb-luts.bin but contains typed graph data.
No native render or support claim follows from capture alone.
"""
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def build_graph_hook(builder):
    assembly = f'''.intel_syntax noprefix
.text
 cmp ebx, 40
 jne replay
 pushfd
 pushad
 mov ebp, [edi+8]
 sub esp, 16
 mov edi, esp
 mov DWORD PTR [edi+4], 0x50000
 fnstcw WORD PTR [edi+4]
 push 0
 push 128
 push 2
 push 0
 push 0
 push 0x40000000
 push {builder.RGB_LUT_DUMP_PATH}
 call DWORD PTR ds:[{builder.IAT_CREATE_FILE_W}]
 cmp eax, -1
 je done
 mov ebx, eax
 lea eax, [edi+4]
 mov edx, 4
 call write
 mov eax, ebp
 mov edx, 0x124c
 call write
 mov esi, 8
next:
 cmp esi, 0x44
 jne valid
 mov esi, 0x50
valid:
 mov [edi+12], esi
 mov eax, [ebp+esi]
 mov [edi+8], eax
 lea eax, [edi+12]
 mov edx, 4
 call write
 lea eax, [edi+8]
 mov edx, 4
 call write
 mov eax, [edi+8]
 test eax, eax
 je advance
 mov edx, 0x20
 call write
 mov eax, [edi+8]
 mov ecx, [eax]
 cmp ecx, 0x707197dc
 je aggregate
 cmp ecx, 0x70719794
 je wrapper
 cmp ecx, 0x707198fc
 je extra8
 cmp ecx, 0x7071986c
 jne buffered
extra8:
 add eax, 0x20
 mov edx, 8
 call write
 mov eax, [edi+8]
 mov ecx, [eax]
buffered:
 cmp DWORD PTR [ecx+0x30], 0x702661f0
 je haslut
 cmp DWORD PTR [ecx+0x34], 0x70266240
 jne advance
haslut:
 mov eax, [eax+0x14]
 test eax, eax
 je advance
 mov edx, 0x8000
 call write
 jmp advance
aggregate:
 add eax, 0x20
 mov edx, 0xe4
 call write
 jmp advance
wrapper:
 add eax, 0x20
 mov edx, 0x14
 call write
advance:
 add esi, 4
 cmp esi, 0x80
 jbe next
 mov eax, [ebp+0x520]
 mov edx, 0x8000
 call write
 mov eax, [ebp+0x524]
 mov edx, 0x8000
 call write
 mov eax, [ebp+0x528]
 mov edx, 0x8000
 call write
 push ebx
 call DWORD PTR ds:[{builder.IAT_CLOSE_HANDLE}]
done:
 add esp, 16
 popad
 popfd
replay:
 .byte {','.join(str(x) for x in builder.RGB_LUT_HOOK_BYTES)}
 push {builder.RGB_LUT_HOOK + len(builder.RGB_LUT_HOOK_BYTES)}
 ret
write:
 push 0
 push edi
 push edx
 push eax
 push ebx
 call DWORD PTR ds:[{builder.IAT_WRITE_FILE}]
 ret
'''
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        (folder/'probe.s').write_text(assembly)
        subprocess.run(['i686-w64-mingw32-gcc', '-c', str(folder/'probe.s'), '-o', str(folder/'probe.o')], check=True)
        subprocess.run(['i686-w64-mingw32-objcopy','-O','binary','-j','.text',str(folder/'probe.o'),str(folder/'probe.bin')], check=True)
        result = (folder/'probe.bin').read_bytes()
    assert len(result) < 0x600, len(result)
    return result


def main():
    if '--build-hook' in sys.argv:
        sys.argv.remove('--build-hook')
        from research import b127_build_forced_manager_f440 as builder
        builder.RGB_LUT_DUMP_PATH = builder.CAVE + 0x1400
        builder.build_rgb_lut_dump = lambda: build_graph_hook(builder)
        builder.main()
    else:
        from research import run_exact_oracle as oracle
        # Tiny launcher preserves the wrapper's lock, restoration, and manifests.
        with tempfile.TemporaryDirectory() as folder:
            launcher = Path(folder)/'graph_builder.py'
            launcher.write_text('import runpy,sys\nsys.argv.insert(1,"--build-hook")\nrunpy.run_path('+repr(str(Path(__file__).resolve()))+',run_name="__main__")\n')
            oracle.BUILDER = launcher
            oracle.main()


if __name__ == '__main__':
    main()
