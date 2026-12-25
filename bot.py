import asyncio
import logging
import os
import re
import secrets
import time
from datetime import date
from utils.formatter import to_html
from telegram import Update
from telegram.error import BadRequest, NetworkError, TelegramError
from telegram.ext import Application, CommandHandler, PicklePersistence, filters
from src.watch import restore_watches, unwatch, watch
from src.track import start_tracking, track, untrack
from config import BOT_TOKEN
from src.emailer import send_email
from utils.logging_config import setup_logging
from src.scraper import scrape
from src.search import search
from src.summarizer import summarize

setup_logging()
logger = logging.getLogger("bot")

last_used = {}
sent = {"day": None, "count": 0}


def too_fast(user_id):
    now = time.monotonic()
    if now - last_used.get(user_id, float("-inf")) < 10:
        logger.warning("Rate limit hit by user %s", user_id)
        return True
    last_used[user_id] = now
    return False


def mask(email):
    name, domain = email.split("@", 1)
    return f"{name[:2]}***@{domain}"


async def on_error(update, context):
    error = context.error
    # BadRequest is a kind of NetworkError, but it means a bug, not a bad connection
    if isinstance(error, NetworkError) and not isinstance(error, BadRequest):
        logger.warning("Network problem: %s", error)
        return
    logger.error("Unhandled error", exc_info=error)
    if isinstance(update, Update) and update.effective_message:
        try:
            await update.effective_message.reply_text("Something went wrong. Please try again.")
        except TelegramError:
            logger.warning("Could not tell the user about the error")


async def start(update, context):
    logger.info("User %s started the bot", update.effective_user.id)
    await update.message.reply_text(
        "Commands: \n"
        "/search <keyword> - search and summarize the top pages\n"
        "/scrape <url> - summarize one page\n"
        "/watch <keyword> - send new links every 6 hours\n"
        "/unwatch - stop watching\n"
        "/track <url> - tell you when a page changes\n"
        "/untrack <number> - stop tracking a page\n"
        "/setemail <email> - add your email\n"
        "/verify <code> - confirm your email\n"
        "/email - email your latest result"
    )


async def search_command(update, context):
    user = update.effective_user.id
    query = " ".join(context.args)
    if not query:
        await update.message.reply_text("Usage: /search <keyword>")
        return
    if too_fast(user):
        await update.message.reply_text("Please try again in 10 seconds.")
        return

    logger.info("Search requested by user %s: %r", user, query)
    await update.message.reply_text("Searching and reading the top pages...")
    try:
        results = await asyncio.to_thread(search, query)
    except Exception:
        logger.exception("Search failed for user %s", user)
        await update.message.reply_text("Search failed. Try again.")
        return
    
    texts = await asyncio.gather(
        *(asyncio.to_thread(scrape, link) for _, link in results),
        return_exceptions=True,
    )

    pages, sources = [], []
    for (title, link), text in zip(results, texts):
        if isinstance(text, Exception):
            logger.warning("Skipping %s: %s", link, type(text).__name__)
            continue
        if text:
            number = len(pages) + 1
            pages.append(f"[{number}] {title[:150]}\n{text[:3800]}")
            sources.append(f"[{number}] {title}\n{link}")
        if len(pages) == 3:
            break

    if not pages:
        await update.message.reply_text("Could not read any of the results.")
        return

    try:
        summary = await asyncio.to_thread(summarize, "\n\n".join(pages), query)
    except Exception:
        logger.exception("Summary failed for user %s", user)
        summary = "AI summary unavailable."

    result = f"{summary[:2500]}\n\nSources:\n" + "\n\n".join(sources)
    result = result[:3800]
    context.user_data["last"] = result
    await update.message.reply_text(to_html(result), parse_mode="HTML")
    logger.info("Search summary sent to user %s (%d pages)", user, len(pages))


async def scrape_command(update, context):
    user = update.effective_user.id
    if not context.args:
        await update.message.reply_text("Usage: /scrape <url>")
        return
    url = context.args[0]
    logger.info("Scrape requested by user %s: %s", user, url)
    if too_fast(user):
        await update.message.reply_text("Please try again in 10 seconds.")
        return

    await update.message.reply_text("Scraping...")
    try:
        text = await asyncio.to_thread(scrape, url)
    except Exception as e:
        logger.exception("Scrape failed for user %s", user)
        await update.message.reply_text(f"Could not scrape that page: {type(e).__name__}")
        return
    if not text:
        logger.warning("No text extracted for user %s", user)
        await update.message.reply_text("No text found.")
        return
    logger.info("Scrape for user %s extracted %d characters", user, len(text))

    try:
        result = await asyncio.to_thread(summarize, text)
        logger.info("Summary generated for user %s", user)
    except Exception:
        logger.exception("Summary failed for user %s, sending page text", user)
        result = "AI summary unavailable. Page text:\n\n" + text

    result = f"{result[:3500]}\n\nSource: {url}"
    context.user_data["last"] = result
    await update.message.reply_text(to_html(result), parse_mode="HTML")
    logger.info("Scrape result sent to user %s", user)


