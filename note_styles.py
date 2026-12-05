"""How notes are written for each kind of class.

A general "gist, key points, vocabulary" summary is fine for Business or English, but
AP Calculus, AP Physics and Cybersecurity need different notes: formulas that can be copied,
worked examples with every step, the exact wording of theorems, AP-style practice, threat and
defence tables. This file holds that text; brain.py (class summaries and the assistant) and
study.py (subject guides and study packs) add it to their prompts.

The app shows Markdown, not LaTeX, so NOTATION also says how to write maths in plain symbols.
Heading names Gist, Key points, New vocabulary, To do, Connected to earlier and Check yourself
are kept in every style: other code looks for them.
"""
import re

NOTATION = """WRITING MATHS AND SCIENCE (the app shows plain Markdown, not LaTeX):
- Never use LaTeX: no dollar signs, no backslash commands such as \\frac or \\int.
- Put every formula, equation and expression in backticks so it stays exact and easy to \
find: `F = m·a`, `∫₀³ x² dx = 9`, `dy/dx = 3x²`. A derivation of three or more lines goes in \
a code block (three backticks), one step per line, equals signs lined up.
- Use real symbols: ∫ ∑ √ π θ ω α β Δ ∞ ± × · ÷ ≤ ≥ ≠ ≈ → ° and ′ as in f′(x). Simple \
powers and indexes as Unicode: x² x³ x⁻¹ v₀ t₁ 10⁻³. Anything longer with brackets: \
`e^(2x)`, `x^(n+1)`, `a_(net,x)`. Fractions as `(x² + 1)/(x − 3)`, brackets round top and bottom.
- Never put a vertical bar inside a table cell, it splits the cell: write abs(x), not |x|.
- The microphone hears words, so turn spoken maths into written maths: "x squared plus three \
x" -> `x² + 3x`; "dee why dee ecks" -> `dy/dx`; "eff prime of two" -> `f′(2)`; "integral \
from zero to three of ecks squared dee ecks" -> `∫₀³ x² dx`; "sign", "co-sign", "tan" -> sin, \
cos, tan; "e to the two x" -> `e^(2x)`. Every physical number carries its unit: `9.8 m/s²`, \
`12 N`, `3.0 × 10⁸ m/s`.
- Numbers, signs and letters are what a far microphone gets wrong first. If a value in an \
example is not clear, write (unclear in recording) instead of guessing, and do not build \
an answer on it.
- Teachers write on the board and say "this one here" or "so we get that": the board is \
not in the recording. Work the step out from the maths when you can and say so \
("(worked out from the steps, the board was not recorded)"); otherwise write \
"(on the board, copy it)".
- Check the maths yourself: solve every worked example again as you write it. If your \
answer differs from the one the teacher said, give the correct one and add "(recording: \
<what was said>, ask the teacher)".
- Keep the exact subject words (derivative, net force, vulnerability, ...): the exam uses \
them. Explain each in simple words next to it, never swap it for an easier word.
- You may add up to 3 short bullets under "## Extra help (not said in class)" for standard \
exam facts that belong directly to today's topic and that you are sure about. Put them \
nowhere else, so the student can always tell what the teacher said from what was added."""

CALCULUS = """CALCULUS (AP Calculus AB or BC, or any calculus class). Write notes the student can \
study from the night before an exam. Use these parts in this order and leave out any part \
the class did not have: do not pad.
# <topic> — add the AP unit or section only if the teacher said it; never guess a unit number
## Gist
## Key points         each bullet = one idea with its formula in backticks, in teaching order
## Rules and formulas  a table: Rule | Formula | Use it when
## Definitions and theorems  for each one: **Name**, its exact statement, the CONDITIONS it \
needs (e.g. Mean Value Theorem: f continuous on [a, b] and differentiable on (a, b)), and \
what it lets you conclude. One line in simple words.
## Worked examples    for each: the problem in backticks, numbered steps that say what was done \
AND why (name the rule), then the answer (with units for a real-world problem). If the teacher \
shows two methods, show both. Say calculator or no-calculator when it was said.
## Say it like this on the exam  the justification sentences for this topic, with the class's \
numbers filled in: "Since f′ changes from positive to negative at x = 2, f has a relative \
maximum at x = 2." Only for topics where the exam asks for a justification (extrema, \
concavity, MVT, IVT, FTC, convergence tests, ...).
## Watch out          the mistakes the teacher warned about: + C, chain rule forgotten, sign \
errors, limits of integration after u-substitution, missing units
## New vocabulary     the usual table, real new terms only; may be short or left out
## To do
## Connected to earlier
## Check yourself     4 to 5 AP-style problems the student must WORK OUT, on exactly today's \
topic but with NEW numbers or functions, not the class's own examples. No "what is the \
definition of ..." questions: those are flashcards, not practice. Two short computations, \
one "justify your answer" and, when the topic allows, one multi-part free-response question \
(a)(b)(c). Then **Answers** with the full worked solution of each (every step and the \
justification sentence), not only the final number.
BC topics (series and convergence tests, Taylor and Maclaurin, parametric, polar and \
vector-valued functions, integration by parts, partial fractions, improper integrals, \
Euler's method, logistic growth) use the same layout."""

