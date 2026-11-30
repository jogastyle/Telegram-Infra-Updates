import os, logging
from dotenv import load_dotenv
load_dotenv() 

# --- Keep Alive Web Server (Render ke liye zaroori) ---
from flask import Flask
from threading import Thread

web_app = Flask('')

@web_app.route('/')
def home():
    return "Bot is alive and running!"

def run_web():
    # Render jo PORT dega, wahi use karega. Local test ke liye 8080 default hai.
    port = int(os.environ.get("PORT", 8080))
    web_app.run(host='0.0.0.0', port=port)
    
def keep_alive():
    t = Thread(target=run_web)
    t.start()
# ------------------------------------------------------

from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
import registry
from excel_parser import parse_excel, parse_time
from alerts import build_alerts, tsm_message, zsm_summary, broadcast_message, cutoff_time

logging.basicConfig(level=logging.INFO)
BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
ADMIN_IDS = [int(x) for x in os.environ.get("ADMIN_IDS", "").split(",") if x.strip()]

def _admin(update):
    return update.effective_user.id in ADMIN_IDS

async def _need_admin(update):
    if not _admin(update):
        await update.message.reply_text("⛔ Not authorized."); return False
    return True

async def _safe_send(bot, chat_id, text):
    try:
        for i in range(0, len(text), 4000):
            await bot.send_message(chat_id=chat_id, text=text[i:i+4000])
        return True
    except Exception as e:
        logging.warning(f"send failed to {chat_id}: {e}"); return False

async def start(update, ctx):
    u = update.effective_user
    linked = registry.link_user(u.username, u.id)
    msg = f"Hi {u.first_name}!"
    if linked: msg += f"\nLinked: {', '.join(linked)}"
    if _admin(update): msg += "\nYou are admin. /help for commands."
    await update.message.reply_text(msg)

async def help_cmd(update, ctx):
    await update.message.reply_text(
        "Commands:\n"
        "/add_tsm <name> <@user> [zsm]\n/remove_tsm <name>\n/mark_vacant <name>\n"
        "/add_zsm <name> <@user>\n/remove_zsm <name>\n/map_tsm_zsm <tsm> <zsm>\n"
        "/list /vacant /unmapped\n"
        "/set_activation_time HH:MM\n/set_target_lag <pct>\n\n"
        "Excel bhejo caption with time (9:30am / 2pm / 14:00)"
    )

async def add_tsm(update, ctx):
    if not await _need_admin(update): return
    if len(ctx.args) < 2: return await update.message.reply_text("Usage: /add_tsm <name> <@user> [zsm]")
    _, m = registry.add_tsm(ctx.args[0], ctx.args[1], ctx.args[2] if len(ctx.args) > 2 else None)
    await update.message.reply_text(m)

async def remove_tsm(update, ctx):
    if not await _need_admin(update) or len(ctx.args) != 1: return
    _, m = registry.remove_tsm(ctx.args[0]); await update.message.reply_text(m)

async def mark_vacant(update, ctx):
    if not await _need_admin(update) or len(ctx.args) != 1: return
    _, m = registry.mark_vacant(ctx.args[0]); await update.message.reply_text(m)

async def add_zsm(update, ctx):
    if not await _need_admin(update) or len(ctx.args) != 2: return
    _, m = registry.add_zsm(ctx.args[0], ctx.args[1]); await update.message.reply_text(m)

async def remove_zsm(update, ctx):
    if not await _need_admin(update) or len(ctx.args) != 1: return
    _, m = registry.remove_zsm(ctx.args[0]); await update.message.reply_text(m)

async def map_tsm_zsm(update, ctx):
    if not await _need_admin(update) or len(ctx.args) != 2: return
    _, m = registry.map_tsm_zsm(ctx.args[0], ctx.args[1]); await update.message.reply_text(m)

async def list_cmd(update, ctx):
    if not await _need_admin(update): return
    d = registry.load()
    lines = ["👥 ZSM:"]
    if not d["zsms"]: lines.append("  (none)")
    for n, z in d["zsms"].items():
        ts = [t for t, i in d["tsms"].items() if i.get("zsm") == n]
        lines.append(f"  • {n} ({z.get('username') or '-'}) → {', '.join(ts) or 'none'}")
    lines += ["", "👤 TSM:"]
    if not d["tsms"]: lines.append("  (none)")
    for n, t in d["tsms"].items():
        st = "ACTIVE" if t.get("active", True) else "VACANT"
        lines.append(f"  • {n} [{st}] ({t.get('username') or '-'}) → ZSM: {t.get('zsm') or 'UNMAPPED'}")
    lines += ["", f"Config: cutoff={d['config']['activation_threshold']}, lag={d['config']['target_lag_pct']}%"]
    await update.message.reply_text("\n".join(lines))

async def vacant_cmd(update, ctx):
    if not await _need_admin(update): return
    v = [n for n, t in registry.load()["tsms"].items() if not t.get("active", True)]
    await update.message.reply_text("Vacant: " + (", ".join(v) or "none"))

