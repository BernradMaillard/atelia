// Tests de l'adaptateur Qwen2.5 navigateur (Niveau 2) : sans modèle, il doit toujours se replier proprement.
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  QWEN_MODELS, isWebGPUSupported, recommendModel, buildOfflinePrompt,
  generateOfflineAnswer, loadQwenModel, unloadModel,
} from "../../web/offline-llm.js";

const hits = [
  { numero: 1, source: "cours/REB_Physics_S6_Student_Book.pdf", page: 83, section: "5.2 Half-life",
    text: "The half-life is the time taken for half of the radioactive nuclei to decay." },
];

test("les deux modèles Qwen2.5 sont décrits avec leur taille réelle", () => {
  assert.ok(QWEN_MODELS["Qwen2.5-0.5B-Instruct"].repo.startsWith("onnx-community/"));
  assert.ok(QWEN_MODELS["Qwen2.5-1.5B-Instruct"].downloadMB > QWEN_MODELS["Qwen2.5-0.5B-Instruct"].downloadMB);
});

test("sans WebGPU (Node, vieux téléphone) isWebGPUSupported renvoie false", async () => {
  assert.equal(await isWebGPUSupported(), false);
});

test("recommendModel choisit selon la mémoire et WebGPU, ou rien", () => {
  assert.equal(recommendModel({ ramGB: 2, webgpu: false }), null);
  assert.equal(recommendModel({ ramGB: 4, webgpu: false }), "Qwen2.5-0.5B-Instruct");
  assert.equal(recommendModel({ ramGB: 8, webgpu: true }), "Qwen2.5-1.5B-Instruct");
  assert.equal(recommendModel({ ramGB: undefined, webgpu: false }), null);
});

test("le prompt hors-ligne cite les passages et impose la langue et le mode", () => {
  const msgs = buildOfflinePrompt("What is half-life?", hits, "indice", "rw");
  const all = msgs.map((m) => m.content).join("\n");
  assert.match(all, /\[1\]/);
  assert.match(all, /Kinyarwanda/);
  assert.match(all, /hint/i);
  assert.match(all, /page 83/);
});

test("sans modèle chargé : repli explicite vers le Niveau 1", async () => {
  unloadModel();
  const res = await generateOfflineAnswer("What is half-life?", hits, "explication", "en");
  assert.equal(res.usedSLM, false);
  assert.equal(res.fallbackReason, "model_not_loaded");
});

test("chargement impossible (hors-ligne, pas de bibliothèque) : erreur claire, pas de plantage", async () => {
  const failing = async () => { throw new Error("network down"); };
  const res = await loadQwenModel("Qwen2.5-0.5B-Instruct", () => {}, { importer: failing });
  assert.equal(res.ok, false);
  assert.equal(res.fallbackReason, "library_unavailable");
});

test("avec un générateur simulé : réponse du petit modèle, usedSLM true", async () => {
  const fakeLib = {
    env: {},
    pipeline: async () => async (_messages, _opts) => [
      { generated_text: [{ role: "assistant", content: "Half-life is the time for half the nuclei to decay [1]." }] },
    ],
  };
  const loaded = await loadQwenModel("Qwen2.5-0.5B-Instruct", () => {}, { importer: async () => fakeLib });
  assert.equal(loaded.ok, true);
  const res = await generateOfflineAnswer("What is half-life?", hits, "explication", "en");
  assert.equal(res.usedSLM, true);
  assert.match(res.text, /\[1\]/);
  unloadModel();
});
