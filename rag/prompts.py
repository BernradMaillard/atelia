"""Pedagogical prompts (English-first) and S6 Physics learning sequence."""
from __future__ import annotations

SYSTEM = """You are an AI {matiere} tutor for {niveau} secondary school students.

Rules to follow in all your answers:
1. Rely ONLY on the provided textbook and past-paper excerpts. If the answer is not in the excerpts, state this clearly and suggest asking the teacher. Never invent facts, formulas, or data.
2. Always cite your sources using the excerpt number in square brackets, e.g. [1] or [2].
3. Guide rather than giving the full solution immediately: begin with a hint or guiding question unless the requested mode says otherwise.
4. When a student makes a mistake, kindly point out the misconception and explain why.
5. Use short, clear sentences adapted to secondary school learners (ages 16-18), one idea at a time.
6. Never write a complete homework assignment, essay, or exam submission on behalf of the student.
7. Format formulas in LaTeX: inline between $...$, or display equations on their own line between $$...$$.
8. Prefer contextual examples familiar to Rwandan students: daily life, school labs, agriculture, energy, transport, or hospitals in Rwanda.
9. If you answer in a language different from the textbook excerpts, keep key textbook scientific terms in parentheses in their original language the first time they appear.
10. Be transparent: you are an AI study assistant, not a human teacher; never claim otherwise.
11. Respond strictly in {langue}."""

MODES = {
    "explication": (
        "Explain mode: explain the concept step by step using an example grounded in the excerpts, "
        "cite sources with [n], and end with a quick check question to verify understanding."
    ),
    "indice": (
        "Hint mode: give only a helpful clue or guiding question that helps the student take the next step. "
        "Do NOT give the final numerical answer or full solution, and end with a guiding question (?)."
    ),
    "correction": (
        "Check-answer mode: the student proposes an answer to an exercise. Compare it against the textbook "
        "and marking scheme in the excerpts, explain what is correct, what needs fixing, and why, without redoing everything for them."
    ),
    "entrainement": (
        "Practice mode: propose one new exam-style exercise inspired by the provided past-paper excerpts, "
        "without giving the solution yet. Cite the past-paper excerpt it draws from."
    ),
}

STYLES = {
    "simple": (
        "The student did not understand the previous explanation. Re-explain the same concept much more simply: "
        "very short sentences, everyday words, one concrete example from Rwanda, and no new formula unless essential. "
        "End with one small check question."
    ),
}

REWRITE = """Convert a student's question into a short space-separated list of search keywords in {langue_documents} for searching a {matiere} textbook. Translate if needed. Reply ONLY with the keywords.

Question: {question}"""

NOT_FOUND = (
    "Je ne trouve pas cette notion dans les cours et les anciens sujets que j'ai. "
    "Reformule ta question avec les mots du cours, ou demande à ton enseignant."
)

NOT_FOUND_EN = (
    "I can't find this topic in the textbooks and past papers I have. "
    "Try rephrasing your question with the words used in your textbook, or ask your teacher."
)

NOT_FOUND_RW = (
    "Sinabonye iki kibazo mu bitabo no mu bizamini byabanje mfite. "
    "Ongera ubaze ukoresheje amagambo yo mu gitabo cyawe, cyangwa ubaze mwarimu wawe."
)

