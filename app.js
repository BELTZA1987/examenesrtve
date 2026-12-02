const DATA_URL = "data/exams.json";
const STORAGE_KEY = "rtve_exam_progress_v1";
const THEME_KEY = "rtve_exam_theme";

const EMBEDDED_EXAM_DATA = {
  version: 1,
  updatedAt: "2026-07-23",
  exams: [
    {
      id: "001",
      title: "Examen 001",
      date: "2026-07-23",
      level: "Alto",
      timeMinutes: 25,
      blocks: ["Vídeo digital", "Audio", "Avid", "EVS", "Broadcast"],
      questions: []
    }
  ]
};

let exams = [];
let currentExam = null;
let progress = loadProgress();
let currentFilter = "new";
let toastTimer = null;

const dashboardView = document.getElementById("dashboardView");
const examView = document.getElementById("examView");
const examList = document.getElementById("examList");
const sectionHint = document.getElementById("sectionHint");
const stats = document.getElementById("stats");
const quizForm = document.getElementById("quizForm");
const resultPanel = document.getElementById("resultPanel");
const toastEl = document.getElementById("toast");

initTheme();
registerServiceWorker();

function initTheme() {
  const savedTheme = localStorage.getItem(THEME_KEY);
  const prefersDark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
  const activeTheme = savedTheme || (prefersDark ? "dark" : "light");
  document.documentElement.setAttribute("data-theme", activeTheme);
}

function toggleTheme() {
  const current = document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
  const next = current === "dark" ? "light" : "dark";
  document.documentElement.setAttribute("data-theme", next);
  localStorage.setItem(THEME_KEY, next);
  showToast(next === "dark" ? "Modo oscuro activado" : "Modo claro activado");
}

function registerServiceWorker() {
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("./sw.js").catch(() => {});
  }
}

function showToast(message) {
  if (!toastEl) return;
  toastEl.textContent = message;
  toastEl.classList.remove("hidden");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    toastEl.classList.add("hidden");
  }, 2600);
}

function loadProgress() {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY)) || {};
  } catch {
    return {};
  }
}

function saveProgress() {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(progress));
}

function isLegacyExam(exam) {
  if (exam.legacy === true) return true;
  if (typeof exam.generation === "number" && exam.generation >= 2) return false;
  return String(exam.date || "") < "2026-12-02";
}

function getStatus(exam) {
  const item = progress[exam.id];
  if (item?.completedAt) return "completed";
  if (item?.answers?.some(value => value !== null && value !== undefined)) return "in-progress";
  return "pending";
}

function statusLabel(status) {
  return {
    completed: "Completado",
    "in-progress": "En curso",
    pending: "Pendiente"
  }[status];
}

async function loadExams(force = false) {
  let data = EMBEDDED_EXAM_DATA;

  try {
    const url = force ? `${DATA_URL}?t=${Date.now()}` : DATA_URL;
    const response = await fetch(url, { cache: force ? "no-store" : "no-cache" });
    if (response.ok) {
      const remoteData = await response.json();
      if (remoteData && Array.isArray(remoteData.exams) && remoteData.exams.length) {
        data = remoteData;
      }
    }
  } catch (error) {
    console.warn("No se pudo cargar data/exams.json; se usa respaldo local.", error);
  }

  exams = [...data.exams]
    .filter(exam => Array.isArray(exam.questions) && exam.questions.length > 0)
    .sort((a, b) => b.id.localeCompare(a.id));

  renderDashboard();
}

function getFilteredBuckets() {
  const newPending = exams.filter(exam => !isLegacyExam(exam) && getStatus(exam) !== "completed");
  const completed = exams.filter(exam => getStatus(exam) === "completed");
  const legacy = exams.filter(exam => isLegacyExam(exam) && getStatus(exam) !== "completed");
  return { newPending, completed, legacy };
}

function renderStats() {
  const { newPending, completed, legacy } = getFilteredBuckets();

  const average = completed.length
    ? (completed.reduce((sum, exam) => sum + (progress[exam.id]?.score || 0), 0) / completed.length).toFixed(1)
    : "—";
  const best = completed.length
    ? Math.max(...completed.map(exam => progress[exam.id]?.score || 0))
    : "—";

  stats.innerHTML = `
    <article class="stat-card">
      <span class="stat-label">Nuevos por hacer</span>
      <strong class="stat-value accent-blue">${newPending.length}</strong>
    </article>
    <article class="stat-card">
      <span class="stat-label">Completados</span>
      <strong class="stat-value accent-green">${completed.length}</strong>
    </article>
    <article class="stat-card">
      <span class="stat-label">Nota media</span>
      <strong class="stat-value">${average}${completed.length ? "/20" : ""}</strong>
    </article>
    <article class="stat-card">
      <span class="stat-label">Mejor marca</span>
      <strong class="stat-value">${best}${completed.length ? "/20" : ""}</strong>
    </article>
  `;

  const countNew = document.getElementById("countNew");
  const countCompleted = document.getElementById("countCompleted");
  const countLegacy = document.getElementById("countLegacy");
  if (countNew) countNew.textContent = newPending.length;
  if (countCompleted) countCompleted.textContent = completed.length;
  if (countLegacy) countLegacy.textContent = legacy.length;
}

function setActiveTab(filter) {
  currentFilter = filter;
  document.querySelectorAll(".tab").forEach(button => {
    const isActive = button.dataset.filter === filter;
    button.classList.toggle("active", isActive);
    button.setAttribute("aria-selected", String(isActive));
  });
  renderDashboard();
}

function renderDashboard() {
  renderStats();
  const { newPending, completed, legacy } = getFilteredBuckets();

  const hints = {
    new: "Exámenes del nuevo formato oficial pendientes de realizar. Al corregir uno pasará automáticamente a Completados.",
    completed: "Historial de todos los exámenes que ya has corregido y puntuado.",
    legacy: "Exámenes de la primera versión archivados aparte para no mezclarlos con los nuevos simulacros."
  };
  if (sectionHint) sectionHint.textContent = hints[currentFilter] || "";

  const filtered = currentFilter === "new"
    ? newPending
    : currentFilter === "completed"
      ? completed
      : legacy;

  if (!filtered.length) {
    const emptyMessages = {
      new: {
        icon: "✓",
        title: "¡Estás al día!",
        desc: "No tienes
