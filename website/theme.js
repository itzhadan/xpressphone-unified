(() => {
  const key = 'xpressphone-theme';
  const root = document.documentElement;
  const sun = '<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.4 1.4m11.2 11.2L19 19M5 19l1.4-1.4M17.6 6.4 19 5"/>';
  const moon = '<path d="M20.8 15A9 9 0 0 1 9 3.2 9 9 0 1 0 20.8 15Z"/>';
  root.dataset.xpTheme = 'light';
  try {
    if (localStorage.getItem(key) === 'dark') root.dataset.xpTheme = 'dark';
  } catch {}

  document.addEventListener('DOMContentLoaded', () => {
    const header = document.querySelector('.hdr-in, header.top .head, header#hdr > div:last-child') || document.querySelector('header');
    if (!header) return;
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'xp-theme-toggle';
    const update = () => {
      const light = root.dataset.xpTheme === 'light';
      const label = light ? 'מעבר למצב כהה' : 'מעבר למצב בהיר';
      button.setAttribute('aria-label', label);
      button.title = label;
      button.innerHTML = '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">' + (light ? moon : sun) + '</svg>';
    };
    button.addEventListener('click', () => {
      root.dataset.xpTheme = root.dataset.xpTheme === 'light' ? 'dark' : 'light';
      try { localStorage.setItem(key, root.dataset.xpTheme); } catch {}
      update();
    });
    update();
    const nav = header.querySelector('.mainnav');
    header.insertBefore(button, nav && nav.parentNode === header ? nav : null);
  });
})();
