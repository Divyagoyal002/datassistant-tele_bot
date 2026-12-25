import asyncio
import logging
from datetime import date

from src.search import search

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
    context.user_data.pop("watch", None)
    remove_jobs(context.job_queue, user)
    logger.info("User %s stopped watching", user)
    await update.message.reply_text("Stopped watching.")


async def check_watch(context):
    item = context.user_data.get("watch")
    if not item:
        return

    try:
        results = await asyncio.to_thread(search, item["query"])
    except Exception:
        logger.exception("Watch search failed for user %s", context.job.user_id)
        return

    new = [(title, link) for title, link in results if link not in item["seen"]]
    if not new:
        logger.info("No new results for user %s", context.job.user_id)
        return

    text = "\n\n".join(f"{title}\n{link}" for title, link in new)[:3800]
    await context.bot.send_message(
        context.job.chat_id, f"New results for {item['query']}:\n\n{text}"
    )
    item["seen"] = (item["seen"] + [link for _, link in new])[-200:]
    context.user_data["last"] = text
    logger.info("Sent %d new results to user %s", len(new), context.job.user_id)


async def restore_watches(app):
    """Reschedule saved watches after a restart."""
    for user_id, data in app.user_data.items():
        if "watch" in data:
            schedule(app.job_queue, user_id, data["watch"]["chat_id"])