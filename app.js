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
let currentFilter = "new"; // Al entrar muestra directamente los nuevos sin hacer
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
  document.documentElement.setAttribute
