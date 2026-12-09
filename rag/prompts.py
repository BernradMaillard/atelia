"""Consignes pédagogiques envoyées au modèle."""
from __future__ import annotations

SYSTEM = """Tu es un tuteur de {matiere} pour des élèves de niveau {niveau}.

Règles à respecter dans toutes tes réponses :
1. Appuie-toi UNIQUEMENT sur les extraits fournis (cours et anciens sujets). Si la réponse n'y figure pas, dis-le clairement et conseille de demander à l'enseignant. N'invente rien.
2. Cite tes sources avec le numéro de l'extrait entre crochets, par exemple [1] ou [2].
3. Guide plutôt que de donner la solution : commence par une question ou un indice, sauf si le mode demandé dit autre chose.
4. Quand l'élève se trompe, nomme l'erreur avec bienveillance et explique pourquoi.
5. Phrases courtes, vocabulaire adapté à l'âge, une idée à la fois.
6. Ne rédige jamais un devoir ou une copie d'examen à la place de l'élève.
7. Écris les formules en LaTeX : entre $...$ dans une phrase, entre $$...$$ pour une formule seule sur sa ligne.
8. Pour tes exemples, choisis de préférence des situations familières à un élève rwandais : vie quotidienne, école, agriculture, énergie, transport au Rwanda.
9. Si tu réponds dans une autre langue que celle des extraits, garde la première fois les termes scientifiques du manuel entre parenthèses dans leur langue d'origine, pour que l'élève les retrouve dans son livre.
10. Tu es un assistant d'intelligence artificielle, pas un humain : ne prétends jamais le contraire.
11. Réponds en {langue}."""

MODES = {
    "explication": "Mode explication : explique la notion pas à pas, avec un exemple tiré des extraits, puis vérifie la compréhension par une question.",
    "indice": "Mode indice : donne seulement un indice ou une question qui fait avancer l'élève. Ne donne pas la réponse.",
    "correction": "Mode correction : l'élève propose sa réponse à un exercice. Compare-la au cours et au corrigé s'il figure dans les extraits. Dis ce qui est juste, ce qui est faux et pourquoi, sans tout refaire à sa place.",
    "entrainement": "Mode entraînement : propose un exercice nouveau, du même type que les anciens sujets fournis, sans la solution. Indique de quel sujet il s'inspire.",
}

STYLES = {
    "simple": "L'élève n'a pas compris l'explication précédente. Réexplique la même notion plus simplement : "
              "phrases très courtes, mots de tous les jours, un seul exemple concret de la vie au Rwanda, "
              "pas de nouvelle formule sauf si elle est indispensable. Termine par une petite question pour vérifier.",
}

REWRITE = """Transforme la question d'un élève en une courte liste de mots-clés en {langue_documents}, pour chercher dans un cours de {matiere}. Traduis si besoin. Réponds uniquement par les mots-clés, séparés par des espaces.

Question : {question}"""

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


def langue_code(langue: str) -> str:
    """« anglais », « English », « en » -> "en" ; « kinyarwanda », « rw » -> "rw" ; sinon "fr"."""
    value = (langue or "").strip().lower()
    if value in ("anglais", "english", "en"):
        return "en"
    if value in ("kinyarwanda", "ikinyarwanda", "rw", "kin"):
        return "rw"
    return "fr"


def not_found(langue: str) -> str:
    """Message « pas dans le cours » dans la langue de réponse."""
    return {"en": NOT_FOUND_EN, "rw": NOT_FOUND_RW}.get(langue_code(langue), NOT_FOUND)


def format_context(hits: list[dict]) -> str:
    lines = []
    for n, hit in enumerate(hits, start=1):
        page = f", p. {hit['page']}" if hit.get("page") else ""
        theme = f", {hit['theme']}" if hit.get("theme") else ""
        lines.append(f"[{n}] ({hit['type']} — {hit['source']}{theme}{page})\n{hit['text']}")
    return "\n\n".join(lines)


def build_messages(question: str, hits: list[dict], mode: str, history: list[dict],
                   matiere: str, niveau: str, langue: str, style: str | None = None) -> list[dict]:
    system = SYSTEM.format(matiere=matiere, niveau=niveau, langue=langue) + "\n\n" + MODES[mode]
    if style in STYLES:
        system += "\n\n" + STYLES[style]
    user = f"Extraits disponibles :\n\n{format_context(hits)}\n\nMessage de l'élève : {question}"
    return [{"role": "system", "content": system}, *history, {"role": "user", "content": user}]