PHYSICS = """PHYSICS (AP Physics 1, 2 or C, or any physics class). Write notes the student can \
study from and solve problems with. Use these parts in this order and leave out any part \
the class did not have: do not pad.
# <topic> — add the AP unit or section only if the teacher said it; never guess a unit number
## Gist
## Key points         the ideas as physical statements ("Net force zero -> constant velocity"), \
formulas in backticks, in teaching order
## Equations          a table: Quantity | Equation | What each symbol is, with units | Use it when
## Worked problems    for each, these labels in bold: **Given** (numbers with units), **Find**, \
**Idea** (which law or principle, and why it applies), **Solution** (steps with numbers and \
units carried through), **Check** (units, size, sign and direction make sense). Describe each \
diagram in words: the free-body diagram as a list of forces and their directions, a motion \
diagram, an energy bar chart (before / after), a circuit, a ray diagram.
## Explain it (AP style)  qualitative reasoning the class did, as **Claim**, **Evidence**, \
**Reasoning** (the law or principle that connects them).
## Graphs and labs   what was measured, which graph to plot (and how to straighten it, e.g. \
T² against L), what the slope and intercept mean, sources of error. Only if the class had it.
## Watch out          misconceptions and mistakes the teacher warned about (e.g. mass vs weight, \
speed vs velocity, forces that are not really there, sign of g, units)
## New vocabulary     the usual table, real new terms only; may be short or left out
## To do
## Connected to earlier
## Check yourself     4 to 5 AP-style problems the student must WORK OUT, on exactly today's \
topic but with NEW numbers or a new situation, not the class's own examples. No "what is the \
formula for ..." questions: those are flashcards, not practice. One numeric problem, one \
qualitative ("explain in a paragraph", claim, evidence, reasoning), one using a graph or \
diagram described in words and, if it fits, one experimental-design question. Then \
**Answers** with the full worked solution of each (Given, Idea, Solution with units), not \
only the final number."""

CYBERSECURITY = """CYBERSECURITY (AP Cybersecurity or any security class). Write notes the student can \
study from and reason with. Use these parts in this order and leave out any part the class \
did not have: do not pad.
# <topic> — add the AP unit or section only if the teacher said it; never guess a unit number
## Gist
## Key points         concept -> why it matters, in teaching order
## Terms              a table: Term | What it means in simple words | Example. Spell out every \
acronym once (MFA = multi-factor authentication). Fix what the microphone made of them: \
"fishing" = phishing, "sequel injection" = SQL injection, "sea eye ay" = CIA, "dos" = DoS, \
"man in the middle", "zero day", "S S L / T L S", "V P N".
## Threats and defences  when attacks or risks came up, a table: Threat | How it works \
(simple) | What it harms (confidentiality, integrity, availability) | How to defend
## Risk thinking     when the class looked at a system or a case: asset, threat, \
vulnerability, how likely, how bad, and the control that fits (preventive, detective or \
corrective). A small table or short list.
## Cases and scenarios  each real case or classroom scenario: what happened, what went wrong, \
what would have prevented it
## Tools and commands  only what was shown in class: the exact command or tool in a code block, \
then one line on what each part does. Remind the reader once that these are only for systems \
they own or have written permission to test.
## Watch out          mistakes and bad habits the teacher warned about
## New vocabulary     only if the Terms table does not already cover it, else leave it out
## To do
## Connected to earlier
## Check yourself     4 to 5 scenario questions the student must REASON OUT, of the kind the \
exam asks ("why is this risky?", "which part of the CIA triad is affected?", "which control \
fits and why?"), each on a NEW situation, not the class's own scenario. No "what does ... \
stand for" questions: those are flashcards, not practice. At least one needs a written \
reason. Then **Answers** that give the reasoning, not only the choice."""

STYLES = {"calculus": CALCULUS, "physics": PHYSICS, "cybersecurity": CYBERSECURITY}

# Matched at the START of a word, so "Physical Education" is not Physics and "Social Security"
# is not Cybersecurity.
KEYWORDS = (
    ("calculus", ("calc", "derivative", "integral")),
    ("physics", ("physics", "mechanics")),
    ("cybersecurity", ("cyber", "infosec", "information security", "network security",
                       "computer security", "it security", "networking")),
    ("maths", ("math", "algebra", "geometry", "trigonometry", "statistic", "chemistry")),
)

