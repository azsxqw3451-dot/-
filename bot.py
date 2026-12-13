import asyncio
import hmac
import html
import logging
import os
import secrets
import sqlite3
import string
import time
from datetime import datetime, timezone

from aiohttp import ClientSession, web
from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

# ================= НАСТРОЙКИ (ВСЕ ВАШИ ПРИМЕРЫ И ID) =================
BOT_TOKEN = os.getenv(
    "BOT_TOKEN",
    "9251208086:AAGP7ztiuaEvJAkq28WN33A5vh6baYouW4A",
).strip()

DEFAULT_SEND_TOKEN = os.getenv(
    "SEND_API_TOKEN",
    "700660:AAScIYZNSr0HsMga0DGCypqKzVGfq3jhyec",
).strip()

ADMIN_IDS = [8273629569]
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin12345").strip()

# На Render URL подставится сам из RENDER_EXTERNAL_URL
SITE_URL = (
    os.getenv("SITE_URL")
    or os.getenv("RENDER_EXTERNAL_URL")
    or "https://example.com"
).rstrip("/")
SUPPORT_CONTACT = os.getenv("SUPPORT_CONTACT", "@your_support")

# Товар, цены, рефералка
ITEM_TITLE = "CDK Gemini Pro Xiaomi 3 Month (Full) - For Buy >20"
ITEM_PRICE = 0.50
MIN_QTY = 20
REFERRAL_PERCENT = 0.01
DEFAULT_STOCK = 2643
DEFAULT_SOLD = 0
DEFAULT_LANG = "hi"  # По умолчанию хинди (доступны hi / zh / en)

# Генерация claim-токенов (пример: G3-ypGD4EJ4ZsyohrdHap8PoQhk)
CODE_PREFIX = "G3-"
CODE_RANDOM_LEN = 24
CODE_EXAMPLE = "G3-ypGD4EJ4ZsyohrdHap8PoQhk"
CODES_LOG_FILE = "issued_codes.txt"
DB_FILE = "bot.db"

# Таймер ориентировочного ожидания на сайте (шаг каждые 2 реальных часа)
SLA_MIN_HOURS = 30
SLA_MAX_HOURS = 37
STEP_HOURS = 2

# Примеры реквизитов (меняются в любой момент через /admin в боте)
DEFAULT_CRYPTO_ADDR = os.getenv(
    "CRYPTO_ADDRESSES",
    "USDT (TRC20): TYourTRC20AddressHere123456789\n"
    "USDT (TON): UQYourTonAddressHere123456789\n"
    "USDT (BEP20): 0xYourBEP20AddressHere123456789",
)
DEFAULT_SEND_MANUAL = os.getenv("SEND_MANUAL", "@your_send_username | https://t.me/send")
CRYPTO_PAY_API = "https://pay.crypt.bot/api"
# =====================================================================

logging.basicConfig(level=logging.INFO)
router = Router()
ADMIN_SESSIONS: set[str] = set()
BOT_INSTANCE: Bot | None = None

METHOD_RU = {
    "send": "@send (CryptoBot)",
    "crypto": "Крипто-адрес",
    "balance": "Баланс бота",
}

