from telethon import events, Button
from telethon.tl.functions.channels import GetParticipantRequest
from telethon.tl.functions.messages import ExportChatInviteRequest
from telethon.errors import FloodWaitError
import asyncio
import aiohttp
import aiofiles
import os
import random
import time
import re
import json
import secrets
from datetime import datetime, timedelta

from config import (
    bot, ADMIN_ID, OWNER_ID, KEY_ADMINS, OWNER_NAME,
    MAIN_CHANNEL_ID, MAIN_CHANNEL_URL, PHOTO_URL,
    CREDITS_FILE, CLAIM_REWARD_CREDITS, CLAIM_COOLDOWN_SEC,
    PENDING_PROXY_FILE_USERS, _PENDING_PROXY_PROMPT_TTL_SEC,
    USER_ACTIVE_BULK, USER_LAST_SINGLE_TS, USER_LAST_BULK_TS,
    PREMIUM_FILE, SITES_FILE, PROXY_FILE, KEYS_FILE, ADMINS_FILE,
    premium_emoji, get_file_lines, is_admin, is_premium,
    _is_strict_owner, _is_any_admin, _is_owner_or_admin,
    is_maintenance, set_maintenance, is_global_paused, set_global_paused,
    save_user, get_all_users, save_verified,
    get_daily_usage, update_daily_usage,
    _load_credits_db, _save_credits_db, get_user_credits,
    deduct_user_credits, get_user_tier_limits,
    notify_owner_alert, send_to_chat, sync_channel_runtime,
    load_channels_config, save_channels_config,
    SHOPIFY_APIS, save_shopify_apis, _disabled_apis, _api_metrics,
    _sync_api_metrics, pick_shopify_api,
    load_dynamic_admins, save_dynamic_admins, _sync_admins,
    add_bot_admin, remove_bot_admin,
    MANAGED_GATES, VALID_GATE_STATES, load_gate_states, get_gate_state, set_gate_state,
)
from engines import (
    active_sessions, MERGE_SESSIONS,
    _resolve_target_entity, check_force_join, gate_user_access,
    check_shopify_api_health, load_sites, fetch_and_save_proxyscrape_proxies,
    load_proxies, get_user_sites_sync, load_user_sites, save_user_sites,
    add_user_site, remove_user_site, clear_user_sites, get_checker_sites,
    extract_cc, extract_proxies_from_text, generate_cc, generate_fake_cc,
    get_bin_info, generate_key, redeem_key, is_dead_site_error,
    test_proxy, fast_site_check, check_card_with_retry,
    FB_PROMPT_TEXT, _format_hit_card,
    send_realtime_hit_dm, send_realtime_hit_group,
    update_progress, send_filtered_results, send_final_results,
)
from gateways import (
    _rzp_check_async, stripe_extract_from_api, stripe_manual_extract,
    stripe_check_card, _hitter_proxy_url, process_whop_checkout,
    check_paypal_charge_card, check_authorizenet_card, check_stripe_auth_card,
    _RZP_FNAMES, _RZP_LNAMES, _RZP_STREETS, _STATE_ZIPS, _STATE_CITY,
)

PRICE_FILTERS_FILE = "price_filters.json"
DEFAULT_PRICE_FILTERS = [
    {"name": "0~10", "min": 0.0, "max": 10.0},
    {"name": "10~50", "min": 10.0, "max": 50.0},
    {"name": "50~200", "min": 50.0, "max": 200.0},
    {"name": "200+", "min": 200.0, "max": 999999.0},
    {"name": "All Sites", "min": 0.0, "max": 999999.0, "all": True},
]
COLLECT_DATA: dict[int, dict] = {}
_PENDING_FEEDBACKS: dict[str, dict] = {}
_FB_EXCLUDED_CHAT_ID = None
_UPCOMING_GATE_NAMES = {"pp", "mpp", "au", "mau"}



def _get_all_broadcast_chats() -> list:
    targets = []
    seen = set()
    for item in (sync_channel_runtime() or []):
        cid = item.get("id") if isinstance(item, dict) else item
        if cid is None:
            continue
        key = str(cid).strip()
        if key and key not in seen:
            seen.add(key)
            targets.append(cid)
    return targets


MAX_FREE_FILE_LINES = 500


def _has_active_check_session(user_id: int) -> bool:
    if USER_ACTIVE_BULK.get(user_id):
        return True
    return any(
        (sess.get("owner_id") == user_id) and (not sess.get("stopped")) and (sess.get("paused") != "stopping")
        for sess in active_sessions.values()
    )


async def _enforce_concurrent_and_free_line_cap(event, user_id: int, raw_content: str, card_count: int) -> bool:
    if is_admin(user_id):
        return True
    if _has_active_check_session(user_id):
        await event.reply(
            premium_emoji("⚠️ <b>Aapki checking pehle se chal rahi hai!</b> Ek saath ek se zyada files check nahi kar sakte."),
            parse_mode="html"
        )
        return False
    if not is_premium(user_id):
        total_lines = len((raw_content or "").splitlines())
        if total_lines > MAX_FREE_FILE_LINES or card_count > MAX_FREE_FILE_LINES:
            await event.reply(
                premium_emoji(
                    f"❌ <b>Free User Limit:</b> Ek baar mein sirf <b>{MAX_FREE_FILE_LINES} lines/cards</b> tak ki file check kar sakte hain."
                ),
                parse_mode="html"
            )
            return False
    return True


async def enforce_user_check_limits(event, user_id: int, card_count: int = 1, is_bulk: bool = False) -> tuple[bool, dict]:
    limits = get_user_tier_limits(user_id)
    if is_admin(user_id):
        return True, limits

    now = time.monotonic()
    if is_bulk:
        if USER_ACTIVE_BULK.get(user_id):
            await event.reply(
                premium_emoji("⚠️ <b>Aapka ek bulk check already chal raha hai!</b> Pehle usse complete ya <code>/stop</code> hone dein."),
                parse_mode="html"
            )
            return False, limits
        last_b = USER_LAST_BULK_TS.get(user_id, 0.0)
        wait_b = limits["bulk_cd"] - (now - last_b)
        if wait_b > 0:
            await event.reply(
                premium_emoji(f"⏳ <b>Cooldown:</b> Agla bulk check chalane ke liye <code>{int(wait_b)+1}s</code> wait karo."),
                parse_mode="html"
            )
            return False, limits
    else:
        last_s = USER_LAST_SINGLE_TS.get(user_id, 0.0)
        wait_s = limits["single_cd"] - (now - last_s)
        if wait_s > 0:
            await event.reply(
                premium_emoji(f"⏳ <b>Cooldown:</b> <code>{wait_s:.1f}s</code> wait karo."),
                parse_mode="html"
            )
            return False, limits

    usage = get_daily_usage(user_id)
    avail_credits = get_user_credits(user_id)
    if usage["cc_count"] + card_count > limits["daily_cap"] and avail_credits < card_count:
        await event.reply(
            premium_emoji(
                f"❌ <b>Daily Limit Reached ({limits['daily_cap']} CC) & Insufficient Credits!</b>\n"
                f"🎁 Har 8 ghante mein <code>/claim</code> karke <b>1,500 credits</b> lo ya Premium upgrade karo."
            ),
            parse_mode="html"
        )
        return False, limits

    if avail_credits >= card_count:
        deduct_user_credits(user_id, card_count)
    elif usage["cc_count"] + card_count > limits["daily_cap"]:
        await event.reply(
            premium_emoji(f"❌ <b>Credits kam hain!</b> Needed: <code>{card_count}</code> | Available: <code>{avail_credits}</code>\nUse <code>/claim</code>"),
            parse_mode="html"
        )
        return False, limits

    if is_bulk:
        USER_LAST_BULK_TS[user_id] = now
    else:
        USER_LAST_SINGLE_TS[user_id] = now
    return True, limits


# ============================================================
# CREDITS, /CLAIM (1500 EVERY 8 HOURS) & BALANCE COMMANDS
# ============================================================
@bot.on(events.NewMessage(pattern=r"^/claim(?:@\w+)?$"))
async def claim_credits_cmd(event):
    user_id = event.sender_id
    save_user(user_id)
    if not await gate_user_access(event, require_full_check=True):
        return

    if is_admin(user_id):
        await event.reply(
            premium_emoji("👑 <b>Owner/Admin ke liye credits already Unlimited (∞) hain!</b>"),
            parse_mode="html"
        )
        return

    db = _load_credits_db()
    key = str(user_id)
    rec = db.get(key, {"credits": 0, "last_claim": 0.0})
    now = time.time()
    last_claim = float(rec.get("last_claim", 0.0))
    elapsed = now - last_claim

    if elapsed < CLAIM_COOLDOWN_SEC:
        rem = int(CLAIM_COOLDOWN_SEC - elapsed)
        hrs = rem // 3600
        mins = (rem % 3600) // 60
        secs = rem % 60
        await event.reply(
            premium_emoji(
                f"⏳ <b>Claim Cooldown Active!</b>\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"💳 <b>Current Credits:</b> <code>{int(rec.get('credits', 0))}</code>\n"
                f"🕒 <b>Next Claim In:</b> <code>{hrs}h {mins}m {secs}s</code>"
            ),
            parse_mode="html"
        )
        return

    new_bal = int(rec.get("credits", 0)) + CLAIM_REWARD_CREDITS
    rec["credits"] = new_bal
    rec["last_claim"] = now
    db[key] = rec
    _save_credits_db(db)

    await event.reply(
        premium_emoji(
            f"🎁 <b>CREDITS CLAIMED SUCCESSFULLY!</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"➕ <b>Claimed:</b> <code>+{CLAIM_REWARD_CREDITS} Credits</code>\n"
            f"💰 <b>Total Balance:</b> <code>{new_bal} Credits</code>\n"
            f"⏰ <b>Next Claim:</b> <code>After 8 Hours</code>"
        ),
        parse_mode="html"
    )


@bot.on(events.NewMessage(pattern=r"^/(?:credits|bal|balance)(?:@\w+)?$"))
async def check_credits_cmd(event):
    user_id = event.sender_id
    save_user(user_id)
    if not await gate_user_access(event, require_full_check=False):
        return
    bal = "∞ (Unlimited)" if is_admin(user_id) else f"{get_user_credits(user_id)} Credits"
    lim = get_user_tier_limits(user_id)
    await event.reply(
        premium_emoji(
            f"💳 <b>YOUR CREDITS & LIMITS</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"💠 <b>Tier:</b> <code>{lim['tier']}</code>\n"
            f"💰 <b>Balance:</b> <code>{bal}</code>\n"
            f"📦 <b>Max File Size:</b> <code>{lim['file_cap']} CC</code> | <b>Workers:</b> <code>{lim['workers']}</code>\n"
            f"🎁 <b>Free Claim:</b> <code>/claim</code> (<code>+1500</code> every 8h)"
        ),
        parse_mode="html"
    )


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
        is_admin_or_creator = p_type in (
            "ChannelParticipantAdmin",
            "ChannelParticipantCreator",
            "ChatParticipantAdmin",
            "ChatParticipantCreator",
        )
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