async def setemail(update, context):
    user = update.effective_user.id
    email = context.args[0] if context.args else ""
    if not re.fullmatch(r"[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+", email):
        await update.message.reply_text("Usage: /setemail you@example.com")
        return
    logger.info("User %s requested verification for %s", user, mask(email))

    data, today = context.user_data, date.today()
    if data.get("day") != today:
        data.update(day=today, requests=0)
    if sent["day"] != today:
        sent.update(day=today, count=0)
    if data["requests"] >= 3 or sent["count"] >= 50:
        logger.warning("Verification limit reached for user %s", user)
        await update.message.reply_text("Daily limit reached. Try tomorrow.")
        return
    data["requests"] += 1
    sent["count"] += 1

    code = f"{secrets.randbelow(1_000_000):06d}"
    try:
        await asyncio.to_thread(send_email, email, "Verification code", f"Your code: {code}")
    except Exception:
        logger.exception("Could not send verification email for user %s", user)
        await update.message.reply_text("Could not send the email.")
        return
    data.update(pending=email, code=code, tries=0)
    logger.info("Verification code sent for user %s", user)
    await update.message.reply_text("Code sent. Reply with /verify <code>")


async def verify(update, context):
    user = update.effective_user.id
    data = context.user_data
    if "code" not in data or data["tries"] >= 5:
        logger.warning("No active verification code for user %s", user)
        await update.message.reply_text("Request a new code with /setemail")
        return
    data["tries"] += 1
    if context.args == [data["code"]]:
        data["email"] = data["pending"]
        del data["code"]
        logger.info("Email verified for user %s", user)
        await update.message.reply_text("Email verified.")
    else:
        logger.warning("Wrong code from user %s (attempt %d)", user, data["tries"])
        await update.message.reply_text("Wrong code.")


async def email_command(update, context):
    user = update.effective_user.id
    data, today = context.user_data, date.today()
    logger.info("Email requested by user %s", user)
    if "email" not in data:
        await update.message.reply_text("First use /setemail you@example.com")
        return
    if not data.get("last"):
        await update.message.reply_text("Nothing to send. Use /search or /scrape first.")
        return

    if data.get("mail_day") != today:
        data.update(mail_day=today, mails=0)
    if sent["day"] != today:
        sent.update(day=today, count=0)
    if data["mails"] >= 5 or sent["count"] >= 50:
        logger.warning("Email limit reached for user %s", user)
        await update.message.reply_text("Daily limit reached. Try tomorrow.")
        return
    data["mails"] += 1
    sent["count"] += 1

    try:
        await asyncio.to_thread(send_email, data["email"], "Your bot results", data["last"])
    except Exception:
        logger.exception("Could not send results email for user %s", user)
        await update.message.reply_text("Could not send the email.")
        return
    logger.info("Results for user %s emailed to %s", user, mask(data["email"]))
    await update.message.reply_text("Email sent. Check your spam folder too.")


async def on_startup(app):
    await restore_watches(app)
    start_tracking(app)


def main():
    persistence = PicklePersistence(
        filepath=os.environ.get("DATA_FILE", "bot_data.pkl"), update_interval=10
    )
    app = (
        Application.builder()
        .token(BOT_TOKEN)
        .persistence(persistence)
        .concurrent_updates(8)
        .post_init(on_startup)
        .build()
    )
    commands = {
        "start": start,
        "search": search_command,
        "scrape": scrape_command,
        "setemail": setemail,
        "verify": verify,
        "email": email_command,
        "watch": watch,
        "unwatch": unwatch,
        "track": track,
        "untrack": untrack,
    }
    for name, handler in commands.items():
        app.add_handler(CommandHandler(name, handler, filters=filters.UpdateType.MESSAGE))
    app.add_error_handler(on_error)
    logger.info("Bot started, polling for updates")
    app.run_polling()


if __name__ == "__main__":
    main()