import './styles.css';

// Theme toggle
const themeToggle = document.getElementById('theme-toggle');
if (themeToggle) {
  themeToggle.addEventListener('click', () => {
    document.body.classList.toggle('dark');
    const isDark = document.body.classList.contains('dark');
    themeToggle.textContent = isDark ? '☀️' : '🌙';
    localStorage.setItem('theme', isDark ? 'dark' : 'light');
  });
  // Initialize theme from localStorage
  const saved = localStorage.getItem('theme');
  if (saved === 'dark') {
    document.body.classList.add('dark');
    themeToggle.textContent = '☀️';
  }
}

// Fetch status from backend via preload API
async function loadStatus() {
  const statusText = document.getElementById('status-text');
  if (!statusText) return;
  try {
    const data = await window.api.fetchStatus();
    // Assuming backend returns an object with a "message" or similar
    statusText.textContent = data.message || JSON.stringify(data);
  } catch (e) {
    statusText.textContent = 'Erreur de connexion au serveur';
    console.error(e);
  }
}

window.addEventListener('DOMContentLoaded', () => {
  loadStatus();
});