@bot.on(events.NewMessage(pattern=r"^/(?:addchannel|addgroup|addforce)(?:@\w+)?(?:\s+([\s\S]+))?$"))
async def add_force_join_target_cmd(event):
    if not is_admin(event.sender_id):
        await event.reply(premium_emoji("❌ <b>Admin / Owner only.</b>"), parse_mode="html")
        return

    m = event.pattern_match
    chat_id, url, label = _parse_addtarget_args(m.group(1) if m else "")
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


@bot.on(events.NewMessage(pattern=r"^/(?:rmchannel|rmgroup|rmforce)\s+(-?\d+)$"))
async def remove_force_join_target_cmd(event):
    if not is_admin(event.sender_id):
        await event.reply(premium_emoji("❌ <b>Admin / Owner only.</b>"), parse_mode="html")
        return

    m = event.pattern_match
    if not m:
        return
    target_id = int(m.group(1))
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


@bot.on(events.NewMessage(pattern=r"^/(?:channels|forcechannels)(?:@\w+)?$"))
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
@bot.on(events.NewMessage(pattern=r"^/cc(?:@\w+)?(?:\s|$)"))
async def single_cc_check(event):
    user_id = event.sender_id
    save_user(user_id)

    if not await gate_user_access(event, require_full_check=True):
        return

    g_st = get_gate_state("cc")
    if g_st == "disabled":
        await event.reply(premium_emoji("⛔ <b>CC Gate is currently DISABLED by Admin/Owner.</b>"), parse_mode="html")
        return
    if g_st == "upcoming":
        await event.reply(premium_emoji("🚀 <b>CC Gate — UPCOMING</b>\n<i>Ye gateway abhi upcoming mein hai.</i>"), parse_mode="html")
        return

    ok_lim, _ = await enforce_user_check_limits(event, user_id, card_count=1, is_bulk=False)
    if not ok_lim:
        return

    text = event.message.text or ""
    parts = text.split(" ", 1)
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
    status_msg = await event.reply(premium_emoji(f"<b>⚡ Checking with {site_source}...</b>"), parse_mode="html")

    try:
        _t_single = time.monotonic()
        result = await check_card_with_retry(card, sites, proxies, max_retries=12)
        _elapsed_single = time.monotonic() - _t_single
        update_daily_usage(user_id, 1)

        final_resp = await _format_hit_card(
            user_id, result, result.get("status", "Declined"), first_name,
            elapsed_sec=_elapsed_single, mask_card=False
        )
        cc_copy = result["card"]
        buttons = [[Button.inline("𝘾𝙊𝙋𝙔 𝘾𝘾", f"copycc_{cc_copy}".encode())]]

        try:
            await status_msg.delete()
        except Exception:
            pass

        await send_to_chat(event.chat_id, premium_emoji(final_resp), buttons=buttons, parse_mode="html")

        if result["status"] in ["Charged", "Approved"]:
            await send_realtime_hit_group(user_id, result, result["status"], first_name, elapsed_sec=_elapsed_single)
            if event.chat_id != user_id and not _is_strict_owner(user_id):
                await send_realtime_hit_dm(user_id, result, result["status"], first_name, elapsed_sec=_elapsed_single)
            elif not _is_strict_owner(user_id):
                await send_to_chat(user_id, premium_emoji(f"<code>{FB_PROMPT_TEXT}</code>"), parse_mode="html")

    except Exception as e:
        try:
            await status_msg.edit(premium_emoji(f"❌ Error: {str(e)[:80]}"), parse_mode="html")
        except Exception:
            await event.reply(premium_emoji(f"❌ Error: {str(e)[:80]}"), parse_mode="html")


