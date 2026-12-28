#!/usr/bin/env python3
"""Blitz Panel — WoT Blitz mağaza teklifleri + tank arama, istatistik ve 3D zırh görünümü.

Küçük bir GTK4 + WebKit penceresi. Üst çubuktaki Blitz Panel düğmesi (blitz-panel@tarik eklentisi)
D-Bus üzerinden 'toggle' eylemini çağırır.

Veri kaynakları (normal bir tarayıcı gibi WebKit içinde yüklenir):
  - https://wargaming.net/shop/wotb/...       mağaza (etkinlik, teklifler, tanklar, konteynerler, altın)
  - https://armor.wotinspector.com/en/blitz/  tank listesi, özellikler ve 3D zırh modeli
"""
import json
import os
import subprocess
import sys
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("WebKit", "6.0")
from gi.repository import Gdk, Gio, GLib, Gtk, WebKit  # noqa: E402

APP_ID = "dev.tarik.BlitzPanel"
HERE = os.path.dirname(os.path.realpath(__file__))
DATA = os.environ.get("BP_DATA", os.path.join(GLib.get_user_data_dir(), "blitz-panel"))
CACHE = os.environ.get("BP_CACHE", os.path.join(GLib.get_user_cache_dir(), "blitz-panel"))
UA = ("Mozilla/5.0 (X11; Linux aarch64) AppleWebKit/605.1.15 (KHTML, like Gecko) "
      "Version/18.5 Safari/605.1.15")
SHOP_START = "https://wargaming.net/shop/wotb/events/"
TANK_LIST = "https://armor.wotinspector.com/en/blitz/"
SHOP_MAX_AGE = 20 * 60          # sn: mağaza bundan eskiyse açılışta tazelenir
TANKS_MAX_AGE = 3 * 24 * 3600   # sn: tank listesi
QUIT_AFTER_HIDE = 90            # sn: pencere gizli kaldıktan sonra RAM boşalsın diye kapan
MINI_H, BIG_H = 270, 470
BG = "#0e1116"
LOG = os.environ.get("BP_LOG") == "1"


def log(*a):
    if LOG:
        print("[bp]", *a, file=sys.stderr, flush=True)


def read(path):
    with open(os.path.join(HERE, path), encoding="utf-8") as f:
        return f.read()


def load_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(tmp, path)


def js_str(val):
    return json.dumps(val, ensure_ascii=False)


# Armor sayfasında yalnızca 3D tuvali göster (küçük pencereye sığdır).
MINI_CSS = """
div:has(> #canvas) {
  position: fixed !important; inset: 0 !important; z-index: 2147483000 !important;
  margin: 0 !important; padding: 0 !important; max-width: none !important;
  width: 100vw !important; height: 100vh !important; background: %s !important;
}
#canvas {
  max-height: none !important; width: 100vw !important; height: 100vh !important;
  border-radius: 0 !important;
}
html, body { overflow: hidden !important; background: %s !important; }
.fc-consent-root, .fc-dialog-container { z-index: 2147483647 !important; }
""" % (BG, BG)

APP_CSS = """
window.bp { background: %s; }
.bp-bar { padding: 4px 6px; background: #151a22; border-bottom: 1px solid #232b37; }
.bp-bar label.title { font-weight: 700; }
.bp-tier { color: #f5a623; font-weight: 800; }
.bp-load { background: alpha(%s, 0.85); color: #9fb0c3; }
headerbar { min-height: 34px; padding: 0 4px; background: #151a22; box-shadow: none;
            border-bottom: 1px solid #232b37; }
headerbar button.toggle { padding: 2px 14px; font-weight: 600; }
headerbar button.toggle:checked { background: #f5a623; color: #111; }
""" % (BG, BG)


