// Atelia — application des élèves et des enseignants (PWA, fonctionne hors-ligne sur le pack de chapitres).
// Modules : offline-rag.js (Niveau 1, recherche BM25 sans modèle) et offline-llm.js (Niveau 2, Qwen2.5 optionnel).
import { OfflineBM25, answerFromPack, plainText } from "./offline-rag.js";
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
    langName: "English", language: "Language", aiBadgeTitle: "Artificial intelligence",
    chapterLabel: "Chapter", allChapters: (s) => s + ": all chapters", loading: "Loading your course",
    unavailable: "Course not available", newChat: "New chat", ask: "Ask", yourMessage: "Your message",
    modesGroup: "What do you want the tutor to do?", daysInRow: " days in a row", points: " points",
    dailyGoal: "Daily goal", goal: (n) => n + " / " + DAILY_GOAL + " today", goalDone: "Daily goal reached",
    modes: {
      explication: { label: "Explain", help: "Explains a topic step by step.", placeholder: "Ask about a topic" },
      indice: { label: "Hint", help: "Gives you a clue, not the answer.", placeholder: "Paste your question" },
      correction: { label: "Check", help: "Says what is right and what to fix.", placeholder: "Question and your answer" },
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
    // v2 : accueil, unités, leçons, historique, planning, progression
    tabsV2: { home: "Home", chapters: "Units", tutor: "Tutor", planner: "Planner", me: "Me", teacher: "Teacher" },
    findLesson: "Find your next lesson", searchAny: "Search any topic", seeAll: "See all", goBack: "Back",
    lessonOf: (n, m) => "Lesson " + n + " of " + m, unitLessonOf: (u, n, m) => "Unit " + u + " · lesson " + n + " of " + m,
    startTitle: "Start your first unit", startSub: "Open a unit, then read its lessons one by one.",
    today: "Today", nothingToday: "Nothing planned today.", planSomething: "Plan a study time",
    myUnits: "My units", allUnits: "All units", savedTab: "Saved offline", searchUnits: "Search all units",
    inProgress: "In progress", notStarted: "Not started", completed: "Completed",
    lessonsN: (n) => n + (n === 1 ? " lesson" : " lessons"), lessonsDone: (d, n) => d + " of " + n + " lessons",
    finished: "Finished", noUnitsHere: "No units here yet.", noSavedUnits: "No units on this phone yet. Download them in Me.",
    yourActivity: "Your activity",
    lessonsTab: "Lessons", askTutorCard: (name) => "Ask the " + name + " tutor", askTutorSub: "Answers from your Student's Book, with the page",
    readMin: (n) => n + " min read", aboutMin: (n) => "about " + n + " min", inBook: (book, p) => book + " · p. " + p,
    backToUnit: (n) => "Back to unit " + n, previous: "Previous", doneNext: "Done · next lesson", doneLast: "Done · back to unit",
    notClear: (name) => "Not clear? Ask " + name, notClearSub: "The tutor answers about this page", textSize: "Text size",
    tutorName: (name) => name + " tutor", historyBtn: "Question history", yourQuestions: "Your questions", newQuestion: "New question",
    closeHistory: "Close history", thisWeek: "This week", earlier: "Earlier", noSaved: "No questions saved.",
    deleteAll: "Delete all questions", deleteTitle: "Delete all your questions?",
    deleteBody: (n) => "Your " + n + (n === 1 ? " question" : " questions") + " and the tutor's answers will be removed from this phone. Your progress and saved chapters stay.",
    cancel: "Cancel", deleteBtn: "Delete", historyDeleted: "Question history deleted", undo: "Undo",
    noQuestionsYet: "No questions yet", askAnything: (name) => "Ask anything about your course. " + name + " answers from your Student's Book.",
    planTitle: "Study plan", addReminder: "Add reminder", nothingDay: "Nothing planned for this day.",
    reminderWhat: "What will you do?", kindRead: "Read a lesson", kindQuiz: "Quick check", kindTutor: "Practise with the tutor", kindOther: "Something else",
    titleLabel: "What exactly? (optional)", dateLabel: "Day", timeLabel: "Time", saveReminder: "Save reminder", newReminder: "New reminder",
    deleteReminder: "Delete", addToCalendar: "Add to my phone's calendar", reminderDone: "Mark as done", reminderUndone: "Mark as not done",
    remindersNote: "Atelia reminds you while it is open on this phone. To be alerted when it is closed, add the reminder to your phone's calendar.",
    reminderDue: (title) => "Time to study: " + title, reminderSaved: "Reminder saved.", reminderDeleted: "Reminder deleted.",
    week: "Week",
    progressTitle: "My progress", timeSpent: "Time spent", unitsFinished: "Units finished", questionsAsked: "Questions to the tutor",
    daysInRowLabel: "Days in a row", unitActivity: "Unit activity", ofUnits: (d, n) => d + " of " + n,
    hours: (m) => (m < 60 ? m + " min" : (Math.round(m / 6) / 10) + " hours"), noActivity: "Open a unit to see your progress here.",
    student: "Student", teacherRole: "Teacher", adminRole: "Administrator", subjectRow: "Subject", myProgress: "My progress",
    progressSub: (m, u) => (m < 60 ? m + " min" : (Math.round(m / 6) / 10) + " hours") + " · " + u + (u === 1 ? " unit finished" : " units finished"),
    onThisPhone: "On this phone", onThisPhoneSub: (n) => (n ? n + " units saved" : "Nothing saved yet") + " · offline tutor",
    howWorks: (name) => "How " + name + " works", howWorksSub: "Explain, Hint, Check and Practice", teacherQuestionsSub: "Your questions and the replies",
    whoAreYou: "Who are you?", adapts: (name) => name + " adapts to the way you use it.",
    welcomeBack: "Welcome back", createTitle: "Create your account", studentAccount: "Student account", teacherAccount: "Teacher account",
    showPassword: "Show password", hidePassword: "Hide password", passVisible: "Your password is visible. Hide it if someone is next to you.",
    passHint: "Tap the eye to check what you typed.", teacherNoSignup: "Teacher accounts are created by your school administrator.",
  },
  rw: {
    langName: "Ikinyarwanda", language: "Ururimi", aiBadgeTitle: "Ubwenge buhangano (AI)",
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
    tabsV2: { home: "Ahabanza", chapters: "Imitwe", tutor: "Umufasha", planner: "Gahunda", me: "Njye", teacher: "Mwarimu" },
    findLesson: "Shaka isomo rikurikira", searchAny: "Shakisha isomo", seeAll: "Reba byose", goBack: "Subira inyuma",
    lessonOf: (n, m) => "Isomo " + n + " kuri " + m, unitLessonOf: (u, n, m) => "Umutwe " + u + " · isomo " + n + " kuri " + m,
    startTitle: "Tangira umutwe wawe wa mbere", startSub: "Fungura umutwe, hanyuma usome amasomo yawo umwe ku wundi.",
    today: "Uyu munsi", nothingToday: "Nta gahunda y'uyu munsi.", planSomething: "Tegura igihe cyo kwiga",
    myUnits: "Imitwe yanjye", allUnits: "Imitwe yose", savedTab: "Iri kuri telefoni", searchUnits: "Shakisha mu mitwe yose",
    inProgress: "Biri gukorwa", notStarted: "Bitaratangira", completed: "Byarangiye",
    lessonsN: (n) => "Amasomo " + n, lessonsDone: (d, n) => d + " kuri " + n,
    finished: "Byarangiye", noUnitsHere: "Nta mutwe uri hano.", noSavedUnits: "Nta mutwe uri kuri iyi telefoni. Uyibike muri «Njye».",
    yourActivity: "Ibyo wakoze",
    lessonsTab: "Amasomo", askTutorCard: (name) => "Baza umufasha " + name, askTutorSub: "Ibisubizo biva mu gitabo cyawe, n'urupapuro",
    readMin: (n) => "Iminota " + n, aboutMin: (n) => "hafi iminota " + n, inBook: (book, p) => book + " · p. " + p,
    backToUnit: (n) => "Subira ku mutwe " + n, previous: "Ibibanza", doneNext: "Byarangiye · irikurikira", doneLast: "Byarangiye · subira ku mutwe",
    notClear: (name) => "Ntibyumvikana? Baza " + name, notClearSub: "Umufasha asubiza kuri uru rupapuro", textSize: "Ingano y'inyandiko",
    tutorName: (name) => "Umufasha " + name, historyBtn: "Ibibazo wabajije", yourQuestions: "Ibibazo byawe", newQuestion: "Ikibazo gishya",
    closeHistory: "Funga", thisWeek: "Iki cyumweru", earlier: "Mbere", noSaved: "Nta kibazo kibitswe.",
    deleteAll: "Siba ibibazo byose", deleteTitle: "Usibe ibibazo byawe byose?",
    deleteBody: (n) => "Ibibazo " + n + " n'ibisubizo by'umufasha bizavanwa kuri iyi telefoni. Ibyo wagezeho n'imitwe wabitse ntibivaho.",
    cancel: "Reka", deleteBtn: "Siba", historyDeleted: "Ibibazo byasibwe", undo: "Garura",
    noQuestionsYet: "Nta kibazo urabaza", askAnything: (name) => "Baza icyo ari cyo cyose ku isomo. " + name + " isubiza ivuye mu gitabo cyawe.",
    planTitle: "Gahunda yo kwiga", addReminder: "Ongeraho kwibutsa", nothingDay: "Nta gahunda kuri uyu munsi.",
    reminderWhat: "Uzakora iki?", kindRead: "Gusoma isomo", kindQuiz: "Isuzuma rito", kindTutor: "Imyitozo n'umufasha", kindOther: "Ikindi",
    titleLabel: "Ni iki neza? (si ngombwa)", dateLabel: "Umunsi", timeLabel: "Isaha", saveReminder: "Bika", newReminder: "Kwibutsa gushya",
    deleteReminder: "Siba", addToCalendar: "Shyira kuri kalendari ya telefoni", reminderDone: "Byakozwe", reminderUndone: "Ntibyakozwe",
    remindersNote: "Atelia ikwibutsa iyo ifunguye kuri iyi telefoni. Kugira ngo wibutswe n'iyo ifunze, shyira kwibutsa kuri kalendari ya telefoni yawe.",
    reminderDue: (title) => "Igihe cyo kwiga: " + title, reminderSaved: "Byabitswe.", reminderDeleted: "Byasibwe.",
    week: "Icyumweru",
    progressTitle: "Ibyo nagezeho", timeSpent: "Igihe wize", unitsFinished: "Imitwe warangije", questionsAsked: "Ibibazo wabajije",
    daysInRowLabel: "Iminsi ikurikiranye", unitActivity: "Imitwe", ofUnits: (d, n) => d + " kuri " + n,
    hours: (m) => (m < 60 ? "Iminota " + m : "Amasaha " + (Math.round(m / 6) / 10)), noActivity: "Fungura umutwe kugira ngo ubone ibyo wagezeho hano.",
    student: "Umunyeshuri", teacherRole: "Mwarimu", adminRole: "Umuyobozi", subjectRow: "Isomo", myProgress: "Ibyo nagezeho",
    progressSub: (m, u) => (m < 60 ? "Iminota " + m : "Amasaha " + (Math.round(m / 6) / 10)) + " · imitwe " + u + " yarangiye",
    onThisPhone: "Kuri iyi telefoni", onThisPhoneSub: (n) => (n ? "Imitwe " + n + " yabitswe" : "Nta kirabikwa") + " · umufasha nta interineti",
    howWorks: (name) => "Uko " + name + " ikora", howWorksSub: "Sobanura, Inama, Genzura n'Imyitozo", teacherQuestionsSub: "Ibibazo byawe n'ibisubizo",
    whoAreYou: "Uri nde?", adapts: (name) => name + " ihinduka bitewe n'uko uyikoresha.",
    welcomeBack: "Murakaza neza", createTitle: "Fungura konti yawe", studentAccount: "Konti y'umunyeshuri", teacherAccount: "Konti ya mwarimu",
    showPassword: "Erekana ijambo ry'ibanga", hidePassword: "Hisha ijambo ry'ibanga", passVisible: "Ijambo ry'ibanga riragaragara. Rihishe niba hari umuntu iruhande rwawe.",
    passHint: "Kanda ku jisho urebe ibyo wanditse.", teacherNoSignup: "Konti z'abarimu zifungurwa n'umuyobozi w'ishuri.",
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
  home: '<path d="M4 11l8-7 8 7v8.5c0 .8-.7 1.5-1.5 1.5H15v-6h-6v6H5.5c-.8 0-1.5-.7-1.5-1.5z"/>',
  book: '<path d="M3 18V5.5C3 4.7 3.7 4 4.5 4H12v15H4.5c-.8 0-1.5.5-1.5 1.2M21 18V5.5c0-.8-.7-1.5-1.5-1.5H12v15h7.5c.8 0 1.5.5 1.5 1.2"/>',
  alarm: '<circle cx="12" cy="13" r="7.5"/><path d="M12 9.5V13l2.5 1.5M4 5l3-2.5M20 5l-3-2.5"/>',
  history: '<path d="M3.5 12a8.5 8.5 0 1 0 2.5-6"/><path d="M3.5 4.5V8H7"/><path d="M12 8v4.5l3 1.8"/>',
  x: '<path d="M6 6l12 12M18 6L6 18"/>',
  trash: '<path d="M4 7h16M9.5 7V4.5h5V7M6.5 7l1 13h9l1-13M10 11v5.5M14 11v5.5"/>',
  send: '<path d="M4 12h15M13 6l6 6-6 6"/>',
  check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
  play: '<path d="M8 5.5v13l10.5-6.5z" fill="currentColor" stroke="none"/>',
  chevR: '<path d="M9 5l7 7-7 7"/>',
  eye: '<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="3"/>',
  eyeoff: '<path d="M3 3l18 18M10.6 6c.5-.1.9-.1 1.4-.1 6 0 9.5 6.1 9.5 6.1a17 17 0 0 1-3 3.6M6.6 7.4A16.6 16.6 0 0 0 2.5 12S6 18.5 12 18.5c1.6 0 3-.4 4.2-1"/><path d="M9.9 9.9a3 3 0 0 0 4.2 4.2"/>',
  time: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
  bulb: '<path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2V16h5v-.1c0-.8.4-1.5 1-2A6 6 0 0 0 12 3z"/>',
  target: '<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="4.5"/><circle cx="12" cy="12" r="1"/>',
  help: '<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6v.6M12 17h.01"/>',
  file: '<path d="M6 3.5h8l4 4v13H6z"/><path d="M14 3.5v4h4"/>',
  calendar: '<rect x="4" y="5.5" width="16" height="15" rx="2"/><path d="M4 10h16M8.5 3.5v4M15.5 3.5v4"/>',
  flame: '<path d="M12 21c-3.9 0-6.5-2.6-6.5-6 0-3.2 2.3-5 3.6-7.6.4 1.6 1.2 2.6 2.4 3.1C11.6 7.3 13 5 15.5 3c-.4 3 .7 4.9 1.8 6.6.8 1.3 1.2 2.6 1.2 4.4 0 4-2.6 7-6.5 7z"/>',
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
let progress = { xp: 0, streak: 0, lastDay: "", today: 0, minutes: 0, questions: 0 };
let session = null;  // {token, user, exp}
let currentView = "home";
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
// Conversations du tuteur : plusieurs fils gardés sur le téléphone, retrouvés dans l'historique.
let convs = [];      // [{id, title, unite, updated, messages}]
let convId = null;
const convKey = () => storageKey + "-convs-" + (session?.user?.username || "guest");
function saveChat() {
  if (!messages.length) return;
  let c = convs.find((x) => x.id === convId);
  if (!c) { c = { id: String(Date.now()), title: "", unite, updated: Date.now(), messages: [] }; convId = c.id; convs.unshift(c); }
  c.messages = messages.slice(-30);
  const firstQ = messages.find((m) => m.role === "user");
  c.title = String(firstQ ? (firstQ.orig || firstQ.content) : "").slice(0, 80);
  c.unite = unite;
  c.updated = Date.now();
  convs.sort((x, y) => y.updated - x.updated);
  convs = convs.slice(0, 50);
  writeJSON(convKey(), convs);
  writeJSON(convKey() + "-current", convId);
}
function loadConvs() {
  convs = readJSON(convKey(), []);
  if (!Array.isArray(convs)) convs = [];
  const old = readJSON(storageKey, null); // version précédente : un seul fil, gardé comme première conversation
  if (Array.isArray(old) && old.length && !convs.length) { messages = old; convId = null; saveChat(); }
  removeKey(storageKey);
  convId = readJSON(convKey() + "-current", null);
  const c = convs.find((x) => x.id === convId);
  messages = c ? c.messages || [] : [];
  if (!c) convId = null;
}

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
  progress = Object.assign({ xp: 0, streak: 0, lastDay: "", today: 0, minutes: 0, questions: 0 }, readJSON("atelia-progress", {}));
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
  if (!$("goalFill")) return; // compteur de jeu retiré du tuteur (écran épuré) ; la progression reste enregistrée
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
// Un extrait coupé en plein mot (« ct the possible… ») commence par « … » et sans le bout de mot.
const SHORT_WORDS = new Set("a an as at be by can do for he if in is it of on or so the to up we and are but has its not one you".split(" "));
const cleanExtract = (text) => {
  let s = plainText(String(text).replace(STRAY, " "));
  if (/^[a-z]/.test(s)) {
    const first = s.split(" ", 1)[0].replace(/[^a-z]/g, "");
    if (first.length <= 4 && !SHORT_WORDS.has(first)) s = s.slice(s.indexOf(" ") + 1);
    s = "… " + s;
  }
  // fin coupée en plein mot (« Doppler effect af ») : on s'arrête au dernier mot entier
  if (!/[.!?:)]$/.test(s)) s = s.replace(/\s+\S{1,3}$/, "");
  return s;
};