# ================= ЛОКАЛИЗАЦИЯ ПОЛЬЗОВАТЕЛЕЙ (HI / EN / ZH) =================
TEXTS = {
    "hi": {
        "rank_reg": "सामान्य",
        "main_menu": (
            "🔗 <b>रेफरल लिंक:</b> https://t.me/{bot}?start={uid}\n"
            "🎁 दोस्तों को आमंत्रित करें और हर कन्फर्म ऑर्डर पर <b>1%</b> कमाएं।\n"
            "────────────────────────\n"
            "🏆 <b>रैंक:</b> {rank}\n"
            "🔸 <b>STARTER प्रगति:</b> {bar} (${spent:.2f} / $5)\n\n"
            "🌐 @send या क्रिप्टो एड्रेस से USD में खरीदें।"
        ),
        "btn_promo": "📱 GEMINI PRO XIAOMI 3 महीने",
        "btn_shop": "🔥 दुकान 🔥",
        "btn_web": "🌐 ऑर्डर पोर्टल",
        "btn_dep": "💳 टॉप-अप",
        "btn_bal": "💰 बैलेंस",
        "btn_stat": "📊 स्टेटस",
        "btn_sup": "💬 सहायता",
        "btn_ref": "👥 रेफरल (1%)",
        "btn_top": "🏆 आज के टॉप रेफरल",
        "btn_lang": "🌐 भाषा / Language",
        "btn_back": "⬅️ वापस",
        "btn_cancel": "⬅️ रद्द करें",
        "btn_home": "🏠 मुख्य मेनू",
        "shop_title": "🛍 <b>खरीदने के लिए उत्पाद चुनें:</b>",
        "product": (
            "🎁 <b>{title}</b>\n\n"
            "🟡 CDK Upgrade Gemini Pro + 5TB 3 month (Full)\n"
            "✅ Min order: <b>{min_qty} pcs</b>\n\n"
            "🔹 <b>कीमत:</b> ${price:.2f} / 1 पीस\n"
            "💵 <b>न्यूनतम ऑर्डर:</b> {min_qty} पीस (${min_total:.2f})\n"
            "📦 <b>स्टॉक:</b> {stock} | 📈 <b>बिक्री:</b> {sold}"
        ),
        "btn_buy": "💎 खरीदें ({min_qty}+ पीस — ${price:.2f})",
        "no_stock": "स्टॉक पर्याप्त नहीं है!",
        "ask_qty": "🛒 <b>{title}</b>\nकीमत: <b>${price:.2f}</b> | स्टॉक: <b>{stock}</b>\n\n✏️ मात्रा दर्ज करें (न्यूनतम <b>{min_qty}</b>):",
        "err_int": "❌ पूर्ण संख्या दर्ज करें ({min_qty}+):",
        "err_min": "❌ न्यूनतम <b>{min_qty} पीस</b> जरूरी हैं:",
        "err_max": "❌ स्टॉक में केवल <b>{stock} पीस</b> हैं:",
        "ord_conf": "🧾 <b>ऑर्डर पुष्टि</b>\n📦 {title}\n🔢 मात्रा: <b>{qty}</b>\n💵 कुल: <b>${total:.2f}</b>\n\nभुगतान तरीका चुनें:",
        "btn_send": "🤖 @send (CryptoBot)",
        "btn_crypto": "💳 क्रिप्टो एड्रेस",
        "btn_pay_bal": "💰 बैलेंस से भुगतान (${bal:.2f})",
        "expired": "सेशन समाप्त हो गया, फिर से शुरू करें।",
        "low_bal": "पर्याप्त बैलेंस नहीं है!",
        "bal_ok": "✅ <b>ऑर्डर #{oid} बनाया गया!</b>\n<b>${total:.2f}</b> बैलेंस से कटे। एडमिन पुष्टि की प्रतीक्षा करें।",
        "send_api_msg": "🤖 <b>@send इनवॉइस तैयार है</b>\n💵 राशि: <b>${total:.2f} USDT</b>\n\n1. नीचे बटन से भुगतान करें\n2. फिर <b>«भुगतान जांचें»</b> दबाएं।",
        "btn_open_send": "🤖 @send में भुगतान करें (${total:.2f})",
        "btn_chk_paid": "🔄 भुगतान जांचें",
        "inv_not_paid": "⏳ अभी भुगतान प्राप्त नहीं हुआ है। कृपया भुगतान पूरा करके पुनः प्रयास करें।",
        "inv_err": "❌ @send इनवॉइस बनाने में त्रुटि। कृपया क्रिप्टो एड्रेस चुनें।",
        "send_man_msg": "🤖 <b>@send से भुगतान</b>\nराशि: <b>${total:.2f}</b>\n👉 {manual}\n\nभुगतान के बाद चेक लिंक या विवरण यहाँ भेजें।",
        "crypto_msg": "💳 <b>क्रिप्टो एड्रेस पर भुगतान</b>\nराशि: <b>${total:.2f}</b>\n\n<code>{addr}</code>\n\nट्रांसफर के बाद TXID यहाँ भेजें।",
        "ord_sent": "⏳ <b>ऑर्डर #{oid} सत्यापन के लिए भेजा गया!</b>\nमात्रा: <b>{qty}</b> | राशि: <b>${total:.2f}</b>\nएडमिन की पुष्टि के बाद कोड यहीं आएंगे।",
        "dep_ask": "💳 <b>टॉप-अप</b>\nUSD में राशि दर्ज करें (जैसे <code>10</code>):",
        "err_amt": "❌ 0 से अधिक सही राशि दर्ज करें:",
        "dep_choose": "💵 राशि: <b>${amt:.2f}</b>\nभुगतान तरीका चुनें:",
        "dep_sent": "⏳ टॉप-अप #{did} (<b>${amt:.2f}</b>) सत्यापन के लिए भेजा गया।",
        "bal_info": "💰 <b>बैलेंस:</b> ${bal:.2f}\n🛍 <b>कुल खर्च:</b> ${spent:.2f}\n🎁 <b>रेफरल कमाई (1%):</b> ${ref:.2f}",
        "stat_info": "📊 <b>स्टेटस</b>\n🟢 बॉट: ऑनलाइन\n📦 स्टॉक: <b>{stock}</b>\n📈 बिक्री: <b>{sold}</b>",
        "sup_info": "💬 <b>सहायता:</b> {sup}\n🌐 टिकट पोर्टल: {site}",
        "ref_info": "👥 <b>रेफरल प्रोग्राम (1%)</b>\n🔗 https://t.me/{bot}?start={uid}\n👤 आमंत्रित: <b>{cnt}</b>\n💰 कमाई: <b>${ref:.2f}</b>",
        "top_title": "🏆 <b>आज के टॉप रेफरल</b>\n",
        "top_empty": "आज अभी तक कोई रेफरल नहीं है।",
        "lang_pick": "🌐 <b>भाषा चुनें / Select language / 选择语言:</b>",
        "lang_ok": "✅ भाषा हिन्दी में बदल दी गई!",
        "ord_ok_user": "✅ <b>ऑर्डर #{oid} स्वीकृत!</b>\n📦 {title}\n🔢 कोड: <b>{cnt}</b>\n🌐 पोर्टल पर एक्टिवेट करें: {site}\n\n",
        "in_file": "कोड नीचे फ़ाइल में हैं 👇",
        "ord_no_user": "❌ <b>ऑर्डर #{oid} अस्वीकृत किया गया।</b> सहायता: {sup}",
        "dep_ok_user": "✅ आपका बैलेंस <b>+${amt:.2f}</b> टॉप-अप हो गया (अनुरोध #{did})।",
        "dep_no_user": "❌ टॉप-अप #{did} अस्वीकृत किया गया।",
        "ref_bonus": "🎉 <b>रेफरल बोनस (1%)!</b>\nऑर्डर #{oid} से आपके बैलेंस में <b>+${bonus:.2f}</b> जोड़े गए!",
    },
    "en": {
        "rank_reg": "Regular",
        "main_menu": (
            "🔗 <b>Referral link:</b> https://t.me/{bot}?start={uid}\n"
            "🎁 Invite friends and earn <b>1%</b> on every confirmed order.\n"
            "────────────────────────\n"
            "🏆 <b>Rank:</b> {rank}\n"
            "🔸 <b>STARTER progress:</b> {bar} (${spent:.2f} / $5)\n\n"
            "🌐 Buy in USD via @send or crypto transfer."
        ),
        "btn_promo": "📱 GEMINI PRO XIAOMI 3 MONTHS",
        "btn_shop": "🔥 Shop 🔥",
        "btn_web": "🌐 Claim Portal",
        "btn_dep": "💳 Deposit",
        "btn_bal": "💰 Balance",
        "btn_stat": "📊 Status",
        "btn_sup": "💬 Support",
        "btn_ref": "👥 Referral (1%)",
        "btn_top": "🏆 Top Referrals Today",
        "btn_lang": "🌐 Language",
        "btn_back": "⬅️ Back",
        "btn_cancel": "⬅️ Cancel",
        "btn_home": "🏠 Main Menu",
        "shop_title": "🛍 <b>Select a product:</b>",
        "product": (
            "🎁 <b>{title}</b>\n\n"
            "🟡 CDK Upgrade Gemini Pro + 5TB 3 month (Full)\n"
            "✅ Min order: <b>{min_qty} pcs</b>\n\n"
            "🔹 <b>Price:</b> ${price:.2f} / 1 pc\n"
            "💵 <b>Min order:</b> {min_qty} pcs (${min_total:.2f})\n"
            "📦 <b>Stock:</b> {stock} | 📈 <b>Sold:</b> {sold}"
        ),
        "btn_buy": "💎 Buy ({min_qty}+ pcs — ${price:.2f})",
        "no_stock": "Not enough stock!",
        "ask_qty": "🛒 <b>{title}</b>\nPrice: <b>${price:.2f}</b> | Stock: <b>{stock}</b>\n\n✏️ Enter quantity (min <b>{min_qty}</b>):",
        "err_int": "❌ Enter a whole number ({min_qty}+):",
        "err_min": "❌ Minimum order is <b>{min_qty} pcs</b>:",
        "err_max": "❌ Only <b>{stock} pcs</b> in stock:",
        "ord_conf": "🧾 <b>Order Confirmation</b>\n📦 {title}\n🔢 Qty: <b>{qty}</b>\n💵 Total: <b>${total:.2f}</b>\n\nChoose payment method:",
        "btn_send": "🤖 @send (CryptoBot)",
        "btn_crypto": "💳 Crypto Address",
        "btn_pay_bal": "💰 Pay with Balance (${bal:.2f})",
        "expired": "Session expired, start again.",
        "low_bal": "Insufficient balance!",
        "bal_ok": "✅ <b>Order #{oid} created!</b>\n<b>${total:.2f}</b> deducted from balance. Wait for admin confirmation.",
        "send_api_msg": "🤖 <b>@send Invoice Ready</b>\n💵 Amount: <b>${total:.2f} USDT</b>\n\n1. Pay via button below\n2. Click <b>«Check Payment»</b>.",
        "btn_open_send": "🤖 Pay via @send (${total:.2f})",
        "btn_chk_paid": "🔄 Check Payment",
        "inv_not_paid": "⏳ Payment not received yet. Complete payment and click check again.",
        "inv_err": "❌ Failed to create @send invoice. Use Crypto Address.",
        "send_man_msg": "🤖 <b>Pay via @send</b>\nAmount: <b>${total:.2f}</b>\n👉 {manual}\n\nSend check link or payment details here.",
        "crypto_msg": "💳 <b>Transfer to Crypto Address</b>\nAmount: <b>${total:.2f}</b>\n\n<code>{addr}</code>\n\nSend TXID (transaction hash) here.",
        "ord_sent": "⏳ <b>Order #{oid} sent for review!</b>\nQty: <b>{qty}</b> | Total: <b>${total:.2f}</b>\nCodes will be sent here after admin approval.",
        "dep_ask": "💳 <b>Deposit Balance</b>\nEnter amount in USD (e.g. <code>10</code>):",
        "err_amt": "❌ Enter a valid amount > 0:",
        "dep_choose": "💵 Amount: <b>${amt:.2f}</b>\nChoose payment method:",
        "dep_sent": "⏳ Deposit #{did} (<b>${amt:.2f}</b>) sent to admin for review.",
        "bal_info": "💰 <b>Balance:</b> ${bal:.2f}\n🛍 <b>Spent:</b> ${spent:.2f}\n🎁 <b>Referral Earnings (1%):</b> ${ref:.2f}",
        "stat_info": "📊 <b>Status</b>\n🟢 Bot: Online\n📦 Stock: <b>{stock}</b>\n📈 Sold: <b>{sold}</b>",
        "sup_info": "💬 <b>Support:</b> {sup}\n🌐 Ticket Portal: {site}",
        "ref_info": "👥 <b>Referral Program (1%)</b>\n🔗 https://t.me/{bot}?start={uid}\n👤 Invited: <b>{cnt}</b>\n💰 Earned: <b>${ref:.2f}</b>",
        "top_title": "🏆 <b>Top Referrals Today</b>\n",
        "top_empty": "No referrals today yet.",
        "lang_pick": "🌐 <b>Select language / अपनी भाषा चुनें / 选择语言:</b>",
        "lang_ok": "✅ Language switched to English!",
        "ord_ok_user": "✅ <b>Order #{oid} approved!</b>\n📦 {title}\n🔢 Codes: <b>{cnt}</b>\n🌐 Activate on portal: {site}\n\n",
        "in_file": "Codes attached in the file below 👇",
        "ord_no_user": "❌ <b>Order #{oid} rejected.</b> Support: {sup}",
        "dep_ok_user": "✅ Balance topped up by <b>+${amt:.2f}</b> (request #{did}).",
        "dep_no_user": "❌ Deposit #{did} rejected.",
        "ref_bonus": "🎉 <b>Referral Bonus (1%)!</b>\nOrder #{oid} credited <b>+${bonus:.2f}</b> to your balance!",
    },
    "zh": {
        "rank_reg": "普通",
        "main_menu": (
            "🔗 <b>邀请链接:</b> https://t.me/{bot}?start={uid}\n"
            "🎁 邀请好友，每笔确认订单可获 <b>1%</b> 返利。\n"
            "────────────────────────\n"
            "🏆 <b>等级:</b> {rank}\n"
            "🔸 <b>STARTER 进度:</b> {bar} (${spent:.2f} / $5)\n\n"
            "🌐 通过 @send 或加密货币地址以 USD 购买。"
        ),
        "btn_promo": "📱 GEMINI PRO XIAOMI 3个月",
        "btn_shop": "🔥 商店 🔥",
        "btn_web": "🌐 订单门户",
        "btn_dep": "💳 充值",
        "btn_bal": "💰 余额",
        "btn_stat": "📊 状态",
        "btn_sup": "💬 客服",
        "btn_ref": "👥 推广返利 (1%)",
        "btn_top": "🏆 今日邀请榜",
        "btn_lang": "🌐 语言 / Language",
        "btn_back": "⬅️ 返回",
        "btn_cancel": "⬅️ 取消",
        "btn_home": "🏠 主菜单",
        "shop_title": "🛍 <b>请选择商品:</b>",
        "product": (
            "🎁 <b>{title}</b>\n\n"
            "🟡 CDK Upgrade Gemini Pro + 5TB 3 month (Full)\n"
            "✅ 起购: <b>{min_qty} 件</b>\n\n"
            "🔹 <b>单价:</b> ${price:.2f} / 件\n"
            "💵 <b>起购:</b> {min_qty} 件 (${min_total:.2f})\n"
            "📦 <b>库存:</b> {stock} | 📈 <b>已售:</b> {sold}"
        ),
        "btn_buy": "💎 购买 ({min_qty}件起 — ${price:.2f})",
        "no_stock": "库存不足！",
        "ask_qty": "🛒 <b>{title}</b>\n单价: <b>${price:.2f}</b> | 库存: <b>{stock}</b>\n\n✏️ 请输入数量 (最低 <b>{min_qty}</b>):",
        "err_int": "❌ 请输入整数 ({min_qty}+):",
        "err_min": "❌ 最低起购 <b>{min_qty} 件</b>:",
        "err_max": "❌ 库存仅剩 <b>{stock} 件</b>:",
        "ord_conf": "🧾 <b>确认订单</b>\n📦 {title}\n🔢 数量: <b>{qty}</b>\n💵 总计: <b>${total:.2f}</b>\n\n请选择支付方式:",
        "btn_send": "🤖 @send (CryptoBot)",
        "btn_crypto": "💳 加密货币地址",
        "btn_pay_bal": "💰 余额支付 (${bal:.2f})",
        "expired": "会话已过期，请重试。",
        "low_bal": "余额不足！",
        "bal_ok": "✅ <b>订单 #{oid} 已创建！</b>\n已扣余额 <b>${total:.2f}</b>，请等待管理员确认。",
        "send_api_msg": "🤖 <b>@send 账单已生成</b>\n💵 金额: <b>${total:.2f} USDT</b>\n\n1. 点击下方按钮支付\n2. 支付后点击 <b>«检查付款»</b>。",
        "btn_open_send": "🤖 打开 @send 支付 (${total:.2f})",
        "btn_chk_paid": "🔄 检查付款",
        "inv_not_paid": "⏳ 暂未检测到付款，请完成支付后再次点击检查。",
        "inv_err": "❌ 创建 @send 账单失败，请改用加密货币地址。",
        "send_man_msg": "🤖 <b>通过 @send 支付</b>\n金额: <b>${total:.2f}</b>\n👉 {manual}\n\n付款后请在此发送支票链接或备注。",
        "crypto_msg": "💳 <b>转账至加密货币地址</b>\n金额: <b>${total:.2f}</b>\n\n<code>{addr}</code>\n\n转账后请发送 TXID (交易哈希)。",
        "ord_sent": "⏳ <b>订单 #{oid} 已提交审核！</b>\n数量: <b>{qty}</b> | 金额: <b>${total:.2f}</b>\n管理员确认后卡密将自动发送至此。",
        "dep_ask": "💳 <b>余额充值</b>\n请输入 USD 金额 (例如 <code>10</code>):",
        "err_amt": "❌ 请输入大于 0 的数字:",
        "dep_choose": "💵 充值金额: <b>${amt:.2f}</b>\n请选择支付方式:",
        "dep_sent": "⏳ 充值申请 #{did} (<b>${amt:.2f}</b>) 已提交审核。",
        "bal_info": "💰 <b>余额:</b> ${bal:.2f}\n🛍 <b>累计消费:</b> ${spent:.2f}\n🎁 <b>推广返利 (1%):</b> ${ref:.2f}",
        "stat_info": "📊 <b>状态</b>\n🟢 机器人: 在线\n📦 库存: <b>{stock}</b>\n📈 已售: <b>{sold}</b>",
        "sup_info": "💬 <b>客服:</b> {sup}\n🌐 工单门户: {site}",
        "ref_info": "👥 <b>推广返利 (1%)</b>\n🔗 https://t.me/{bot}?start={uid}\n👤 已邀请: <b>{cnt}</b>\n💰 返利收益: <b>${ref:.2f}</b>",
        "top_title": "🏆 <b>今日邀请榜</b>\n",
        "top_empty": "今日暂无邀请。",
        "lang_pick": "🌐 <b>选择语言 / Select language / अपनी भाषा चुनें:</b>",
        "lang_ok": "✅ 语言已切换为中文！",
        "ord_ok_user": "✅ <b>订单 #{oid} 已确认！</b>\n📦 {title}\n🔢 卡密数量: <b>{cnt}</b>\n🌐 在门户激活: {site}\n\n",
        "in_file": "卡密在下方文件中 👇",
        "ord_no_user": "❌ <b>订单 #{oid} 已被拒绝。</b> 客服: {sup}",
        "dep_ok_user": "✅ 余额已充值 <b>+${amt:.2f}</b> (单号 #{did})。",
        "dep_no_user": "❌ 充值申请 #{did} 已被拒绝。",
        "ref_bonus": "🎉 <b>推广返利 (1%)！</b>\n订单 #{oid} 为您带来 <b>+${bonus:.2f}</b> 奖励！",
    },
}


def tr(lang: str, key: str, **kw) -> str:
    pack = TEXTS.get(lang, TEXTS[DEFAULT_LANG])
    s = pack.get(key, TEXTS[DEFAULT_LANG][key])
    return s.format(**kw) if kw else s


