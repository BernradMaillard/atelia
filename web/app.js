// Atelia — application des élèves et des enseignants (PWA, fonctionne hors-ligne sur le pack de chapitres).
// Modules : offline-rag.js (Niveau 1, recherche BM25 sans modèle) et offline-llm.js (Niveau 2, Qwen2.5 optionnel).
import { OfflineBM25, answerFromPack } from "./offline-rag.js";
import {
  QWEN_MODELS, deviceProfile, recommendModel, loadQwenModel, generateOfflineAnswer, isModelLoaded, loadedModel,
} from "./offline-llm.js";

const API = ""; // si la page est servie ailleurs que l'API, mettre ici l'adresse de l'API
const ASK_ENDPOINT = document.body.dataset.askEndpoint || "/web/ask";
const DAILY_GOAL = 5;
const SEQUENCE_TOPIC = "radioactive-decay";

// ---------- textes de l'interface : anglais et kinyarwanda ----------
// Les textes en kinyarwanda doivent être relus par un locuteur natif avant le pilote.
const TEXT = {
  en: {
    langName: "English", aiBadgeTitle: "Artificial intelligence",
    chapterLabel: "Chapter", allChapters: (s) => s + ": all chapters", loading: "Loading your course",
    unavailable: "Course not available", newChat: "New chat", ask: "Ask", yourMessage: "Your message",
    modesGroup: "What do you want the tutor to do?", daysInRow: " days in a row", points: " points",
    dailyGoal: "Daily goal", goal: (n) => n + " / " + DAILY_GOAL + " today", goalDone: "Daily goal reached",
    modes: {
      explication: { label: "Explain", help: "Explains a topic step by step.", placeholder: "Ask about a topic" },
      indice: { label: "Hint", help: "Gives you a clue, not the answer.", placeholder: "Paste your question" },
      correction: { label: "Check answer", help: "Says what is right and what to fix.", placeholder: "Question and your answer" },
      entrainement: { label: "Practice", help: "Writes a new exam-style exercise.", placeholder: "Name a topic" },
    },
    practiceHelp: "Write your answer to the exercise.", practicePlaceholder: "Your answer",
    titles: { explication: "Explanation", indice: "Hint", correction: "Feedback on your answer", entrainement: "Practice exercise" },
    simplerTitle: "Simpler explanation", notFound: "Not in your books", noAnswer: "No answer",
    greeting: (name) => "Hi! I'm " + name + ", an AI tutor. What would you like to learn today?",
    title: (s) => "Your " + s + " tutor",
    lead: "Every answer comes from your REB textbooks and NESA past papers, with the page to check.",
    tryThese: "Try one of these",
    smallPrint: (name) => name + " is an AI (artificial intelligence), not a person, and it can make mistakes: check the pages it cites. Do not type personal information such as your name or phone number.",
    smallPrintShort: (name) => name + " uses AI · Verify textbook pages · Never enter personal info.",
    sourcesTitle: "Check it in your books", page: "page", nationalExam: "National exam",
    yourTurn: "Your turn! Write your answer below and the tutor will check it.",
    thinking: "Looking in your textbooks", waking: "Waking up the tutor. The first question can take up to a minute",
    starting: "Starting the tutor. The first visit of the day can take up to a minute.",
    simpler: "Explain more simply", askTeacher: "Ask my teacher",
    showEnglish: "Show in English", showTranslated: "Show translation",
    translationFailed: "The translation did not work, so this answer is in English.",
    shareTitle: "Question for my teacher", shareAnswered: "The AI tutor answered:",
    shareNotFound: "The AI tutor could not find it in the books.", shareSources: "Pages:",
    copied: "Copied. Paste it in a message to your teacher.",
    sentToTeacher: "Sent to your teacher. Their reply will appear in Me.",
    errBusy: "The tutor is very busy right now. Try again in a minute.",
    errSlow: "You have asked a lot of questions in a short time. Take a short break, then try again.",
    errDay: "The tutor has reached its question limit for today. Come back tomorrow.",
    errGeneric: "The tutor could not answer this time. Try again.",
    errOffline: "The tutor cannot be reached. Check your internet connection, then try again.",
    tryAgain: "Try again",
    subjects: { physics: "Physics", maths: "Mathematics", submaths: "Subsidiary Mathematics" },
    level: (n) => "Senior " + n,
    examples: {
      physics: [
        { mode: "explication", text: "What is the half-life of a radioactive source?" },
        { mode: "explication", text: "How does an optical fibre carry a signal?" },
        { mode: "indice", text: "How do I find the beat frequency of two sound waves?" },
        { mode: "entrainement", text: "Radioactive decay" },
      ],
    },
    // shell, network, offline
    tabs: { tutor: "Tutor", chapters: "Chapters", sequence: "Guided path", me: "Me", teacher: "Teacher" },
    online: "Online", offline: "Offline",
    offlineL1: "Offline · from your downloaded chapters",
    offlineL2: (m) => "Offline · " + m + " on this phone",
    offlineNoPack: "You are offline and no chapters are saved on this phone. When you are online, open Me and download the offline pack.",
    offlineNotFound: "This is not in your downloaded chapters. Try other words, or ask again when you are online.",
    offlineGrace: "You are offline: you can read your saved chapters and ask the offline tutor. Sign in again when you are back online.",
    sessionExpired: "Your session has ended (12 hours). Please sign in again.",
    // auth
    signIn: "Sign in", signUp: "Create account", username: "Pseudonym (not your real name)",
    usernameHint: "3 to 32 letters, numbers, _ - or . — for example kagabo_s6",
    password: "Password", passwordHint: "At least 8 characters with a letter, a number and a symbol.",
    email: "Email (optional)", preferredLang: "Language", authLead: "Your answers come from your REB textbooks and NESA past papers.",
    authNoNetwork: "You need the internet to sign in the first time.",
    noAccountYet: "New here?", haveAccount: "Already have an account?",
    signOut: "Sign out", continueOffline: "Continue offline",
    // chapters
    chaptersTitle: "Chapters", chaptersLead: "Read your textbook by unit and section. Search finds the right page fast.",
    searchChapters: "Search all chapters", searchThis: "Search this chapter", noResults: "No section matches these words.",
    sections: (n) => n + " sections", savedOffline: "On this phone", back: "All chapters",
    summary: "Summary", quickCheck: "Quick check", showAnswer: "Show answer", teacherNotes: "From your teacher",
    exercise: "Exercise", note: "Note", notTranslated: "Not translated yet: shown in English.",
    pages: (a, b) => (a === b ? "p. " + a : "pp. " + a + "–" + b),
    textSmaller: "Smaller text", textBigger: "Bigger text", contrast: "High contrast",
    askAbout: "Ask the tutor about this",
    chaptersUnavailable: "Chapters are not available. Download the offline pack when you are online.",
    muraho: (name) => (name ? "Muraho, " + name + "!" : "Muraho!"),
    continueLabel: "Continue", pickUp: "Pick up where you left off.",
    yourUnits: (n) => "Your " + n + " units",
    savedCount: (n) => n + " on this phone",
    unitShort: (n) => "Unit " + n,
    onlineOnly: "Online",
    sectionsRead: (done, total) => done + " of " + total + " sections read",
    openGuidedPath: "Guided path", openTutorUnit: "Ask tutor",
    underReviewRw: "Kinyarwanda version: under review — shown in English.",
    photoCredits: "About and photo credits", photoCreditsLead: "Unit photos come from Wikimedia Commons under free licences.",
    streakCount: (n) => n + (n === 1 ? " day" : " days"),
    // sequence
    sequenceTitle: "Guided path", stepLabel: (n, total) => "Step " + n + " of " + total,
    showGuidance: "Show the guidance", workOnIt: "Work on it with the tutor", markDone: "Mark as done", done: "Done",
    sequenceSources: "Where it comes from", sequenceUnavailable: "The guided path is not available offline yet. Open it once when you are online.",
    stages: { diagnostic: "Diagnostic", hint: "Guided hint", misconception_check: "Common mistake", exam_practice: "Exam practice" },
    // me
    meTitle: "Me", account: "Account", role: "Role", sessionEnds: "Session ends", notSignedIn: "Not signed in.",
    offlinePack: "Offline pack", packLead: (n) => "Save " + n + " chapters on this phone to study without internet (Level 1, works on every phone).",
    downloadPack: "Download offline pack", updatePack: "Update offline pack", removePack: "Remove from this phone",
    packSaved: (n, kb, d) => n + " chapters saved (" + kb + " kB), " + d, packNone: "No chapters saved yet.",
    packDownloading: "Downloading chapters…", packDone: "Offline pack saved.", packFailed: "Download failed. Check your connection.",
    offlineAi: "Offline AI on this phone (optional)",
    offlineAiLead: "Level 2: a small Qwen2.5 model writes answers from your saved chapters without internet. It is a big download: use Wi-Fi. If your phone cannot run it, the offline tutor keeps working with Level 1.",
    memory: "Memory", webgpu: "Graphics acceleration (WebGPU)", yes: "Yes", no: "No", unknown: "Unknown",
    recommended: "Recommended for this phone", noRecommendation: "Your phone may be too small for a local model: Level 1 is the safe choice.",
    downloadModel: (label, mb) => "Download " + label + " (" + mb + " MB)", loadModel: (label) => "Load " + label,
    modelReady: (label, dev) => label + " is ready (" + dev + ").", modelLoading: "Preparing the model…",
    modelFailed: {
      library_unavailable: "The AI library could not be downloaded. Try again on Wi-Fi.",
      webgpu_required: "This model needs graphics acceleration (WebGPU), which this browser does not have.",
      out_of_memory: "Not enough memory on this phone. Level 1 stays available.",
      model_load_failed: "The model could not start on this phone. Level 1 stays available.",
      unknown_model: "Unknown model.",
    },
    needPackFirst: "Download the offline pack first.",
    display: "Reading comfort", myQuestions: "My questions to the teacher", noQuestions: "No questions yet.",
    waitingReply: "Waiting for a reply", teacherReplied: "Teacher's reply",
    // teacher / admin
    teacherTitle: "Teacher space", inbox: "Ask-my-teacher inbox", pending: "Pending", replied: "Replied", all: "All",
    reply: "Reply", sendReply: "Send reply", aiAnswer: "AI answer", unit: "Unit",
    addNote: "Add a note or exercise", kind: "Type", noteTitle: "Title", contentEn: "Text (English)", contentRw: "Text (Kinyarwanda, optional)",
    save: "Save", saved: "Saved.", analytics: "Class statistics (anonymous)", export: "Export", exportCsv: "CSV", exportJson: "JSON",
    statQuestions: "Questions", statAnswered: "Answered", statNotFound: "Not in the books", statLatency: "Average time (ms)",
    statBlocked: "Blocked by safety rules", statPii: "Personal data hidden", statPending: "Waiting in inbox",
    byUnit: "By unit", byMode: "By mode", byLang: "By language",
    admin: "Administration", users: "Users", active: "Active", createUser: "Create a user", create: "Create",
    audit: "Activity log (anonymous)", rebuild: "Rebuild the index", rebuildConfirm: "Rebuild the index from the documents now? It can take several minutes.",
    rebuilt: (n, c) => "Index rebuilt: " + n + " passages, " + c + " chapters.",
    staffOnly: "Only teachers and administrators can open this space.", needOnline: "This needs an internet connection.",
    loadFailed: "Could not load. Try again.",
  },
  rw: {
    langName: "Ikinyarwanda", aiBadgeTitle: "Ubwenge buhangano (AI)",
    chapterLabel: "Umutwe", allChapters: (s) => s + ": imitwe yose", loading: "Turimo gutegura isomo",
    unavailable: "Isomo ntiriboneka", newChat: "Ikiganiro gishya", ask: "Baza", yourMessage: "Ubutumwa bwawe",
    modesGroup: "Urashaka ko umufasha agukorera iki?", daysInRow: " iminsi ikurikiranye", points: " amanota",
    dailyGoal: "Intego y'umunsi", goal: (n) => n + " / " + DAILY_GOAL + " uyu munsi", goalDone: "Intego y'uyu munsi yagezweho",
    modes: {
      explication: { label: "Sobanura", help: "Agusobanurira isomo intambwe ku yindi.", placeholder: "Baza ku isomo" },
      indice: { label: "Inama", help: "Aguha inama, si igisubizo.", placeholder: "Andika ikibazo cyawe" },
      correction: { label: "Genzura", help: "Akwereka ibikwiye n'ibyo gukosora.", placeholder: "Ikibazo n'igisubizo cyawe" },
      entrainement: { label: "Imyitozo", help: "Aguha umwitozo mushya nk'uwo mu kizamini.", placeholder: "Vuga isomo" },
    },
    practiceHelp: "Andika igisubizo cy'umwitozo.", practicePlaceholder: "Igisubizo cyawe",
    titles: { explication: "Ibisobanuro", indice: "Inama", correction: "Igisubizo cyawe cyagenzuwe", entrainement: "Umwitozo" },
    simplerTitle: "Ibisobanuro byoroshye", notFound: "Ntibiri mu bitabo byawe", noAnswer: "Nta gisubizo",
    greeting: (name) => "Muraho! Ndi " + name + ", umufasha wa AI. Ni iki wifuza kwiga uyu munsi?",
    title: (s) => s + ": umufasha wawe",
    lead: "Buri gisubizo gikomoka mu bitabo bya REB no mu bizamini bya NESA byabanje, kandi kikwereka urupapuro rwo kugenzura.",
    tryThese: "Gerageza kimwe muri ibi",
    smallPrint: (name) => name + " ni AI (ubwenge buhangano), si umuntu, kandi ishobora kwibeshya: genzura impapuro yerekana. Ntukandike amakuru yawe bwite nk'izina cyangwa nimero ya telefoni.",
    smallPrintShort: (name) => name + " ikoresha AI · Genzura impapuro · Ntukandike amakuru bwite.",
    sourcesTitle: "Bigenzure mu bitabo byawe", page: "urupapuro", nationalExam: "Ikizamini cya Leta",
    yourTurn: "Ni wowe! Andika igisubizo cyawe hasi, umufasha arakigenzura.",
    thinking: "Ndashakisha mu bitabo byawe", waking: "Umufasha ari gukanguka. Ikibazo cya mbere gishobora gutwara umunota umwe",
    starting: "Umufasha ari gutangira. Gusura bwa mbere k'umunsi bishobora gutwara umunota umwe.",
    simpler: "Sobanura byoroshye", askTeacher: "Baza mwarimu",
    showEnglish: "Erekana mu Cyongereza", showTranslated: "Erekana mu Kinyarwanda",
    translationFailed: "Ubusemuzi ntibwakunze, iki gisubizo kiri mu Cyongereza.",
    shareTitle: "Ikibazo cyo kubaza mwarimu", shareAnswered: "Umufasha wa AI yashubije:",
    shareNotFound: "Umufasha wa AI ntiyabibonye mu bitabo.", shareSources: "Impapuro:",
    copied: "Byakoporowe. Bishyire mu butumwa wohereza mwarimu wawe.",
    sentToTeacher: "Byoherejwe kwa mwarimu. Igisubizo cye kizagaragara muri «Njye».",
    errBusy: "Umufasha afite benshi bamubaza ubu. Ongera ugerageze nyuma y'umunota umwe.",
    errSlow: "Wabajije ibibazo byinshi mu gihe gito. Fata akaruhuko gato, hanyuma wongere ugerageze.",
    errDay: "Umufasha yageze ku mubare w'ibibazo byemewe uyu munsi. Garuka ejo.",
    errGeneric: "Umufasha ntiyashoboye gusubiza ubu. Ongera ugerageze.",
    errOffline: "Ntibishoboka kugera ku mufasha. Genzura interineti yawe, hanyuma wongere ugerageze.",
    tryAgain: "Ongera ugerageze",
    subjects: { physics: "Ubugenge", maths: "Imibare", submaths: "Imibare y'inyongera" },
    level: (n) => "S" + n,
    examples: {
      physics: [
        { mode: "explication", text: "Half-life ni iki mu bugenge?" },
        { mode: "explication", text: "Optical fibre itwara ite amakuru?" },
        { mode: "indice", text: "Nabona nte beat frequency y'amajwi abiri?" },
        { mode: "entrainement", text: "Radioactive decay" },
      ],
    },
    tabs: { tutor: "Umufasha", chapters: "Imitwe", sequence: "Inzira", me: "Njye", teacher: "Mwarimu" },
    online: "Kuri interineti", offline: "Nta interineti",
    offlineL1: "Nta interineti · biva mu mitwe wabitse",
    offlineL2: (m) => "Nta interineti · " + m + " kuri iyi telefoni",
    offlineNoPack: "Nta interineti ufite kandi nta mutwe wabitse kuri iyi telefoni. Nugira interineti, fungura «Njye» ubike imitwe.",
    offlineNotFound: "Ibi ntibiri mu mitwe wabitse. Gerageza andi magambo, cyangwa wongere ubaze ufite interineti.",
    offlineGrace: "Nta interineti ufite: urashobora gusoma imitwe wabitse no kubaza umufasha udakeneye interineti. Ongera winjire nugira interineti.",
    sessionExpired: "Igihe cyawe cyarangiye (amasaha 12). Ongera winjire.",
    signIn: "Injira", signUp: "Fungura konti", username: "Izina ry'irihimbano (si izina ryawe nyakuri)",
    usernameHint: "Inyuguti cyangwa imibare 3 kugeza kuri 32, _ - cyangwa . — urugero kagabo_s6",
    password: "Ijambo ry'ibanga", passwordHint: "Nibura inyuguti 8 zirimo inyuguti, umubare n'ikimenyetso.",
    email: "Imeyili (si ngombwa)", preferredLang: "Ururimi", authLead: "Ibisubizo byawe biva mu bitabo bya REB no mu bizamini bya NESA.",
    authNoNetwork: "Ukeneye interineti kugira ngo winjire bwa mbere.",
    noAccountYet: "Uri mushya?", haveAccount: "Usanzwe ufite konti?",
    signOut: "Sohoka", continueOffline: "Komeza nta interineti",
    chaptersTitle: "Imitwe", chaptersLead: "Soma igitabo cyawe ukurikije umutwe n'igice. Gushakisha bikwereka urupapuro vuba.",
    searchChapters: "Shakisha mu mitwe yose", searchThis: "Shakisha muri uyu mutwe", noResults: "Nta gice gihuye n'aya magambo.",
    sections: (n) => "ibice " + n, savedOffline: "Kuri iyi telefoni", back: "Imitwe yose",
    summary: "Incamake", quickCheck: "Isuzuma rito", showAnswer: "Erekana igisubizo", teacherNotes: "Biturutse kwa mwarimu",
    exercise: "Umwitozo", note: "Icyitonderwa", notTranslated: "Ntibirasemurwa: biri mu Cyongereza.",
    pages: (a, b) => (a === b ? "p. " + a : "pp. " + a + "–" + b),
    textSmaller: "Inyandiko nto", textBigger: "Inyandiko nini", contrast: "Itandukaniro rinini",
    askAbout: "Baza umufasha kuri ibi",
    chaptersUnavailable: "Imitwe ntiboneka. Bika imitwe nugira interineti.",
    muraho: (name) => (name ? "Muraho, " + name + "!" : "Muraho!"),
    continueLabel: "Komeza", pickUp: "Komeza aho wari ugeze.",
    yourUnits: (n) => "Imitwe yawe " + n,
    savedCount: (n) => n + " kuri iyi telefoni",
    unitShort: (n) => "Umutwe " + n,
    onlineOnly: "Kuri interineti",
    sectionsRead: (done, total) => "Ibice " + done + " kuri " + total + " byasomwe",
    openGuidedPath: "Inzira iyobowe", openTutorUnit: "Baza umufasha",
    underReviewRw: "Ikinyarwanda kirimo kunonosorwa: biracyari mu Cyongereza.",
    photoCredits: "Ibyerekeye porogaramu n'amafoto", photoCreditsLead: "Amafoto y'imitwe akomoka kuri Wikimedia Commons, afite uruhushya rwo kuyakoresha.",
    streakCount: (n) => (n === 1 ? "Umunsi 1" : "Iminsi " + n),
    sequenceTitle: "Inzira iyobowe", stepLabel: (n, total) => "Intambwe " + n + " kuri " + total,
    showGuidance: "Erekana inama", workOnIt: "Bikorane n'umufasha", markDone: "Byarangiye", done: "Byakozwe",
    sequenceSources: "Aho biva", sequenceUnavailable: "Iyi nzira ntiraboneka nta interineti. Yifungure rimwe ufite interineti.",
    stages: { diagnostic: "Isuzuma", hint: "Inama", misconception_check: "Ikosa rikunze kubaho", exam_practice: "Imyitozo y'ikizamini" },
    meTitle: "Njye", account: "Konti", role: "Uruhare", sessionEnds: "Igihe kirangira", notSignedIn: "Ntabwo winjiye.",
    offlinePack: "Imitwe yo gukoresha nta interineti", packLead: (n) => "Bika imitwe " + n + " kuri iyi telefoni wige nta interineti (Urwego rwa 1, rukora kuri telefoni zose).",
    downloadPack: "Bika imitwe", updatePack: "Vugurura imitwe", removePack: "Kura kuri iyi telefoni",
    packSaved: (n, kb, d) => "Imitwe " + n + " yabitswe (" + kb + " kB), " + d, packNone: "Nta mutwe urabikwa.",
    packDownloading: "Imitwe irimo kubikwa…", packDone: "Imitwe yabitswe.", packFailed: "Kubika byanze. Genzura interineti.",
    offlineAi: "AI ikora nta interineti kuri iyi telefoni (si ngombwa)",
    offlineAiLead: "Urwego rwa 2: porogaramu nto ya Qwen2.5 yandika ibisubizo ivuye mu mitwe wabitse nta interineti. Ni nini cyane: koresha Wi-Fi. Niba telefoni yawe idashoboye, umufasha akomeza gukora ku Rwego rwa 1.",
    memory: "Ububiko (RAM)", webgpu: "Kwihutisha amashusho (WebGPU)", yes: "Yego", no: "Oya", unknown: "Ntibizwi",
    recommended: "Byiza kuri iyi telefoni", noRecommendation: "Telefoni yawe ishobora kuba nto kuri iyi porogaramu: Urwego rwa 1 ni rwo rwizewe.",
    downloadModel: (label, mb) => "Kurura " + label + " (" + mb + " MB)", loadModel: (label) => "Fungura " + label,
    modelReady: (label, dev) => label + " yiteguye (" + dev + ").", modelLoading: "Porogaramu irimo gutegurwa…",
    modelFailed: {
      library_unavailable: "Ntibyashobotse kuzana porogaramu ya AI. Ongera ugerageze ukoresheje Wi-Fi.",
      webgpu_required: "Iyi porogaramu ikenera WebGPU, iyi mushakisha itayifite.",
      out_of_memory: "Ububiko bwa telefoni ntibuhagije. Urwego rwa 1 ruracyakora.",
      model_load_failed: "Porogaramu ntiyashoboye gutangira kuri iyi telefoni. Urwego rwa 1 ruracyakora.",
      unknown_model: "Porogaramu itazwi.",
    },
    needPackFirst: "Banza ubike imitwe.",
    display: "Uburyo bwo gusoma", myQuestions: "Ibibazo nabajije mwarimu", noQuestions: "Nta kibazo urabaza.",
    waitingReply: "Gitegereje igisubizo", teacherReplied: "Igisubizo cya mwarimu",
    teacherTitle: "Umwanya wa mwarimu", inbox: "Ibibazo by'abanyeshuri", pending: "Bitegereje", replied: "Byasubijwe", all: "Byose",
    reply: "Subiza", sendReply: "Ohereza igisubizo", aiAnswer: "Igisubizo cya AI", unit: "Umutwe",
    addNote: "Ongeraho icyitonderwa cyangwa umwitozo", kind: "Ubwoko", noteTitle: "Umutwe w'inyandiko", contentEn: "Inyandiko (Icyongereza)", contentRw: "Inyandiko (Ikinyarwanda, si ngombwa)",
    save: "Bika", saved: "Byabitswe.", analytics: "Imibare y'ishuri (nta mazina)", export: "Kohereza hanze", exportCsv: "CSV", exportJson: "JSON",
    statQuestions: "Ibibazo", statAnswered: "Byasubijwe", statNotFound: "Ntibiri mu bitabo", statLatency: "Igihe ugereranyije (ms)",
    statBlocked: "Byahagaritswe n'amategeko y'umutekano", statPii: "Amakuru bwite yahishwe", statPending: "Bitegereje",
    byUnit: "Ku mutwe", byMode: "Ku buryo", byLang: "Ku rurimi",
    admin: "Ubuyobozi", users: "Abakoresha", active: "Arakora", createUser: "Fungura konti nshya", create: "Fungura",
    audit: "Ibyakozwe (nta mazina)", rebuild: "Ongera wubake ububiko", rebuildConfirm: "Wongere wubake ububiko ubu? Bishobora gutwara iminota myinshi.",
    rebuilt: (n, c) => "Ububiko bwongeye kubakwa: ibice " + n + ", imitwe " + c + ".",
    staffOnly: "Abarimu n'abayobozi ni bo bonyine bafungura uyu mwanya.", needOnline: "Ibi bikenera interineti.",
    loadFailed: "Ntibyashobotse. Ongera ugerageze.",
  },
};

