/* ============================================================
   ARCANA – app.js  |  Daily Routine To-Do App Logic
   ============================================================ */

// ── Storage helpers ──────────────────────────────────────────
const STORAGE_KEY = 'arcana_tasks_v2';
const HABIT_KEY   = 'arcana_habits_v1';

let tasks       = load(STORAGE_KEY) || seedTasks();
let habits      = load(HABIT_KEY)  || seedHabits();
let currentView = 'all';
let priorityFilter = 'all';

function load(key) {
  try { return JSON.parse(localStorage.getItem(key)); } catch { return null; }
}
function save(key, data) {
  localStorage.setItem(key, JSON.stringify(data));
}

// ── Seed data ─────────────────────────────────────────────────
function seedTasks() {
  const today = todayStr();
  return [
    { id: uid(), text: 'Morning meditation (10 min)',     cat: 'morning',  pri: 'high',   done: false, date: today, time: '06:00' },
    { id: uid(), text: 'Drink a glass of water',          cat: 'health',   pri: 'medium', done: true,  date: today, time: '06:15' },
    { id: uid(), text: 'Plan the day — review goals',     cat: 'morning',  pri: 'high',   done: false, date: today, time: '07:00' },
    { id: uid(), text: 'Exercise — 30 min jog/yoga',      cat: 'health',   pri: 'high',   done: false, date: today, time: '07:30' },
    { id: uid(), text: 'Healthy breakfast',               cat: 'health',   pri: 'medium', done: true,  date: today, time: '08:00' },
    { id: uid(), text: 'Check emails & respond',          cat: 'work',     pri: 'medium', done: false, date: today, time: '09:00' },
    { id: uid(), text: 'Deep work block — focus session', cat: 'work',     pri: 'high',   done: false, date: today, time: '09:30' },
    { id: uid(), text: 'Team stand-up meeting',           cat: 'work',     pri: 'medium', done: false, date: today, time: '11:00' },
    { id: uid(), text: 'Lunch & short walk',              cat: 'afternoon',pri: 'low',    done: false, date: today, time: '13:00' },
    { id: uid(), text: 'Review project progress',         cat: 'work',     pri: 'medium', done: false, date: today, time: '14:00' },
    { id: uid(), text: 'Read for 20 minutes',             cat: 'personal', pri: 'low',    done: false, date: today, time: '16:00' },
    { id: uid(), text: 'Evening stretch / wind down',     cat: 'evening',  pri: 'medium', done: false, date: today, time: '19:00' },
    { id: uid(), text: 'Journal — reflect on the day',   cat: 'evening',  pri: 'low',    done: false, date: today, time: '20:00' },
    { id: uid(), text: 'Limit screen time after 9 PM',   cat: 'evening',  pri: 'medium', done: false, date: today, time: '21:00' },
  ];
}

function seedHabits() {
  const days = shortDays();
  const make = (name) => ({ name, days: days.map(d => ({ d, done: Math.random() > .45 })) });
  return [make('Meditation'), make('Exercise'), make('Reading'), make('Water')];
}

// ── Utility ───────────────────────────────────────────────────
function uid() { return Math.random().toString(36).slice(2) + Date.now().toString(36); }
function todayStr() { return new Date().toISOString().slice(0, 10); }
function shortDays() {
  const d = new Date();
  return Array.from({ length: 7 }, (_, i) => {
    const dd = new Date(d);
    dd.setDate(d.getDate() - 6 + i);
    return ['Su','Mo','Tu','We','Th','Fr','Sa'][dd.getDay()];
  });
}

// ── Quotes ────────────────────────────────────────────────────
const QUOTES = [
  { q: '"The secret of getting ahead is getting started."', a: '— Mark Twain' },
  { q: '"Do one thing every day that scares you."', a: '— Eleanor Roosevelt' },
  { q: '"Small daily improvements over time lead to stunning results."', a: '— Robin Sharma' },
  { q: '"You don\'t have to be great to start, but you have to start to be great."', a: '— Zig Ziglar' },
  { q: '"Discipline is the bridge between goals and accomplishment."', a: '— Jim Rohn' },
  { q: '"An hour of planning can save you 10 hours of doing."', a: '— Dale Carnegie' },
  { q: '"Your daily choices are your life\'s autobiography."', a: '— Fawn Weaver' },
];

