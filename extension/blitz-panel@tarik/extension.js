// Blitz Panel — üst çubuk düğmesi. Tıklayınca Blitz Panel penceresini açar/kapatır
// ve pencereyi düğmenin hemen altına yerleştirir.
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Meta from 'gi://Meta';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const APP_ID = 'dev.tarik.BlitzPanel';
const OBJ_PATH = '/dev/tarik/BlitzPanel';

export default class BlitzPanelExtension extends Extension {
    enable() {
        this._wins = new Map();
        this._btn = new PanelMenu.Button(0.5, 'Blitz Panel', true);
        this._btn.add_child(new St.Icon({
            gicon: Gio.icon_new_for_string(`${this.path}/tank-symbolic.svg`),
            style_class: 'system-status-icon',
        }));
        this._click = new Clutter.ClickGesture();
        this._click.set_recognize_on_press(true);
        this._click.connect('recognize', () => this._toggle());
        this._btn.add_action(this._click);
        Main.panel.addToStatusArea(this.uuid, this._btn, 0, 'right');

        this._wcId = global.display.connect('window-created', (_d, w) => this._onWindow(w));
        for (const a of global.get_window_actors()) {
            const w = a.get_meta_window();
            if (w && this._isOurs(w))
                this._track(w);
        }
    }

    disable() {
        if (this._wcId)
            global.display.disconnect(this._wcId);
        this._wcId = 0;
        for (const [w, id] of this._wins) {
            try {
                w.disconnect(id);
            } catch (e) {}
        }
        this._wins = null;
        this._btn?.destroy();
        this._btn = null;
    }

    _ourWindow() {
        for (const w of this._wins?.keys() ?? []) {
            if (!w.minimized && w.showing_on_its_workspace?.() !== false)
                return w;
        }
        return null;
    }

    _toggle() {
        const w = this._ourWindow();
        if (w) {
            // en üstteyse ya da odaktaysa kapat, başka pencerenin altındaysa öne getir
            const ws = global.workspace_manager.get_active_workspace();
            const stack = global.display.sort_windows_by_stacking(ws.list_windows())
                .filter(x => !x.minimized && x.get_monitor() === w.get_monitor() &&
                    x.get_window_type() === Meta.WindowType.NORMAL);
            const top = stack[stack.length - 1];
            if (w.has_focus() || top === w) {
                this._action('hide');
                return;
            }
            w.activate(global.get_current_time());
            return;
        }
        this._action('show');
    }

    _action(name) {
        Gio.DBus.session.call(APP_ID, OBJ_PATH, 'org.gtk.Actions', 'Activate',
            new GLib.Variant('(sava{sv})', [name, [], {}]), null,
            Gio.DBusCallFlags.NO_AUTO_START, 3000, null, (conn, res) => {
                try {
                    conn.call_finish(res);
                } catch (e) {
                    if (name !== 'hide')
                        this._spawn();  // uygulama çalışmıyor: başlat
                }
            });
    }

    _spawn() {
        const exe = GLib.build_filenamev([GLib.get_home_dir(), '.local', 'bin', 'blitz-panel']);
        try {
            const launcher = new Gio.SubprocessLauncher({flags: Gio.SubprocessFlags.NONE});
            launcher.unsetenv('BP_TEST');
            launcher.spawnv([exe]);
        } catch (e) {
            Main.notifyError('Blitz Panel', `Başlatılamadı: ${e.message}`);
        }
    }

    _isOurs(w) {
        return w.get_wm_class() === APP_ID || w.get_gtk_application_id?.() === APP_ID;
    }

    _onWindow(w) {
        const actor = w.get_compositor_private();
        if (!actor)
            return;
        // ilk kare çizilene kadar gizle, yerine koyunca göster (zıplama olmasın)
        const ours = this._isOurs(w);
        if (ours)
            actor.opacity = 0;
        const id = actor.connect('first-frame', () => {
            actor.disconnect(id);
            if (!this._btn || !this._isOurs(w)) {
                actor.opacity = 255;
                return;
            }
            this._place(w);
            actor.opacity = 255;
            this._track(w);
        });
    }

    _track(w) {
        if (this._wins.has(w))
            return;
        this._btn.add_style_pseudo_class('active');
        const uid = w.connect('unmanaged', () => {
            this._wins?.delete(w);
            if (this._btn && this._wins?.size === 0)
                this._btn.remove_style_pseudo_class('active');
        });
        this._wins.set(w, uid);
    }

    _place(w) {
        const r = w.get_frame_rect();
        const [bx] = this._btn.get_transformed_position();
        const bw = this._btn.width;
        const mon = Main.layoutManager.findIndexForActor(this._btn);
        const wa = Main.layoutManager.getWorkAreaForMonitor(mon);
        let x = Math.round(bx + bw / 2 - r.width / 2);
        x = Math.max(wa.x + 8, Math.min(x, wa.x + wa.width - r.width - 8));
        const y = wa.y + 6;
        if (w.get_monitor() !== mon)
            w.move_to_monitor(mon);
        w.move_frame(true, x, y);
    }
}
