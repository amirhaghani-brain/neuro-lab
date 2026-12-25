# Where the data comes from

Everything NeuroLab carries with it, who made it, and under which terms. Data
that `lab data get` fetches is not part of the package; its licence and citation
are shown when you fetch it.

## The brain: `brain.json`, `brain.mesh.gz`, `brain.scan.gz`

Made by `tools/build_brain.py`. The surfaces were extracted, smoothed and
simplified; the scan was made smaller. Positions are in millimetres in MNI space.

### Shape: Colin 27

One man, scanned 27 times. The average of those scans shows folds that an average
of many people blurs away. It is one brain: yours has the same large folds and
other small ones. Notice as given by the McConnell Brain Imaging Centre:

> Copyright (C) 1993–2009 Louis Collins, McConnell Brain Imaging Centre,
> Montreal Neurological Institute, McGill University. Permission to use, copy,
> modify, and distribute this software and its documentation for any purpose and
> without fee is hereby granted, provided that the above copyright notice appear
> in all copies. The authors and McGill University make no representations about
> the suitability of this software for any purpose. It is provided "as is"
> without express or implied warranty. The authors are not responsible for any
> data loss, equipment damage, property loss, or injury to subjects or patients
> resulting from the use or misuse of this software package.

* Holmes CJ, Hoge R, Collins L, Woods R, Toga AW, Evans AC (1998). Enhancement
  of MR images using registration for signal averaging. Journal of Computer
  Assisted Tomography 22(2):324-333. doi 10.1097/00004728-199803000-00032
* Aubert-Broche B, Evans AC, Collins DL (2006). A new improved version of the
  realistic digital brain phantom. NeuroImage 32(1):138-145.

### Regions: CerebrA, moved to Colin 27

The 76 regions are CerebrA's, drawn on the average brain ICBM 152 Nonlinear
Symmetric 2009c. They were fitted to Colin 27 by a computer (ANTs, symmetric
normalisation), not drawn again by hand, so a border can be a few millimetres off.

In `brain.json`, `center` and `volume` of a region are those of the average brain,
because distances between regions should stand for people in general. `spot` is the
place on Colin's brain, for drawing. The surfaces and the scan are Colin's.

CerebrA is released under CC0 1.0 (public domain). https://gin.g-node.org/doi/CerebrA

* Manera AL, Dadar M, Fonov V, Collins DL (2020). CerebrA, registration and
  manual label correction of Mindboggle-101 atlas for MNI-ICBM152 template.
  Scientific Data 7:237.

The ICBM 152 template carries this notice:

> Copyright (C) 1993-2004 Louis Collins, McConnell Brain Imaging Centre,
> Montreal Neurological Institute, McGill University. Permission to use, copy,
> modify, and distribute this software and its documentation for any purpose and
> without fee is hereby granted, provided that the above copyright notice appear
> in all copies. The authors and McGill University make no representations about
> the suitability of this software for any purpose. It is provided "as is"
> without express or implied warranty. The authors are not responsible for any
> data loss, equipment damage, property loss, or injury to subjects or patients
> resulting from the use or misuse of this software package.

* Fonov V, Evans AC, Botteron K, Almli CR, McKinstry RC, Collins DL (2011).
  Unbiased average age-appropriate atlases for pediatric studies. NeuroImage
  54(1):313-327.
* Fonov VS, Evans AC, McKinstry RC, Almli CR, Collins DL (2009). Unbiased
  nonlinear average age-appropriate brain templates from birth to adulthood.
  NeuroImage 47:S102.

### Connections: a sketch, not a measurement

The default wiring lists well-known pathways and lets nearby regions talk to
each other more than distant ones. It is good for learning and for trying ideas.
For research, give your own 76 x 76 matrix: `lab sim brain --wiring my.csv`.

## Handwritten numbers: `digits.gz`

5,620 pictures of 32 x 32 points, black or white, written by 43 people. The first
3,823 come from 30 of them, and the last 1,797 from the 13 others. Made by
`tools/build_digits.py`, which only packs them more tightly.

* Alpaydin E, Kaynak C (1998). Optical Recognition of Handwritten Digits. UCI
  Machine Learning Repository. doi 10.24432/C50P49. Licence: Creative Commons
  Attribution 4.0 International, https://creativecommons.org/licenses/by/4.0/

## Letters: `views/fonts/`

IBM Plex Sans and IBM Plex Mono (IBM Corp.) and STIX Two Math (The STIX Fonts
Project Authors), reduced to the characters that NeuroLab uses. SIL Open Font
License 1.1; the full text is beside them in `OFL.txt`.
