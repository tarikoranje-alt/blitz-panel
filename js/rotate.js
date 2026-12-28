// Tuvale yapay sürükleme olayları göndererek modeli yavaşça döndürür (360°).
window.BPRot = window.BPRot || (() => {
  let id = 0, x = 0, down = false;
  const cv = () => document.getElementById('canvas');
  function ev(type, cx, cy, buttons) {
    const c = cv(); if (!c) return;
    const r = c.getBoundingClientRect();
    const o = { bubbles: true, cancelable: true, view: window, clientX: r.left + cx, clientY: r.top + cy,
                screenX: r.left + cx, screenY: r.top + cy, button: 0, buttons, pointerId: 1,
                pointerType: 'mouse', isPrimary: true };
    const P = type.replace('mouse', 'pointer');
    try { c.dispatchEvent(new PointerEvent(P, o)); } catch (e) {}
    (type === 'mousedown' ? c : (type === 'mouseup' ? window : window)).dispatchEvent(new MouseEvent(type, o));
    if (type !== 'mousedown') c.dispatchEvent(new MouseEvent(type, o));
  }
  function step() {
    const c = cv(); if (!c) return;
    const r = c.getBoundingClientRect();
    const y = r.height * 0.5;
    if (!down) { x = r.width * 0.3; ev('mousedown', x, y, 1); down = true; return; }
    x += 3;
    ev('mousemove', x, y, 1);
    if (x > r.width * 0.7) { ev('mouseup', x, y, 0); down = false; }
  }
  return {
    start() { if (!id) id = setInterval(step, 30); },
    stop() { clearInterval(id); id = 0; if (down) { const c = cv(); if (c) ev('mouseup', x, c.getBoundingClientRect().height / 2, 0); down = false; } },
  };
})();
