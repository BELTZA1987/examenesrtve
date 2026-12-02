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
  if (item && Array.isArray(item.answers) && item.answers.some(v => v !== null && v !== undefined)) {
    return "in-progress";
  }
  return "pending";
}

function statusLabel(status) {
  const labels = {
    completed: "Completado",
    "in-progress": "En curso",
    pending: "Pendiente"
  };
  return labels[status] || "Pendiente";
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
    console.warn("No se pudo cargar data/exams.json:", error);
  }

  exams = [...data.exams]
    .filter(exam => Array.isArray(exam.questions) && exam.questions.length > 0)
    .sort((a, b) => String(b.id).localeCompare(String(a.id)));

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
    ? (completed.reduce((sum, exam) => sum + ((progress[exam.id] && progress[exam.id].score) || 0), 0) / completed.length).toFixed(1)
    : "-";
  const best = completed.length
    ? Math.max(...completed.map(exam => (progress[exam.id] && progress[exam.id].score) || 0))
    : "-";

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
    new: "Exámenes nuevos pendientes de realizar. Al corregir uno pasará automáticamente a Completados.",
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
        title: "Estás al día",
        desc: "No tienes exámenes nuevos pendientes. Pulsa el botón de actualizar para comprobar si hay nuevos."
      },
      completed: {
        title: "Aún no hay exámenes completados",
        desc: "En cuanto corrijas un examen se moverá automáticamente a esta pestaña con tu nota."
      },
      legacy: {
        title: "No quedan exámenes antiguos pendientes",
        desc: "Si completaste algún examen antiguo, lo encontrarás guardado en la pestaña Completados."
      }
    };
    const msg = emptyMessages[currentFilter] || emptyMessages.new;
    examList.innerHTML = `
      <div class="empty">
        <h3>${msg.title}</h3>
        <p>${msg.desc}</p>
      </div>
    `;
    return;
  }

  examList.innerHTML = filtered.map(exam => {
    const status = getStatus(exam);
    const legacyFlag = isLegacyExam(exam);
    const item = progress[exam.id];
    const answeredCount = item && Array.isArray(item.answers)
      ? item.answers.filter(v => v !== null && v !== undefined).length
      : 0;
    const score = item && item.completedAt
      ? `${item.score}/${exam.questions.length}`
      : status === "in-progress"
        ? `${answeredCount}/${exam.questions.length}`
        : "-";
    const scoreCaption = item && item.completedAt
      ? "Nota final"
      : status === "in-progress"
        ? "Respondidas"
        : "Sin empezar";
    const action = status === "completed"
      ? "Ver / Repetir"
      : status === "in-progress"
        ? "Continuar examen"
        : "Empezar examen";

    const legacyClass = legacyFlag && status !== "completed" ? "legacy-card" : "";
    const legacyBadge = legacyFlag ? `<span class="status-pill legacy-badge">Antiguo</span>` : "";
    const clearBtn = item && item.completedAt
      ? `<button class="clear-result" type="button" data-clear="${exam.id}">Restablecer</button>`
      : "";
    const blocksHtml = (exam.blocks || [])
      .map(block => `<span class="tag">${escapeHtml(block)}</span>`)
      .join("");

    return `
      <article class="exam-card ${status} ${legacyClass}">
        <div>
          <div class="exam-title-row">
            <h2 class="exam-title">${escapeHtml(exam.title)}</h2>
            <span class="status-pill ${status}">${statusLabel(status)}</span>
            ${legacyBadge}
          </div>
          <div class="exam-meta">${formatDate(exam.date)} · Nivel ${escapeHtml(exam.level)} · ${exam.timeMinutes} min · ${exam.questions.length} preguntas</div>
          <div class="tags">${blocksHtml}</div>
          <div class="card-actions">
            <button class="open-button" type="button" data-open="${exam.id}">${action}</button>
            ${clearBtn}
          </div>
        </div>
        <div class="score-box">
          <div class="score-number">${score}</div>
          <div class="score-caption">${scoreCaption}</div>
        </div>
      </article>
    `;
  }).join("");

  document.querySelectorAll("[data-open]").forEach(button => {
    button.addEventListener("click", () => openExam(button.dataset.open));
  });
  document.querySelectorAll("[data-clear]").forEach(button => {
    button.addEventListener("click", () => clearResult(button.dataset.clear));
  });
}