// ── Add Task ──────────────────────────────────────────────────
function addTask() {
  const input = document.getElementById('taskInput');
  const text  = input.value.trim();
  if (!text) { input.focus(); shakePulse(input); return; }

  const task = {
    id:   uid(),
    text,
    cat:  document.getElementById('catSelect').value,
    pri:  document.getElementById('priSelect').value,
    done: false,
    date: todayStr(),
    time: document.getElementById('timeInput').value || '',
  };

  tasks.unshift(task);
  save(STORAGE_KEY, tasks);
  input.value = '';
  input.focus();
  renderAll();
}

function shakePulse(el) {
  el.style.animation = 'none';
  el.offsetHeight; // reflow
  el.style.animation = 'shakePulse .4s ease';
  setTimeout(() => el.style.animation = '', 400);
}

// ── Toggle Complete ───────────────────────────────────────────
function toggleTask(id) {
  const t = tasks.find(t => t.id === id);
  if (!t) return;
  t.done = !t.done;
  save(STORAGE_KEY, tasks);
  renderAll();
}

// ── Delete Task ───────────────────────────────────────────────
function deleteTask(id) {
  const card = document.querySelector(`[data-id="${id}"]`);
  if (card) {
    card.style.transition = 'all .25s ease';
    card.style.opacity = '0';
    card.style.transform = 'translateX(20px)';
    setTimeout(() => {
      tasks = tasks.filter(t => t.id !== id);
      save(STORAGE_KEY, tasks);
      renderAll();
    }, 250);
  }
}

// ── Edit Task (inline) ────────────────────────────────────────
function editTask(id) {
  const t = tasks.find(t => t.id === id);
  if (!t) return;
  const newText = prompt('Edit task:', t.text);
  if (newText && newText.trim()) {
    t.text = newText.trim();
    save(STORAGE_KEY, tasks);
    renderAll();
  }
}

// ── Filter ────────────────────────────────────────────────────
function filterView(view) {
  currentView = view;
  // update sidebar active
  document.querySelectorAll('.nav-item').forEach(n => n.classList.remove('active'));
  const nav = document.getElementById('nav-' + view);
  if (nav) nav.classList.add('active');
  renderAll();
}

function setPriorityFilter(pri, btn) {
  priorityFilter = pri;
  document.querySelectorAll('.filter-pills .pill').forEach(p => p.classList.remove('active'));
  btn.classList.add('active');
  renderTaskList();
}

function getViewTasks() {
  const today = todayStr();
  switch (currentView) {
    case 'today':     return tasks.filter(t => t.date === today && !t.done);
    case 'completed': return tasks.filter(t => t.done);
    case 'all':       return [...tasks];
    default:          return tasks.filter(t => t.cat === currentView);
  }
}

// ── Render ────────────────────────────────────────────────────
function renderAll() {
  renderStats();
  renderTaskList();
  renderProgress();
  renderBadges();
  updateViewMeta();
}

const VIEW_META = {
  all:       { title: 'All Tasks',       sub: 'Everything in one place' },
  today:     { title: "Today's Tasks",   sub: 'Focus on what matters today' },
  completed: { title: 'Completed Tasks', sub: 'Great work! Keep it up' },
  morning:   { title: 'Morning Routine', sub: 'Start your day right' },
  afternoon: { title: 'Afternoon Tasks', sub: 'Power through the midday' },
  evening:   { title: 'Evening Routine', sub: 'Wind down and reflect' },
  health:    { title: 'Health & Wellness', sub: 'Your body, your priority' },
  work:      { title: 'Work Tasks',      sub: 'Stay productive and focused' },
  personal:  { title: 'Personal Tasks',  sub: 'Your goals, your growth' },
};

function updateViewMeta() {
  const m = VIEW_META[currentView] || VIEW_META.all;
  document.getElementById('viewTitle').textContent    = m.title;
  document.getElementById('viewSubtitle').textContent = m.sub;
  document.getElementById('listTitle').textContent    = m.title;
}

