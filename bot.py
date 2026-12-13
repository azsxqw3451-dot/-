import asyncio
import html
import logging
import os
import secrets
import sqlite3
import string
from datetime import datetime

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

# ================= SETTINGS =================
# Пример токенов (обязательно смените и перенесите в Environment Variables на Render)
BOT_TOKEN = os.getenv(
    "BOT_TOKEN",
    "9251208086:AAGP7ztiuaEvJAkq28WN33A5vh6baYouW4A",
).strip()

DEFAULT_SEND_TOKEN = os.getenv(
    "SEND_API_TOKEN",
    "700660:AAScIYZNSr0HsMga0DGCypqKzVGfq3jhyec",
).strip()

ADMIN_IDS = [8273629569]

ITEM_TITLE = "CDK Gemini Pro Xiaomi 3 Month (Full) - For Buy >20"
ITEM_PRICE = 0.50
MIN_QTY = 20
REFERRAL_PERCENT = 0.01
DEFAULT_STOCK = 2643
DEFAULT_SOLD = 40984
DEFAULT_LANG = "hi"  # Default: Hindi (switchable to zh / en)

CODE_PREFIX = "G3-"
CODE_RANDOM_LEN = 24
CODES_LOG_FILE = "issued_codes.txt"
DB_FILE = "bot.db"

# Default fallback values (can be changed live in /admin or via Render Env Vars)
DEFAULT_CRYPTO_ADDR = os.getenv(
    "CRYPTO_ADDRESSES",
    "USDT (TRC20): NOT_SET\nUSDT (TON): NOT_SET",
)
DEFAULT_SEND_MANUAL = os.getenv("SEND_MANUAL", "@your_send_username | https://t.me/send")

WEB_SHOP_URL = os.getenv("WEB_SHOP_URL", "https://example.com")
SUPPORT_CONTACT = os.getenv("SUPPORT_CONTACT", "@your_support")
CRYPTO_PAY_API = "https://pay.crypt.bot/api"
# ============================================

logging.basicConfig(level=logging.INFO)
router = Router()


