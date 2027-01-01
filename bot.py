import os
import sqlite3
import logging
from datetime import datetime, timezone

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ChatMemberHandler,
    ContextTypes,
)

BOT_TOKEN = os.getenv("BOT_TOKEN")
CHANNEL_ID = os.getenv("CHANNEL_ID", "@ProxyYarMT")
ADMIN_IDS = {
    int(x.strip())
    for x in os.getenv("ADMIN_IDS", "").split(",")
    if x.strip().isdigit()
}
DB_PATH = os.getenv("DB_PATH", "growth.db")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def db():
    return sqlite3.connect(DB_PATH)


def setup_db():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS invites (
                link TEXT PRIMARY KEY,
                owner_id INTEGER NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS members (
                user_id INTEGER PRIMARY KEY,
                invited_by INTEGER,
                joined_at TEXT NOT NULL
            )
        """)


def is_admin(user_id):
    return user_id in ADMIN_IDS


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "سلام! به ProxyYar Growth Bot خوش آمدی 🚀\n\n"
        "برای دریافت لینک دعوت اختصاصی خودت دستور /link را بفرست.\n"
        "راهنما: /help"
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "دستورات ربات:\n"
        "/start - شروع\n"
        "/link - دریافت لینک دعوت اختصاصی\n"
        "/help - راهنما\n\n"
        "مدیر ربات:\n"
        "/stats - آمار اعضا و دعوت‌ها\n"
        "/promo - دریافت متن تبلیغاتی"
    )


async def link_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    try:
        invite = await context.bot.create_chat_invite_link(
            chat_id=CHANNEL_ID,
            name=f"invite-{user.id}",
            creates_join_request=False,
        )

        with db() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO invites VALUES (?, ?, ?)",
                (
                    invite.invite_link,
                    user.id,
                    datetime.now(timezone.utc).isoformat(),
                ),
            )

        await update.message.reply_text(
            "لینک دعوت اختصاصی شما:\n\n"
            f"{invite.invite_link}\n\n"
            "هر عضوی که با این لینک وارد کانال شود، "
            "به نام شما ثبت خواهد شد."
        )

    except Exception:
        logger.exception("Could not create invite link")
        await update.message.reply_text(
            "ساخت لینک ناموفق بود. لطفاً مطمئن شوید ربات در کانال ادمین است "
            "و اجازه ساخت لینک دعوت دارد."
        )


async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("این دستور مخصوص مدیر ربات است.")
        return

    with db() as conn:
        total = conn.execute(
            "SELECT COUNT(*) FROM members"
        ).fetchone()[0]

        invited = conn.execute(
            "SELECT COUNT(*) FROM members WHERE invited_by IS NOT NULL"
        ).fetchone()[0]

        top = conn.execute("""
            SELECT invited_by, COUNT(*)
            FROM members
            WHERE invited_by IS NOT NULL
            GROUP BY invited_by
            ORDER BY COUNT(*) DESC
            LIMIT 10
        """).fetchall()

    result = f"📊 آمار ربات\n\nعضویت‌های ثبت‌شده: {total}\nدعوت‌های ثبت‌شده: {invited}\n\nبرترین دعوت‌کنندگان:\n"

    for user_id, count in top:
        result += f"\n{user_id}: {count} نفر"

    await update.message.reply_text(result)


async def promo_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("این دستور مخصوص مدیر ربات است.")
        return

    await update.message.reply_text(
        "🚀 جدیدترین پروکسی‌های MTProto تلگرام\n"
        "⚡ پروکسی‌های تست‌شده و به‌روز\n\n"
        "برای دریافت پروکسی‌های جدید عضو کانال شوید:\n"
        "https://t.me/ProxyYarMT"
    )


async def member_update(update: Update, context: ContextTypes.DEFAULT_TYPE):
    change = update.chat_member

    if change.chat.username:
        channel = "@" + change.chat.username
    else:
        channel = str(change.chat.id)

    if channel.lower() != CHANNEL_ID.lower():
        return

    old_status = change.old_chat_member.status
    new_status = change.new_chat_member.status

    joined = (
        old_status in ("left", "kicked")
        and new_status in ("member", "administrator", "creator")
    )

    if not joined:
        return

    user = change.new_chat_member.user
    invite = change.invite_link
    inviter_id = None

    if invite:
        with db() as conn:
            row = conn.execute(
                "SELECT owner_id FROM invites WHERE link = ?",
                (invite.invite_link,),
            ).fetchone()

        if row:
            inviter_id = row[0]

    with db() as conn:
        conn.execute(
            """
            INSERT OR IGNORE INTO members
            (user_id, invited_by, joined_at)
            VALUES (?, ?, ?)
            """,
            (
                user.id,
                inviter_id,
                datetime.now(timezone.utc).isoformat(),
            ),
        )


def main():
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN is missing")

    setup_db()

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("link", link_command))
    app.add_handler(CommandHandler("stats", stats_command))
    app.add_handler(CommandHandler("promo", promo_command))
    app.add_handler(ChatMemberHandler(member_update, ChatMemberHandler.CHAT_MEMBER))

    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
