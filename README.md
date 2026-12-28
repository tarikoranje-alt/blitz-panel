# Blitz Panel

Üst çubukta tank düğmesi → küçük pencere:
- **Mağaza**: wargaming.net/shop/wotb'daki bütün teklifler (etkinlik, teklifler, tanklar, konteynerler, altın),
  fiyat / eski fiyat / indirim / kalan süre / içerik. Karta tıkla → mağazada (tarayıcıda) açılır.
- **Tanklar**: 732 tank içinde arama (kademe, sınıf, premium, koleksiyon süzgeçleri) → 3D zırh modeli
  (armor.wotinspector.com görüntüleyicisi; sürükle = 360° döndür, ↻ = kendi kendine döndür, ⛶ = büyüt)
  + özellikler (can, hasar, delme, DPM, zırh, hareket, kamuflaj…, mermi türleri ayrı ayrı).

Sayfalar gerçek bir tarayıcı motoru (WebKitGTK) içinde açılır; Wargaming'in "Please wait" bot kontrolünü
normal tarayıcı gibi geçer. Veriler `~/.cache/blitz-panel/` altında saklanır (mağaza 20 dk, tank listesi 3 gün).
Pencere kapanınca 3D sayfa hemen bırakılır, 90 sn sonra uygulama tamamen kapanır (RAM).

- `blitz_panel.py` GTK4 + WebKit 6 uygulaması (`dev.tarik.BlitzPanel`, D-Bus eylemleri: toggle/show/hide/quit)
- `ui/index.html` arayüz · `js/shop.js`, `js/tanks.js`, `js/stats.js`, `js/rotate.js` sayfa okuyucular
- `extension/blitz-panel@tarik` üst çubuk düğmesi; pencereyi düğmenin altına koyar, aç/kapat
- `data/tanks.json` ilk açılış için hazır tank listesi
- `./install.sh` kurulum · `dev/test.sh` ekransız test