function updateProgressCounter() {
  if (!currentExam) return;
  const saved = progress[currentExam.id];
  const total = currentExam.questions.length;
  const count = saved && Array.isArray(saved.answers)
    ? saved.answers.filter(v => v !== null && v !== undefined).length
    : 0;
  const pct = total ? Math.round((count / total) * 100) : 0;

  const counterEl = document.getElementById("answeredCounter");
  const fillEl = document.getElementById("answeredFill");
  if (counterEl) counterEl.textContent = `${count} / ${total} respondidas`;
  if (fillEl) fillEl.style.width = `${pct}%`;
}

function openExam(id) {
  currentExam = exams.find(exam => exam.id === id);
  if (!currentExam) return;

  dashboardView.classList.add("hidden");
  examView.classList.remove("hidden");
  resultPanel.classList.add("hidden");

  const saved = progress[id] || { answers: Array(currentExam.questions.length).fill(null) };
  if (!Array.isArray(saved.answers) || saved.answers.length !== currentExam.questions.length) {
    saved.answers = Array(currentExam.questions.length).fill(null);
  }
  progress[id] = saved;
  saveProgress();

  const badgeHtml = isLegacyExam(currentExam)
    ? `<span class="status-pill legacy-badge">Examen antiguo</span>`
    : `<span class="status-pill pending">Formato RTVE</span>`;
  const blocksHtml = (currentExam.blocks || [])
    .map(block => `<span class="tag">${escapeHtml(block)}</span>`)
    .join("");

  document.getElementById("examHeader").innerHTML = `
    <div class="exam-hero">
      <div class="exam-title-row">
        <h2>${escapeHtml(currentExam.title)}</h2>
        ${badgeHtml}
      </div>
      <div class="exam-meta">${formatDate(currentExam.date)} · Nivel ${escapeHtml(currentExam.level)} · Tiempo orientativo: ${currentExam.timeMinutes} minutos</div>
      <div class="tags">${blocksHtml}</div>
    </div>
  `;

  quizForm.innerHTML = currentExam.questions.map((question, index) => {
    const categoryHtml = question.category
      ? `<span class="question-category">${escapeHtml(question.category)}</span>`
      : "";
    const optionsHtml = question.options.map((option, optionIndex) => {
      const checkedAttr = saved.answers[index] === optionIndex ? "checked" : "";
      return `
        <label class="option" data-option="${optionIndex}">
          <input type="radio" name="q${index}" value="${optionIndex}" ${checkedAttr}>
          <span class="option-letter">${letter(optionIndex)}</span>
          <span class="option-text">${escapeHtml(option)}</span>
        </label>
      `;
    }).join("");

    return `
      <section class="question" data-question="${index}">
        <div class="question-top">
          <span class="question-number">Pregunta ${index + 1}</span>
          ${categoryHtml}
        </div>
        <h3>${escapeHtml(question.prompt)}</h3>
        <div class="options-list">${optionsHtml}</div>
        <div class="feedback"></div>
      </section>
    `;
  }).join("");

  updateProgressCounter();

  if (saved.completedAt) {
    renderGradingVisuals(saved);
  }

  quizForm.querySelectorAll("input[type=radio]").forEach(input => {
    input.addEventListener("change", event => {
      const questionIndex = Number(event.target.name.substring(1));
      progress[currentExam.id].answers[questionIndex] = Number(event.target.value);
      updateProgressCounter();
      saveProgress();
    });
  });

  window.scrollTo({ top: 0, behavior: "smooth" });
}

