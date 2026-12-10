// Atelia — Niveau 1 hors-ligne : recherche BM25 en JavaScript pur sur le pack de chapitres (< 10 chapitres).
// Aucune connexion, aucun modèle : fonctionne sur tout téléphone. Le découpage des mots reproduit
// exactement rag/retriever.py (tokenize), pour que le hors-ligne trouve les mêmes passages que le serveur.

const STOPWORDS = new Set(`
le la les l un une des de du d et en a au aux pour par sur sous dans est sont etre avoir ai as avons avez ont
que qui quoi ce cet cette ces se sa son ses leur leurs il elle ils elles on nous vous je j tu te me moi toi
ne n pas plus ou comment pourquoi quel quelle quels quelles avec sans mais donc or ni car si y c qu s m t
the an of to in is are and or for on with what why how which this that be it as at by from
dit dire explique expliquer explique donne donner peux peut faut veux aide aider svp stp merci bonjour
please explain tell give can could me my
`.split(/\s+/).filter(Boolean));

const LIGATURES = { "œ": "oe", "æ": "ae", "ß": "ss", "’": "'" };
const MIN_COVERAGE = 0.5; // comme MIN_COVERAGE côté serveur : en dessous, on dit « pas dans tes chapitres »

function lightStem(token) {
  if (token.length > 3 && "sx".includes(token[token.length - 1]) && !/^\d+$/.test(token)) return token.slice(0, -1);
  return token;
}

// Texte lisible d'un passage Markdown (manuels transcrits) : sans images, titres « ## », gras,
// ni balises LaTeX. Sert aux extraits affichés et à la recherche.
const GREEK = { alpha: "α", beta: "β", gamma: "γ", delta: "δ", varepsilon: "ε", epsilon: "ε", theta: "θ", lambda: "λ",
  mu: "μ", nu: "ν", pi: "π", rho: "ρ", sigma: "σ", tau: "τ", phi: "φ", varphi: "φ", omega: "ω", Delta: "Δ", Omega: "Ω",
  times: "×", cdot: "·", approx: "≈", leq: "≤", geq: "≥", pm: "±", circ: "°", infty: "∞", rightarrow: "→" };

function texPlain(tex) {
  let t = String(tex).replace(/([_^])\{([^{}]*)\}/g, (m, s, x) => (s === "^" ? "^" : "") + x);
  for (let i = 0; i < 3; i++) {
    t = t.replace(/\\frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}/g, "($1)/($2)")
      .replace(/\\sqrt\s*\{([^{}]*)\}/g, "√($1)")
      .replace(/\\(?:mathrm|text|mathit|operatorname|mathbf)\s*\{([^{}]*)\}/g, "$1")
      .replace(/([_^])\{([^{}]*)\}/g, (m, s, x) => (s === "^" ? "^" : "") + x);
  }
  return t.replace(/\\([A-Za-z]+)/g, (m, name) => GREEK[name] || " ")
    .replace(/[{}]/g, "").replace(/_/g, "").replace(/\s+/g, " ").trim();
}

export function plainText(md) {
  return String(md || "")
    .replace(/<!--[\s\S]*?-->/g, " ")
    .replace(/!\[[^\]]*\]\([^)]*\)/g, " ")
    .replace(/\$\$([\s\S]+?)\$\$|\$([^$\n]+)\$/g, (m, a, b) => " " + texPlain(a ?? b) + " ")
    .replace(/^[ \t]{0,3}#{1,6}[ \t]+/gm, "")
    .replace(/^[ \t]*[-•][ \t]+/gm, "")
    .replace(/\*\*([^*\n]+)\*\*/g, "$1")
    .replace(/^[ \t]*\|?[ \t]*(?:-{3,}[ \t]*\|?[ \t]*)+$/gm, " ")
    .replace(/[ \t]*\|[ \t]*/g, " · ")
    .replace(/\s+/g, " ").replace(/(?:\s*·\s*){2,}/g, " · ").replace(/^[\s·]+|[\s·]+$/g, "").trim();
}

