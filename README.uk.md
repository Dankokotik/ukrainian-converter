<div align="center">

<img src="bot/assets/banner.jpg" alt="Ukrainian Converter" width="720">

# Ukrainian Converter

Telegram-бот, який за посиланням повертає відео або фото, готове до збереження.

[![Telegram](https://img.shields.io/badge/Telegram-@ukrainian__convertor__bot-7A4DFF?logo=telegram&logoColor=white)](https://t.me/ukrainian_convertor_bot)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3B2A7A?logo=python&logoColor=white)
![aiogram 3](https://img.shields.io/badge/aiogram-3-3B2A7A)
![yt-dlp](https://img.shields.io/badge/yt--dlp-FF6B57)

[English](README.md) · **Українська**

</div>

## Що вміє

- Сам впізнає сайт за посиланням, зокрема короткі посилання з телефону.
- Дає обрати якість і надсилає MP4 до 50 МБ.
- У TikTok і Pinterest сам визначає, відео це чи фото. Кілька фото надсилає альбомом.
- Додає до допису опис, автора й теги.
- Обмежує кількість запитів на людину, щоб сервера вистачало всім.

| Сайт | Відео | Фото |
| --- | :---: | :---: |
| TikTok | ✅ | ✅ |
| Pinterest | ✅ | ✅ |
| Instagram | ✅ | |
| Facebook | ✅ | |
| X (Twitter) | ✅ | |
| Reddit | ✅ | |
| Snapchat Spotlight | ✅ | |

Допис має бути відкритим для всіх. Сайти часом обмежують доступ із хмарних серверів, тому окремі посилання можуть не спрацювати. YouTube не підтримується саме з цієї причини.

## Як це працює

```mermaid
flowchart LR
    A["Посилання"] --> B{"Що в дописі?"}
    B -->|відео| C["Вибір якості"]
    C --> D["yt-dlp і ffmpeg"]
    B -->|фото| E["gallery-dl"]
    D --> F["Telegram"]
    E --> F
```

## Запуск на комп'ютері

1. У Telegram відкрийте [@BotFather](https://t.me/BotFather), надішліть `/newbot`, задайте ім'я `Ukrainian Converter` і вільний username, що закінчується на `bot`. Скопіюйте токен. Нікому його не показуйте.
2. Встановіть програми:
   - **Windows:** відкрийте PowerShell і виконайте `winget install Python.Python.3.12` та `winget install Gyan.FFmpeg`.
   - **Mac:** з [Homebrew](https://brew.sh) виконайте `brew install python ffmpeg`.
   - **Ubuntu 24.04 і новіші:** `sudo apt install python3 python3-venv ffmpeg`.
3. Запустіть бота:
   - **Windows:** двічі клацніть `start.bat`. Відкриється файл `.env`: впишіть токен після `BOT_TOKEN=`, збережіть і закрийте Блокнот.
   - **Mac або Linux:** виконайте `sh start.sh`, впишіть токен у файл `.env` і виконайте команду ще раз.
4. Коли побачите «The bot is running», надішліть йому посилання.

Бот відповідає, поки це вікно відкрите, а комп'ютер увімкнений і не спить. Запускайте лише одну копію бота.

## Якщо щось не працює

Спершу перезапустіть бота: під час запуску він оновлює yt-dlp і gallery-dl, а це найчастіше й допомагає після змін на сайтах. Причину помилки видно у вікні бота.

## Налаштування

У файлі `.env`: `DAILY_LIMIT` обмежує кількість відео на день для однієї людини, `MAX_PARALLEL` задає, скільки відео обробляється одночасно.

## Запуск на сервері (Ubuntu 24.04)

Скопіюйте архів на сервер, розпакуйте й виконайте `sudo sh ukrainian-converter/install-server.sh`. Скрипт запитає токен і запустить бота. Після перезавантаження сервера бот стартує сам. Щоб оновити бота, скопіюйте новий архів і виконайте ту саму команду.

- Журнал: `sudo journalctl -u ukrainian-converter -n 50`
- Зупинити: `sudo systemctl stop ukrainian-converter`
- Змінити токен: `sudo nano /opt/ukrainian-converter/.env`, потім `sudo systemctl restart ukrainian-converter`

Коли бот працює на сервері, не запускайте його одночасно на комп'ютері.

## Структура проєкту

```
bot/
  handlers.py     меню, кнопки й надсилання
  downloader.py   відео: якість і завантаження
  photos.py       фото з TikTok і Pinterest
  links.py        підтримувані сайти
  captions.py     підпис під відео чи фото
  texts.py        усі тексти бота
  limits.py       ліміти на людину
  profile.py      аватар і опис бота
tests/            автоматичні тести
install-server.sh встановлення й оновлення на сервері
```

## Тести

```
pip install -r requirements-dev.txt
pytest
```

## Відповідальність

Завантажуйте лише своє або те, на що маєте дозвіл автора.