# ================= БАЗА ДАННЫХ (БОТ + САЙТ) =================
def init_db():
    with sqlite3.connect(DB_FILE) as conn:
        c = conn.cursor()
        c.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY, username TEXT, balance REAL DEFAULT 0,
                spent REAL DEFAULT 0, ref_earned REAL DEFAULT 0, referrer_id INTEGER,
                lang TEXT DEFAULT 'hi', created_at TEXT
            )
        """)
        ucols = {r[1] for r in c.execute("PRAGMA table_info(users)").fetchall()}
        if "ref_earned" not in ucols:
            c.execute("ALTER TABLE users ADD COLUMN ref_earned REAL DEFAULT 0")
        if "lang" not in ucols:
            c.execute("ALTER TABLE users ADD COLUMN lang TEXT DEFAULT 'hi'")

        c.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
        c.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, qty INTEGER,
                amount REAL, pay_method TEXT, payment_proof TEXT,
                status TEXT DEFAULT 'pending', created_at TEXT
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS deposits (
                id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, amount REAL,
                pay_method TEXT, payment_proof TEXT, status TEXT DEFAULT 'pending', created_at TEXT
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS issued_codes (
                id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT UNIQUE,
                order_id INTEGER, user_id INTEGER, claimed INTEGER DEFAULT 0, created_at TEXT
            )
        """)
        iccols = {r[1] for r in c.execute("PRAGMA table_info(issued_codes)").fetchall()}
        if "claimed" not in iccols:
            c.execute("ALTER TABLE issued_codes ADD COLUMN claimed INTEGER DEFAULT 0")

        c.execute("""
            CREATE TABLE IF NOT EXISTS order_tickets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                public_id TEXT UNIQUE,
                claim_token TEXT UNIQUE,
                contact TEXT,
                details TEXT,
                consent_at INTEGER,
                status TEXT DEFAULT 'in_progress',
                operator_note TEXT DEFAULT '',
                created_at INTEGER,
                updated_at INTEGER
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS support_tickets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                public_id TEXT UNIQUE,
                order_ref TEXT,
                contact TEXT,
                subject TEXT,
                status TEXT DEFAULT 'open',
                created_at INTEGER
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS support_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticket_id INTEGER,
                sender TEXT,
                body TEXT,
                created_at INTEGER
            )
        """)

        defaults = {
            "stock": str(DEFAULT_STOCK),
            "sold": str(DEFAULT_SOLD),
            "crypto_addr": DEFAULT_CRYPTO_ADDR,
            "send_token": DEFAULT_SEND_TOKEN,
            "send_manual": DEFAULT_SEND_MANUAL,
        }
        for k, v in defaults.items():
            c.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))
        conn.commit()


def db_get(key: str, default: str = "") -> str:
    with sqlite3.connect(DB_FILE) as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row[0] if row else default


def db_set(key: str, value: str):
    with sqlite3.connect(DB_FILE) as conn:
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, str(value)))
        conn.commit()


def db_get_int(key: str) -> int:
    try:
        return int(db_get(key, "0"))
    except ValueError:
        return 0


def db_upsert_user(user_id: int, username: str | None, ref_id: int | None = None):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with sqlite3.connect(DB_FILE) as conn:
        if not conn.execute("SELECT 1 FROM users WHERE user_id = ?", (user_id,)).fetchone():
            if ref_id == user_id or (
                ref_id is not None and not conn.execute("SELECT 1 FROM users WHERE user_id = ?", (ref_id,)).fetchone()
            ):
                ref_id = None
            conn.execute(
                "INSERT INTO users (user_id, username, referrer_id, lang, created_at) VALUES (?, ?, ?, ?, ?)",
                (user_id, username or "", ref_id, DEFAULT_LANG, now),
            )
        else:
            conn.execute("UPDATE users SET username = ? WHERE user_id = ?", (username or "", user_id))
        conn.commit()


def db_get_user(user_id: int) -> dict:
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
        if not row:
            db_upsert_user(user_id, "")
            row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
        d = dict(row)
        if d.get("lang") not in TEXTS:
            d["lang"] = DEFAULT_LANG
        return d


def db_lang(user_id: int) -> str:
    return db_get_user(user_id)["lang"]


def gen_codes(order_id: int, user_id: int, qty: int) -> list[str]:
    alphabet = string.ascii_letters + string.digits
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    codes = []
    with sqlite3.connect(DB_FILE) as conn:
        while len(codes) < qty:
            code = CODE_PREFIX + "".join(secrets.choice(alphabet) for _ in range(CODE_RANDOM_LEN))
            try:
                conn.execute(
                    "INSERT INTO issued_codes (code, order_id, user_id, claimed, created_at) VALUES (?, ?, ?, 0, ?)",
                    (code, order_id, user_id, now),
                )
                codes.append(code)
            except sqlite3.IntegrityError:
                continue
        conn.commit()
    with open(CODES_LOG_FILE, "a", encoding="utf-8") as f:
        for c in codes:
            f.write(f"{now} | заказ #{order_id} | user={user_id} | {c}\n")
    return codes


async def ping_admins(text: str):
    if not BOT_INSTANCE:
        return
    for aid in ADMIN_IDS:
        try:
            await BOT_INSTANCE.send_message(aid, text, disable_web_page_preview=True)
        except Exception as e:
            logging.error(f"Notify admin error: {e}")


# ================= CRYPTOBOT (@send) API =================
async def send_create_invoice(amount: float, description: str) -> tuple[int, str] | None:
    token = db_get("send_token").strip()
    if not token:
        return None
    headers = {"Crypto-Pay-API-Token": token}
    payload = {"asset": "USDT", "amount": f"{amount:.2f}", "description": description}
    try:
        async with ClientSession() as session:
            async with session.post(f"{CRYPTO_PAY_API}/createInvoice", headers=headers, json=payload, timeout=15) as r:
                data = await r.json()
                if data.get("ok"):
                    res = data["result"]
                    return int(res["invoice_id"]), res.get("bot_invoice_url") or res.get("pay_url")
    except Exception as e:
        logging.error(f"CryptoPay createInvoice error: {e}")
    return None


async def send_check_invoice(invoice_id: int) -> str:
    token = db_get("send_token").strip()
    if not token:
        return "error"
    headers = {"Crypto-Pay-API-Token": token}
    try:
        async with ClientSession() as session:
            async with session.get(
                f"{CRYPTO_PAY_API}/getInvoices", headers=headers, params={"invoice_ids": str(invoice_id)}, timeout=15
            ) as r:
                data = await r.json()
                if data.get("ok") and data["result"].get("items"):
                    return data["result"]["items"][0].get("status", "active")
    except Exception as e:
        logging.error(f"CryptoPay getInvoices error: {e}")
    return "error"


# ================= FSM СОСТОЯНИЯ БОТА =================
class OrderState(StatesGroup):
    qty = State()
    proof = State()
    send_wait = State()


class DepositState(StatesGroup):
    amount = State()
    proof = State()
    send_wait = State()


class AdminState(StatesGroup):
    stock = State()
    crypto_addr = State()
    send_token = State()
    send_manual = State()


# ================= ГЛАВНОЕ МЕНЮ ПОЛЬЗОВАТЕЛЯ =================
def main_text(uid: int, bot_user: str) -> str:
    u = db_get_user(uid)
    lang = u["lang"]
    spent = u["spent"]
    rank = "STARTER" if spent >= 5 else tr(lang, "rank_reg")
    p = int(min(spent / 5.0, 1.0) * 10)
    return tr(lang, "main_menu", bot=bot_user, uid=uid, rank=rank, bar="▓" * p + "░" * (10 - p), spent=spent)


def main_kb(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=tr(lang, "btn_promo"), callback_data="product")],
        [InlineKeyboardButton(text=tr(lang, "btn_shop"), callback_data="shop"), InlineKeyboardButton(text=tr(lang, "btn_web"), url=SITE_URL)],
        [InlineKeyboardButton(text=tr(lang, "btn_dep"), callback_data="deposit"), InlineKeyboardButton(text=tr(lang, "btn_bal"), callback_data="balance")],
        [InlineKeyboardButton(text=tr(lang, "btn_stat"), callback_data="status"), InlineKeyboardButton(text=tr(lang, "btn_sup"), callback_data="support")],
        [InlineKeyboardButton(text=tr(lang, "btn_ref"), callback_data="referral"), InlineKeyboardButton(text=tr(lang, "btn_top"), callback_data="top_ref")],
        [InlineKeyboardButton(text=tr(lang, "btn_lang"), callback_data="lang")],
    ])


# ================= ОБРАБОТЧИКИ ПОЛЬЗОВАТЕЛЕЙ БОТА =================
@router.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject, state: FSMContext, bot: Bot):
    await state.clear()
    ref_id = int(command.args) if command.args and command.args.isdigit() else None
    db_upsert_user(message.from_user.id, message.from_user.username, ref_id)
    lang = db_lang(message.from_user.id)
    me = await bot.get_me()
    await message.answer(main_text(message.from_user.id, me.username), reply_markup=main_kb(lang), disable_web_page_preview=True)


@router.callback_query(F.data == "main_menu")
async def cb_home(cb: CallbackQuery, state: FSMContext, bot: Bot):
    await state.clear()
    lang = db_lang(cb.from_user.id)
    me = await bot.get_me()
    await cb.message.edit_text(main_text(cb.from_user.id, me.username), reply_markup=main_kb(lang), disable_web_page_preview=True)
    await cb.answer()


@router.callback_query(F.data == "shop")
async def cb_shop(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    lang = db_lang(cb.from_user.id)
    stock = db_get_int("stock")
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"🎁 {ITEM_TITLE} --- Stock: {stock}", callback_data="product")],
        [InlineKeyboardButton(text=tr(lang, "btn_back"), callback_data="main_menu")],
    ])
    await cb.message.edit_text(tr(lang, "shop_title"), reply_markup=kb)
    await cb.answer()


@router.callback_query(F.data == "product")
async def cb_product(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    lang = db_lang(cb.from_user.id)
    txt = tr(
        lang, "product", title=ITEM_TITLE, min_qty=MIN_QTY, price=ITEM_PRICE,
        min_total=MIN_QTY * ITEM_PRICE, stock=db_get_int("stock"), sold=db_get_int("sold"),
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=tr(lang, "btn_buy", min_qty=MIN_QTY, price=ITEM_PRICE), callback_data="buy_start")],
        [InlineKeyboardButton(text=tr(lang, "btn_back"), callback_data="shop")],
    ])
    await cb.message.edit_text(txt, reply_markup=kb)
    await cb.answer()


@router.callback_query(F.data == "buy_start")
async def cb_buy_start(cb: CallbackQuery, state: FSMContext):
    lang = db_lang(cb.from_user.id)
    stock = db_get_int("stock")
    if stock < MIN_QTY:
        await cb.answer(tr(lang, "no_stock"), show_alert=True)
        return
    await state.set_state(OrderState.qty)
    await cb.message.edit_text(
        tr(lang, "ask_qty", title=ITEM_TITLE, price=ITEM_PRICE, stock=stock, min_qty=MIN_QTY),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=tr(lang, "btn_cancel"), callback_data="product")]]),
    )
    await cb.answer()


@router.message(OrderState.qty)
async def msg_order_qty(message: Message, state: FSMContext):
    lang = db_lang(message.from_user.id)
    raw = (message.text or "").strip()
    if not raw.isdigit():
        await message.answer(tr(lang, "err_int", min_qty=MIN_QTY))
        return
    qty, stock = int(raw), db_get_int("stock")
    if qty < MIN_QTY:
        await message.answer(tr(lang, "err_min", min_qty=MIN_QTY))
        return
    if qty > stock:
        await message.answer(tr(lang, "err_max", stock=stock))
        return

    total = round(qty * ITEM_PRICE, 2)
    u = db_get_user(message.from_user.id)
    await state.update_data(qty=qty, total=total)

    btns = [
        [InlineKeyboardButton(text=tr(lang, "btn_send"), callback_data="opay:send")],
        [InlineKeyboardButton(text=tr(lang, "btn_crypto"), callback_data="opay:crypto")],
    ]
    if u["balance"] >= total:
        btns.append([InlineKeyboardButton(text=tr(lang, "btn_pay_bal", bal=u["balance"]), callback_data="opay:balance")])
    btns.append([InlineKeyboardButton(text=tr(lang, "btn_cancel"), callback_data="product")])
    await message.answer(tr(lang, "ord_conf", title=ITEM_TITLE, qty=qty, total=total), reply_markup=InlineKeyboardMarkup(inline_keyboard=btns))


