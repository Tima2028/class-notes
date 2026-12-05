"""The Home screen's guide for the Simple app (2026-12-05), as plain HTML for a QTextBrowser.

Goal: a new student understands the app in under two minutes without clicking around:
what it does, one tip about how long to record, and what each tab is for. No Qt in here, so it
can be tested without a display; colours come from the look's dict `t` (app.T), never hard-coded,
so every theme (dark, light, glass, high contrast) keeps working.
"""

# the four steps, in the order things happen: (name, what happens, column width in %)
STEPS = (
    ("Record", "Press <b>Start recording</b> when the class begins.", 22),
    ("Text", "The app turns the speech into text, on this computer.", 23),
    ("Notes", "The AI writes your notes: main points, new words, homework and test dates.", 33),
    ("Study", "Learn from your notes with <b>Study</b> and <b>Cards</b>.", 22),
)

TIP = ("<b>Tip:</b> record a whole class &mdash; about 30 minutes or more. "
       "A 10-minute recording gives the AI too little to write useful notes.")

# one line for each tab of the Simple app, in the order of the sidebar
TABS = (
    ("Home", "Start and stop recording, and see when your notes are ready."),
    ("Classes", "Every recording by day and subject, with its notes and full text."),
    ("Study", "Study guides and flashcards made from your notes, before a test."),
    ("Cards", "Flashcards and games made from the new words."),
)

INTRO = "Class Notes listens to your class and writes the notes for you."


def guide_html(t):
    """The whole guide: intro, the four steps, the tip, and what each tab is for.
    Kept short on purpose: it must fit the 820x560 window without scrolling."""
    muted, raised = t["muted"], t["raised"]
    steps = "".join(
        f"<td width='{width}%' valign='top' bgcolor='{raised}'>"
        f"<b style='font-size:15px'>{number} &middot; {name}</b><br>"
        f"<span style='font-size:13px'>{what}</span></td>"
        for number, (name, what, width) in enumerate(STEPS, 1))
    tabs = "".join(
        f"<p style='margin-top:1px; margin-bottom:1px; font-size:14px; line-height:125%'>"
        f"<b>{name}</b><span style='color:{muted}'> &mdash; </span>{what}</p>"
        for name, what in TABS)
    return (
        f"<p style='margin-top:2px; margin-bottom:2px; font-size:16px; font-weight:700'>{INTRO}</p>"
        "<table width='98%' cellspacing='5' cellpadding='7' border='0' "
        "style='margin-top:4px; margin-bottom:2px'>"
        f"<tr>{steps}</tr></table>"
        "<table width='98%' cellspacing='0' cellpadding='8' border='0' "
        "style='margin-top:2px; margin-bottom:0'>"
        f"<tr><td bgcolor='{raised}' style='font-size:14px'>{TIP}</td></tr></table>"
        f"<p style='margin-top:10px; margin-bottom:2px; color:{muted}; font-size:12px; "
        "font-weight:700'>WHAT EACH TAB IS FOR</p>"
        f"{tabs}")
