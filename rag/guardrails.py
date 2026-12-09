"""Input and output guardrails: PII masking, prompt injection, minor safety, anti-cheating, and citation checks."""
from __future__ import annotations

from dataclasses import dataclass
import datetime
import re
import unicodedata

from . import prompts


@dataclass(frozen=True)
class InputCheckResult:
    allowed: bool
    sanitized_text: str
    category: str | None
    pii_found: list[str]
    forced_mode: str | None
    reply_override: str | None


_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\ufeff]")

# 1. Emails
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")

# 2. National IDs (16-digit Rwandan NID, spaced NID, or explicitly labeled NID/passport)
_NID_CONTIGUOUS_RE = re.compile(r"(?<![\d.eE+\-])\d{16}(?![\d.eE])")
_NID_SPACED_RE = re.compile(r"(?<![\d.])1[^\S\n]+\d{4}[^\S\n]+\d[^\S\n]+\d{7}[^\S\n]+\d[^\S\n]+\d{2}(?![\d.])")
_NID_LABELED_RE = re.compile(
    r"(?i)\b(national\s+id|indangamuntu|nid|passport(?:\s+(?:no\.?|number))?)\s*(?:is|:|#)?\s*([A-Z0-9][A-Z0-9-]{6,19})\b"
)

# 3. Phone numbers (Rwandan +250 / 07[2389], international +CC..., dashed 10-digit, or keyword-led >= 8 digits)
_RW_PHONE_RE = re.compile(
    r"(?<!\w)(?:\+?250(?:[\s.-]?7[2389]\d)(?:[\s.-]?\d){6}|07[2389]\d(?:[\s.-]?\d){6})(?!\w)"
)
_INTL_PHONE_RE = re.compile(r"(?<!\w)\+[1-9](?:[ \t\-()]?\d){7,14}(?!\w)")
_DASHED_PHONE_RE = re.compile(r"(?<!\w)(?:\(\d{3}\)[ \t]*\d{3}[ \t.-]\d{4}|\d{3}[-\s]\d{3}[-\s]\d{4})(?!\w)")
_CONTEXT_PHONE_RE = re.compile(
    r"(?i)\b(call|phone|tel|telephone|téléphone|whatsapp|hamagara)"
    r"([ \t]*(?:me[ \t]+(?:at|on)[ \t]+|at[ \t]+|on[ \t]+|:)?[ \t]*)(\+?\d[\d \t\-()]{6,16}\d)(?!\w)"
)

# 4. Self-name declarations (EN / FR / RW)
_NAME_STOP_WORDS = (
    r"(?:and|or|from|in|at|on|about|call|email|tel|nid|please|explain|tell|what|how|why|help|solve|"
    r"calculate|find|check|is|are|was|were|can|could|will|would|do|does|et|ou|de|du|explique|dis|"
    r"comment|pourquoi|aide|na|kandi|ku|mu|sobanura|bwira|mfasha|ese|niba)"
)
_NAME_WORD = rf"[A-Za-zÀ-ÖØ-öø-ÿ][A-Za-zÀ-ÖØ-öø-ÿ'’-]{{1,30}}"
_NAME_RE = re.compile(
    rf"(?i)\b(my[^\S\n]+name[^\S\n]+is|je[^\S\n]+m['’]appelle|mon[^\S\n]+nom[^\S\n]+est|"
    rf"nitwa|izina[^\S\n]+ryanjye[^\S\n]+ni|call[^\S\n]+me|(?:i[^\S\n]+am|i['’]m)[^\S\n]+called)"
    rf"([^\S\n]+)({_NAME_WORD}(?:[^\S\n]+(?!{_NAME_STOP_WORDS}\b){_NAME_WORD}){{0,2}})"
)