# ================= LOCALIZATION (HI / EN / ZH) =================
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
        "btn_web": "🌐 वेब-शॉप",
        "btn_dep": "💳 टॉप-अप",
        "btn_bal": "💰 बैलेंस",
        "btn_stat": "📊 स्टेटस",
        "btn_sup": "💬 सहायता",
        "btn_ref": "👥 रेफरल (1%)",
        "btn_top": "🏆 आज के टॉप रेफरल",
        "btn_api": "🔑 API Docs & Key",
        "btn_lang": "🌐 भाषा / Language",
        "btn_back": "⬅️ वापस",
        "btn_cancel": "⬅️ रद्द करें",
        "btn_home": "🏠 मुख्य मेनू",
        "shop_title": "🛍 <b>खरीदने के लिए उत्पाद चुनें:</b>",
        "product": (
            "🎁 <b>{title}</b>\n\n"
            "🟡 CDK Upgrade Gemini Pro + 5TB 3 month (Full) - NO NEED CARD\n"
            "⚠️ WARRANTY 3 DAY FOR CDK. NO WARRANTY AFTER ACTIVE.\n"
            "✅ FULL TYPE - Min order: <b>{min_qty} pcs</b>\n\n"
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
        "m_send": "@send (CryptoBot)",
        "m_crypto": "क्रिप्टो एड्रेस",
        "m_balance": "बॉट बैलेंस",
        "bal_ok": "✅ <b>ऑर्डर #{oid} बनाया गया!</b>\n<b>${total:.2f}</b> बैलेंस से कटे। एडमिन पुष्टि की प्रतीक्षा करें।",
        "send_api_msg": "🤖 <b>@send इनवॉइस तैयार है</b>\n💵 राशि: <b>${total:.2f} USDT</b>\n\n1. नीचे बटन से भुगतान करें\n2. फिर <b>«भुगतान जांचें»</b> दबाएं।",
        "btn_open_send": "🤖 @send में भुगतान करें (${total:.2f})",
        "btn_chk_paid": "🔄 भुगतान जांचें",
        "inv_not_paid": "⏳ अभी भुगतान प्राप्त नहीं हुआ है। कृपया भुगतान पूरा करके पुनः प्रयास करें।",
        "inv_err": "❌ @send इनवॉइस बनाने में त्रुटि। कृपया क्रिप्टो एड्रेस चुनें या बाद में प्रयास करें।",
        "send_man_msg": "🤖 <b>@send से भुगतान</b>\nराशि: <b>${total:.2f}</b>\n👉 {manual}\n\nभुगतान के बाद चेक लिंक या विवरण यहाँ भेजें।",
        "crypto_msg": "💳 <b>क्रिप्टो एड्रेस पर भुगतान</b>\nराशि: <b>${total:.2f}</b>\n\n<code>{addr}</code>\n\nट्रांसफर के बाद TXID यहाँ भेजें।",
        "ord_sent": "⏳ <b>ऑर्डर #{oid} सत्यापन के लिए भेजा गया!</b>\nमात्रा: <b>{qty}</b> | राशि: <b>${total:.2f}</b>\nएडमिन की पुष्टि के बाद कोड यहीं आएंगे।",
        "dep_ask": "💳 <b>टॉप-अप</b>\nUSD में राशि दर्ज करें (जैसे <code>10</code>):",
        "err_amt": "❌ 0 से अधिक सही राशि दर्ज करें:",
        "dep_choose": "💵 राशि: <b>${amt:.2f}</b>\nभुगतान तरीका चुनें:",
        "dep_sent": "⏳ टॉप-अप #{did} (<b>${amt:.2f}</b>) सत्यापन के लिए भेजा गया।",
        "bal_info": "💰 <b>बैलेंस:</b> ${bal:.2f}\n🛍 <b>कुल खर्च:</b> ${spent:.2f}\n🎁 <b>रेफरल कमाई (1%):</b> ${ref:.2f}",
        "stat_info": "📊 <b>स्टेटस</b>\n🟢 बॉट: ऑनलाइन\n📦 स्टॉक: <b>{stock}</b>\n📈 बिक्री: <b>{sold}</b>",
        "sup_info": "💬 <b>सहायता:</b> {sup}",
        "ref_info": "👥 <b>रेफरल प्रोग्राम (1%)</b>\n🔗 https://t.me/{bot}?start={uid}\n👤 आमंत्रित: <b>{cnt}</b>\n💰 कमाई: <b>${ref:.2f}</b>",
        "top_title": "🏆 <b>आज के टॉप रेफरल</b>\n",
        "top_empty": "आज अभी तक कोई रेफरल नहीं है।",
        "api_info": "🔑 <b>API Docs & Key</b>\nसंपर्क करें: {sup}",
        "lang_pick": "🌐 <b>भाषा चुनें / Select language / 选择语言:</b>",
        "lang_ok": "✅ भाषा हिन्दी में बदल दी गई!",
        "ord_ok_user": "✅ <b>ऑर्डर #{oid} स्वीकृत!</b>\n📦 {title}\n🔢 कोड: <b>{cnt}</b>\n\n",
        "in_file": "कोड नीचे फ़ाइल में हैं 👇",
        "ord_no_user": "❌ <b>ऑर्डर #{oid} अस्वीकृत किया गया।</b> सहायता: {sup}",
        "dep_ok_user": "✅ आपका बैलेंस <b>+${amt:.2f}</b> टॉप-अप हो गया (अनुरोध #{did})।",
        "dep_no_user": "❌ टॉप-अप #{did} अस्वीकृत किया गया।",
        "ref_bonus": "🎉 <b>रेफरल बोनस (1%)!</b>\nऑर्डर #{oid} से आपके बैलेंस में <b>+${bonus:.2f}</b> जोड़े गए!",
        "adm_title": "🛠 <b>एडमिन पैनल</b>",
        "adm_pend": "⏳ लंबित ऑर्डर",
        "adm_stats": "📊 आंकड़े",
        "adm_stock": "📦 स्टॉक बदलें",
        "adm_crypto": "💳 क्रिप्टो एड्रेस",
        "adm_send": "🤖 @send सेटिंग्स",
        "adm_exp": "📄 कोड एक्सपोर्ट (.txt)",
        "adm_no_pend": "✅ कोई लंबित ऑर्डर नहीं।",
        "adm_done": "पहले ही संसाधित!",
        "adm_ok_btn": "✅ पुष्टि करें और कोड भेजें",
        "adm_no_btn": "❌ अस्वीकृत करें",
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
        "btn_web": "🌐 Web Shop",
        "btn_dep": "💳 Deposit",
        "btn_bal": "💰 Balance",
        "btn_stat": "📊 Status",
        "btn_sup": "💬 Support",
        "btn_ref": "👥 Referral (1%)",
        "btn_top": "🏆 Top Referrals Today",
        "btn_api": "🔑 API Docs & Key",
        "btn_lang": "🌐 Language",
        "btn_back": "⬅️ Back",
        "btn_cancel": "⬅️ Cancel",
        "btn_home": "🏠 Main Menu",
        "shop_title": "🛍 <b>Select a product:</b>",
        "product": (
            "🎁 <b>{title}</b>\n\n"
            "🟡 CDK Upgrade Gemini Pro + 5TB 3 month (Full) - NO NEED CARD\n"
            "⚠️ WARRANTY 3 DAY FOR CDK. NO WARRANTY AFTER ACTIVE.\n"
            "✅ FULL TYPE - Min order: <b>{min_qty} pcs</b>\n\n"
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
        "m_send": "@send (CryptoBot)",
        "m_crypto": "Crypto Address",
        "m_balance": "Bot Balance",
        "bal_ok": "✅ <b>Order #{oid} created!</b>\n<b>${total:.2f}</b> deducted from balance. Wait for admin confirmation.",
        "send_api_msg": "🤖 <b>@send Invoice Ready</b>\n💵 Amount: <b>${total:.2f} USDT</b>\n\n1. Pay via button below\n2. Click <b>«Check Payment»</b>.",
        "btn_open_send": "🤖 Pay via @send (${total:.2f})",
        "btn_chk_paid": "🔄 Check Payment",
        "inv_not_paid": "⏳ Payment not received yet. Complete payment and click check again.",
        "inv_err": "❌ Failed to create @send invoice. Use Crypto Address or try later.",
        "send_man_msg": "🤖 <b>Pay via @send</b>\nAmount: <b>${total:.2f}</b>\n👉 {manual}\n\nSend check link or payment details here.",
        "crypto_msg": "💳 <b>Transfer to Crypto Address</b>\nAmount: <b>${total:.2f}</b>\n\n<code>{addr}</code>\n\nSend TXID (transaction hash) here.",
        "ord_sent": "⏳ <b>Order #{oid} sent for review!</b>\nQty: <b>{qty}</b> | Total: <b>${total:.2f}</b>\nCodes will be sent here after admin approval.",
        "dep_ask": "💳 <b>Deposit Balance</b>\nEnter amount in USD (e.g. <code>10</code>):",
        "err_amt": "❌ Enter a valid amount > 0:",
        "dep_choose": "💵 Amount: <b>${amt:.2f}</b>\nChoose payment method:",
        "dep_sent": "⏳ Deposit #{did} (<b>${amt:.2f}</b>) sent to admin for review.",
        "bal_info": "💰 <b>Balance:</b> ${bal:.2f}\n🛍 <b>Spent:</b> ${spent:.2f}\n🎁 <b>Referral Earnings (1%):</b> ${ref:.2f}",
        "stat_info": "📊 <b>Status</b>\n🟢 Bot: Online\n📦 Stock: <b>{stock}</b>\n📈 Sold: <b>{sold}</b>",
        "sup_info": "💬 <b>Support:</b> {sup}",
        "ref_info": "👥 <b>Referral Program (1%)</b>\n🔗 https://t.me/{bot}?start={uid}\n👤 Invited: <b>{cnt}</b>\n💰 Earned: <b>${ref:.2f}</b>",
        "top_title": "🏆 <b>Top Referrals Today</b>\n",
        "top_empty": "No referrals today yet.",
        "api_info": "🔑 <b>API Docs & Key</b>\nContact: {sup}",
        "lang_pick": "🌐 <b>Select language / अपनी भाषा चुनें / 选择语言:</b>",
        "lang_ok": "✅ Language switched to English!",
        "ord_ok_user": "✅ <b>Order #{oid} approved!</b>\n📦 {title}\n🔢 Codes: <b>{cnt}</b>\n\n",
        "in_file": "Codes attached in the file below 👇",
        "ord_no_user": "❌ <b>Order #{oid} rejected.</b> Support: {sup}",
        "dep_ok_user": "✅ Balance topped up by <b>+${amt:.2f}</b> (request #{did}).",
        "dep_no_user": "❌ Deposit #{did} rejected.",
        "ref_bonus": "🎉 <b>Referral Bonus (1%)!</b>\nOrder #{oid} credited <b>+${bonus:.2f}</b> to your balance!",
        "adm_title": "🛠 <b>Admin Panel</b>",
        "adm_pend": "⏳ Pending Orders",
        "adm_stats": "📊 Statistics",
        "adm_stock": "📦 Update Stock",
        "adm_crypto": "💳 Crypto Addresses",
        "adm_send": "🤖 @send Settings",
        "adm_exp": "📄 Export Codes (.txt)",
        "adm_no_pend": "✅ No pending orders.",
        "adm_done": "Already processed!",
        "adm_ok_btn": "✅ Approve & Send Codes",
        "adm_no_btn": "❌ Reject",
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
        "btn_web": "🌐 网页商店",
        "btn_dep": "💳 充值",
        "btn_bal": "💰 余额",
        "btn_stat": "📊 状态",
        "btn_sup": "💬 客服",
        "btn_ref": "👥 推广返利 (1%)",
        "btn_top": "🏆 今日邀请榜",
        "btn_api": "🔑 API Docs & Key",
        "btn_lang": "🌐 语言 / Language",
        "btn_back": "⬅️ 返回",
        "btn_cancel": "⬅️ 取消",
        "btn_home": "🏠 主菜单",
        "shop_title": "🛍 <b>请选择商品:</b>",
        "product": (
            "🎁 <b>{title}</b>\n\n"
            "🟡 CDK Upgrade Gemini Pro + 5TB 3 month (Full) - NO NEED CARD\n"
            "⚠️ WARRANTY 3 DAY FOR CDK. NO WARRANTY AFTER ACTIVE.\n"
            "✅ FULL TYPE - 起购: <b>{min_qty} 件</b>\n\n"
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
        "m_send": "@send (CryptoBot)",
        "m_crypto": "加密货币地址",
        "m_balance": "机器人余额",
        "bal_ok": "✅ <b>订单 #{oid} 已创建！</b>\n已扣余额 <b>${total:.2f}</b>，请等待管理员确认。",
        "send_api_msg": "🤖 <b>@send 账单已生成</b>\n💵 金额: <b>${total:.2f} USDT</b>\n\n1. 点击下方按钮支付\n2. 支付后点击 <b>«检查付款»</b>。",
        "btn_open_send": "🤖 打开 @send 支付 (${total:.2f})",
        "btn_chk_paid": "🔄 检查付款",
        "inv_not_paid": "⏳ 暂未检测到付款，请完成支付后再次点击检查。",
        "inv_err": "❌ 创建 @send 账单失败，请改用加密货币地址或稍后重试。",
        "send_man_msg": "🤖 <b>通过 @send 支付</b>\n金额: <b>${total:.2f}</b>\n👉 {manual}\n\n付款后请在此发送支票链接或备注。",
        "crypto_msg": "💳 <b>转账至加密货币地址</b>\n金额: <b>${total:.2f}</b>\n\n<code>{addr}</code>\n\n转账后请发送 TXID (交易哈希)。",
        "ord_sent": "⏳ <b>订单 #{oid} 已提交审核！</b>\n数量: <b>{qty}</b> | 金额: <b>${total:.2f}</b>\n管理员确认后卡密将自动发送至此。",
        "dep_ask": "💳 <b>余额充值</b>\n请输入 USD 金额 (例如 <code>10</code>):",
        "err_amt": "❌ 请输入大于 0 的数字:",
        "dep_choose": "💵 充值金额: <b>${amt:.2f}</b>\n请选择支付方式:",
        "dep_sent": "⏳ 充值申请 #{did} (<b>${amt:.2f}</b>) 已提交审核。",
        "bal_info": "💰 <b>余额:</b> ${bal:.2f}\n🛍 <b>累计消费:</b> ${spent:.2f}\n🎁 <b>推广返利 (1%):</b> ${ref:.2f}",
        "stat_info": "📊 <b>状态</b>\n🟢 机器人: 在线\n📦 库存: <b>{stock}</b>\n📈 已售: <b>{sold}</b>",
        "sup_info": "💬 <b>客服:</b> {sup}",
        "ref_info": "👥 <b>推广返利 (1%)</b>\n🔗 https://t.me/{bot}?start={uid}\n👤 已邀请: <b>{cnt}</b>\n💰 返利收益: <b>${ref:.2f}</b>",
        "top_title": "🏆 <b>今日邀请榜</b>\n",
        "top_empty": "今日暂无邀请。",
        "api_info": "🔑 <b>API Docs & Key</b>\n请联系: {sup}",
        "lang_pick": "🌐 <b>选择语言 / Select language / अपनी भाषा चुनें:</b>",
        "lang_ok": "✅ 语言已切换为中文！",
        "ord_ok_user": "✅ <b>订单 #{oid} 已确认！</b>\n📦 {title}\n🔢 卡密数量: <b>{cnt}</b>\n\n",
        "in_file": "卡密在下方文件中 👇",
        "ord_no_user": "❌ <b>订单 #{oid} 已被拒绝。</b> 客服: {sup}",
        "dep_ok_user": "✅ 余额已充值 <b>+${amt:.2f}</b> (单号 #{did})。",
        "dep_no_user": "❌ 充值申请 #{did} 已被拒绝。",
        "ref_bonus": "🎉 <b>推广返利 (1%)！</b>\n订单 #{oid} 为您带来 <b>+${bonus:.2f}</b> 奖励！",
        "adm_title": "🛠 <b>管理后台</b>",
        "adm_pend": "⏳ 待审核订单",
        "adm_stats": "📊 数据统计",
        "adm_stock": "📦 修改库存",
        "adm_crypto": "💳 收款地址",
        "adm_send": "🤖 @send 设置",
        "adm_exp": "📄 导出卡密 (.txt)",
        "adm_no_pend": "✅ 暂无待审核订单。",
        "adm_done": "已处理！",
        "adm_ok_btn": "✅ 确认并发放卡密",
        "adm_no_btn": "❌ 拒绝",
    },
}


def tr(lang: str, key: str, **kw) -> str:
    pack = TEXTS.get(lang, TEXTS[DEFAULT_LANG])
    s = pack.get(key, TEXTS[DEFAULT_LANG][key])
    return s.format(**kw) if kw else s


def m_label(lang: str, code: str) -> str:
    return tr(lang, f"m_{code}") if code in ("send", "crypto", "balance") else code


# ================= DATABASE =================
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
        cols = {r[1] for r in c.execute("PRAGMA table_info(users)").fetchall()}
        if "ref_earned" not in cols:
            c.execute("ALTER TABLE users ADD COLUMN ref_earned REAL DEFAULT 0")
        if "lang" not in cols:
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
                order_id INTEGER, user_id INTEGER, created_at TEXT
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
                    "INSERT INTO issued_codes (code, order_id, user_id, created_at) VALUES (?, ?, ?, ?)",
                    (code, order_id, user_id, now),
                )
                codes.append(code)
            except sqlite3.IntegrityError:
                continue
        conn.commit()
    with open(CODES_LOG_FILE, "a", encoding="utf-8") as f:
        for c in codes:
            f.write(f"{now} | order #{order_id} | user={user_id} | {c}\n")
    return codes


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
                    url = res.get("bot_invoice_url") or res.get("pay_url")
                    return int(res["invoice_id"]), url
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