const MODE_IDS = ["explication", "indice", "correction", "entrainement"];
const ICONS = {
  explication: '<path d="M3 18V5.5C3 4.7 3.7 4 4.5 4H12v15H4.5c-.8 0-1.5.5-1.5 1.2M21 18V5.5c0-.8-.7-1.5-1.5-1.5H12v15h7.5c.8 0 1.5.5 1.5 1.2"/>',
  indice: '<path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-3.6 10.8c.7.6 1.1 1.3 1.1 2.2h5c0-.9.4-1.6 1.1-2.2A6 6 0 0 0 12 3z"/>',
  correction: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
  entrainement: '<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="4.5"/><circle cx="12" cy="12" r="1" fill="currentColor"/>',
  chevron: '<path d="M6 9l6 6 6-6"/>',
  back: '<path d="M15 5l-7 7 7 7"/>',
  simpler: '<path d="M4 7h16M4 12h10M4 17h6"/>',
  language: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.5 2.5 3.8 5.5 3.8 9s-1.3 6.5-3.8 9c-2.5-2.5-3.8-5.5-3.8-9S9.5 5.5 12 3z"/>',
  teacher: '<path d="M4 20v-1a5 5 0 0 1 5-5h2a5 5 0 0 1 5 5v1"/><circle cx="10" cy="7.5" r="3.5"/><path d="M17 4h4v5h-2.5L17 10.5z"/>',
  chat: '<path d="M4 5.5C4 4.7 4.7 4 5.5 4h13c.8 0 1.5.7 1.5 1.5v9c0 .8-.7 1.5-1.5 1.5H10l-4.5 4v-4h0c-.8 0-1.5-.7-1.5-1.5z"/>',
  path: '<circle cx="6" cy="18" r="2.2"/><circle cx="18" cy="6" r="2.2"/><path d="M8 18h5a3.5 3.5 0 0 0 0-7h-2a3.5 3.5 0 0 1 0-7h5"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21v-1a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v1"/>',
  download: '<path d="M12 4v11M7 10l5 5 5-5M5 20h14"/>',
  search: '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/>',
  minus: '<path d="M5 12h14"/>', plus: '<path d="M12 5v14M5 12h14"/>',
  contrast: '<circle cx="12" cy="12" r="8.5"/><path d="M12 3.5v17a8.5 8.5 0 0 0 0-17z" fill="currentColor"/>',
};
function icon(name, size = 22, width = 2.4) {
  const s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("width", size); s.setAttribute("height", size);
  s.setAttribute("fill", "none"); s.setAttribute("stroke", "currentColor"); s.setAttribute("stroke-width", width);
  s.setAttribute("stroke-linecap", "round"); s.setAttribute("stroke-linejoin", "round"); s.setAttribute("aria-hidden", "true");
  s.innerHTML = ICONS[name] || "";
  return s;
}

