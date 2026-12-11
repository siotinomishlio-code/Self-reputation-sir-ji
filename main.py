import asyncio
import re
import time
from telethon.errors import FloodWaitError

from config import (
    bot, BOT_TOKEN, REPLICA_ID, FAKE_HITS_ENABLED,
    init_db, sync_channel_runtime,
)
import engines
import gateways
import handlers


def _ensure_event_loop():
    try:
        loop = asyncio.get_event_loop()
        if loop.is_closed():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
        return loop
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        return loop


def run_bot():
    init_db()
    sync_channel_runtime()
    loop = _ensure_event_loop()
    print(f"🔥 BOT RUNNER V2 ENGAGED (REPLICA={REPLICA_ID}) 🔥", flush=True)

    while True:
        try:
            if not bot.is_connected():
                bot.start(bot_token=BOT_TOKEN)
            else:
                if not bot.loop.is_running():
                    bot.loop.run_until_complete(bot.connect())
                    if not bot.loop.run_until_complete(bot.is_user_authorized()):
                        bot.start(bot_token=BOT_TOKEN)

            if FAKE_HITS_ENABLED:
                bot.loop.create_task(handlers.start_fake_hits())

            print("✅ Bot connected & listening for updates...", flush=True)
            bot.run_until_disconnected()
            break
        except KeyboardInterrupt:
            print("🛑 Bot stopped manually.", flush=True)
            break
        except FloodWaitError as fw:
            wait_sec = max(1, int(getattr(fw, "seconds", 30))) + 2
            print(f"⏳ FloodWaitError: waiting {wait_sec}s...", flush=True)
            time.sleep(wait_sec)
        except Exception as exc:
            err_msg = str(exc)
            print(f"💥 Bot error: {err_msg}", flush=True)

            m_wait = re.search(r"A wait of (\d+) seconds is required", err_msg)
            if m_wait:
                wait_sec = max(1, int(m_wait.group(1))) + 2
                print(f"⏳ Rate limit wait: sleeping {wait_sec}s...", flush=True)
                time.sleep(wait_sec)
                continue

            if "not registered in the system" in err_msg.lower() or "authorization key" in err_msg.lower():
                print("⚠️ Auth key reset — reconnecting fresh...", flush=True)
                try:
                    if bot.is_connected():
                        bot.disconnect()
                except Exception:
                    pass
                time.sleep(5)
                continue

            time.sleep(5)


if __name__ == "__main__":
    run_bot()