@bot.on(events.NewMessage(pattern=r"^/chk(?:@\w+)?(?:\s|$)"))
async def shopify_bulk_check(event):
    user_id = event.sender_id
    chat_id = event.chat_id
    save_user(user_id)

    if not await gate_user_access(event, require_full_check=True):
        return

    g_st = get_gate_state("chk")
    if g_st == "disabled":
        await event.reply(premium_emoji("⛔ <b>CHK Mass Gate is currently DISABLED by Admin/Owner.</b>"), parse_mode="html")
        return
    if g_st == "upcoming":
        await event.reply(premium_emoji("🚀 <b>CHK Mass Gate — UPCOMING</b>\n<i>Ye gateway abhi upcoming mein hai.</i>"), parse_mode="html")
        return

    if not event.reply_to_msg_id:
        await event.reply(premium_emoji("📄 Reply to a .txt file with <code>/chk</code>"), parse_mode="html")
        return

    reply_msg = await event.get_reply_message()
    if not reply_msg or not reply_msg.file or not str(reply_msg.file.name).endswith(".txt"):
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
        await event.reply(premium_emoji("❌ Sites ya proxies missing."), parse_mode="html")
        return

    status_msg = await event.reply(premium_emoji("🫆 Processing Shopify file..."), parse_mode="html")
    file_path = await reply_msg.download_media()
    try:
        async with aiofiles.open(file_path, "r", encoding="utf-8", errors="ignore") as f:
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

    if not await _enforce_concurrent_and_free_line_cap(event, user_id, content, len(cards)):
        try:
            await status_msg.delete()
        except Exception:
            pass
        return

    tier_lim = get_user_tier_limits(user_id)
    if len(cards) > tier_lim["file_cap"]:
        cards = cards[:tier_lim["file_cap"]]
    ok_lim, _ = await enforce_user_check_limits(event, user_id, card_count=len(cards), is_bulk=True)
    if not ok_lim:
        try:
            await status_msg.delete()
        except Exception:
            pass
        return
    USER_ACTIVE_BULK[user_id] = True

    total_cards = len(cards)
    session_key = f"sh_{user_id}_{status_msg.id}"
    all_results = {
        "charged": [], "approved": [], "dead": [], "error_cards": [],
        "errors": 0, "total": total_cards, "checked": 0, "start_time": time.time()
    }
    stop_event = asyncio.Event()
    workers = []
    active_sessions[session_key] = {
        "paused": False, "stopped": False, "stop_event": stop_event, "workers": workers,
        "owner_id": user_id, "chat_id": chat_id, "message_id": status_msg.id,
        "username": username, "results": all_results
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
                if not state or state.get("stopped") or state.get("paused") == "stopping":
                    break
                if state.get("paused") is True or is_global_paused():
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
                    res = {"status": "Error", "message": str(e)[:100], "card": card, "gateway": "𝘼𝙪𝙩𝙤 𝙎𝙝𝙤𝙥𝙞𝙛𝙮", "price": "-", "site": None}

                if stop_event.is_set():
                    break

                all_results["checked"] += 1
                update_daily_usage(user_id, 1)

                if res["status"] == "Charged":
                    all_results["charged"].append(res)
                    if not _is_strict_owner(user_id):
                        await send_realtime_hit_dm(user_id, res, "Charged", username, elapsed_sec=_el_card)
                    await send_realtime_hit_group(user_id, res, "Charged", username, elapsed_sec=_el_card)
                elif res["status"] == "Approved":
                    all_results["approved"].append(res)
                    if not _is_strict_owner(user_id):
                        await send_realtime_hit_dm(user_id, res, "Approved", username, elapsed_sec=_el_card)
                    await send_realtime_hit_group(user_id, res, "Approved", username, elapsed_sec=_el_card)
                elif res["status"] == "Error":
                    all_results["error_cards"].append(res)
                    all_results["errors"] = len(all_results["error_cards"])
                else:
                    all_results["dead"].append(res)

                queue.task_done()
                now = time.time()
                if (now - last_ui_update[0] >= 2.0 or all_results["checked"] == total_cards) and not ui_lock.locked() and not stop_event.is_set():
                    async with ui_lock:
                        last_ui_update[0] = time.time()
                        await update_progress(chat_id, status_msg.id, all_results, all_results["checked"], username, session_key=session_key)

        worker_count = min(tier_lim["workers"], total_cards)
        workers.extend([asyncio.create_task(worker()) for _ in range(worker_count)])

        try:
            await asyncio.gather(*workers, return_exceptions=True)
        finally:
            USER_ACTIVE_BULK.pop(user_id, None)
            active_sessions.pop(session_key, None)
            try:
                await status_msg.delete()
            except Exception:
                pass
            await send_final_results(chat_id, all_results)


# ============================================================
# SESSION CONTROLS & STOPPING COMMANDS
# ============================================================
def _trigger_session_stop(session_data):
    session_data["stopped"] = True
    session_data["paused"] = "stopping"
    stop_ev = session_data.get("stop_event")
    if stop_ev and not stop_ev.is_set():
        stop_ev.set()
    for w in session_data.get("workers", []):
        if not w.done():
            w.cancel()


@bot.on(events.CallbackQuery(pattern=b"copycc_"))
async def copy_cc_handler(event):
    try:
        cc = event.data.decode("utf-8").split("_", 1)[1]
        await event.answer(f"✅ CC Copied!\n\n{cc}", alert=True)
    except Exception:
        await event.answer("❌ Copy failed", alert=True)


@bot.on(events.CallbackQuery(pattern=b"bucket_"))
async def bucket_download_handler(event):
    try:
        _, kind, session_key = event.data.decode("utf-8").split("_", 2)
    except Exception:
        await event.answer("❌ Invalid request", alert=True)
        return
    session_data = active_sessions.get(session_key)
    if not session_data:
        await event.answer("❌ Session already finished!", alert=True)
        return
    results = session_data.get("results", {})
    if not results.get(kind):
        await event.answer(f"No {kind} cards yet!", alert=True)
        return
    await event.answer(f"📄 Sending {kind} cards...", alert=False)
    await send_filtered_results(event.sender_id, results, kind)


@bot.on(events.CallbackQuery(pattern=b"pause_"))
async def pause_session_handler(event):
    session_key = event.data.decode("utf-8").split("_", 1)[1]
    session_data = active_sessions.get(session_key)
    if not session_data:
        await event.answer("❌ No active session!", alert=True)
        return
    session_data["paused"] = True
    await event.answer("⏸️ Paused!", alert=False)
    results = session_data.get("results", {})
    await update_progress(session_data["chat_id"], event.message_id, results, results.get("checked", 0), session_data.get("username", "User"), session_key=session_key)


@bot.on(events.CallbackQuery(pattern=b"resume_"))
async def resume_session_handler(event):
    session_key = event.data.decode("utf-8").split("_", 1)[1]
    session_data = active_sessions.get(session_key)
    if not session_data:
        await event.answer("❌ No active session!", alert=True)
        return
    session_data["paused"] = False
    await event.answer("▶️ Resumed!", alert=False)
    results = session_data.get("results", {})
    await update_progress(session_data["chat_id"], event.message_id, results, results.get("checked", 0), session_data.get("username", "User"), session_key=session_key)


@bot.on(events.CallbackQuery(pattern=b"stop_"))
async def stop_handler(event):
    session_key = event.data.decode("utf-8").split("_", 1)[1]
    session_data = active_sessions.get(session_key)
    if not session_data:
        await event.answer("⚠️ Session already stopped or finished!", alert=True)
        return
    _trigger_session_stop(session_data)
    await event.answer("🛑 Stopping...", alert=False)
    try:
        await event.edit(buttons=None)
    except Exception:
        pass


@bot.on(events.NewMessage(pattern=r"^/stop(?:@\w+)?$"))
async def stop_command_handler(event):
    user_id = event.sender_id
    user_sessions = [
        (k, v) for k, v in active_sessions.items()
        if v.get("owner_id") == user_id or (is_admin(user_id) and v.get("chat_id") == event.chat_id)
    ]
    if not user_sessions:
        await event.reply(premium_emoji("❌ Koi active mass check session nahi chal raha."), parse_mode="html")
        return
    for _, sess in user_sessions:
        _trigger_session_stop(sess)
    await event.reply(premium_emoji(f"🛑 <b>Stopped {len(user_sessions)} active session(s)!</b>"), parse_mode="html")


@bot.on(events.NewMessage(pattern=r"^/stopall(?:@\w+)?$"))
async def stop_all_processes_handler(event):
    if not _is_owner_or_admin(event.sender_id):
        await event.reply(premium_emoji("❌ <b>Admin / Owner only!</b>"), parse_mode="html")
        return
    all_running = list(active_sessions.items())
    MERGE_SESSIONS.clear()
    PENDING_PROXY_FILE_USERS.clear()
    for _, sess in all_running:
        _trigger_session_stop(sess)
    await event.reply(premium_emoji(f"🛑 <b>Stopped {len(all_running)} running session(s).</b>"), parse_mode="html")


@bot.on(events.NewMessage(pattern=r"^/pauseall(?:@\w+)?$"))
async def pause_all_processes_handler(event):
    if not _is_owner_or_admin(event.sender_id):
        return
    set_global_paused(True)
    for skey, sess in list(active_sessions.items()):
        if not sess.get("stopped"):
            sess["paused"] = True
    await event.reply(premium_emoji("⏸️ <b>All sessions paused globally.</b>"), parse_mode="html")


@bot.on(events.NewMessage(pattern=r"^/resumeall(?:@\w+)?$"))
async def resume_all_processes_handler(event):
    if not _is_owner_or_admin(event.sender_id):
        return
    set_global_paused(False)
    for skey, sess in list(active_sessions.items()):
        if not sess.get("stopped"):
            sess["paused"] = False
    await event.reply(premium_emoji("▶️ <b>All sessions resumed globally.</b>"), parse_mode="html")


# ============================================================
# SITE, PROXY, TOOLS, ADMIN, KEY, PLAN & START COMMANDS
# ============================================================
@bot.on(events.NewMessage(pattern=r"^/addsites?\s+(.+)"))
async def add_shopify_site(event):
    if not await gate_user_access(event, require_full_check=False):
        return
    m = event.pattern_match
    if not m:
        return
    user_id = event.sender_id
    site = m.group(1).strip()
    if not site.startswith("http"):
        site = f"https://{site}"
    status_msg = await event.reply(premium_emoji(f"🔄 Testing Shopify Site...\n\n<code>{site[:60]}</code>"), parse_mode="html")
    proxies = load_proxies()
    if not proxies:
        await status_msg.edit(premium_emoji("❌ No proxies available!"), parse_mode="html")
        return
    proxy = random.choice(proxies)
    test_card = "5154623245618097|03|2032|156"
    api_url = (pick_shopify_api() or SHOPIFY_APIS[0]).rstrip("?")
    url = f"{api_url}?site={site}&cc={test_card}&proxy={proxy}"
    try:
        timeout = aiohttp.ClientTimeout(total=25)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(url) as resp:
                raw = await resp.json(content_type=None)
        if is_dead_site_error(str(raw.get("Response", "")).lower()):
            await status_msg.edit(premium_emoji(f"❌ Site Dead! Not Added.\n\n<code>{site[:60]}</code>"), parse_mode="html")
            return
        if await add_user_site(user_id, site):
            await status_msg.edit(premium_emoji(f"✅ Site Added!\n📊 Total: <code>{len(get_user_sites_sync(user_id))}</code>"), parse_mode="html")
        else:
            await status_msg.edit(premium_emoji("⚠️ Already in your list!"), parse_mode="html")
    except Exception:
        await status_msg.edit(premium_emoji("❌ Test Failed! Not Added."), parse_mode="html")


@bot.on(events.NewMessage(pattern=r"^/rmsites?\s+(.+)"))
async def remove_shopify_site(event):
    if not await gate_user_access(event, require_full_check=False):
        return
    m = event.pattern_match
    if not m:
        return
    user_id = event.sender_id
    site_to_remove = m.group(1).strip()
    if not site_to_remove.startswith("http"):
        site_to_remove = f"https://{site_to_remove}"
    if await remove_user_site(user_id, site_to_remove):
        await event.reply(premium_emoji("✅ Site removed!"), parse_mode="html")
    else:
        await event.reply(premium_emoji("❌ Site not found in your list!"), parse_mode="html")


@bot.on(events.NewMessage(pattern=r"^/rmglobal\s+(.+)"))
async def remove_global_site_command(event):
    if not is_admin(event.sender_id):
        await event.reply(premium_emoji("❌ <b>Access Denied</b>\n\nOnly admins can use this command."), parse_mode="html")
        return
    m = event.pattern_match
    if not m:
        return
    url_to_remove = m.group(1).strip()
    current_sites = load_sites()
    if url_to_remove not in current_sites:
        await event.reply(premium_emoji(f"❌ Site not found in global list: <code>{url_to_remove}</code>"), parse_mode="html")
        return
    new_sites = [site for site in current_sites if site != url_to_remove]
    async with aiofiles.open(SITES_FILE, "w", encoding="utf-8") as f:
        for site in new_sites:
            await f.write(f"{site}\n")
    await event.reply(premium_emoji(f"✅ <b>Global Site Removed!</b>\n\n<code>{url_to_remove}</code> deleted from <code>sites.txt</code>."), parse_mode="html")


@bot.on(events.NewMessage(pattern=r"^/mysites$"))
async def view_user_sites(event):
    if not await gate_user_access(event, require_full_check=False):
        return
    user_sites = get_user_sites_sync(event.sender_id)
    if not user_sites:
        await event.reply(premium_emoji("📋 Your Sites: <code>0</code>\nUse <code>/addsites url</code>"), parse_mode="html")
        return
    txt = "\n".join(f"{i+1}. <code>{s[:60]}</code>" for i, s in enumerate(user_sites[:30]))
    await event.reply(premium_emoji(f"📋 <b>Your Sites ({len(user_sites)}):</b>\n\n{txt}"), parse_mode="html")


@bot.on(events.NewMessage(pattern=r"^/clearsites$"))
async def clear_user_sites_cmd(event):
    if not await gate_user_access(event, require_full_check=False):
        return
    await clear_user_sites(event.sender_id)
    await event.reply(premium_emoji("✅ Cleared your personal sites!"), parse_mode="html")


@bot.on(events.NewMessage(pattern=r"^/sites?(?:@\w+)?$"))
async def site_check_command(event):
    if not await gate_user_access(event, require_full_check=True):
        return
    sites = load_sites() if is_admin(event.sender_id) else get_user_sites_sync(event.sender_id)
    if not sites:
        await event.reply(premium_emoji("❌ No sites available."), parse_mode="html")
        return
    msg = await event.reply(premium_emoji(f"⚡ Checking <code>{len(sites)}</code> site(s)..."), parse_mode="html")
    alive, dead = await fast_site_check(sites, proxies=load_proxies())
    await msg.edit(premium_emoji(f"✅ <b>Site Check Complete</b>\nAlive: <code>{len(alive)}</code> | Dead: <code>{dead}</code>"), parse_mode="html")


@bot.on(events.NewMessage(pattern=r"^/addproxy(?:@\w+)?(?:\s|$)"))
async def addproxy_cmd(event):
    if not _is_any_admin(event.sender_id):
        return
    PENDING_PROXY_FILE_USERS[event.sender_id] = time.monotonic()
    await event.reply(premium_emoji("📥 <b>Proxy file (.txt/.csv/.json) bhejo!</b>"), parse_mode="html")


@bot.on(events.NewMessage(func=lambda e: bool(getattr(e, "file", None)) and not (e.message.text or "").startswith("/")))
async def proxy_file_listener(event):
    uid = event.sender_id
    req_t = PENDING_PROXY_FILE_USERS.get(uid)
    if req_t is None or (time.monotonic() - req_t) > _PENDING_PROXY_PROMPT_TTL_SEC:
        PENDING_PROXY_FILE_USERS.pop(uid, None)
        return
    PENDING_PROXY_FILE_USERS.pop(uid, None)
    fpath = await event.download_media()
    try:
        async with aiofiles.open(fpath, "r", encoding="utf-8", errors="ignore") as f:
            content = await f.read()
    finally:
        try:
            os.remove(fpath)
        except Exception:
            pass
    extracted = extract_proxies_from_text(content)
    if not extracted:
        await event.reply(premium_emoji("❌ Koi valid proxy nahi mili."), parse_mode="html")
        return
    existing = set(load_proxies())
    new_px = [p for p in extracted if p not in existing]
    if new_px:
        async with aiofiles.open(PROXY_FILE, "a", encoding="utf-8") as f:
            for p in new_px:
                await f.write(f"{p}\n")
    await event.reply(premium_emoji(f"✅ Added <code>{len(new_px)}</code> new proxy(s). Total: <code>{len(load_proxies())}</code>"), parse_mode="html")


@bot.on(events.NewMessage(pattern=r"^/(?:proxy|proxycount|proxies)(?:@\w+)?$"))
async def proxy_count_cmd(event):
    if not _is_any_admin(event.sender_id):
        return
    await event.reply(premium_emoji(f"🔌 <b>Total Proxies:</b> <code>{len(load_proxies())}</code>"), parse_mode="html")


@bot.on(events.NewMessage(pattern=r"^/(?:fetchproxy|syncproxy)(?:@\w+)?$"))
async def fetch_proxy_cmd(event):
    if not _is_any_admin(event.sender_id):
        return
    ok, cnt, info = await fetch_and_save_proxyscrape_proxies()
    await event.reply(premium_emoji(f"{'✅' if ok else '❌'} <code>{info}</code> (Total: <code>{cnt}</code>)"), parse_mode="html")


@bot.on(events.NewMessage(pattern=r"^/gen\s+(.+)"))
async def gen_cc_cmd(event):
    if not await gate_user_access(event, require_full_check=True):
        return
    m = event.pattern_match
    if not m:
        return
    uid = event.sender_id
    if not (is_premium(uid) or is_admin(uid)):
        await event.reply(premium_emoji("❌ Premium / Admin only."), parse_mode="html")
        return
    args = m.group(1).strip().split()
    bins = [a for a in args if a.isdigit() and len(a) <= 6]
    cnt = min(max(int(next((a for a in args if a.isdigit() and len(a) > 6), 1000)), 1), 100000)
    if not bins:
        await event.reply(premium_emoji("❌ Usage: <code>/gen 453201 1000</code>"), parse_mode="html")
        return
    cards = []
    for b in bins:
        cards.extend(generate_cc(b, max(1, cnt // len(bins))))
    cards = cards[:cnt]
    fn = f"gen_{uid}_{int(time.time())}.txt"
    async with aiofiles.open(fn, "w", encoding="utf-8") as f:
        await f.write("\n".join(cards) + "\n")
    await event.reply(premium_emoji(f"✅ Generated <code>{len(cards)}</code> cards."), file=fn, parse_mode="html")
    try:
        os.remove(fn)
    except Exception:
        pass


@bot.on(events.NewMessage(pattern=r"^/scrape(?:@\w+)?(?:\s|$)"))
async def pure_scrape_cmd(event):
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
    if not reply_msg or not reply_msg.file or not str(reply_msg.file.name).endswith(".txt"):
        await event.reply(premium_emoji("❌ Sirf .txt file reply kar."), parse_mode="html")
        return
    status = await event.reply(premium_emoji("<b>⚡ Pure CC Scraper Running...</b>"), parse_mode="html")
    file_path = None
    try:
        file_path = await reply_msg.download_media()
        async with aiofiles.open(file_path, "r", encoding="utf-8", errors="ignore") as f:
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
                _, month, year, _ = card.split("|")
                y = int(year) if len(year) == 4 else 2000 + int(year)
                m = int(month)
                if y < now.year or (y == now.year and m < now.month):
                    expired += 1
                else:
                    valid_cards.append(card)
            except Exception:
                valid_cards.append(card)
        summary = (
            f"<b>✅ 𝗦𝗖𝗥𝗔𝗣𝗘 𝗖𝗢𝗠𝗣𝗟𝗘𝗧𝗘</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"📊 𝗧𝗼𝘁𝗮𝗹 𝗙𝗼𝘂𝗻𝗱 : <code>{total_found}</code>\n"
            f"🗑 𝗗𝘂𝗽𝗹𝗶𝗰𝗮𝘁𝗲𝘀 : <code>{duplicates_removed}</code>\n"
            f"⏰ 𝗘𝘅𝗽𝗶𝗿𝗲𝗱 : <code>{expired}</code>\n"
            f"✅ 𝗩𝗮𝗹𝗶𝗱 𝗖𝗖 : <code>{len(valid_cards)}</code>"
        )
        await status.edit(premium_emoji(summary), parse_mode="html")
        if valid_cards:
            clean_file = f"Cleaned_CC_{user_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
            async with aiofiles.open(clean_file, "w", encoding="utf-8") as f:
                for c in valid_cards:
                    await f.write(f"{c}\n")
            await bot.send_message(user_id, premium_emoji(f"📄 <b>Valid CC:</b> <code>{len(valid_cards)}</code>"), file=clean_file, parse_mode="html")
            try:
                os.remove(clean_file)
            except Exception:
                pass
    finally:
        if file_path and os.path.exists(file_path):
            try:
                os.remove(file_path)
            except Exception:
                pass


@bot.on(events.NewMessage(pattern=r"^/split(?:\s+(\d+))?$"))
async def split_file_cmd(event):
    if not await gate_user_access(event, require_full_check=True):
        return
    m = event.pattern_match
    user_id = event.sender_id
    if not is_premium(user_id) and not is_admin(user_id):
        await event.reply(premium_emoji("❌ Premium / Admin only."), parse_mode="html")
        return
    if not event.reply_to_msg_id:
        await event.reply(premium_emoji("❌ Reply to a <code>.txt</code> file with <code>/split 500</code>"), parse_mode="html")
        return
    reply_msg = await event.get_reply_message()
    if not reply_msg or not reply_msg.file or not str(reply_msg.file.name).endswith(".txt"):
        await event.reply(premium_emoji("❌ Sirf <code>.txt</code> file reply karo."), parse_mode="html")
        return
    chunk_size = int((m.group(1) if m and m.group(1) else "500"))
    if chunk_size < 10 or chunk_size > 25000:
        await event.reply(premium_emoji("❌ Chunk size 10 se 25,000 ke beech rakho."), parse_mode="html")
        return
    status = await event.reply(premium_emoji("🔄 Splitting file..."), parse_mode="html")
    file_path = await reply_msg.download_media()
    try:
        async with aiofiles.open(file_path, "r", encoding="utf-8", errors="ignore") as f:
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
    for idx, chunk in enumerate(chunks, 1):
        part_file = f"split_{user_id}_part{idx}_of_{len(chunks)}.txt"
        async with aiofiles.open(part_file, "w", encoding="utf-8") as f:
            await f.write("\n".join(chunk) + "\n")
        await bot.send_message(event.chat_id, premium_emoji(f"📄 <b>Part {idx}/{len(chunks)}</b> — <code>{len(chunk)}</code> cards"), file=part_file, parse_mode="html")
        try:
            os.remove(part_file)
        except Exception:
            pass
        await asyncio.sleep(0.3)
    await status.edit(premium_emoji(f"✅ <b>Split Complete!</b> Total: <code>{len(cards)}</code> | Files: <code>{len(chunks)}</code>"), parse_mode="html")


@bot.on(events.NewMessage(pattern=r"^/merge(?:\s+(done|cancel))?$"))
async def merge_cmd(event):
    if not await gate_user_access(event, require_full_check=True):
        return
    m = event.pattern_match
    user_id = event.sender_id
    if not is_premium(user_id) and not is_admin(user_id):
        await event.reply(premium_emoji("❌ Premium / Admin only."), parse_mode="html")
        return
    arg = (m.group(1) if m and m.group(1) else "").lower()
    if arg == "cancel":
        MERGE_SESSIONS.pop(user_id, None)
        await event.reply(premium_emoji("❌ Merge session cancelled."), parse_mode="html")
        return
    if arg == "done":
        sess = MERGE_SESSIONS.pop(user_id, None)
        if not sess or not sess["cards"]:
            await event.reply(premium_emoji("❌ Koi cards merge ke liye collect nahi hue."), parse_mode="html")
            return
        unique_cards = list(dict.fromkeys(sess["cards"]))
        out_file = f"merged_{user_id}_{int(time.time())}.txt"
        async with aiofiles.open(out_file, "w", encoding="utf-8") as f:
            await f.write("\n".join(unique_cards) + "\n")
        await event.reply(premium_emoji(f"✅ <b>Merge Complete!</b> Unique Cards: <code>{len(unique_cards)}</code>"), file=out_file, parse_mode="html")
        try:
            os.remove(out_file)
        except Exception:
            pass
        return
    MERGE_SESSIONS[user_id] = {"cards": [], "files": 0}
    await event.reply(premium_emoji("📂 <b>Merge Mode Active!</b> Apne <code>.txt</code> files bhejo, phir <code>/merge done</code> bhejo."), parse_mode="html")


@bot.on(events.NewMessage(pattern=r"^/sk\s+(\S+)"))
async def stripe_key_check_cmd(event):
    if not await gate_user_access(event, require_full_check=True):
        return
    m = event.pattern_match
    if not m:
        return
    user_id = event.sender_id
    if not is_premium(user_id) and not is_admin(user_id):
        await event.reply(premium_emoji("❌ Premium / Admin only."), parse_mode="html")
        return
    key = m.group(1).strip()
    if not key.startswith(("pk_live_", "pk_test_", "sk_live_", "sk_test_")):
        await event.reply(premium_emoji("❌ Invalid Stripe Key!"), parse_mode="html")
        return
    status_msg = await event.reply(premium_emoji("🔄 Checking Stripe Key..."), parse_mode="html")
    t0 = time.monotonic()
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as session:
            async with session.post("https://api.stripe.com/v1/payment_methods", data={"key": key}) as resp:
                ms = int((time.monotonic() - t0) * 1000)
                body = await resp.json(content_type=None)
                err_msg = body.get("error", {}).get("message", "") if isinstance(body, dict) else ""
                st_label = "✅ VALID" if resp.status == 200 else ("⚠️ VALID" if resp.status == 401 else "❌ INVALID")
        await status_msg.edit(premium_emoji(f"🔑 <b>STRIPE KEY CHECK</b>\nStatus: {st_label} | <code>{ms}ms</code>\nInfo: <code>{err_msg[:90] or 'OK'}</code>"), parse_mode="html")
    except Exception as e:
        await status_msg.edit(premium_emoji(f"❌ Error: {str(e)[:80]}"), parse_mode="html")


@bot.on(events.NewMessage(pattern=r"^/scg\s+(\S+)"))
async def site_gateway_scanner_cmd(event):
    if not await gate_user_access(event, require_full_check=True):
        return
    m = event.pattern_match
    if not m:
        return
    user_id = event.sender_id
    if not is_premium(user_id) and not is_admin(user_id):
        await event.reply(premium_emoji("❌ Premium / Admin only."), parse_mode="html")
        return
    url = m.group(1).strip()
    if not url.startswith("http"):
        url = f"https://{url}"
    status_msg = await event.reply(premium_emoji(f"🔍 Scanning <code>{url}</code>..."), parse_mode="html")
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=25), headers={"User-Agent": "Mozilla/5.0"}) as session:
            async with session.get(url, ssl=False, allow_redirects=True) as resp:
                html = await resp.text(errors="ignore")
                status_code = resp.status
        h = html.lower()
        gateways = [n for n, needles in [("Shopify", ("myshopify.com", "cdn.shopify.com")), ("Stripe", ("js.stripe.com", "pk_live_")), ("PayPal", ("paypal.com/sdk", "paypalobjects.com")), ("Braintree", ("braintreegateway.com",))] if any(k in h for k in needles)]
        await status_msg.edit(premium_emoji(f"🔍 <b>SITE SCAN</b>\nURL: <code>{url}</code> | HTTP: <code>{status_code}</code>\nGateways: <code>{', '.join(gateways) or 'None'}</code>"), parse_mode="html")
    except Exception as e:
        await status_msg.edit(premium_emoji(f"❌ Scan Error: {str(e)[:80]}"), parse_mode="html")


@bot.on(events.NewMessage(pattern=r"^/ip\s+(\S+)"))
async def ip_lookup_cmd(event):
    if not await gate_user_access(event, require_full_check=True):
        return
    m = event.pattern_match
    if not m:
        return
    ip_address = m.group(1).strip()
    if not re.match(r"^(\d{1,3}\.){3}\d{1,3}$", ip_address):
        await event.reply(premium_emoji("❌ Invalid IPv4 address!"), parse_mode="html")
        return
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=12)) as session:
        async with session.get(f"https://ipinfo.io/{ip_address}/json") as resp:
            data = await resp.json(content_type=None)
    await event.reply(premium_emoji(f"🌐 <b>IP:</b> <code>{data.get('ip', '-')}</code>\n🏢 <b>Org:</b> <code>{data.get('org', '-')}</code>\n📍 <b>Loc:</b> <code>{data.get('city', '-')}, {data.get('country', '-')}</code>"), parse_mode="html")