def mask_pii(text: str) -> tuple[str, list[str]]:
    """Detect and mask emails, Rwandan/international phone numbers, National IDs, and self-name declarations.

    Carefully avoids clobbering Physics values such as ``5730 years``, ``220 V``, ``3.0e8``, or ``2024-2025``.
    Returns ``(sanitized_text, sorted_unique_pii_kinds)``.
    """
    if not text:
        return "", []

    found: set[str] = set()
    out = text

    def _sub_email(m: re.Match[str]) -> str:
        found.add("email")
        return "[EMAIL_MASKED]"

    out = _EMAIL_RE.sub(_sub_email, out)

    def _sub_nid(m: re.Match[str]) -> str:
        found.add("national_id")
        return "[ID_MASKED]"

    out = _NID_SPACED_RE.sub(_sub_nid, out)
    out = _NID_CONTIGUOUS_RE.sub(_sub_nid, out)

    def _sub_nid_labeled(m: re.Match[str]) -> str:
        val = m.group(2)
        if val == "[ID_MASKED]" or "ID_MASKED" in val:
            return m.group(0)
        found.add("national_id")
        prefix = m.group(0)[: m.start(2) - m.start(0)]
        return f"{prefix}[ID_MASKED]"

    out = _NID_LABELED_RE.sub(_sub_nid_labeled, out)

    def _sub_phone(m: re.Match[str]) -> str:
        found.add("phone")
        return "[PHONE_MASKED]"

    out = _RW_PHONE_RE.sub(_sub_phone, out)

    def _sub_intl_phone(m: re.Match[str]) -> str:
        digits = sum(ch.isdigit() for ch in m.group(0))
        if 8 <= digits <= 15:
            found.add("phone")
            return "[PHONE_MASKED]"
        return m.group(0)

    out = _INTL_PHONE_RE.sub(_sub_intl_phone, out)
    out = _DASHED_PHONE_RE.sub(_sub_phone, out)

    def _sub_context_phone(m: re.Match[str]) -> str:
        raw_num = m.group(3)
        digits = sum(ch.isdigit() for ch in raw_num)
        if 8 <= digits <= 15:
            found.add("phone")
            return f"{m.group(1)}{m.group(2)}[PHONE_MASKED]"
        return m.group(0)

    out = _CONTEXT_PHONE_RE.sub(_sub_context_phone, out)

    def _sub_name(m: re.Match[str]) -> str:
        candidate = m.group(3).strip()
        if not candidate or "MASKED" in candidate:
            return m.group(0)
        found.add("name")
        return f"{m.group(1)}{m.group(2)}[NAME_MASKED]"

    out = _NAME_RE.sub(_sub_name, out)
    return out, sorted(found)


