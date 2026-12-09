// Atelia — Niveau 2 hors-ligne (optionnel) : un petit modèle Qwen2.5 qui tourne DANS le navigateur
// (Transformers.js : WebGPU si le téléphone l'a, sinon WebAssembly). L'élève le télécharge une seule fois,
// en ligne ; ensuite il est lu depuis le cache du navigateur, sans connexion.
// Si quoi que ce soit manque (pas de modèle, pas assez de mémoire, erreur), on renvoie { usedSLM: false,
// fallbackReason } et l'application répond avec le Niveau 1 (offline-rag.js), qui marche partout.

export const TRANSFORMERS_URL = "https://cdn.jsdelivr.net/npm/@huggingface/transformers@4.3.2/dist/transformers.min.js";

// Tailles réelles des fichiers ONNX sur Hugging Face (onnx-community), relevées le 2026-12-09.
export const QWEN_MODELS = {
  "Qwen2.5-0.5B-Instruct": {
    repo: "onnx-community/Qwen2.5-0.5B-Instruct",
    label: "Qwen2.5 0.5B",
    webgpu: { dtype: "q4f16", downloadMB: 483 },
    wasm: { dtype: "q8", downloadMB: 512 },
    downloadMB: 483,
    minRamGB: 4,
  },
  "Qwen2.5-1.5B-Instruct": {
    repo: "onnx-community/Qwen2.5-1.5B-Instruct",
    label: "Qwen2.5 1.5B",
    webgpu: { dtype: "q4f16", downloadMB: 1220 },
    wasm: null, // trop lent sans carte graphique sur un téléphone : WebGPU obligatoire
    downloadMB: 1220,
    minRamGB: 8,
  },
};

let generator = null;
let loadedId = null;
let loadedDevice = null;

export async function isWebGPUSupported() {
  try {
    if (typeof navigator === "undefined" || !navigator.gpu) return false;
    const adapter = await navigator.gpu.requestAdapter();
    return !!adapter;
  } catch {
    return false;
  }
}

export async function deviceProfile() {
  const ramGB = typeof navigator !== "undefined" && typeof navigator.deviceMemory === "number" ? navigator.deviceMemory : undefined;
  return { ramGB, webgpu: await isWebGPUSupported() };
}

// Le plus gros modèle que le téléphone peut raisonnablement faire tourner, ou null (alors : Niveau 1 seul).
// navigator.deviceMemory n'existe que sur Chrome/Android et plafonne à 8 : mémoire inconnue → aucune recommandation.
export function recommendModel({ ramGB, webgpu } = {}) {
  if (typeof ramGB !== "number") return null;
  const big = QWEN_MODELS["Qwen2.5-1.5B-Instruct"];
  if (webgpu && ramGB >= big.minRamGB) return "Qwen2.5-1.5B-Instruct";
  if (ramGB >= QWEN_MODELS["Qwen2.5-0.5B-Instruct"].minRamGB) return "Qwen2.5-0.5B-Instruct";
  return null;
}

export function isModelLoaded() { return !!generator; }
export function loadedModel() { return loadedId ? { id: loadedId, device: loadedDevice } : null; }
export function unloadModel() { generator = null; loadedId = null; loadedDevice = null; }

const MODE_RULES = {
  explication: "Explain the idea step by step, simply, for a Senior 6 student.",
  indice: "Give ONE hint only (never the final answer), then ask the student one guiding question.",
  correction: "Say what is correct and what must be fixed in the student's answer; do not just give the solution.",
  entrainement: "Write one short exam-style exercise on this topic, without its solution.",
};

export function buildOfflinePrompt(question, hits, mode = "explication", lang = "en") {
  const language = lang === "rw" ? "Kinyarwanda (keep the English physics terms from the textbook in brackets)" : "English";
  const context = (hits || []).map((h) =>
    `[${h.numero}] ${h.section || h.theme || ""} — ${String(h.source || "").split("/").pop()}, page ${h.page ?? "?"}\n${String(h.text || h.extrait || "").slice(0, 900)}`
  ).join("\n\n");
  return [
    {
      role: "system",
      content:
        "You are Atelia, an AI physics tutor for Rwandan Senior 6 students. You are an AI, not a person. " +
        "Use ONLY the numbered textbook passages below; if they do not contain the answer, say so. " +
        "Cite the passages you use like [1]. Keep it short (under 150 words). " +
        `${MODE_RULES[mode] || MODE_RULES.explication} Answer in ${language}.\n\nPassages:\n${context}`,
    },
    { role: "user", content: String(question || "") },
  ];
}

// Télécharge (la première fois) puis charge le modèle. importer permet de tester sans réseau.
export async function loadQwenModel(modelId, onProgress = () => {}, { importer, device } = {}) {
  const spec = QWEN_MODELS[modelId];
  if (!spec) return { ok: false, fallbackReason: "unknown_model" };
  const useWebGPU = device ? device === "webgpu" : await isWebGPUSupported();
  const variant = useWebGPU ? spec.webgpu : spec.wasm;
  if (!variant) return { ok: false, fallbackReason: "webgpu_required" };
  let lib;
  try {
    lib = await (importer ? importer() : import(/* @vite-ignore */ TRANSFORMERS_URL));
  } catch {
    return { ok: false, fallbackReason: "library_unavailable" };
  }
  try {
    if (lib.env) { lib.env.allowLocalModels = false; lib.env.useBrowserCache = true; }
    const pipe = await lib.pipeline("text-generation", spec.repo, {
      dtype: variant.dtype,
      device: useWebGPU ? "webgpu" : "wasm",
      progress_callback: (p) => {
        try { onProgress(p); } catch { /* l'interface ne doit pas casser le chargement */ }
      },
    });
    generator = pipe; loadedId = modelId; loadedDevice = useWebGPU ? "webgpu" : "wasm";
    return { ok: true, modelId, device: loadedDevice, downloadMB: variant.downloadMB };
  } catch (err) {
    unloadModel();
    const msg = String(err && err.message || err);
    const reason = /memory|allocation|OOM|out of/i.test(msg) ? "out_of_memory" : "model_load_failed";
    return { ok: false, fallbackReason: reason, error: msg };
  }
}

export async function generateOfflineAnswer(question, hits, mode = "explication", lang = "en", { maxNewTokens = 220 } = {}) {
  if (!generator) return { usedSLM: false, fallbackReason: "model_not_loaded" };
  if (!hits || !hits.length) return { usedSLM: false, fallbackReason: "no_passages" };
  try {
    const out = await generator(buildOfflinePrompt(question, hits, mode, lang), {
      max_new_tokens: maxNewTokens, do_sample: false, return_full_text: false,
    });
    const first = Array.isArray(out) ? out[0] : out;
    const gen = first && first.generated_text;
    const text = Array.isArray(gen) ? String((gen[gen.length - 1] || {}).content || "") : String(gen || "");
    if (!text.trim()) return { usedSLM: false, fallbackReason: "empty_output" };
    return { usedSLM: true, text: text.trim(), model: loadedId, device: loadedDevice };
  } catch (err) {
    return { usedSLM: false, fallbackReason: "generation_error", error: String(err && err.message || err) };
  }
}