@bot.on(events.NewMessage(pattern=r"^/iban\s+([A-Za-z0-9\s]+)"))
async def iban_lookup_cmd(event):
    if not await gate_user_access(event, require_full_check=True):
        return
    m = event.pattern_match
    if not m:
        return
    iban = re.sub(r"\s+", "", m.group(1)).upper()
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=12)) as session:
        async with session.get(f"https://openiban.com/validate/{iban}?getBIC=true&validateBankCode=true") as resp:
            data = await resp.json(content_type=None)
    await event.reply(premium_emoji(f"🏦 <b>IBAN:</b> <code>{iban}</code>\n✅ <b>Valid:</b> <code>{bool(data.get('valid'))}</code>"), parse_mode="html")


@bot.on(events.NewMessage(pattern=r"^/fake(?:\s+([a-zA-Z]{2}))?$"))
async def fake_identity_cmd(event):
    if not await gate_user_access(event, require_full_check=True):
        return
    m = event.pattern_match
    cc_code = (m.group(1) if m and m.group(1) else "us").lower()
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15), headers={"Accept": "application/json"}) as session:
        async with session.get("https://api.namefake.com/english-united-states/" if cc_code == "us" else "https://api.namefake.com/") as resp:
            data = await resp.json(content_type=None)
    await event.reply(premium_emoji(f"👤 <b>Name:</b> <code>{data.get('name', 'N/A')}</code>\n📧 <b>Email:</b> <code>{data.get('email_u', 'user')}@{data.get('email_d', 'example.com')}</code>\n📞 <b>Phone:</b> <code>{data.get('phone_h', 'N/A')}</code>"), parse_mode="html")