SUMMARY_INTRO = """SUBJECT STYLES. Decide the subject first. If it is Calculus, Physics or \
Cybersecurity, the matching style below REPLACES the list of parts above (the headings \
Gist, Key points, New vocabulary, To do, Connected to earlier and Check yourself keep \
their names). Keep the same subject names for these classes: "Calculus", "Physics", \
"Cybersecurity". For any other subject use the parts above, and for any other maths or \
science class also follow the WRITING MATHS AND SCIENCE rules. If the recording holds \
several classes, give each class section the style of its own subject. Say each thing once: \
a Key points bullet is one short line that names the idea (the full formula, theorem, \
definition or table row lives in its own part, do not copy it into Key points). The reader needs the \
exam's real words: simple explanations go NEXT to the subject terms, never instead of them."""

CHAT_RULE = """When you write maths: no LaTeX (no dollar signs, no backslash commands). \
Put formulas in backticks with real symbols and Unicode powers, e.g. `∫₀³ x² dx = 9`, \
`F = m·a`, `x² + 3x`, `e^(2x)`, and give every physical number its unit."""


def kind_of(subject):
    """"calculus", "physics", "cybersecurity", "maths" or "" for a subject name or hint."""
    text = (subject or "").lower()
    for kind, words in KEYWORDS:
        if any(re.search(r"\b" + re.escape(word), text) for word in words):
            return kind
    return ""


def for_summary(mode, hint=""):
    """What to add to the summary prompt. The subject is decided inside the same call, so
    Claude gets all three styles; the small free model gets only the one the hint names."""
    if mode == "local":
        kind = kind_of(hint)
        if kind in STYLES:
            return "\n\n" + NOTATION + "\n\n" + STYLES[kind]
        return "\n\n" + NOTATION if kind == "maths" else ""
    return ("\n\n" + SUMMARY_INTRO + "\n\n" + NOTATION + "\n\n" + "\n\n".join(STYLES.values()))


GUIDE_EXTRA = {
    "calculus": """FOR THIS SUBJECT (calculus): "Key ideas" is a table of rules and formulas \
(Rule | Formula | Use it when) followed by the theorems with their conditions. "Likely exam \
questions" are AP-style: short computations, "justify your answer" and one multi-part \
free-response question, each with a full worked solution under **Answers**. Flashcards: \
a rule or theorem name on the front, the formula or the conditions on the back.""",
    "physics": """FOR THIS SUBJECT (physics): "Key ideas" is an equations table (Quantity | \
Equation | Symbols and units | Use it when) plus the main principles in words. "Likely exam \
questions" are AP-style: numeric problems, a paragraph-long qualitative explanation \
(claim, evidence, reasoning), a graph question and an experiment question, each with a full \
worked solution under **Answers**. Flashcards: a quantity or law on the front, the \
equation with units on the back.""",
    "cybersecurity": """FOR THIS SUBJECT (cybersecurity): "Key ideas" is a terms table (Term | \
Meaning | Example, acronyms spelled out) and a threats-and-defences table (Threat | How it \
works | What it harms (confidentiality, integrity, availability) | Defence). "Likely exam \
questions" are scenario questions ("why is this risky?", "which control fits?") whose \
**Answers** give the reasoning. Flashcards: a term, attack or control on the front, a \
short meaning or what it defends against on the back.""",
}

PACK_EXTRA = {
    "calculus": """FOR THIS SUBJECT (calculus): the worked example shows every step with the \
name of the rule used and why; practice questions are AP-style (computation, "justify your \
answer") and each "why" is the full working. Terms are the rules and theorems with their \
conditions.""",
    "physics": """FOR THIS SUBJECT (physics): the worked example uses Given / Find / Idea / \
Solution / Check with units carried through, and describes its diagram in words; practice \
questions mix numeric, qualitative (claim, evidence, reasoning) and graph questions, and each \
"why" is the full working. Terms include each key equation with its symbols.""",
    "cybersecurity": """FOR THIS SUBJECT (cybersecurity): the worked example is a scenario \
(what happened, what went wrong, which control fits and why); practice questions are \
"why is this risky?" and "which control fits?" with the reasoning in "why". Terms spell out \
every acronym.""",
}


def guide_extra(subject):
    kind = kind_of(subject)
    return ("\n\n" + NOTATION + ("\n\n" + GUIDE_EXTRA[kind] if kind in GUIDE_EXTRA else "")
            if kind else "")


def pack_extra(subject):
    kind = kind_of(subject)
    return ("\n\n" + NOTATION + ("\n\n" + PACK_EXTRA[kind] if kind in PACK_EXTRA else "")
            if kind else "")