const $ = (id) => document.getElementById(id);
const thread = $("thread"), input = $("input"), form = $("form"), sendBtn = $("send");
const notice = $("notice"), modeHelp = $("modeHelp"), modesBox = $("modes"), chapterSelect = $("chapter");

let config = { app_name: "Atelia", matiere: "", niveau: "", themes: [], auth_required: false, allow_self_register: true, offline_chapter_count: 8 };
let subjectKey = "physics";
let lang = "en";
let mode = "explication";
let afterPractice = false;
let unite = null;
let messages = [];   // {role, content, mode, sources?, found?, after?, orig?, simple?, offline?}
let busy = false;
let storageKey = "atelia-chat";
let progress = { xp: 0, streak: 0, lastDay: "", today: 0 };
let session = null;  // {token, user, exp}
let currentView = "tutor";
let online = navigator.onLine !== false;
let offlineGrace = false;
let pack = null;     // pack hors-ligne en mémoire
let packMeta = null; // {savedAt, bytes, chapters}
let engine = null;   // OfflineBM25 sur le pack
const t = () => TEXT[lang];

// ---------- stockage léger (navigateur) ----------
function readJSON(key, fallback) { try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch { return fallback; } }
function writeJSON(key, value) { try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* stockage coupé */ } }
function removeKey(key) { try { localStorage.removeItem(key); } catch { /* stockage coupé */ } }
const saveChat = () => writeJSON(storageKey, messages.slice(-30));

// IndexedDB : le pack de chapitres (≈ 1 Mo) et la séquence guidée, pour le hors-ligne.
const idb = {
  _db: null,
  open() {
    if (this._db) return Promise.resolve(this._db);
    return new Promise((resolve, reject) => {
      if (!("indexedDB" in window)) { reject(new Error("no indexedDB")); return; }
      const req = indexedDB.open("atelia", 1);
      req.onupgradeneeded = () => req.result.createObjectStore("kv");
      req.onsuccess = () => { this._db = req.result; resolve(this._db); };
      req.onerror = () => reject(req.error);
    });
  },
  async run(modeRW, fn) {
    const db = await this.open();
    return new Promise((resolve, reject) => {
      const tx = db.transaction("kv", modeRW);
      const req = fn(tx.objectStore("kv"));
      tx.oncomplete = () => resolve(req && req.result);
      tx.onerror = () => reject(tx.error);
      tx.onabort = () => reject(tx.error);
    });
  },
  get(key) { return this.run("readonly", (s) => s.get(key)).catch(() => undefined); },
  set(key, value) { return this.run("readwrite", (s) => s.put(value, key)); },
  del(key) { return this.run("readwrite", (s) => s.delete(key)).catch(() => undefined); },
};

function dayKey(d = new Date()) { return d.getFullYear() + "-" + (d.getMonth() + 1) + "-" + d.getDate(); }
function loadProgress() {
  progress = Object.assign({ xp: 0, streak: 0, lastDay: "", today: 0 }, readJSON("atelia-progress", {}));
  const yesterday = dayKey(new Date(Date.now() - 864e5));
  if (progress.lastDay !== dayKey()) {
    progress.today = 0;
    if (progress.lastDay !== yesterday) progress.streak = 0;
  }
  showProgress(false);
}
function addPoints(points) {
  const today = dayKey(), yesterday = dayKey(new Date(Date.now() - 864e5));
  if (progress.lastDay !== today) {
    progress.streak = progress.lastDay === yesterday ? progress.streak + 1 : 1;
    progress.today = 0;
    progress.lastDay = today;
  }
  progress.today += 1;
  progress.xp += points;
  writeJSON("atelia-progress", progress);
  showProgress(true);
}
function showProgress(animate) {
  $("streakN").textContent = progress.streak;
  $("streak").classList.toggle("off", !(progress.streak > 0 && progress.lastDay === dayKey()));
  $("xpN").textContent = progress.xp;
  const done = Math.min(progress.today, DAILY_GOAL);
  $("goalFill").style.width = (done / DAILY_GOAL * 100) + "%";
  $("goalBar").setAttribute("aria-valuenow", String(done));
  $("goalLabel").textContent = progress.today >= DAILY_GOAL ? t().goalDone : t().goal(done);
  if (animate) for (const id of ["xp", "streak"]) { const n = $(id); n.classList.remove("bump"); void n.offsetWidth; n.classList.add("bump"); }
}

// ---------- utilitaires ----------
function el(tag, attrs = {}, children = []) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "class") node.className = v;
    else if (k === "text") node.textContent = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v === true ? "" : v);
  }
  for (const c of [].concat(children)) if (c !== null && c !== undefined && c !== false) node.append(c);
  return node;
}

function subjectKeyFor(matiere) {
  const m = (matiere || "").toLowerCase();
  if (m.includes("subsid")) return "submaths";
  if (m.includes("math")) return "maths";
  if (m.includes("phys")) return "physics";
  return "";
}
const subjectName = () => t().subjects[subjectKey] || config.matiere || "";
function levelName() {
  const m = String(config.niveau || "").match(/^S\s*(\d)$/i);
  return m ? t().level(m[1]) : (config.niveau || "");
}

function sourceName(path) {
  const file = String(path).split("/").pop().replace(/\.(pdf|docx|md|txt)$/i, "");
  let m = file.match(/^NESA_S(\d)_(\d{4})_(.+?)(_OCR)?$/i);
  if (m) {
    const paper = m[3]
      .replace(/^Subsidiary_Maths/i, "Subsidiary Mathematics").replace(/^Maths/i, "Mathematics")
      .replace(/_Alt_Practical$/i, " (alternative to practical)").replace(/_Practical$/i, " (practical)")
      .replace(/_/g, " ");
    return t().nationalExam + " " + m[2] + ", " + paper;
  }
  m = file.match(/^REB_[A-Za-z]+_S(\d)_(.+)$/);
  if (m) {
    const names = { Student_Book: "Student's Book", Learner_Book: "Learner's Book",
      Teacher_Guide: "Teacher's Guide", Experiments_Guide: "Experiments guide" };
    return (names[m[2]] || m[2].replace(/_/g, " ")) + " S" + m[1];
  }
  return file.replace(/[_-]+/g, " ");
}

const STRAY = new RegExp("[" + String.fromCharCode(0) + "-" + String.fromCharCode(8) + String.fromCharCode(11) + "-" + String.fromCharCode(31)
  + String.fromCharCode(127) + "-" + String.fromCharCode(159) + String.fromCharCode(0xE000) + "-" + String.fromCharCode(0xF8FF) + String.fromCharCode(0xFFFD) + "]", "g");
const cleanExtract = (text) => String(text).replace(STRAY, " ").replace(/\s+/g, " ").trim();

// replaceChildren / append sans les éléments absents (sinon le navigateur écrit « null » dans la page)
const present = (c) => c !== null && c !== undefined && c !== false;
function fill(node, ...children) { node.replaceChildren(...children.filter(present)); }
function add(node, ...children) { node.append(...children.filter(present)); }

function toast(text) {
  const node = el("div", { class: "toast", role: "status", text });
  document.body.append(node);
  setTimeout(() => node.remove(), 3500);
}

function formatDate(value) {
  const d = typeof value === "number" ? new Date(value) : new Date(String(value));
  if (Number.isNaN(d.getTime())) return String(value || "");
  return d.toLocaleString(lang === "rw" ? "rw-RW" : "en-GB", { dateStyle: "medium", timeStyle: "short" });
}

// ---------- réseau, session et appels à l'API ----------
function setOnline(value) {
  online = !!value;
  const net = $("net");
  net.textContent = online ? t().online : t().offline;
  net.classList.toggle("off", !online);
}
window.addEventListener("online", () => { setOnline(true); if (offlineGrace && config.auth_required && !sessionValid()) showAuth(); });
window.addEventListener("offline", () => setOnline(false));

function sessionValid() { return !!(session && session.token && session.exp > Date.now()); }
function loadSession() {
  const s = readJSON("atelia-session", null);
  session = s && s.token && s.exp > Date.now() ? s : null;
  if (!session) removeKey("atelia-session");
}
function saveSession(data) {
  const ms = (Number(data.expires_in) || 12 * 3600) * 1000;
  session = { token: data.access_token, user: data.user, exp: Date.now() + ms };
  writeJSON("atelia-session", session);
  updateTabs();
}
function clearSession() { session = null; removeKey("atelia-session"); updateTabs(); }
const isStaff = () => !!(session && session.user && ["teacher", "admin"].includes(session.user.role));

async function fetchWithTimeout(url, options, ms) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), ms);
  try { return await fetch(url, { ...options, signal: ctrl.signal }); }
  finally { clearTimeout(timer); }
}

// Appel JSON à l'API. Renvoie {ok, status, data}. Lève une erreur si le réseau ne répond pas.
async function api(path, { method = "GET", body, timeout = 60000, raw = false } = {}) {
  const headers = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (sessionValid()) headers.Authorization = "Bearer " + session.token;
  let res;
  try {
    res = await fetchWithTimeout(API + path, { method, headers, body: body !== undefined ? JSON.stringify(body) : undefined }, timeout);
  } catch (err) {
    setOnline(false);
    throw err;
  }
  setOnline(true);
  if (res.status === 401 && session) { sessionExpired(); }
  if (raw) return { ok: res.ok, status: res.status, res };
  const data = await res.json().catch(() => ({}));
  return { ok: res.ok, status: res.status, data };
}

function sessionExpired() {
  clearSession();
  toast(t().sessionExpired);
  if (config.auth_required) showAuth();
}

function detailText(data) {
  if (!data) return "";
  if (typeof data.detail === "string") return data.detail;
  if (Array.isArray(data.detail)) return data.detail.map((d) => d.msg || "").filter(Boolean).join(" ");
  return "";
}

// ---------- réponse du tuteur : Markdown + LaTeX + citations [n] ----------
const MATH_RE = /\$\$([\s\S]+?)\$\$|\\\[([\s\S]+?)\\\]|\\\(([\s\S]+?)\\\)|\$([^\s$](?:[^$\n]*?[^\s$])?)\$/g;

function renderRich(text, { cls = "answer" } = {}) {
  const box = el("div", { class: cls });
  const maths = [];
  const protectedText = String(text || "").replace(MATH_RE, (whole, a, b, c, d) => {
    maths.push({ tex: a ?? b ?? c ?? d, display: a !== undefined || b !== undefined });
    return "@@M" + (maths.length - 1) + "@@";
  });
  let html;
  if (window.marked && window.DOMPurify) {
    html = DOMPurify.sanitize(marked.parse(protectedText, { breaks: true, gfm: true }));
  } else {
    const esc = protectedText.replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]));
    html = esc.split(/\n{2,}/).map((p) => "<p>" + p.replace(/\n/g, "<br>") + "</p>").join("");
  }
  html = html.replace(/@@M(\d+)@@/g, (_, i) => {
    const item = maths[Number(i)];
    if (!item) return "";
    if (window.katex) {
      try { return katex.renderToString(item.tex, { displayMode: item.display, throwOnError: false, output: "htmlAndMathml" }); }
      catch { /* on retombe sur le code brut */ }
    }
    return "<code>" + item.tex.replace(/[&<>]/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[ch])) + "</code>";
  });
  box.innerHTML = html;
  box.querySelectorAll("table").forEach((tb) => { const w = el("div", { class: "table-wrap" }); tb.replaceWith(w); w.append(tb); });
  return box;
}

function renderAnswer(text, sources) {
  const box = renderRich(text);
  if (sources && sources.length) {
    const walker = document.createTreeWalker(box, NodeFilter.SHOW_TEXT, {
      acceptNode: (n) => n.parentElement.closest(".katex, code, pre") ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT,
    });
    const nodes = [];
    while (walker.nextNode()) if (/\[\d{1,2}(?:\s*,\s*\d{1,2})*\]/.test(walker.currentNode.nodeValue)) nodes.push(walker.currentNode);
    for (const node of nodes) {
      const frag = document.createDocumentFragment();
      let last = 0;
      const value = node.nodeValue;
      value.replace(/\[(\d{1,2}(?:\s*,\s*\d{1,2})*)\]/g, (match, list, offset) => {
        frag.append(value.slice(last, offset));
        for (const n of list.split(",").map((s) => Number(s.trim()))) {
          const src = sources.find((s) => s.numero === n);
          if (!src) { frag.append("[" + n + "]"); continue; }
          frag.append(el("button", { class: "cite", type: "button", "data-n": String(n),
            "aria-label": sourceName(src.source) + (src.page ? ", " + t().page + " " + src.page : ""), text: String(n) }));
        }
        last = offset + match.length;
        return match;
      });
      frag.append(value.slice(last));
      node.replaceWith(frag);
    }
  }
  return box;
}

