# Сборка и проверки

Разделение: локальные проверки (репозиторий, CI) и проверки на тестовой OPNsense (VM).
Статическая проверка не считается успешной сборкой или установкой.

## Этап 1. Сборка пакета angie (GitHub Actions)

1. Запушить репозиторий. Вкладка Actions → `build-angie` → Run workflow
   (`ports_ref` по умолчанию `26.7.10`).
2. Результат проверки в логе: `ports:` коммит должен быть `403f083e9a74886d80bdbe5ba3805f2c1621dd63`,
   `ANGIE_VERSION=1.12.4`. Шаги `== deps` и `== files` печатают зависимости и состав пакета.
3. Скачать артефакт `angie-pkg` (файл `angie-*.pkg` и `.sha256`).

Если сборка упала, приложить лог шага «Сборка angie во FreeBSD 15» (первый прогон не проверен:
возможны нехватка каталогов, расположение .pkg, возврат файла из VM).

## Этап 1. Проверка на тестовой OPNsense (до установки, только чтение)

Перед установкой сделать снимок VM. Свободного места на стенде около 1 ГБ.

```sh
sha256 angie-*.pkg                      # сверить с .sha256
pkg info -d -F angie-*.pkg              # зависимости: ожидаются openssl35, pcre2
pkg info -l -F angie-*.pkg | head -60   # пути
pkg query '%n-%v' openssl35 pcre2       # что стоит на стенде
```

Критерий: зависимости пакета совпадают с уже установленными на стенде (`openssl35`, `pcre2`).

## Этап 1. Установка и проверка Angie (меняет систему стенда)

```sh
pkg add ./angie-*.pkg
angie -V
angie -h
service angie status ; sockstat -4l | grep -i angie   # служба не должна работать
```

Критерий: после установки Angie не запущен и не слушает порт (`angie_enable` по умолчанию NO).
Отдельно зафиксировать: поведение `angie -t`, `-s reload`, ошибка занятого порта.

## Результаты CI (build-angie, build-plugin)

Проверено в GitHub Actions (FreeBSD 15.0, amd64). Это не заменяет приёмку на OPNsense.

- `angie-1.12.6`: порты `opnsense/ports` master `1a070328…` (07.12.2026), зависимости только
  `openssl35-3.5.10` и `pcre2-10.49_1`. Тег портов `26.7.10` фиксирует Angie 1.12.4, который
  отстаёт на два релиза безопасности (1.12.5, 1.12.6), поэтому `build-angie` запускается с
  `ports_ref=master`. В порте между тегом и master изменены только `ANGIE_VERSION` и `distinfo`.
- `os-angie-0.1.0_1` собирается через `Mk/plugins.mk` (`opnsense/plugins`, тег 26.7.10),
  зависит только от `angie` (собран против 1.12.6). В пакете: 14 файлов, `os_angie` и оба `.py` с правами 755,
  хуки `post-install` (configd, миграции, `rc.configure_plugins`) и `pre-deinstall` (наш хук остановки).
- С настоящим Angie: конфиг из `render_angie_conf` проходит `angie -t`; заведомо неверный конфиг
  отклоняется; запуск на свободном порту и остановка работают; запуск на занятом порту завершается
  ненулевым кодом (`bind() failed (48: Address already in use)`, Angie делает несколько попыток,
  поэтому ошибка приходит через несколько секунд).

Открытый вопрос для VM: пакет `openssl35` есть в дереве портов OPNsense, но не в репозитории FreeBSD
(там 3.5.x называется `openssl`, soname `libssl.so.17` совпадает). Нужно проверить, что `openssl35`
доступен в репозитории OPNsense 26.7.10: `pkg search -x '^openssl35'`.

## Этап 2. Приёмка плагина на тестовой OPNsense

Нужен снимок VM. Два тестовых backend'а прямо на OPNsense (Python уже есть):