function renderStats() {
  const today = todayStr();
  const total  = tasks.length;
  const done   = tasks.filter(t => t.done).length;
  const left   = total - done;
  const high   = tasks.filter(t => t.pri === 'high' && !t.done).length;
  document.getElementById('statTotal').textContent = total;
  document.getElementById('statDone').textContent  = done;
  document.getElementById('statLeft').textContent  = left;
  document.getElementById('statHigh').textContent  = high;
}

function renderBadges() {
  const today = todayStr();
  const sets = {
    all:       tasks.filter(t => !t.done).length,
    today:     tasks.filter(t => t.date === today && !t.done).length,
    completed: tasks.filter(t => t.done).length,
  };
  Object.entries(sets).forEach(([k, v]) => {
    const el = document.getElementById('badge-' + k);
    if (el) el.textContent = v;
  });
}

function renderProgress() {
  const today = todayStr();
  const todayTasks = tasks.filter(t => t.date === today);
  const pct = todayTasks.length
    ? Math.round((todayTasks.filter(t => t.done).length / todayTasks.length) * 100)
    : 0;
  document.getElementById('progressFill').style.width  = pct + '%';
  document.getElementById('progressLabel').textContent = pct + '%';
}

const CAT_EMOJI = {
  morning: '🌅', afternoon: '☀️', evening: '🌙',
  health: '❤️', work: '💼', personal: '👤'
};

function renderTaskList() {
  const container = document.getElementById('taskList');
  let filtered = getViewTasks();
  if (priorityFilter !== 'all') filtered = filtered.filter(t => t.pri === priorityFilter);

  // sort: not done first, then by time
  filtered.sort((a, b) => {
    if (a.done !== b.done) return a.done ? 1 : -1;
    return (a.time || '').localeCompare(b.time || '');
  });

  if (!filtered.length) {
    container.innerHTML = `
      <div class="empty-state">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
          <rect x="3" y="3" width="18" height="18" rx="3"/>
          <path d="M9 12l2 2 4-4"/>
        </svg>
        <h3>No tasks here</h3>
        <p>Add a new task above to get started!</p>
      </div>`;
    return;
  }

  container.innerHTML = filtered.map(t => taskHTML(t)).join('');
}

function taskHTML(t) {
  const priClass = { high: 'p-high', medium: 'p-medium', low: 'p-low' }[t.pri] || '';
  const catClass = 'cat-' + t.cat;
  return `
    <div class="task-card ${priClass} ${t.done ? 'completed' : ''}" data-id="${t.id}">
      <button class="task-cb ${t.done ? 'checked' : ''}" onclick="toggleTask('${t.id}')" aria-label="Toggle task">
        <svg viewBox="0 0 12 10" fill="none" stroke="white" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
          <polyline points="1 5 4.5 9 11 1"/>
        </svg>
      </button>
      <div class="task-body">
        <div class="task-text">${escapeHTML(t.text)}</div>
        <div class="task-meta">
          <div class="priority-dot"></div>
          <span class="task-category ${catClass}">${CAT_EMOJI[t.cat] || ''} ${t.cat}</span>
          ${t.time ? `<span class="task-time">⏰ ${formatTime(t.time)}</span>` : ''}
          <span class="task-time">${t.pri} priority</span>
        </div>
      </div>
      <div class="task-actions">
        <button class="icon-btn" onclick="editTask('${t.id}')" title="Edit" aria-label="Edit task">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M11 4H4a2 2 0 00-2 2v14a2 2 0 002 2h14a2 2 0 002-2v-7"/><path d="M18.5 2.5a2.121 2.121 0 013 3L12 15l-4 1 1-4 9.5-9.5z"/></svg>
        </button>
        <button class="icon-btn delete" onclick="deleteTask('${t.id}')" title="Delete" aria-label="Delete task">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 01-2 2H8a2 2 0 01-2-2L5 6"/><path d="M10 11v6M14 11v6"/><path d="M9 6V4a1 1 0 011-1h4a1 1 0 011 1v2"/></svg>
        </button>
      </div>
    </div>`;
}

