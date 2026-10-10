// פתיח האפליקציה (סגנון "הבזק אור"): הלוגו עולה מהחושך, פס אור מבריק עובר עליו,
// זוהר עדין נדלק מאחוריו ובסוף "Xpressphone INC". לחיצה בכל מקום מדלגת.
export function playIntro() {
  return new Promise((done) => {
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) { done(); return; }
    const el = document.createElement('div');
    el.id = 'intro';
    el.innerHTML = `
      <div class="in-stage">
        <div class="in-glow"></div>
        <div class="in-logo"><img src="img/logo-badge.png" alt=""><span class="in-shine"></span></div>
        <div class="in-name">Xpressphone <b>INC</b></div>
        <i class="in-line"></i>
      </div>
      <button class="in-skip" type="button">דלג</button>`;
    document.body.appendChild(el);
    let finished = false;
    const finish = () => {
      if (finished) return; finished = true;
      el.classList.add('out');
      setTimeout(() => el.remove(), 520);
      done();
    };
    requestAnimationFrame(() => el.classList.add('go'));
    el.addEventListener('click', finish);
    setTimeout(finish, 4000);
  });
}