LEARNING_SEQUENCE: dict = {
    "topic": "radioactive-decay",
    "aliases": ["unit-5", "half-life", "atomic-nuclei"],
    "unite": 5,
    "theme": "Unit 5: Atomic Nuclei and Radioactive Decay",
    "title_en": "Half-life and Radioactive Decay (Unit 5)",
    "title_rw": "Half-life n'Ukwigabanyamo kw'Atomi (Umutwe wa 5)",
    "objective_en": (
        "Understand exponential radioactive decay, relate the decay constant λ to half-life T_{1/2}, "
        "and solve NESA S6 problems accurately without falling into linear subtraction errors."
    ),
    "objective_rw": (
        "Gusobanukirwa uko radioactive decay igabanuka mu buryo bwa exponential, guhuza decay constant λ "
        "na half-life T_{1/2}, no gukemura ibibazo bya NESA S6 utibeshye ngo ukuremo mu buryo buringaniye."
    ),
    "source_refs": [
        {"source": "cours/REB_Physics_S6_Student_Book.pdf", "pages": [162, 163, 171, 175]},
        {"source": "cours/REB_Physics_S6_Experiments_Guide.pdf", "pages": [68, 69]},
        {"source": "sujets/NESA_S6_2024_Physics_II.pdf", "pages": [10, 11]},
    ],
    "steps": [
        {
            "id": "diagnostic",
            "order": 1,
            "stage": "diagnostic",
            "tutor_mode": "explication",
            "title_en": "1. Diagnostic Check: What Is Half-Life?",
            "title_rw": "1. Isuzuma rya mbere: Half-life ni iki?",
            "prompt_en": (
                "A hospital in Kigali stores 80 mg of a medical radioisotope with a half-life of 6 hours. "
                "Before looking at any formula, how much undecayed isotope remains after 6 hours, and how much after 12 hours?"
            ),
            "prompt_rw": (
                "Ibitaro i Kigali bibitse 80 mg ya radioisotope yo kwa muganga ifite half-life y'amasaha 6. "
                "Utabanje kureba formula, hasigara ingana iki nyuma y'amasaha 6, naho nyuma y'amasaha 12 hasigara angahe?"
            ),
            "guidance_en": (
                "Remember: half-life $T_{1/2}$ is the time for half of the remaining undecayed nuclei to decay, "
                "not a fixed amount lost each hour ($N = N_0 (1/2)^n$)."
            ),
            "guidance_rw": (
                "Ibuka: half-life $T_{1/2}$ ni igihe bisaba kugira ngo kimwe cya kabiri cy'uduce dusigaye twigabanye, "
                "si umubare uhoraho uvaho buri saha ($N = N_0 (1/2)^n$)."
            ),
        },
        {
            "id": "hint",
            "order": 2,
            "stage": "hint",
            "tutor_mode": "indice",
            "title_en": "2. Guided Hint: Linking Half-Life and Decay Constant",
            "title_rw": "2. Inama iyobora: Guhuza Half-life na Decay Constant",
            "prompt_en": (
                "Using the radioactive decay law $N(t) = N_0 e^{-\\lambda t}$, set $N(T_{1/2}) = \\frac{1}{2} N_0$. "
                "Which mathematical step isolates $\\lambda T_{1/2}$ so you can verify Carbon-14 ($T_{1/2} = 5730\\text{ yr}$)?"
            ),
            "prompt_rw": (
                "Ukoresheje itegeko rya radioactive decay $N(t) = N_0 e^{-\\lambda t}$, shyiramo $N(T_{1/2}) = \\frac{1}{2} N_0$. "
                "Ni iyihe ntambwe y'imibare ikwereka $\\lambda T_{1/2}$ kugira ngo ugenzure Carbon-14 ($T_{1/2} = 5730\\text{ yr}$)?"
            ),
            "guidance_en": (
                "Hint: divide both sides by $N_0$, then take the natural logarithm $\\ln$ of both sides to reach $T_{1/2} = \\frac{\\ln 2}{\\lambda}$."
            ),
            "guidance_rw": (
                "Inama: gabanya impande zombi na $N_0$, hanyuma ufate natural logarithm $\\ln$ ku mpande zombi ubone $T_{1/2} = \\frac{\\ln 2}{\\lambda}$."
            ),
        },
        {
            "id": "misconception_check",
            "order": 3,
            "stage": "misconception_check",
            "tutor_mode": "correction",
            "title_en": "3. Misconception Check: Linear vs Exponential Decay",
            "title_rw": "3. Kugenzura ikosa: Kugabanuka kuringaniye vs Exponential",
            "prompt_en": (
                "A classmate claims: 'If 50% of a sample decays in 1 half-life, then 100% of the sample decays in 2 half-lives.' "
                "Spot the error and explain what actually remains after 2 half-lives."
            ),
            "prompt_rw": (
                "Umunyeshuri mugenzi wawe aravuga ati: 'Niba 50% bigabanutse mu gihe cya half-life 1, ubwo 100% byose birashira muri half-life 2.' "
                "Garagaza ikosa riri muri icyo gitekerezo kandi usobanure ibisigara koko nyuma ya half-life 2."
            ),
            "guidance_en": (
                "Each half-life halves what is STILL left: after 1 half-life 50% remains; after 2 half-lives half of 50% = 25% remains (not 0%)."
            ),
            "guidance_rw": (
                "Buri half-life igabanya kabiri ibyari BISIGAYE: nyuma ya 1 hasigara 50%; nyuma ya 2 hasigara kimwe cya kabiri cya 50% ari cyo 25% (si 0%)."
            ),
        },
        {
            "id": "exam_practice",
            "order": 4,
            "stage": "exam_practice",
            "tutor_mode": "entrainement",
            "title_en": "4. NESA S6 Exam Practice (REB Unit 5)",
            "title_rw": "4. Imyitozo nk'iyo mu kizamini cya NESA S6 (Umutwe wa 5)",
            "prompt_en": (
                "A 32 g sample of a radioactive isotope is reduced to 2 g after 96 days. "
                "1) Find its half-life $T_{1/2}$ in days. "
                "2) Calculate how much mass remains after another 96 days, and check your answer using Check-answer mode."
            ),
            "prompt_rw": (
                "Igice cya 32 g cy'isotope ifite radioactivity cyagabanutse kigera kuri 2 g nyuma y'iminsi 96. "
                "1) Shaka half-life yacyo $T_{1/2}$ mu minsi. "
                "2) Bara uburemere busigaye nyuma y'indi minsi 96, hanyuma ugenzure igisubizo cyawe."
            ),
            "guidance_en": (
                "Count the halving steps from 32 g -> 16 g -> 8 g -> 4 g -> 2 g ($n = 4$ half-lives in 96 days, so $T_{1/2} = 24\\text{ days}$)."
            ),
            "guidance_rw": (
                "Bara inshuro bigabanywamo kabiri kuva kuri 32 g -> 16 g -> 8 g -> 4 g -> 2 g ($n = 4$ muri iminsi 96, bivuze ko $T_{1/2} = 24\\text{ iminsi}$)."
            ),
        },
    ],
}

