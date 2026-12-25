"""The colours of NeuroLab where there is no style sheet: in the terminal, in small pictures and in figures for a paper.

They are the colours of ``look.css``. Everything around the data stays grey, so that colour always means data.
"""

SERIES = ("#17a398", "#7f86f5", "#e8637a", "#c98a12")      # for dark and light terminals
MIDDLE = ("#12908a", "#7378ee", "#dd5f79", "#c08a22")      # readable on white and on black alike
PAPER = ("#008a7c", "#4f46e5", "#c8325a", "#b47614", "#6d7178")     # on white
PAPER_INK, PAPER_SOFT, PAPER_RULE = "#15171a", "#54585f", "#cfccc5"
ACCENT, SECOND, HOT, WARM = SERIES
MUTED, FAINT = "grey58", "grey42"

GOOD, WARN, BAD = "#17a398", "#c98a12", "#e8637a"


class Dark:
    bg, panel, raised, press, rule, edge, ink, soft = "#0b0d10", "#13161a", "#1a1e24", "#262c34", "#262b33", "#3d4550", "#e9ebee", "#a3abb6"


class Light:
    bg, panel, raised, press, rule, edge, ink, soft = "#f1f0ec", "#ffffff", "#f7f6f3", "#e0ddd6", "#dbd8d1", "#b9b5ac", "#15171a", "#54585f"