// replaceChildren / append sans les éléments absents (sinon le navigateur écrit « null » dans la page)
const present = (c) => c !== null && c !== undefined && c !== false;
function fill(node, ...children) { node.replaceChildren(...children.filter(present)); }
function add(node, ...children) { node.append(...children.filter(present)); }

// Message bref en bas de l'écran ; avec action, un bouton (« Annuler ») reste 8 secondes.
function toast(text, action = null) {
  document.querySelectorAll(".toast").forEach((n) => n.remove());
  const node = el("div", { class: "toast", role: "status" }, [el("span", { text }),
    action ? el("button", { type: "button", text: action.label, onclick: () => { node.remove(); action.run(); } }) : null]);
  document.body.append(node);
  setTimeout(() => node.remove(), action ? 8000 : 3500);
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
      el("span", {}, [el("span", { class: "kind", text: t().modes[ex.mode].label }), document.createTextNode(ex.text)]),
    ]));
  }
  return el("section", { class: "welcome" }, [
    el("div", { class: "intro" }, [
      logoAvatar(),
      el("div", { class: "card bubble-say", text: t().greeting(name) }),
    ]),
    list.length ? el("p", { class: "section-label", text: t().tryThese }) : null,
    examples,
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
      onclick: () => { setMode(id); input.focus(); } }, [el("span", { text: t().modes[id].label })]));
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
  progress.questions = (progress.questions || 0) + 1;
  writeJSON("atelia-progress", progress);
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

// ---------- historique des conversations du tuteur ----------
function startNewConversation() {
  if (busy) return;
  messages = [];
  convId = null;
  writeJSON(convKey() + "-current", null);
  setMode("explication");
  renderAll();
}
$("newChat").addEventListener("click", () => { startNewConversation(); input.focus(); });

