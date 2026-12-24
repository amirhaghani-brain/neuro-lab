# Where the brain comes from

`brain.json` and `brain.mesh.gz` were made by `tools/build_brain.py` from two
sources. The surfaces were extracted, smoothed and simplified; positions are in
millimetres in MNI space.

## Shape: ICBM 152 Nonlinear Symmetric 2009c

The average of 152 adult brains. Notice as given by the McConnell Brain Imaging
Centre with the template:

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

## Regions: CerebrA

Released under CC0 1.0 (public domain). https://gin.g-node.org/doi/CerebrA

* Manera AL, Dadar M, Fonov V, Collins DL (2020). CerebrA, registration and
  manual label correction of Mindboggle-101 atlas for MNI-ICBM152 template.
  Scientific Data 7:237.

## Connections: a sketch, not a measurement

The default wiring lists well-known pathways and lets nearby regions talk to
each other more than distant ones. It is good for learning and for trying ideas.
For research, give your own 76 x 76 matrix: `lab sim brain --wiring my.csv`.