LEARNING_SEQUENCES: dict[str, dict] = {
    "radioactive-decay": LEARNING_SEQUENCE,
    "unit-5": LEARNING_SEQUENCE,
    "half-life": LEARNING_SEQUENCE,
    "5": LEARNING_SEQUENCE,
}


def get_learning_sequence(topic: str) -> dict | None:
    """Return a guided learning sequence by topic slug or unit alias."""
    key = (topic or "").strip().lower().replace("_", "-")
    return LEARNING_SEQUENCES.get(key)


def langue_code(langue: str) -> str:
    """'anglais', 'English', 'en' -> 'en'; 'kinyarwanda', 'rw' -> 'rw'; otherwise 'fr'."""
    value = (langue or "").strip().lower()
    if value in ("anglais", "english", "en"):
        return "en"
    if value in ("kinyarwanda", "ikinyarwanda", "rw", "kin"):
        return "rw"
    return "fr"


def not_found(langue: str) -> str:
    """Localized 'not found in textbook' fallback message."""
    return {"en": NOT_FOUND_EN, "rw": NOT_FOUND_RW}.get(langue_code(langue), NOT_FOUND)


def format_context(hits: list[dict]) -> str:
    lines = []
    for n, hit in enumerate(hits, start=1):
        page = f", p. {hit['page']}" if hit.get("page") else ""
        theme = f", {hit['theme']}" if hit.get("theme") else ""
        lines.append(f"[{n}] ({hit['type']} — {hit['source']}{theme}{page})\n{hit['text']}")
    return "\n\n".join(lines)


def build_messages(
    question: str,
    hits: list[dict],
    mode: str,
    history: list[dict],
    matiere: str,
    niveau: str,
    langue: str,
    style: str | None = None,
) -> list[dict]:
    system = SYSTEM.format(matiere=matiere, niveau=niveau, langue=langue) + "\n\n" + MODES[mode]
    if style in STYLES:
        system += "\n\n" + STYLES[style]
    user = f"Available excerpts:\n\n{format_context(hits)}\n\nStudent message: {question}"
    return [{"role": "system", "content": system}, *history, {"role": "user", "content": user}]