function dayGroup(ts) {
  const d = new Date(ts), now = new Date();
  if (dayKey(d) === dayKey(now)) return "today";
  return now - d < 7 * 864e5 ? "week" : "earlier";
}
function convMeta(c) {
  const d = new Date(c.updated);
  const when = dayGroup(c.updated) === "today"
    ? d.toLocaleTimeString(lang === "rw" ? "rw-RW" : "en-GB", { hour: "2-digit", minute: "2-digit" })
    : d.toLocaleDateString(lang === "rw" ? "rw-RW" : "en-GB", { weekday: "short", day: "numeric", month: "short" });
  return (c.unite ? t().unitShort(c.unite) + " · " : "") + when;
}
let drawerOpener = null;
function openHistory() {
  drawerOpener = document.activeElement;
  renderHistory();
  $("historyDrawer").hidden = false;
  $("historyScrim").hidden = false;
  $("historyDrawer").querySelector("button")?.focus();
}
function closeHistory() {
  $("historyDrawer").hidden = true;
  $("historyScrim").hidden = true;
  (drawerOpener || $("historyBtn")).focus?.();
}
function renderHistory() {
  const groups = { today: [], week: [], earlier: [] };
  for (const c of convs) groups[dayGroup(c.updated)].push(c);
  const labels = { today: t().today, week: t().thisWeek, earlier: t().earlier };
  const list = el("div", { class: "drawer-list" });
  for (const g of ["today", "week", "earlier"]) {
    if (!groups[g].length) continue;
    list.append(el("span", { class: "drawer-group", text: labels[g] }));
    for (const c of groups[g]) {
      list.append(el("button", { class: "conv", type: "button", "aria-current": String(c.id === convId), onclick: () => {
        if (busy) return;
        convId = c.id; messages = c.messages || []; unite = c.unite ?? unite;
        writeJSON(convKey() + "-current", convId);
        buildChapterSelect(); renderAll(); closeHistory(); scrollToEnd();
      } }, [el("b", { text: c.title || t().newQuestion }), el("small", { text: convMeta(c) })]));
    }
  }
  if (!convs.length) list.append(el("p", { class: "muted", style: "padding: 12px", text: t().noSaved }));
  fill($("historyDrawer"),
    el("div", { class: "drawer-head" }, [
      el("h2", { id: "historyTitle", text: t().yourQuestions }),
      el("button", { class: "round-btn", type: "button", "aria-label": t().closeHistory, onclick: closeHistory }, icon("x", 20, 2.2)),
    ]),
    el("button", { class: "btn btn-blue new-q", type: "button", onclick: () => { startNewConversation(); closeHistory(); input.focus(); } },
      [icon("plus", 20, 2.4), el("span", { text: t().newQuestion })]),
    list,
    convs.length ? el("button", { class: "danger", type: "button", onclick: confirmDeleteAll }, [icon("trash", 20, 2), el("span", { text: t().deleteAll })]) : null,
  );
}
$("historyBtn").addEventListener("click", openHistory);
$("historyScrim").addEventListener("click", closeHistory);
document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  const sheet = document.querySelector(".sheet-scrim");
  if (sheet) { sheet.remove(); return; }
  if (!$("historyDrawer").hidden) closeHistory();
});

// Fenêtre de confirmation en bas de l'écran (pas de confirm() du navigateur : il bloque la page).
function confirmSheet({ title, body, ok, danger = true, onOk }) {
  const opener = document.activeElement;
  const close = () => { scrim.remove(); opener?.focus?.(); };
  const okBtn = el("button", { class: danger ? "btn btn-danger" : "btn btn-blue", type: "button", text: ok, onclick: () => { close(); onOk(); } });
  const sheet = el("div", { class: "sheet", role: "dialog", "aria-modal": "true", "aria-labelledby": "sheetTitle" }, [
    danger ? el("span", { class: "warn-icon" }, icon("trash", 22, 2)) : null,
    el("h2", { id: "sheetTitle", text: title }),
    body ? el("p", { text: body }) : null,
    el("div", { class: "row2" }, [el("button", { class: "btn btn-soft", type: "button", text: t().cancel, onclick: close }), okBtn]),
  ]);
  const scrim = el("div", { class: "sheet-scrim", onclick: (e) => { if (e.target === scrim) close(); } }, sheet);
  document.body.append(scrim);
  okBtn.focus();
}

function confirmDeleteAll() {
  const count = convs.reduce((n, c) => n + (c.messages || []).filter((m) => m.role === "user").length, 0);
  confirmSheet({ title: t().deleteTitle, body: t().deleteBody(count), ok: t().deleteBtn, onOk: () => {
    const before = { convs, convId, messages };
    convs = []; convId = null; messages = [];
    removeKey(convKey()); removeKey(convKey() + "-current");
    renderAll(); closeHistory();
    toast(t().historyDeleted, { label: t().undo, run: () => {
      ({ convs, convId, messages } = before);
      writeJSON(convKey(), convs); writeJSON(convKey() + "-current", convId);
      renderAll();
    } });
  } });
}

// ---------- navigation ----------
const TAB_ICONS = { home: "home", chapters: "book", tutor: "chat", planner: "alarm", me: "user", teacher: "teacher" };
const VIEWS = ["auth", "home", "chapters", "tutor", "planner", "progress", "sequence", "me", "teacher"];
const TAB_OF = { progress: "me", sequence: "chapters" };
function updateTabs() {
  const active = TAB_OF[currentView] || currentView;
  for (const name of Object.keys(TAB_ICONS)) {
    const b = $("tab-" + name);
    b.replaceChildren(icon(TAB_ICONS[name], 22, 2.2), el("span", { text: t().tabsV2[name] }));
    b.setAttribute("aria-label", t().tabsV2[name]);
    if (active === name) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current");
  }
  $("tab-teacher").hidden = !isStaff();
  $("tabbar").hidden = currentView === "auth";
}

function setFocusMode(on) { document.body.classList.toggle("focus", !!on); }

function showView(name) {
  if (name === "chapters" && currentView === "chapters") { openUnit = null; openLesson = null; }
  currentView = name;
  setFocusMode(false);
  for (const v of VIEWS) $("view-" + v).hidden = v !== name;
  updateTabs();
  if (name === "home") renderHome();
  if (name === "chapters") renderChapters();
  if (name === "planner") renderPlanner();
  if (name === "progress") renderProgress();
  if (name === "sequence") renderSequence();
  if (name === "me") renderMe();
  if (name === "teacher") renderTeacher();
  window.scrollTo({ top: 0 });
}
for (const b of document.querySelectorAll(".tab")) b.addEventListener("click", () => showView(b.dataset.view));

function showNotice(text) { notice.textContent = text || ""; notice.hidden = !text; }

function applyLanguage() {
  document.documentElement.lang = lang === "rw" ? "rw" : "en";
  const name = config.app_name || "Atelia";
  $("chapterLabel").textContent = t().chapterLabel;
  fill($("historyBtn"), icon("history", 20, 2.2)); $("historyBtn").setAttribute("aria-label", t().historyBtn);
  fill($("newChat"), icon("plus", 20, 2.4)); $("newChat").setAttribute("aria-label", t().newQuestion); $("newChat").title = t().newQuestion;
  fill($("send"), icon("send", 20, 2.4)); $("send").setAttribute("aria-label", t().ask);
  $("tutorName").textContent = t().tutorName(name);
  $("inputLabel").textContent = t().yourMessage;
  $("tutorSmallPrint").textContent = t().smallPrintShort(name);
  setOnline(online);
  buildModes();
  setMode(mode, afterPractice);
  buildChapterSelect();
  renderAll();
  if (offlineGrace) showNotice(t().offlineGrace);
  if (currentView === "auth") renderAuth(); else showView(currentView);
}
function setLang(code) { lang = code; writeJSON("atelia-lang", lang); applyLanguage(); }
function langMini() {
  return el("div", { class: "lang-mini", role: "group", "aria-label": t().language }, [["en", "English"], ["rw", "Ikinyarwanda"]].map(([code, label]) =>
    el("button", { type: "button", "aria-pressed": String(lang === code), text: label, onclick: () => setLang(code) })));
}

// petits dessins discrets dans les bandeaux bleus
function doodles(spots) {
  return spots.map(([name, style, size]) => el("span", { class: "doodle", style, "aria-hidden": "true" }, icon(name, size, 1.6)));
}
function unitImg(u, title, eager = false) {
  const m = unitMeta(u);
  const img = el("img", { src: m.img || ("/web/units/unit-" + u + ".jpg"), alt: "", loading: eager ? "eager" : "lazy", decoding: "async" });
  img.addEventListener("error", () => img.replaceWith(el("span", { class: img.className + " img-fallback", text: String(u) })), { once: true });
  return img;
}
function ring(pct, color) {
  const r = 18, c = 2 * Math.PI * r, off = c * (1 - pct / 100);
  const s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  s.setAttribute("viewBox", "0 0 46 46"); s.setAttribute("width", "46"); s.setAttribute("height", "46"); s.setAttribute("aria-hidden", "true");
  s.innerHTML = `<circle cx="23" cy="23" r="${r}" fill="none" stroke="#E1E7EF" stroke-width="4"/><circle cx="23" cy="23" r="${r}" fill="none" stroke="${color}" stroke-width="4" stroke-linecap="round" stroke-dasharray="${c.toFixed(1)}" stroke-dashoffset="${off.toFixed(1)}" transform="rotate(-90 23 23)"/>`;
  return el("span", { class: "ring" }, [s, el("span", { style: "color:" + color, text: pct + "%" })]);
}
const sectionHead = (title, linkText, onclick) => el("div", { class: "section-head" }, [el("h2", { text: title }),
  linkText ? el("button", { class: "link", type: "button", text: linkText, onclick }) : null]);

// ---------- connexion : rôle, puis pseudonyme et mot de passe ----------
let authMode = "login";
let authStep = readJSON("atelia-auth-role", null) ? "form" : "role";
let authRole = readJSON("atelia-auth-role", "student");
function showAuth() {
  offlineGrace = false;
  currentView = "auth";
  setFocusMode(false);
  for (const v of VIEWS) $("view-" + v).hidden = v !== "auth";
  updateTabs();
  renderAuth();
}