# ================= FSM STATES =================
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


# ================= UI BUILDERS =================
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
        [InlineKeyboardButton(text=tr(lang, "btn_shop"), callback_data="shop"), InlineKeyboardButton(text=tr(lang, "btn_web"), url=WEB_SHOP_URL)],
        [InlineKeyboardButton(text=tr(lang, "btn_dep"), callback_data="deposit"), InlineKeyboardButton(text=tr(lang, "btn_bal"), callback_data="balance")],
        [InlineKeyboardButton(text=tr(lang, "btn_stat"), callback_data="status"), InlineKeyboardButton(text=tr(lang, "btn_sup"), callback_data="support")],
        [InlineKeyboardButton(text=tr(lang, "btn_ref"), callback_data="referral"), InlineKeyboardButton(text=tr(lang, "btn_top"), callback_data="top_ref")],
        [InlineKeyboardButton(text=tr(lang, "btn_api"), callback_data="api_docs")],
        [InlineKeyboardButton(text=tr(lang, "btn_lang"), callback_data="lang")],
    ])


# ================= USER HANDLERS =================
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


# ---------- BUY FLOW ----------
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
        await notify_admins_order(bot, oid, cb.from_user, qty, total, "balance", "Paid from balance")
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
    if method == "send":
        txt = tr(lang, "send_man_msg", total=total, manual=html.escape(db_get("send_manual")))
    else:
        txt = tr(lang, "crypto_msg", total=total, addr=html.escape(db_get("crypto_addr")))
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
    status = await send_check_invoice(inv_id)
    if status != "paid":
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
    uname = f"@{user.username}" if user.username else "no_username"
    safe_proof = html.escape(proof)
    for aid in ADMIN_IDS:
        al = db_lang(aid)
        txt = (
            f"🔔 <b>NEW ORDER #{oid}</b>\n\n"
            f"👤 {html.escape(uname)} (ID: <code>{user.id}</code>)\n"
            f"📦 {ITEM_TITLE}\n"
            f"🔢 Qty: <b>{qty}</b> | 💵 <b>${total:.2f}</b>\n"
            f"💳 {m_label(al, method)}\n"
            f"📝 Proof: <code>{safe_proof}</code>"
        )
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=tr(al, "adm_ok_btn"), callback_data=f"a_ok_o:{oid}")],
            [InlineKeyboardButton(text=tr(al, "adm_no_btn"), callback_data=f"a_no_o:{oid}")],
        ])
        try:
            await bot.send_message(aid, txt, reply_markup=kb)
        except Exception as e:
            logging.error(f"Admin notify error: {e}")