@router.callback_query(F.data.startswith("opay:"))
async def cb_order_pay(cb: CallbackQuery, state: FSMContext, bot: Bot):
    lang = db_lang(cb.from_user.id)
    method = cb.data.split(":")[1]
    data = await state.get_data()
    qty, total = data.get("qty"), data.get("total")
    if not qty or not total:
        await cb.answer(tr(lang, "expired"), show_alert=True)
        return

    if method == "balance":
        u = db_get_user(cb.from_user.id)
        if u["balance"] < total:
            await cb.answer(tr(lang, "low_bal"), show_alert=True)
            return
        with sqlite3.connect(DB_FILE) as conn:
            conn.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (total, cb.from_user.id))
            oid = conn.execute(
                "INSERT INTO orders (user_id, qty, amount, pay_method, payment_proof, status, created_at) VALUES (?, ?, ?, 'balance', 'Paid from balance', 'pending', ?)",
                (cb.from_user.id, qty, total, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
            ).lastrowid
            conn.commit()
        await state.clear()
        await notify_admins_order(bot, oid, cb.from_user, qty, total, "balance", "Списано с баланса")
        await cb.message.edit_text(
            tr(lang, "bal_ok", oid=oid, total=total),
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=tr(lang, "btn_home"), callback_data="main_menu")]]),
        )
        await cb.answer()
        return

    if method == "send" and db_get("send_token").strip():
        inv = await send_create_invoice(total, f"Order {qty}x {ITEM_TITLE}")
        if not inv:
            await cb.answer(tr(lang, "inv_err"), show_alert=True)
            return
        inv_id, inv_url = inv
        await state.update_data(inv_id=inv_id, pay_method="send")
        await state.set_state(OrderState.send_wait)
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=tr(lang, "btn_open_send", total=total), url=inv_url)],
            [InlineKeyboardButton(text=tr(lang, "btn_chk_paid"), callback_data="chk_ord_send")],
            [InlineKeyboardButton(text=tr(lang, "btn_cancel"), callback_data="product")],
        ])
        await cb.message.edit_text(tr(lang, "send_api_msg", total=total), reply_markup=kb)
        await cb.answer()
        return

    await state.update_data(pay_method=method)
    await state.set_state(OrderState.proof)
    txt = tr(lang, "send_man_msg", total=total, manual=html.escape(db_get("send_manual"))) if method == "send" else tr(lang, "crypto_msg", total=total, addr=html.escape(db_get("crypto_addr")))
    await cb.message.edit_text(
        txt,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=tr(lang, "btn_cancel"), callback_data="product")]]),
        disable_web_page_preview=True,
    )
    await cb.answer()


@router.callback_query(F.data == "chk_ord_send", OrderState.send_wait)
async def cb_chk_ord_send(cb: CallbackQuery, state: FSMContext, bot: Bot):
    lang = db_lang(cb.from_user.id)
    data = await state.get_data()
    inv_id, qty, total = data.get("inv_id"), data.get("qty"), data.get("total")
    if not inv_id:
        await cb.answer(tr(lang, "expired"), show_alert=True)
        return
    if await send_check_invoice(inv_id) != "paid":
        await cb.answer(tr(lang, "inv_not_paid"), show_alert=True)
        return
    proof = f"@send Invoice #{inv_id} [PAID]"
    with sqlite3.connect(DB_FILE) as conn:
        oid = conn.execute(
            "INSERT INTO orders (user_id, qty, amount, pay_method, payment_proof, status, created_at) VALUES (?, ?, ?, 'send', ?, 'pending', ?)",
            (cb.from_user.id, qty, total, proof, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        ).lastrowid
        conn.commit()
    await state.clear()
    await notify_admins_order(bot, oid, cb.from_user, qty, total, "send", proof)
    await cb.message.edit_text(
        tr(lang, "ord_sent", oid=oid, qty=qty, total=total),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=tr(lang, "btn_home"), callback_data="main_menu")]]),
    )
    await cb.answer()


@router.message(OrderState.proof)
async def msg_order_proof(message: Message, state: FSMContext, bot: Bot):
    lang = db_lang(message.from_user.id)
    data = await state.get_data()
    qty, total, method = data["qty"], data["total"], data["pay_method"]
    proof = (message.text or message.caption or "-").strip()
    with sqlite3.connect(DB_FILE) as conn:
        oid = conn.execute(
            "INSERT INTO orders (user_id, qty, amount, pay_method, payment_proof, status, created_at) VALUES (?, ?, ?, ?, ?, 'pending', ?)",
            (message.from_user.id, qty, total, method, proof, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        ).lastrowid
        conn.commit()
    await state.clear()
    await notify_admins_order(bot, oid, message.from_user, qty, total, method, proof)
    await message.answer(
        tr(lang, "ord_sent", oid=oid, qty=qty, total=total),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=tr(lang, "btn_home"), callback_data="main_menu")]]),
    )


async def notify_admins_order(bot: Bot, oid: int, user, qty: int, total: float, method: str, proof: str):
    uname = f"@{user.username}" if user.username else "нет username"
    txt = (
        f"🔔 <b>НОВЫЙ ЗАКАЗ В БОТЕ #{oid}</b>\n\n"
        f"👤 Покупатель: {html.escape(uname)} (ID: <code>{user.id}</code>)\n"
        f"🔢 Кол-во: <b>{qty} шт.</b> | 💵 <b>${total:.2f}</b>\n"
        f"💳 Способ: <b>{html.escape(METHOD_RU.get(method, method))}</b>\n"
        f"📝 Подтверждение: <code>{html.escape(proof)}</code>"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Подтвердить и выдать коды", callback_data=f"a_ok_o:{oid}")],
        [InlineKeyboardButton(text="❌ Отклонить заказ", callback_data=f"a_no_o:{oid}")],
    ])
    for aid in ADMIN_IDS:
        try:
            await bot.send_message(aid, txt, reply_markup=kb)
        except Exception as e:
            logging.error(f"Admin notify error: {e}")


# ---------- ПОПОЛНЕНИЕ ----------
@router.callback_query(F.data == "deposit")
async def cb_deposit(cb: CallbackQuery, state: FSMContext):
    lang = db_lang(cb.from_user.id)
    await state.set_state(DepositState.amount)
    await cb.message.edit_text(
        tr(lang, "dep_ask"),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=tr(lang, "btn_back"), callback_data="main_menu")]]),
    )
    await cb.answer()


@router.message(DepositState.amount)
async def msg_dep_amt(message: Message, state: FSMContext):
    lang = db_lang(message.from_user.id)
    try:
        amt = round(float((message.text or "").replace(",", ".").strip()), 2)
        if amt <= 0:
            raise ValueError
    except ValueError:
        await message.answer(tr(lang, "err_amt"))
        return
    await state.update_data(amt=amt)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=tr(lang, "btn_send"), callback_data="dpay:send")],
        [InlineKeyboardButton(text=tr(lang, "btn_crypto"), callback_data="dpay:crypto")],
        [InlineKeyboardButton(text=tr(lang, "btn_cancel"), callback_data="main_menu")],
    ])
    await message.answer(tr(lang, "dep_choose", amt=amt), reply_markup=kb)


@router.callback_query(F.data.startswith("dpay:"))
async def cb_dep_pay(cb: CallbackQuery, state: FSMContext):
    lang = db_lang(cb.from_user.id)
    method = cb.data.split(":")[1]
    amt = (await state.get_data()).get("amt")
    if not amt:
        await cb.answer(tr(lang, "expired"), show_alert=True)
        return
    if method == "send" and db_get("send_token").strip():
        inv = await send_create_invoice(amt, f"Deposit ${amt:.2f} (ID {cb.from_user.id})")
        if not inv:
            await cb.answer(tr(lang, "inv_err"), show_alert=True)
            return
        inv_id, inv_url = inv
        await state.update_data(inv_id=inv_id, pay_method="send")
        await state.set_state(DepositState.send_wait)
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=tr(lang, "btn_open_send", total=amt), url=inv_url)],
            [InlineKeyboardButton(text=tr(lang, "btn_chk_paid"), callback_data="chk_dep_send")],
            [InlineKeyboardButton(text=tr(lang, "btn_cancel"), callback_data="main_menu")],
        ])
        await cb.message.edit_text(tr(lang, "send_api_msg", total=amt), reply_markup=kb)
        await cb.answer()
        return

    await state.update_data(pay_method=method)
    await state.set_state(DepositState.proof)
    txt = tr(lang, "send_man_msg", total=amt, manual=html.escape(db_get("send_manual"))) if method == "send" else tr(lang, "crypto_msg", total=amt, addr=html.escape(db_get("crypto_addr")))
    await cb.message.edit_text(
        txt,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=tr(lang, "btn_cancel"), callback_data="main_menu")]]),
        disable_web_page_preview=True,
    )
    await cb.answer()


@router.callback_query(F.data == "chk_dep_send", DepositState.send_wait)
async def cb_chk_dep_send(cb: CallbackQuery, state: FSMContext, bot: Bot):
    lang = db_lang(cb.from_user.id)
    data = await state.get_data()
    inv_id, amt = data.get("inv_id"), data.get("amt")
    if not inv_id:
        await cb.answer(tr(lang, "expired"), show_alert=True)
        return
    if await send_check_invoice(inv_id) != "paid":
        await cb.answer(tr(lang, "inv_not_paid"), show_alert=True)
        return
    proof = f"@send Invoice #{inv_id} [PAID]"
    with sqlite3.connect(DB_FILE) as conn:
        did = conn.execute(
            "INSERT INTO deposits (user_id, amount, pay_method, payment_proof, status, created_at) VALUES (?, ?, 'send', ?, 'pending', ?)",
            (cb.from_user.id, amt, proof, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        ).lastrowid
        conn.commit()
    await state.clear()
    await notify_admins_dep(bot, did, cb.from_user, amt, "send", proof)
    await cb.message.edit_text(
        tr(lang, "dep_sent", did=did, amt=amt),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=tr(lang, "btn_home"), callback_data="main_menu")]]),
    )
    await cb.answer()


@router.message(DepositState.proof)
async def msg_dep_proof(message: Message, state: FSMContext, bot: Bot):
    lang = db_lang(message.from_user.id)
    data = await state.get_data()
    amt, method = data["amt"], data["pay_method"]
    proof = (message.text or message.caption or "-").strip()
    with sqlite3.connect(DB_FILE) as conn:
        did = conn.execute(
            "INSERT INTO deposits (user_id, amount, pay_method, payment_proof, status, created_at) VALUES (?, ?, ?, ?, 'pending', ?)",
            (message.from_user.id, amt, method, proof, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        ).lastrowid
        conn.commit()
    await state.clear()
    await notify_admins_dep(bot, did, message.from_user, amt, method, proof)
    await message.answer(
        tr(lang, "dep_sent", did=did, amt=amt),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=tr(lang, "btn_home"), callback_data="main_menu")]]),
    )


async def notify_admins_dep(bot: Bot, did: int, user, amt: float, method: str, proof: str):
    uname = f"@{user.username}" if user.username else "нет username"
    txt = f"💰 <b>ПОПОЛНЕНИЕ #{did}</b>\n\n👤 {html.escape(uname)} (ID: <code>{user.id}</code>)\n💵 <b>${amt:.2f}</b> | {html.escape(METHOD_RU.get(method, method))}\n📝 <code>{html.escape(proof)}</code>"
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Зачислить", callback_data=f"a_ok_d:{did}"),
        InlineKeyboardButton(text="❌ Отклонить", callback_data=f"a_no_d:{did}"),
    ]])
    for aid in ADMIN_IDS:
        try:
            await bot.send_message(aid, txt, reply_markup=kb)
        except Exception:
            pass


# ---------- ПРОЧИЕ РАЗДЕЛЫ БОТА ----------
@router.callback_query(F.data == "balance")
async def cb_balance(cb: CallbackQuery):
    u = db_get_user(cb.from_user.id)
    lang = u["lang"]
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=tr(lang, "btn_dep"), callback_data="deposit")],
        [InlineKeyboardButton(text=tr(lang, "btn_back"), callback_data="main_menu")],
    ])
    await cb.message.edit_text(tr(lang, "bal_info", bal=u["balance"], spent=u["spent"], ref=u["ref_earned"]), reply_markup=kb)
    await cb.answer()


@router.callback_query(F.data == "status")
async def cb_status(cb: CallbackQuery):
    lang = db_lang(cb.from_user.id)
    await cb.message.edit_text(
        tr(lang, "stat_info", stock=db_get_int("stock"), sold=db_get_int("sold")),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=tr(lang, "btn_back"), callback_data="main_menu")]]),
    )
    await cb.answer()


@router.callback_query(F.data == "support")
async def cb_support(cb: CallbackQuery):
    lang = db_lang(cb.from_user.id)
    await cb.message.edit_text(
        tr(lang, "sup_info", sup=SUPPORT_CONTACT, site=SITE_URL),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=tr(lang, "btn_back"), callback_data="main_menu")]]),
        disable_web_page_preview=True,
    )
    await cb.answer()