function renderAuth() {
  const box = $("authBox");
  const name = config.app_name || "Atelia";
  if (authStep === "role") {
    const pick = (role) => { authRole = role; writeJSON("atelia-auth-role", role); authMode = "login"; authStep = "form"; renderAuth(); };
    fill(box, el("div", { class: "wrap role-screen" }, [
      el("img", { class: "logo", src: "/web/icons/icon-192.png", alt: name }),
      el("h1", { text: t().whoAreYou }),
      el("p", { text: t().adapts(name) }),
      el("button", { class: "role-btn student", type: "button", text: t().student, onclick: () => pick("student") }),
      el("button", { class: "role-btn teacher", type: "button", text: t().teacherRole, onclick: () => pick("teacher") }),
      langMini(),
    ]));
    return;
  }
  if (authRole === "teacher") authMode = "login";
  const err = el("p", { class: "form-error", role: "alert", hidden: true });
  const fail = (text) => { err.textContent = text; err.hidden = false; };
  const user = el("input", { type: "text", id: "authUser", autocomplete: "username", required: true, maxlength: "32", autocapitalize: "none", spellcheck: "false", placeholder: "kagabo_s6" });
  const pass = el("input", { type: "password", id: "authPass", autocomplete: authMode === "login" ? "current-password" : "new-password", required: true, maxlength: "128" });
  const passHint = el("span", { class: "hint", id: "passHint", text: t().passHint });
  const eyeBtn = el("button", { class: "eye", type: "button", "aria-pressed": "false", "aria-controls": "authPass", "aria-label": t().showPassword });
  const setEye = (shown) => {
    pass.type = shown ? "text" : "password";
    eyeBtn.setAttribute("aria-pressed", String(shown));
    eyeBtn.setAttribute("aria-label", shown ? t().hidePassword : t().showPassword);
    fill(eyeBtn, icon(shown ? "eyeoff" : "eye", 22, 2));
    passHint.textContent = shown ? t().passVisible : t().passHint;
  };
  eyeBtn.addEventListener("click", () => setEye(pass.type === "password"));
  setEye(false);
  pass.setAttribute("aria-describedby", "passHint");
  const email = el("input", { type: "email", id: "authEmail", autocomplete: "email" });
  const submit = el("button", { class: "btn btn-blue btn-block", type: "submit", text: authMode === "login" ? t().signIn : t().signUp });
  const canRegister = authRole === "student" && config.allow_self_register !== false;
  const formEl = el("form", { class: "card auth-card", novalidate: true }, [
    el("div", { class: "field" }, [el("label", { for: "authUser", text: t().username }),
      authMode === "register" ? el("p", { class: "hint", text: t().usernameHint }) : null, user]),
    el("div", { class: "field" }, [el("label", { for: "authPass", text: t().password }),
      authMode === "register" ? el("p", { class: "hint", text: t().passwordHint }) : null,
      el("div", { class: "pass-box" }, [pass, eyeBtn]), passHint]),
    authMode === "register" ? el("div", { class: "field" }, [el("label", { for: "authEmail", text: t().email }), email]) : null,
    err,
    submit,
    canRegister
      ? el("p", { class: "muted", style: "margin:0;text-align:center;font-size:15px" }, [
          document.createTextNode((authMode === "login" ? t().noAccountYet : t().haveAccount) + " "),
          el("button", { class: "link-btn", type: "button", style: "color:var(--blue-ink);font-weight:700", text: authMode === "login" ? t().signUp : t().signIn,
            onclick: () => { authMode = authMode === "login" ? "register" : "login"; renderAuth(); } })])
      : (authRole === "teacher" ? el("p", { class: "muted", style: "margin:0;text-align:center;font-size:14px", text: t().teacherNoSignup }) : null),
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
      loadConvs();
      renderAll();
      showView("home");
    } catch {
      fail(t().authNoNetwork);
    } finally {
      submit.disabled = false;
    }
  });
  fill(box,
    el("section", { class: "hero auth-hero on-blue" }, [
      el("div", { class: "wrap" }, [
        el("div", { class: "hero-top" }, [el("button", { class: "round-btn on-blue", type: "button", "aria-label": t().goBack,
          onclick: () => { authStep = "role"; renderAuth(); } }, icon("back", 20, 2.4))]),
        el("img", { class: "logo", src: "/web/icons/icon-192.png", alt: "" }),
        el("h1", { text: authMode === "login" ? t().welcomeBack : t().createTitle }),
        el("p", { text: authRole === "teacher" ? t().teacherAccount : t().studentAccount }),
        langMini(),
      ]),
    ]),
    el("div", { class: "wrap", style: "display:flex;flex-direction:column;gap:14px;padding-bottom:28px;max-width:480px" }, [
      formEl,
      !online && pack ? el("button", { class: "btn btn-white btn-block", type: "button", text: t().continueOffline,
        onclick: () => { offlineGrace = true; showNotice(t().offlineGrace); showView("home"); } }) : null,
      el("p", { class: "small-print", text: t().smallPrint(name) }),
    ]),
  );
}

// ---------- chapitres : données, progression, recherche ----------
let chaptersList = null;     // [{unite, theme, sections, summary_en, ...}]
let chaptersEngine = null;   // recherche dans les sections des chapitres affichés
let openUnit = null;
let openLesson = null;       // id de la section lue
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

// L'extrait commence souvent par le titre de la section, déjà affiché juste au-dessus.
function withoutTitle(snippet, title) {
  const s = String(snippet || "");
  const tt = String(title || "").trim();
  return tt && s.toLowerCase().startsWith(tt.toLowerCase()) ? s.slice(tt.length).replace(/^[\s:.·-]+/, "") : s;
}

function renderSearchHits(query, results, unitFilter) {
  results.replaceChildren();
  if (!query.trim() || !chaptersEngine) return;
  let hits = chaptersEngine.searchChapters(query, lang, 12);
  if (unitFilter != null) hits = hits.filter((h) => h.unite === unitFilter);
  if (!hits.length) { results.append(el("p", { class: "muted", text: t().noResults })); return; }
  for (const h of hits.slice(0, 8)) {
    results.append(el("button", { class: "card search-hit", type: "button", onclick: () => openChapter(h.unite, h.section_id) }, [
      el("span", { class: "where", text: cleanUnitTheme(h.theme) + " · " + h.title + (h.page ? " · p. " + h.page : "") }),
      el("span", { class: "snip", text: withoutTitle(h.snippet, h.title) }),
    ]));
  }
}
function searchInput(cls, label, results, unitFilter = null) {
  const inputEl = el("input", { type: "search", placeholder: label, "aria-label": label, enterkeyhint: "search" });
  let timer = null;
  inputEl.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(() => renderSearchHits(inputEl.value, results, unitFilter), 150); });
  return el("label", { class: cls }, [icon("search", 20, 2.2), inputEl]);
}

const readSectionsSet = (u) => new Set(readJSON("atelia-read-unit-" + u, []));
function markSectionRead(u, secId) {
  const arr = readJSON("atelia-read-unit-" + u, []);
  if (!arr.includes(secId)) { arr.push(secId); writeJSON("atelia-read-unit-" + u, arr); }
}
function unitProgress(ch) {
  const secs = ch.sections || [];
  const read = readSectionsSet(ch.unite);
  const done = secs.filter((s) => read.has(s.id)).length;
  return { done, total: secs.length, pct: secs.length ? Math.round(done / secs.length * 100) : 0 };
}
const unitStatus = (p) => (p.total && p.done === p.total ? "completed" : p.done ? "progress" : "new");

// Dernière leçon ouverte, par élève : un téléphone partagé ne montre pas la progression d'un autre.
const lastUnitKey = () => "atelia-last-unit-" + (session?.user?.username || "guest");
const lastLessonKey = () => "atelia-last-lesson-" + (session?.user?.username || "guest");
const firstSentence = (text) => { const s = cleanExtract(text || "").replace(/^(UNIT\s*\d+\s*)/i, ""); const m = s.match(/^.{20,180}?[.!?](\s|$)/); return m ? m[0].trim() : s.slice(0, 140); };
const readMinutes = (sec) => Math.max(1, Math.round(plainText(sec.content_en).split(/\s+/).length / 180));

// ---------- accueil ----------
function continueCard() {
  const last = readJSON(lastLessonKey(), null);
  const lastU = last?.u ?? readJSON(lastUnitKey(), null);
  // Seulement quand l'élève a déjà ouvert une unité : rien à « continuer » avant.
  const ch = lastU == null ? null : (chaptersList || []).find((c) => c.unite === lastU);
  if (!ch) return null;
  const secs = ch.sections || [];
  const idx = last ? secs.findIndex((s) => s.id === last.sec) : -1;
  const title = idx >= 0 ? secs[idx].title.replace(/^[\d.]+\s*/, "") : cleanUnitTheme(ch.theme);
  const sub = idx >= 0 ? t().unitLessonOf(ch.unite, idx + 1, secs.length) : t().unitShort(ch.unite);
  return el("button", { class: "continue-card", type: "button", onclick: () => openChapter(ch.unite, idx >= 0 ? secs[idx].id : null) }, [
    unitImg(ch.unite, "", true),
    el("span", { class: "tag", text: t().continueLabel }),
    el("span", { class: "bar" }, [
      el("span", {}, [el("b", { text: title }), el("small", { text: sub })]),
      el("span", { class: "play-dot", "aria-hidden": "true" }, icon("play", 16)),
    ]),
  ]);
}
function unitCard(ch) {
  const p = unitProgress(ch);
  const st = unitStatus(p);
  return el("button", { class: "card unit-card", type: "button", onclick: () => openChapter(ch.unite) }, [
    unitImg(ch.unite, "", ch.unite <= 3),
    el("span", { class: "txt" }, [
      el("span", { class: "no", text: t().unitShort(ch.unite) }),
      el("span", { class: "unit-title", text: cleanUnitTheme(ch.theme) }),
      el("span", { class: "meta" }, [
        el("span", { text: st === "new" ? t().lessonsN(p.total) : t().lessonsDone(p.done, p.total) }),
        st === "completed" ? el("span", { class: "badge", text: t().finished }) : st === "progress" ? el("span", { class: "badge", text: t().continueLabel }) : null,
      ]),
    ]),
  ]);
}