function renderSources(sources) {
  const wrap = el("div", { class: "sources" }, el("p", { class: "sources-title", text: t().sourcesTitle }));
  const groups = [];   // plusieurs passages de la même page : on montre la page une seule fois
  for (const s of sources) {
    const key = s.source + "#" + (s.page || "");
    let g = groups.find((x) => x.key === key);
    if (!g) { g = { key, source: s.source, page: s.page, theme: s.theme, nums: [], extracts: [] }; groups.push(g); }
    g.nums.push(s.numero);
    g.extracts.push(cleanExtract(s.extrait));
  }
  for (const g of groups) {
    wrap.append(el("details", { class: "src", "data-n": " " + g.nums.join(" ") + " " }, [
      el("summary", {}, [
        el("span", { class: "n", text: g.nums.join(", ") }),
        el("span", { class: "src-name" }, [
          document.createTextNode(sourceName(g.source)),
          g.page ? el("span", { class: "page", text: ", " + t().page + " " + g.page }) : null,
          g.theme ? el("span", { class: "theme-line", text: g.theme }) : null,
        ]),
        el("span", { class: "chev" }, icon("chevron", 18, 2.6)),
      ]),
      ...g.extracts.map((x) => el("blockquote", { text: x + "…" })),
    ]));
  }
  return wrap;
}

// L'avatar du tuteur est le logo d'Atelia (même image que l'icône de l'application, déjà en cache).
function logoAvatar(cls = "avatar") {
  return el("div", { class: cls + " logo-avatar", "aria-hidden": "true" }, el("img", { src: "/web/icons/icon-192.png", alt: "" }));
}
function tutorAvatar() { return logoAvatar("avatar small"); }

function questionBefore(index) {
  for (let i = index - 1; i >= 0; i--) if (messages[i].role === "user") return messages[i];
  return null;
}

function shareText(msg, question) {
  const lines = [t().shareTitle + " (" + subjectName() + ", " + levelName() + "):", question, ""];
  if (msg.found) {
    lines.push(t().shareAnswered, String(msg.content).slice(0, 700));
    const pages = (msg.sources || []).map((s) => sourceName(s.source) + (s.page ? " p. " + s.page : ""));
    if (pages.length) lines.push("", t().shareSources + " " + [...new Set(pages)].join("; "));
  } else {
    lines.push(t().shareNotFound);
  }
  return lines.join("\n");
}

async function askTeacher(index) {
  const msg = messages[index];
  const q = questionBefore(index);
  const question = q ? (q.orig || q.content) : "";
  // En ligne et connecté : la question part dans la boîte de l'enseignant (données personnelles masquées par le serveur).
  if (sessionValid() && online && question.length >= 2) {
    try {
      const r = await api("/teacher/ask", { method: "POST", body: {
        question: question.slice(0, 2000), unite: unite || undefined,
        ai_answer: msg.found ? String(msg.content).slice(0, 6000) : undefined,
        sources: (msg.sources || []).map((s) => ({ numero: s.numero, source: s.source, page: s.page })),
      } });
      if (r.ok) { toast(t().sentToTeacher); return; }
    } catch { /* hors-ligne : on partage autrement */ }
  }
  const text = shareText(msg, question);
  if (navigator.share) { navigator.share({ title: t().shareTitle, text }).catch(() => { /* annulé */ }); return; }
  const doneCopy = () => toast(t().copied);
  if (navigator.clipboard) navigator.clipboard.writeText(text).then(doneCopy, () => window.prompt(t().askTeacher, text));
  else window.prompt(t().askTeacher, text);
}

function explainSimpler(index) {
  const q = questionBefore(index);
  if (!q || busy) return;
  send(q.orig || q.content, { mode: "explication", style: "simple", label: t().simpler });
}

function renderMessage(msg, index) {
  if (msg.role === "user") {
    return el("div", { class: "me" }, [
      el("div", { class: "mode-tag", text: t().modes[msg.mode]?.label || "" }),
      el("div", { class: "bubble", text: msg.content }),
    ]);
  }
  const title = msg.found === false ? t().notFound : (msg.simple ? t().simplerTitle : (t().titles[msg.mode] || "Tutor"));
  const canSwitch = msg.found && msg.source && !msg.translationFailed;
  const actions = el("div", { class: "actions" }, [
    msg.found && !msg.offline ? el("button", { class: "btn btn-white btn-small", type: "button", onclick: () => explainSimpler(index) },
      [icon("simpler", 16, 2.8), el("span", { text: t().simpler })]) : null,
    canSwitch ? el("button", { class: "btn btn-white btn-small", type: "button", "aria-pressed": String(!!msg.showSource),
      onclick: () => { msg.showSource = !msg.showSource; article.replaceWith(renderMessage(msg, index)); } },
      [icon("language", 16, 2.4), el("span", { text: msg.showSource ? t().showTranslated : t().showEnglish })]) : null,
    el("button", { class: "btn btn-white btn-small", type: "button", onclick: () => askTeacher(index) },
      [icon("teacher", 16, 2.4), el("span", { text: t().askTeacher })]),
  ]);
  const offlineLabel = msg.offline === 2 ? t().offlineL2(msg.model || "Qwen2.5") : msg.offline === 1 ? t().offlineL1 : null;
  const card = el("div", { class: "card" }, [
    el("div", { class: "who" }, [icon(msg.found === false ? "explication" : msg.mode || "explication", 16, 2.8), document.createTextNode(title),
      offlineLabel ? el("span", { class: "offline-tag", text: offlineLabel }) : null]),
    msg.translationFailed ? el("p", { class: "translation-note", text: t().translationFailed }) : null,
    renderAnswer(msg.showSource && msg.source ? msg.source : msg.content, msg.found ? msg.sources : []),
    msg.found && msg.sources && msg.sources.length ? renderSources(msg.sources) : null,
    msg.after ? el("div", { class: "your-turn" }, [icon("correction", 20, 3), document.createTextNode(t().yourTurn)]) : null,
    actions,
  ]);
  const article = el("article", { class: "tutor" + (msg.found === false ? " not-found" : "") }, [tutorAvatar(), card]);
  article.addEventListener("click", (e) => {
    const btn = e.target.closest(".cite");
    if (!btn) return;
    const target = article.querySelector('.src[data-n~="' + btn.dataset.n + '"]');
    if (!target) return;
    target.open = true;
    target.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "nearest" });
    target.classList.add("flash");
    setTimeout(() => target.classList.remove("flash"), 900);
  });
  return article;
}

function renderWelcome() {
  const name = config.app_name || "Atelia";
  const list = (t().examples[subjectKey] || []);
  const examples = el("div", { class: "examples" });
  for (const ex of list) {
    examples.append(el("button", { class: "card example", type: "button", onclick: () => { setMode(ex.mode); send(ex.text); } }, [
      el("span", { class: "tile" }, icon(ex.mode, 22, 2.4)),
      el("span", {}, [el("span", { class: "kind", text: t().modes[ex.mode].label }), document.createTextNode(ex.text)]),
    ]));
  }
  return el("section", { class: "welcome" }, [
    el("div", { class: "intro" }, [
      logoAvatar(),
      el("div", { class: "card bubble-say", text: t().greeting(name) }),
    ]),
    el("div", {}, [el("h1", { text: t().title(subjectName()) }), el("p", { class: "lead", text: t().lead })]),
    list.length ? el("p", { class: "section-label", text: t().tryThese }) : null,
    examples,
    el("p", { class: "small-print", text: t().smallPrint(name) }),
  ]);
}

function renderAll() {
  thread.replaceChildren();
  if (!messages.length) thread.append(renderWelcome());
  messages.forEach((m, i) => thread.append(renderMessage(m, i)));
}

function scrollToEnd() {
  requestAnimationFrame(() => window.scrollTo({ top: document.body.scrollHeight,
    behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }));
}

// ---------- modes et chapitre du tuteur ----------
function setMode(id, fromPractice = false) {
  mode = id;
  afterPractice = fromPractice;
  for (const b of modesBox.querySelectorAll(".mode")) b.setAttribute("aria-pressed", String(b.dataset.mode === id));
  modeHelp.textContent = fromPractice ? t().practiceHelp : t().modes[id].help;
  input.placeholder = fromPractice ? t().practicePlaceholder : t().modes[id].placeholder;
}

function buildModes() {
  modesBox.replaceChildren();
  modesBox.setAttribute("aria-label", t().modesGroup);
  for (const id of MODE_IDS) {
    modesBox.append(el("button", { class: "mode", type: "button", "data-mode": id, "aria-pressed": String(id === mode),
      onclick: () => { setMode(id); input.focus(); } }, [icon(id, 20, 2.6), el("span", { text: t().modes[id].label })]));
  }
}

function themeList() {
  if (config.themes && config.themes.length) return config.themes;
  return (pack?.chapters || []).map((ch) => ({ unite: ch.unite, theme: ch.theme }));
}

const UNIT_META = {
  1: { bg: "#EEE9FC", fg: "#4B34A8", img: "/web/units/unit-1.jpg" },
  2: { bg: "#E5F4EA", fg: "#1D6B3F", img: "/web/units/unit-2.jpg" },
  3: { bg: "#EEF4E0", fg: "#46680E", img: "/web/units/unit-3.jpg" },
  4: { bg: "#FBEEDF", fg: "#8A4A14", img: "/web/units/unit-4.jpg" },
  5: { bg: "#FCE8E3", fg: "#A43A23", img: "/web/units/unit-5.jpg" },
  6: { bg: "#E0F2F3", fg: "#0A6670", img: "/web/units/unit-6.jpg" },
  7: { bg: "#E8EAF8", fg: "#303F94", img: "/web/units/unit-7.jpg" },
  8: { bg: "#F8E6F0", fg: "#932F6B", img: "/web/units/unit-8.jpg" },
  9: { bg: "#F1E7F7", fg: "#6A2F8C", img: "/web/units/unit-9.jpg" },
  10: { bg: "#E6ECF5", fg: "#34558A", img: "/web/units/unit-10.jpg" },
  11: { bg: "#FBE5EC", fg: "#A1234D", img: "/web/units/unit-11.jpg" },
  12: { bg: "#E1F0F8", fg: "#0E6795", img: "/web/units/unit-12.jpg" },
  13: { bg: "#FCEBDF", fg: "#A03E0A", img: "/web/units/unit-13.jpg" },
  14: { bg: "#E7E8F4", fg: "#2B2F7A", img: "/web/units/unit-14.jpg" },
};
// Photos des unités : Wikimedia Commons, licences libres. CC BY et CC BY-SA demandent de citer auteur et licence.
const PHOTO_CREDITS = [
  { unit: 1, title: "Tradational Rwanda Drum\"Ingoma\"", author: "Happy Gentille", licence: "CC0", url: "https://commons.wikimedia.org/wiki/File:Tradational_Rwanda_Drum%22Ingoma%22.jpg" },
  { unit: 2, title: "Greenhouse effect diagram", author: "Spm; derivative work: Alexchris", licence: "Public domain", url: "https://commons.wikimedia.org/wiki/File:Greenhouse_effect_diagram.png" },
  { unit: 3, title: "DomesticSolarHeater SouthAfrica", author: "Martinvl", licence: "CC BY-SA 4.0", url: "https://commons.wikimedia.org/wiki/File:DomesticSolarHeater_SouthAfrica.jpg" },
  { unit: 4, title: "1989 Loma Prieta earthquake seismogram", author: "United States Geological Survey", licence: "Public domain", url: "https://commons.wikimedia.org/wiki/File:1989_Loma_Prieta_earthquake_seismogram.jpg" },
  { unit: 5, title: "Uranium (Element - 92) 3", author: "James St. John", licence: "CC BY 2.0", url: "https://commons.wikimedia.org/wiki/File:Uranium_(Element_-_92)_3.jpg" },
  { unit: 6, title: "Propagation of light through the core of an optical fiber. Macro visualization.", author: "AZToshkov", licence: "CC BY-SA 3.0", url: "https://commons.wikimedia.org/wiki/File:Propagation_of_light_through_the_core_of_an_optical_fiber._Macro_visualization..JPG" },
  { unit: 7, title: "Communications Mast in the African Bush", author: "Kernow Skies", licence: "CC BY-SA 3.0", url: "https://commons.wikimedia.org/wiki/File:Communications_Mast_in_the_African_Bush.jpg" },
  { unit: 8, title: "Views of the LHC tunnel sector 3-4, tirage 2", author: "Maximilien Brice (CERN)", licence: "CC BY-SA 3.0", url: "https://commons.wikimedia.org/wiki/File:Views_of_the_LHC_tunnel_sector_3-4,_tirage_2.jpg" },
  { unit: 9, title: "Proton Quark Structure", author: "Bakeed", licence: "CC0", url: "https://commons.wikimedia.org/wiki/File:Proton_Quark_Structure.png" },
  { unit: 10, title: "X-ray by Wilhelm Röntgen of Albert von Kölliker's hand - 18960123-02", author: "Wilhelm Röntgen (current version: Old Moonraker)", licence: "Public domain", url: "https://commons.wikimedia.org/wiki/File:X-ray_by_Wilhelm_R%C3%B6ntgen_of_Albert_von_K%C3%B6lliker%27s_hand_-_18960123-02.jpg" },
  { unit: 11, title: "Laser beam", author: "Netweb01", licence: "CC BY-SA 3.0", url: "https://commons.wikimedia.org/wiki/File:Laser_beam.jpg" },
  { unit: 12, title: "A medical ultrasound linear array probe, scan head, transducer", author: "Harrison Keely", licence: "CC BY 4.0", url: "https://commons.wikimedia.org/wiki/File:A_medical_ultrasound_linear_array_probe,_scan_head,_transducer.jpg" },
  { unit: 13, title: "Linear Accelerator - Elekta Compact model", author: "Narenfox", licence: "CC BY-SA 4.0", url: "https://commons.wikimedia.org/wiki/File:Linear_Accelerator_-_Elekta_Compact_model.jpg" },
  { unit: 14, title: "Hubble2005-01-barred-spiral-galaxy-NGC1300", author: "NASA, ESA and The Hubble Heritage Team (STScI/AURA)", licence: "Public domain", url: "https://commons.wikimedia.org/wiki/File:Hubble2005-01-barred-spiral-galaxy-NGC1300.jpg" },
];