@router.callback_query(F.data == "referral")
async def cb_referral(cb: CallbackQuery, bot: Bot):
    u = db_get_user(cb.from_user.id)
    lang = u["lang"]
    me = await bot.get_me()
    with sqlite3.connect(DB_FILE) as conn:
        cnt = conn.execute("SELECT COUNT(*) FROM users WHERE referrer_id = ?", (cb.from_user.id,)).fetchone()[0]
    await cb.message.edit_text(
        tr(lang, "ref_info", bot=me.username, uid=cb.from_user.id, cnt=cnt, ref=u["ref_earned"]),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=tr(lang, "btn_back"), callback_data="main_menu")]]),
        disable_web_page_preview=True,
    )
    await cb.answer()


@router.callback_query(F.data == "top_ref")
async def cb_top_ref(cb: CallbackQuery):
    lang = db_lang(cb.from_user.id)
    today = datetime.now().strftime("%Y-%m-%d") + "%"
    with sqlite3.connect(DB_FILE) as conn:
        rows = conn.execute(
            "SELECT referrer_id, COUNT(*) c FROM users WHERE referrer_id IS NOT NULL AND created_at LIKE ? GROUP BY referrer_id ORDER BY c DESC LIMIT 10",
            (today,),
        ).fetchall()
    lines = [tr(lang, "top_title")] + ([f"{i}. ID <code>{r[0]}</code> — <b>{r[1]}</b>" for i, r in enumerate(rows, 1)] or [tr(lang, "top_empty")])
    await cb.message.edit_text(
        "\n".join(lines),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=tr(lang, "btn_back"), callback_data="main_menu")]]),
    )
    await cb.answer()


@router.callback_query(F.data == "lang")
async def cb_lang(cb: CallbackQuery):
    lang = db_lang(cb.from_user.id)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🇮🇳 हिन्दी (Hindi)", callback_data="slang:hi")],
        [InlineKeyboardButton(text="🇨🇳 中文 (Chinese)", callback_data="slang:zh")],
        [InlineKeyboardButton(text="🇬🇧 English", callback_data="slang:en")],
        [InlineKeyboardButton(text=tr(lang, "btn_back"), callback_data="main_menu")],
    ])
    await cb.message.edit_text(tr(lang, "lang_pick"), reply_markup=kb)
    await cb.answer()


@router.callback_query(F.data.startswith("slang:"))
async def cb_set_lang(cb: CallbackQuery, bot: Bot):
    nl = cb.data.split(":")[1]
    if nl not in TEXTS:
        nl = DEFAULT_LANG
    with sqlite3.connect(DB_FILE) as conn:
        conn.execute("UPDATE users SET lang = ? WHERE user_id = ?", (nl, cb.from_user.id))
        conn.commit()
    me = await bot.get_me()
    await cb.message.edit_text(main_text(cb.from_user.id, me.username), reply_markup=main_kb(nl), disable_web_page_preview=True)
    await cb.answer(tr(nl, "lang_ok"))


# ================= АДМИН-ПАНЕЛЬ В TELEGRAM (ID: 8273629569, НА РУССКОМ) =================
def is_admin(uid: int) -> bool:
    return uid in ADMIN_IDS


def admin_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏳ Ожидающие заказы (бот)", callback_data="a_pend")],
        [InlineKeyboardButton(text="🌐 Веб-админка заказов/тикетов", url=f"{SITE_URL}/admin")],
        [InlineKeyboardButton(text="📦 Сток", callback_data="a_stock"), InlineKeyboardButton(text="📊 Статистика", callback_data="a_stats")],
        [InlineKeyboardButton(text="💳 Крипто-адреса", callback_data="a_crypto"), InlineKeyboardButton(text="🤖 @send", callback_data="a_send")],
        [InlineKeyboardButton(text="📄 Выгрузить все коды (.txt)", callback_data="a_exp")],
    ])


def send_settings_view() -> tuple[str, InlineKeyboardMarkup]:
    token = db_get("send_token").strip()
    manual = html.escape(db_get("send_manual"))
    mode = f"🟢 Crypto Pay API (<code>{html.escape(token[:10])}...</code>)" if token else "🟡 Ручной перевод"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔑 Указать Crypto Pay API Token", callback_data="a_send_tok")],
        [InlineKeyboardButton(text="🗑 Сбросить токен (ручной режим)", callback_data="a_send_clr")],
        [InlineKeyboardButton(text="📝 Текст для ручного перевода", callback_data="a_send_man")],
        [InlineKeyboardButton(text="⬅️ В админку", callback_data="a_menu")],
    ])
    return f"🤖 <b>Настройки @send</b>\n\nРежим: {mode}\nРучной текст: <code>{manual}</code>", kb


@router.message(Command("admin"))
async def cmd_admin(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    await state.clear()
    await message.answer(f"🛠 <b>Админ-панель</b>\n🌐 Сайт: {SITE_URL}", reply_markup=admin_kb(), disable_web_page_preview=True)


@router.callback_query(F.data == "a_menu")
async def cb_a_menu(cb: CallbackQuery, state: FSMContext):
    if not is_admin(cb.from_user.id):
        return
    await state.clear()
    await cb.message.edit_text(f"🛠 <b>Админ-панель</b>\n🌐 Сайт: {SITE_URL}", reply_markup=admin_kb(), disable_web_page_preview=True)
    await cb.answer()


@router.callback_query(F.data == "a_crypto")
async def cb_a_crypto(cb: CallbackQuery, state: FSMContext):
    if not is_admin(cb.from_user.id):
        return
    await state.set_state(AdminState.crypto_addr)
    await cb.message.edit_text(
        f"💳 <b>Текущие адреса:</b>\n\n<code>{html.escape(db_get('crypto_addr'))}</code>\n\nОтправьте новые адреса одним сообщением:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="a_menu")]]),
    )
    await cb.answer()


@router.message(AdminState.crypto_addr)
async def msg_a_crypto(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    val = (message.text or "").strip()
    if val:
        db_set("crypto_addr", val)
    await state.clear()
    await message.answer(f"✅ <b>Адреса обновлены!</b>\n\n<code>{html.escape(val)}</code>", reply_markup=admin_kb())


@router.callback_query(F.data == "a_send")
async def cb_a_send(cb: CallbackQuery, state: FSMContext):
    if not is_admin(cb.from_user.id):
        return
    await state.clear()
    txt, kb = send_settings_view()
    await cb.message.edit_text(txt, reply_markup=kb, disable_web_page_preview=True)
    await cb.answer()


@router.callback_query(F.data == "a_send_tok")
async def cb_a_send_tok(cb: CallbackQuery, state: FSMContext):
    if not is_admin(cb.from_user.id):
        return
    await state.set_state(AdminState.send_token)
    await cb.message.edit_text(
        "🔑 Отправьте Crypto Pay API Token из @send:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="a_send")]]),
    )
    await cb.answer()


@router.message(AdminState.send_token)
async def msg_a_send_tok(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    db_set("send_token", (message.text or "").strip())
    await state.clear()
    await message.answer("✅ <b>Токен @send сохранён!</b>", reply_markup=admin_kb())


@router.callback_query(F.data == "a_send_clr")
async def cb_a_send_clr(cb: CallbackQuery, state: FSMContext):
    if not is_admin(cb.from_user.id):
        return
    await state.clear()
    db_set("send_token", "")
    txt, kb = send_settings_view()
    await cb.message.edit_text(txt, reply_markup=kb, disable_web_page_preview=True)
    await cb.answer("Токен сброшен, включён ручной режим.", show_alert=True)


@router.callback_query(F.data == "a_send_man")
async def cb_a_send_man(cb: CallbackQuery, state: FSMContext):
    if not is_admin(cb.from_user.id):
        return
    await state.set_state(AdminState.send_manual)
    await cb.message.edit_text(
        "📝 Отправьте реквизиты для ручного перевода @send:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="a_send")]]),
    )
    await cb.answer()


@router.message(AdminState.send_manual)
async def msg_a_send_man(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    db_set("send_manual", (message.text or "").strip())
    await state.clear()
    await message.answer("✅ <b>Реквизиты обновлены!</b>", reply_markup=admin_kb())


@router.callback_query(F.data == "a_pend")
async def cb_a_pend(cb: CallbackQuery):
    if not is_admin(cb.from_user.id):
        return
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        orders = conn.execute("SELECT * FROM orders WHERE status = 'pending' ORDER BY id DESC LIMIT 10").fetchall()
    if not orders:
        await cb.message.edit_text(
            "✅ Нет ожидающих заказов.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ В админку", callback_data="a_menu")]]),
        )
        await cb.answer()
        return
    lines, btns = ["⏳ <b>Ожидающие заказы:</b>\n"], []
    for o in orders:
        lines.append(f"• <b>#{o['id']}</b> | <code>{o['user_id']}</code> | {o['qty']} шт. (${o['amount']:.2f}) | <code>{html.escape(o['payment_proof'])}</code>")
        btns.append([
            InlineKeyboardButton(text=f"✅ Выдать #{o['id']}", callback_data=f"a_ok_o:{o['id']}"),
            InlineKeyboardButton(text=f"❌ Отклонить #{o['id']}", callback_data=f"a_no_o:{o['id']}"),
        ])
    btns.append([InlineKeyboardButton(text="⬅️ В админку", callback_data="a_menu")])
    await cb.message.edit_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=btns))
    await cb.answer()


@router.callback_query(F.data.startswith("a_ok_o:"))
async def cb_a_ok_ord(cb: CallbackQuery, bot: Bot):
    if not is_admin(cb.from_user.id):
        return
    oid = int(cb.data.split(":")[1])
    ref_id, ref_bonus = None, 0.0
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        o = conn.execute("SELECT * FROM orders WHERE id = ?", (oid,)).fetchone()
        if not o or o["status"] != "pending":
            await cb.answer("Уже обработано!", show_alert=True)
            return
        conn.execute("UPDATE orders SET status = 'approved' WHERE id = ?", (oid,))
        conn.execute("UPDATE users SET spent = spent + ? WHERE user_id = ?", (o["amount"], o["user_id"]))
        buyer = conn.execute("SELECT referrer_id FROM users WHERE user_id = ?", (o["user_id"],)).fetchone()
        if buyer and buyer["referrer_id"]:
            ref_id = buyer["referrer_id"]
            ref_bonus = round(o["amount"] * REFERRAL_PERCENT, 4)
            if ref_bonus > 0:
                conn.execute("UPDATE users SET balance = balance + ?, ref_earned = ref_earned + ? WHERE user_id = ?", (ref_bonus, ref_bonus, ref_id))
        conn.commit()

    db_set("stock", str(max(0, db_get_int("stock") - o["qty"])))
    db_set("sold", str(db_get_int("sold") + o["qty"]))
    codes = gen_codes(oid, o["user_id"], o["qty"])
    ctext = "\n".join(codes)

    bl = db_lang(o["user_id"])
    try:
        hdr = tr(bl, "ord_ok_user", oid=oid, title=ITEM_TITLE, cnt=len(codes), site=SITE_URL)
        await bot.send_message(o["user_id"], f"{hdr}<pre>{ctext}</pre>" if len(codes) <= 80 else f"{hdr}{tr(bl, 'in_file')}", disable_web_page_preview=True)
        await bot.send_document(o["user_id"], BufferedInputFile(ctext.encode(), filename=f"codes_order_{oid}.txt"), caption=f"📄 Order #{oid}")
    except Exception as e:
        logging.error(f"Send codes error: {e}")

    if ref_id and ref_bonus > 0:
        try:
            await bot.send_message(ref_id, tr(db_lang(ref_id), "ref_bonus", oid=oid, bonus=ref_bonus))
        except Exception:
            pass

    extra = f"\n🎁 1% реф. бонус <code>{ref_id}</code>: <b>${ref_bonus:.2f}</b>" if ref_id and ref_bonus > 0 else ""
    await cb.message.edit_text(f"✅ <b>Заказ #{oid} одобрен!</b>\nВыдано <b>{len(codes)} кодов</b> юзеру <code>{o['user_id']}</code>.{extra}")
    await cb.answer("Коды выданы!")


