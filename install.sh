#!/bin/bash
# Blitz Panel kurulumu: başlatıcı, uygulama girdisi, simge ve üst çubuk eklentisi.
set -e
D=$(cd "$(dirname "$0")" && pwd)
APP_ID=dev.tarik.BlitzPanel
UUID=blitz-panel@tarik

mkdir -p ~/.local/bin ~/.local/share/applications ~/.local/share/icons/hicolor/scalable/apps \
         ~/.local/share/gnome-shell/extensions

cat > ~/.local/bin/blitz-panel <<EOF
#!/bin/bash
exec python3 "$D/blitz_panel.py" "\$@"
EOF
chmod +x ~/.local/bin/blitz-panel

cp "$D/icon.svg" ~/.local/share/icons/hicolor/scalable/apps/$APP_ID.svg
cat > ~/.local/share/applications/$APP_ID.desktop <<EOF
[Desktop Entry]
Type=Application
Name=Blitz Panel
Comment=WoT Blitz mağaza teklifleri, tank özellikleri ve 3D zırh
Exec=$HOME/.local/bin/blitz-panel --toggle
Icon=$APP_ID
Categories=Game;Utility;
Keywords=wot;blitz;tank;zırh;armor;mağaza;shop;
StartupWMClass=$APP_ID
EOF
# simge önbelleği tutma: eskiyince yeni simgeleri gizliyor
rm -f ~/.local/share/icons/hicolor/icon-theme.cache; touch ~/.local/share/icons/hicolor

DST=~/.local/share/gnome-shell/extensions/$UUID
YENI=0; [ -d "$DST" ] || YENI=1
rm -rf "$DST"
cp -r "$D/extension/$UUID" "$DST"
if ! gnome-extensions enable $UUID 2>/dev/null; then
  # kabuk eklentiyi henüz tanımıyor (yeni kurulum): bir sonraki girişte açılsın diye listeye yaz
  python3 - "$UUID" <<'PY'
import sys, subprocess, ast
u = sys.argv[1]
cur = subprocess.run(["gsettings", "get", "org.gnome.shell", "enabled-extensions"], capture_output=True, text=True).stdout.strip()
lst = ast.literal_eval(cur.replace("@as ", "")) if cur else []
if u not in lst:
    lst.append(u)
    subprocess.run(["gsettings", "set", "org.gnome.shell", "enabled-extensions", str(lst)])
PY
fi

if [ "$1" != "--sessiz" ]; then
  echo "Blitz Panel kuruldu."
  if [ $YENI = 1 ]; then
    echo "Üst çubuk düğmesi bir kez oturumu kapatıp açınca görünür (GNOME yeni eklentileri girişte yükler)."
    echo "O zamana kadar: Uygulamalar → Blitz Panel, ya da terminalde: blitz-panel"
  fi
fi