# ---------- DEPOSIT FLOW ----------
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
    if method == "send":
        txt = tr(lang, "send_man_msg", total=amt, manual=html.escape(db_get("send_manual")))
    else:
        txt = tr(lang, "crypto_msg", total=amt, addr=html.escape(db_get("crypto_addr")))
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
    uname = f"@{user.username}" if user.username else "no_username"
    safe_proof = html.escape(proof)
    for aid in ADMIN_IDS:
        al = db_lang(aid)
        txt = f"💰 <b>NEW DEPOSIT #{did}</b>\n\n👤 {html.escape(uname)} (ID: <code>{user.id}</code>)\n💵 <b>${amt:.2f}</b> | {m_label(al, method)}\n📝 <code>{safe_proof}</code>"
        kb = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="✅ Credit", callback_data=f"a_ok_d:{did}"),
            InlineKeyboardButton(text="❌ Reject", callback_data=f"a_no_d:{did}"),
        ]])
        try:
            await bot.send_message(aid, txt, reply_markup=kb)
        except Exception:
            pass


# ---------- INFO & LANGUAGE ----------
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
        tr(lang, "sup_info", sup=SUPPORT_CONTACT),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=tr(lang, "btn_back"), callback_data="main_menu")]]),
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


@router.callback_query(F.data == "api_docs")
async def cb_api(cb: CallbackQuery):
    lang = db_lang(cb.from_user.id)
    await cb.message.edit_text(
        tr(lang, "api_info", sup=SUPPORT_CONTACT),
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


# ================= ADMIN PANEL (ID: 8273629569) =================
def is_admin(uid: int) -> bool:
    return uid in ADMIN_IDS


def admin_kb(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=tr(lang, "adm_pend"), callback_data="a_pend")],
        [InlineKeyboardButton(text=tr(lang, "adm_crypto"), callback_data="a_crypto"), InlineKeyboardButton(text=tr(lang, "adm_send"), callback_data="a_send")],
        [InlineKeyboardButton(text=tr(lang, "adm_stock"), callback_data="a_stock"), InlineKeyboardButton(text=tr(lang, "adm_stats"), callback_data="a_stats")],
        [InlineKeyboardButton(text=tr(lang, "adm_exp"), callback_data="a_exp")],
    ])


