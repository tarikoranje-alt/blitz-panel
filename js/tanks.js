// armor.wotinspector.com/en/blitz/ tank listesini okur.
(() => {
  const t = e => e ? e.textContent.replace(/\s+/g, ' ').trim() : '';
  const links = [...document.querySelectorAll('[id^=VehicleList] a')]
    .filter(a => /\/blitz\/\d+-/.test(a.href));
  let version = '';
  try {
    const d = document.querySelector('[id^=VehicleList][id$=_data]');
    version = JSON.parse(d.textContent).latestVersion || '';
  } catch (e) {}
  const tanks = links.map(a => {
    const box = a.firstElementChild || a;
    const ids = [...a.querySelectorAll('svg')].map(s => {
      const i = s.querySelector('[id]');
      return i ? i.id : '';
    });
    const clsId = ids.find(i => /Class/i.test(i)) || '';
    const flagId = ids.find(i => /flag/i.test(i)) || '';
    const status = [...box.classList].filter(c => /^text-/.test(c) && !/^text-(base|xs|sm|lg|xl)/.test(c))
      .map(c => c.slice(5));
    return {
      id: +a.href.match(/blitz\/(\d+)-/)[1],
      url: a.href.replace(/[?#].*$/, ''),
      tier: t(a.querySelector('h5')),
      name: t(a.querySelector('h4')),
      cls: (clsId.match(/Class([A-Za-z-]+?)-(big|small)/) || clsId.match(/Class([A-Za-z]+)/) || [, ''])[1],
      nation: (flagId.match(/flag-?([a-z]+)/i) || [, ''])[1].toLowerCase(),
      status: status.join(' '),
    };
  });
  return JSON.stringify({ version, count: tanks.length, tanks });
})()
