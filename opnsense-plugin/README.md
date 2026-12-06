# os-angie (OPNsense 26.7.10 Plugin)

Plugin source tree for managing a dedicated Angie HTTP reverse proxy instance through the native OPNsense web UI (`Services -> Angie -> Settings`).

## Build & Install on OPNsense / FreeBSD 15

1. Ensure the `angie` package (from Stage 1 GitHub Actions `build-angie`) is installed:
   ```sh
   pkg add ./angie-*.pkg
   ```
2. Copy this directory into `opnsense/plugins/www/angie`:
   ```sh
   cp -R opnsense-plugin /usr/ports/opnsense/plugins/www/angie
   cd /usr/ports/opnsense/plugins/www/angie
   make package
   pkg add work/pkg/os-angie-*.pkg
   ```
3. Restart `configd` and reload the WebGUI menu cache:
   ```sh
   service configd restart
   /usr/local/etc/rc.configure_plugins
   ```
4. Open **Services → Angie → Settings** in the OPNsense WebGUI.

## Удаление

`+PRE_DEINSTALL.post` подхватывается `Mk/plugins.mk` и останавливает только `os_angie`, удаляя
`/etc/rc.conf.d/os_angie` и pid-файл. Проверка: критерий 8 в `docs/SPEC.md`.