```sh
mkdir -p /tmp/b1 /tmp/b2; echo backend-1 > /tmp/b1/index.html; echo backend-2 > /tmp/b2/index.html
python3 -m http.server 3000 --bind 127.0.0.1 -d /tmp/b1 &
python3 -m http.server 3001 --bind 127.0.0.1 -d /tmp/b2 &
```

Настройки по умолчанию: слушает 127.0.0.1:8080, имя `app.opnsense.local`, backend 127.0.0.1:3000.
Проверка запроса: `curl -si -H "Host: app.opnsense.local" http://127.0.0.1:8080/`.
Состояние: `sockstat -4l | grep -i angie; service os_angie status; ls -l /usr/local/etc/angie/`.

| # | Действие | Ожидание |
|---|---|---|
| 1 | После `pkg add`, до включения | `sockstat` без angie, `service os_angie status` — not running |
| 2 | Включить, Save, Apply | curl возвращает `backend-1` |
| 3 | backend порт 3001, Save, Apply | curl возвращает `backend-2` |
| 4 | backend порт 3000, Save (без Apply) | curl по-прежнему `backend-2`; в UI предупреждение о неприменённых изменениях |
| 5 | backend host `nonexistent.invalid`, Save, Apply | Apply сообщает ошибку (`host not found in upstream`), curl по-прежнему отвечает старым backend'ом, активный конфиг не изменён |
| 6 | Отключить, Apply; занять порт: `python3 -m http.server 8080 --bind 127.0.0.1 &`; включить, Save, Apply | Apply с ошибкой (`Address already in use`), чужой процесс жив, ложного успеха нет |
| 7 | Освободить порт, включить, Apply; затем отключить, Apply; `pgrep -lf angie`; перезагрузка с включённым и применённым | отключение гасит только os-angie; после перезагрузки состояние по последнему Apply |
| 8 | `pkg delete os-angie` | `pgrep -lf angie` пуст, `/etc/rc.conf.d/os_angie` удалён, WebGUI и остальные службы работают |

При ошибке приложить: действие, вывод UI, `tail -30 /var/log/angie/os-angie-error.log`,
`ls -l /usr/local/etc/angie/ /etc/rc.conf.d/`, блок PHP Errors из окна ошибки (если был).

### Результаты приёмки (OPNsense 26.7.10, FreeBSD 15.1, тестовая VM)

Пакеты: `angie-1.12.6`, `os-angie-0.1.0_1` (сборки CI из ветки `ci/build-plugin`).

| # | Результат | Примечание |
|---|---|---|
| 1 | пройден | после установки Angie не слушает порт |
| 2 | пройден | `backend-1` через прокси на 8080 |
| 3 | пройден | смена backend и Apply меняют ответ |
| 4 | пройден | Save без Apply не меняет ответ |
| 5 | пройден | `host not found in upstream`, активный конфиг не тронут |
| 6 | пройден | `Address already in use`, чужие процессы живы, `rc.conf.d` и конфиг откатились, ложного успеха нет |
| 7 | пройден | включено+Apply: Angie стартует сам после перезагрузки; отключено+Apply: после перезагрузки не запущен, `rc.conf.d` = NO |
| 8 | пройден частично | `pkg delete os-angie` удалил `rc.conf.d/os_angie`, процессов нет, `angie` остался; удаление проверено при выключенном Angie, при запущенном экземпляре — отдельная проверка |

Найдено и исправлено при приёмке: ошибочный класс `Core\Util` (нужен `Firewall\Util`); `getBase` для
контейнера вместо унаследованных get/set и префикс `angie.` в id полей формы; отключение не
должно зависеть от проверки кандидата (иначе сломанный backend мешал остановке).

Известное ограничение: хук `+PRE_DEINSTALL` срабатывает и при обновлении пакета (`pkg upgrade`):
экземпляр останавливается, `rc.conf.d/os_angie` удаляется, после обновления нужен Apply.
Файлы `os-angie.conf` и `os-angie.applied.json` остаются в `/usr/local/etc/angie/` (создаются
скриптом, не пакетом), секция `OPNsense/Angie` остаётся в config.xml (поведение плагинов OPNsense).