@bot.on(events.NewMessage(pattern=r"^/bin\s+(\d{6,16})"))
async def bin_lookup_cmd(event):
    if not await gate_user_access(event, require_full_check=True):
        return
    m = event.pattern_match
    if not m:
        return
    bin_num = m.group(1).strip()[:6]
    brand, btype, level, bank, country, flag = await get_bin_info(bin_num)
    await event.reply(premium_emoji(f"🔍 <b>BIN:</b> <code>{bin_num}</code>\n🏷️ <code>{brand}</code> - <code>{btype}</code> - <code>{level}</code>\n🏦 <code>{bank}</code>\n🌍 <code>{country}</code> {flag}"), parse_mode="html")


@bot.on(events.NewMessage(pattern=r"^/clean(?:@\w+)?$"))
async def clean_cards_file_cmd(event):
    if not await gate_user_access(event, require_full_check=True):
        return
    if not event.reply_to_msg_id:
        await event.reply(premium_emoji("📄 Reply to a <code>.txt</code> file with <code>/clean</code>"), parse_mode="html")
        return
    rep = await event.get_reply_message()
    if not rep or not rep.file or not str(rep.file.name).endswith(".txt"):
        await event.reply(premium_emoji("❌ Sirf .txt file reply karo."), parse_mode="html")
        return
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
    out_fn = f"clean_{event.sender_id}_{int(time.time())}.txt"
    async with aiofiles.open(out_fn, "w", encoding="utf-8") as f:
        await f.write("\n".join(cards) + "\n")
    await event.reply(premium_emoji(f"✅ Cleaned <code>{len(cards)}</code> unique cards."), file=out_fn, parse_mode="html")
    try:
        os.remove(out_fn)
    except Exception:
        pass


@bot.on(events.NewMessage(pattern=r"^/collect(?:@\w+)?$"))
async def start_collect_cmd(event):
    if not await gate_user_access(event, require_full_check=True):
        return
    uid = event.sender_id
    COLLECT_DATA[uid] = {"cards": [], "expire": datetime.now() + timedelta(minutes=10)}
    await event.reply(premium_emoji("📥 <b>Collect Mode ON!</b> Send CC messages now."), parse_mode="html")


@bot.on(events.NewMessage(pattern=r"^/key\s+(\d+)\s+(\d+)$"))
async def gen_key_cmd(event):
    if event.sender_id not in KEY_ADMINS:
        return
    m = event.pattern_match
    if not m:
        return
    count = min(max(int(m.group(1)), 1), 200)
    days = min(max(int(m.group(2)), 1), 3650)
    keys = [generate_key(days) for _ in range(count)]
    async with aiofiles.open(KEYS_FILE, "a", encoding="utf-8") as f:
        for k in keys:
            await f.write(f"{k}\n")
    await event.reply(premium_emoji(f"✅ Generated <code>{count}</code> keys ({days}D):\n" + "\n".join(f"<code>{k}</code>" for k in keys[:25])), parse_mode="html")


@bot.on(events.NewMessage(pattern=r"^/redeem\s+(.+)"))
async def redeem_key_cmd(event):
    if not await gate_user_access(event, require_full_check=False):
        return
    m = event.pattern_match
    if not m:
        return
    uid = event.sender_id
    res = redeem_key(m.group(1).strip().upper(), uid)
    if res == "success":
        await event.reply(premium_emoji("🎉 <b>Premium Activated!</b>"), parse_mode="html")
    elif res == "already_premium":
        await event.reply(premium_emoji("⚠️ Premium already active hai!"), parse_mode="html")
    elif res == "used":
        await event.reply(premium_emoji("❌ Key already used hai!"), parse_mode="html")
    else:
        await event.reply(premium_emoji("❌ Invalid key!"), parse_mode="html")


@bot.on(events.NewMessage(pattern=r"^/plan(?:@\w+)?$"))
async def plan_status_cmd(event):
    if not await gate_user_access(event, require_full_check=False):
        return
    uid = event.sender_id
    lim = get_user_tier_limits(uid)
    bal = "∞" if is_admin(uid) else str(get_user_credits(uid))
    msg = (
        f"<b>╭──────────────────────────╮</b>\n"
        f"<b>│     💠 𝙋𝙇𝘼𝙉 & 𝘾𝙍𝙀𝘿𝙄𝙏𝙎 💠     │</b>\n"
        f"<b>╰──────────────────────────╯</b>\n"
        f"<blockquote>\n"
        f"<b>🆔 ID      :</b> <code>{uid}</code>\n"
        f"<b>💠 Tier    :</b> <b>{lim['tier']}</b>\n"
        f"<b>💰 Credits :</b> <code>{bal}</code>\n"
        f"<b>📦 File Cap:</b> <code>{lim['file_cap']} CC</code> | <b>Workers:</b> <code>{lim['workers']}</code>\n"
        f"</blockquote>\n"
        f"<b>🎁 Claim:</b> <code>/claim</code> (<code>+1500</code> every 8h)\n"
        f"<b>🔑 Redeem:</b> <code>/redeem KEY_HERE</code>"
    )
    await event.reply(premium_emoji(msg), parse_mode="html")


@bot.on(events.NewMessage(pattern=r"^/maintenance(?:\s+(on|off|status))?$", incoming=True))
async def maintenance_toggle_cmd(event):
    if not _is_owner_or_admin(event.sender_id):
        return
    m = event.pattern_match
    arg = (m.group(1) if m and m.group(1) else "status").lower()
    if arg == "on":
        set_maintenance(True)
        await event.reply(premium_emoji("🚧 <b>Maintenance ON</b>"), parse_mode="html")
    elif arg == "off":
        set_maintenance(False)
        await event.reply(premium_emoji("✅ <b>Maintenance OFF</b>"), parse_mode="html")
    else:
        await event.reply(premium_emoji(f"🔧 <b>Maintenance:</b> <code>{'ON' if is_maintenance() else 'OFF'}</code>"), parse_mode="html")


