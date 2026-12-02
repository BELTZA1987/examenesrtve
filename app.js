const DATA_URL = "data/exams.json";
const STORAGE_KEY = "rtve_exam_progress_v1";
const THEME_KEY = "rtve_exam_theme";

const EMBEDDED_EXAM_DATA = {
  version: 1,
  updatedAt: "2026-12-02",
  exams: []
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
  if (item && item.completedAt) return "completed";