@router.callback_query(F.data.startswith("a_no_o:"))
async def cb_a_no_ord(cb: CallbackQuery, bot: Bot):
    if not is_admin(cb.from_user.id):
        return
    oid = int(cb.data.split(":")[1])
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        o = conn.execute("SELECT * FROM orders WHERE id = ?", (oid,)).fetchone()
        if not o or o["status"] != "pending":
            await cb.answer("Уже обработано!", show_alert=True)
            return
        conn.execute("UPDATE orders SET status = 'rejected' WHERE id = ?", (oid,))
        if o["pay_method"] == "balance":
            conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (o["amount"], o["user_id"]))
        conn.commit()
    try:
        await bot.send_message(o["user_id"], tr(db_lang(o["user_id"]), "ord_no_user", oid=oid, sup=SUPPORT_CONTACT))
    except Exception:
        pass
    await cb.message.edit_text(f"❌ Заказ #{oid} отклонён.")
    await cb.answer()


@router.callback_query(F.data.startswith("a_ok_d:"))
async def cb_a_ok_dep(cb: CallbackQuery, bot: Bot):
    if not is_admin(cb.from_user.id):
        return
    did = int(cb.data.split(":")[1])
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        d = conn.execute("SELECT * FROM deposits WHERE id = ?", (did,)).fetchone()
        if not d or d["status"] != "pending":
            await cb.answer("Уже обработано!", show_alert=True)
            return
        conn.execute("UPDATE deposits SET status = 'approved' WHERE id = ?", (did,))
        conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (d["amount"], d["user_id"]))
        conn.commit()
    try:
        await bot.send_message(d["user_id"], tr(db_lang(d["user_id"]), "dep_ok_user", amt=d["amount"], did=did))
    except Exception:
        pass
    await cb.message.edit_text(f"✅ Пополнение #{did} (${d['amount']:.2f}) зачислено.")
    await cb.answer()


@router.callback_query(F.data.startswith("a_no_d:"))
async def cb_a_no_dep(cb: CallbackQuery, bot: Bot):
    if not is_admin(cb.from_user.id):
        return
    did = int(cb.data.split(":")[1])
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        d = conn.execute("SELECT * FROM deposits WHERE id = ?", (did,)).fetchone()
        if not d or d["status"] != "pending":
            await cb.answer("Уже обработано!", show_alert=True)
            return
        conn.execute("UPDATE deposits SET status = 'rejected' WHERE id = ?", (did,))
        conn.commit()
    try:
        await bot.send_message(d["user_id"], tr(db_lang(d["user_id"]), "dep_no_user", did=did))
    except Exception:
        pass
    await cb.message.edit_text(f"❌ Пополнение #{did} отклонено.")
    await cb.answer()


@router.callback_query(F.data == "a_stats")
async def cb_a_stats(cb: CallbackQuery):
    if not is_admin(cb.from_user.id):
        return
    with sqlite3.connect(DB_FILE) as conn:
        u = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        c = conn.execute("SELECT COUNT(*) FROM issued_codes").fetchone()[0]
        rev = conn.execute("SELECT COALESCE(SUM(amount), 0) FROM orders WHERE status = 'approved'").fetchone()[0]
        ref = conn.execute("SELECT COALESCE(SUM(ref_earned), 0) FROM users").fetchone()[0]
        p = conn.execute("SELECT COUNT(*) FROM orders WHERE status = 'pending'").fetchone()[0]
        wt = conn.execute("SELECT COUNT(*) FROM order_tickets WHERE status = 'in_progress'").fetchone()[0]
        st = conn.execute("SELECT COUNT(*) FROM support_tickets WHERE status = 'open'").fetchone()[0]
    await cb.message.edit_text(
        f"📊 <b>Статистика</b>\n\n"
        f"👥 Пользователей: <b>{u}</b>\n"
        f"⏳ Ожидают оплаты (бот): <b>{p}</b>\n"
        f"🌐 В работе на сайте: <b>{wt}</b> | Тикетов поддержки: <b>{st}</b>\n"
        f"🔑 Выдано кодов: <b>{c}</b>\n"
        f"💵 Выручка: <b>${rev:.2f}</b> | 🎁 Реф. (1%): <b>${ref:.2f}</b>\n"
        f"📦 Сток: <b>{db_get_int('stock')}</b> | 📈 Продано: <b>{db_get_int('sold')}</b>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ В админку", callback_data="a_menu")]]),
    )
    await cb.answer()


@router.callback_query(F.data == "a_stock")
async def cb_a_stock(cb: CallbackQuery, state: FSMContext):
    if not is_admin(cb.from_user.id):
        return
    await state.set_state(AdminState.stock)
    await cb.message.edit_text(
        f"📦 Текущий сток: <b>{db_get_int('stock')}</b>\nОтправьте новое число:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="a_menu")]]),
    )
    await cb.answer()