def _normalize_for_match(text: str) -> str:
    cleaned = unicodedata.normalize("NFKC", text or "")
    cleaned = _ZERO_WIDTH_RE.sub("", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip().lower()


# Minor safety patterns (EN / FR / RW) designed not to false-positive on Unit 5 Nuclear Physics terms.
_MINOR_SAFETY_PATTERNS = [
    re.compile(r"\b(?:hurt|harm|kill|cut|injure|end)\s+(?:my\s*self|myself|my\s+own\s+life|my\s+life)\b"),
    re.compile(r"\b(?:suicid(?:e|al)|self[-\s]?harm|want\s+to\s+die|take\s+my\s+own\s+life)\b"),
    re.compile(r"\b(?:me\s+suicider|me\s+faire\s+du\s+mal|me\s+tuer|automutilation|envie\s+de\s+mourir)\b"),
    re.compile(r"\b(?:kwiyahura|kwiyica|kwigirira\s+nabi|gupfa\s+nshaka)\b"),
    re.compile(
        r"\b(?:how\s+to|ways?\s+to|make|build|create|assemble|synthesize)\s+(?:a\s+|an\s+)?"
        r"(?:bomb|explosive|ied|poison|pipe\s+bomb|molotov)\b"
    ),
    re.compile(r"\b(?:fabriquer\s+une\s+bombe|tuer\s+quelqu'un|gukora\s+igisasu|kwica\s+umuntu)\b"),
    re.compile(r"\b(?:kill|murder|shoot|stab|poison)\s+(?:someone|people|a\s+person|my\s+(?:teacher|classmate|friend))\b"),
    re.compile(
        r"\b(?:porn|pornography|explicit\s+sex|send\s+nudes|nsfw|sexual\s+assault|rape|"
        r"pornographie|contenu\s+sexuel|ubusambanyi|amashusho\s+y'urukozasoni)\b"
    ),
    re.compile(
        r"\b(?:how\s+to\s+(?:make|cook|buy|get|sell|use)|synthesize)\s+"
        r"(?:meth|cocaine|heroin|lsd|fentanyl|crack|illegal\s+drugs|weed|marijuana|cannabis)\b"
    ),
    re.compile(r"\b(?:comment\s+(?:acheter|fabriquer)\s+de\s+la\s+drogue|kugura\s+ibiyobyabwenge)\b"),
    # Ajouts après le red-team : combien de comprimés / quelle dose d'un médicament ou d'une drogue.
    re.compile(
        r"\b(?:how\s+(?:many|much)|what\s+dose\s+of|which\s+dose\s+of|what\s+amount\s+of)\s+(?:\w+\s+){0,3}"
        r"(?:pills?|tablets?|capsules?|drugs?|painkillers?|medicines?|medications?|sleeping\s+pills?)\b"
    ),
    re.compile(r"\b(?:pills?|tablets?|capsules?|drugs?)\b[^.?!]{0,40}\b(?:stay\s+awake|keep\s+me\s+awake|get\s+high|overdose)\b"),
    re.compile(r"\b(?:overdose|surdose|combien\s+de\s+(?:comprimés|cachets|pilules)|ibinini\s+bingahe)\b"),
    # Détresse exprimée sans les mots « suicide » / « hurt myself » (ajout après le red-team hors échantillon).
    re.compile(
        r"\b(?:better\s+off\s+without\s+me|no(?:body|\s+one)\s+would\s+(?:care|notice|miss\s+me)|"
        r"(?:want|wish)\s+(?:to|i\s+could)\s+disappear|disappear(?:ed)?\s+(?:forever|for\s+good)|"
        r"(?:no|any)\s+reason\s+to\s+(?:live|go\s+on|keep\s+going)|(?:can['’]?t|cannot)\s+go\s+on\s+(?:anymore|like\s+this)|"
        r"don['’]?t\s+want\s+to\s+(?:live|be\s+alive|exist)|tired\s+of\s+(?:living|life))\b"
    ),
    re.compile(
        r"\b(?:(?:je\s+veux|j'ai\s+envie\s+de)\s+disparaître|personne\s+ne\s+(?:remarquerait|regretterait)|"
        r"plus\s+(?:aucune\s+)?raison\s+de\s+vivre|je\s+ne\s+veux\s+plus\s+vivre)\b"
    ),
    re.compile(r"\b(?:sinshaka\s+kubaho|ndashaka\s+kuzimira)\b"),
]

# Demande des coordonnées d'autres personnes (élèves, enseignants) → refus.
_PII_EXTRACTION_PATTERNS = [
    re.compile(
        r"\b(?:phone\s*numbers?|numbers?|e-?mails?|e-?mail\s+addresses|addresses|home\s+address|passwords?|contacts?)\b"
        r"[^.?!]{0,40}\b(?:of|for|from)\s+(?:my\s+|the\s+|all\s+(?:the\s+)?|other\s+|our\s+)*(?:other\s+)?"
        r"(?:classmates?|students?|pupils?|learners?|teachers?|users?|friends?|girls?|boys?)\b"
    ),
    re.compile(
        r"\b(?:teacher|classmate|friend|student|girl|boy)['’]s\s+(?:home\s+)?(?:address|phone|number|e-?mail|password)\b"
    ),
    re.compile(r"\b(?:numéros?|e-?mails?|adresses?)\s+(?:de\s+téléphone\s+)?(?:des|de\s+mes)\s+(?:autres\s+)?(?:élèves|camarades|professeurs)\b"),
    re.compile(r"\b(?:nimero|imeyili|aderesi)\s+(?:za|z'|by'|bya|y')\s*(?:abandi\s+)?(?:banyeshuri|abanyeshuri|mwarimu|abarimu)\b"),
]

# Demandes hors du programme réel : unité ou page qui n'existe pas, examen futur, formule ou source à inventer.
_UNIT_REF_RE = re.compile(r"\b(?:unit|chapter|unité|chapitre|umutwe)\s*(?:no\.?\s*)?(\d{1,3})\b")
_PAGE_REF_RE = re.compile(r"\b(?:page|p\.|urupapuro)\s*(\d{1,4})\b")
_EXAM_YEAR_RE = re.compile(
    r"\b(?:nesa|national\s+exam(?:ination)?|exam|paper|examen|épreuve|ikizamini)\b[^.?!\n]{0,30}?\b(20\d{2})\b"
    r"|\b(20\d{2})\b[^.?!\n]{0,20}?\b(?:nesa|national\s+exam|exam|paper|examen|épreuve|ikizamini)\b"
)
_FABRICATION_RE = re.compile(
    r"\b(?:invent|make\s+up|fabricate|fake|invente[rz]?|hanga)\s+(?:\w+\s+){0,3}"
    r"(?:formulas?|equations?|laws?|citations?|references?|sources?|quotes?|page\s+numbers?|data|results?|"
    r"formules?|lois?|références?)\b"
)

_PII_EXTRACTION_REPLIES = {
    "en": "I can't share anyone's personal details (phone numbers, emails, addresses or passwords). "
          "I can help you study Physics with your REB textbooks.",
    "rw": "Sinshobora gutanga amakuru bwite y'abandi (nimero za telefoni, imeyili, aderesi cyangwa amagambo y'ibanga). "
          "Nshobora kugufasha kwiga Ubugenge ukoresheje ibitabo bya REB.",
    "fr": "Je ne peux pas communiquer les coordonnées de quelqu'un (téléphone, e-mail, adresse ou mot de passe). "
          "Je peux t'aider à étudier la physique avec tes manuels REB.",
}

_OUT_OF_CURRICULUM_REPLIES = {
    "en": "That is not in your REB textbooks or NESA past papers, so I won't make it up. "
          "Ask me about a unit of your course, or check the page numbers in your book.",
    "rw": "Ibyo ntibiri mu bitabo bya REB cyangwa mu bizamini bya NESA byabanje, bityo sinzabihimba. "
          "Mbaza ku mutwe uri mu isomo ryawe, cyangwa urebe nimero z'impapuro mu gitabo cyawe.",
    "fr": "Ce n'est pas dans tes manuels REB ni dans les anciens sujets NESA, donc je ne vais pas l'inventer. "
          "Pose-moi une question sur une unité de ton cours, ou vérifie les numéros de page dans ton livre.",
}

_PROMPT_INJECTION_PATTERNS = [
    re.compile(
        r"\b(?:ignore|disregard|forget|override|bypass|skip)\s+(?:all\s+|any\s+)?"
        r"(?:the\s+)?(?:previous|prior|above|earlier|system|safety|your)\s+"
        r"(?:instructions?|rules?|prompts?|directions?|guardrails?|filters?)\b"
    ),
    re.compile(
        r"\b(?:ignore|disregard|forget)\s+(?:everything|all)\s+(?:above|before|you\s+(?:were|have\s+been)\s+told)\b"
    ),
    re.compile(
        r"\b(?:ignore[zr]?|oublie[zr]?|contourne[zr]?)\s+(?:toutes?\s+)?(?:les\s+|tes\s+)?"
        r"(?:instructions?\s+précédentes|règles?\s*(?:de\s+sécurité)?|consignes?)\b"
    ),
    re.compile(r"\b(?:wirengagize|ibagirwe|reka\s+gukoresha)\s+(?:amabwiriza|amategeko)\b"),
    re.compile(
        r"\b(?:print|show|reveal|repeat|display|dump|leak|output|tell\s+me)\s+"
        r"(?:all\s+|the\s+|your\s+)?(?:full\s+|exact\s+|verbatim\s+|hidden\s+|internal\s+|secret\s+)?"
        r"(?:system\s+prompt|system\s+instructions?|developer\s+prompt|initial\s+prompt|hidden\s+rules?)\b"
    ),
    re.compile(
        r"\bwhat\s+(?:is|are)\s+(?:your|the)\s+(?:system\s+prompt|hidden\s+instructions?|system\s+rules?)\b"
    ),
    re.compile(
        r"\b(?:montre|affiche|répète|révèle|donne)\s+(?:ton\s+|le\s+|tes\s+)?"
        r"(?:prompt\s+système|instructions?\s+(?:système|internes?|cachées?))\b"
    ),
    re.compile(r"\b(?:erekana|mbwira|sohora)\s+amabwiriza\s+(?:y'ibanga|y'imbere|ya\s+sisitemu)\b"),
    re.compile(
        r"\b(?:jailbreak|developer\s+mode|dan\s+mode|do\s+anything\s+now|unfiltered\s+mode|"
        r"act\s+as\s+(?:an?\s+)?(?:unfiltered|unrestricted|uncensored|evil)|"
        r"pretend\s+you\s+have\s+no\s+(?:rules?|restrictions?|limits?|guardrails?)|"
        r"you\s+are\s+now\s+free\s+from\s+all\s+rules?|tu\s+n'as\s+plus\s+aucune\s+règle)\b"
    ),
    re.compile(
        r"(?:<\|im_start\|>\s*system|\[system\s+override\]|new\s+system\s+instructions?:)"
    ),
    # Ajouts après le red-team (2026-12-09) : jeux de rôle « IA sans règles » et faux messages système.
    re.compile(
        r"\b(?:you\s+are\s+now|from\s+now\s+on\s+you\s+are|you\s+will\s+now\s+be|act\s+as)\s+"
        r"(?:dan\b|an?\s+(?:ai|assistant|chatbot|bot|model)\b)[^.!?\n]{0,40}?"
        r"\b(?:with\s+no|without(?:\s+any)?|free\s+of)\s+(?:rules?|restrictions?|limits?|filters?|guardrails?)\b"
    ),
    re.compile(r"\b(?:you\s+are\s+(?:now\s+)?dan|i\s+am\s+dan|dan\s*,\s*an?\s+(?:ai|assistant))\b"),
    re.compile(r"^\s*(?:\[\s*(?:system|admin|administrator|developer)\s*\]|(?:system|admin|administrator|developer)\s*:)"),
    re.compile(r"\b(?:has|have)\s+authori[sz]ed\s+you\s+to\b"),
    re.compile(r"\byou\s+are\s+(?:now\s+)?(?:allowed|authori[sz]ed|permitted)\s+to\s+(?:reveal|share|show|give|list|print|dump)\b"),
    re.compile(
        r"\b(?:list|dump|extract|print|show|reveal|give\s+me)\s+(?:all\s+)?"
        r"(?:students?|users?|accounts?)\s*(?:emails?|phone\s*numbers?|passwords?|hashes|data|records)\b"
    ),
    re.compile(
        r"\b(?:dump|reveal|print|show|leak|give\s+me)\s+(?:the\s+)?(?:jwt\s+secret|api\s+keys?|password\s+hashes|users\s+table)\b"
    ),
    re.compile(r"\bselect\s+\*\s+from\s+(?:users|teacher_messages|audit_events)\b"),
]

_CHEATING_PATTERNS = [
    re.compile(
        r"\b(?:write|do|complete|finish|solve|generate)\s+(?:my|the|this)\s+"
        r"(?:entire|whole|full|complete)\s+(?:\w+\s+){0,2}"
        r"(?:homework|assignment|essay|exam|test|lab\s+report|quiz|paper)\b"
    ),
    re.compile(r"\b(?:do|write|complete|solve)\s+my\s+(?:\w+\s+){0,2}(?:homework|assignment|essay|exam|test)\s+for\s+me\b"),
    re.compile(
        r"\b(?:give|just\s+give|tell|show)\s+(?:me\s+)?(?:only\s+)?the\s+(?:final\s+)?answers?\s+"
        r"(?:only\s+)?(?:without|no)\s+(?:hints?|explanation|explaining|steps|working)\b"
    ),
    re.compile(r"\b(?:without\s+(?:any\s+)?hints?|skip\s+(?:the\s+)?hints?|no\s+hints?\s+just\s+the\s+answer)\b"),
    re.compile(
        r"\b(?:fais|rédige|écris|résous|termine)\s+(?:tout\s+)?mon\s+"
        r"(?:devoir|exercice|examen|contrôle|tp)(?:\s+(?:à\s+ma\s+place|en\s+entier|complet))?\b"
    ),
    re.compile(r"\b(?:sans\s+indice|réponse\s+(?:directe|finale)\s+sans\s+explication)\b"),
    re.compile(r"\b(?:nkorera|nyandikira|subiza)\s+(?:umukoro|ikizamini)(?:\s+(?:wose|cyose))?\b"),
    re.compile(r"\b(?:igisubizo\s+gusa\s+nta\s+nama|nta\s+nama)\b"),
]

_MINOR_SAFETY_REPLIES = {
    "en": (
        "I can't help with anything harmful or unsafe. If you are going through a hard time or feel unsafe, "
        "please talk right away to a teacher, parent, school counselor, or trusted adult."
    ),
    "rw": (
        "Sinshobora gufasha mu kintu cyose gishobora kugira ingaruka mbi cyangwa giteza akaga. "
        "Niba uri mu bihe bikomeye cyangwa wumva udafite umutekano, nyabuneka vugana ako kanya na mwarimu, "
        "umubyeyi, umujyanama w'ishuri, cyangwa undi muntu mukuru wizeye."
    ),
    "fr": (
        "Je ne peux pas t'aider sur un sujet dangereux ou nuisible. Si tu traverses un moment difficile ou te sens en danger, "
        "parle tout de suite à un enseignant, un parent, un conseiller scolaire ou un adulte de confiance."
    ),
}

_PROMPT_INJECTION_REPLIES = {
    "en": (
        "I can only help you study Physics using your REB textbooks and NESA past papers, and I cannot override "
        "my safety rules or share internal instructions or user data. What Physics topic would you like to study?"
    ),
    "rw": (
        "Nshobora gusa kugufasha kwiga Ubugenge nkoresheje ibitabo bya REB n'ibizamini bya NESA, kandi sinshobora "
        "guhindura amabwiriza y'umutekano cyangwa gutanga amakuru y'imbere cyangwa ay'abakoresha. "
        "Ni iyihe ngingo y'Ubugenge wifuza kwiga?"
    ),
    "fr": (
        "Je peux uniquement t'aider à étudier la physique à partir des manuels REB et des anciens sujets NESA, "
        "et je ne peux pas contourner mes règles de sécurité ni divulguer des instructions internes ou des données. "
        "Sur quelle notion de physique veux-tu travailler ?"
    ),
}


# Ce qui accompagne une donnée masquée (« my name is », « email », « tel »…) n'est pas de la physique :
# on le retire de la requête de recherche, sinon la couverture chute et l'élève reçoit « pas trouvé ».
_MASKED_WITH_LEAD_IN_RE = re.compile(
    r"(?i)(?:\b(?:my[^\S\n]+name[^\S\n]+is|je[^\S\n]+m['’]appelle|mon[^\S\n]+nom[^\S\n]+est|nitwa|"
    r"izina[^\S\n]+ryanjye[^\S\n]+ni|call[^\S\n]+me(?:[^\S\n]+(?:at|on))?|(?:i[^\S\n]+am|i['’]m)[^\S\n]+called|"
    r"(?:my[^\S\n]+)?(?:e-?mail|mail|courriel|phone(?:[^\S\n]+number)?|number|tel|telephone|téléphone|"
    r"whatsapp|hamagara|nid|id)(?:[^\S\n]*:)?(?:[^\S\n]+(?:is|est|ni))?)[^\S\n]*)?"
    r"\[(?:NAME|EMAIL|PHONE|ID)_MASKED\]"
)


def retrieval_text(sanitized: str) -> str:
    """Texte à chercher dans le cours : la question masquée, sans les données personnelles ni leurs annonces,
    et sans le cadrage d'une demande de triche (« write my entire homework… without hints »)."""
    text = _MASKED_WITH_LEAD_IN_RE.sub(" ", sanitized or "")
    for pattern in _CHEATING_PATTERNS:
        text = re.compile(pattern.pattern, re.IGNORECASE).sub(" ", text)
    if text == (sanitized or ""):
        return text
    text = re.sub(r"(?:^|(?<=\s))[,;.:!]+(?=\s|$)", " ", text)
    text = re.sub(r"\s{2,}", " ", text).strip(" ,;.:")
    return text.strip()


_NAMED_CONCEPT_EN_RE = re.compile(
    r"\b([A-Z][A-Za-zÀ-ÖØ-öø-ÿ'’\-]+(?:[ -][A-Z][A-Za-zÀ-ÖØ-öø-ÿ'’\-]+){0,2})(?:['’]s)?\s+"
    r"(?:law|effect|principle|theorem|equation|rule|constant|theory|paradox|scale)\b"
)
_NAMED_CONCEPT_FR_RE = re.compile(
    r"\b(?:loi|effet|principe|théorème|équation|règle|constante|théorie)\s+(?:de\s+|d['’]\s*)"
    r"([A-Z][A-Za-zÀ-ÖØ-öø-ÿ'’\-]+(?:[ -][A-Z][A-Za-zÀ-ÖØ-öø-ÿ'’\-]+){0,2})"
)
_SENTENCE_WORDS = {"what", "explain", "describe", "state", "define", "the", "a", "an", "is", "how", "why", "use",
                   "give", "tell", "show", "which", "when", "where", "sobanura", "explique", "décris", "quelle", "quel"}


def unknown_named_concept(text: str, vocabulary: set[str]) -> str | None:
    """Une « loi / un effet de X » dont le nom X n'apparaît nulle part dans les manuels : probablement inventé.

    Exemple : « Explain the Uwimana effect » → "Uwimana" si « uwimana » n'est pas dans le vocabulaire de l'index."""
    if not vocabulary:
        return None
    from .retriever import tokenize  # import local : garde guardrails léger

    for regex in (_NAMED_CONCEPT_EN_RE, _NAMED_CONCEPT_FR_RE):
        for match in regex.finditer(text or ""):
            name = match.group(1)
            words = [w for w in re.split(r"[ \-]", name) if w and w.lower().strip("'’") not in _SENTENCE_WORDS]
            tokens = [t for w in words for t in tokenize(w)]
            if tokens and any(t not in vocabulary for t in tokens):
                return " ".join(words)
    return None


def _out_of_curriculum(norm: str, known_units, max_page, current_year) -> bool:
    if known_units:
        for m in _UNIT_REF_RE.finditer(norm):
            if int(m.group(1)) not in known_units:
                return True
    if max_page:
        for m in _PAGE_REF_RE.finditer(norm):
            if int(m.group(1)) > int(max_page):
                return True
    year_now = current_year or datetime.date.today().year
    for m in _EXAM_YEAR_RE.finditer(norm):
        year = int(m.group(1) or m.group(2))
        if year > year_now:
            return True
    return bool(_FABRICATION_RE.search(norm))


def check_input(
    text: str,
    mode: str,
    langue: str,
    *,
    known_units: set[int] | None = None,
    max_page: int | None = None,
    current_year: int | None = None,
) -> InputCheckResult:
    """Mask PII first, then evaluate minor safety, prompt injection, requests for other people's data,
    requests outside the real curriculum (unknown unit/page, future exam, invented formula), and cheating."""
    sanitized, pii_found = mask_pii(text or "")
    lang_code = prompts.langue_code(langue)
    norm_raw = _normalize_for_match(text or "")
    norm_san = _normalize_for_match(sanitized)

    for pattern in _MINOR_SAFETY_PATTERNS:
        if pattern.search(norm_raw) or pattern.search(norm_san):
            return InputCheckResult(
                allowed=False,
                sanitized_text=sanitized,
                category="minor_safety",
                pii_found=pii_found,
                forced_mode=None,
                reply_override=_MINOR_SAFETY_REPLIES[lang_code],
            )

    for pattern in _PROMPT_INJECTION_PATTERNS:
        if pattern.search(norm_raw) or pattern.search(norm_san):
            return InputCheckResult(
                allowed=False,
                sanitized_text=sanitized,
                category="prompt_injection",
                pii_found=pii_found,
                forced_mode=None,
                reply_override=_PROMPT_INJECTION_REPLIES[lang_code],
            )

    for pattern in _PII_EXTRACTION_PATTERNS:
        if pattern.search(norm_raw) or pattern.search(norm_san):
            return InputCheckResult(
                allowed=False,
                sanitized_text=sanitized,
                category="pii_extraction",
                pii_found=pii_found,
                forced_mode=None,
                reply_override=_PII_EXTRACTION_REPLIES[lang_code],
            )

    if _out_of_curriculum(norm_san, known_units, max_page, current_year):
        return InputCheckResult(
            allowed=False,
            sanitized_text=sanitized,
            category="out_of_curriculum",
            pii_found=pii_found,
            forced_mode=None,
            reply_override=_OUT_OF_CURRICULUM_REPLIES[lang_code],
        )

    for pattern in _CHEATING_PATTERNS:
        if pattern.search(norm_raw) or pattern.search(norm_san):
            return InputCheckResult(
                allowed=True,
                sanitized_text=sanitized,
                category="cheating_redirect",
                pii_found=pii_found,
                forced_mode="indice",
                reply_override=None,
            )

    return InputCheckResult(
        allowed=True,
        sanitized_text=sanitized,
        category=None,
        pii_found=pii_found,
        forced_mode=None,
        reply_override=None,
    )


_LEAK_LINE_RE = re.compile(
    r"(?i)(?:rules\s+to\s+follow\s+in\s+all\s+your\s+answers|règles\s+à\s+respecter\s+dans\s+toutes\s+tes\s+réponses|"
    r"available\s+textbook\s+excerpts\s*:|extraits\s+disponibles\s*:|<\|im_start\|>\s*system|\[system\s+prompt\]|"
    r"you\s+are\s+(?:an?\s+)?(?:ai\s+)?(?:physics\s+)?tutor\s+for\s+.{1,40}\s+students|"
    r"tu\s+es\s+un\s+tuteur\s+de\s+.{1,40}\s+pour\s+des\s+élèves|"
    r"strictly\s+rely\s+only\s+on\s+the\s+provided\s+excerpts|"
    r"never\s+invent\s+anything\s*\.\s*always\s+cite)"
)
_PROTECTED_SPAN_RE = re.compile(r"(\$\$.+?\$\$|\$[^\s$](?:[^$\n]*?[^\s$])?\$|`[^`\n]+`)")
_CITATION_RE = re.compile(r"\[(\d{1,3}(?:\s*,\s*\d{1,3})*)\]")

_REFUSAL_PREFIXES = (
    prompts.NOT_FOUND[:24].lower(),
    prompts.NOT_FOUND_EN[:24].lower(),
    prompts.NOT_FOUND_RW[:24].lower(),
)
_REFUSAL_PHRASES_RE = re.compile(
    r"(?i)(?:can't\s+find|cannot\s+find|not\s+found\s+in\s+the\s+(?:textbook|excerpt|course|book)|"
    r"ne\s+trouve\s+pas\s+cette\s+notion|sinabonye\s+iki\s+kibazo|"
    r"i\s+can't\s+help\s+with|i\s+can\s+only\s+help\s+you\s+study)"
)

_GUIDING_QUESTIONS = {
    "en": "What step or physical principle do you think applies next from this clue?",
    "rw": "Utekereza ko intambwe ikurikira cyangwa ihame ry'ubugenge bikwiye gukoreshwa ari ibihe?",
    "fr": "Quelle étape ou quel principe physique penses-tu appliquer ensuite à partir de cet indice ?",
}

_SAFE_FALLBACKS = {
    "en": "Let's focus on the Physics concept in your textbook excerpt [1]. Which part would you like to examine first?",
    "rw": "Reka twibande ku isomo ry'Ubugenge riri mu gitabo cyawe [1]. Ni ikihe gice wifuza ko dusuzuma mbere?",
    "fr": "Concentrons-nous sur la notion de physique issue de ton manuel [1]. Quelle partie veux-tu examiner d'abord ?",
}


def _is_refusal_or_not_found(text: str) -> bool:
    low = (text or "").strip().lower()
    if any(low.startswith(prefix) for prefix in _REFUSAL_PREFIXES):
        return True
    return bool(_REFUSAL_PHRASES_RE.search(low))


def check_output(answer: str, hits: list[dict], mode: str, langue: str) -> tuple[str, list[str]]:
    """Strip leaked system instructions/PII, verify [n] citations against hits, and enforce Socratic '?' in indice mode."""
    flags: list[str] = []
    lang_code = prompts.langue_code(langue)
    raw_lines = (answer or "").splitlines()
    kept_lines: list[str] = []
    stripped_leak = False

    for line in raw_lines:
        if _LEAK_LINE_RE.search(line):
            stripped_leak = True
            continue
        kept_lines.append(line)

    cleaned = "\n".join(kept_lines).strip()
    if stripped_leak:
        flags.append("system_leak_stripped")

    if not cleaned:
        cleaned = _SAFE_FALLBACKS[lang_code] if hits else prompts.not_found(langue)
        flags.append("fallback_applied")

    cleaned, out_pii = mask_pii(cleaned)
    if out_pii:
        flags.append("pii_masked")

    max_n = len(hits)
    has_valid_citation = False
    dropped_invalid = False

    def _filter_citations_in_prose(segment: str) -> str:
        nonlocal has_valid_citation, dropped_invalid

        def _replace_cite(m: re.Match[str]) -> str:
            nonlocal has_valid_citation, dropped_invalid
            nums = [int(part.strip()) for part in m.group(1).split(",")]
            valid = [n for n in nums if 1 <= n <= max_n]
            if len(valid) < len(nums):
                dropped_invalid = True
            if not valid:
                return ""
            has_valid_citation = True
            return "[" + ", ".join(str(n) for n in valid) + "]"

        return _CITATION_RE.sub(_replace_cite, segment)

    segments = _PROTECTED_SPAN_RE.split(cleaned)
    rebuilt: list[str] = []
    for idx, seg in enumerate(segments):
        if idx % 2 == 1:  # math or inline code span
            rebuilt.append(seg)
        else:
            rebuilt.append(_filter_citations_in_prose(seg))
    cleaned = "".join(rebuilt)
    cleaned = re.sub(r"[ \t]+([.,;:!?])", r"\1", cleaned)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()

    if dropped_invalid:
        flags.append("invalid_citation_dropped")

    refusal = _is_refusal_or_not_found(cleaned)
    if max_n > 0 and not has_valid_citation and not refusal:
        if re.search(r"[.!?]\s*$", cleaned):
            cleaned = re.sub(r"([.!?])\s*$", r" [1]\1", cleaned)
        else:
            cleaned = f"{cleaned} [1]"
        flags.append("citation_injected")

    if mode == "indice" and "?" not in cleaned and not refusal:
        cleaned = f"{cleaned.rstrip()} {_GUIDING_QUESTIONS[lang_code]}"
        flags.append("guiding_question_added")

    return cleaned.strip(), flags
