# The Flextight Look, on paper

*How an installer that turned out to be three installers inside each other
became a map of the Hasselblad/Imacon Flextight color pipeline — and why a
single negative every scanner owner already has can settle the whole myth.*

The Flextight scanners have a look. People chase it with Lightroom presets and
grading recipes; some charge for them. But presets *guess*. The machine itself
ships the answer — it's just locked inside a stack of installers.

The request was a single URL: a 32 MB zip from Hasselblad's own CDN, containing
one file. That file was a self-extracting archive. Inside it, a second
installer. Inside that, an MSI plus a 22 MB cabinet. Cut the cabinet at the
right byte, and out spilled 50 MB of the engine itself: a 10.5 MB DLL and
hundreds of data files.

The data files were the discovery. One set of about a hundred — Apple plists —
are the **per-film recipes**. Each film stock the machine can profile is a full
`ImageSetting` document: the film type, the mode, seven tone curves as point
lists, black/white clip points, a 36-value color correction, ICC profile
references. Portra 160 NC ships a real S-curve; Tri-X defaults to linear. These
aren't generic "styles" — they're the machine's own memory of what each
emulsion looks like, tuned by the factory for the sensor. A second set of
plists holds the **sensor calibration**: 3×3 color matrices for flash and
tungsten, white points, clip points, and four 18,690-entry LUTs — the physical
response of the scanner's own sensor, laid out as readable numbers.

That's the whole "look," in two formats, both plain XML. The math that applies
them lives in the DLL; the recipe and the sensor curve are right there in the
open.

Which leads to the honest part. Reverse-engineering the format tells you *what*
the machine does. It does not by itself tell you you've reproduced it
perfectly — spectral responses differ, units differ, calibrations differ. The
way to prove the whole thing end to end isn't more decompilation: it's one
real negative scanned through a real Flextight, paired with its output, the
same way we'd ask it of a Noritsu owner. One pair calibrates an entire pipeline
that has, until now, been approximated by taste.

The software gives us the recipe. A single scan someone already has gives us
the truth. That's the whole project in one line.
