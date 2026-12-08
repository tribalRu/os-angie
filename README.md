# os-angie

Плагин OPNsense для управления собственным экземпляром [Angie](https://angie.software) в роли
HTTP reverse proxy через штатный веб-интерфейс (Services → Angie → Settings).
Целевая версия: OPNsense 26.7.10, amd64. Файлы и состояние os-nginx и WebGUI не меняются.

## Состав репозитория

| Путь | Назначение |
|---|---|
| `opnsense-plugin/` | Исходники плагина (MVC-модель, API, configd-скрипты, rc-скрипт, хук удаления `+PRE_DEINSTALL.post`) |
| `opnsense-plugin/tests/` | Локальные тесты валидации и генерации конфига (`python3 -m unittest discover opnsense-plugin/tests`) |
| `.github/workflows/build-angie.yml` | Ручная сборка пакета `angie` из `opnsense/ports` |
| `docs/SPEC.md`, `docs/TESTING.md` | Критерии приёмки MVP и порядок проверок |
| `server.ts`, `src/` | Веб-песочница: симулятор Save/Apply, конфликтов портов и приёмки (не часть плагина) |

## Песочница

```sh
npm install
npm run dev     # http://localhost:3000
npm run lint    # tsc --noEmit
npm run build && npm start
```

## Плагин

См. `opnsense-plugin/README.md` (сборка и установка) и `docs/TESTING.md` (проверка на тестовой VM).
Статические и локальные проверки не заменяют приёмку на реальной OPNsense.