@bot.on(events.NewMessage(pattern=r"^/broadcast(?:\s+([\s\S]+))?$"))
async def broadcast_msg_cmd(event):
    if not _is_owner_or_admin(event.sender_id):
        return

    m = event.pattern_match
    caption_text = (m.group(1) if m and m.group(1) else "").strip()
    reply_msg = await event.get_reply_message() if event.is_reply else None

    media = None
    if getattr(event.message, "media", None):
        media = event.message.media
    elif reply_msg and getattr(reply_msg, "media", None):
        media = reply_msg.media

    if not caption_text and reply_msg and (reply_msg.text or reply_msg.message):
        caption_text = (reply_msg.text or reply_msg.message or "").strip()

    if not caption_text and not media:
        await event.reply(
            premium_emoji(
                "❌ <b>Usage:</b>\n"
                "• <code>/broadcast Your message</code>\n"
                "• Kisi <b>file / photo / video</b> ko reply karke <code>/broadcast [optional caption]</code>"
            ),
            parse_mode="html"
        )
        return

    body_html = (
        f"📢 <b>ANNOUNCEMENT</b>\n━━━━━━━━━━━━━━━━━━━━\n{caption_text}"
        if caption_text
        else "📢 <b>ANNOUNCEMENT</b>"
    )

    users = get_all_users()
    chats = _get_all_broadcast_chats()

    status_msg = await event.reply(
        premium_emoji(
            f"📢 <b>Broadcasting...</b>\n"
            f"👥 <b>Users:</b> <code>{len(users)}</code> | 📣 <b>Channels/Groups:</b> <code>{len(chats)}</code>"
        ),
        parse_mode="html"
    )

    u_sent = 0
    u_failed = 0
    for uid in users:
        try:
            if media is not None:
                await bot.send_file(uid, file=media, caption=premium_emoji(body_html), parse_mode="html")
            else:
                await bot.send_message(uid, premium_emoji(body_html), parse_mode="html")
            u_sent += 1
            await asyncio.sleep(0.05)
        except FloodWaitError as e:
            await asyncio.sleep(e.seconds)
            try:
                if media is not None:
                    await bot.send_file(uid, file=media, caption=premium_emoji(body_html), parse_mode="html")
                else:
                    await bot.send_message(uid, premium_emoji(body_html), parse_mode="html")
                u_sent += 1
            except Exception:
                u_failed += 1
        except Exception:
            u_failed += 1

    c_sent = 0
    c_failed = 0
    for chat_target in chats:
        try:
            ent = await _resolve_target_entity(chat_target)
            if media is not None:
                await bot.send_file(ent, file=media, caption=premium_emoji(body_html), parse_mode="html")
            else:
                await bot.send_message(ent, premium_emoji(body_html), parse_mode="html")
            c_sent += 1
            await asyncio.sleep(0.1)
        except FloodWaitError as e:
            await asyncio.sleep(e.seconds)
            try:
                ent = await _resolve_target_entity(chat_target)
                if media is not None:
                    await bot.send_file(ent, file=media, caption=premium_emoji(body_html), parse_mode="html")
                else:
                    await bot.send_message(ent, premium_emoji(body_html), parse_mode="html")
                c_sent += 1
            except Exception:
                c_failed += 1
        except Exception:
            c_failed += 1

    await status_msg.edit(
        premium_emoji(
            f"✅ <b>Broadcast Complete!</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"👥 <b>Users Sent:</b> <code>{u_sent}/{len(users)}</code> (Failed: <code>{u_failed}</code>)\n"
            f"📣 <b>Channels/Groups Sent:</b> <code>{c_sent}/{len(chats)}</code> (Failed: <code>{c_failed}</code>)"
        ),
        parse_mode="html"
    )


@bot.on(events.NewMessage(pattern=r"^/fb(?:@\w+)?(?:\s+([\s\S]+))?$"))
async def feedback_submit_cmd(event):
    uid = event.sender_id
    save_user(uid)
    if not await gate_user_access(event, require_full_check=True):
        return
    m = event.pattern_match
    txt = (m.group(1) if m and m.group(1) else "").strip()
    media = event.message.media if getattr(event, "media", None) else None
    if not txt and not media:
        await event.reply(premium_emoji("❌ Feedback message ya screenshot bhejo: <code>/fb Hit laga!</code>"), parse_mode="html")
        return
    fb_id = secrets.token_hex(6).upper()
    _PENDING_FEEDBACKS[fb_id] = {"user_id": uid, "text": txt or "Hit Screenshot", "media": media, "approved": False}
    btn = [[Button.inline("✅ Approved", f"fb_approve:{fb_id}".encode())]]
    await bot.send_message(int(OWNER_ID), premium_emoji(f"📥 <b>Feedback from <code>{uid}</code>:</b>\n{txt}"), file=media, buttons=btn, parse_mode="html")
    await event.reply(premium_emoji("✅ Feedback owner approval ke liye bhej diya gaya hai!"), parse_mode="html")


@bot.on(events.CallbackQuery(pattern=rb"fb_approve:([A-Fa-f0-9]+)"))
async def fb_approve_cb(event):
    if not _is_strict_owner(event.sender_id):
        await event.answer("❌ Owner only!", alert=True)
        return
    m = event.pattern_match
    if not m:
        return
    fb_id = m.group(1).decode("utf-8").upper()
    fb = _PENDING_FEEDBACKS.get(fb_id)
    if not fb or fb.get("approved"):
        await event.answer("⚠️ Already processed or expired!", alert=True)
        return
    fb["approved"] = True
    await event.answer("✅ Approved!", alert=False)
    try:
        await event.edit(buttons=None)
    except Exception:
        pass


@bot.on(events.NewMessage(pattern=r"^/addadmin(?:\s+(\d+))?$"))
async def add_admin_handler(event):
    if not _is_strict_owner(event.sender_id):
        return
    m = event.pattern_match
    raw_id = m.group(1) if m else None
    if not raw_id or not raw_id.isdigit():
        await event.reply(premium_emoji("❌ Usage: <code>/addadmin USER_ID</code>"), parse_mode="html")
        return
    admins = add_bot_admin(int(raw_id))
    await event.reply(premium_emoji(f"✅ Added admin <code>{raw_id}</code> (Total: <code>{len(admins)}</code>)"), parse_mode="html")


@bot.on(events.NewMessage(pattern=r"^/rmadmin(?:\s+(\d+))?$"))
async def rm_admin_handler(event):
    if not _is_strict_owner(event.sender_id):
        return
    m = event.pattern_match
    raw_id = m.group(1) if m else None
    if not raw_id or not raw_id.isdigit():
        await event.reply(premium_emoji("❌ Usage: <code>/rmadmin USER_ID</code>"), parse_mode="html")
        return
    ok, admins = remove_bot_admin(int(raw_id))
    await event.reply(premium_emoji(f"{'🗑 Removed' if ok else '⚠️ Failed'} admin <code>{raw_id}</code>"), parse_mode="html")


@bot.on(events.NewMessage(pattern=r"^/admins(?:@\w+)?$"))
async def list_admins_handler(event):
    if not _is_strict_owner(event.sender_id):
        return
    dyn = load_dynamic_admins()
    await event.reply(premium_emoji(f"👑 <b>Owner:</b> <code>{OWNER_ID}</code>\n🛡️ <b>Extra Admins:</b> <code>{dyn}</code>"), parse_mode="html")


@bot.on(events.NewMessage(pattern=r"^/owner(?:@\w+)?$"))
async def owner_panel_handler(event):
    if not _is_strict_owner(event.sender_id):
        return
    msg = (
        f"👑 <b>OWNER PANEL</b>\n"
        f"• <code>/addadmin ID</code> · <code>/rmadmin ID</code> · <code>/admins</code>\n"
        f"• <code>/pauseall</code> · <code>/resumeall</code> · <code>/stopall</code>\n"
        f"• <code>/broadcast MSG</code> · <code>/maintenance on|off</code>"
    )
    await event.reply(premium_emoji(msg), parse_mode="html")



def _build_gates_panel():
    states = load_gate_states()
    lines = ["🎛️ <b>GATEWAY MANAGER</b>\n━━━━━━━━━━━━━━━━━━━━"]
    buttons = []
    icon_map = {"active": "✅ ACTIVE", "disabled": "⛔ DISABLED", "upcoming": "🚀 UPCOMING"}
    for gk, (label, _) in MANAGED_GATES.items():
        st = states.get(gk, "active")
        lines.append(f"• <code>/{gk}</code> ({label}) → <b>{icon_map.get(st, st.upper())}</b>")
        buttons.append([
            Button.inline(f"✅ {gk}", f"gstate_{gk}_active".encode()),
            Button.inline(f"⛔ {gk}", f"gstate_{gk}_disabled".encode()),
            Button.inline(f"🚀 {gk}", f"gstate_{gk}_upcoming".encode()),
        ])
    return "\n".join(lines), buttons


@bot.on(events.NewMessage(pattern=r"^/gates(?:@\w+)?$"))
async def gates_panel_cmd(event):
    if not _is_any_admin(event.sender_id):
        await event.reply(premium_emoji("❌ <b>Admin / Owner only.</b>"), parse_mode="html")
        return
    txt, btns = _build_gates_panel()
    await event.reply(premium_emoji(txt), buttons=btns, parse_mode="html")


@bot.on(events.NewMessage(pattern=r"^/setgate\s+(\w+)\s+(active|enable|disabled|disable|upcoming)$"))
async def set_gate_state_cmd(event):
    if not _is_any_admin(event.sender_id):
        await event.reply(premium_emoji("❌ <b>Admin / Owner only.</b>"), parse_mode="html")
        return
    m = event.pattern_match
    gk = m.group(1).strip().lower()
    st_in = m.group(2).strip().lower()
    ok, res_st = set_gate_state(gk, st_in)
    if not ok:
        await event.reply(premium_emoji(f"❌ <code>{res_st}</code>"), parse_mode="html")
        return
    await event.reply(
        premium_emoji(f"✅ Gate <code>/{gk}</code> set to <b>{res_st.upper()}</b>!"),
        parse_mode="html"
    )


@bot.on(events.CallbackQuery(pattern=rb"^gstate_([a-z0-9]+)_(active|disabled|upcoming)$"))
async def gstate_callback_handler(event):
    if not _is_any_admin(event.sender_id):
        await event.answer("❌ Admin / Owner only!", alert=True)
        return
    m = event.pattern_match
    gk = m.group(1).decode("utf-8")
    st_val = m.group(2).decode("utf-8")
    ok, res_st = set_gate_state(gk, st_val)
    if not ok:
        await event.answer(f"❌ {res_st}", alert=True)
        return
    await event.answer(f"✅ /{gk} -> {res_st.upper()}", alert=False)
    txt, btns = _build_gates_panel()
    try:
        await event.edit(premium_emoji(txt), buttons=btns, parse_mode="html")
    except Exception:
        pass

@bot.on(events.NewMessage(pattern=r"^/admin(?:@\w+)?$"))
async def admin_panel_cmd(event):
    if not _is_any_admin(event.sender_id):
        return
    await event.reply(
        premium_emoji(
            "🛡️ <b>ADMIN PANEL</b>\n"
            "• <code>/addchannel ID [URL] [Label]</code> · <code>/rmchannel ID</code> · <code>/channels</code>\n"
            "• <code>/api</code> · <code>/addapi URL</code> · <code>/rmapi NUM_or_URL</code>\n"
            "• <code>/stats</code> · <code>/broadcast MSG</code> · <code>/maintenance on|off</code> · <code>/Notice MSG</code>"
        ),
        parse_mode="html",
    )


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