## Этап 2 (дизайн) → Приёмка «Основа» (сайты, маршруты, модули) на OPNsense

Версия плагина 0.2.1 (модель 1.1.0). Меню Services → Angie: Overview, Sites (имя сайта открывает страницу сайта с вкладками General / Backends / Routes / Headers / Advanced), Modules, Settings; на каждой странице полоса с предупреждением о неприменённых изменениях, «What changes» и Apply. Перед началом снимок VM. Для обновления поставьте пакет поверх:
`pkg add ./os-angie-0.2.1.pkg` (без `-f`; зависимость `angie` уже стоит) (при установке миграция переносит прежнюю единственную настройку
в сайт `default`). Тестовые backend'ы на OPNsense:
```sh
mkdir -p /tmp/b1 /tmp/b2; echo backend-1 > /tmp/b1/index.html; echo backend-2 > /tmp/b2/index.html
python3 -m http.server 18001 --bind 127.0.0.1 -d /tmp/b1 &
python3 -m http.server 18002 --bind 127.0.0.1 -d /tmp/b2 &
```

| # | Действие | Ожидание |
|---|---|---|
| M | Открыть Services → Angie → Sites после обновления со старой настройкой, открыть сайт `default` | Сайт `default`; на вкладке Backends один backend, на Routes таблица пуста (маршрут `/` неявный); ошибок PHP нет |
| 1 | Два сайта `one.test` и `two.test` на `127.0.0.1:8080`, backend'ы 18001 и 18002; Apply; `curl -H "Host: one.test" http://127.0.0.1:8080/` и `two.test` | `backend-1` и `backend-2` |
| 2 | Сайту `one.test` добавить второй backend `127.0.0.1:18999` (никто не слушает); Apply; 10 запросов | все 10 ответов `backend-1`, ошибок нет |
| 3 | Маршрут `/api/` сайта `one.test` с целевым сайтом `two.test`; маршрут `/old/` redirect на `https://example.com/new/`; маршрут exact `/healthz` return `200 ok` | `/api/x` отдаёт `backend-2`, `/old/` даёт 301 с Location, `/healthz` даёт `ok` |
| 4 | Маршрут с WebSocket и `client_max_body_size 100m`; загрузка файла 50 МБ через прокси (`curl -T`) | загрузка проходит |
| 5 | В «Extra server directives» сайта: `add_header X-Test 1;` и `load_module x.so;` | первое сохраняется, второе отклоняется при сохранении сообщением в диалоге |
| 6 | В тех же директивах `proxy_pass_request_bodyy on;` (несуществующая) | Save проходит, «Validate» и Apply сообщают `[emerg] unknown directive`, работающая конфигурация цела |
| 7 | Кнопки «Show configuration», «What changes», «Validate» | показывают то, что затем применяет Apply; «Validate» ничего не меняет |
| 8 | Два сайта с одним именем хоста на одном адресе | при сохранении ошибка «already used by site …» |
| 9 | Сайт на порту, который занят чужим процессом (`python3 -m http.server 8090 &`) | баннер конфликтов показывает процесс; Apply сообщает `Address already in use`, чужой процесс жив |
| 10 | Вкладка Modules: «Show installed modules», добавить модуль, Apply | неподходящий по версии модуль отклоняется (`angie -t`) с откатом; без модулей список пуст |
| 11 | Критерии 1–8 приёмки MVP (занятый порт, отключение, перезагрузка, удаление) | как раньше |

Если шаг не прошёл: действие, текст из UI, блок PHP Errors (если есть окно ошибки),
`tail -30 /var/log/angie/os-angie-apply.log`, `/usr/local/etc/angie/os-angie.conf`.