@router.message(AdminState.stock)
async def msg_a_stock(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    if not (message.text or "").strip().isdigit():
        await message.answer("❌ Отправьте целое число:")
        return
    db_set("stock", message.text.strip())
    await state.clear()
    await message.answer(f"✅ Сток обновлён: <b>{message.text.strip()}</b>", reply_markup=admin_kb())


@router.callback_query(F.data == "a_exp")
async def cb_a_exp(cb: CallbackQuery):
    if not is_admin(cb.from_user.id):
        return
    with sqlite3.connect(DB_FILE) as conn:
        rows = conn.execute("SELECT created_at, order_id, user_id, code, claimed FROM issued_codes ORDER BY id DESC").fetchall()
    if not rows:
        await cb.answer("Кодов ещё нет.", show_alert=True)
        return
    txt = "\n".join(f"{r[0]} | order #{r[1]} | user={r[2]} | {'CLAIMED' if r[4] else 'FREE'} | {r[3]}" for r in rows)
    await cb.message.answer_document(BufferedInputFile(txt.encode(), filename="all_issued_codes.txt"), caption=f"📄 Всего: {len(rows)}")
    await cb.answer()


# ================= ВСТРОЕННЫЙ САЙТ (AIOHTTP) =================
def calc_eta(created_ts: int, status: str) -> dict:
    if status == "completed":
        return {"label": "Выполнен", "min_h": 0, "max_h": 0, "next_step_min": 0}
    if status == "cancelled":
        return {"label": "Отменён", "min_h": 0, "max_h": 0, "next_step_min": 0}
    elapsed = max(0, int(time.time()) - created_ts)
    step_sec = STEP_HOURS * 3600
    steps = elapsed // step_sec
    rem_min = max(0, SLA_MIN_HOURS - steps * STEP_HOURS)
    rem_max = max(0, SLA_MAX_HOURS - steps * STEP_HOURS)
    next_min = max(1, (step_sec - (elapsed % step_sec)) // 60)
    if rem_min > 0:
        label = f"~{rem_min}–{rem_max} ч."
    elif rem_max > 0:
        label = f"до {rem_max} ч. (финальная обработка)"
    else:
        label = "Завершается оператором"
    return {"label": label, "min_h": rem_min, "max_h": rem_max, "next_step_min": next_min}


def fmt_dt(ts: int) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def web_check_admin(request: web.Request) -> bool:
    return request.headers.get("X-Admin-Token", "") in ADMIN_SESSIONS


async def read_json(request: web.Request) -> dict:
    try:
        return await request.json()
    except Exception:
        return {}


async def w_api_verify(request: web.Request) -> web.Response:
    data = await read_json(request)
    token = (data.get("token") or "").strip()
    if not token.startswith(CODE_PREFIX):
        return web.json_response({"ok": False, "detail": f"Токен должен начинаться с {CODE_PREFIX} (пример: {CODE_EXAMPLE})"})
    with sqlite3.connect(DB_FILE) as conn:
        row = conn.execute("SELECT order_id, claimed FROM issued_codes WHERE code = ?", (token,)).fetchone()
    if not row:
        return web.json_response({"ok": False, "detail": "Токен не найден"})
    if row[1]:
        return web.json_response({"ok": False, "detail": "Токен уже использован"})
    return web.json_response({"ok": True})


async def w_api_create_order(request: web.Request) -> web.Response:
    data = await read_json(request)
    if not data.get("consent"):
        return web.json_response({"ok": False, "detail": "Необходимо согласие с политикой конфиденциальности"}, status=400)
    token = (data.get("token") or "").strip()
    contact = (data.get("contact") or "").strip()
    details = (data.get("details") or "").strip()
    if not token.startswith(CODE_PREFIX) or len(contact) < 2:
        return web.json_response({"ok": False, "detail": "Проверьте claim-токен и контакт для связи"}, status=400)

    now = int(time.time())
    public_id = "ORD-" + secrets.token_hex(4).upper()
    with sqlite3.connect(DB_FILE) as conn:
        cur = conn.execute("UPDATE issued_codes SET claimed = 1 WHERE code = ? AND claimed = 0", (token,))
        if cur.rowcount == 0:
            return web.json_response({"ok": False, "detail": "Токен недействителен или уже активирован"}, status=409)
        conn.execute(
            """INSERT INTO order_tickets
               (public_id, claim_token, contact, details, consent_at, status, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, 'in_progress', ?, ?)""",
            (public_id, token, contact, details, now, now, now),
        )
        conn.commit()

    await ping_admins(
        f"🌐 <b>НОВЫЙ ТИКЕТ ЗАКАЗА С САЙТА: {public_id}</b>\n"
        f"🔑 Токен: <code>{html.escape(token)}</code>\n"
        f"👤 Контакт: <code>{html.escape(contact)}</code>\n"
        f"📝 Комментарий: {html.escape(details or '—')}\n"
        f"🛠 Веб-админка: {SITE_URL}/admin"
    )
    return web.json_response({"ok": True, "public_id": public_id, "eta": calc_eta(now, "in_progress")})


async def w_api_track_order(request: web.Request) -> web.Response:
    q = request.match_info["query"].strip()
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM order_tickets WHERE public_id = ? OR claim_token = ?", (q, q)).fetchone()
    if not row:
        return web.json_response({"ok": False, "detail": "Заказ не найден"}, status=404)
    return web.json_response({
        "public_id": row["public_id"],
        "status": row["status"],
        "contact": row["contact"],
        "operator_note": row["operator_note"],
        "created_at": fmt_dt(row["created_at"]),
        "eta": calc_eta(row["created_at"], row["status"]),
    })


async def w_api_create_support(request: web.Request) -> web.Response:
    data = await read_json(request)
    if not data.get("consent"):
        return web.json_response({"ok": False, "detail": "Необходимо согласие на обработку данных"}, status=400)
    subject = (data.get("subject") or "").strip()
    body = (data.get("message") or "").strip()
    contact = (data.get("contact") or "").strip()
    order_ref = (data.get("order_ref") or "").strip()
    if len(subject) < 2 or len(body) < 2:
        return web.json_response({"ok": False, "detail": "Заполните тему и текст обращения"}, status=400)

    now = int(time.time())
    public_id = "SUP-" + secrets.token_hex(3).upper()
    with sqlite3.connect(DB_FILE) as conn:
        tid = conn.execute(
            "INSERT INTO support_tickets (public_id, order_ref, contact, subject, status, created_at) VALUES (?, ?, ?, ?, 'open', ?)",
            (public_id, order_ref, contact, subject, now),
        ).lastrowid
        conn.execute(
            "INSERT INTO support_messages (ticket_id, sender, body, created_at) VALUES (?, 'user', ?, ?)",
            (tid, body, now),
        )
        conn.commit()

    await ping_admins(
        f"💬 <b>НОВЫЙ ТИКЕТ ПОДДЕРЖКИ: {public_id}</b>\n"
        f"📌 Тема: {html.escape(subject)}\n"
        f"👤 Контакт: <code>{html.escape(contact)}</code>\n"
        f"📝 {html.escape(body)}\n"
        f"🛠 Ответить: {SITE_URL}/admin"
    )
    return web.json_response({"ok": True, "public_id": public_id})


async def w_api_get_support(request: web.Request) -> web.Response:
    pid = request.match_info["public_id"].strip()
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        t = conn.execute("SELECT * FROM support_tickets WHERE public_id = ?", (pid,)).fetchone()
        if not t:
            return web.json_response({"ok": False, "detail": "Тикет не найден"}, status=404)
        msgs = conn.execute("SELECT sender, body, created_at FROM support_messages WHERE ticket_id = ? ORDER BY id ASC", (t["id"],)).fetchall()
    return web.json_response({
        "public_id": t["public_id"],
        "order_ref": t["order_ref"],
        "subject": t["subject"],
        "status": t["status"],
        "messages": [{"sender": m["sender"], "body": m["body"], "at": fmt_dt(m["created_at"])} for m in msgs],
    })


async def w_api_user_reply(request: web.Request) -> web.Response:
    pid = request.match_info["public_id"].strip()
    body = ((await read_json(request)).get("message") or "").strip()
    if not body:
        return web.json_response({"ok": False, "detail": "Пустое сообщение"}, status=400)
    with sqlite3.connect(DB_FILE) as conn:
        t = conn.execute("SELECT id FROM support_tickets WHERE public_id = ?", (pid,)).fetchone()
        if not t:
            return web.json_response({"ok": False, "detail": "Тикет не найден"}, status=404)
        conn.execute("INSERT INTO support_messages (ticket_id, sender, body, created_at) VALUES (?, 'user', ?, ?)", (t[0], body, int(time.time())))
        conn.execute("UPDATE support_tickets SET status = 'open' WHERE id = ?", (t[0],))
        conn.commit()
    await ping_admins(f"💬 Новый ответ клиента в тикете <b>{html.escape(pid)}</b>:\n{html.escape(body)}\n🛠 {SITE_URL}/admin")
    return web.json_response({"ok": True})


async def w_api_admin_login(request: web.Request) -> web.Response:
    pwd = (await read_json(request)).get("password") or ""
    if not hmac.compare_digest(pwd, ADMIN_PASSWORD):
        return web.json_response({"ok": False, "detail": "Неверный пароль"}, status=403)
    tok = secrets.token_urlsafe(32)
    ADMIN_SESSIONS.add(tok)
    return web.json_response({"ok": True, "token": tok})


async def w_api_admin_data(request: web.Request) -> web.Response:
    if not web_check_admin(request):
        return web.json_response({"ok": False, "detail": "Требуется авторизация"}, status=401)
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        orders = conn.execute("SELECT * FROM order_tickets ORDER BY id DESC LIMIT 100").fetchall()
        tickets = conn.execute("SELECT * FROM support_tickets ORDER BY id DESC LIMIT 100").fetchall()
        out_orders = [{
            "public_id": o["public_id"],
            "claim_token": o["claim_token"],
            "contact": o["contact"],
            "details": o["details"],
            "status": o["status"],
            "operator_note": o["operator_note"],
            "created_at": fmt_dt(o["created_at"]),
            "eta": calc_eta(o["created_at"], o["status"]),
        } for o in orders]
        out_tickets = []
        for t in tickets:
            msgs = conn.execute("SELECT sender, body, created_at FROM support_messages WHERE ticket_id = ? ORDER BY id ASC", (t["id"],)).fetchall()
            out_tickets.append({
                "public_id": t["public_id"],
                "order_ref": t["order_ref"],
                "contact": t["contact"],
                "subject": t["subject"],
                "status": t["status"],
                "messages": [{"sender": m["sender"], "body": m["body"], "at": fmt_dt(m["created_at"])} for m in msgs],
            })
    return web.json_response({"orders": out_orders, "tickets": out_tickets})


async def w_api_admin_update_order(request: web.Request) -> web.Response:
    if not web_check_admin(request):
        return web.json_response({"ok": False, "detail": "Unauthorized"}, status=401)
    pid = request.match_info["public_id"].strip()
    data = await read_json(request)
    status = data.get("status", "")
    if status not in ("in_progress", "completed", "cancelled"):
        return web.json_response({"ok": False, "detail": "Неверный статус"}, status=400)
    with sqlite3.connect(DB_FILE) as conn:
        conn.execute(
            "UPDATE order_tickets SET status = ?, operator_note = ?, updated_at = ? WHERE public_id = ?",
            (status, (data.get("operator_note") or "").strip(), int(time.time()), pid),
        )
        conn.commit()
    return web.json_response({"ok": True})


async def w_api_admin_reply(request: web.Request) -> web.Response:
    if not web_check_admin(request):
        return web.json_response({"ok": False, "detail": "Unauthorized"}, status=401)
    pid = request.match_info["public_id"].strip()
    body = ((await read_json(request)).get("message") or "").strip()
    if not body:
        return web.json_response({"ok": False, "detail": "Пустой ответ"}, status=400)
    with sqlite3.connect(DB_FILE) as conn:
        t = conn.execute("SELECT id FROM support_tickets WHERE public_id = ?", (pid,)).fetchone()
        if not t:
            return web.json_response({"ok": False, "detail": "Тикет не найден"}, status=404)
        conn.execute("INSERT INTO support_messages (ticket_id, sender, body, created_at) VALUES (?, 'operator', ?, ?)", (t[0], body, int(time.time())))
        conn.execute("UPDATE support_tickets SET status = 'answered' WHERE id = ?", (t[0],))
        conn.commit()
    return web.json_response({"ok": True})


# ================= HTML СТРАНИЦЫ =================
BASE_CSS = r"""<style>
  :root { --bg:#0b0f14; --card:#121821; --inp:#0d1219; --brd:#222c3a; --acc:#10b981; --txt:#e5e7eb; --mut:#9ca3af; }
  * { box-sizing:border-box; font-family:Inter,system-ui,sans-serif; }
  body { margin:0; background:var(--bg); color:var(--txt); min-height:100vh; }
  .wrap { max-width:860px; margin:0 auto; padding:24px 16px 60px; }
  .top { display:flex; justify-content:space-between; align-items:center; margin-bottom:24px; border-bottom:1px solid var(--brd); padding-bottom:14px; flex-wrap:wrap; gap:10px; }
  .brand { font-weight:700; font-size:18px; display:flex; align-items:center; gap:10px; }
  .badge { background:#10b98122; color:var(--acc); border:1px solid #10b98155; padding:4px 10px; border-radius:99px; font-size:12px; }
  .tabs { display:flex; gap:8px; background:var(--inp); padding:6px; border-radius:12px; border:1px solid var(--brd); margin-bottom:18px; }
  .tab { flex:1; text-align:center; padding:10px; border-radius:8px; cursor:pointer; color:var(--mut); font-weight:600; border:none; background:transparent; }
  .tab.active { background:#1c2533; color:#fff; }
  .card { background:var(--card); border:1px solid var(--brd); border-radius:14px; padding:20px; margin-bottom:16px; }
  label { display:block; font-size:13px; color:var(--mut); margin:12px 0 6px; }
  input, textarea, select { width:100%; background:var(--inp); border:1px solid var(--brd); color:#fff; padding:11px 12px; border-radius:9px; font-size:14px; }
  .row { display:flex; gap:10px; }
  .btn { background:var(--acc); color:#04120c; font-weight:700; border:none; padding:11px 18px; border-radius:9px; cursor:pointer; font-size:14px; white-space:nowrap; }
  .btn.sec { background:#1f2937; color:#fff; }
  .note { font-size:13px; color:var(--mut); margin-top:8px; }
  .msg { padding:12px; border-radius:9px; margin-top:12px; font-size:14px; }
  .ok { background:#10b98122; border:1px solid #10b98166; color:#a7f3d0; }
  .err { background:#ef444422; border:1px solid #ef444466; color:#fecaca; }
  .chk { display:flex; align-items:flex-start; gap:8px; margin-top:14px; font-size:13px; color:var(--mut); }
  .chk input { width:auto; margin-top:2px; }
  .eta-box { background:#0e1b18; border:1px solid #10b98155; padding:16px; border-radius:10px; margin:12px 0; }
  .eta-val { font-size:24px; font-weight:800; color:var(--acc); }
  .chat-msg { padding:10px 12px; border-radius:8px; margin:8px 0; background:var(--inp); border:1px solid var(--brd); }
  .chat-msg.op { border-color:#10b98166; background:#0d1f1a; }
  a { color:var(--acc); text-decoration:none; }
  footer { margin-top:32px; text-align:center; font-size:13px; color:var(--mut); display:flex; justify-content:center; gap:18px; flex-wrap:wrap; }
</style>"""

HTML_INDEX = r"""<!doctype html><html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Портал оформления заказов</title>__CSS__</head><body>
<div class="wrap">
  <div class="top">
    <div class="brand"><span class="badge">G3</span> Портал оформления заказов</div>
    <div class="badge">● Ручная обработка · ~30–37 ч.</div>
  </div>
  <div class="tabs">
    <button class="tab active" onclick="showTab('claim', this)">Оформить заказ</button>
    <button class="tab" onclick="showTab('track', this)">Статус и время</button>
    <button class="tab" onclick="showTab('support', this)">Поддержка</button>
  </div>

  <div id="tab-claim" class="card">
    <h2 style="margin-top:0">Активация заказа по Claim-токену</h2>
    <p class="note">Введите одноразовый токен формата <b>__EXAMPLE__</b>, полученный в Telegram-боте. Заказы выполняются оператором вручную; ориентировочный срок — <b>30–37 часов</b>.</p>
    <label>Claim-токен (G3-...)</label>
    <div class="row">
      <input id="c-token" placeholder="__EXAMPLE__">
      <button class="btn sec" type="button" onclick="verifyToken()">Проверить</button>
    </div>
    <div id="verify-res"></div>
    <label>Контакт для связи (Telegram @username или Email)</label>
    <input id="c-contact" placeholder="@username или email@example.com">
    <label>Комментарий к заказу (не вводите пароли и 2FA-коды)</label>
    <textarea id="c-details" rows="3" placeholder="Дополнительные пожелания по выполнению заказа..."></textarea>
    <label class="chk">
      <input type="checkbox" id="c-consent">
      <span>Я соглашаюсь с <a href="/privacy" target="_blank">Политикой конфиденциальности</a> и <a href="/terms" target="_blank">Условиями использования</a>.</span>
    </label>
    <div style="margin-top:16px"><button class="btn" onclick="submitOrder()">Создать тикет заказа</button></div>
    <div id="order-res"></div>
  </div>

  <div id="tab-track" class="card" style="display:none">
    <h2 style="margin-top:0">Отслеживание заказа</h2>
    <label>Номер заказа (ORD-...) или Claim-токен (G3-...)</label>
    <div class="row">
      <input id="t-query" placeholder="ORD-XXXXXXXX или __EXAMPLE__">
      <button class="btn" onclick="trackOrder()">Проверить</button>
    </div>
    <div id="track-res"></div>
  </div>

  <div id="tab-support" class="card" style="display:none">
    <h2 style="margin-top:0">Тикет-система поддержки</h2>
    <div class="row" style="margin-bottom:14px">
      <input id="s-lookup" placeholder="Уже есть тикет? Введите SUP-XXXXXX">
      <button class="btn sec" onclick="loadTicket()">Открыть</button>
    </div>
    <div id="s-thread"></div>
    <hr style="border:0;border-top:1px solid var(--brd);margin:18px 0">
    <h3 style="margin:0 0 8px">Новое обращение</h3>
    <label>Номер заказа / токен (если есть)</label>
    <input id="s-order" placeholder="ORD-XXXXXXXX">
    <label>Контакт для связи</label>
    <input id="s-contact" placeholder="@username или email">
    <label>Тема</label>
    <input id="s-subject" placeholder="Вопрос по заказу">
    <label>Сообщение</label>
    <textarea id="s-msg" rows="3"></textarea>
    <label class="chk">
      <input type="checkbox" id="s-consent">
      <span>Согласен с <a href="/privacy" target="_blank">Политикой конфиденциальности</a></span>
    </label>
    <div style="margin-top:14px"><button class="btn" onclick="createTicket()">Отправить тикет</button></div>
    <div id="s-res"></div>
  </div>

  <footer>
    <a href="/privacy">Политика конфиденциальности</a>
    <a href="/terms">Пользовательское соглашение</a>
    <a href="/admin">Вход для оператора</a>
  </footer>
</div>
<script>
const esc = s => String(s||'').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let CURRENT_TICKET_ID = '';
function showTab(name, el) {
  ['claim','track','support'].forEach(t => document.getElementById('tab-'+t).style.display = t===name?'block':'none');
  document.querySelectorAll('.tab').forEach(b => b.classList.remove('active'));
  el.classList.add('active');
}
async function verifyToken() {
  const token = document.getElementById('c-token').value.trim();
  const box = document.getElementById('verify-res');
  box.innerHTML = '<div class="note">Проверка токена...</div>';
  const r = await fetch('/api/verify', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({token})});
  const d = await r.json();
  box.innerHTML = d.ok ? '<div class="msg ok">✅ Токен действителен и готов к активации.</div>' : '<div class="msg err">❌ ' + esc(d.detail) + '</div>';
}
async function submitOrder() {
  const box = document.getElementById('order-res');
  const payload = {
    token: document.getElementById('c-token').value.trim(),
    contact: document.getElementById('c-contact').value.trim(),
    details: document.getElementById('c-details').value.trim(),
    consent: document.getElementById('c-consent').checked,
  };
  const r = await fetch('/api/orders', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)});
  const d = await r.json();
  if (r.ok && d.ok) {
    box.innerHTML = '<div class="msg ok">✅ Заказ создан: <b>' + esc(d.public_id) + '</b><br>Ожидаемое время: <b>' + esc(d.eta.label) + '</b><br>Сохраните номер заказа для отслеживания.</div>';
    document.getElementById('t-query').value = d.public_id;
  } else {
    box.innerHTML = '<div class="msg err">❌ ' + esc(d.detail || 'Ошибка') + '</div>';
  }
}
async function trackOrder() {
  const q = document.getElementById('t-query').value.trim();
  const box = document.getElementById('track-res');
  if (!q) return;
  const r = await fetch('/api/orders/' + encodeURIComponent(q));
  const d = await r.json();
  if (!r.ok) { box.innerHTML = '<div class="msg err">❌ ' + esc(d.detail) + '</div>'; return; }
  const stMap = {in_progress:'В работе у оператора', completed:'Выполнен', cancelled:'Отменён'};
  let etaHtml = '';
  if (d.status === 'in_progress') {
    etaHtml = '<div class="eta-box"><div class="note" style="margin:0">Ориентировочное время ожидания</div><div class="eta-val">' + esc(d.eta.label) + '</div><div class="note">Обновляется каждые 2 часа (следующий шаг через ~' + d.eta.next_step_min + ' мин.)</div></div>';
  }
  box.innerHTML = '<div class="msg ok"><b>Заказ:</b> ' + esc(d.public_id) + '<br><b>Статус:</b> ' + esc(stMap[d.status]||d.status) + '<br><b>Создан:</b> ' + esc(d.created_at) + (d.operator_note ? '<br><b>Ответ оператора:</b> ' + esc(d.operator_note) : '') + '</div>' + etaHtml;
}
async function createTicket() {
  const box = document.getElementById('s-res');
  const payload = {
    order_ref: document.getElementById('s-order').value.trim(),
    contact: document.getElementById('s-contact').value.trim(),
    subject: document.getElementById('s-subject').value.trim(),
    message: document.getElementById('s-msg').value.trim(),
    consent: document.getElementById('s-consent').checked,
  };
  const r = await fetch('/api/support', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)});
  const d = await r.json();
  if (r.ok && d.ok) {
    box.innerHTML = '<div class="msg ok">✅ Тикет создан: <b>' + esc(d.public_id) + '</b></div>';
    document.getElementById('s-lookup').value = d.public_id;
    loadTicket();
  } else {
    box.innerHTML = '<div class="msg err">❌ ' + esc(d.detail) + '</div>';
  }
}
async function loadTicket() {
  const id = document.getElementById('s-lookup').value.trim();
  const box = document.getElementById('s-thread');
  if (!id) return;
  const r = await fetch('/api/support/' + encodeURIComponent(id));
  const d = await r.json();
  if (!r.ok) { box.innerHTML = '<div class="msg err">❌ ' + esc(d.detail) + '</div>'; return; }
  CURRENT_TICKET_ID = d.public_id;
  let h = '<div class="note"><b>' + esc(d.public_id) + '</b> — ' + esc(d.subject) + ' (' + esc(d.status) + ')</div>';
  d.messages.forEach(m => {
    h += '<div class="chat-msg ' + (m.sender==='operator'?'op':'') + '"><b>' + (m.sender==='operator'?'Оператор':'Вы') + '</b> <span class="note">' + esc(m.at) + '</span><div>' + esc(m.body) + '</div></div>';
  });
  h += '<div class="row" style="margin-top:8px"><input id="s-reply" placeholder="Дополнить тикет..."><button class="btn sec" onclick="replyTicket()">Отправить</button></div>';
  box.innerHTML = h;
}
async function replyTicket() {
  const msg = document.getElementById('s-reply').value.trim();
  if (!msg || !CURRENT_TICKET_ID) return;
  await fetch('/api/support/' + encodeURIComponent(CURRENT_TICKET_ID) + '/reply', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({message:msg})});
  loadTicket();
}
</script></body></html>""".replace("__CSS__", BASE_CSS).replace("__EXAMPLE__", CODE_EXAMPLE)

HTML_ADMIN = r"""<!doctype html><html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Админка оператора</title>__CSS__</head><body>
<div class="wrap">
  <div class="top">
    <div class="brand">🛠 Панель оператора</div>
    <a href="/">← На сайт</a>
  </div>
  <div id="login-box" class="card">
    <label>Пароль оператора (ADMIN_PASSWORD)</label>
    <div class="row">
      <input id="adm-pass" type="password" placeholder="Введите пароль">
      <button class="btn" onclick="admLogin()">Войти</button>
    </div>
    <div id="adm-err"></div>
  </div>
  <div id="adm-panel" style="display:none">
    <div class="row" style="margin-bottom:14px"><button class="btn sec" onclick="loadAdmin()">🔄 Обновить данные</button></div>
    <h3>Заказы с сайта</h3>
    <div id="adm-orders"></div>
    <h3>Тикеты поддержки</h3>
    <div id="adm-tickets"></div>
  </div>
</div>
<script>
const esc = s => String(s||'').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let TOKEN = sessionStorage.getItem('adm_tok') || '';
if (TOKEN) loadAdmin();
async function admLogin() {
  const r = await fetch('/api/admin/login', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({password:document.getElementById('adm-pass').value})});
  const d = await r.json();
  if (r.ok && d.ok) { TOKEN = d.token; sessionStorage.setItem('adm_tok', TOKEN); loadAdmin(); }
  else document.getElementById('adm-err').innerHTML = '<div class="msg err">' + esc(d.detail) + '</div>';
}
async function loadAdmin() {
  const r = await fetch('/api/admin/data', {headers:{'X-Admin-Token':TOKEN}});
  if (!r.ok) { sessionStorage.removeItem('adm_tok'); return; }
  const d = await r.json();
  document.getElementById('login-box').style.display = 'none';
  document.getElementById('adm-panel').style.display = 'block';
  document.getElementById('adm-orders').innerHTML = d.orders.map(o => `
    <div class="card">
      <b>${esc(o.public_id)}</b> · <code>${esc(o.claim_token)}</code> · <span class="badge">${esc(o.eta.label)}</span>
      <div class="note">Контакт: ${esc(o.contact)} | Создан: ${esc(o.created_at)}</div>
      <div class="note">Комментарий: ${esc(o.details || '—')}</div>
      <div class="row" style="margin-top:10px">
        <select id="st-${esc(o.public_id)}">
          <option value="in_progress" ${o.status==='in_progress'?'selected':''}>В работе</option>
          <option value="completed" ${o.status==='completed'?'selected':''}>Выполнен</option>
          <option value="cancelled" ${o.status==='cancelled'?'selected':''}>Отменён</option>
        </select>
        <input id="nt-${esc(o.public_id)}" value="${esc(o.operator_note)}" placeholder="Заметка клиенту">
        <button class="btn" onclick="saveOrder('${esc(o.public_id)}')">Сохранить</button>
      </div>
    </div>`).join('') || '<div class="note">Заказов пока нет</div>';
  document.getElementById('adm-tickets').innerHTML = d.tickets.map(t => `
    <div class="card">
      <b>${esc(t.public_id)}</b> — ${esc(t.subject)} (${esc(t.status)})
      <div class="note">Заказ: ${esc(t.order_ref||'—')} | Контакт: ${esc(t.contact)}</div>
      ${t.messages.map(m => `<div class="chat-msg ${m.sender==='operator'?'op':''}"><b>${m.sender==='operator'?'Оператор':'Клиент'}</b>: ${esc(m.body)}</div>`).join('')}
      <div class="row" style="margin-top:8px">
        <input id="rep-${esc(t.public_id)}" placeholder="Ответ клиенту...">
        <button class="btn" onclick="sendReply('${esc(t.public_id)}')">Ответить</button>
      </div>
    </div>`).join('') || '<div class="note">Тикетов пока нет</div>';
}
async function saveOrder(id) {
  await fetch('/api/admin/orders/' + encodeURIComponent(id), {
    method:'POST', headers:{'Content-Type':'application/json','X-Admin-Token':TOKEN},
    body:JSON.stringify({status:document.getElementById('st-'+id).value, operator_note:document.getElementById('nt-'+id).value})
  });
  loadAdmin();
}
async function sendReply(id) {
  const msg = document.getElementById('rep-'+id).value.trim();
  if (!msg) return;
  await fetch('/api/admin/support/' + encodeURIComponent(id) + '/reply', {
    method:'POST', headers:{'Content-Type':'application/json','X-Admin-Token':TOKEN},
    body:JSON.stringify({message:msg})
  });
  loadAdmin();
}
</script></body></html>""".replace("__CSS__", BASE_CSS)

HTML_PRIVACY = r"""<!doctype html><html lang="ru"><head><meta charset="utf-8"><title>Политика конфиденциальности</title>__CSS__</head><body>
<div class="wrap"><div class="card">
  <h2>Политика конфиденциальности</h2>
  <p>1. Сервис обрабатывает только данные, необходимые для выполнения заказа и поддержки: одноразовый claim-токен, указанный контакт для связи, текст обращения и временные метки.</p>
  <p>2. Сервис <b>не запрашивает и не хранит</b> пароли, коды двухфакторной аутентификации (2FA) и резервные коды сторонних аккаунтов.</p>
  <p>3. Переданные данные используются исключительно оператором для обработки заказа и обратной связи и не передаются третьим лицам.</p>
  <p>4. Вы вправе запросить удаление своих обращений через тикет-систему поддержки.</p>
  <a href="/">← Вернуться на главную</a>
</div></div></body></html>""".replace("__CSS__", BASE_CSS)

HTML_TERMS = r"""<!doctype html><html lang="ru"><head><meta charset="utf-8"><title>Пользовательское соглашение</title>__CSS__</head><body>
<div class="wrap"><div class="card">
  <h2>Пользовательское соглашение</h2>
  <p>1. Каждый claim-токен формата G3-... является одноразовым и привязывается к одному тикету заказа.</p>
  <p>2. Заказы обрабатываются оператором вручную. Ориентировочный срок выполнения составляет 30–37 часов с момента создания тикета и отображается на странице отслеживания.</p>
  <p>3. Отправляя форму, пользователь подтверждает корректность указанного контакта и согласие с Политикой конфиденциальности.</p>
  <a href="/">← Вернуться на главную</a>
</div></div></body></html>""".replace("__CSS__", BASE_CSS)


async def start_web_server():
    app = web.Application()
    app.router.add_get("/", lambda _: web.Response(text=HTML_INDEX, content_type="text/html"))
    app.router.add_get("/admin", lambda _: web.Response(text=HTML_ADMIN, content_type="text/html"))
    app.router.add_get("/privacy", lambda _: web.Response(text=HTML_PRIVACY, content_type="text/html"))
    app.router.add_get("/terms", lambda _: web.Response(text=HTML_TERMS, content_type="text/html"))
    app.router.add_get("/health", lambda _: web.Response(text="OK"))

    app.router.add_post("/api/verify", w_api_verify)
    app.router.add_post("/api/orders", w_api_create_order)
    app.router.add_get("/api/orders/{query}", w_api_track_order)
    app.router.add_post("/api/support", w_api_create_support)
    app.router.add_get("/api/support/{public_id}", w_api_get_support)
    app.router.add_post("/api/support/{public_id}/reply", w_api_user_reply)

    app.router.add_post("/api/admin/login", w_api_admin_login)
    app.router.add_get("/api/admin/data", w_api_admin_data)
    app.router.add_post("/api/admin/orders/{public_id}", w_api_admin_update_order)
    app.router.add_post("/api/admin/support/{public_id}/reply", w_api_admin_reply)

    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.getenv("PORT", "10000"))
    await web.TCPSite(runner, "0.0.0.0", port).start()


# ================= ЗАПУСК =================
async def main():
    global BOT_INSTANCE
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN is not set!")
    init_db()
    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    BOT_INSTANCE = bot
    await start_web_server()
    await bot.delete_webhook(drop_pending_updates=True)
    dp = Dispatcher()
    dp.include_router(router)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