def send_settings_view() -> tuple[str, InlineKeyboardMarkup]:
    token = db_get("send_token").strip()
    manual = html.escape(db_get("send_manual"))
    mode = f"🟢 Crypto Pay API (<code>{html.escape(token[:10])}...</code>)" if token else "🟡 Manual Mode"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔑 Set Crypto Pay API Token", callback_data="a_send_tok")],
        [InlineKeyboardButton(text="🗑 Clear API Token (use manual)", callback_data="a_send_clr")],
        [InlineKeyboardButton(text="📝 Set Manual @send Text", callback_data="a_send_man")],
        [InlineKeyboardButton(text="⬅️ Back", callback_data="a_menu")],
    ])
    text = (
        f"🤖 <b>@send (CryptoBot) Settings</b>\n\n"
        f"Mode: {mode}\n"
        f"Manual text: <code>{manual}</code>\n\n"
        f"Get API Token in @send → Crypto Pay → Create App."
    )
    return text, kb


@router.message(Command("admin"))
async def cmd_admin(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    await state.clear()
    lang = db_lang(message.from_user.id)
    await message.answer(tr(lang, "adm_title"), reply_markup=admin_kb(lang))


@router.callback_query(F.data == "a_menu")
async def cb_a_menu(cb: CallbackQuery, state: FSMContext):
    if not is_admin(cb.from_user.id):
        return
    await state.clear()
    lang = db_lang(cb.from_user.id)
    await cb.message.edit_text(tr(lang, "adm_title"), reply_markup=admin_kb(lang))
    await cb.answer()


# --- ADMIN: BIND CRYPTO ADDRESSES ---
@router.callback_query(F.data == "a_crypto")
async def cb_a_crypto(cb: CallbackQuery, state: FSMContext):
    if not is_admin(cb.from_user.id):
        return
    await state.set_state(AdminState.crypto_addr)
    cur = html.escape(db_get("crypto_addr"))
    await cb.message.edit_text(
        f"💳 <b>Current Crypto Addresses:</b>\n\n<code>{cur}</code>\n\n"
        f"✏️ Send new addresses text in one message (e.g. USDT TRC20 / TON / BEP20):",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Back", callback_data="a_menu")]]),
    )
    await cb.answer()


@router.message(AdminState.crypto_addr)
async def msg_a_crypto(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    val = (message.text or "").strip()
    if not val:
        return
    db_set("crypto_addr", val)
    await state.clear()
    lang = db_lang(message.from_user.id)
    await message.answer(f"✅ <b>Crypto addresses updated!</b>\n\n<code>{html.escape(val)}</code>", reply_markup=admin_kb(lang))


# --- ADMIN: BIND @send (API TOKEN OR MANUAL) ---
@router.callback_query(F.data == "a_send")
async def cb_a_send(cb: CallbackQuery, state: FSMContext):
    if not is_admin(cb.from_user.id):
        return
    await state.clear()
    text, kb = send_settings_view()
    await cb.message.edit_text(text, reply_markup=kb, disable_web_page_preview=True)
    await cb.answer()


@router.callback_query(F.data == "a_send_tok")
async def cb_a_send_tok(cb: CallbackQuery, state: FSMContext):
    if not is_admin(cb.from_user.id):
        return
    await state.set_state(AdminState.send_token)
    await cb.message.edit_text(
        "🔑 Send your <b>Crypto Pay API Token</b> from @send:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Back", callback_data="a_send")]]),
    )
    await cb.answer()