async function renderHome() {
  const box = $("homeBox");
  const name = config.app_name || "Atelia";
  const results = el("div", { class: "search-results", "aria-live": "polite" });
  const hero = el("section", { class: "hero" }, [
    ...doodles([["target", "right: 22px; top: 22px", 24], ["bulb", "right: 74px; top: 12px", 20]]),
    el("div", { class: "wrap" }, [
      el("div", { class: "hero-top" }, [el("span", { class: "hero-brand" }, [el("img", { src: "/web/icons/icon-192.png", alt: "" }), el("span", { text: name })])]),
      el("h1", { class: "hero-title-big", text: t().findLesson }),
      searchInput("hero-search", t().searchAny, results),
    ]),
  ]);
  fill(box, hero, el("div", { class: "wrap page-body overlap" }, [el("p", { class: "muted", text: t().loading })]));
  await loadChapters();
  if (currentView !== "home") return;
  const body = el("div", { class: "wrap page-body overlap" });
  body.append(results);
  if (!chaptersList || !chaptersList.length) {
    body.append(el("div", { class: "card panel" }, el("p", { class: "muted", style: "margin:0", text: t().chaptersUnavailable })));
  } else {
    body.append(continueCard() || el("button", { class: "card start-card", type: "button", onclick: () => openChapter(chaptersList[0].unite) }, [
      unitImg(chaptersList[0].unite, "", true),
      el("span", { class: "txt", style: "flex:1;display:flex;flex-direction:column;gap:2px" }, [el("b", { text: t().startTitle }), el("small", { class: "muted", text: t().startSub })]),
      el("span", { class: "play-dot", "aria-hidden": "true" }, icon("play", 16)),
    ]));
    const order = [...chaptersList].sort((a, b) => {
      const sa = unitStatus(unitProgress(a)), sb = unitStatus(unitProgress(b));
      const rank = { progress: 0, new: 1, completed: 2 };
      return rank[sa] - rank[sb] || a.unite - b.unite;
    });
    body.append(sectionHead(t().yourUnits(chaptersList.length), t().seeAll, () => showView("chapters")),
      el("div", { class: "scroller" }, order.map(unitCard)));
  }
  const todays = planItems().filter((r) => r.date === isoDay(new Date())).sort((a, b) => a.time.localeCompare(b.time));
  body.append(sectionHead(t().today, t().planTitle, () => showView("planner")));
  if (todays.length) body.append(el("div", { class: "list" }, todays.map((r) => taskRow(r, () => renderHome()))));
  else body.append(el("button", { class: "card start-card", type: "button", onclick: () => { showView("planner"); openReminderSheet(); } }, [
    el("span", { class: "play-dot", style: "background:var(--blue-soft);color:var(--blue-ink)", "aria-hidden": "true" }, icon("alarm", 20, 2.2)),
    el("span", { style: "flex:1;display:flex;flex-direction:column" }, [el("b", { text: t().planSomething }), el("small", { class: "muted", text: t().nothingToday })]),
    icon("chevR", 18, 2.2),
  ]));
  box.replaceChild(body, box.lastChild);
}

// ---------- unités ----------
let unitsTab = "all";
let unitsFilter = "all";
async function renderChapters() {
  if (openUnit != null && openLesson != null) { renderLesson(); return; }
  if (openUnit != null) { renderUnit(); return; }
  const box = $("chaptersBox");
  fill(box, el("div", { class: "wrap page-body" }, [el("h1", { text: t().myUnits }), el("p", { class: "muted", text: t().loading })]));
  await loadChapters();
  if (openUnit != null || currentView !== "chapters") return;
  if (!chaptersList || !chaptersList.length) {
    fill(box, el("div", { class: "wrap page-body" }, [el("h1", { text: t().myUnits }), el("p", { class: "muted", text: t().chaptersUnavailable })]));
    return;
  }
  const saved = packUnits();
  const results = el("div", { class: "search-results", "aria-live": "polite" });
  const tab = (id, label) => el("button", { type: "button", role: "tab", "aria-selected": String(unitsTab === id), onclick: () => { unitsTab = id; renderChapters(); } , text: label });
  const pill = (id, label) => el("button", { class: "pill", type: "button", "aria-pressed": String(unitsFilter === id), text: label, onclick: () => { unitsFilter = id; renderChapters(); } });
  let rows = chaptersList.filter((c) => unitsTab === "all" || saved.has(c.unite));
  if (unitsFilter !== "all") rows = rows.filter((c) => unitStatus(unitProgress(c)) === unitsFilter);
  const colors = { completed: "var(--green)", progress: "var(--blue)", new: "#8A949E" };
  const list = el("div", { class: "list" }, rows.map((ch) => {
    const p = unitProgress(ch);
    const st = unitStatus(p);
    return el("button", { class: "card activity", type: "button", onclick: () => openChapter(ch.unite) }, [
      unitImg(ch.unite, ""),
      el("span", { class: "txt" }, [
        el("b", { text: t().unitShort(ch.unite) + " · " + cleanUnitTheme(ch.theme) }),
        el("small", { text: (st === "completed" ? t().finished : st === "progress" ? t().lessonsDone(p.done, p.total) : t().lessonsN(p.total))
          + (saved.has(ch.unite) ? " · " + t().savedOffline : "") }),
      ]),
      ring(p.pct, colors[st]),
    ]);
  }));
  fill(box, el("div", { class: "wrap page-body" }, [
    el("div", { class: "screen-head" }, [el("h1", { text: t().myUnits })]),
    el("div", { class: "tabs", role: "tablist" }, [tab("all", t().allUnits), tab("saved", t().savedTab)]),
    searchInput("search-field", t().searchUnits, results),
    results,
    el("div", { class: "pills", role: "group" }, [pill("all", t().allUnits), pill("progress", t().inProgress), pill("new", t().notStarted), pill("completed", t().completed)]),
    rows.length ? list : el("p", { class: "empty", text: unitsTab === "saved" && !saved.size ? t().noSavedUnits : t().noUnitsHere }),
  ]));
}