const DEFAULT_UNIT_META = { bg: "#E3F1FF", fg: "#1566C9", img: "" };
const unitMeta = (u) => UNIT_META[Number(u)] || DEFAULT_UNIT_META;
const cleanUnitTheme = (theme) => String(theme || "").replace(/^Unit\s*\d+\s*:\s*/i, "");

function tintChapterPill() {
  const pill = $("chapterPill");
  if (!pill) return;
  if (unite && UNIT_META[unite]) {
    pill.style.setProperty("--unit-bg", UNIT_META[unite].bg);
    pill.style.setProperty("--unit-fg", UNIT_META[unite].fg);
  } else {
    pill.style.removeProperty("--unit-bg");
    pill.style.removeProperty("--unit-fg");
  }
}

function buildChapterSelect() {
  chapterSelect.replaceChildren();
  const themes = themeList();
  if (!config.matiere && !themes.length) {
    chapterSelect.append(el("option", { value: "", text: t().unavailable }));
    tintChapterPill();
    return;
  }
  chapterSelect.append(el("option", { value: "", text: t().allChapters(subjectName() + " " + levelName()) }));
  for (const th of themes) chapterSelect.append(el("option", { value: String(th.unite), text: th.theme }));
  chapterSelect.value = unite ? String(unite) : "";
  tintChapterPill();
}
chapterSelect.addEventListener("change", () => {
  unite = chapterSelect.value ? Number(chapterSelect.value) : null;
  writeJSON(storageKey + "-unite", unite);
  tintChapterPill();
});

// ---------- questions au tuteur (en ligne, ou hors-ligne avec le pack) ----------
function historyForApi() {
  // En mode sandwich le tuteur travaille en anglais : on lui renvoie ses propres réponses anglaises.
  return messages.filter((m) => m.content && !m.offline).slice(-6)
    .map((m) => ({ role: m.role, content: String(m.role === "assistant" && m.source ? m.source : m.content).slice(0, 1200) }));
}

function showThinking() {
  const label = el("span", { text: t().thinking });
  const node = el("div", { class: "tutor" }, [tutorAvatar(),
    el("div", { class: "thinking" }, [el("span", { class: "dots", "aria-hidden": "true" }, [el("i"), el("i"), el("i")]), label])]);
  node.label = label;
  thread.append(node);
  scrollToEnd();
  return node;
}

function showError(text, retry) {
  const box = el("article", { class: "tutor error" }, [tutorAvatar(), el("div", { class: "card" }, [
    el("div", { class: "who", text: t().noAnswer }),
    el("div", { class: "answer", text }),
    retry ? el("button", { class: "btn btn-white", type: "button", text: t().tryAgain, onclick: () => { box.remove(); retry(); } }) : null,
  ])]);
  thread.append(box);
  scrollToEnd();
}

function errorText(status, detail) {
  if (status === 429) {
    if (/tomorrow|demain|ejo/i.test(detail)) return { text: t().errDay, retry: false };
    if (/break|pause|akaruhuko/i.test(detail)) return { text: t().errSlow, retry: true };
    return { text: t().errBusy, retry: true };
  }
  return { text: t().errGeneric, retry: status !== 422 };
}

function setBusy(value) {
  busy = value;
  sendBtn.disabled = value;
  input.setAttribute("aria-busy", String(value));
}

async function send(text, opts = {}) {
  const question = String(text || "").trim();
  if (busy || question.length < 2) return;
  const askedMode = opts.mode || mode;
  const history = historyForApi();
  if (!messages.length) thread.replaceChildren();
  const userMsg = opts.label
    ? { role: "user", content: opts.label, orig: question, mode: askedMode, simple: true }
    : { role: "user", content: question, mode: askedMode };
  messages.push(userMsg);
  thread.append(renderMessage(userMsg, messages.length - 1));
  saveChat();
  if (!opts.label) { input.value = ""; autosize(); }
  await request(question, askedMode, history, opts.style || null);
}

function pushAnswer(msg) {
  messages.push(msg);
  thread.append(renderMessage(msg, messages.length - 1));
  saveChat();
  scrollToEnd();
}

// Hors-ligne : Niveau 2 (Qwen2.5 sur le téléphone) si le modèle est chargé, sinon Niveau 1 (passages du manuel).
async function answerOffline(question, askedMode) {
  if (!pack || !engine) { showError(t().offlineNoPack, null); return; }
  const base = answerFromPack(pack, question, { unite, lang, engine });
  if (!base.found) {
    pushAnswer({ role: "assistant", content: t().offlineNotFound, mode: askedMode, sources: [], found: false, offline: 1 });
    return;
  }
  let content = base.text, level = 1, model = null;
  if (isModelLoaded()) {
    const r = await generateOfflineAnswer(question, base.hits, askedMode, lang);
    if (r.usedSLM) { content = r.text; level = 2; model = QWEN_MODELS[r.model]?.label || r.model; }
  }
  pushAnswer({ role: "assistant", content, mode: askedMode, sources: base.sources, found: true, offline: level, model });
  addPoints(5);
}

async function request(question, askedMode, history, style) {
  setBusy(true);
  const thinking = showThinking();
  if (!online || offlineGrace) {
    thinking.remove();
    try { await answerOffline(question, askedMode); } finally { setBusy(false); }
    return;
  }
  const slowTimer = setTimeout(() => { thinking.label.textContent = t().waking; }, 8000);
  try {
    const body = { question, mode: askedMode, historique: history, langue: lang === "rw" ? "rw" : "en" };
    if (unite) body.unite = unite;
    if (style) body.style = style;
    const r = await api(ASK_ENDPOINT, { method: "POST", body, timeout: 120000 });
    thinking.remove();
    if (r.status === 401) return;
    if (!r.ok) {
      const err = errorText(r.status, detailText(r.data));
      showError(err.text, err.retry ? () => request(question, askedMode, history, style) : null);
      return;
    }
    const data = r.data;
    const msg = { role: "assistant", content: data.reponse, mode: askedMode, sources: data.sources || [],
      found: !!data.trouve, simple: !!style, source: data.reponse_source || null,
      translationFailed: data.traduction === "echec" };
    if (askedMode === "entrainement" && data.trouve) msg.after = true;
    pushAnswer(msg);
    if (data.trouve) addPoints(askedMode === "correction" || askedMode === "entrainement" ? 15 : 10);
    if (askedMode === "entrainement" && data.trouve) setMode("correction", true);
  } catch {
    thinking.remove();
    if (pack) await answerOffline(question, askedMode);
    else showError(t().errOffline, () => request(question, askedMode, history, style));
  } finally {
    clearTimeout(slowTimer);
    setBusy(false);
  }
}

function autosize() {
  input.style.height = "auto";
  input.style.height = Math.min(input.scrollHeight, window.innerHeight * 0.4) + "px";
}
input.addEventListener("input", autosize);
input.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); }
});
form.addEventListener("submit", (e) => { e.preventDefault(); send(input.value); });

$("newChat").addEventListener("click", () => {
  if (busy) return;
  messages = [];
  removeKey(storageKey);
  setMode("explication");
  renderAll();
  input.focus();
});

// ---------- navigation ----------
const TAB_ICONS = { tutor: "chat", chapters: "explication", sequence: "path", me: "user", teacher: "teacher" };
function updateTabs() {
  for (const name of Object.keys(TAB_ICONS)) {
    const b = $("tab-" + name);
    b.replaceChildren(icon(TAB_ICONS[name], 22, 2.4), el("span", { text: t().tabs[name] }));
    b.setAttribute("aria-current", currentView === name ? "page" : "false");
  }
  $("tab-teacher").hidden = !isStaff();
  $("tabbar").hidden = currentView === "auth";
}

function showView(name) {
  currentView = name;
  for (const v of ["auth", "tutor", "chapters", "sequence", "me", "teacher"]) $("view-" + v).hidden = v !== name;
  updateTabs();
  if (name === "chapters") renderChapters();
  if (name === "sequence") renderSequence();
  if (name === "me") renderMe();
  if (name === "teacher") renderTeacher();
  window.scrollTo({ top: 0 });
}
for (const b of document.querySelectorAll(".tab")) b.addEventListener("click", () => showView(b.dataset.view));

function showNotice(text) { notice.textContent = text || ""; notice.hidden = !text; }

function applyLanguage() {
  document.documentElement.lang = lang === "rw" ? "rw" : "en";
  for (const b of document.querySelectorAll("#langGroup button")) b.setAttribute("aria-pressed", String(b.dataset.lang === lang));
  $("aiBadge").title = t().aiBadgeTitle;
  $("chapterLabel").textContent = t().chapterLabel;
  $("newChat").setAttribute("aria-label", t().newChat); $("newChat").title = t().newChat;
  $("send").textContent = t().ask;
  $("inputLabel").textContent = t().yourMessage;
  $("goalBar").setAttribute("aria-label", t().dailyGoal);
  $("streakText").textContent = t().daysInRow;
  $("xpText").textContent = t().points;
  $("courseLine").textContent = [subjectName(), levelName()].filter(Boolean).join(" · ");
  if ($("tutorSmallPrint")) $("tutorSmallPrint").textContent = t().smallPrintShort(config.app_name || "Atelia");
  setOnline(online);
  buildModes();
  setMode(mode, afterPractice);
  buildChapterSelect();
  showProgress(false);
  renderAll();
  if (offlineGrace) showNotice(t().offlineGrace);
  showView(currentView);
}
for (const b of document.querySelectorAll("#langGroup button")) {
  b.addEventListener("click", () => { lang = b.dataset.lang; writeJSON("atelia-lang", lang); applyLanguage(); });
}

// ---------- connexion / inscription par pseudonyme ----------
let authMode = "login";
function showAuth() {
  offlineGrace = false;
  currentView = "auth";
  for (const v of ["auth", "tutor", "chapters", "sequence", "me", "teacher"]) $("view-" + v).hidden = v !== "auth";
  updateTabs();
  renderAuth();
}

function renderAuth() {
  const box = $("authBox");
  const err = el("p", { class: "form-error", role: "alert", hidden: true });
  const fail = (text) => { err.textContent = text; err.hidden = false; };
  const user = el("input", { type: "text", id: "authUser", autocomplete: "username", required: true, maxlength: "32", autocapitalize: "none", spellcheck: "false" });
  const pass = el("input", { type: "password", id: "authPass", autocomplete: authMode === "login" ? "current-password" : "new-password", required: true, maxlength: "128" });
  const email = el("input", { type: "email", id: "authEmail", autocomplete: "email" });
  const submit = el("button", { class: "btn btn-blue btn-block", type: "submit", text: authMode === "login" ? t().signIn : t().signUp });
  const formEl = el("form", { class: "card panel", novalidate: true }, [
    el("div", { class: "seg", role: "group" }, [
      el("button", { type: "button", "aria-pressed": String(authMode === "login"), text: t().signIn, onclick: () => { authMode = "login"; renderAuth(); } }),
      config.allow_self_register !== false ? el("button", { type: "button", "aria-pressed": String(authMode === "register"), text: t().signUp,
        onclick: () => { authMode = "register"; renderAuth(); } }) : null,
    ]),
    el("div", { class: "field" }, [el("label", { for: "authUser", text: t().username }),
      authMode === "register" ? el("p", { class: "hint", text: t().usernameHint }) : null, user]),
    el("div", { class: "field" }, [el("label", { for: "authPass", text: t().password }),
      authMode === "register" ? el("p", { class: "hint", text: t().passwordHint }) : null, pass]),
    authMode === "register" ? el("div", { class: "field" }, [el("label", { for: "authEmail", text: t().email }), email]) : null,
    err,
    submit,
  ]);
  formEl.addEventListener("submit", async (e) => {
    e.preventDefault();
    err.hidden = true;
    if (!online) { fail(t().authNoNetwork); return; }
    submit.disabled = true;
    try {
      const path = authMode === "login" ? "/auth/login" : "/auth/register";
      const body = { username: user.value.trim(), password: pass.value };
      if (authMode === "register") { body.preferred_lang = lang; if (email.value.trim()) body.email = email.value.trim(); }
      const r = await api(path, { method: "POST", body });
      if (!r.ok) { fail(detailText(r.data) || t().loadFailed); return; }
      saveSession(r.data);
      offlineGrace = false;
      showNotice("");
      showView("tutor");
    } catch {
      fail(t().authNoNetwork);
    } finally {
      submit.disabled = false;
    }
  });
  fill(box,
    el("div", { class: "intro" }, [
      logoAvatar(),
      el("div", { class: "card bubble-say", text: t().greeting(config.app_name || "Atelia") }),
    ]),
    el("p", { class: "lead muted", text: t().authLead }),
    formEl,
    !online && pack ? el("button", { class: "btn btn-white btn-block", type: "button", text: t().continueOffline,
      onclick: () => { offlineGrace = true; showNotice(t().offlineGrace); showView("tutor"); } }) : null,
    el("p", { class: "small-print", text: t().smallPrint(config.app_name || "Atelia") }),
  );
}