function escapeHTML(str) {
  return str.replace(/[&<>"']/g, m => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));
}

function formatTime(t) {
  if (!t) return '';
  const [h, m] = t.split(':').map(Number);
  const ampm = h < 12 ? 'AM' : 'PM';
  return `${h % 12 || 12}:${String(m).padStart(2,'0')} ${ampm}`;
}

// ── Sidebar toggle (mobile) ───────────────────────────────────
function toggleSidebar() {
  document.getElementById('sidebar').classList.toggle('open');
}

// ── Mini Calendar ─────────────────────────────────────────────
function renderCalendar() {
  const now   = new Date();
  const year  = now.getFullYear();
  const month = now.getMonth();
  const day   = now.getDate();
  const dayNames = ['Su','Mo','Tu','We','Th','Fr','Sa'];
  const months   = ['January','February','March','April','May','June','July','August','September','October','November','December'];

  document.getElementById('calTitle').textContent = `${months[month]} ${year}`;

  const first = new Date(year, month, 1).getDay();
  const days  = new Date(year, month + 1, 0).getDate();

  let html = dayNames.map(d => `<div class="cal-day cal-header">${d}</div>`).join('');

  for (let i = 0; i < first; i++) html += `<div class="cal-day"></div>`;
  for (let d = 1; d <= days; d++) {
    const dateStr = `${year}-${String(month+1).padStart(2,'0')}-${String(d).padStart(2,'0')}`;
    const hasTasks = tasks.some(t => t.date === dateStr);
    const isToday  = d === day;
    const dow = (first + d - 1) % 7;
    const weekend = dow === 0 || dow === 6;
    html += `<div class="cal-day${isToday?' today':''}${weekend&&!isToday?' weekend':''}${hasTasks&&!isToday?' has-task':''}">${d}</div>`;
  }
  document.getElementById('calGrid').innerHTML = html;
}

// ── Habit Tracker ─────────────────────────────────────────────
function renderHabits() {
  const days = shortDays();
  const container = document.getElementById('habitList');
  container.innerHTML = habits.map((h, hi) => `
    <div class="habit-row">
      <span class="habit-name">${h.name}</span>
      <div class="habit-dots">
        ${h.days.map((day, di) => `
          <div class="habit-dot ${day.done ? 'done' : ''}"
               title="${day.d}"
               onclick="toggleHabit(${hi},${di})">${day.d[0]}</div>
        `).join('')}
      </div>
    </div>`).join('');
}

function toggleHabit(hi, di) {
  habits[hi].days[di].done = !habits[hi].days[di].done;
  save(HABIT_KEY, habits);
  renderHabits();
}

// ── Quote rotation ────────────────────────────────────────────
function rotateQuote() {
  const q = QUOTES[Math.floor(Math.random() * QUOTES.length)];
  const el = document.getElementById('quoteText');
  const au = document.getElementById('quoteAuthor');
  el.style.opacity = '0';
  au.style.opacity = '0';
  setTimeout(() => {
    el.textContent = q.q;
    au.textContent = q.a;
    el.style.transition = 'opacity .5s';
    au.style.transition = 'opacity .5s';
    el.style.opacity = '1';
    au.style.opacity = '1';
  }, 300);
}

// ── Shake animation ───────────────────────────────────────────
const styleShake = document.createElement('style');
styleShake.textContent = `
  @keyframes shakePulse {
    0%,100% { transform:translateX(0); }
    20%      { transform:translateX(-6px); }
    40%      { transform:translateX(6px); }
    60%      { transform:translateX(-4px); }
    80%      { transform:translateX(4px); }
  }
`;
document.head.appendChild(styleShake);

// ── Init ──────────────────────────────────────────────────────
function init() {
  // Set current time as default
  const now = new Date();
  const hh  = String(now.getHours()).padStart(2,'0');
  const mm  = String(now.getMinutes()).padStart(2,'0');
  document.getElementById('timeInput').value = `${hh}:${mm}`;

  renderAll();
  renderCalendar();
  renderHabits();

  // Cycle quotes every 20s
  const qi = QUOTES.findIndex(q => q.a.includes('Twain'));
  document.getElementById('quoteText').textContent  = QUOTES[qi >= 0 ? qi : 0].q;
  document.getElementById('quoteAuthor').textContent = QUOTES[qi >= 0 ? qi : 0].a;
  setInterval(rotateQuote, 20000);

  // Show menu toggle on mobile
  if (window.innerWidth <= 800) {
    document.getElementById('menuToggle').style.display = 'inline-flex';
  }
}

document.addEventListener('DOMContentLoaded', init);
