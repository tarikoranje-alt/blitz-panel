// Wargaming mağaza sayfasından ürünleri okur (sayfa normal tarayıcıda olduğu gibi yüklenmiş olmalı).
(() => {
  const t = e => e ? e.textContent.replace(/\s+/g, ' ').trim() : '';
  const arts = [...document.querySelectorAll('article.product')];
  const nav = [...document.querySelectorAll('a')]
    .filter(a => /\/shop\/wotb\/[a-z0-9_-]+\/?$/i.test(a.getAttribute('href') || '') && t(a))
    .map(a => ({ name: t(a), url: a.href }));
  const items = arts.map(a => {
    const link = a.querySelector('a.product_link');
    const img = a.querySelector('img.product_picture');
    const label = a.querySelector('.product_label');
    let badges = [];
    if (label) {
      label.querySelectorAll('span, div').forEach(e => {
        if (e.children.length) return;
        const s = t(e);
        if (!s || e.closest('.timer') || e.classList.contains('product-offer_text')) return;
        if (!badges.includes(s)) badges.push(s);
      });
    }
    const old = a.querySelector('.product-price_old');
    const wrap = a.querySelector('.product-price_wrap');
    let price = '';
    if (wrap) {
      const c = wrap.cloneNode(true);
      c.querySelectorAll('.product-price_old').forEach(x => x.remove());
      price = t(c);
    }
    return {
      url: link ? link.href : '',
      img: img ? (img.currentSrc || img.src || '') : '',
      name: t(a.querySelector('.product_name-text')),
      count: t(a.querySelector('.product_items')),
      discount: t(a.querySelector('.product-offer_text')),
      timer: t(a.querySelector('.timer_dial')),
      price, old: t(old), badges,
      contents: [...a.querySelectorAll('.product-content_text')].map(t).filter(Boolean),
    };
  });
  return JSON.stringify({ url: location.href, title: document.title, nav, items });
})()