export function tokenize(text) {
  let s = String(text || "").toLowerCase().replace(/[œæß’]/g, (ch) => LIGATURES[ch]);
  s = s.normalize("NFKD").replace(/\p{M}/gu, "");
  const tokens = s.match(/[a-z0-9]+/g) || [];
  return tokens
    .filter((t) => !STOPWORDS.has(t) && (t.length > 1 || /^\d+$/.test(t)))
    .map(lightStem);
}

// BM25 Okapi, mêmes paramètres que rank_bm25 (k1 = 1.5, b = 0.75, epsilon = 0.25).
class BM25 {
  constructor(docs, k1 = 1.5, b = 0.75, epsilon = 0.25) {
    this.k1 = k1; this.b = b;
    this.docs = docs;
    this.lengths = docs.map((d) => d.length);
    this.avgdl = this.lengths.reduce((a, n) => a + n, 0) / (docs.length || 1);
    this.tf = docs.map((d) => { const m = new Map(); for (const t of d) m.set(t, (m.get(t) || 0) + 1); return m; });
    const df = new Map();
    for (const m of this.tf) for (const t of m.keys()) df.set(t, (df.get(t) || 0) + 1);
    const n = docs.length;
    this.idf = new Map();
    let sum = 0;
    const negatives = [];
    for (const [t, f] of df) {
      const v = Math.log(n - f + 0.5) - Math.log(f + 0.5);
      this.idf.set(t, v); sum += v;
      if (v < 0) negatives.push(t);
    }
    const eps = epsilon * (sum / (df.size || 1));
    for (const t of negatives) this.idf.set(t, eps);
  }
  scores(query) {
    return this.tf.map((m, i) => {
      let s = 0;
      const norm = this.k1 * (1 - this.b + this.b * this.lengths[i] / (this.avgdl || 1));
      for (const q of query) {
        const f = m.get(q);
        if (!f) continue;
        s += (this.idf.get(q) || 0) * (f * (this.k1 + 1)) / (f + norm);
      }
      return s;
    });
  }
}

export class OfflineBM25 {
  constructor(pack) {
    this.pack = pack || {};
    this.chunks = Array.isArray(this.pack.offline_chunks) ? this.pack.offline_chunks : [];
    const corpus = this.chunks.map((c) => tokenize(`${plainText(c.text)} ${c.source || ""} ${c.theme || ""}`));
    this.tokenSets = corpus.map((d) => new Set(d));
    this.bm25 = new BM25(corpus);
    this.sections = [];
    for (const ch of this.pack.chapters || []) {
      for (const sec of ch.sections || []) {
        this.sections.push({ unite: ch.unite, theme: ch.theme, ...sec });
      }
    }
    this.sectionIndex = {
      en: new BM25(this.sections.map((s) => tokenize(`${s.title || ""} ${plainText(s.content_en)}`))),
      // En kinyarwanda, on cherche dans les deux langues : l'élève tape souvent le terme anglais du manuel.
      rw: new BM25(this.sections.map((s) => tokenize(`${s.title || ""} ${s.content_rw || ""} ${plainText(s.content_en)}`))),
    };
  }

  // Les k meilleurs passages (avec score BM25 et couverture de la question), comme Retriever.search.
  search(query, unite = null, k = 4) {
    const tokens = tokenize(query);
    if (!tokens.length || !this.chunks.length) return [];
    const wanted = new Set(tokens);
    const scores = this.bm25.scores(tokens);
    const order = scores.map((s, i) => [s, i]).sort((a, b) => b[0] - a[0]);
    const out = [];
    for (const [score, i] of order) {
      if (score <= 0) break;
      const c = this.chunks[i];
      if (unite != null && c.unite !== unite) continue;
      let common = 0;
      for (const t of wanted) if (this.tokenSets[i].has(t)) common++;
      out.push({ ...c, score: Math.round(score * 1000) / 1000, couverture: Math.round(common / wanted.size * 100) / 100, numero: out.length + 1 });
      if (out.length >= k) break;
    }
    return out;
  }

