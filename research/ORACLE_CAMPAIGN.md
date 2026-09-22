# September 21 oracle recovery campaign

## Durable inputs

The permanent oracle is `/Users/rohan/Projects/scanners/flexcolor-oracle`,
including a complete `wineprefix`, source fixtures, and September 5 captures.
The original `/Users/rohan/Projects/scanners/flexcolor-tool` checkout is user
work and was read without modification. Old handoff documents' `/var/folders`
prefixes and broad process-kill commands are obsolete.

The live and prehook FlexColor DLLs both initially matched SHA-256
`f6f226553c7c42c9614dc712b2641eab0a38050bbc666054830a92f4e5aa3c17`.
Useful retained captures include FilmCurve 1/3, Gamma 1.8/2.4 typed graphs,
and full small-image noise/geometry experiments. Retained evidence is not a
new native run.

## Restoring native runner

`run_exact_oracle.py` ports the existing prefix-locked capture wrapper. The
runner and hook builder now honor explicit prefix/log/output paths. The
wrapper rejects an already-modified live DLL, preserves the existing prefix
input, optionally backs up and temporarily removes only prefix Leica XML,
restores these inputs, and records hashes even when capture fails. Wine
shutdown is restricted by `WINEPREFIX`; no global `pkill` is used.

`capture_c519_graph.py` ports the typed graph hook. `read_c519_graph.py` decodes
its object records, components, x87 control word, and final three tables. The
retained Gamma 2.4 capture parses successfully: format 4, x87 `0x027f`, final
tables at offset 630064. Parsing does not prove a render.

```sh
FC_RGB8_EXPORT=1 python3 -m research.capture_c519_graph source.fff fresh-output \
  --prefix /absolute/wineprefix --without-leica --timeout 90
```

`--without-leica` selects the historical synthetic calibration fallback;
it must never be described as calibrated scanner evidence. Full native TIFF
comparison remains mandatory for any additional production admission.

The first host-native attempt stopped before DLL mutation: both Wine and
`arch -x86_64 /usr/bin/true` fail with `Bad CPU type in executable`. Rosetta
is not available. No license was accepted or system translator installed.
The failed manifest remains under the permanent oracle's
`evidence/20260921-baseline-graph` and confirms the prefix input was restored.

An isolated QEMU x86-64 Linux VM was provisioned as Colima profile
`flexcolor-oracle`, with Docker context `colima-flexcolor-oracle`. The default
Docker context and other Wine prefixes were not selected or changed. Its
container is named `flexcolor-oracle` and uses official Debian trixie slim
image digest `sha256:a99cfc517144bc59b1978475ec53b46ecabec7e43635402ee5b77cc54cd1b20a`.
Linux Wine 10, 32/64-bit dependencies, Xvfb, Python/Pillow/pefile, and MinGW
are installed. The separate copied prefix at `/oracle-prefix` completed
`wineboot -u` successfully. `/campaign` contains copied research scripts and
baseline/FilmCurve1/FilmCurve3/Gamma0 inputs. No native FlexColor application
or capture was launched in the container; `/evidence` is empty.

The last status check found no Wine or FlexColor processes; only the dedicated
Xvfb display server remained. The cloned live/prehook DLL, `oracle-input.fff`,
and Leica XML match the host original, so none required restoration. Their
SHA-256 values are respectively `f6f226553c7c42c9614dc712b2641eab0a38050bbc666054830a92f4e5aa3c17`,
`e2c27a848df221f4e9f474936903d940528274c09f2fd96886d035f441effbde`, and
`8d74b1a3e1f638c5b9eba6ca4510eaaec2b56ce9313e417e86475f51118ef48f`.
Wine updated only the cloned registry/system files. The clone's `users/root`
symlink points to its copied `users/rohan` profile. No host directories are
mounted in the VM.

The dedicated environment was created with these commands:

```sh
colima start flexcolor-oracle --arch x86_64 --vm-type qemu --runtime docker \
  --cpus 2 --memory 3 --disk 12 --activate=false --ssh-config=false \
  --mount none --binfmt=false
docker --context colima-flexcolor-oracle run -d --name flexcolor-oracle \
  debian:trixie-slim sleep infinity
docker --context colima-flexcolor-oracle exec -d flexcolor-oracle \
  Xvfb :99 -screen 0 1280x900x24
docker --context colima-flexcolor-oracle exec -e DISPLAY=:99 \
  -e WINEPREFIX=/oracle-prefix -e WINEDEBUG=-all flexcolor-oracle wineboot -u
```

The Linux package installation enabled Debian's `i386` architecture and used
`apt-get install --no-install-recommends wine wine32:i386 wine64 xvfb xauth
python3-pil python3-pefile gcc-mingw-w64-i686 binutils-mingw-w64-i686`.
Host source and prefix copies were copied into the container with `docker cp`;
ownership changes were restricted to the cloned `/oracle-prefix` and
`/campaign` trees. Colima's default Docker context remains `default`.

VM execution alone establishes no native FlexColor result. No fresh
whole-application native captures happened in this campaign. Two oracle-agent
turns were stopped by platform safety screening: native-environment work and
the later read-only remaining-boundary audit. Neither screened task was
resumed, and the latter produced no report. Cleanup ran
`colima stop flexcolor-oracle` successfully on September 21 at 22:47 PDT;
Colima confirmed that QEMU exited and this dedicated instance shut down.
Its disk, copied prefix, and retained setup/evidence remain available for
resumption. No other Colima profile or container was stopped.

## Heap-dependent calculations

The existing unaligned noise model silently assumed two native scratch
allocations were adjacent. Retained native evidence disproves that assumption
on low-variance input. The vector reducer now proves output invariance over
all 65,536 possible unknown words and rejects a dependent result. The
instruction emulator uses independent allocations with an explicit poison
word by default. The guard does not itself broaden geometry admission. Portable source, filter,
TIFF, and simulation evidence is in
`evidence/noise_scratch_invariance_v1/`.

An independent native-instruction experiment corroborates the Gamma 0 bug.
`probe_gamma_zero_memory.py` executes the historical prehook DLL's aggregate at
`0x70268210` and getter at `0x702661f0` with the recovered outer/Gamma 0 tables
and an isolated identity child. Its memory-read hook observes 12,089 reads
beyond the 16,384-entry child table among 16,384 input values. Replacing only
post-table poison 0 with 16383 changes exactly those 12,089 outputs. The
remaining 4,295 outputs remain identical. This is a direct instruction proof
of heap dependence, not an assumption about actual native heap contents.
Evidence: `evidence/gamma_zero_memory.json`.

```sh
python3 -m research.probe_gamma_zero_memory /path/to/FlexColor.dll.prehook \
  --output gamma-zero-memory.json
python3 -m pytest -q test_noise_scratch_invariance.py test_oracle_runner.py
```

Focused verification so far: 78 image/scratch regressions, 23 scalar/vector
noise comparisons, 356 CLI tests, and the two runner settling/restoration
checks pass. The native Gamma 0 experiment also checks its complete input
domain and requires all expected memory reads and poison-dependent outputs.