@bot.on(events.NewMessage(pattern=r"^/api(?:@\w+)?$"))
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
    m = event.pattern_match
    if not m:
        return
    _sync_api_metrics()
    idx = int(m.group(1).decode()) - 1
    if idx < 0 or idx >= len(SHOPIFY_APIS):
        await event.answer("❌ Invalid API index!", alert=True)
        return
    api = SHOPIFY_APIS[idx]
    if api in _disabled_apis:
        _disabled_apis.discard(api)
        if api in _api_metrics:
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


@bot.on(events.NewMessage(pattern=r"^/addapi\s+(.+)$"))
async def cmd_add_shopify_api(event):
    if not _is_any_admin(event.sender_id):
        return

    m = event.pattern_match
    if not m:
        return

    url = m.group(1).strip().rstrip("/?")

    if not url.startswith(("http://", "https://")):
        url = f"https://{url}"

    if not url or "." not in url:
        await event.reply("❌ Invalid API URL.")
        return

    if url in SHOPIFY_APIS:
        await event.reply("⚠️ This API is already added.")
        return

    msg = await event.reply(premium_emoji(f"⏳ Testing API endpoint:\n<code>{url}</code>"), parse_mode="html")
    ok, ms, info = await check_shopify_api_health(url)
    if not ok:
        await msg.edit(premium_emoji(f"❌ <b>API Offline / Invalid</b>\n<code>{url}</code>\nReason: <code>{info}</code>"), parse_mode="html")
        return

    updated = list(SHOPIFY_APIS)
    updated.append(url)
    save_shopify_apis(updated)
    _sync_api_metrics()

    await msg.edit(
        premium_emoji(
            f"✅ <b>Shopify API Added!</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"🌐 <code>{url}</code>\n"
            f"⏱️ Latency: <code>{ms}ms</code>\n"
            f"📊 Total APIs: <code>{len(SHOPIFY_APIS)}</code>"
        ),
        parse_mode="html"
    )


@bot.on(events.NewMessage(pattern=r"^/rmapi\s+(.+)$"))
async def cmd_rm_shopify_api(event):
    if not _is_any_admin(event.sender_id):
        return

    m = event.pattern_match
    if not m:
        return

    target = m.group(1).strip()

    if not SHOPIFY_APIS:
        await event.reply("⚠️ No APIs available.")
        return

    if len(SHOPIFY_APIS) <= 1:
        await event.reply(
            premium_emoji("⚠️ Last API cannot be removed."),
            parse_mode="html"
        )
        return

    if target.isdigit():
        index = int(target) - 1

        if index < 0 or index >= len(SHOPIFY_APIS):
            await event.reply("❌ Invalid API number.")
            return

        removed_api = SHOPIFY_APIS[index]
        updated = list(SHOPIFY_APIS)
        updated.pop(index)

    else:
        removed_api = next(
            (api for api in SHOPIFY_APIS if api.rstrip("/") == target.rstrip("/")),
            None
        )

        if removed_api is None:
            await event.reply("❌ API not found.")
            return

        updated = [api for api in SHOPIFY_APIS if api != removed_api]

    save_shopify_apis(updated)
    _sync_api_metrics()

    await event.reply(
        premium_emoji(
            f"✅ API removed successfully!\n\n"
            f"🗑 Removed: <code>{removed_api}</code>\n"
            f"📊 Remaining APIs: <code>{len(SHOPIFY_APIS)}</code>"
        ),
        parse_mode="html"
    )