  // Recherche instantanée dans les sections du lecteur de chapitres, dans la langue choisie.
  searchChapters(query, lang = "en", k = 8) {
    const tokens = tokenize(query);
    if (!tokens.length || !this.sections.length) return [];
    const useRw = lang === "rw";
    const scores = (useRw ? this.sectionIndex.rw : this.sectionIndex.en).scores(tokens);
    return scores.map((s, i) => [s, i]).filter(([s]) => s > 0).sort((a, b) => b[0] - a[0]).slice(0, k)
      .map(([score, i]) => {
        const sec = this.sections[i];
        const hasRw = useRw && !!sec.content_rw;
        const text = hasRw ? sec.content_rw : sec.content_en || "";
        return {
          unite: sec.unite, theme: sec.theme, section_id: sec.id, title: sec.title,
          page: sec.page_start, lang: hasRw ? "rw" : "en", score: Math.round(score * 1000) / 1000,
          snippet: snippetAround(text, tokens),
        };
      });
  }
}

function snippetAround(text, tokens, size = 220) {
  const clean = plainText(text);
  const low = clean.toLowerCase().normalize("NFKD").replace(/\p{M}/gu, "");
  let at = -1;
  for (const t of tokens) { const i = low.indexOf(t); if (i >= 0 && (at < 0 || i < at)) at = i; }
  const start = Math.max(0, at - 60);
  const piece = clean.slice(start, start + size);
  return (start > 0 ? "… " : "") + piece + (start + size < clean.length ? " …" : "");
}

function firstSentences(text, max = 2) {
  const clean = plainText(text);
  const parts = clean.match(/[^.!?]+[.!?]+/g) || [clean];
  return parts.slice(0, max).join(" ").trim();
}

// Réponse de Niveau 1, sans modèle : les passages du manuel avec citations [n], la fiche relue
// (Q/R) la plus proche et les mots du glossaire. Rien n'est inventé : tout vient du pack.
export function answerFromPack(pack, question, { unite = null, lang = "en", k = 3, engine = null } = {}) {
  const searcher = engine || new OfflineBM25(pack);
  const hits = searcher.search(question, unite, k);
  const best = hits[0];
  if (!best || best.couverture < MIN_COVERAGE) {
    return { found: false, text: "", sources: [], flashcard: null, glossary: [], hits: [] };
  }
  const qTokens = new Set(tokenize(question));
  // Une fiche n'est montrée que si elle partage assez de mots avec la question (au moins 2, ou 60 % des mots),
  // sinon une fiche sans rapport passerait en tête de la réponse.
  const needed = Math.min(qTokens.size, Math.max(2, Math.ceil(0.6 * qTokens.size)));
  let flashcard = null;
  let bestScore = needed - 1;
  for (const ch of pack.chapters || []) {
    if (unite != null && ch.unite !== unite) continue;
    for (const fc of ch.flashcards || []) {
      const qText = `${fc.q_en || ""} ${lang === "rw" ? fc.q_rw || "" : ""}`;
      let s = 0;
      for (const t of new Set(tokenize(qText))) if (qTokens.has(t)) s++;
      if (s > bestScore) { bestScore = s; flashcard = fc; }
    }
  }
  const glossary = (pack.glossary || []).filter((g) => {
    const term = tokenize(g.en);
    return term.length && term.every((t) => qTokens.has(t));
  });

  const lines = [];
  if (flashcard) {
    const a = lang === "rw" && flashcard.a_rw ? flashcard.a_rw : flashcard.a_en;
    if (a) lines.push(a);
  }
  hits.forEach((h) => lines.push(`${firstSentences(h.text)} [${h.numero}]`));
  const sources = hits.map((h) => ({
    numero: h.numero, source: h.source, type: "cours", theme: h.theme || null,
    page: h.page ?? null, extrait: String(h.text || "").slice(0, 300), score: h.score,
  }));
  return { found: true, text: lines.join("\n\n"), sources, flashcard, glossary, hits };
}
