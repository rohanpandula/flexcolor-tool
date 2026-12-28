# What opens when you double-click a scanner 3F?

**Use the file's default history record on ordinary open.** A freshly scanned file can already contain the result of Auto Levels. Applying Auto again to every file treats old edits as a request for a new measurement. For a camera file without 3F history, reconstructing a fresh scan requires choosing the scan setup and Auto Levels state explicitly.

## Three operations on the same image

| Operation | Starting point | Effect |
| --- | --- | --- |
| Open existing 3F | File default or explicitly requested history row | Load the recorded correction and description, including levels and crop |
| Scan to 3F with Auto Levels enabled | Setup selected for that film type | Measure endpoints per scan and put them in the default setup. The original scanner samples remain intact |
| Press Auto on an open scanner image | Current setup and crop | Meter the scanner preview using the [spatial path](SCANNER_AUTO_ROUTE.md). Retain setup Gray and Gamma |

Hasselblad's [scanner manual, p. 119](https://cdn.hasselblad.com/0b68568e-5c54-4989-a1b6-a38f46177406_flexcolor-manual-scanners.pdf#page=119) distinguishes film detection from Auto Levels. With automatic detection, the operator picks a positive setup and a negative setup. Explicit film type takes one setup. Either can refer to a custom setup. This does not establish automatic selection of a particular emulsion preset.

The [history controls on pp. 81–82](https://cdn.hasselblad.com/0b68568e-5c54-4989-a1b6-a38f46177406_flexcolor-manual-scanners.pdf#page=81) distinguish the eye (loaded settings) from the check mark (default on open, also used for thumbnails). [Pages 70–72](https://cdn.hasselblad.com/0b68568e-5c54-4989-a1b6-a38f46177406_flexcolor-manual-scanners.pdf#page=70) explain why newest and original can both be misleading. The scan initially supplies the first record. Export or Add Setup can add history. Add Default Setup adds a new default. Update Default Setup can overwrite the previous default. Even a single record does not prove untouched scan settings. A setup can also use the [current default output profile, p. 56](https://cdn.hasselblad.com/0b68568e-5c54-4989-a1b6-a38f46177406_flexcolor-manual-scanners.pdf#page=56), so identical tone settings alone do not guarantee identical screen or export color.

## Read-only trace in Windows FlexColor 4.8.9.1

Virtual addresses and structure offsets below are hexadecimal. FlexColor.dll SHA-256 is `429d3992ec6315b1cfc1a474f22e87010fefdac6eeb48483e5eceab05c79a2e4`. This is a static trace of ordinary image handling, without changing preferences or operating a scanner.

1. `SwitchToFile` at `7024D270` calls `7033C620` at `7024D35E`. Its first call loads the file settings via `7033C740`. See the C519 tag at `7033C7B8`, `ImageSettings` and `CurrentIx` reads at `7033C8E5–C8FC`, index field `+478`, and corresponding writes at `7033CCE1–CCFD`. There is also a legacy B4C5 route. The [native differential](C519_SETTINGS_BOUNDARY.md) confirms record zero for an omitted C519 selector on the tested file. The separate current-record accessor at `7033E9C0` can fall back to the last row for an out-of-bounds index on a nonempty list. That recovery behavior gives no reason to accept malformed inputs in the local parser.
2. `7024D379–D398` resolves signed selectors −1 and −2 to the file index at `+478`. An explicit index can select another row. On a same-file/same-row hit the code can return early. Otherwise `7024D3BC–D3CB` checks both a special −2 flag and a load-settings argument. For the ordinary load branch `7024D3D4` calls `7033D160`, which bounds-checks and indexes the row pointer vector at `+46C`. The record is applied via `702D9BA0` at `7024D3FB`. The loaded row number is cached separately at document `+14D0`. The −2 caller at `7024F099–F0BE` bypasses this application even with the load argument true. This establishes a way to switch files without applying the stored row. Its UI trigger is unconfirmed.
3. The ordinary file switch has no direct call to the Auto routine `702DBE30`. Three [UI call sites](SCANNER_AUTO_ROUTE.md) invoke it independently. The fourth direct caller, `70248D6F`, belongs to the scan path. At `70248CE9` a zero `+4C3` skips to `70248E27`. Otherwise the branch scales the crop across resolutions and supplies zero for spatial metering at `70248D16`. `70248D74–8E20` copies three shadows and highlights into the record correction, with minimum RGB shadow at `+11E6` and maximum RGB highlight at `+53E`. These writes do not estimate a new Gray or Gamma.
4. `7051D09D` initializes `+4C3` to **1**. The `AutoLevels` key at `7071D558` feeds the read at `70317F5C–7F6B` and job read/write at `7051D562–D570` and `7051D2C0–D2D4`. Loaded values can override initialization. `UseCurrentSetupFor3f` at `7071D564` uses distinct indexed flags at `+4BF` (`70317EF1–7F35`). In a setup-lookup fallback at `7051945F–94DF` a −1 result leads to the names RGB standard, Negative RGB standard or BW negative standard for types 0, 1 or 2. This is evidence for a fallback, without proving which setup a previous job actually used.
5. Histogram reset at `7016F370` calls `702D6A80`. For scanner state 2 (`7024D85C–D864`), that routine sets all four shadows to 1024, gray values to 128, highlights to 16383 and Gamma to 2.0. It also resets output endpoints. An additional reset routine runs at `7016F3AB`. Contrast this with the supplied Negative RGB standard preset's RGB gray values of 94, 92, 90. Reset, setup selection and Auto are distinct actions.

## Independent file checks

In local fixture order the 949 Superia, 848 black and white, negative and positive files each happened to select the last record (0 of 1, 20 of 21, 3 of 4 and 12 of 13, zero-based). These examples alone cannot distinguish a latest-row rule from explicit selection. The selector trace and native differential supply that distinction. For the 949 fixture, saved RGB shadow/highlight values are 0/15680 in every channel. A new Auto pass gives displayed RGB endpoints 8, 78, 138 and 156, 218, 236. [Measured tone-only medians](RAW_AUTO.md) go from 33.276 saved to 6.634 with fresh Auto on the same setup. The 848 negative changes only from 24.944 to 25.481. No X5 hardware response or pristine original exposure can be inferred from these saved edits.

Reproduce with the existing local fixture directory as `ORACLE`. The `before` field is the file state. The `display` field is the calculated new Auto result.

```sh
python3 -m research.scanner_auto "$ORACLE/rgb-fff-fixtures/genuine-base-mode0.fff"
python3 -m research.scanner_auto "$ORACLE/public-samples/color_negative.fff"
python3 -m research.scanner_auto "$ORACLE/public-samples/color_negative.fff" --record 0
```