@bot.on(events.NewMessage(pattern=r"^/stats(?:@\w+)?$"))
async def admin_stats_cmd(event):
    if not _is_owner_or_admin(event.sender_id):
        return
    _sync_api_metrics()
    api_lines = "\n".join(
        f"├─ {'⛔' if u in _disabled_apis else ('✅' if _api_metrics.get(u, {}).get('healthy') else '❌')} <code>{u}</code> ({int(_api_metrics.get(u, {}).get('avg_ms', 0))}ms)"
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


@bot.on(events.NewMessage(pattern=r"^/Notice(?:\s|$)(.*)"))
async def notice_to_all_cmd(event):
    if not _is_owner_or_admin(event.sender_id):
        return
    m = event.pattern_match
    notice_text = (m.group(1) if m and m.group(1) else "").strip()
    if not notice_text:
        await event.reply("⚠️ Notice message do! Example: /Notice Bot update aaya hai")
        return
    users = get_all_users()
    sent = 0
    for uid in users:
        try:
            await bot.send_message(uid, f"📢 NOTICE FROM ADMIN\n\n{notice_text}")
            sent += 1
            await asyncio.sleep(0.05)
        except Exception:
            pass
    await event.reply(f"✅ Notice sent to {sent}/{len(users)} users.")


@bot.on(events.NewMessage(pattern=r"^/chkproxy\s+(\S+)"))
async def chk_proxy_cmd(event):
    if not _is_any_admin(event.sender_id):
        return
    m = event.pattern_match
    if not m:
        return
    px = m.group(1).strip()
    res = await test_proxy(px)
    await event.reply(premium_emoji(f"🔌 Proxy: <code>{px}</code> -> <b>{res.get('status', 'dead').upper()}</b> ({res.get('ms', 0)}ms)"), parse_mode="html")


@bot.on(events.NewMessage(pattern=r"^/clearproxy(?:@\w+)?$"))
async def clear_proxy_cmd(event):
    if not _is_any_admin(event.sender_id):
        return
    async with aiofiles.open(PROXY_FILE, "w", encoding="utf-8") as f:
        await f.write("")
    await event.reply(premium_emoji("✅ Cleared all proxies."), parse_mode="html")


@bot.on(events.NewMessage(pattern=r"^/getproxy(?:@\w+)?$"))
async def get_proxy_cmd(event):
    if not _is_any_admin(event.sender_id):
        return
    cur = load_proxies()
    await event.reply(premium_emoji(f"🔌 <b>Saved Proxies:</b> <code>{len(cur)}</code>"), parse_mode="html")


# ============================================================
# RAZORPAY, PAYPAL, AUTHORIZE.NET, STRIPE AUTH & HITTERS
# ============================================================
@bot.on(events.NewMessage(pattern=r"^/rzp(?:\s+([\s\S]+))?$"))
async def razorpay_single_cmd(event):
    if not await gate_user_access(event, require_full_check=True):
        return
    user_id = event.sender_id
    ok_lim, _ = await enforce_user_check_limits(event, user_id, card_count=1, is_bulk=False)
    if not ok_lim:
        return
    m = event.pattern_match
    raw_arg = (m.group(1) if m and m.group(1) else "").strip()
    cards = extract_cc(raw_arg)
    url_m = re.search(r"(https?://\S+)", raw_arg)
    if not cards or not url_m:
        await event.reply(premium_emoji("❌ <b>Usage:</b> <code>/rzp https://pages.razorpay.com/pl_xxxx 4111111111111111|12|2028|123</code>"), parse_mode="html")
        return
    card = cards[0]
    rzp_url = url_m.group(1).strip()
    proxies = load_proxies()
    px = random.choice(proxies) if proxies else None
    msg = await event.reply(premium_emoji(f"⚡ <b>Checking Razorpay...</b>\n<code>{card}</code>"), parse_mode="html")
    t0 = time.monotonic()
    resp_txt = await _rzp_check_async(rzp_url, px, card)
    elapsed = time.monotonic() - t0
    update_daily_usage(user_id, 1)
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


async def _run_single_custom_gate(event, gate_name: str, check_coro):
    user_id = event.sender_id
    save_user(user_id)
    if not await gate_user_access(event, require_full_check=True):
        return
    g_st = get_gate_state(gate_name.lower())
    if g_st == "disabled":
        await event.reply(
            premium_emoji(
                f"⛔ <b>{gate_name.upper()} — DISABLED</b>\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"<i>Ye gateway abhi <b>DISABLED</b> hai.</i>"
            ),
            parse_mode="html"
        )
        return
    if g_st == "upcoming" or gate_name.lower() in _UPCOMING_GATE_NAMES:
        await event.reply(
            premium_emoji(
                f"🚀 <b>{gate_name.upper()} — UPCOMING</b>\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"<i>Ye gateway abhi <b>UPCOMING</b> mein hai. Jaldi hi live hoga!</i>"
            ),
            parse_mode="html"
        )
        return
    ok_lim, _ = await enforce_user_check_limits(event, user_id, card_count=1, is_bulk=False)
    if not ok_lim:
        return
    raw_txt = (event.message.text or "").split(" ", 1)
    if len(raw_txt) < 2 or not raw_txt[1].strip():
        await event.reply(premium_emoji(f"⚠️ <b>Usage:</b> <code>/{gate_name.lower()} 4111111111111111|12|2028|123</code>"), parse_mode="html")
        return
    cards = extract_cc(raw_txt[1])
    if not cards:
        await event.reply(premium_emoji("❌ Invalid CC format. Use: <code>card|mm|yyyy|cvv</code>"), parse_mode="html")
        return
    card = cards[0]
    proxies = load_proxies()
    px = random.choice(proxies) if proxies else None
    msg = await event.reply(premium_emoji(f"⚡ <b>Checking {gate_name.upper()}...</b>\n<code>{card}</code>"), parse_mode="html")
    t0 = time.monotonic()
    res = await check_coro(card, px)
    elapsed = time.monotonic() - t0
    update_daily_usage(user_id, 1)
    try:
        sender = await event.get_sender()
        fname = sender.first_name or "User"
    except Exception:
        fname = "User"
    formatted = await _format_hit_card(user_id, res, res.get("status", "Dead"), fname, elapsed_sec=elapsed, mask_card=False)
    await msg.edit(premium_emoji(formatted), buttons=[[Button.inline("𝘾𝙊𝙋𝙔 𝘾𝘾", f"copycc_{card}".encode())]], parse_mode="html")
    if res.get("status") in ("Charged", "Approved"):
        await send_realtime_hit_group(user_id, res, res["status"], fname, elapsed_sec=elapsed)


async def _run_mass_custom_gate(event, gate_label: str, check_coro):
    user_id = event.sender_id
    chat_id = event.chat_id
    save_user(user_id)
    if not await gate_user_access(event, require_full_check=True):
        return
    cmd_prefix = (event.message.text or "").split()[0].lstrip("/").split("@")[0].lower()
    m_st = get_gate_state(cmd_prefix)
    if m_st == "disabled":
        await event.reply(
            premium_emoji(
                f"⛔ <b>{gate_label} MASS — DISABLED</b>\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"<i>Ye mass gateway abhi <b>DISABLED</b> hai.</i>"
            ),
            parse_mode="html"
        )
        return
    if m_st == "upcoming" or any(tag in gate_label.upper() for tag in ("PAYPAL", "AUTHORIZE.NET")):
        await event.reply(
            premium_emoji(
                f"🚀 <b>{gate_label} — UPCOMING</b>\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"<i>Ye mass gateway abhi <b>UPCOMING</b> mein hai. Jaldi hi live hoga!</i>"
            ),
            parse_mode="html"
        )
        return
    if not event.reply_to_msg_id:
        await event.reply(premium_emoji(f"📄 Reply to a <code>.txt</code> file for <b>{gate_label} Mass</b>."), parse_mode="html")
        return
    rep = await event.get_reply_message()
    if not rep or not rep.file or not str(rep.file.name).endswith(".txt"):
        await event.reply(premium_emoji("❌ Sirf <code>.txt</code> file reply karo."), parse_mode="html")
        return

    fpath = await rep.download_media()
    try:
        async with aiofiles.open(fpath, "r", encoding="utf-8", errors="ignore") as f:
            content = await f.read()
    finally:
        try:
            os.remove(fpath)
        except Exception:
            pass

    cards = extract_cc(content)
    if not cards:
        await event.reply(premium_emoji("❌ File mein koi valid CC nahi mila."), parse_mode="html")
        return

    if not await _enforce_concurrent_and_free_line_cap(event, user_id, content, len(cards)):
        return

    limits = get_user_tier_limits(user_id)
    if len(cards) > limits["file_cap"]:
        cards = cards[:limits["file_cap"]]

    ok_lim, _ = await enforce_user_check_limits(event, user_id, card_count=len(cards), is_bulk=True)
    if not ok_lim:
        return

    USER_ACTIVE_BULK[user_id] = True
    try:
        sender = await event.get_sender()
        username = sender.first_name or f"user_{user_id}"
    except Exception:
        username = f"user_{user_id}"

    proxies = load_proxies()
    status_msg = await event.reply(premium_emoji(f"⚡ <b>{gate_label} MASS</b> — Checking <code>{len(cards)}</code> cards..."), parse_mode="html")
    total_cards = len(cards)
    session_key = f"cg_{user_id}_{status_msg.id}"
    all_results = {"charged": [], "approved": [], "dead": [], "error_cards": [], "errors": 0, "total": total_cards, "checked": 0, "start_time": time.time()}
    stop_event = asyncio.Event()
    workers = []
    active_sessions[session_key] = {
        "paused": False, "stopped": False, "stop_event": stop_event, "workers": workers,
        "owner_id": user_id, "chat_id": chat_id, "message_id": status_msg.id, "username": username, "results": all_results
    }

    queue = asyncio.Queue()
    for c in cards:
        await queue.put(c)

    last_ui = [time.time()]
    ui_lock = asyncio.Lock()

    async def worker():
        while not stop_event.is_set() and session_key in active_sessions:
            st = active_sessions.get(session_key)
            if not st or st.get("stopped"):
                break
            if st.get("paused") is True or is_global_paused():
                await asyncio.sleep(0.3)
                continue
            try:
                card = queue.get_nowait()
            except asyncio.QueueEmpty:
                break
            px = random.choice(proxies) if proxies else None
            t0 = time.monotonic()
            res = await check_coro(card, px)
            el = time.monotonic() - t0
            all_results["checked"] += 1
            update_daily_usage(user_id, 1)
            if res.get("status") == "Charged":
                all_results["charged"].append(res)
                await send_realtime_hit_group(user_id, res, "Charged", username, elapsed_sec=el)
            elif res.get("status") == "Approved":
                all_results["approved"].append(res)
                await send_realtime_hit_group(user_id, res, "Approved", username, elapsed_sec=el)
            else:
                all_results["dead"].append(res)
            queue.task_done()
            if (time.time() - last_ui[0] >= 2.0 or all_results["checked"] == total_cards) and not ui_lock.locked():
                async with ui_lock:
                    last_ui[0] = time.time()
                    await update_progress(chat_id, status_msg.id, all_results, all_results["checked"], username, session_key=session_key)

    workers.extend([asyncio.create_task(worker()) for _ in range(min(limits["workers"], total_cards))])
    try:
        await asyncio.gather(*workers, return_exceptions=True)
    finally:
        USER_ACTIVE_BULK.pop(user_id, None)
        active_sessions.pop(session_key, None)
        try:
            await status_msg.delete()
        except Exception:
            pass
        await send_final_results(chat_id, all_results)


@bot.on(events.NewMessage(pattern=r"^/pp(?:@\w+)?(?:\s|$)"))
async def paypal_single_cmd(event):
    await _run_single_custom_gate(event, "pp", check_paypal_charge_card)


@bot.on(events.NewMessage(pattern=r"^/mpp(?:@\w+)?(?:\s|$)"))
async def paypal_mass_cmd(event):
    await _run_mass_custom_gate(event, "PAYPAL $1.00", check_paypal_charge_card)


@bot.on(events.NewMessage(pattern=r"^/au(?:@\w+)?(?:\s|$)"))
async def authorizenet_single_cmd(event):
    await _run_single_custom_gate(event, "au", check_authorizenet_card)


@bot.on(events.NewMessage(pattern=r"^/mau(?:@\w+)?(?:\s|$)"))
async def authorizenet_mass_cmd(event):
    await _run_mass_custom_gate(event, "AUTHORIZE.NET $1.00", check_authorizenet_card)


@bot.on(events.NewMessage(pattern=r"^/sa(?:@\w+)?(?:\s|$)"))
async def stripe_auth_single_cmd(event):
    await _run_single_custom_gate(event, "sa", check_stripe_auth_card)


@bot.on(events.NewMessage(pattern=r"^/msa(?:@\w+)?(?:\s|$)"))
async def stripe_auth_mass_cmd(event):
    await _run_mass_custom_gate(event, "STRIPE AUTH", check_stripe_auth_card)


@bot.on(events.NewMessage(pattern=r"^/mrzp(?:\s+(https?://\S+))?$"))
async def razorpay_mass_cmd(event):
    m = event.pattern_match
    url_arg = (m.group(1) if m and m.group(1) else "").strip()
    if not url_arg:
        await event.reply(premium_emoji("⚠️ <b>Usage:</b> Reply to <code>.txt</code> file with <code>/mrzp https://pages.razorpay.com/pl_xxxx</code>"), parse_mode="html")
        return

    async def _rzp_wrapper(card, px):
        txt = await _rzp_check_async(url_arg, px, card)
        is_hit = "payment_id:" in txt.lower() or "charged" in txt.lower()
        return {"status": "Charged" if is_hit else "Dead", "message": txt, "card": card, "gateway": "RAZORPAY", "price": "1.00 INR"}

    await _run_mass_custom_gate(event, "RAZORPAY", _rzp_wrapper)


@bot.on(events.NewMessage(pattern=r"^/st(?:@\w+)?(?:\s|$)"))
async def stripe_hitter_cmd(event):
    user_id = event.sender_id
    save_user(user_id)
    if not await gate_user_access(event, require_full_check=True):
        return
    if get_gate_state("st") == "disabled":
        await event.reply(premium_emoji("⛔ <b>/st Stripe Hitter abhi DISABLED hai.</b>"), parse_mode="html")
        return
    if get_gate_state("st") == "upcoming":
        await event.reply(premium_emoji("🚀 <b>/st Stripe Hitter — UPCOMING</b>"), parse_mode="html")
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
    lim = get_user_tier_limits(user_id)
    cards = extract_cc(raw_cc)[: lim["hitter_cap"]]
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


@bot.on(events.NewMessage(pattern=r"^/hit(?:@\w+)?(?:\s|$)"))
async def whop_hitter_cmd(event):
    user_id = event.sender_id
    save_user(user_id)
    if not await gate_user_access(event, require_full_check=True):
        return
    if get_gate_state("hit") == "disabled":
        await event.reply(premium_emoji("⛔ <b>/hit Whop Hitter abhi DISABLED hai.</b>"), parse_mode="html")
        return
    if get_gate_state("hit") == "upcoming":
        await event.reply(premium_emoji("🚀 <b>/hit Whop Hitter — UPCOMING</b>"), parse_mode="html")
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
    lim = get_user_tier_limits(user_id)
    cards = extract_cc(raw_text)[: lim["hitter_cap"]]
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


@bot.on(events.NewMessage(pattern=r"^/start(?:@\w+)?$"))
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

    welcome_msg = (
        f"<b>╭──────────────────────────╮</b>\n"
        f"<b>│  ⚡ 𝘼𝙐𝙏𝙊 𝙎𝙃𝙊𝙋𝙄𝙁𝙔 𝘽𝙊𝙏 ⚡  │</b>\n"
        f"<b>╰──────────────────────────╯</b>\n"
        f"<blockquote>\n"
        f"<b>👤 𝗨𝘀𝗲𝗿    :</b> <a href=\"tg://user?id={user_id}\">{first_name}</a>\n"
        f"<b>🆔 𝗨𝘀𝗲𝗿 𝗜𝗗 :</b> <code>{user_id}</code>\n"
        f"<b>{plan_emoji} 𝗔𝗰𝗰𝗲𝘀𝘀  :</b> <b>{plan}</b>\n"
        f"<b>📅 𝗦𝘁𝗮𝘁𝘂𝘀  :</b> <code>{joined}</code>\n"
        f"<b>💰 𝗖𝗿𝗲𝗱𝗶𝘁𝘀 :</b> <code>{'∞' if is_admin(user_id) else get_user_credits(user_id)}</code>\n"
        f"</blockquote>\n"
        f"<b>👑 𝗗𝗲𝘃     :</b> <a href=\"tg://user?id={OWNER_ID}\">{OWNER_NAME}</a>\n"
        f"<b>🎁 𝗙𝗿𝗲𝗲 𝗖𝗹𝗮𝗶𝗺:</b> <code>/claim</code> (<code>+1500</code> every 8h)"
    )

    await bot.send_file(
        event.chat_id,
        file=PHOTO_URL,
        caption=premium_emoji(welcome_msg),
        buttons=_build_start_buttons(),
        parse_mode="html",
        force_document=False
    )


@bot.on(events.CallbackQuery(data=b"back_to_start"))
async def back_to_start_cb(event):
    await event.edit(
        premium_emoji("<b>⚡ Main Menu — Send <code>/start</code> or choose an option:</b>"),
        buttons=_build_start_buttons(),
        parse_mode="html"
    )


@bot.on(events.CallbackQuery(data=b"checker"))
async def checker_cb(event):
    await event.edit(
        premium_emoji(
            "<b>⚡ GATEWAYS</b>\n"
            "• <code>/