// ---------- lecteur de chapitres ----------
let chaptersList = null;     // [{unite, theme, sections, summary_en, ...}]
let chaptersEngine = null;   // recherche dans les sections des chapitres affichés
let openUnit = null;
let readerScale = Number(readJSON("atelia-reader-scale", 1)) || 1;
let highContrast = !!readJSON("atelia-contrast", false);
function applyReaderPrefs() {
  document.documentElement.style.setProperty("--reader-scale", String(readerScale));
  document.body.classList.toggle("high-contrast", highContrast);
}

const packUnits = () => new Set((pack?.chapters || []).map((c) => c.unite));

let chaptersFromServer = false; // liste complète (≈ 200 ko compressés) : une seule fois par session
async function loadChapters() {
  if (chaptersFromServer && chaptersList) return;
  if (online && !offlineGrace) {
    try {
      const r = await api("/chapters");
      if (r.ok && Array.isArray(r.data.chapters)) {
        chaptersList = r.data.chapters;
        chaptersEngine = new OfflineBM25({ chapters: chaptersList, offline_chunks: [] });
        chaptersFromServer = true;
        return;
      }
    } catch { /* hors-ligne : on prend le pack */ }
  }
  chaptersList = pack ? pack.chapters : null;
  chaptersEngine = engine;
}

function readerTools() {
  return el("div", { class: "reader-tools" }, [
    el("button", { class: "btn btn-white btn-small", type: "button", "aria-label": t().textSmaller, title: t().textSmaller,
      onclick: () => { readerScale = Math.max(0.85, Math.round((readerScale - 0.1) * 100) / 100); writeJSON("atelia-reader-scale", readerScale); applyReaderPrefs(); } },
      [icon("minus", 16, 3), el("span", { text: "A" })]),
    el("button", { class: "btn btn-white btn-small", type: "button", "aria-label": t().textBigger, title: t().textBigger,
      onclick: () => { readerScale = Math.min(1.6, Math.round((readerScale + 0.1) * 100) / 100); writeJSON("atelia-reader-scale", readerScale); applyReaderPrefs(); } },
      [icon("plus", 16, 3), el("span", { text: "A" })]),
    el("button", { class: "btn btn-white btn-small", type: "button", "aria-pressed": String(highContrast),
      onclick: (e) => { highContrast = !highContrast; writeJSON("atelia-contrast", highContrast); applyReaderPrefs(); e.currentTarget.setAttribute("aria-pressed", String(highContrast)); } },
      [icon("contrast", 16, 2), el("span", { text: t().contrast })]),
  ]);
}

function searchBox(label, onResults) {
  const inputEl = el("input", { type: "search", placeholder: label, "aria-label": label, enterkeyhint: "search" });
  const results = el("div", { class: "search-results", "aria-live": "polite" });
  let timer = null;
  inputEl.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(() => onResults(inputEl.value, results), 150);
  });
  return el("div", { class: "field" }, [el("div", { class: "row" }, [inputEl]), results]);
}

function renderSearchHits(query, results, unitFilter) {
  results.replaceChildren();
  if (!query.trim() || !chaptersEngine) return;
  let hits = chaptersEngine.searchChapters(query, lang, 12);
  if (unitFilter != null) hits = hits.filter((h) => h.unite === unitFilter);
  if (!hits.length) { results.append(el("p", { class: "muted", text: t().noResults })); return; }
  for (const h of hits.slice(0, 8)) {
    results.append(el("button", { class: "card search-hit", type: "button", onclick: () => openChapter(h.unite, h.section_id) }, [
      el("span", { class: "where", text: h.theme + " · " + h.title + (h.page ? " · p. " + h.page : "") }),
      el("span", { class: "snip", text: h.snippet }),
    ]));
  }
}

function unitImage(u, title, eager = false) {
  const m = unitMeta(u);
  const src = m.img || ("/web/units/unit-" + u + ".jpg");
  const img = el("img", { src, alt: title || t().unitShort(u), loading: eager ? "eager" : "lazy", decoding: "async" });
  img.addEventListener("error", () => {
    img.replaceWith(el("span", { class: "unit-no-lg", text: t().unitShort(u) }));
  }, { once: true });
  return img;
}

const readSectionsSet = (u) => new Set(readJSON("atelia-read-unit-" + u, []));
function markSectionRead(u, secId) {
  const arr = readJSON("atelia-read-unit-" + u, []);
  if (!arr.includes(secId)) {
    arr.push(secId);
    writeJSON("atelia-read-unit-" + u, arr);
  }
}

// Dernière unité ouverte, par élève : un téléphone partagé ne montre pas la progression d'un autre.
const lastUnitKey = () => "atelia-last-unit-" + (session?.user?.username || "guest");

function renderContinueHero(chapters, saved) {
  const lastU = readJSON(lastUnitKey(), null);
  // Seulement quand l'élève a déjà ouvert une unité : rien à « continuer » avant.
  const heroCh = lastU == null ? null : chapters.find((c) => c.unite === lastU);
  if (!heroCh) return null;
  const meta = unitMeta(heroCh.unite);
  const title = cleanUnitTheme(heroCh.theme);
  const card = el("button", { class: "card hero-continue", type: "button", onclick: () => openChapter(heroCh.unite) }, [
    el("div", { class: "hero-thumb" }, [unitImage(heroCh.unite, title, true)]),
    el("div", { class: "hero-body" }, [
      el("span", { class: "hero-kicker", text: t().unitShort(heroCh.unite) + " · " + (saved.has(heroCh.unite) ? t().savedOffline : t().onlineOnly) }),
      el("span", { class: "hero-title", text: title }),
      el("span", { class: "hero-sub", text: t().pickUp }),
    ]),
    el("span", { class: "hero-cta", text: t().continueLabel + " →" }),
  ]);
  card.style.setProperty("--unit-bg", meta.bg);
  card.style.setProperty("--unit-fg", meta.fg);
  return card;
}

async function renderChapters() {
  const box = $("chaptersBox");
  if (openUnit != null) { renderReader(); return; }
  fill(box, el("h1", { text: t().chaptersTitle }), el("p", { class: "lead", text: t().loading }));
  await loadChapters();
  if (openUnit != null) return;
  if (!chaptersList || !chaptersList.length) {
    fill(box, el("h1", { text: t().chaptersTitle }), el("p", { class: "lead", text: t().chaptersUnavailable }));
    return;
  }
  const saved = packUnits();
  const userLabel = session?.user?.username || "";
  const headRow = el("div", { class: "chapters-hero-head" }, [
    el("div", {}, [
      el("h1", { text: t().muraho(userLabel) }),
      el("p", { class: "lead", text: t().chaptersLead }),
    ]),
    el("span", { class: "streak-chip", title: t().dailyGoal }, [
      icon("correction", 15, 2.8),
      el("span", { text: progress.streak > 0 ? t().streakCount(progress.streak) : t().goal(Math.min(progress.today, DAILY_GOAL)) }),
    ]),
  ]);

  const savedOnPhone = chaptersList.filter((c) => saved.has(c.unite)).length;
  const metaRow = el("div", { class: "chapters-meta-row" }, [
    el("h2", { text: t().yourUnits(chaptersList.length) }),
    savedOnPhone ? el("span", { class: "badge", text: t().savedCount(savedOnPhone) }) : null,
  ]);

  const grid = el("div", { class: "unit-grid" });
  for (const ch of chaptersList) {
    const meta = unitMeta(ch.unite);
    const title = cleanUnitTheme(ch.theme);
    const isSaved = saved.has(ch.unite);
    const card = el("button", { class: "card unit-card", type: "button", onclick: () => openChapter(ch.unite) }, [
      el("div", { class: "unit-thumb" }, [
        unitImage(ch.unite, title, ch.unite <= 4),
        el("span", { class: "unit-pill", text: t().unitShort(ch.unite) }),
      ]),
      el("span", { class: "unit-title", text: title }),
      el("div", { class: "unit-foot" }, [
        el("span", { class: "unit-sec-count", text: t().sections((ch.sections || []).length) }),
        el("span", { class: isSaved ? "badge" : "badge online-only", text: isSaved ? t().savedOffline : t().onlineOnly }),
      ]),
    ]);
    card.style.setProperty("--unit-bg", meta.bg);
    card.style.setProperty("--unit-fg", meta.fg);
    grid.append(card);
  }

  fill(box,
    headRow,
    renderContinueHero(chaptersList, saved),
    searchBox(t().searchChapters, (q, res) => renderSearchHits(q, res, null)),
    metaRow,
    grid,
  );
}

async function openChapter(u, sectionId = null) {
  openUnit = u;
  writeJSON(lastUnitKey(), u);
  await renderReader(sectionId);
}

async function chapterData(u) {
  if (online && !offlineGrace) {
    try {
      const r = await api("/chapters/" + encodeURIComponent(u));
      if (r.ok) return r.data;
    } catch { /* hors-ligne */ }
  }
  return (pack?.chapters || []).find((c) => c.unite === u) || (chaptersList || []).find((c) => c.unite === u) || null;
}

function sectionText(sec) {
  if (lang === "rw" && sec.content_rw) return { text: sec.content_rw, translated: true };
  return { text: sec.content_en || "", translated: lang !== "rw" };
}

async function renderReader(sectionId = null) {
  const box = $("chaptersBox");
  const ch = await chapterData(openUnit);
  const backBtn = el("button", { class: "btn btn-white btn-small", type: "button", onclick: () => { openUnit = null; renderChapters(); } },
    [icon("back", 16, 3), el("span", { text: t().back })]);
  if (!ch) { fill(box, backBtn, el("p", { class: "lead", text: t().chaptersUnavailable })); return; }

  const meta = unitMeta(ch.unite);
  const title = cleanUnitTheme(ch.theme);
  const isSaved = packUnits().has(ch.unite);
  const secList = ch.sections || [];
  const readSet = readSectionsSet(ch.unite);

  const toolsRow = readerTools();
  toolsRow.hidden = true;
  const aaBtn = el("button", { class: "btn btn-white btn-small", type: "button", "aria-expanded": "false",
    "aria-label": t().display, title: t().display,
    onclick: () => {
      toolsRow.hidden = !toolsRow.hidden;
      aaBtn.setAttribute("aria-expanded", String(!toolsRow.hidden));
    } }, [el("span", { text: "Aa" })]);

  const topbar = el("div", { class: "reader-topbar" }, [
    backBtn,
    el("span", { class: "reader-unit-tag", text: t().unitShort(ch.unite) }),
    el("span", { class: "spacer" }),
    aaBtn,
    el("span", { class: isSaved ? "badge" : "badge online-only", text: isSaved ? t().savedOffline : t().onlineOnly }),
  ]);

  const progLabel = el("span", { text: t().sectionsRead(readSet.size, secList.length) });
  const progFill = el("i");
  const updateProgUI = () => {
    const cur = readSectionsSet(ch.unite).size;
    progLabel.textContent = t().sectionsRead(cur, secList.length);
    progFill.style.width = secList.length ? Math.round((cur / secList.length) * 100) + "%" : "0%";
  };
  updateProgUI();

  const banner = el("div", { class: "card unit-banner" }, [
    el("div", { class: "unit-banner-media" }, [unitImage(ch.unite, title, true)]),
    el("h1", { text: title }),
    secList.length ? el("div", {}, [
      el("div", { class: "unit-progress-row" }, [progLabel]),
      el("div", { class: "unit-meter" }, [progFill]),
    ]) : null,
  ]);
  topbar.style.setProperty("--unit-bg", meta.bg);
  topbar.style.setProperty("--unit-fg", meta.fg);
  banner.style.setProperty("--unit-bg", meta.bg);
  banner.style.setProperty("--unit-fg", meta.fg);

  const cards = (ch.flashcards || []).filter((fc) => fc.q_en && fc.a_en);
  const flash = cards.length ? el("div", { class: "stack", id: "unit-quickcheck" }, [el("h2", { text: t().quickCheck }), ...cards.map((fc) =>
    el("details", { class: "card flashcard" }, [
      el("summary", { text: lang === "rw" && fc.q_rw ? fc.q_rw : fc.q_en }),
      el("p", { text: (lang === "rw" && fc.a_rw ? fc.a_rw : fc.a_en) + (fc.page ? " (p. " + fc.page + ")" : "") }),
    ]))]) : null;

  const shortcuts = el("div", { class: "reader-shortcuts" }, [
    el("button", { class: "btn btn-blue btn-small", type: "button", onclick: () => {
      unite = ch.unite; writeJSON(storageKey + "-unite", unite);
      buildChapterSelect(); setMode("explication"); showView("tutor"); input.focus();
    } }, [icon("chat", 15, 2.5), el("span", { text: t().openTutorUnit })]),
    el("button", { class: "btn btn-white btn-small", type: "button", onclick: () => showView("sequence") },
      [icon("path", 15, 2.5), el("span", { text: t().openGuidedPath })]),
    el("button", { class: "btn btn-white btn-small", type: "button", onclick: () => {
      if (flash) {
        flash.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" });
        const firstFc = flash.querySelector("details");
        if (firstFc) firstFc.open = true;
      } else {
        unite = ch.unite; writeJSON(storageKey + "-unite", unite);
        buildChapterSelect(); setMode("entrainement"); showView("tutor"); input.focus();
      }
    } }, [icon("entrainement", 15, 2.5), el("span", { text: t().quickCheck })]),
  ]);

  const summary = lang === "rw" && ch.summary_rw ? ch.summary_rw : ch.summary_en;
  const sections = el("div", { class: "stack" });
  for (const sec of secList) {
    const d = el("details", { class: "section" + (readSet.has(sec.id) ? " is-read" : ""), id: "sec-" + sec.id }, [
      el("summary", {}, [
        el("span", { class: "sec-dot", "aria-hidden": "true" }),
        el("span", { text: sec.title }),
        el("span", { class: "pages", text: t().pages(sec.page_start, sec.page_end) }),
      ]),
    ]);
    d.addEventListener("toggle", () => {
      if (!d.open) return;
      markSectionRead(ch.unite, sec.id);
      d.classList.add("is-read");
      updateProgUI();
      if (d.dataset.rendered) return;
      const { text, translated } = sectionText(sec);
      if (lang === "rw" && !translated) d.append(el("p", { class: "translation-note", text: t().underReviewRw }));
      d.append(renderRich(text));
      d.append(el("div", { class: "actions" }, el("button", { class: "btn btn-white btn-small", type: "button",
        onclick: () => { unite = ch.unite; writeJSON(storageKey + "-unite", unite); buildChapterSelect(); setMode("explication"); input.value = sec.title.replace(/^[\d.]+\s*/, ""); showView("tutor"); autosize(); input.focus(); } },
        [icon("chat", 16, 2.4), el("span", { text: t().askAbout })])));
      d.dataset.rendered = "1";
    });
    sections.append(d);
  }
  const readerWrap = el("div", { class: "reader" }, sections);
  readerWrap.style.setProperty("--unit-fg", meta.fg);

  const notes = (ch.teacher_notes || []);
  const notesBox = notes.length ? el("div", { class: "stack" }, [el("h2", { text: t().teacherNotes }), ...notes.map((n) =>
    el("div", { class: "card note-card" }, [
      el("span", { class: "kind", text: n.kind === "exercise" ? t().exercise : t().note }),
      el("h3", { text: n.title }),
      renderRich(lang === "rw" && n.content_rw ? n.content_rw : n.content_en),
    ]))]) : null;

  fill(box,
    topbar,
    toolsRow,
    banner,
    shortcuts,
    summary ? el("div", { class: "card panel" }, [el("h2", { text: t().summary }), renderRich(summary)]) : null,
    searchBox(t().searchThis, (q, res) => renderSearchHits(q, res, ch.unite)),
    readerWrap,
    flash,
    notesBox,
  );
  if (sectionId) {
    const target = document.getElementById("sec-" + sectionId);
    if (target) { target.open = true; target.dispatchEvent(new Event("toggle")); target.scrollIntoView({ block: "start" }); }
  }
}

