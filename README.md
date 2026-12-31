<div align="center">

<img src="bot/assets/banner.jpg" alt="Ukrainian Converter" width="720">

# Ukrainian Converter

A Telegram bot that turns a link into a video or photo you can save.

[![Telegram](https://img.shields.io/badge/Telegram-@ukrainian__convertor__bot-7A4DFF?logo=telegram&logoColor=white)](https://t.me/ukrainian_convertor_bot)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3B2A7A?logo=python&logoColor=white)
![aiogram 3](https://img.shields.io/badge/aiogram-3-3B2A7A)
![yt-dlp](https://img.shields.io/badge/yt--dlp-FF6B57)

**English** · [Українська](README.uk.md)

</div>

The bot talks to people in Ukrainian. All of its messages are in [`bot/texts.py`](bot/texts.py).

## Features

- Recognises the site from the link, including the short links that phones share.
- Lets you choose the quality and sends an MP4 of up to 50 MB.
- Detects whether a TikTok or Pinterest post is a video or photos. Several photos arrive as an album.
- Adds the post's description, author and tags.
- Limits requests per person, so the server has room for everyone.

| Site | Video | Photo |
| --- | :---: | :---: |
| TikTok | ✅ | ✅ |
| Pinterest | ✅ | ✅ |
| Instagram | ✅ | |
| Facebook | ✅ | |
| X (Twitter) | ✅ | |
| Reddit | ✅ | |
| Snapchat Spotlight | ✅ | |

The post must be public. Sites sometimes restrict access from cloud servers, so some links may not work. This is also why YouTube is not supported.

## How it works

```mermaid
flowchart LR
    A["Link"] --> B{"What is in the post?"}
    B -->|video| C["Choose quality"]
    C --> D["yt-dlp and ffmpeg"]
    B -->|photos| E["gallery-dl"]
    D --> F["Telegram"]
    E --> F
```

## Run it on your computer

1. In Telegram, open [@BotFather](https://t.me/BotFather), send `/newbot`, then choose a name and a free username that ends in `bot`. Copy the token and never show it to anyone.
2. Install the required programs:
   - **Windows:** open PowerShell and run `winget install Python.Python.3.12` and `winget install Gyan.FFmpeg`.
   - **Mac:** with [Homebrew](https://brew.sh), run `brew install python ffmpeg`.
   - **Ubuntu 24.04 or newer:** `sudo apt install python3 python3-venv ffmpeg`.
3. Start the bot:
   - **Windows:** double-click `start.bat`. The `.env` file opens: paste the token after `BOT_TOKEN=`, save and close Notepad.
   - **Mac or Linux:** run `sh start.sh`, paste the token into the `.env` file and run the command again.
4. When you see "The bot is running", send it a link.

The bot answers while this window is open and the computer is awake. Run only one copy of the bot at a time.

## Troubleshooting

Restart the bot first. It updates yt-dlp and gallery-dl on every start, which is the most common fix after a site changes. The cause of an error is shown in the bot's window.

## Settings

In the `.env` file, `DAILY_LIMIT` sets how many downloads one person gets per day, and `MAX_PARALLEL` sets how many are processed at the same time.

## Run it on a server (Ubuntu 24.04)

Copy the project folder to the server and run `sudo sh ukrainian-converter/install-server.sh`. The script asks for the token and starts the bot, which also starts again after a reboot. To update the bot, copy the new version and run the same command.

- Logs: `sudo journalctl -u ukrainian-converter -n 50`
- Stop: `sudo systemctl stop ukrainian-converter`
- Change the token: `sudo nano /opt/ukrainian-converter/.env`, then `sudo systemctl restart ukrainian-converter`

While the bot runs on a server, do not run it on your computer too.

## Project structure

```
bot/
  handlers.py     menu, buttons and sending
  downloader.py   videos: quality and download
  photos.py       photos from TikTok and Pinterest
  links.py        supported sites
  captions.py     caption under a video or photo
  texts.py        everything the bot says
  limits.py       limits per person
  profile.py      the bot's avatar and description
tests/            automated tests
install-server.sh installs and updates the bot on a server
```

## Tests

```
pip install -r requirements-dev.txt
pytest
```

## Responsible use

Download only your own content or content you have permission to use.