@router.message(AdminState.send_token)
async def msg_a_send_tok(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    tok = (message.text or "").strip()
    db_set("send_token", tok)
    await state.clear()
    await message.answer("✅ <b>@send Crypto Pay API Token saved!</b>", reply_markup=admin_kb(db_lang(message.from_user.id)))


@router.callback_query(F.data == "a_send_clr")
async def cb_a_send_clr(cb: CallbackQuery, state: FSMContext):
    if not is_admin(cb.from_user.id):
        return
    await state.clear()
    db_set("send_token", "")
    text, kb = send_settings_view()
    await cb.message.edit_text(text, reply_markup=kb, disable_web_page_preview=True)
    await cb.answer("API Token cleared! Manual mode active.", show_alert=True)


@router.callback_query(F.data == "a_send_man")
async def cb_a_send_man(cb: CallbackQuery, state: FSMContext):
    if not is_admin(cb.from_user.id):
        return
    await state.set_state(AdminState.send_manual)
    await cb.message.edit_text(
        "📝 Send manual @send details (username or link):",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Back", callback_data="a_send")]]),
    )
    await cb.answer()


@router.message(AdminState.send_manual)
async def msg_a_send_man(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    db_set("send_manual", (message.text or "").strip())
    await state.clear()
    await message.answer("✅ <b>Manual @send details saved!</b>", reply_markup=admin_kb(db_lang(message.from_user.id)))


# --- ADMIN: ORDERS / DEPOSITS / STOCK / STATS / EXPORT ---
@router.callback_query(F.data == "a_pend")
async def cb_a_pend(cb: CallbackQuery):
    if not is_admin(cb.from_user.id):
        return
    lang = db_lang(cb.from_user.id)
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        orders = conn.execute("SELECT * FROM orders WHERE status = 'pending' ORDER BY id DESC LIMIT 10").fetchall()
    if not orders:
        await cb.message.edit_text(
            tr(lang, "adm_no_pend"),
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Back", callback_data="a_menu")]]),
        )
        await cb.answer()
        return
    lines, btns = ["⏳ <b>Pending Orders:</b>\n"], []
    for o in orders:
        lines.append(f"• <b>#{o['id']}</b> | <code>{o['user_id']}</code> | {o['qty']} pcs (${o['amount']:.2f}) | <code>{html.escape(o['payment_proof'])}</code>")
        btns.append([
            InlineKeyboardButton(text=f"✅ #{o['id']}", callback_data=f"a_ok_o:{o['id']}"),
            InlineKeyboardButton(text=f"❌ #{o['id']}", callback_data=f"a_no_o:{o['id']}"),
        ])
    btns.append([InlineKeyboardButton(text="⬅️ Back", callback_data="a_menu")])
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
            await cb.answer(tr(db_lang(cb.from_user.id), "adm_done"), show_alert=True)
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
        hdr = tr(bl, "ord_ok_user", oid=oid, title=ITEM_TITLE, cnt=len(codes))
        await bot.send_message(o["user_id"], f"{hdr}<pre>{ctext}</pre>" if len(codes) <= 80 else f"{hdr}{tr(bl, 'in_file')}")
        await bot.send_document(o["user_id"], BufferedInputFile(ctext.encode(), filename=f"codes_order_{oid}.txt"), caption=f"📄 Order #{oid}")
    except Exception as e:
        logging.error(f"Send codes error: {e}")

    if ref_id and ref_bonus > 0:
        try:
            await bot.send_message(ref_id, tr(db_lang(ref_id), "ref_bonus", oid=oid, bonus=ref_bonus))
        except Exception:
            pass

    extra = f"\n🎁 1% bonus to <code>{ref_id}</code>: <b>${ref_bonus:.2f}</b>" if ref_id and ref_bonus > 0 else ""
    await cb.message.edit_text(f"✅ <b>Order #{oid} approved!</b>\nSent <b>{len(codes)} codes</b> to <code>{o['user_id']}</code>.{extra}")
    await cb.answer("Done!")


@router.callback_query(F.data.startswith("a_no_o:"))
async def cb_a_no_ord(cb: CallbackQuery, bot: Bot):
    if not is_admin(cb.from_user.id):
        return
    oid = int(cb.data.split(":")[1])
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        o = conn.execute("SELECT * FROM orders WHERE id = ?", (oid,)).fetchone()
        if not o or o["status"] != "pending":
            await cb.answer("Already processed!", show_alert=True)
            return
        conn.execute("UPDATE orders SET status = 'rejected' WHERE id = ?", (oid,))
        if o["pay_method"] == "balance":
            conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (o["amount"], o["user_id"]))
        conn.commit()
    try:
        await bot.send_message(o["user_id"], tr(db_lang(o["user_id"]), "ord_no_user", oid=oid, sup=SUPPORT_CONTACT))
    except Exception:
        pass
    await cb.message.edit_text(f"❌ Order #{oid} rejected.")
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
            await cb.answer("Already processed!", show_alert=True)
            return
        conn.execute("UPDATE deposits SET status = 'approved' WHERE id = ?", (did,))
        conn.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (d["amount"], d["user_id"]))
        conn.commit()
    try:
        await bot.send_message(d["user_id"], tr(db_lang(d["user_id"]), "dep_ok_user", amt=d["amount"], did=did))
    except Exception:
        pass
    await cb.message.edit_text(f"✅ Deposit #{did} (${d['amount']:.2f}) credited.")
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
            await cb.answer("Already processed!", show_alert=True)
            return
        conn.execute("UPDATE deposits SET status = 'rejected' WHERE id = ?", (did,))
        conn.commit()
    try:
        await bot.send_message(d["user_id"], tr(db_lang(d["user_id"]), "dep_no_user", did=did))
    except Exception:
        pass
    await cb.message.edit_text(f"❌ Deposit #{did} rejected.")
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
    await cb.message.edit_text(
        f"📊 <b>Statistics</b>\n\n👥 Users: <b>{u}</b>\n⏳ Pending: <b>{p}</b>\n🔑 Codes: <b>{c}</b>\n"
        f"💵 Revenue: <b>${rev:.2f}</b>\n🎁 1% Ref paid: <b>${ref:.2f}</b>\n"
        f"📦 Stock: <b>{db_get_int('stock')}</b> | 📈 Sold: <b>{db_get_int('sold')}</b>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Back", callback_data="a_menu")]]),
    )
    await cb.answer()


