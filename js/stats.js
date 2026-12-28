// armor.wotinspector.com tank sayfasındaki özellikleri okur.
// WebKit call_async_javascript_function ile çalışır (await kullanılabilir).
const t = e => e ? e.textContent.replace(/\s+/g, ' ').trim() : '';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const SKIP = /^(modules|equipment|crew skills|provisions|consumables|dispersion over time)/i;
const secs = [...document.querySelectorAll('.break-inside-avoid-column')].filter(s => s.querySelector('h3'));
if (secs.length < 8) return JSON.stringify({ ready: false });

function rows(root) {
  const out = [];
  root.querySelectorAll('button, div').forEach(e => {
    if (e.tagName === 'BUTTON') {
      const k = e.querySelector(':scope > div > p');
      const ps = e.querySelectorAll(':scope > p');
      if (k && ps.length) out.push({ k: t(k), v: t(ps[ps.length - 1]) });
    } else if (!e.children.length && !e.closest('button, label, input') && t(e) && t(e).length < 40 && !/^[\d.,+-]/.test(t(e))) {
      out.push({ h: t(e) });
    }
  });
  return out;
}

const result = [];
for (const s of secs) {
  const title = t(s.querySelector('h3 span')) || t(s.querySelector('h3'));
  if (SKIP.test(title)) continue;
  if (/^ammo/i.test(title)) {
    const blocks = s.querySelectorAll(':scope > div');
    const tabs = blocks.length > 1 ? [...blocks[0].querySelectorAll('button')] : [];
    const shells = [];
    for (const b of tabs) {
      b.click();
      await sleep(250);
      const bl = s.querySelectorAll(':scope > div');
      shells.push({ name: t(b), rows: rows(bl[bl.length - 1]) });
    }
    if (tabs.length) { tabs[0].click(); }
    else shells.push({ name: '', rows: rows(s) });
    result.push({ title, shells });
    continue;
  }
  result.push({ title, rows: rows(s) });
}
return JSON.stringify({ ready: true, title: document.title, sections: result });
