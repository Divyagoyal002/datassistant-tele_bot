import asyncio
import logging
from datetime import date
from src.search import search
from telegram.error import Forbidden

logger = logging.getLogger("bot.watch")

INTERVAL = 6 * 60 * 60  # seconds
MAX_STARTS_PER_DAY = 3  # protects the search quota


def schedule(job_queue, user_id, chat_id):
    job_queue.run_repeating(
        check_watch,
        interval=INTERVAL,
        first=5,
        user_id=user_id,
        chat_id=chat_id,
        name=f"watch-{user_id}",
    )


def remove_jobs(job_queue, user_id):
    for job in job_queue.get_jobs_by_name(f"watch-{user_id}"):
        job.schedule_removal()


async def watch(update, context):
    user = update.effective_user.id
    query = " ".join(context.args)
    if not query:
        await update.message.reply_text("Usage: /watch <keyword>")
        return

    data, today = context.user_data, date.today()
    if data.get("watch_day") != today:
        data.update(watch_day=today, watch_starts=0)
    if data["watch_starts"] >= MAX_STARTS_PER_DAY:
        await update.message.reply_text("Daily limit reached. Try tomorrow.")
        return
    data["watch_starts"] += 1

    chat_id = update.effective_chat.id
    data["watch"] = {"query": query, "chat_id": chat_id, "seen": []}
    remove_jobs(context.job_queue, user)
    schedule(context.job_queue, user, chat_id)
    logger.info("User %s is watching %r", user, query)
    await update.message.reply_text(f"Watching: {query}\nSend /unwatch to stop.")


async def unwatch(update, context):
    user = update.effective_user.id
    item = context.user_data.pop("watch", None)
    remove_jobs(context.job_queue, user)
    if not item:
        await update.message.reply_text("You are not watching anything.")
        return
    logger.info("User %s stopped watching", user)
    await update.message.reply_text(f"Stopped watching: {item['query']}")


async def check_watch(context):
    user = context.job.user_id
    item = context.user_data.get("watch")
    if not item:
        return

    try:
        results = await asyncio.to_thread(search, item["query"], recent=True)
    except Exception:
        logger.exception("Watch search failed for user %s", user)
        return
    if context.user_data.get("watch") is not item:
        return  # the user sent /unwatch or a new /watch during the search

    # Only links that fit are sent and marked as seen. The rest wait for the next check.
    entries, links, size = [], [], 0
    for title, link in results:
        if link in item["seen"] or len(link) > 1000:
            continue
        entry = f"{title[:200]}\n{link}"
        if size + len(entry) > 3500:
            break
        entries.append(entry)
        links.append(link)
        size += len(entry) + 2
    if not entries:
        logger.info("No new results for user %s", user)
        return

    text = f"New results for {item['query'][:200]}:\n\n" + "\n\n".join(entries)
    try:
        await context.bot.send_message(context.job.chat_id, text)
    except Forbidden:
        logger.info("User %s blocked the bot, removing the watch", user)
        context.user_data.pop("watch", None)
        remove_jobs(context.job_queue, user)
        return
    item["seen"] = (item["seen"] + links)[-200:]
    logger.info("Sent %d new results to user %s", len(links), user)

async def restore_watches(app):
    """Reschedule saved watches after a restart."""
    for user_id, data in app.user_data.items():
        if "watch" in data:
            schedule(app.job_queue, user_id, data["watch"]["chat_id"])