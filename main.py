import asyncio
import time
from telethon import TelegramClient
from telethon.sessions import StringSession
from telethon.errors import FloodWaitError

from config import (
    API_ID, API_HASH, BOT_TOKEN, SESSION_STRING, REPLICA_ID,
    OWNER_ID, FAKE_HITS_ENABLED,
    init_db, sync_channel_runtime, notify_owner_alert, premium_emoji,
)
import engines
import gateways
import handlers


def _create_client() -> TelegramClient:
    if SESSION_STRING:
        return TelegramClient(StringSession(SESSION_STRING), API_ID, API_HASH)
    # Use a per-replica SQLite session file so MTProto auth keys & DC mappings persist across reconnects
    safe_rep = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in (REPLICA_ID or "default"))
    return TelegramClient(f"bot_session_{safe_rep}", API_ID, API_HASH)


async def _safe_startup_alert(client: TelegramClient, text: str):
    try:
        if client.is_connected() and await client.is_user_authorized():
            await client.send_message(int(OWNER_ID), premium_emoji(text), parse_mode="html")
    except Exception:
        pass


def run_bot():
    init_db()
    sync_channel_runtime()
    print(f"🔥 BOT RUNNER V2 ENGAGED (REPLICA={REPLICA_ID}) 🔥")

    client = _create_client()

    while True:
        try:
            client.start(bot_token=BOT_TOKEN)
            if FAKE_HITS_ENABLED:
                client.loop.create_task(handlers.start_fake_hits())
            client.run_until_disconnected()
            break
        except KeyboardInterrupt:
            print("🛑 Bot stopped manually.")
            break
        except FloodWaitError as fw:
            wait_sec = int(getattr(fw, "seconds", 60)) + 2
            print(f"⏳ FloodWaitError: sleeping {wait_sec}s before reconnecting...")
            time.sleep(wait_sec)
        except Exception as exc:
            err_msg = str(exc)
            print(f"💥 Bot error: {err_msg}")

            # Extract embedded wait time if Telegram returns "A wait of N seconds is required"
            import re
            m_wait = re.search(r"A wait of (\d+) seconds is required", err_msg)
            if m_wait:
                wait_sec = int(m_wait.group(1)) + 2
                print(f"⏳ Auth/API FloodWait detected: sleeping {wait_sec}s...")
                time.sleep(wait_sec)
                continue

            if "not registered in the system" in err_msg.lower() or "authorization key" in err_msg.lower():
                print("⚠️ Session key invalid/unregistered — resetting session cleanly and waiting 15s...")
                try:
                    if client.is_connected():
                        client.disconnect()
                except Exception:
                    pass
                time.sleep(15)
                client = _create_client()
                continue

            time.sleep(10)


if __name__ == "__main__":
    run_bot()
