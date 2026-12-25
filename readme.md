# Telegram Data Collection Bot

Looking something up often means opening five tabs and skimming each one. I built this bot to do that part for me: send it a keyword in Telegram, and it searches, reads the top pages and sends back a short summary with its sources. It can also email the result, so you can read it later.

## Try the bot

Open [@yourdataassistanbot](https://t.me/yourdataassistanbot) in Telegram, press **Start**, and send:

```
/search latest AI news
```

The bot currently runs on my own laptop, so it replies only while that's switched on and the bot is running. If you get no answer, please try again later.

Your verified email address and latest result are saved so the bot can send them to you, so please don't share anything sensitive. Summaries are written by AI and can be wrong, so check the sources for anything important.

## Commands

| Command | What it does |
|---|---|
| `/start` | Show the commands |
| `/search <keyword>` | Search, read the top pages and summarize them |
| `/scrape <url>` | Summarize one page |
| `/watch <keyword>` | Check every 6 hours and send new links |
| `/unwatch` | Stop watching |
| `/track <url>` | Check a page every hour and tell you what changed |
| `/untrack <number>` | Stop tracking a page |
| `/setemail <email>` | Send a verification code |
| `/verify <code>` | Verify your email |
| `/email` | Email your latest result |

## Run your own copy

1. Clone and install (Python 3.11):

   ```bash
   git clone https://github.com/Divyagoyal002/datassistant-tele_bot.git
   cd datassistant-tele_bot
   python -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. Create a `.env` file:

   ```
   BOT_TOKEN=            # from @BotFather
   GEMINI_API_KEY=       # from Google AI Studio
   TAVILY_API_KEY=       # from tavily.com
   BOT_EMAIL=            # Gmail account for the bot
   BOT_EMAIL_PASSWORD=   # Gmail App Password
   ```

3. Run:

   ```bash
   python bot.py
   ```

## Built with

Python, python-telegram-bot, Tavily, httpx, trafilatura, Gemini and Gmail SMTP.

## Safety

- Private network addresses are blocked when scraping.
- Requests and emails are rate limited.
- Emails go only to verified addresses.