import asyncio
import logging
import re
from datetime import date

import lxml.html
from telegram.error import Forbidden, TelegramError

from src.scraper import fetch

logger = logging.getLogger("bot.track")

INTERVAL = 60 * 60  # seconds
MAX_PAGES = 5  # per user
MAX_STARTS_PER_DAY = 10
MAX_LINES = 2000
FAILS_BEFORE_WARNING = 3

SKIP = ("script", "style", "noscript", "svg", "nav", "header", "footer")
BLOCKS = ("p", "div", "li", "tr", "td", "th", "br", "section", "article",
          "h1", "h2", "h3", "h4", "h5", "h6", "dt", "dd", "option", "button")
NOISE = re.compile(r"\b(ago|just now)\b", re.IGNORECASE)


def page_lines(url):
    """Return the visible text of a page as a list of unique lines."""
    html = fetch(url)
    if not html.strip():
        return []
    # Bytes, because lxml rejects text that has its own encoding declaration
    parser = lxml.html.HTMLParser(encoding="utf-8")
    root = lxml.html.fromstring(html.encode("utf-8"), parser=parser)
    body = root.find("body")
    if body is None:
        body = root
    for element in list(body.iter(*SKIP)):
        if element.getparent() is not None:
            element.drop_tree()
    for element in body.iter(*BLOCKS):
        element.text = "\n" + (element.text or "")
        element.tail = "\n" + (element.tail or "")
    lines = (" ".join(line.split()) for line in body.text_content().splitlines())
    return list(dict.fromkeys(l for l in lines if l and not NOISE.search(l)))[:MAX_LINES]


def describe_changes(old, new):
    old_set, new_set = set(old), set(new)
    added = [line for line in new if line not in old_set]
    removed = [line for line in old if line not in new_set]
    parts = []
    for heading, lines in (("Now on the page:", added), ("No longer there:", removed)):
        if lines:
            shown = [f"• {line[:200]}" for line in lines[:7]]
            if len(lines) > 7:
                shown.append(f"...and {len(lines) - 7} more")
            parts.append(heading + "\n" + "\n".join(shown))
    return "\n\n".join(parts)


async def track(update, context):
    user = update.effective_user.id
    data, today = context.user_data, date.today()
    tracks = data.setdefault("tracks", {})
    if not context.args:
        pages = "\n".join(f"{n}. {url}" for n, url in enumerate(tracks, 1))
        await update.message.reply_text(
            f"Tracking:\n{pages}\n\nSend /untrack <number> to stop one." if pages
            else "Usage: /track <url>"
        )
        return

    url = context.args[0]
    if "://" not in url:
        url = "https://" + url
    if len(url) > 500:
        await update.message.reply_text("That link is too long.")
        return
    if url in tracks:
        await update.message.reply_text("You are already tracking that page.")
        return
    if len(tracks) >= MAX_PAGES:
        await update.message.reply_text(f"You can track {MAX_PAGES} pages. Use /untrack first.")
        return
    if data.get("track_day") != today:
        data.update(track_day=today, track_starts=0)
    if data["track_starts"] >= MAX_STARTS_PER_DAY:
        await update.message.reply_text("Daily limit reached. Try tomorrow.")
        return
    data["track_starts"] += 1

    try:
        lines = await asyncio.to_thread(page_lines, url)
    except Exception as e:
        logger.warning("Could not track a page for user %s: %s", user, type(e).__name__)
        await update.message.reply_text(f"Could not open that page: {type(e).__name__}")
        return
    if not lines:
        await update.message.reply_text("I found no readable text on that page, so I can't track it.")
        return

    tracks[url] = {"chat_id": update.effective_chat.id, "lines": lines, "fails": 0}
    logger.info("User %s is tracking %s", user, url)
    await update.message.reply_text(
        f"Tracking: {url}\nI'll check it every hour and message you when it changes."
    )


async def untrack(update, context):
    tracks = context.user_data.get("tracks", {})
    choice = context.args[0] if context.args else ""
    if not re.fullmatch(r"[1-9]", choice) or int(choice) > len(tracks):
        await update.message.reply_text("Send /track to see the numbers, then /untrack <number>")
        return
    url = list(tracks)[int(choice) - 1]
    del tracks[url]
    logger.info("User %s stopped tracking %s", update.effective_user.id, url)
    await update.message.reply_text(f"Stopped tracking: {url}")


async def check_page(bot, tracks, url):
    item = tracks[url]
    try:
        lines = await asyncio.to_thread(page_lines, url)
        if not lines:
            raise ValueError("No readable text")
    except Exception as e:
        logger.warning("Could not check %s: %s", url, type(e).__name__)
        item["fails"] += 1
        if item["fails"] == FAILS_BEFORE_WARNING and tracks.get(url) is item:
            await bot.send_message(
                item["chat_id"], f"I can't open this page right now, but I'll keep trying:\n{url}"
            )
        return

    if tracks.get(url) is not item:
        return  # the user sent /untrack during the check
    item["fails"] = 0
    changes = describe_changes(item["lines"], lines)
    if changes:
        await bot.send_message(item["chat_id"], f"Page changed: {url}\n\n{changes}")
        item["lines"] = lines  # saved only after the message is sent
        logger.info("Change found on %s", url)


async def check_tracks(context):
    app = context.application
    for user, data in list(app.user_data.items()):
        tracks = data.get("tracks")
        if not tracks:
            continue
        for url in list(tracks):
            if url not in tracks:
                continue
            try:
                await check_page(context.bot, tracks, url)
            except Forbidden:
                logger.info("User %s blocked the bot, removing tracked pages", user)
                tracks.clear()
                break
            except TelegramError as e:
                logger.warning("Could not message user %s: %s", user, e)
        app.mark_data_for_update_persistence(user_ids=user)


def start_tracking(app):
    app.job_queue.run_repeating(check_tracks, interval=INTERVAL, first=60, name="track")