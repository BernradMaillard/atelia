// Tests du moteur de recherche hors-ligne (Niveau 1). Lancer : node --test tests/js
import { test } from "node:test";
import assert from "node:assert/strict";
import { OfflineBM25, tokenize, answerFromPack } from "../../web/offline-rag.js";

const pack = {
  chapters: [
    {
      unite: 5,
      theme: "Unit 5: Atomic nuclei and radioactive decay",
      sections: [
        { id: "u5-s1", title: "5.1 Radioactivity", page_start: 80, page_end: 82,
          content_en: "Radioactivity is the spontaneous emission of radiation by unstable nuclei.",
          content_rw: "Iyangizamirasire ni isohora ry'imirasire rikorwa n'inti zidahamye." },
        { id: "u5-s2", title: "5.2 Half-life", page_start: 83, page_end: 85,
          content_en: "The half-life is the time taken for half of the radioactive nuclei to decay.",
          content_rw: null },
      ],
      summary_en: "Nuclei, decay and half-life.",
      flashcards: [
        { q_en: "What is half-life?", a_en: "The time for half of the nuclei to decay.",
          q_rw: "Half-life ni iki?", a_rw: "Ni igihe kimwe cya kabiri cy'inti kibora.", page: 83 },
      ],
    },
    {
      unite: 7,
      theme: "Unit 7: Optical fibres",
      sections: [
        { id: "u7-s1", title: "7.1 Total internal reflection", page_start: 120, page_end: 121,
          content_en: "An optical fibre guides light by total internal reflection.", content_rw: null },
      ],
      summary_en: "Light guided in fibres.",
      flashcards: [],
    },
  ],
  glossary: [{ en: "half-life", rw: "igihe cyo kwigabanyamo kabiri", note: "" }],
  offline_chunks: [
    { id: 1, source: "cours/REB_Physics_S6_Student_Book.pdf", unite: 5, theme: "Unit 5: Atomic nuclei and radioactive decay",
      section: "5.2 Half-life", page: 83, text: "The half-life of a radioactive isotope is the time taken for half of its nuclei to decay. Carbon-14 has a half-life of 5730 years." },
    { id: 2, source: "cours/REB_Physics_S6_Student_Book.pdf", unite: 5, theme: "Unit 5: Atomic nuclei and radioactive decay",
      section: "5.1 Radioactivity", page: 80, text: "Alpha, beta and gamma radiation are emitted by unstable nuclei." },
    { id: 3, source: "cours/REB_Physics_S6_Student_Book.pdf", unite: 7, theme: "Unit 7: Optical fibres",
      section: "7.1 Total internal reflection", page: 120, text: "An optical fibre carries a light signal by total internal reflection at the core-cladding boundary." },
  ],
};

test("tokenize enlève accents, mots vides et pluriels simples", () => {
  assert.deepEqual(tokenize("Que dit la loi des nœuds ?"), ["loi", "noeud"]);
  assert.deepEqual(tokenize(""), []);
});

test("search classe le passage pertinent en premier, avec score et couverture", () => {
  const engine = new OfflineBM25(pack);
  const hits = engine.search("What is the half-life of carbon-14?");
  assert.ok(hits.length > 0);
  assert.equal(hits[0].id, 1);
  assert.ok(hits[0].score > 0);
  assert.ok(hits[0].couverture > 0.5 && hits[0].couverture <= 1);
  assert.equal(hits[0].numero, 1);
});

test("search filtre par unité et limite k", () => {
  const engine = new OfflineBM25(pack);
  const hits = engine.search("light signal nuclei", 7, 5);
  assert.ok(hits.every((h) => h.unite === 7));
  // un mot présent dans 2 passages sur 3 a un poids BM25 négatif (même règle que rank_bm25 côté serveur) :
  // on teste la limite k avec un mot discriminant
  assert.equal(engine.search("radiation nuclei", null, 1).length, 1);
  assert.deepEqual(engine.search("   "), []);
  assert.deepEqual(engine.search("photosynthesis chlorophyll"), []);
});

test("searchChapters trouve la section et montre le kinyarwanda quand il existe", () => {
  const engine = new OfflineBM25(pack);
  const rw = engine.searchChapters("radiation unstable nuclei", "rw");
  assert.equal(rw[0].section_id, "u5-s1");
  assert.match(rw[0].snippet, /Iyangizamirasire/);
  assert.equal(rw[0].lang, "rw");
  const fallback = engine.searchChapters("half-life decay", "rw");
  assert.equal(fallback[0].section_id, "u5-s2");
  assert.equal(fallback[0].lang, "en"); // pas de traduction : on montre l'anglais, honnêtement signalé
});

test("answerFromPack répond sans réseau avec citations [n], fiche et glossaire", () => {
  const res = answerFromPack(pack, "What is half-life?", { lang: "en" });
  assert.equal(res.found, true);
  assert.match(res.text, /\[1\]/);
  assert.equal(res.sources[0].numero, 1);
  assert.equal(res.sources[0].page, 83);
  assert.ok(res.flashcard && res.flashcard.q_en === "What is half-life?");
  assert.ok(res.glossary.some((g) => g.en === "half-life"));

  const rw = answerFromPack(pack, "Half-life ni iki?", { lang: "rw" });
  assert.equal(rw.found, true);
  assert.match(rw.text, /Ni igihe kimwe cya kabiri/); // la fiche relue en kinyarwanda passe en premier

  const none = answerFromPack(pack, "photosynthesis in plants", { lang: "en" });
  assert.equal(none.found, false);
  assert.deepEqual(none.sources, []);
});

test("answerFromPack ne montre pas une fiche qui ne partage qu'un mot avec la question", () => {
  const p = JSON.parse(JSON.stringify(pack));
  p.chapters[0].flashcards = [{ q_en: "What are the key points of radioactive decay?", a_en: "UNRELATED CARD", page: 80 }];
  const res = answerFromPack(p, "What is the half-life of a radioactive isotope?", { lang: "en" });
  assert.equal(res.found, true);
  assert.equal(res.flashcard, null);
  assert.doesNotMatch(res.text, /UNRELATED CARD/);
});