class Worker:
    """Gizli bir WebView'de sayfa yükleyip hazır olana kadar JS ile veri okur."""

    def __init__(self, session):
        self.session = session
        self.view = None
        self.job = None

    def _new_view(self):
        v = WebKit.WebView(network_session=self.session)
        s = v.get_settings()
        s.set_property("user-agent", UA)
        s.set_property("enable-webgl", True)
        s.set_property("media-playback-requires-user-gesture", True)
        try:
            v.set_is_muted(True)
        except Exception:
            pass
        return v

    def run(self, url, js, ready, done, timeout=90, interval=2.0, stable=2):
        """ready(data)->bool; data aynı sayıda öğeyle `stable` kez hazır görünce done(data)."""
        self.cancel()
        if self.view is None:
            self.view = self._new_view()
        job = {"url": url, "js": js, "ready": ready, "done": done, "t0": time.time(),
               "timeout": timeout, "last": None, "same": 0, "id": None, "busy": False}
        self.job = job
        log("worker load", url)
        self.view.load_uri(url)
        job["id"] = GLib.timeout_add(int(interval * 1000), self._tick, job, stable)

    def _tick(self, job, stable):
        if job is not self.job:
            return False
        if time.time() - job["t0"] > job["timeout"]:
            log("worker timeout", job["url"])
            self.job = None
            job["done"](job["last"])
            return False
        if job["busy"]:
            return True
        job["busy"] = True

        def got(view, res):
            job["busy"] = False
            if job is not self.job:
                return
            try:
                data = json.loads(view.evaluate_javascript_finish(res).to_string())
            except Exception as e:  # sayfa henüz yüklenmedi / bot kontrolü sayfası
                log("worker js", e)
                return
            if not job["ready"](data):
                return
            key = json.dumps(data, sort_keys=True)
            if key == job.get("last_key"):
                job["same"] += 1
            else:
                job["same"] = 1
                job["last_key"] = key
            job["last"] = data
            if job["same"] >= stable:
                self.job = None
                GLib.source_remove(job["id"])
                job["done"](data)

        self.view.evaluate_javascript(job["js"], -1, None, None, None, got)
        return True

    def cancel(self):
        if self.job and self.job.get("id"):
            GLib.source_remove(self.job["id"])
        self.job = None

    def free(self):
        self.cancel()
        if self.view is not None:
            self.view.try_close()
            self.view = None


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.win = None
        self.held = False
        self.quit_id = 0
        self.shop = load_json(os.path.join(CACHE, "shop.json"))
        self.tanks = load_json(os.path.join(CACHE, "tanks.json")) or load_json(os.path.join(HERE, "data", "tanks.json"))
        self.shop_busy = False
        self.tanks_busy = False
        self.ui_ready = False
        self.cur_tank = None
        self.stats_poll = 0
        self.stats_busy = False
        self.rotate_id = 0
        self.tab = "shop"
        for name, cb in (("toggle", lambda *_: self.toggle()), ("show", lambda *_: self.show()),
                         ("hide", lambda *_: self.hide()), ("quit", lambda *_: self.quit_all())):
            a = Gio.SimpleAction.new(name, None)
            a.connect("activate", cb)
            self.add_action(a)
        self.set_accels_for_action("app.quit", ["<Control>q"])

    # ---------- komut satırı
    def do_command_line(self, cmd):
        args = cmd.get_arguments()[1:]
        if "--hide" in args:
            self.hide()
        elif "--toggle" in args:
            self.toggle()
        elif "--quit" in args:
            self.quit_all()
        else:
            self.show()
        return 0

    def do_startup(self):
        Gtk.Application.do_startup(self)
        Gtk.Settings.get_default().set_property("gtk-application-prefer-dark-theme", True)
        prov = Gtk.CssProvider()
        prov.load_from_string(APP_CSS)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), prov,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        if not self.held:
            self.hold()
            self.held = True

    # ---------- pencere
    def _build(self):
        os.makedirs(DATA, exist_ok=True)
        os.makedirs(CACHE, exist_ok=True)
        self.session = WebKit.NetworkSession.new(os.path.join(DATA, "web"), os.path.join(CACHE, "web"))
        cm = self.session.get_cookie_manager()
        cm.set_persistent_storage(os.path.join(DATA, "cookies.sqlite"), WebKit.CookiePersistentStorage.SQLITE)
        self.worker = Worker(self.session)

        w = Gtk.ApplicationWindow(application=self, title="Blitz Panel")
        w.add_css_class("bp")
        w.set_icon_name(APP_ID)
        w.set_default_size(440, 740)
        w.connect("close-request", self._on_close)
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._on_key)
        w.add_controller(keys)

        # başlık: sekmeler + yenile
        hb = Gtk.HeaderBar()
        hb.set_show_title_buttons(True)
        hb.set_decoration_layout(":close")
        tabs = Gtk.Box(spacing=4)
        self.btn_shop = Gtk.ToggleButton(label="Mağaza")
        self.btn_tank = Gtk.ToggleButton(label="Tanklar", group=self.btn_shop)
        self.btn_shop.set_active(True)
        self.btn_shop.connect("toggled", lambda b: b.get_active() and self.set_tab("shop"))
        self.btn_tank.connect("toggled", lambda b: b.get_active() and self.set_tab("tank"))
        tabs.append(self.btn_shop)
        tabs.append(self.btn_tank)
        hb.set_title_widget(tabs)
        self.btn_refresh = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text="Yenile")
        self.btn_refresh.connect("clicked", lambda *_: self.refresh())
        hb.pack_start(self.btn_refresh)
        w.set_titlebar(hb)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)

        # tank çubuğu (detayda görünür)
        self.tank_bar = Gtk.Box(spacing=6)
        self.tank_bar.add_css_class("bp-bar")
        back = Gtk.Button(icon_name="go-previous-symbolic", tooltip_text="Listeye dön")
        back.connect("clicked", lambda *_: self.close_tank())
        self.lbl_tier = Gtk.Label()
        self.lbl_tier.add_css_class("bp-tier")
        self.lbl_tank = Gtk.Label(xalign=0, hexpand=True, ellipsize=3)
        self.lbl_tank.add_css_class("title")
        self.btn_rot = Gtk.ToggleButton(icon_name="object-rotate-right-symbolic", tooltip_text="Kendi kendine döndür")
        self.btn_rot.connect("toggled", lambda b: self.set_rotate(b.get_active()))
        self.btn_big = Gtk.ToggleButton(icon_name="view-fullscreen-symbolic", tooltip_text="3D'yi büyüt")
        self.btn_big.connect("toggled", lambda b: self.armor_wrap.set_size_request(-1, BIG_H if b.get_active() else MINI_H))
        web = Gtk.Button(icon_name="web-browser-symbolic", tooltip_text="Tarayıcıda aç")
        web.connect("clicked", lambda *_: self.cur_tank and self.open_url(self.cur_tank["url"]))
        for x in (back, self.lbl_tier, self.lbl_tank, self.btn_rot, self.btn_big, web):
            self.tank_bar.append(x)
        self.tank_bar.set_visible(False)
        box.append(self.tank_bar)

        # 3D zırh görünümü
        self.armor = None
        self.armor_wrap = Gtk.Overlay()
        self.armor_wrap.set_size_request(-1, MINI_H)
        self.armor_wrap.set_vexpand(False)
        self.armor_load = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8,
                                  valign=Gtk.Align.FILL, halign=Gtk.Align.FILL)
        self.armor_load.add_css_class("bp-load")
        sp = Gtk.Spinner(spinning=True, width_request=28, height_request=28, vexpand=True, valign=Gtk.Align.END)
        self.armor_load.append(sp)
        self.armor_msg = Gtk.Label(label="3D model yükleniyor…", vexpand=True, valign=Gtk.Align.START)
        self.armor_load.append(self.armor_msg)
        self.armor_wrap.add_overlay(self.armor_load)
        self.armor_wrap.set_visible(False)
        box.append(self.armor_wrap)

        # arayüz (yerel HTML)
        ucm = WebKit.UserContentManager()
        ucm.register_script_message_handler("bp", None)
        ucm.connect("script-message-received::bp", self._on_ui_msg)
        self.ui = WebKit.WebView(user_content_manager=ucm, network_session=self.session, vexpand=True)
        self.ui.get_settings().set_property("enable-developer-extras", LOG)
        self.ui.get_settings().set_property("allow-file-access-from-file-urls", True)
        c = Gdk.RGBA()
        c.parse(BG)
        self.ui.set_background_color(c)
        self.ui.connect("decide-policy", self._ui_policy)
        if not LOG:
            self.ui.connect("context-menu", lambda *a: True)
        self.ui.load_uri("file://" + os.path.join(HERE, "ui", "index.html"))
        box.append(self.ui)

        w.set_child(box)
        self.win = w

        if os.environ.get("BP_TEST"):
            GLib.timeout_add_seconds(1, self._test_step, json.loads(os.environ["BP_TEST"]), 0)

    def _make_armor(self):
        ucm = WebKit.UserContentManager()
        ucm.add_style_sheet(WebKit.UserStyleSheet(
            MINI_CSS, WebKit.UserContentInjectedFrames.TOP_FRAME, WebKit.UserStyleLevel.USER,
            ["https://armor.wotinspector.com/*"], None))
        v = WebKit.WebView(user_content_manager=ucm, network_session=self.session, hexpand=True)
        s = v.get_settings()
        s.set_property("user-agent", UA)
        s.set_property("enable-webgl", True)
        s.set_property("enable-developer-extras", LOG)
        c = Gdk.RGBA()
        c.parse(BG)
        v.set_background_color(c)
        v.connect("decide-policy", self._armor_policy)
        v.connect("create", lambda *a: None)  # açılır pencere yok
        self.armor_wrap.set_child(v)
        self.armor = v

    def show(self):
        if self.quit_id:
            GLib.source_remove(self.quit_id)
            self.quit_id = 0
        if self.win is None:
            self._build()
        self.win.present()
        self.maybe_refresh()
        if self.cur_tank and self.armor is None:
            self.open_tank(self.cur_tank)

    def hide(self):
        if self.win is None or not self.win.get_visible():
            return
        self.win.set_visible(False)
        self.set_rotate(False)
        self.btn_rot.set_active(False)
        # 3D sayfa çok RAM yer: gizlenince bırak
        if self.armor is not None:
            self.armor_wrap.set_child(None)
            self.armor.try_close()
            self.armor = None
        if self.quit_id:
            GLib.source_remove(self.quit_id)
        self.quit_id = GLib.timeout_add_seconds(QUIT_AFTER_HIDE, self._idle_quit)

    def _idle_quit(self):
        self.quit_id = 0
        if self.shop_busy or self.tanks_busy:
            return True  # iş bitince tekrar denenir
        self.quit_all()
        return False

    def toggle(self):
        if self.win is not None and self.win.get_visible() and self.win.is_active():
            self.hide()
        else:
            self.show()

    def quit_all(self):
        if self.win is not None:
            self.worker.free()
            if self.armor is not None:
                self.armor.try_close()
        self.quit()

    def _on_close(self, *_):
        self.hide()
        return True

    def _on_key(self, _c, keyval, _code, state):
        if keyval == Gdk.KEY_Escape:
            if self.cur_tank:
                self.close_tank()
            else:
                self.hide()
            return True
        return False

    # ---------- sekmeler
    def set_tab(self, tab):
        self.tab = tab
        if tab == "shop":
            if self.btn_shop.get_active() is False:
                self.btn_shop.set_active(True)
        elif not self.btn_tank.get_active():
            self.btn_tank.set_active(True)
        self._layout()
        self.ui_call("BP.setTab", tab)

    def _layout(self):
        detail = self.tab == "tank" and self.cur_tank is not None
        self.tank_bar.set_visible(detail)
        self.armor_wrap.set_visible(detail)

    # ---------- arayüz köprüsü
    def ui_call(self, fn, *args):
        if not self.ui_ready:
            return
        js = "%s(%s)" % (fn, ",".join(js_str(a) for a in args))
        self.ui.evaluate_javascript(js, -1, None, None, None, None)

    def _on_ui_msg(self, _ucm, value):
        try:
            msg = json.loads(value.to_json(0))
        except Exception:
            return
        op = msg.get("op")
        log("ui", op)
        if op == "ready":
            self.ui_ready = True
            self.ui_call("BP.setTab", self.tab)
            self.push_shop()
            self.push_tanks()
            if self.cur_tank:
                self.ui_call("BP.tankOpen", self.cur_tank)
        elif op == "open":
            self.open_url(msg.get("url", ""))
        elif op == "tank":
            self.open_tank(msg["tank"])
        elif op == "refresh":
            self.refresh()

    def _ui_policy(self, _v, decision, kind):
        if kind == WebKit.PolicyDecisionType.NAVIGATION_ACTION:
            uri = decision.get_navigation_action().get_request().get_uri()
            if not uri.startswith("file://"):
                decision.ignore()
                self.open_url(uri)
                return True
        if kind == WebKit.PolicyDecisionType.NEW_WINDOW_ACTION:
            decision.ignore()
            self.open_url(decision.get_navigation_action().get_request().get_uri())
            return True
        return False

    def _armor_policy(self, _v, decision, kind):
        if kind in (WebKit.PolicyDecisionType.NAVIGATION_ACTION, WebKit.PolicyDecisionType.NEW_WINDOW_ACTION):
            act = decision.get_navigation_action()
            uri = act.get_request().get_uri()
            if act.get_navigation_type() == WebKit.NavigationType.LINK_CLICKED or \
                    kind == WebKit.PolicyDecisionType.NEW_WINDOW_ACTION:
                decision.ignore()
                if uri.startswith("http"):
                    self.open_url(uri)
                return True
        return False

    def open_url(self, url):
        if url.startswith("http"):
            Gio.AppInfo.launch_default_for_uri(url, None)
            self.hide()

    # ---------- mağaza
    def _annotate(self, cats, final=False):
        """Her eşyaya ilk görüldüğü zamanı ekler (it['first']); 'Yeniler' bunu kullanır.
        Panelin ilk taramasında her şey 0 (taban) sayılır, sonradan çıkanlar yeni olur."""
        now = time.time()
        present = set()
        for c in cats:
            for it in c.get("items", []):
                u = it.get("url")
                if not u:
                    continue
                present.add(u)
                if u not in self.seen:
                    self.seen[u] = 0 if self.seen_base else now
                it["first"] = self.seen[u]
        if final:
            # artık satılmayanları unut (geri gelirse yeniden "yeni" sayılır)
            self.seen = {u: t for u, t in self.seen.items() if u in present}
            save_json(os.path.join(CACHE, "seen.json"), self.seen)

    def push_shop(self):
        self.ui_call("BP.shop", self.shop, self.shop_busy)

    def maybe_refresh(self):
        now = time.time()
        if not self.shop or now - self.shop.get("time", 0) > SHOP_MAX_AGE:
            self.refresh_shop()
        if not self.tanks or now - self.tanks.get("time", 0) > TANKS_MAX_AGE or not self.tanks.get("time"):
            # gemideki liste hemen kullanılır; tazesi arka planda gelir (mağazadan sonra)
            self.tanks_pending = True
        self._next_bg()

    def refresh(self):
        if self.tab == "shop":
            self.refresh_shop(force=True)
        else:
            self.tanks_pending = True
        self._next_bg()

    def _next_bg(self):
        if self.shop_busy or self.tanks_busy:
            return
        if getattr(self, "tanks_pending", False) and not getattr(self, "shop_pending", False):
            self.tanks_pending = False
            self.refresh_tanks()
        elif getattr(self, "shop_pending", False):
            self.shop_pending = False
            self._shop_run()

    def refresh_shop(self, force=False):
        if self.shop_busy:
            return
        self.shop_pending = True
        if self.tanks_busy and force:
            self.worker.cancel()
            self.tanks_busy = False
            self.tanks_pending = True
        self._next_bg()

    def _shop_run(self):
        self.shop_busy = True
        self.seen = load_json(os.path.join(CACHE, "seen.json")) or {}
        self.seen_base = not self.seen
        self.push_shop()
        js = read("js/shop.js")
        cats, out = [], []

        def ready(d):
            return bool(d and d.get("items"))

        def load_cat(i):
            if i >= len(cats):
                return finish()
            c = cats[i]
            log("shop cat", c["url"])

            def done(d):
                out.append({"name": c["name"], "url": c["url"], "items": (d or {}).get("items", [])})
                self._annotate(out)
                self.shop = {"time": time.time(), "cats": out + [x for x in cats[i + 1:]], "partial": True}
                self.push_shop()
                load_cat(i + 1)
            self.worker.run(c["url"], js, ready, done, timeout=45)

        def first(d):
            if not d:
                return fail()
            seen = set()
            for n in d.get("nav", []):
                u = n["url"].split("#")[0]
                if u in seen or "/shop/wotb/" not in u:
                    continue
                seen.add(u)
                cats.append({"name": n["name"], "url": u, "items": []})
            if not cats:
                cats.append({"name": "Etkinlik", "url": SHOP_START, "items": []})
            # ilk sayfa zaten okundu
            first_url = d.get("url", SHOP_START).split("#")[0]
            for k, c in enumerate(cats):
                if c["url"] == first_url:
                    c["items"] = d.get("items", [])
                    cats.insert(0, cats.pop(k))
                    break
            out.append(cats[0])
            self._annotate(out)
            self.shop = {"time": time.time(), "cats": list(cats), "partial": True}
            self.push_shop()
            load_cat(1)

        def finish():
            self._annotate(out, final=True)
            self.shop = {"time": time.time(), "cats": out}
            save_json(os.path.join(CACHE, "shop.json"), self.shop)
            self.shop_busy = False
            self.worker.free()
            self.push_shop()
            self._next_bg()

        def fail():
            self.shop_busy = False
            self.worker.free()
            if self.shop:
                self.shop.pop("partial", None)
            self.push_shop()
            self.ui_call("BP.toast", "Mağaza okunamadı — internet bağlantısını kontrol et.")
            self._next_bg()

        self.worker.run(SHOP_START, js, ready, first, timeout=60)

    # ---------- tank listesi
    def push_tanks(self):
        self.ui_call("BP.tanks", self.tanks, self.tanks_busy)

    def refresh_tanks(self):
        self.tanks_busy = True
        self.push_tanks()

        def ready(d):
            return bool(d and d.get("count", 0) > 300)

        def done(d):
            self.tanks_busy = False
            if d and d.get("count", 0) > 300:
                d["time"] = time.time()
                self.tanks = d
                save_json(os.path.join(CACHE, "tanks.json"), d)
            self.push_tanks()
            self.worker.free()  # WASM sayfası RAM yer
            self._next_bg()
        self.worker.run(TANK_LIST, read("js/tanks.js"), ready, done, timeout=150, interval=3)

    # ---------- tank detayı
    def open_tank(self, tank):
        self.cur_tank = tank
        self.lbl_tier.set_label(tank.get("tier", ""))
        self.lbl_tank.set_label(tank.get("name", ""))
        if self.tab != "tank":
            self.set_tab("tank")
        self._layout()
        self.ui_call("BP.tankOpen", tank)
        if self.armor is None:
            self._make_armor()
        self.armor_load.set_visible(True)
        self.armor_msg.set_label("3D model yükleniyor…")
        self.armor.load_uri(tank["url"])
        self._poll_stats(tank)

    def close_tank(self):
        self.cur_tank = None
        self.set_rotate(False)
        self.btn_rot.set_active(False)
        if self.stats_poll:
            GLib.source_remove(self.stats_poll)
            self.stats_poll = 0
        if self.armor is not None:
            self.armor.load_uri("about:blank")
        self._layout()
        self.ui_call("BP.tankClose")

    def _poll_stats(self, tank):
        if self.stats_poll:
            GLib.source_remove(self.stats_poll)
        t0 = time.time()
        body = read("js/stats.js")

        def tick():
            if self.cur_tank is not tank or self.armor is None:
                self.stats_poll = 0
                return False
            if time.time() - t0 > 120:
                self.stats_poll = 0
                self.armor_msg.set_label("Yüklenemedi. ↻ ile tekrar dene.")
                self.ui_call("BP.stats", None)
                return False
            if self.stats_busy:
                return True
            self.stats_busy = True

            def got(view, res):
                self.stats_busy = False
                try:
                    d = json.loads(view.call_async_javascript_function_finish(res).to_string())
                except Exception as e:
                    log("stats", e)
                    return
                if self.cur_tank is not tank or not d.get("ready"):
                    return
                if self.stats_poll:
                    GLib.source_remove(self.stats_poll)
                    self.stats_poll = 0
                self.ui_call("BP.stats", d)
                # tuval ilk kareyi çizmiş olsun diye kısa bekle
                GLib.timeout_add(1500, lambda: (self.armor_load.set_visible(False), False)[1])
            self.armor.call_async_javascript_function(body, -1, None, None, None, None, got)
            return True
        self.stats_poll = GLib.timeout_add(1500, tick)

    # ---------- 360° kendiliğinden dönme: tuvale yapay fare sürüklemesi gönderir
    def set_rotate(self, on):
        if self.rotate_id:
            GLib.source_remove(self.rotate_id)
            self.rotate_id = 0
        if self.armor is None:
            return
        if on:
            self.armor.evaluate_javascript(read("js/rotate.js") + ";BPRot.start()", -1, None, None, None, None)
        else:
            self.armor.evaluate_javascript("window.BPRot&&BPRot.stop()", -1, None, None, None, None)

    # ---------- test kancası (BP_TEST='[["wait",3],["tab","tank"],["js","..."],["shot","/x.png"],["quit"]]')
    def _test_step(self, steps, i):
        if i >= len(steps):
            return False
        op, *a = steps[i]
        log("test", op, a)
        nxt = 0.3
        if op == "wait":
            nxt = float(a[0])
        elif op == "tab":
            self.set_tab(a[0])
        elif op == "js":
            self.ui.evaluate_javascript(a[0], -1, None, None, None, None)
        elif op == "armorjs":
            def p(v, r):
                try:
                    print("ARMORJS", v.evaluate_javascript_finish(r).to_string(), flush=True)
                except Exception as e:
                    print("ARMORJS ERR", e, flush=True)
            self.armor and self.armor.evaluate_javascript(a[0], -1, None, None, None, p)
        elif op == "uijs":
            def p(v, r):
                try:
                    print("UIJS", v.evaluate_javascript_finish(r).to_string(), flush=True)
                except Exception as e:
                    print("UIJS ERR", e, flush=True)
            self.ui.evaluate_javascript(a[0], -1, None, None, None, p)
        elif op == "rotate":
            self.btn_rot.set_active(bool(a[0]))
        elif op == "shot":
            subprocess.run([os.path.expanduser("~/ClaudeMini/dev/hl.sh"), "shot", a[0]])
            print("SHOT", a[0], flush=True)
        elif op == "hide":
            self.hide()
        elif op == "show":
            self.show()
        elif op == "quit":
            self.quit_all()
            return False
        GLib.timeout_add(int(nxt * 1000), self._test_step, steps, i + 1)
        return False


if __name__ == "__main__":
    sys.exit(App().run(sys.argv))