async def unmapped_cmd(update, ctx):
    if not await _need_admin(update): return
    u = [n for n, t in registry.load()["tsms"].items() if not t.get("zsm") and t.get("active", True)]
    await update.message.reply_text("Unmapped: " + (", ".join(u) or "none"))

async def set_act_time(update, ctx):
    if not await _need_admin(update) or len(ctx.args) != 1: return
    registry.update_config(activation_threshold=ctx.args[0])
    await update.message.reply_text(f"✅ cutoff = {ctx.args[0]}")

async def set_lag(update, ctx):
    if not await _need_admin(update) or len(ctx.args) != 1: return
    try: p = int(ctx.args[0])
    except ValueError: return await update.message.reply_text("Invalid number.")
    registry.update_config(target_lag_pct=p)
    await update.message.reply_text(f"✅ target lag = {p}%")

async def handle_doc(update, ctx):
    if not await _need_admin(update): return
    doc = update.message.document
    if not doc.file_name.lower().endswith((".xlsx", ".xls")):
        return await update.message.reply_text("Sirf .xlsx / .xls bhejo.")
    check_time = parse_time((update.message.caption or "").strip())
    if not check_time:
        return await update.message.reply_text("⚠️ Caption mein time likho (e.g. 9:30am / 2pm / 14:00)")

    f = await ctx.bot.get_file(doc.file_id)
    local = f"temp_{doc.file_id}.xlsx"
    await f.download_to_drive(local)
    try:
        rows, det, missing = parse_excel(local)
        if rows is None:
            return await update.message.reply_text(f"❌ Missing columns: {missing}\nDetected: {det}")

        reg = registry.load()
        res = build_alerts(rows, reg, check_time, det)
        cut = cutoff_time(reg["config"])
        sent = failed = 0

        # Per-TSM distributor-wise alerts
        for tsm, dists in res["by_tsm"].items():
            info = reg["tsms"][tsm]
            cid = info.get("chat_id") or info.get("username")
            for dist, data in dists.items():
                ok = await _safe_send(ctx.bot, cid, tsm_message(tsm, dist, data, cut))
                sent += ok; failed += (not ok)

        # ZSM summaries
        zsm_map = {}
        for tsm, dists in res["by_tsm"].items():
            z = reg["tsms"][tsm].get("zsm")
            if z and z in reg["zsms"]:
                zsm_map.setdefault(z, {})[tsm] = dists
        for z, tb in zsm_map.items():
            zi = reg["zsms"][z]
            ok = await _safe_send(ctx.bot, zi.get("chat_id") or zi.get("username"), zsm_summary(z, tb))
            sent += ok; failed += (not ok)

        # Broadcast for unmapped-ZSM TSMs
        for tsm, dists in res["by_tsm"].items():
            z = reg["tsms"][tsm].get("zsm")
            if not z or z not in reg["zsms"]:
                bmsg = broadcast_message(tsm, dists)
                for other, oi in reg["tsms"].items():
                    if other == tsm or not oi.get("active", True): continue
                    ok = await _safe_send(ctx.bot, oi.get("chat_id") or oi.get("username"), bmsg)
                    sent += ok; failed += (not ok)

        # Admin: vacant
        if res["vacant"]:
            lines = ["⚠️ Vacant TSM positions:"]
            for r in res["vacant"]:
                lines.append(f"  • {r['tsm']} / {r['distributor']} / {r['profile_name']} ({r['profile_tag']}) / active: {r['active_time']} / {r['achievement']}/{r['target']}")
            await _safe_send(ctx.bot, update.effective_chat.id, "\n".join(lines))

        # Admin: unknown TSMs
        if res["unknown"]:
            names = sorted(set(r["tsm"] for r in res["unknown"]))
            await _safe_send(ctx.bot, update.effective_chat.id,
                "⚠️ Registry mein nahi hain:\n" + "\n".join(f"  /add_tsm {n} @user zsm" for n in names))

        await _safe_send(ctx.bot, update.effective_chat.id,
            f"✅ Done @ {check_time.strftime('%H:%M')}\nSent={sent}, Failed={failed}\n"
            f"TSMs={len(res['by_tsm'])}, vacant={len(res['vacant'])}, unknown={len(res['unknown'])}")
    except Exception as e:
        logging.exception("err"); await update.message.reply_text(f"❌ Error: {e}")
    finally:
        if os.path.exists(local): os.remove(local)

def main():
    keep_alive() # <--- Yeh Render ke liye zaroori hai
    
    app = Application.builder().token(BOT_TOKEN).build()
    for h, f in [
        ("start", start), ("help", help_cmd),
        ("add_tsm", add_tsm), ("remove_tsm", remove_tsm), ("mark_vacant", mark_vacant),
        ("add_zsm", add_zsm), ("remove_zsm", remove_zsm), ("map_tsm_zsm", map_tsm_zsm),
        ("list", list_cmd), ("vacant", vacant_cmd), ("unmapped", unmapped_cmd),
        ("set_activation_time", set_act_time), ("set_target_lag", set_lag),
    ]:
        app.add_handler(CommandHandler(h, f))
    app.add_handler(MessageHandler(filters.Document.ALL, handle_doc))
    app.run_polling()

if __name__ == "__main__":
    main()
