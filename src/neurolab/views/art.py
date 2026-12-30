"""The brain that greets you, drawn in the project's colours."""

from __future__ import annotations

from rich.text import Text

from .ink import ACCENT, MUTED, SECOND, WARM

BRAIN = r"""
                 ___    ___
            ..")" .." `(``..
          .'; _..=. :: `-'.' ;`.
         : ) ;"`':._::_.      ( :.
       .:-"   _.  `"##"` "._   `-:\
      /."   -"`  ._.::._. .'"-   ".:
     : :    ( -: `" :: "` :- )    : )
    ( .":==._' `'=._##_.='` '_.==: .'
    (:  `, `"`    `"##"`    `"` .'`".)
     \`'  `"--.  "- )( -" ..--"`  `-/
     (" (_." =""-..."`...-""= "._) ")
      "..__..-"  )%`..'%(  "-..__.."
           (#"...'\%%%%/`..."#)
            `######`--'######"
              "###")@@(`###"
                   \@@/
                    )(
""".strip("\n").splitlines()

# Cortex, temporal lobes, cerebellum, brainstem.
SHADES = [SECOND] * 5 + [ACCENT] * 6 + [WARM] * 3 + [MUTED] * 3


def brain_text(indent: int = 0) -> Text:
    out = Text(no_wrap=True)
    for k, (line, shade) in enumerate(zip(BRAIN, SHADES)):
        out.append(("\n" if k else "") + line[indent:], style=shade)
    out.highlight_regex(r"##|%%%%", "bold")
    return out


def wordmark() -> Text:
    return Text.assemble(("Neuro", "bold"), ("Lab", f"bold {ACCENT}"))
