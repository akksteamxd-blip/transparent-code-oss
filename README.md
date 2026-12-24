# transparent-code-oss

Настраиваемая прозрачность для **Code - OSS** (пакет `code` в CachyOS/Arch): полупрозрачными становятся только фоны редактора, сайдбара, панели и терминала, а текст, иконки, курсор, рамки и важные виджеты остаются непрозрачными.

Репозиторий: https://github.com/akksteamxd-blip/transparent-code-oss

## Как это работает

1. В `/usr/lib/code/out/main.js` окно Electron создаётся с `transparent: true` и прозрачным `backgroundColor` (и прозрачным `titleBarOverlay`).
2. В `workbench.html` подключаются `transparency.css` и `transparency.js`, которые перекрашивают фоны частей интерфейса через `color-mix(... , transparent)`, не трогая цвет текста.
3. В `workbench.desktop.main.js` включается `allowTransparency` для xterm.js, чтобы фон терминала был прозрачным, а текст — нет.
4. В `/usr/lib/code/product.json` обновляются контрольные суммы изменённых файлов, чтобы Code - OSS не показывал предупреждение «installation appears to be corrupt».
5. `tco-main.js` читает настройки `transparentCodeOss.*` из `~/.config/Code - OSS/User/settings.json`, следит за их изменениями и передаёт значения в окна.
6. В niri правило `opacity 0.85` для `code-oss`/`code` отключается, а глобальный `blur` остаётся — он размывает обои под прозрачными участками окна.
7. Pacman hook `/etc/pacman.d/hooks/transparent-code-oss.hook` автоматически переприменяет патч после обновления пакета `code`.

## Установка

```bash
cd ~/transparent-code-oss
./install.sh
```

Потребуется `sudo` (пароль может запрашиваться). После установки полностью закройте все окна Code - OSS и запустите его заново.

## Настройка

Откройте настройки Code - OSS (`Ctrl+,`) и введите в поиске `transparentCodeOss`.
Также можно выполнить команду из палитры (`Ctrl+Shift+P`):
**Transparent Code OSS: Open Transparent Code OSS Settings**.

Все ключи пишутся в `~/.config/Code - OSS/User/settings.json` (область `application`):

| Ключ | По умолчанию | Что регулирует |
|---|---:|---|
| `transparentCodeOss.enabled` | `true` | Включить/выключить прозрачность |
| `transparentCodeOss.editorOpacity` | `0.82` | Фон редактора |
| `transparentCodeOss.sidebarOpacity` | `0.78` | Боковая и вспомогательная панели |
| `transparentCodeOss.panelOpacity` | `0.78` | Нижняя панель (кроме терминала) |
| `transparentCodeOss.terminalOpacity` | `0.78` | Встроенный терминал |
| `transparentCodeOss.titleBarOpacity` | `0.82` | Заголовок окна |
| `transparentCodeOss.statusBarOpacity` | `0.82` | Строка состояния |
| `transparentCodeOss.activityBarOpacity` | `0.78` | Панель активности слева |
| `transparentCodeOss.tabsOpacity` | `0.78` | Полоса вкладок |
| `transparentCodeOss.minimapOpacity` | `0.82` | Миникарта (использует opacity, т.к. рисуется на canvas) |
| `transparentCodeOss.widgetOpacity` | `1.0` | Важные виджеты: палитра команд, hover, suggest, меню, уведомления, поля ввода. `1.0` — полностью непрозрачные |

Значения — от `0.05` (почти полностью прозрачный фон) до `1.0` (непрозрачный).
Изменения применяются сразу после сохранения `settings.json` (без перезапуска).

Пример:

```jsonc
{
  "transparentCodeOss.editorOpacity": 0.80,
  "transparentCodeOss.sidebarOpacity": 0.72,
  "transparentCodeOss.terminalOpacity": 0.75,
  "transparentCodeOss.widgetOpacity": 1.0
}
```

## Обновления Code - OSS

Пакет `code` при обновлении перезаписывает файлы в `/usr/lib/code`. Установленный pacman hook запускает:

```bash
/usr/local/bin/transparent-code-oss apply
```

после установки/обновления пакета `code`. Патч идемпотентен и сам обновляет резервные копии оригиналов.

Проверить состояние вручную:

```bash
transparent-code-oss status
```

Если обновление почему-то прошло без hook (например, файлы заменили вручную), выполните:

```bash
transparent-code-oss apply
```

Резервные копии оригиналов лежат в `/var/lib/transparent-code-oss/backup/`.

## niri

В `~/.config/niri/cfg/rules.kdl` правила `window-rule` с `opacity 0.85` для `code-oss` и `code` закомментированы (резервная копия: `rules.kdl.bak-transparent-code-oss`). Общее правило `background-effect { blur true; xray false }` сохранено.

## Удаление

```bash
cd ~/transparent-code-oss
./uninstall.sh
```

Скрипт восстанавливает оригинальные файлы Code - OSS из резервных копий, удаляет расширение, hook и системные файлы. Правила niri остаются закомментированными — при желании верните `opacity` вручную.

## Файлы репозитория

- `install.sh` — установка
- `uninstall.sh` — удаление
- `patch.py` — применение/откат патча в `/usr/lib/code`
- `transparent-code-oss` — CLI-обёртка (`apply`, `uninstall`, `status`)
- `niri_disable_opacity.py` — отключение `opacity` для Code - OSS в niri
- `files/transparency.css`, `files/transparency.js` — рендерер
- `files/tco-main.js` — main-process мост настроек
- `extension/` — расширение для Settings UI
