"""The brain that greets you, drawn in the project's colours."""

from __future__ import annotations

from rich.text import Text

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
SHADES = ["#8b8cf8"] * 5 + ["#2dc2bb"] * 6 + ["#c98a12"] * 3 + ["#5b8def"] * 3


def brain_text(indent: int = 0) -> Text:
    out = Text(no_wrap=True)
    for k, (line, shade) in enumerate(zip(BRAIN, SHADES)):
        out.append(("\n" if k else "") + line[indent:], style=shade)
    out.highlight_regex(r"##|%%%%", "bold #e8eefc")
    return out


def wordmark() -> Text:
    return Text.assemble(("Neuro", "bold"), ("Lab", "bold #0ea5a0"))