@router.callback_query(F.data == "a_stock")
async def cb_a_stock(cb: CallbackQuery, state: FSMContext):
    if not is_admin(cb.from_user.id):
        return
    await state.set_state(AdminState.stock)
    await cb.message.edit_text(
        f"📦 Current Stock: <b>{db_get_int('stock')}</b>\nSend new stock integer:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Back", callback_data="a_menu")]]),
    )
    await cb.answer()


@router.message(AdminState.stock)
async def msg_a_stock(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    if not (message.text or "").strip().isdigit():
        await message.answer("❌ Send an integer:")
        return
    db_set("stock", message.text.strip())
    await state.clear()
    await message.answer(f"✅ Stock updated: <b>{message.text.strip()}</b>", reply_markup=admin_kb(db_lang(message.from_user.id)))


@router.callback_query(F.data == "a_exp")
async def cb_a_exp(cb: CallbackQuery):
    if not is_admin(cb.from_user.id):
        return
    with sqlite3.connect(DB_FILE) as conn:
        rows = conn.execute("SELECT created_at, order_id, user_id, code FROM issued_codes ORDER BY id DESC").fetchall()
    if not rows:
        await cb.answer("No codes yet.", show_alert=True)
        return
    txt = "\n".join(f"{r[0]} | order #{r[1]} | user={r[2]} | {r[3]}" for r in rows)
    await cb.message.answer_document(BufferedInputFile(txt.encode(), filename="all_issued_codes.txt"), caption=f"📄 Total: {len(rows)}")
    await cb.answer()


# ================= RENDER HEALTH SERVER & RUN =================
async def start_health_server():
    app = web.Application()
    app.router.add_get("/", lambda _: web.Response(text="OK"))
    app.router.add_get("/health", lambda _: web.Response(text="OK"))
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.getenv("PORT", "10000"))
    await web.TCPSite(runner, "0.0.0.0", port).start()


async def main():
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN is not set!")
    init_db()
    await start_health_server()
    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    await bot.delete_webhook(drop_pending_updates=True)
    dp = Dispatcher()
    dp.include_router(router)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