async function openChapter(u, sectionId = null) {
  openUnit = u;
  openLesson = sectionId;
  writeJSON(lastUnitKey(), u);
  if (currentView !== "chapters") {
    currentView = "chapters";
    for (const v of VIEWS) $("view-" + v).hidden = v !== "chapters";
    updateTabs();
  }
  window.scrollTo({ top: 0 });
  await renderChapters();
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

function askTutorAbout(u, text, modeId = "explication") {
  if (messages.length && unite !== u) startNewConversation();
  unite = u; writeJSON(storageKey + "-unite", unite);
  buildChapterSelect(); setMode(modeId);
  showView("tutor");
  if (text) { input.value = text; autosize(); }
  input.focus();
}

let unitCache = null; // {u, data}
async function unitData(u) {
  if (unitCache && unitCache.u === u) return unitCache.data;
  const data = await chapterData(u);
  if (data) unitCache = { u, data };
  return data;
}

async function renderUnit() {
  const box = $("chaptersBox");
  setFocusMode(false);
  const ch = await unitData(openUnit);
  const back = el("button", { class: "round-btn", type: "button", "aria-label": t().back, onclick: () => { openUnit = null; renderChapters(); } }, icon("back", 20, 2.4));
  if (!ch) { fill(box, el("div", { class: "wrap page-body" }, [back, el("p", { class: "muted", text: t().chaptersUnavailable })])); return; }
  const title = cleanUnitTheme(ch.theme);
  const secs = ch.sections || [];
  const read = readSectionsSet(ch.unite);
  const p = unitProgress(ch);
  const nowIdx = secs.findIndex((s) => !read.has(s.id));
  const totalMin = secs.reduce((n, s) => n + readMinutes(s), 0);
  const isSaved = packUnits().has(ch.unite);
  const summary = lang === "rw" && ch.summary_rw ? ch.summary_rw : ch.summary_en;

  const lessonList = el("div", { class: "lessons" }, secs.map((sec, i) => {
    const state = read.has(sec.id) ? "done" : i === nowIdx ? "now" : "todo";
    const mark = el("span", { class: "mark " + state, "aria-hidden": "true" }, state === "done" ? icon("check", 18, 2.6) : state === "now" ? icon("play", 16) : document.createTextNode(String(i + 1)));
    return el("button", { class: "lesson-row", type: "button", onclick: () => openChapter(ch.unite, sec.id) }, [
      mark,
      el("span", { class: "txt" }, [el("b", { text: sec.title }),
        el("small", { text: t().pages(sec.page_start, sec.page_end) + " · " + (state === "done" ? t().done : t().readMin(readMinutes(sec))) })]),
      el("span", { class: "chev" }, icon("chevR", 18, 2.2)),
    ]);
  }));

  const cards = (ch.flashcards || []).filter((fc) => fc.q_en && fc.a_en);
  const flash = cards.length ? el("div", { class: "stack", id: "unit-quickcheck" }, [el("h2", { text: t().quickCheck }), ...cards.map((fc) =>
    el("details", { class: "card flashcard" }, [
      el("summary", { text: lang === "rw" && fc.q_rw ? fc.q_rw : fc.q_en }),
      el("p", { text: (lang === "rw" && fc.a_rw ? fc.a_rw : fc.a_en) + (fc.page ? " (p. " + fc.page + ")" : "") }),
    ]))]) : null;
  const notes = (ch.teacher_notes || []);
  const notesBox = notes.length ? el("div", { class: "stack" }, [el("h2", { text: t().teacherNotes }), ...notes.map((n) =>
    el("div", { class: "card note-card" }, [
      el("span", { class: "kind", text: n.kind === "exercise" ? t().exercise : t().note }),
      el("h3", { text: n.title }),
      renderRich(lang === "rw" && n.content_rw ? n.content_rw : n.content_en),
    ]))]) : null;

  const seq = await idb.get("sequence:" + SEQUENCE_TOPIC);
  const hasPath = (seq && seq.unite === ch.unite) || (!seq && ch.unite === 5);
  const toQuick = () => {
    if (flash) { flash.scrollIntoView({ block: "start" }); const d = flash.querySelector("details"); if (d) d.open = true; }
    else askTutorAbout(ch.unite, "", "entrainement");
  };
  const name = config.app_name || "Atelia";
  const photo = unitImg(ch.unite, title, true);
  photo.classList.add("unit-photo");
  fill(box, el("div", { class: "wrap page-body", style: "gap:16px" }, [
    el("div", { class: "top-row", style: "padding-top:0" }, [back, isSaved ? el("span", { class: "badge", text: t().savedOffline }) : null]),
    el("div", { class: "unit-head" }, [
      el("span", { class: "no", text: t().unitShort(ch.unite) }),
      el("h1", { text: title }),
      summary ? el("p", { text: firstSentence(summary) }) : null,
      el("div", { class: "chips" }, [el("span", { class: "chip green" }, [icon("file", 14, 2), el("span", { text: t().lessonsN(secs.length) })]),
        el("span", { class: "chip blue" }, [icon("time", 14, 2), el("span", { text: t().aboutMin(totalMin) })])]),
    ]),
    secs.length ? el("div", { class: "meter-row" }, [el("span", { class: "meter", role: "progressbar", "aria-valuemin": "0", "aria-valuemax": "100", "aria-valuenow": String(p.pct),
      "aria-label": t().sectionsRead(p.done, p.total) }, el("i", { style: "width:" + p.pct + "%" })), el("b", { text: p.pct + "%" })]) : null,
    photo,
    el("div", { class: "pills" }, [
      el("button", { class: "pill", type: "button", "aria-pressed": "true", text: t().lessonsTab }),
      el("button", { class: "pill", type: "button", text: t().quickCheck, onclick: toQuick }),
      hasPath ? el("button", { class: "pill", type: "button", text: t().openGuidedPath, onclick: () => showView("sequence") }) : null,
    ]),
    el("button", { class: "ask-card", type: "button", onclick: () => askTutorAbout(ch.unite, "") }, [
      el("img", { src: "/web/icons/icon-192.png", alt: "" }),
      el("span", { class: "txt" }, [el("b", { text: t().askTutorCard(name) }), el("small", { text: t().askTutorSub })]),
      icon("chevR", 18, 2.2),
    ]),
    lessonList,
    flash,
    notesBox,
  ]));
}

async function renderLesson() {
  const box = $("chaptersBox");
  const ch = await unitData(openUnit);
  const secs = ch?.sections || [];
  const idx = secs.findIndex((s) => s.id === openLesson);
  if (!ch || idx < 0) { openLesson = null; renderUnit(); return; }
  setFocusMode(true);
  const sec = secs[idx];
  writeJSON(lastLessonKey(), { u: ch.unite, sec: sec.id });
  const name = config.app_name || "Atelia";
  const st = sectionText(sec);
  const translated = st.translated;
  const norm = (x) => x.toLowerCase().replace(/[^a-z0-9]+/g, "");
  const lines = String(st.text).split("\n");
  const text = lines.length > 1 && norm(lines[0]) === norm(sec.title) ? lines.slice(1).join("\n") : st.text;
  const tools = readerTools(); tools.hidden = true;
  const aa = el("button", { class: "round-btn aa-btn", type: "button", "aria-expanded": "false", "aria-label": t().textSize, title: t().textSize,
    onclick: () => { tools.hidden = !tools.hidden; aa.setAttribute("aria-expanded", String(!tools.hidden)); } }, el("span", { text: "Aa" }));
  const goTo = (i) => { openLesson = i == null ? null : secs[i].id; window.scrollTo({ top: 0 }); renderChapters(); };
  const book = sourceName(ch.source || "REB_Physics_S6_Student_Book");
  const isLast = idx === secs.length - 1;
  fill(box,
    el("div", { class: "reader-head" }, el("div", { class: "wrap" }, [
      el("div", { class: "row" }, [
        el("button", { class: "round-btn", type: "button", "aria-label": t().backToUnit(ch.unite), onclick: () => goTo(null) }, icon("back", 20, 2.4)),
        el("span", { class: "where", text: t().lessonOf(idx + 1, secs.length) }),
        aa,
      ]),
      tools,
      el("div", { class: "reader-progress", role: "progressbar", "aria-label": t().lessonOf(idx + 1, secs.length), "aria-valuemin": "0", "aria-valuemax": String(secs.length), "aria-valuenow": String(idx + 1) },
        el("i", { style: "width:" + Math.round((idx + 1) / secs.length * 100) + "%" })),
    ])),
    el("div", { class: "wrap reader-body" }, [
      el("div", { class: "chips" }, [
        el("span", { class: "chip blue" }, [icon("book", 14, 2), el("span", { text: t().inBook(book, sec.page_start) })]),
        el("span", { class: "chip" }, [icon("time", 14, 2), el("span", { text: t().readMin(readMinutes(sec)) })]),
      ]),
      el("h1", { text: sec.title }),
      lang === "rw" && !translated ? el("p", { class: "translation-note", text: t().underReviewRw }) : null,
      el("div", { class: "reader" }, renderRich(text)),
      el("button", { class: "ask-card", type: "button", onclick: () => askTutorAbout(ch.unite, sec.title.replace(/^[\d.]+\s*/, "")) }, [
        el("img", { src: "/web/icons/icon-192.png", alt: "" }),
        el("span", { class: "txt" }, [el("b", { text: t().notClear(name) }), el("small", { text: t().notClearSub })]),
        icon("chevR", 18, 2.2),
      ]),
    ]),
    el("div", { class: "lesson-actions" }, el("div", { class: "wrap" }, [
      idx > 0 ? el("button", { class: "btn btn-soft", type: "button", onclick: () => goTo(idx - 1) }, [icon("back", 18, 2.4), el("span", { text: t().previous })]) : null,
      el("button", { class: "btn btn-green", type: "button", onclick: () => {
        const first = !readSectionsSet(ch.unite).has(sec.id);
        markSectionRead(ch.unite, sec.id);
        if (first) addPoints(5);
        goTo(isLast ? null : idx + 1);
      } }, [icon("check", 18, 2.6), el("span", { text: isLast ? t().doneLast : t().doneNext })]),
    ])),
  );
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
    el("button", { class: "round-btn", type: "button", "aria-label": t().goBack, onclick: () => showView("chapters") }, icon("back", 20, 2.4)),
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

// ---------- planning d'étude (rappels gardés sur le téléphone) ----------
const planKey = () => "atelia-plan-" + (session?.user?.username || "guest");
const planItems = () => readJSON(planKey(), []);
const savePlan = (items) => writeJSON(planKey(), items);
const pad2 = (n) => String(n).padStart(2, "0");
const isoDay = (d) => d.getFullYear() + "-" + pad2(d.getMonth() + 1) + "-" + pad2(d.getDate());
const parseDay = (s) => { const [y, m, d] = s.split("-").map(Number); return new Date(y, m - 1, d); };
const locale = () => (lang === "rw" ? "rw-RW" : "en-GB");
let planDay = isoDay(new Date());
const KIND_ICON = { read: "book", quiz: "target", tutor: "chat", other: "alarm" };
const kindLabel = (k) => ({ read: t().kindRead, quiz: t().kindQuiz, tutor: t().kindTutor, other: t().kindOther }[k] || t().kindOther);
function reminderTitle(r) {
  if (r.title) return r.title;
  return kindLabel(r.kind) + (r.unite ? " · " + t().unitShort(r.unite) : "");
}
function reminderMeta(r) {
  const parts = [];
  if (r.title) parts.push(kindLabel(r.kind));
  if (r.unite) {
    const ch = (chaptersList || themeList()).find((c) => c.unite === r.unite);
    parts.push(t().unitShort(r.unite) + (ch ? " · " + cleanUnitTheme(ch.theme) : ""));
  }
  return parts.join(" · ");
}
function openReminder(r) {
  if (r.kind === "read" && r.unite) { openChapter(r.unite); return; }
  if (r.kind === "quiz" && r.unite) { askTutorAbout(r.unite, "", "entrainement"); return; }
  if (r.kind === "tutor") { askTutorAbout(r.unite || unite, "", "entrainement"); }
}
function icsFor(r) {
  const [y, m, d] = r.date.split("-"); const [hh, mm] = r.time.split(":");
  const start = y + m + d + "T" + hh + mm + "00";
  const end = new Date(Number(y), Number(m) - 1, Number(d), Number(hh), Number(mm) + 30);
  const endS = end.getFullYear() + pad2(end.getMonth() + 1) + pad2(end.getDate()) + "T" + pad2(end.getHours()) + pad2(end.getMinutes()) + "00";
  const esc = (x) => String(x).replace(/[\\,;]/g, (c) => "\\" + c).replace(/\n/g, " ");
  return ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Atelia//Study plan//EN", "BEGIN:VEVENT",
    "UID:" + r.id + "@atelia", "DTSTAMP:" + new Date().toISOString().replace(/[-:]/g, "").slice(0, 15) + "Z",
    "DTSTART:" + start, "DTEND:" + endS, "SUMMARY:" + esc((config.app_name || "Atelia") + ": " + reminderTitle(r)),
    "BEGIN:VALARM", "TRIGGER:-PT0M", "ACTION:DISPLAY", "DESCRIPTION:" + esc(reminderTitle(r)), "END:VALARM",
    "END:VEVENT", "END:VCALENDAR"].join("\r\n");
}
function addToCalendar(r) {
  const a = el("a", { href: URL.createObjectURL(new Blob([icsFor(r)], { type: "text/calendar" })), download: "atelia-" + r.date + "-" + r.time.replace(":", "") + ".ics" });
  document.body.append(a); a.click(); a.remove();
}
function taskRow(r, rerender) {
  const box = el("div", { class: "task k-" + r.kind + (r.done ? " done" : "") }, [
    el("span", { class: "time", text: r.time }),
    el("div", { class: "box" }, [
      el("button", { class: "txt", type: "button", style: "border:0;background:none;padding:0;text-align:left;cursor:pointer;color:inherit", onclick: () => openReminder(r) }, [
        el("b", { text: reminderTitle(r) }), el("small", { text: reminderMeta(r) || kindLabel(r.kind) })]),
      el("button", { class: "more", type: "button", "aria-label": t().addToCalendar, title: t().addToCalendar, onclick: () => addToCalendar(r) }, icon("calendar", 20, 2)),
      el("button", { class: "more", type: "button", "aria-label": t().deleteReminder + ": " + reminderTitle(r), title: t().deleteReminder, onclick: () => {
        const before = planItems();
        savePlan(before.filter((x) => x.id !== r.id)); rerender();
        toast(t().reminderDeleted, { label: t().undo, run: () => { savePlan(before); rerender(); } });
      } }, icon("trash", 20, 2)),
      el("button", { class: "check", type: "button", "aria-pressed": String(!!r.done), "aria-label": (r.done ? t().reminderUndone : t().reminderDone) + ": " + reminderTitle(r),
        onclick: () => {
          const items = planItems(); const it = items.find((x) => x.id === r.id);
          if (it) { it.done = !it.done; savePlan(items); }
          rerender();
        } }, r.done ? icon("check", 16, 2.8) : null),
    ]),
  ]);
  return box;
}
function openReminderSheet() {
  const opener = document.activeElement;
  const close = () => { scrim.remove(); opener?.focus?.(); };
  let kind = "read";
  const kindPills = el("div", { class: "pills", role: "group", "aria-label": t().reminderWhat });
  const renderKinds = () => fill(kindPills, ...["read", "quiz", "tutor", "other"].map((k) => el("button", { class: "pill", type: "button", "aria-pressed": String(kind === k),
    text: kindLabel(k), onclick: () => { kind = k; renderKinds(); unitField.hidden = k === "other"; } })));
  const unitSel = el("select", { class: "input", id: "remUnit" }, (chaptersList || themeList()).map((c) => el("option", { value: String(c.unite), text: t().unitShort(c.unite) + " · " + cleanUnitTheme(c.theme) })));
  const last = readJSON(lastUnitKey(), null); if (last != null) unitSel.value = String(last);
  const unitField = el("div", { class: "field" }, [el("label", { for: "remUnit", text: t().unit }), unitSel]);
  const titleIn = el("input", { type: "text", id: "remTitle", maxlength: "80" });
  const now = new Date(); const next = new Date(now.getTime() + 3600e3);
  const dateIn = el("input", { type: "date", id: "remDate", value: planDay < isoDay(now) ? isoDay(now) : planDay, required: true });
  const timeIn = el("input", { type: "time", id: "remTime", value: pad2(next.getHours()) + ":00", required: true });
  renderKinds();
  const formEl = el("form", { class: "form" }, [
    el("h2", { id: "sheetTitle", text: t().newReminder }),
    el("div", { class: "field" }, [el("span", { style: "font-size:14px;font-weight:700", text: t().reminderWhat }), kindPills]),
    unitField,
    el("div", { class: "field" }, [el("label", { for: "remTitle", text: t().titleLabel }), titleIn]),
    el("div", { class: "two" }, [el("div", { class: "field" }, [el("label", { for: "remDate", text: t().dateLabel }), dateIn]),
      el("div", { class: "field" }, [el("label", { for: "remTime", text: t().timeLabel }), timeIn])]),
    el("div", { class: "row2" }, [el("button", { class: "btn btn-soft", type: "button", text: t().cancel, onclick: close }),
      el("button", { class: "btn btn-blue", type: "submit", text: t().saveReminder })]),
  ]);
  formEl.addEventListener("submit", (e) => {
    e.preventDefault();
    if (!dateIn.value || !timeIn.value) return;
    const items = planItems();
    items.push({ id: String(Date.now()), date: dateIn.value, time: timeIn.value, kind,
      unite: kind === "other" ? null : Number(unitSel.value), title: titleIn.value.trim(), done: false, notified: false });
    savePlan(items);
    planDay = dateIn.value;
    close();
    if ("Notification" in window && Notification.permission === "default") Notification.requestPermission().catch(() => {});
    toast(t().reminderSaved);
    if (currentView === "planner") renderPlanner(); else if (currentView === "home") renderHome();
  });
  const sheet = el("div", { class: "sheet", role: "dialog", "aria-modal": "true", "aria-labelledby": "sheetTitle" }, formEl);
  const scrim = el("div", { class: "sheet-scrim", onclick: (e) => { if (e.target === scrim) close(); } }, sheet);
  document.body.append(scrim);
  kindPills.querySelector("button")?.focus();
}
// Les rappels sonnent pendant que l'application est ouverte ; pour les avoir quand elle est fermée, l'élève
// les ajoute au calendrier du téléphone (fichier .ics, qui marche aussi sans internet).
async function checkReminders() {
  const items = planItems();
  const now = Date.now();
  let changed = false;
  for (const r of items) {
    if (r.done || r.notified) continue;
    const [h, m] = r.time.split(":").map(Number);
    const due = parseDay(r.date); due.setHours(h, m, 0, 0);
    if (due.getTime() > now || now - due.getTime() > 15 * 60e3) continue;
    r.notified = true; changed = true;
    const text = t().reminderDue(reminderTitle(r));
    toast(text);
    if ("Notification" in window && Notification.permission === "granted") {
      try {
        const reg = await navigator.serviceWorker?.getRegistration();
        if (reg) reg.showNotification(config.app_name || "Atelia", { body: text, icon: "/web/icons/icon-192.png", tag: "atelia-" + r.id });
        else new Notification(config.app_name || "Atelia", { body: text, icon: "/web/icons/icon-192.png" });
      } catch { /* notification refusée : le message dans l'application suffit */ }
    }
  }
  if (changed) savePlan(items);
}

function renderPlanner() {
  const box = $("plannerBox");
  const items = planItems();
  const sel = parseDay(planDay);
  const monday = new Date(sel); monday.setDate(sel.getDate() - ((sel.getDay() + 6) % 7));
  const days = [...Array(7)].map((_, i) => { const d = new Date(monday); d.setDate(monday.getDate() + i); return d; });
  const shift = (n) => { const d = new Date(sel); d.setDate(sel.getDate() + n); planDay = isoDay(d); renderPlanner(); };
  const week = el("div", { class: "week", role: "group", "aria-label": t().week }, days.map((d) => {
    const key = isoDay(d);
    const has = items.some((r) => r.date === key && !r.done);
    return el("button", { class: "day" + (has ? " has" : ""), type: "button", "aria-pressed": String(key === planDay),
      "aria-label": d.toLocaleDateString(locale(), { weekday: "long", day: "numeric", month: "long" }), onclick: () => { planDay = key; renderPlanner(); } }, [
      el("span", { style: "opacity:.85", text: d.toLocaleDateString(locale(), { weekday: "narrow" }) }),
      el("span", { class: "n", text: String(d.getDate()) }),
      el("span", { class: "dot" }),
    ]);
  }));
  const dayItems = items.filter((r) => r.date === planDay).sort((a, b) => a.time.localeCompare(b.time));
  fill(box,
    el("section", { class: "hero" }, [
      ...doodles([["time", "left: 16px; bottom: 14px", 22]]),
      el("div", { class: "wrap" }, [
        el("div", { class: "hero-top", style: "justify-content:space-between" }, [
          el("h1", { style: "font-size:22px", text: t().planTitle }),
          el("button", { class: "btn btn-white btn-small", type: "button", style: "color:var(--blue-ink);border-radius:999px", onclick: openReminderSheet },
            [icon("plus", 16, 2.6), el("span", { text: t().addReminder })]),
        ]),
        el("div", { class: "row-wrap", style: "justify-content:space-between;padding-top:14px" }, [
          el("button", { class: "round-btn on-blue", type: "button", "aria-label": "−7", onclick: () => shift(-7) }, icon("back", 18, 2.4)),
          el("span", { style: "font-weight:700", text: sel.toLocaleDateString(locale(), { month: "long", year: "numeric" }) }),
          el("button", { class: "round-btn on-blue", type: "button", "aria-label": "+7", onclick: () => shift(7) }, icon("chevR", 18, 2.4)),
        ]),
        week,
      ]),
    ]),
    el("div", { class: "wrap page-body", style: "gap:14px" }, [
      el("h2", { style: "margin:0;font-size:19px", text: sel.toLocaleDateString(locale(), { weekday: "long", day: "numeric", month: "long" }) }),
      dayItems.length ? el("div", { class: "list" }, dayItems.map((r) => taskRow(r, renderPlanner)))
        : el("div", { class: "empty" }, [el("span", { class: "bubble-icon" }, icon("alarm", 28, 2)), el("span", { text: t().nothingDay }),
          el("button", { class: "btn btn-blue btn-small", type: "button", onclick: openReminderSheet }, [icon("plus", 16, 2.6), el("span", { text: t().addReminder })])]),
      el("p", { class: "muted", style: "margin:6px 0 0;font-size:14px", text: t().remindersNote }),
    ]),
  );
}

// ---------- ma progression ----------
// Temps d'étude : une minute comptée quand l'application est visible et que l'élève lit ou travaille avec le tuteur.
setInterval(() => {
  if (document.visibilityState !== "visible" || !["chapters", "tutor", "sequence"].includes(currentView)) return;
  progress.minutes = (progress.minutes || 0) + 1;
  writeJSON("atelia-progress", progress);
}, 60e3);
setInterval(() => { checkReminders(); }, 30e3);

async function renderProgress() {
  const box = $("progressBox");
  await loadChapters();
  if (currentView !== "progress") return;
  const list = chaptersList || [];
  const prog = list.map((ch) => ({ ch, p: unitProgress(ch) }));
  const finished = prog.filter((x) => unitStatus(x.p) === "completed").length;
  const active = prog.filter((x) => x.p.done > 0).sort((a, b) => b.p.pct - a.p.pct || a.ch.unite - b.ch.unite);
  const tile = (ic, label, value, cls) => el("div", { class: "stat-tile " + cls }, [el("span", { class: "ic" }, icon(ic, 20, 2.2)),
    el("span", {}, [el("small", { text: label }), el("b", { text: value })])]);
  fill(box,
    el("section", { class: "hero", style: "padding-bottom:60px" }, [
      ...doodles([["book", "right: 20px; top: 16px", 34]]),
      el("div", { class: "wrap" }, el("div", { class: "hero-top" }, [
        el("button", { class: "round-btn on-blue", type: "button", "aria-label": t().goBack, onclick: () => showView("me") }, icon("back", 20, 2.4)),
        el("h1", { style: "font-size:22px", text: t().progressTitle }),
      ])),
    ]),
    el("div", { class: "wrap page-body overlap", style: "margin-top:-40px" }, [
      el("div", { class: "stats4" }, [
        tile("time", t().timeSpent, t().hours(progress.minutes || 0), "t-blue"),
        tile("book", t().unitsFinished, t().ofUnits(finished, list.length || 14), "t-green"),
        tile("chat", t().questionsAsked, String(progress.questions || 0), "t-orange"),
        tile("flame", t().daysInRowLabel, String(progress.streak || 0), "t-grey"),
      ]),
      el("h2", { style: "margin:0;font-size:19px", text: t().unitActivity }),
      active.length ? el("div", { class: "list" }, active.map(({ ch, p }) => el("button", { class: "card activity", type: "button", onclick: () => openChapter(ch.unite) }, [
        unitImg(ch.unite, ""),
        el("span", { class: "txt" }, [el("b", { text: cleanUnitTheme(ch.theme) }), el("small", { text: unitStatus(p) === "completed" ? t().finished : t().lessonsDone(p.done, p.total) })]),
        ring(p.pct, unitStatus(p) === "completed" ? "var(--green)" : "var(--blue)"),
      ]))) : el("p", { class: "muted", text: t().noActivity }),
    ]),
  );
}

// ---------- onglet « Moi » ----------
function renderLanguagePicker() {
  return el("div", { class: "card panel" }, [
    el("h2", { style: "font-size:16px", text: t().language }),
    el("div", { class: "seg", role: "group", "aria-label": t().language }, [["en", "English"], ["rw", "Ikinyarwanda"]].map(([code, label]) =>
      el("button", { type: "button", "aria-pressed": String(lang === code), text: label, onclick: () => setLang(code) }))),
  ]);
}

function renderPhotoCredits() {
  const list = el("ul", { class: "credits" }, PHOTO_CREDITS.map((c) => el("li", {}, [
    el("span", { text: t().unitShort(c.unit) + " · " }),
    el("a", { href: c.url, target: "_blank", rel: "noopener", text: c.title }),
    el("span", { class: "muted", text: " — " + c.author + " · " + c.licence }),
  ])));
  return meMore("help", t().photoCredits, t().photoCreditsLead, [list]);
}

function meRow(ic, title, sub, onclick) {
  return el("button", { class: "card me-row", type: "button", onclick }, [el("span", { class: "ic" }, icon(ic, 20, 2.2)),
    el("span", { class: "txt" }, [el("b", { text: title }), sub ? el("small", { text: sub }) : null]), el("span", { class: "chev" }, icon("chevR", 18, 2.2))]);
}
function meMore(ic, title, sub, children, onOpen) {
  const d = el("details", { class: "card me-more" }, [
    el("summary", { class: "me-row" }, [el("span", { class: "ic" }, icon(ic, 20, 2.2)),
      el("span", { class: "txt" }, [el("b", { text: title }), sub ? el("small", { text: sub }) : null]), el("span", { class: "chev" }, icon("chevR", 18, 2.2))]),
    el("div", { class: "inner" }, children),
  ]);
  if (onOpen) d.addEventListener("toggle", () => { if (d.open && !d.dataset.loaded) { d.dataset.loaded = "1"; onOpen(d.querySelector(".inner")); } });
  return d;
}

async function packPanels() {
  const packStatus = el("p", { class: "muted", role: "status", text: packMeta
    ? t().packSaved(packMeta.chapters, Math.round(packMeta.bytes / 1024), formatDate(packMeta.savedAt)) : t().packNone });
  const packPart = el("div", { class: "stack" }, [
    el("h3", { style: "margin:0;font-size:16px", text: t().offlinePack }),
    el("p", { class: "muted", style: "margin:0", text: t().packLead(Math.min(9, config.offline_chapter_count || 8)) }),
    packStatus,
    el("div", { class: "row-wrap" }, [
      el("button", { class: "btn btn-blue", type: "button", disabled: !online || (config.auth_required && !sessionValid()),
        text: packMeta ? t().updatePack : t().downloadPack, onclick: () => downloadPack(packStatus) }),
      packMeta ? el("button", { class: "btn btn-soft", type: "button", text: t().removePack, onclick: () => confirmSheet({
        title: t().removePack + " ?", body: t().packSaved(packMeta.chapters, Math.round(packMeta.bytes / 1024), formatDate(packMeta.savedAt)), ok: t().removePack,
        onOk: async () => { await idb.del("pack"); pack = null; packMeta = null; engine = null; buildChapterSelect(); renderMe(); } }) }) : null,
    ]),
  ]);
  const aiPart = el("div", { class: "stack" }, [el("h3", { style: "margin:0;font-size:16px", text: t().offlineAi }), el("p", { class: "muted", style: "margin:0", text: t().offlineAiLead })]);
  const profile = await deviceProfile();
  const rec = recommendModel(profile);
  aiPart.append(el("dl", { class: "kv" }, [
    el("dt", { text: t().memory }), el("dd", { text: typeof profile.ramGB === "number" ? "≈ " + profile.ramGB + " GB" : t().unknown }),
    el("dt", { text: t().webgpu }), el("dd", { text: profile.webgpu ? t().yes : t().no }),
  ]));
  aiPart.append(el("p", { class: "muted", style: "margin:0", text: rec ? t().recommended + " : " + QWEN_MODELS[rec].label : t().noRecommendation }));
  const loaded = loadedModel();
  const modelStatus = el("p", { role: "status", class: "muted", style: "margin:0", text: loaded ? t().modelReady(QWEN_MODELS[loaded.id].label, loaded.device) : "" });
  const meter = el("div", { class: "bar-meter", hidden: true }, el("i"));
  const fetched = readJSON("atelia-slm-downloaded", []);
  const buttons = el("div", { class: "row-wrap" });
  for (const [id, spec] of Object.entries(QWEN_MODELS)) {
    if (!spec.wasm && !profile.webgpu) continue; // le 1.5B a besoin de WebGPU
    const variant = profile.webgpu ? spec.webgpu : spec.wasm;
    const label = fetched.includes(id) ? t().loadModel(spec.label) : t().downloadModel(spec.label, variant.downloadMB);
    buttons.append(el("button", { class: id === rec ? "btn btn-blue" : "btn btn-soft", type: "button",
      disabled: !!loaded || (!online && !fetched.includes(id)) || !packMeta,
      text: label, onclick: async (e) => {
        e.currentTarget.disabled = true;
        modelStatus.textContent = t().modelLoading; meter.hidden = false;
        const files = new Map();
        const res = await loadQwenModel(id, (pr) => {
          if (pr && pr.file && typeof pr.loaded === "number" && typeof pr.total === "number" && pr.total > 0) {
            files.set(pr.file, [pr.loaded, pr.total]);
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
  add(aiPart, packMeta ? null : el("p", { class: "muted", style: "margin:0", text: t().needPackFirst }), buttons, meter, modelStatus);
  return [packPart, aiPart];
}

async function loadMyQuestions(inner) {
  inner.replaceChildren();
  if (!(sessionValid() && online)) { inner.append(el("p", { class: "muted", text: sessionValid() ? t().needOnline : t().notSignedIn })); return; }
  try {
    const r = await api("/teacher/my-questions");
    const qs = r.ok ? r.data.questions || [] : [];
    if (!qs.length) inner.append(el("p", { class: "muted", text: t().noQuestions }));
    for (const q of qs) {
      inner.append(el("div", { class: "msg", style: "padding:0" }, [
        el("div", { class: "head" }, [document.createTextNode(formatDate(q.created_at)),
          q.unite ? el("span", { class: "badge", text: t().unit + " " + q.unite }) : null,
          el("span", { class: q.status === "replied" ? "badge" : "badge warn", text: q.status === "replied" ? t().replied : t().waitingReply })]),
        el("div", { class: "q", text: q.question_sanitized }),
        q.teacher_reply ? el("div", { class: "reply" }, [el("strong", { text: t().teacherReplied + " : " }), document.createTextNode(q.teacher_reply)]) : null,
      ]));
    }
  } catch { inner.append(el("p", { class: "muted", text: t().needOnline })); }
}

async function renderMe() {
  const box = $("meBox");
  const name = config.app_name || "Atelia";
  const user = sessionValid() ? session.user : null;
  const roleName = !user ? "" : user.role === "admin" ? t().adminRole : user.role === "teacher" ? t().teacherRole : t().student;
  const list = chaptersList || [];
  const finished = list.filter((ch) => unitStatus(unitProgress(ch)) === "completed").length;
  const signOut = async () => {
    try { if (online) await api("/auth/logout", { method: "POST" }); } catch { /* hors-ligne : on efface quand même */ }
    clearSession();
    if (config.auth_required) showAuth(); else renderMe();
  };
  const howList = el("ul", { style: "margin:0;padding-left:18px;display:grid;gap:6px" }, MODE_IDS.map((id) =>
    el("li", {}, [el("b", { text: t().modes[id].label + " : " }), document.createTextNode(t().modes[id].help)])));
  fill(box,
    el("section", { class: "hero" }, [
      ...doodles([["book", "right: 20px; top: 16px", 34]]),
      el("div", { class: "wrap" }, el("div", { class: "me-id" }, [
        el("span", { class: "initial", "aria-hidden": "true", text: (user?.username || "?").slice(0, 1).toUpperCase() }),
        el("span", {}, [el("b", { text: user ? user.username : t().notSignedIn }), el("span", { text: [roleName, subjectName() + " " + levelName()].filter(Boolean).join(" · ") })]),
      ])),
    ]),
    el("div", { class: "wrap page-body", style: "gap:12px" }, [
      el("div", { class: "card me-row", style: "cursor:default" }, [el("span", { class: "ic" }, icon("book", 20, 2.2)),
        el("span", { class: "txt" }, [el("b", { text: t().subjectRow }), el("small", { text: subjectName() + " · " + levelName() })])]),
      renderLanguagePicker(),
      meRow("target", t().myProgress, t().progressSub(progress.minutes || 0, finished), () => showView("progress")),
      meMore("download", t().onThisPhone, t().onThisPhoneSub(packMeta?.chapters || 0), [el("p", { class: "muted", text: t().loading })],
        async (inner) => fill(inner, ...(await packPanels()))),
      meMore("contrast", t().display, "", [readerTools()]),
      meMore("teacher", t().myQuestions, t().teacherQuestionsSub, [el("p", { class: "muted", text: t().loading })], loadMyQuestions),
      meMore("help", t().howWorks(name), t().howWorksSub, [howList, el("p", { class: "small-print", style: "text-align:left", text: t().smallPrint(name) })]),
      renderPhotoCredits(),
      el("div", { class: "foot-links" }, [
        user ? el("span", { class: "muted", style: "font-size:14px;align-self:center", text: t().sessionEnds + " " + formatDate(session.exp) }) : el("span"),
        user ? el("button", { class: "link-btn", type: "button", text: t().signOut, onclick: signOut })
          : el("button", { class: "btn btn-blue btn-small", type: "button", text: t().signIn, onclick: () => showAuth() }),
      ]),
    ]),
  );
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
  document.title = (config.app_name || "Atelia") + " AI tutor";
  storageKey = "atelia-chat-" + (config.matiere || "default");
  unite = readJSON(storageKey + "-unite", null);
  if (unite && !themeList().some((th) => th.unite === unite)) unite = null;

  if (sessionValid() && online) {
    try { const r = await api("/auth/me"); if (r.ok) { session.user = r.data; writeJSON("atelia-session", session); } } catch { /* hors-ligne */ }
  }
  loadConvs();
  if (config.auth_required && !sessionValid()) {
    if (!online && pack) { offlineGrace = true; currentView = "home"; }
    else { currentView = "auth"; }
  }
  applyLanguage();
  if (currentView === "auth") showAuth();
  checkReminders();
}

if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
else start();
