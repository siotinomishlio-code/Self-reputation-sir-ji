from telethon.sessions import StringSession
from telethon import TelegramClient
import time

from config import (
    API_ID, API_HASH, BOT_TOKEN, FAKE_HITS_ENABLED,
    init_db, sync_channel_runtime, _sync_admins, notify_owner_alert
)
import engines
import gateways
import handlers


if __name__ == "__main__":
    init_db()
    sync_channel_runtime()
    _sync_admins()
    print("🔥 BOT RUNNER V2 ENGAGED (MODULAR MAIN.PY) 🔥")

    retry_count = 0
    max_retries = 9999
    client = engines.bot

    while retry_count < max_retries:
        try:
            if not client.is_connected():
                client.start(bot_token=BOT_TOKEN)
            if FAKE_HITS_ENABLED:
                client.loop.create_task(handlers.start_fake_hits())
            client.run_until_disconnected()
            break
        except KeyboardInterrupt:
            print("🛑 Bot stopped manually.")
            break
        except Exception as e:
            retry_count += 1
            error_str = str(e)
            print(f"💥 Bot crashed: {error_str}")
            try:
                if client.is_connected():
                    client.loop.run_until_complete(
                        notify_owner_alert("BOT ERROR", f"Crash #{retry_count}: {error_str[:220]}", force=True)
                    )
            except Exception:
                pass
            if "authorization key" in error_str.lower() or "auth key" in error_str.lower():
                print("⚠️ Auth key conflict detected — rebuilding fresh TelegramClient...")
                try:
                    if client.is_connected():
                        client.loop.run_until_complete(client.disconnect())
                except Exception:
                    pass
                client = TelegramClient(StringSession(), API_ID, API_HASH)
                engines.bot = client
                time.sleep(3)
            elif "FloodWaitError" in error_str or "429" in error_str:
                time.sleep(5)
            else:
                time.sleep(10)