// ---------- séquence guidée (Unité 5 : demi-vie) ----------
async function loadSequence() {
  if (online && !offlineGrace) {
    try {
      const r = await api("/sequence/" + SEQUENCE_TOPIC);
      if (r.ok) { idb.set("sequence:" + SEQUENCE_TOPIC, r.data).catch(() => {}); return r.data; }
    } catch { /* hors-ligne */ }
  }
  return (await idb.get("sequence:" + SEQUENCE_TOPIC)) || null;
}

async function renderSequence() {
  const box = $("sequenceBox");
  fill(box, el("h1", { text: t().sequenceTitle }), el("p", { class: "lead", text: t().loading }));
  const seq = await loadSequence();
  if (!seq) { fill(box, el("h1", { text: t().sequenceTitle }), el("p", { class: "lead", text: t().sequenceUnavailable })); return; }
  const doneKey = "atelia-seq-" + seq.topic;
  const doneSet = new Set(readJSON(doneKey, []));
  const steps = [...(seq.steps || [])].sort((a, b) => (a.order || 0) - (b.order || 0));
  const pick = (obj, base) => (lang === "rw" && obj[base + "_rw"]) ? obj[base + "_rw"] : obj[base + "_en"];
  const dots = el("div", { class: "progress-dots", "aria-hidden": "true" }, steps.map((s) => el("i", { class: doneSet.has(s.id) ? "on" : "" })));
  const list = el("ol", { class: "steps", style: "list-style:none;padding:0;margin:0" });
  steps.forEach((s, i) => {
    const doneBtn = el("button", { class: "btn btn-white btn-small", type: "button", "aria-pressed": String(doneSet.has(s.id)),
      text: doneSet.has(s.id) ? t().done : t().markDone,
      onclick: () => {
        if (doneSet.has(s.id)) doneSet.delete(s.id); else { doneSet.add(s.id); addPoints(10); }
        writeJSON(doneKey, [...doneSet]);
        renderSequence();
      } });
    list.append(el("li", { class: "card step" + (doneSet.has(s.id) ? " done" : "") }, [
      el("span", { class: "stage", text: t().stepLabel(i + 1, steps.length) + " · " + (t().stages[s.stage] || s.stage) }),
      el("h3", { text: pick(s, "title") }),
      renderRich(pick(s, "prompt")),
      pick(s, "guidance") ? el("details", { class: "src" }, [
        el("summary", {}, [el("span", { text: t().showGuidance }), el("span", { class: "chev" }, icon("chevron", 18, 2.6))]),
        el("div", { style: "padding:0 12px 12px" }, renderRich(pick(s, "guidance"))),
      ]) : null,
      el("div", { class: "actions" }, [
        el("button", { class: "btn btn-blue btn-small", type: "button", onclick: () => {
          unite = seq.unite || null; buildChapterSelect();
          setMode(MODE_IDS.includes(s.tutor_mode) ? s.tutor_mode : "explication");
          input.value = pick(s, "prompt"); showView("tutor"); autosize(); input.focus();
        } }, [icon("chat", 16, 2.4), el("span", { text: t().workOnIt })]),
        doneBtn,
      ]),
    ]));
  });
  const refs = (seq.source_refs || []).map((r) => sourceName(r.source) + (r.pages?.length ? " (p. " + r.pages.join(", ") + ")" : ""));
  fill(box, 
    el("h1", { text: pick(seq, "title") }),
    el("p", { class: "lead", text: pick(seq, "objective") }),
    dots,
    list,
    refs.length ? el("div", { class: "card panel" }, [el("h2", { text: t().sequenceSources }), el("ul", {}, refs.map((r) => el("li", { text: r })))]) : null,
  );
}

// ---------- pack hors-ligne ----------
async function loadPackFromDevice() {
  const saved = await idb.get("pack");
  if (saved && saved.pack && Array.isArray(saved.pack.chapters)) {
    pack = saved.pack;
    packMeta = { savedAt: saved.savedAt, bytes: saved.bytes, chapters: saved.pack.chapters.length };
    engine = new OfflineBM25(pack);
  }
}

async function downloadPack(statusEl) {
  statusEl.textContent = t().packDownloading;
  try {
    const r = await api("/offline/pack", { timeout: 180000 });
    if (!r.ok || !Array.isArray(r.data.chapters)) { statusEl.textContent = t().packFailed; return; }
    const bytes = JSON.stringify(r.data).length;
    await idb.set("pack", { pack: r.data, savedAt: Date.now(), bytes });
    await loadSequence(); // la séquence guidée part aussi sur le téléphone
    await loadPackFromDevice();
    buildChapterSelect();
    toast(t().packDone);
  } catch {
    statusEl.textContent = t().packFailed;
    return;
  }
  renderMe();
}

// ---------- onglet « Moi » ----------
function renderPhotoCredits() {
  const list = el("ul", { class: "credits" }, PHOTO_CREDITS.map((c) => el("li", {}, [
    el("span", { text: t().unitShort(c.unit) + " · " }),
    el("a", { href: c.url, target: "_blank", rel: "noopener", text: c.title }),
    el("span", { class: "muted", text: " — " + c.author + " · " + c.licence }),
  ])));
  return el("details", { class: "card panel credits-panel" }, [
    el("summary", { text: t().photoCredits }),
    el("p", { class: "muted", text: t().photoCreditsLead }),
    list,
  ]);
}

async function renderMe() {
  const box = $("meBox");
  const accountPanel = el("div", { class: "card panel" }, [el("h2", { text: t().account })]);
  if (sessionValid()) {
    accountPanel.append(el("dl", { class: "kv" }, [
      el("dt", { text: t().username.split(" (")[0] }), el("dd", { text: session.user.username }),
      el("dt", { text: t().role }), el("dd", { text: session.user.role }),
      el("dt", { text: t().sessionEnds }), el("dd", { text: formatDate(session.exp) }),
    ]));
    accountPanel.append(el("button", { class: "btn btn-white", type: "button", text: t().signOut, onclick: async () => {
      try { if (online) await api("/auth/logout", { method: "POST" }); } catch { /* hors-ligne : on efface quand même */ }
      clearSession();
      if (config.auth_required) showAuth(); else renderMe();
    } }));
  } else {
    accountPanel.append(el("p", { class: "muted", text: t().notSignedIn }),
      el("button", { class: "btn btn-blue", type: "button", text: t().signIn, onclick: () => showAuth() }));
  }

  const packStatus = el("p", { class: "muted", role: "status", text: packMeta
    ? t().packSaved(packMeta.chapters, Math.round(packMeta.bytes / 1024), formatDate(packMeta.savedAt)) : t().packNone });
  const packPanel = el("div", { class: "card panel" }, [
    el("h2", {}, [icon("download", 20, 2.6), document.createTextNode(t().offlinePack)]),
    el("p", { class: "muted", text: t().packLead(Math.min(9, config.offline_chapter_count || 8)) }),
    packStatus,
    el("div", { class: "row-wrap" }, [
      el("button", { class: "btn btn-blue", type: "button", disabled: !online || (config.auth_required && !sessionValid()),
        text: packMeta ? t().updatePack : t().downloadPack, onclick: () => downloadPack(packStatus) }),
      packMeta ? el("button", { class: "btn btn-white", type: "button", text: t().removePack, onclick: async () => {
        await idb.del("pack"); pack = null; packMeta = null; engine = null; buildChapterSelect(); renderMe();
      } }) : null,
    ]),
  ]);

  const aiPanel = el("div", { class: "card panel" }, [el("h2", { text: t().offlineAi }), el("p", { class: "muted", text: t().offlineAiLead })]);
  const profile = await deviceProfile();
  const rec = recommendModel(profile);
  aiPanel.append(el("dl", { class: "kv" }, [
    el("dt", { text: t().memory }), el("dd", { text: typeof profile.ramGB === "number" ? "≈ " + profile.ramGB + " GB" : t().unknown }),
    el("dt", { text: t().webgpu }), el("dd", { text: profile.webgpu ? t().yes : t().no }),
  ]));
  aiPanel.append(el("p", { class: "muted", text: rec ? t().recommended + " : " + QWEN_MODELS[rec].label : t().noRecommendation }));
  const loaded = loadedModel();
  const modelStatus = el("p", { role: "status", class: "muted", text: loaded ? t().modelReady(QWEN_MODELS[loaded.id].label, loaded.device) : "" });
  const meter = el("div", { class: "meter", hidden: true }, el("i"));
  const fetched = readJSON("atelia-slm-downloaded", []);
  const buttons = el("div", { class: "row-wrap" });
  for (const [id, spec] of Object.entries(QWEN_MODELS)) {
    if (!spec.wasm && !profile.webgpu) continue; // le 1.5B a besoin de WebGPU
    const variant = profile.webgpu ? spec.webgpu : spec.wasm;
    const label = fetched.includes(id) ? t().loadModel(spec.label) : t().downloadModel(spec.label, variant.downloadMB);
    buttons.append(el("button", { class: id === rec ? "btn btn-blue" : "btn btn-white", type: "button",
      disabled: !!loaded || (!online && !fetched.includes(id)) || !packMeta,
      text: label, onclick: async (e) => {
        e.currentTarget.disabled = true;
        modelStatus.textContent = t().modelLoading; meter.hidden = false;
        const files = new Map();
        const res = await loadQwenModel(id, (p) => {
          if (p && p.file && typeof p.loaded === "number" && typeof p.total === "number" && p.total > 0) {
            files.set(p.file, [p.loaded, p.total]);
            let a = 0, b = 0; for (const [l, tt] of files.values()) { a += l; b += tt; }
            meter.firstChild.style.width = Math.round(a / b * 100) + "%";
          }
        });
        meter.hidden = true;
        if (res.ok) {
          if (!fetched.includes(id)) writeJSON("atelia-slm-downloaded", [...fetched, id]);
          toast(t().modelReady(spec.label, res.device));
          renderMe();
        } else {
          modelStatus.textContent = t().modelFailed[res.fallbackReason] || t().modelFailed.model_load_failed;
          e.currentTarget.disabled = false;
        }
      } }));
  }
  add(aiPanel, packMeta ? null : el("p", { class: "muted", text: t().needPackFirst }), buttons, meter, modelStatus);

  const display = el("div", { class: "card panel" }, [el("h2", { text: t().display }), readerTools()]);

  const questionsPanel = el("div", { class: "card panel" }, [el("h2", { text: t().myQuestions })]);
  if (sessionValid() && online) {
    try {
      const r = await api("/teacher/my-questions");
      const qs = r.ok ? r.data.questions || [] : [];
      if (!qs.length) questionsPanel.append(el("p", { class: "muted", text: t().noQuestions }));
      for (const q of qs) {
        questionsPanel.append(el("div", { class: "msg" }, [
          el("div", { class: "head" }, [document.createTextNode(formatDate(q.created_at)),
            q.unite ? el("span", { class: "badge", text: t().unit + " " + q.unite }) : null,
            el("span", { class: q.status === "replied" ? "badge" : "badge warn", text: q.status === "replied" ? t().replied : t().waitingReply })]),
          el("div", { class: "q", text: q.question_sanitized }),
          q.teacher_reply ? el("div", { class: "reply" }, [el("strong", { text: t().teacherReplied + " : " }), document.createTextNode(q.teacher_reply)]) : null,
        ]));
      }
    } catch { questionsPanel.append(el("p", { class: "muted", text: t().needOnline })); }
  } else {
    questionsPanel.append(el("p", { class: "muted", text: sessionValid() ? t().needOnline : t().notSignedIn }));
  }

  fill(box, el("h1", { text: t().meTitle }), accountPanel, packPanel, aiPanel, display, questionsPanel, renderPhotoCredits());
}