function renderGradingVisuals(saved) {
  let score = 0;
  let answered = 0;

  currentExam.questions.forEach((question, index) => {
    const section = quizForm.querySelector(`[data-question="${index}"]`);
    const feedback = section.querySelector(".feedback");
    const optionLabels = section.querySelectorAll(".option");
    const answer = saved.answers[index];

    section.classList.remove("correct", "incorrect", "unanswered");
    optionLabels.forEach(opt => opt.classList.remove("is-correct-answer", "is-wrong-choice"));
    feedback.className = "feedback show";

    const correctLabel = section.querySelector(`[data-option="${question.correctIndex}"]`);
    if (correctLabel) correctLabel.classList.add("is-correct-answer");

    if (answer === null || answer === undefined) {
      section.classList.add("unanswered");
      feedback.classList.add("unanswered");
      feedback.innerHTML = `<strong>En blanco.</strong> Respuesta correcta: <strong>${letter(question.correctIndex)}</strong>. ${escapeHtml(question.explanation)}`;
      return;
    }

    answered += 1;
    if (answer === question.correctIndex) {
      score += 1;
      section.classList.add("correct");
      feedback.classList.add("correct");
      feedback.innerHTML = `<strong>Correcta.</strong> ${escapeHtml(question.explanation)}`;
    } else {
      const chosenLabel = section.querySelector(`[data-option="${answer}"]`);
      if (chosenLabel) chosenLabel.classList.add("is-wrong-choice");
      section.classList.add("incorrect");
      feedback.classList.add("incorrect");
      feedback.innerHTML = `<strong>Incorrecta.</strong> La opción correcta es la <strong>${letter(question.correctIndex)}</strong>.<br>${escapeHtml(question.explanation)}`;
    }
  });

  const percentage = Math.round((score / currentExam.questions.length) * 100);
  const message = score >= 16 ? "Nivel excelente de oposición."
    : score >= 13 ? "Buen nivel técnico."
    : score >= 10 ? "Aprobado justo; repasa los fallos marcados abajo."
    : "Conviene reforzar este bloque temático.";

  resultPanel.innerHTML = `
    <div class="result-top">
      <div>
        <div class="result-score">${score} / ${currentExam.questions.length}</div>
        <strong>${percentage}% de acierto · ${message}</strong>
      </div>
      <span class="result-moved-badge">Movido a Completados</span>
    </div>
    <p>Has respondido ${answered} de ${currentExam.questions.length} preguntas. Revisa las explicaciones debajo o vuelve al panel de exámenes pendientes.</p>
    <div class="result-actions">
      <button type="button" class="primary-button" id="goPendingBtn">Ir a exámenes nuevos pendientes</button>
      <button type="button" class="secondary-button" id="goCompletedBtn">Ver pestaña Completados</button>
    </div>
  `;
  resultPanel.classList.remove("hidden");

  document.getElementById("goPendingBtn").addEventListener("click", () => {
    setActiveTab("new");
    backToDashboard();
  });
  document.getElementById("goCompletedBtn").addEventListener("click", () => {
    setActiveTab("completed");
    backToDashboard();
  });

  return score;
}

function gradeCurrentExam() {
  if (!currentExam) return;
  const saved = progress[currentExam.id];
  const score = renderGradingVisuals(saved);

  saved.score = score;
  saved.completedAt = new Date().toISOString();
  saveProgress();

  showToast("Examen corregido y archivado en Completados");
  resultPanel.scrollIntoView({ behavior: "smooth", block: "start" });
}

function resetCurrentExam() {
  if (!currentExam) return;
  if (!confirm("¿Quieres borrar tus respuestas de este examen para repetirlo desde cero?")) return;
  progress[currentExam.id] = { answers: Array(currentExam.questions.length).fill(null) };
  saveProgress();
  openExam(currentExam.id);
  showToast("Respuestas borradas");
}

function clearResult(id) {
  const exam = exams.find(item => item.id === id);
  if (!exam) return;
  if (!confirm(`¿Restablecer ${exam.title}? Volverá a aparecer como pendiente.`)) return;
  progress[id] = { answers: Array(exam.questions.length).fill(null) };
  saveProgress();
  renderDashboard();
  showToast("Examen devuelto a pendientes");
}

function backToDashboard() {
  currentExam = null;
  examView.classList.add("hidden");
  dashboardView.classList.remove("hidden");
  renderDashboard();
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function formatDate(value) {
  try {
    return new Intl.DateTimeFormat("es-ES", { day: "2-digit", month: "short", year: "numeric" })
      .format(new Date(`${value}T12:00:00`));
  } catch {
    return value;
  }
}

function letter(index) {
  return String.fromCharCode(65 + index);
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

document.querySelectorAll(".tab").forEach(button => {
  button.addEventListener("click", () => setActiveTab(button.dataset.filter));
});

const themeBtn = document.getElementById("themeButton");
if (themeBtn) themeBtn.addEventListener("click", toggleTheme);

document.getElementById("backButton").addEventListener("click", backToDashboard);
document.getElementById("gradeButton").addEventListener("click", gradeCurrentExam);
document.getElementById("resetExamButton").addEventListener("click", resetCurrentExam);
document.getElementById("refreshButton").addEventListener("click", async () => {
  try {
    await loadExams(true);
    showToast("Lista de exámenes actualizada");
  } catch (error) {
    showToast("Error al actualizar");
  }
});

loadExams().catch(error => {
  examList.innerHTML = `<div class="empty"><h3>Error</h3><p>${escapeHtml(error.message)}</p></div>`;
});