// ---------- espace enseignant / admin ----------
let inboxFilter = "pending";
function formField(id, label, node) { node.id = id; return el("div", { class: "field" }, [el("label", { for: id, text: label }), node]); }

async function renderTeacher() {
  const box = $("teacherBox");
  if (!isStaff()) { fill(box, el("h1", { text: t().teacherTitle }), el("p", { class: "lead", text: t().staffOnly })); return; }
  if (!online) { fill(box, el("h1", { text: t().teacherTitle }), el("p", { class: "lead", text: t().needOnline })); return; }
  fill(box, el("h1", { text: t().teacherTitle }), el("p", { class: "lead", text: t().loading }));

  // boîte « Ask my teacher »
  const inbox = el("div", { class: "card panel" }, [el("h2", { text: t().inbox }),
    el("div", { class: "seg", role: "group" }, ["pending", "replied", "all"].map((f) => el("button", { type: "button",
      "aria-pressed": String(inboxFilter === f), text: t()[f], onclick: () => { inboxFilter = f; renderTeacher(); } })))]);
  try {
    const r = await api("/teacher/questions" + (inboxFilter === "all" ? "" : "?status=" + inboxFilter));
    const qs = r.ok ? r.data.questions || [] : [];
    if (!qs.length) inbox.append(el("p", { class: "muted", text: t().noQuestions }));
    for (const q of qs) {
      const replyBox = el("textarea", { class: "input", rows: "3", maxlength: "4000", "aria-label": t().reply });
      const sendReply = el("button", { class: "btn btn-blue btn-small", type: "button", text: t().sendReply, onclick: async () => {
        if (!replyBox.value.trim()) return;
        sendReply.disabled = true;
        const rr = await api("/teacher/questions/" + q.id + "/reply", { method: "POST", body: { reply: replyBox.value.trim() } }).catch(() => null);
        if (rr && rr.ok) { toast(t().saved); renderTeacher(); } else { sendReply.disabled = false; toast(t().loadFailed); }
      } });
      inbox.append(el("div", { class: "card msg" }, [
        el("div", { class: "head" }, [el("strong", { text: q.student_username || "—" }), document.createTextNode(formatDate(q.created_at)),
          q.unite ? el("span", { class: "badge", text: t().unit + " " + q.unite }) : null]),
        el("div", { class: "q", text: q.question_sanitized }),
        q.ai_answer ? el("details", { class: "src" }, [el("summary", {}, [el("span", { text: t().aiAnswer }), el("span", { class: "chev" }, icon("chevron", 18, 2.6))]),
          el("div", { style: "padding:0 12px 12px" }, renderRich(q.ai_answer))]) : null,
        q.teacher_reply ? el("div", { class: "reply", text: q.teacher_reply }) : el("div", { class: "field" }, [replyBox, sendReply]),
      ]));
    }
  } catch { inbox.append(el("p", { class: "muted", text: t().loadFailed })); }

  // ajouter une remarque ou un exercice à un chapitre
  const unitSel = el("select", { class: "input" }, themeList().map((th) => el("option", { value: String(th.unite), text: th.theme })));
  const kindSel = el("select", { class: "input" }, [el("option", { value: "note", text: t().note }), el("option", { value: "exercise", text: t().exercise })]);
  const titleIn = el("input", { type: "text", maxlength: "200" });
  const enIn = el("textarea", { class: "input", maxlength: "8000" });
  const rwIn = el("textarea", { class: "input", maxlength: "8000" });
  const noteErr = el("p", { class: "form-error", hidden: true });
  const noteForm = el("form", { class: "card panel" }, [el("h2", { text: t().addNote }),
    formField("noteUnit", t().unit, unitSel), formField("noteKind", t().kind, kindSel), formField("noteTitle", t().noteTitle, titleIn),
    formField("noteEn", t().contentEn, enIn), formField("noteRw", t().contentRw, rwIn), noteErr,
    el("button", { class: "btn btn-blue", type: "submit", text: t().save })]);
  noteForm.addEventListener("submit", async (e) => {
    e.preventDefault(); noteErr.hidden = true;
    const body = { unite: Number(unitSel.value), kind: kindSel.value, title: titleIn.value.trim(), content_en: enIn.value.trim() };
    if (rwIn.value.trim()) body.content_rw = rwIn.value.trim();
    const r = await api("/teacher/notes", { method: "POST", body }).catch(() => null);
    if (r && r.ok) { toast(t().saved); titleIn.value = ""; enIn.value = ""; rwIn.value = ""; }
    else { noteErr.textContent = (r && detailText(r.data)) || t().loadFailed; noteErr.hidden = false; }
  });

  // statistiques anonymes + export
  const stats = el("div", { class: "card panel" }, [el("h2", { text: t().analytics })]);
  try {
    const r = await api("/teacher/analytics");
    if (r.ok) {
      const a = r.data;
      const boxes = [[t().statQuestions, a.total_questions], [t().statAnswered, a.answered_count],
        [t().statNotFound, Math.round((a.not_found_rate || 0) * 100) + " %"], [t().statLatency, a.avg_latency_ms ?? "—"],
        [t().statBlocked, a.guardrail_blocks], [t().statPii, a.pii_masked_events], [t().statPending, a.teacher_inbox?.pending ?? 0]];
      stats.append(el("div", { class: "stats" }, boxes.map(([label, v]) => el("div", { class: "stat-box" }, [el("b", { text: String(v ?? 0) }), el("span", { text: label })]))));
      const table = (title, rows) => rows.length ? el("div", { class: "table-scroll" }, el("table", { class: "data-table" }, [
        el("thead", {}, el("tr", {}, [el("th", { text: title }), el("th", { text: "n" })])),
        el("tbody", {}, rows.map(([k, v]) => el("tr", {}, [el("td", { text: String(k) }), el("td", { text: String(v) })]))),
      ])) : null;
      add(stats, table(t().byUnit, (a.by_unit || []).map((x) => [t().unit + " " + x.unite, x.count])));
      add(stats, table(t().byMode, Object.entries(a.by_mode || {}).map(([k, v]) => [t().modes[k]?.label || k, v])));
      add(stats, table(t().byLang, Object.entries(a.by_language || {})));
    }
  } catch { stats.append(el("p", { class: "muted", text: t().loadFailed })); }
  const exportBtn = (fmt) => el("button", { class: "btn btn-white btn-small", type: "button", text: t().export + " " + fmt.toUpperCase(), onclick: async () => {
    const r = await api("/teacher/export?format=" + fmt, { raw: true }).catch(() => null);
    if (!r || !r.ok) { toast(t().loadFailed); return; }
    const blob = await r.res.blob();
    const a = el("a", { href: URL.createObjectURL(blob), download: "atelia-teacher-export." + fmt });
    document.body.append(a); a.click(); a.remove();
  } });
  stats.append(el("div", { class: "row-wrap" }, [exportBtn("csv"), exportBtn("json")]));

  const parts = [el("h1", { text: t().teacherTitle }), inbox, noteForm, stats];
  if (session.user.role === "admin") parts.push(await renderAdmin());
  fill(box, ...parts);
}

async function renderAdmin() {
  const panel = el("div", { class: "card panel" }, [el("h2", { text: t().admin })]);
  try {
    const r = await api("/admin/users");
    const users = r.ok ? r.data.users || r.data || [] : [];
    const rows = (Array.isArray(users) ? users : []).map((u) => {
      const roleSel = el("select", { class: "input", "aria-label": t().role }, ["student", "teacher", "admin"].map((role) =>
        el("option", { value: role, text: role, selected: u.role === role })));
      const activeBox = el("input", { type: "checkbox", "aria-label": t().active, checked: u.is_active });
      const update = async (body) => { const rr = await api("/admin/users/" + u.id, { method: "PATCH", body }).catch(() => null); toast(rr && rr.ok ? t().saved : t().loadFailed); };
      roleSel.addEventListener("change", () => update({ role: roleSel.value }));
      activeBox.addEventListener("change", () => update({ is_active: activeBox.checked }));
      return el("tr", {}, [el("td", { text: u.username }), el("td", {}, roleSel), el("td", {}, activeBox)]);
    });
    panel.append(el("h3", { text: t().users }), el("div", { class: "table-scroll" }, el("table", { class: "data-table" }, [
      el("thead", {}, el("tr", {}, [el("th", { text: t().username.split(" (")[0] }), el("th", { text: t().role }), el("th", { text: t().active })])),
      el("tbody", {}, rows)])));
  } catch { panel.append(el("p", { class: "muted", text: t().loadFailed })); }

  const nu = el("input", { type: "text", maxlength: "32", autocomplete: "off" });
  const np = el("input", { type: "password", maxlength: "128", autocomplete: "new-password" });
  const nr = el("select", { class: "input" }, ["teacher", "student", "admin"].map((role) => el("option", { value: role, text: role })));
  const cErr = el("p", { class: "form-error", hidden: true });
  const createForm = el("form", { class: "stack" }, [el("h3", { text: t().createUser }), formField("newUser", t().username, nu),
    formField("newPass", t().password, np), formField("newRole", t().role, nr), cErr, el("button", { class: "btn btn-blue", type: "submit", text: t().create })]);
  createForm.addEventListener("submit", async (e) => {
    e.preventDefault(); cErr.hidden = true;
    const r = await api("/admin/users", { method: "POST", body: { username: nu.value.trim(), password: np.value, role: nr.value } }).catch(() => null);
    if (r && r.ok) { toast(t().saved); renderTeacher(); } else { cErr.textContent = (r && detailText(r.data)) || t().loadFailed; cErr.hidden = false; }
  });
  panel.append(createForm);

  try {
    const r = await api("/admin/audit?limit=50");
    const events = r.ok ? r.data.events || [] : [];
    panel.append(el("h3", { text: t().audit }), el("div", { class: "table-scroll" }, el("table", { class: "data-table" }, [
      el("thead", {}, el("tr", {}, ["event", "category", "role", "unit", "ms", "time"].map((h) => el("th", { text: h })))),
      el("tbody", {}, events.map((ev) => el("tr", {}, [ev.event_type, ev.category, ev.user_role, ev.unite, ev.latency_ms != null ? Math.round(ev.latency_ms) : "", formatDate(ev.created_at)]
        .map((v) => el("td", { text: v == null ? "" : String(v) }))))),
    ])));
  } catch { /* journal indisponible */ }

  const rebuildBtn = el("button", { class: "btn btn-white", type: "button", text: t().rebuild, onclick: async () => {
    if (!window.confirm(t().rebuildConfirm)) return;
    rebuildBtn.disabled = true;
    const r = await api("/admin/ingest", { method: "POST", timeout: 900000 }).catch(() => null);
    rebuildBtn.disabled = false;
    toast(r && r.ok ? t().rebuilt(r.data.passages_indexes, r.data.chapters) : t().loadFailed);
  } });
  panel.append(rebuildBtn);
  return panel;
}

// ---------- démarrage ----------
async function loadConfig() {
  const cached = readJSON("atelia-config", null);
  if (!online && cached) { config = cached; return; }
  const slow = setTimeout(() => showNotice(t().starting), 2500);
  for (let attempt = 0; attempt < 6; attempt++) {
    try {
      const res = await fetchWithTimeout(API + "/web/config", {}, 60000);
      if (res.ok) { config = await res.json(); writeJSON("atelia-config", config); setOnline(true); break; }
    } catch {
      if (cached) { config = cached; setOnline(false); break; }
    }
    await new Promise((r) => setTimeout(r, 4000));
  }
  clearTimeout(slow);
  showNotice("");
}

async function start() {
  lang = readJSON("atelia-lang", null) || ((navigator.language || "").toLowerCase().startsWith("rw") ? "rw" : "en");
  if (!TEXT[lang]) lang = "en";
  setOnline(online);
  applyReaderPrefs();
  loadProgress();
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(() => { /* pas de hors-ligne */ });
  await loadPackFromDevice().catch(() => {});
  loadSession();
  await loadConfig();

  subjectKey = subjectKeyFor(config.matiere) || "physics";
  $("brand").textContent = config.app_name || "Atelia";
  document.title = (config.app_name || "Atelia") + " AI tutor";
  storageKey = "atelia-chat-" + (config.matiere || "default");
  unite = readJSON(storageKey + "-unite", null);
  if (unite && !themeList().some((th) => th.unite === unite)) unite = null;
  messages = readJSON(storageKey, []);

  if (sessionValid() && online) {
    try { const r = await api("/auth/me"); if (r.ok) { session.user = r.data; writeJSON("atelia-session", session); } } catch { /* hors-ligne */ }
  }
  if (config.auth_required && !sessionValid()) {
    if (!online && pack) { offlineGrace = true; currentView = "tutor"; }
    else { currentView = "auth"; }
  }
  applyLanguage();
  if (currentView === "auth") showAuth();
  if (messages.length) scrollToEnd();
}

if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
else start();
