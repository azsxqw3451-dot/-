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

from aiohttp import ClientSession, ClientTimeout, web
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

# ================= НАСТРОЙКИ =================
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

SITE_URL = (
    os.getenv("SITE_URL")
    or os.getenv("RENDER_EXTERNAL_URL")
    or "https://example.com"
).rstrip("/")
SUPPORT_CONTACT = os.getenv("SUPPORT_CONTACT", "@your_support")

ITEM_TITLE = "Gemini Pro · 3 Months Access Key"
ITEM_PRICE = 0.50
DEFAULT_MIN_QTY = 20
DEFAULT_STOCK = 2643 * 8
RESTOCK_THRESHOLD = 8000
RESTOCK_TARGET = 2643 * 8
DEFAULT_SOLD = 0
REFERRAL_PERCENT = 0.01
DEFAULT_LANG = "en"                # ← АНГЛИЙСКИЙ по умолчанию

CODE_PREFIX = "G3-"
CODE_RANDOM_LEN = 24
CODE_EXAMPLE = "G3-ypGD4EJ4ZsyohrdHap8PoQhk"
CODES_LOG_FILE = "issued_codes.txt"
DB_FILE = "bot.db"

SLA_MIN_HOURS = 30
SLA_MAX_HOURS = 37
STEP_HOURS = 2

DEFAULT_CRYPTO_ADDR = os.getenv(
    "CRYPTO_ADDRESSES",
    "USDT (TRC20): TYourTRC20AddressHere123456789\n"
    "USDT (TON): UQYourTonAddressHere123456789\n"
    "USDT (BEP20): 0xYourBEP20AddressHere123456789",
)
DEFAULT_SEND_MANUAL = os.getenv("SEND_MANUAL", "@your_send_username | https://t.me/send")
CRYPTO_PAY_API = "https://pay.crypt.bot/api"
# =============================================

logging.basicConfig(level=logging.INFO)
router = Router()
ADMIN_SESSIONS: set[str] = set()
BOT_INSTANCE: Bot | None = None

METHOD_RU = {
    "send": "@send (CryptoBot)",
    "crypto": "Крипто-перевод",
    "balance": "Баланс бота",
}

# ================= ЛОКАЛИЗАЦИЯ КЛИЕНТОВ (EN / HI / ZH) =================
TEXTS = {
    "hi": {
        "home": (
            "✦ <b>G3 Key Hub</b>\n\n"
            "एक्सेस कुंजियाँ — तेज़ सत्यापन और खरीद के बाद व्यक्तिगत एक्टिवेशन लिंक।\n\n"
            "• कीमत: <b>${price:.2f} / कुंजी</b> (न्यूनतम {min_qty} पीस)\n"
            "• बैलेंस: <b>${bal:.2f}</b>\n"
            "• उपलब्ध स्टॉक: <b>{stock}</b>\n\n"
            "नीचे से विकल्प चुनें:"
        ),
        "b_buy": "✦ कुंजियाँ खरीदें ({min_qty}+ · ${price:.2f})",
        "b_portal": "↗ एक्टिवेशन पोर्टल खोलें",
        "b_wallet": "💼 वॉलेट",
        "b_topup": "➕ टॉप-अप",
        "b_ref": "🎁 पार्टनर 1%",
        "b_sup": "💬 सहायता",
        "b_lang": "🌐 हिन्दी · 中文 · EN",
        "b_back": "← वापस",
        "b_cancel": "✕ रद्द करें",
        "b_home": "⌂ मुख्य मेनू",
        "card": (
            "<b>{title}</b>\n\n"
            "• 3 महीने का एक्सेस पैकेज\n"
            "• भुगतान की पुष्टि के बाद आपको व्यक्तिगत <code>G3-...</code> कुंजियाँ और एक्टिवेशन पोर्टल का लिंक मिलता है\n"
            "• अनुमानित प्रोसेसिंग समय: 30–37 घंटे\n\n"
            "💵 <b>दर:</b> ${price:.2f} प्रति पीस\n"
            "📦 <b>न्यूनतम मात्रा:</b> {min_qty} पीस (${min_total:.2f})\n"
            "📊 <b>स्टॉक:</b> {stock} उपलब्ध"
        ),
        "b_checkout": "आगे बढ़ें — मात्रा चुनें →",
        "no_stock": "पर्याप्त स्टॉक उपलब्ध नहीं है।",
        "ask_qty": (
            "<b>मात्रा दर्ज करें</b>\n\n"
            "दर: <b>${price:.2f}</b> | स्टॉक: <b>{stock}</b>\n"
            "न्यूनतम <b>{min_qty}</b> या अधिक संख्या लिखें:"
        ),
        "err_int": "कृपया एक पूर्ण संख्या दर्ज करें ({min_qty} या अधिक):",
        "err_min": "न्यूनतम खरीद <b>{min_qty} पीस</b> है। पुनः प्रयास करें:",
        "err_max": "केवल <b>{stock} पीस</b> स्टॉक में हैं। कम संख्या दर्ज करें:",
        "confirm": (
            "<b>खरीद विवरण</b>\n\n"
            "• आइटम: {title}\n"
            "• मात्रा: <b>{qty} पीस</b>\n"
            "• कुल राशि: <b>${total:.2f}</b>\n\n"
            "भुगतान का तरीका चुनें:"
        ),
        "b_send": "🤖 @send (CryptoBot)",
        "b_crypto": "💳 क्रिप्टो एड्रेस",
        "b_bal_pay": "💼 बैलेंस से भुगतान (${bal:.2f})",
        "expired": "सेशन समाप्त हो गया, कृपया फिर से शुरू करें।",
        "low_bal": "आपके बैलेंस में पर्याप्त राशि नहीं है।",
        "bal_ok": (
            "✅ <b>अनुरोध सबमिट हो गया</b>\n\n"
            "आपके बैलेंस से <b>${total:.2f}</b> काटे गए हैं।\n"
            "ऑपरेटर की पुष्टि के तुरंत बाद आपकी कुंजियाँ और एक्टिवेशन लिंक इस चैट में आएंगे।"
        ),
        "send_api": (
            "🤖 <b>@send इनवॉइस तैयार है</b>\n\n"
            "देय राशि: <b>${total:.2f} USDT</b>\n"
            "1. नीचे बटन से भुगतान पूरा करें\n"
            "2. फिर <b>«भुगतान जांचें»</b> पर क्लिक करें।"
        ),
        "b_open_send": "🤖 @send में भुगतान करें (${total:.2f})",
        "b_chk_send": "🔄 भुगतान जांचें",
        "not_paid": "भुगतान अभी प्राप्त नहीं हुआ है। भुगतान पूरा करके पुनः जांचें।",
        "inv_err": "@send इनवॉइस नहीं बन सका। कृपया क्रिप्टो एड्रेस का उपयोग करें।",
        "send_man": (
            "🤖 <b>@send के माध्यम से भुगतान</b>\n\n"
            "राशि: <b>${total:.2f}</b>\n"
            "विवरण: {manual}\n\n"
            "भुगतान के बाद चेक लिंक या नोट यहाँ भेजें:"
        ),
        "crypto_pay": (
            "💳 <b>क्रिप्टो ट्रांसफर</b>\n\n"
            "ठीक <b>${total:.2f}</b> नीचे दिए एड्रेस पर भेजें:\n\n"
            "<code>{addr}</code>\n\n"
            "ट्रांसफर के बाद TXID यहाँ भेजें:"
        ),
        "sent_rev": (
            "⏳ <b>सत्यापन के लिए भेजा गया</b>\n\n"
            "मात्रा: <b>{qty} पीस</b> · राशि: <b>${total:.2f}</b>\n"
            "भुगतान की पुष्टि होते ही आपकी <code>G3-</code> कुंजियाँ और पोर्टल लिंक इसी चैट में मिलेंगे।"
        ),
        "dep_ask": "➕ <b>वॉलेट टॉप-अप</b>\n\nUSD में राशि दर्ज करें (जैसे <code>10</code> या <code>25.5</code>):",
        "err_amt": "कृपया 0 से अधिक सही संख्या दर्ज करें:",
        "dep_pick": "टॉप-अप राशि: <b>${amt:.2f}</b>\nभुगतान तरीका चुनें:",
        "dep_rev": "⏳ <b>${amt:.2f}</b> का टॉप-अप अनुरोध सत्यापन के लिए भेजा गया है।",
        "wallet": (
            "💼 <b>आपका वॉलेट</b>\n\n"
            "• उपलब्ध बैलेंस: <b>${bal:.2f}</b>\n"
            "• कुल खर्च: <b>${spent:.2f}</b>\n"
            "• पार्टनर आय (1%): <b>${ref:.2f}</b>"
        ),
        "ref_info": (
            "🎁 <b>पार्टनर प्रोग्राम — 1%</b>\n\n"
            "अपने लिंक से आमंत्रित हर उपयोगकर्ता की कन्फर्म खरीद पर <b>1%</b> सीधे आपके वॉलेट में जुड़ता है।\n\n"
            "🔗 लिंक:\nhttps://t.me/{bot}?start={uid}\n\n"
            "• आमंत्रित उपयोगकर्ता: <b>{cnt}</b>\n"
            "• कुल कमाई: <b>${ref:.2f}</b>"
        ),
        "sup_info": "💬 <b>सहायता केंद्र</b>\n\nसीधा संपर्क: {sup}",
        "lang_pick": "🌐 <b>भाषा चुनें / Select language / 选择语言:</b>",
        "lang_ok": "भाषा बदलकर हिन्दी कर दी गई है।",
        "ord_ok": (
            "✅ <b>भुगतान की पुष्टि हो गई!</b>\n\n"
            "• उत्पाद: {title}\n"
            "• जारी कुंजियाँ: <b>{cnt} पीस</b>\n"
            "• एक्टिवेशन पोर्टल: {site}\n\n"
        ),
        "in_file": "आपकी सभी कुंजियाँ नीचे दी गई फ़ाइल में संलग्न हैं 👇",
        "ord_no": "❌ <b>आपका अनुरोध अस्वीकृत कर दिया गया।</b>\nसहायता के लिए संपर्क करें: {sup}",
        "dep_ok": "✅ आपके वॉलेट में <b>+${amt:.2f}</b> जोड़ दिए गए हैं।",
        "dep_no": "❌ आपका टॉप-अप अनुरोध अस्वीकृत किया गया है।",
        "ref_bonus": "🎁 <b>पार्टनर बोनस (1%)</b>\nआपके आमंत्रित उपयोगकर्ता की खरीद से <b>+${bonus:.2f}</b> आपके वॉलेट में जोड़े गए हैं।",
    },
    "en": {
        "home": (
            "✦ <b>G3 Key Hub</b>\n\n"
            "Access keys with fast verification and private portal link issued upon purchase.\n\n"
            "• Rate: <b>${price:.2f} / key</b> (min {min_qty} pcs)\n"
            "• Wallet: <b>${bal:.2f}</b>\n"
            "• Available stock: <b>{stock}</b>\n\n"
            "Select an action below:"
        ),
        "b_buy": "✦ Buy Keys ({min_qty}+ · ${price:.2f})",
        "b_portal": "↗ Open Activation Portal",
        "b_wallet": "💼 Wallet",
        "b_topup": "➕ Top Up",
        "b_ref": "🎁 Partner 1%",
        "b_sup": "💬 Support",
        "b_lang": "🌐 हिन्दी · 中文 · EN",
        "b_back": "← Back",
        "b_cancel": "✕ Cancel",
        "b_home": "⌂ Main Menu",
        "card": (
            "<b>{title}</b>\n\n"
            "• 3-month access package\n"
            "• Receive unique <code>G3-...</code> claim keys and the activation portal link right after approval\n"
            "• Estimated processing time: 30–37 hours\n\n"
            "💵 <b>Rate:</b> ${price:.2f} per key\n"
            "📦 <b>Minimum batch:</b> {min_qty} pcs (${min_total:.2f})\n"
            "📊 <b>In stock:</b> {stock} pcs"
        ),
        "b_checkout": "Continue — Choose Quantity →",
        "no_stock": "Not enough stock right now.",
        "ask_qty": (
            "<b>Enter quantity</b>\n\n"
            "Rate: <b>${price:.2f}</b> | In stock: <b>{stock}</b>\n"
            "Type a whole number (<b>{min_qty}</b> or more):"
        ),
        "err_int": "Enter a valid whole number ({min_qty}+):",
        "err_min": "Minimum batch is <b>{min_qty} pcs</b>. Try again:",
        "err_max": "Only <b>{stock} pcs</b> currently in stock. Enter a smaller number:",
        "confirm": (
            "<b>Purchase Summary</b>\n\n"
            "• Item: {title}\n"
            "• Quantity: <b>{qty} pcs</b>\n"
            "• Total due: <b>${total:.2f}</b>\n\n"
            "Choose your payment method:"
        ),
        "b_send": "🤖 @send (CryptoBot)",
        "b_crypto": "💳 Crypto Transfer",
        "b_bal_pay": "💼 Pay from Wallet (${bal:.2f})",
        "expired": "Session expired. Please start again.",
        "low_bal": "Insufficient wallet balance.",
        "bal_ok": (
            "✅ <b>Request submitted</b>\n\n"
            "<b>${total:.2f}</b> was deducted from your wallet.\n"
            "Your keys and activation portal link will be delivered here once confirmed."
        ),
        "send_api": (
            "🤖 <b>@send Invoice Ready</b>\n\n"
            "Amount due: <b>${total:.2f} USDT</b>\n"
            "1. Complete payment using the button below\n"
            "2. Press <b>«Verify Payment»</b>."
        ),
        "b_open_send": "🤖 Pay via @send (${total:.2f})",
        "b_chk_send": "🔄 Verify Payment",
        "not_paid": "Payment not detected yet. Complete the transfer and check again.",
        "inv_err": "Unable to generate @send invoice. Please use Crypto Transfer.",
        "send_man": (
            "🤖 <b>Pay via @send</b>\n\n"
            "Amount: <b>${total:.2f}</b>\n"
            "Details: {manual}\n\n"
            "After sending, reply here with the check link or note:"
        ),
        "crypto_pay": (
            "💳 <b>Crypto Transfer</b>\n\n"
            "Transfer exactly <b>${total:.2f}</b> to one of the addresses:\n\n"
            "<code>{addr}</code>\n\n"
            "Reply here with your TXID after sending:"
        ),
        "sent_rev": (
            "⏳ <b>Submitted for verification</b>\n\n"
            "Quantity: <b>{qty} pcs</b> · Total: <b>${total:.2f}</b>\n"
            "Your <code>G3-</code> keys and activation portal link will arrive here as soon as payment is verified."
        ),
        "dep_ask": "➕ <b>Wallet Top Up</b>\n\nEnter amount in USD (e.g. <code>10</code> or <code>25.5</code>):",
        "err_amt": "Enter a valid amount greater than 0:",
        "dep_pick": "Top-up amount: <b>${amt:.2f}</b>\nChoose payment method:",
        "dep_rev": "⏳ Your <b>${amt:.2f}</b> top-up request has been sent for verification.",
        "wallet": (
            "💼 <b>Your Wallet</b>\n\n"
            "• Available balance: <b>${bal:.2f}</b>\n"
            "• Total spent: <b>${spent:.2f}</b>\n"
            "• Partner earnings (1%): <b>${ref:.2f}</b>"
        ),
        "ref_info": (
            "🎁 <b>Partner Program — 1%</b>\n\n"
            "Earn <b>1%</b> directly to your wallet from every confirmed purchase made by users you invite.\n\n"
            "🔗 Your link:\nhttps://t.me/{bot}?start={uid}\n\n"
            "• Invited users: <b>{cnt}</b>\n"
            "• Total earned: <b>${ref:.2f}</b>"
        ),
        "sup_info": "💬 <b>Support Center</b>\n\nDirect contact: {sup}",
        "lang_pick": "🌐 <b>Select language / अपनी भाषा चुनें / 选择语言:</b>",
        "lang_ok": "Language switched to English.",
        "ord_ok": (
            "✅ <b>Payment verified!</b>\n\n"
            "• Item: {title}\n"
            "• Keys issued: <b>{cnt} pcs</b>\n"
            "• Activation portal: {site}\n\n"
        ),
        "in_file": "Your keys are attached in the file below 👇",
        "ord_no": "❌ <b>Your request was declined.</b>\nContact support if needed: {sup}",
        "dep_ok": "✅ <b>+${amt:.2f}</b> has been credited to your wallet.",
        "dep_no": "❌ Your top-up request was declined.",
        "ref_bonus": "🎁 <b>Partner Reward (1%)</b>\n<b>+${bonus:.2f}</b> has been credited to your wallet from a referral purchase.",
    },
    "zh": {
        "home": (
            "✦ <b>G3 Key Hub</b>\n\n"
            "访问密钥 — 快速核验，购买确认后自动下发激活门户链接。\n\n"
            "• 单价: <b>${price:.2f} / 个</b> (最低 {min_qty} 件起)\n"
            "• 钱包余额: <b>${bal:.2f}</b>\n"
            "• 当前库存: <b>{stock}</b>\n\n"
            "请选择下方操作："
        ),
        "b_buy": "✦ 购买密钥 ({min_qty}件起 · ${price:.2f})",
        "b_portal": "↗ 打开激活门户",
        "b_wallet": "💼 钱包",
        "b_topup": "➕ 充值",
        "b_ref": "🎁 推广 1%",
        "b_sup": "💬 客服",
        "b_lang": "🌐 हिन्दी · 中文 · EN",
        "b_back": "← 返回",
        "b_cancel": "✕ 取消",
        "b_home": "⌂ 主菜单",
        "card": (
            "<b>{title}</b>\n\n"
            "• 3个月访问权限套装\n"
            "• 收款确认后立即发放独立 <code>G3-...</code> 密钥及激活门户链接\n"
            "• 预计处理时间：30–37 小时\n\n"
            "💵 <b>单价:</b> ${price:.2f} / 件\n"
            "📦 <b>最低起购:</b> {min_qty} 件 (${min_total:.2f})\n"
            "📊 <b>可用库存:</b> {stock} 件"
        ),
        "b_checkout": "继续 — 输入购买数量 →",
        "no_stock": "当前库存不足。",
        "ask_qty": (
            "<b>输入购买数量</b>\n\n"
            "单价: <b>${price:.2f}</b> | 库存: <b>{stock}</b>\n"
            "请输入整数 (最低 <b>{min_qty}</b>)："
        ),
        "err_int": "请输入有效整数 ({min_qty} 或以上)：",
        "err_min": "最低起购数量为 <b>{min_qty} 件</b>，请重新输入：",
        "err_max": "当前库存仅剩 <b>{stock} 件</b>，请输入更小的数量：",
        "confirm": (
            "<b>购买详情</b>\n\n"
            "• 商品: {title}\n"
            "• 数量: <b>{qty} 件</b>\n"
            "• 应付总额: <b>${total:.2f}</b>\n\n"
            "请选择支付方式："
        ),
        "b_send": "🤖 @send (CryptoBot)",
        "b_crypto": "💳 加密货币转账",
        "b_bal_pay": "💼 余额支付 (${bal:.2f})",
        "expired": "会话已过期，请重新操作。",
        "low_bal": "钱包余额不足。",
        "bal_ok": (
            "✅ <b>申请已提交</b>\n\n"
            "已从您的钱包扣除 <b>${total:.2f}</b>。\n"
            "管理员核实后，密钥和激活链接将发送至本聊天窗口。"
        ),
        "send_api": (
            "🤖 <b>@send 账单已创建</b>\n\n"
            "应付金额: <b>${total:.2f} USDT</b>\n"
            "1. 点击下方按钮完成支付\n"
            "2. 返回后点击 <b>«检查付款»</b>。"
        ),
        "b_open_send": "🤖 打开 @send 支付 (${total:.2f})",
        "b_chk_send": "🔄 检查付款",
        "not_paid": "暂未检测到付款，请完成转账后再次检查。",
        "inv_err": "无法创建 @send 账单，请改用加密货币转账。",
        "send_man": (
            "🤖 <b>通过 @send 支付</b>\n\n"
            "金额: <b>${total:.2f}</b>\n"
            "收款信息: {manual}\n\n"
            "付款后请在此发送支票链接或备注："
        ),
        "crypto_pay": (
            "💳 <b>加密货币转账</b>\n\n"
            "请向以下地址转账 <b>${total:.2f}</b>：\n\n"
            "<code>{addr}</code>\n\n"
            "完成后请在此发送 TXID："
        ),
        "sent_rev": (
            "⏳ <b>已提交核验</b>\n\n"
            "数量: <b>{qty} 件</b> · 金额: <b>${total:.2f}</b>\n"
            "确认收款后，<code>G3-</code> 密钥和激活门户链接将自动发送至此。"
        ),
        "dep_ask": "➕ <b>钱包充值</b>\n\n请输入 USD 金额 (例如 <code>10</code> 或 <code>25.5</code>)：",
        "err_amt": "请输入大于 0 的有效金额：",
        "dep_pick": "充值金额: <b>${amt:.2f}</b>\n请选择支付方式：",
        "dep_rev": "⏳ <b>${amt:.2f}</b> 的充值申请已提交审核。",
        "wallet": (
            "💼 <b>我的钱包</b>\n\n"
            "• 可用余额: <b>${bal:.2f}</b>\n"
            "• 累计消费: <b>${spent:.2f}</b>\n"
            "• 推广收益 (1%): <b>${ref:.2f}</b>"
        ),
        "ref_info": (
            "🎁 <b>推广返利计划 — 1%</b>\n\n"
            "受邀用户每完成一笔已确认购买，您将自动获得 <b>1%</b> 余额奖励。\n\n"
            "🔗 专属链接：\nhttps://t.me/{bot}?start={uid}\n\n"
            "• 已邀请人数: <b>{cnt}</b>\n"
            "• 累计返利: <b>${ref:.2f}</b>"
        ),
        "sup_info": "💬 <b>客服中心</b>\n\n直接联系: {sup}",
        "lang_pick": "🌐 <b>选择语言 / Select language / अपनी भाषा चुनें:</b>",
        "lang_ok": "语言已切换为中文。",
        "ord_ok": (
            "✅ <b>收款已确认！</b>\n\n"
            "• 商品: {title}\n"
            "• 已发放密钥: <b>{cnt} 个</b>\n"
            "• 激活门户: {site}\n\n"
        ),
        "in_file": "所有密钥已附在下方文件中 👇",
        "ord_no": "❌ <b>您的申请已被拒绝。</b>\n如有疑问请联系：{sup}",
        "dep_ok": "✅ 您的钱包已入账 <b>+${amt:.2f}</b>。",
        "dep_no": "❌ 您的充值申请已被拒绝。",
        "ref_bonus": "🎁 <b>推广返利 (1%)</b>\n您邀请的用户完成购买，<b>+${bonus:.2f}</b> 已自动计入钱包。",
    },
}


def tr(lang: str, key: str, **kw) -> str:
    pack = TEXTS.get(lang, TEXTS[DEFAULT_LANG])
    s = pack.get(key, TEXTS[DEFAULT_LANG][key])
    return s.format(**kw) if kw else s


# ================= БАЗА ДАННЫХ =================
def init_db():
    with sqlite3.connect(DB_FILE) as conn:
        c = conn.cursor()
        c.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY, username TEXT, balance REAL DEFAULT 0,
                spent REAL DEFAULT 0, ref_earned REAL DEFAULT 0, referrer_id INTEGER,
                lang TEXT DEFAULT 'en', created_at TEXT
            )
        """)
        ucols = {r[1] for r in c.execute("PRAGMA table_info(users)").fetchall()}
        if "ref_earned" not in ucols:
            c.execute("ALTER TABLE users ADD COLUMN ref_earned REAL DEFAULT 0")
        if "lang" not in ucols:
            c.execute("ALTER TABLE users ADD COLUMN lang TEXT DEFAULT 'en'")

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
            CREATE TABLE IF NOT EXISTS activation_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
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
                access_code TEXT UNIQUE,
                claim_ref TEXT,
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
            "min_qty": str(DEFAULT_MIN_QTY),
            "item_price": str(ITEM_PRICE),     # ← цена за ключ
            "site_maintenance": "0",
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


def db_get_int(key: str, default: int = 0) -> int:
    try:
        return int(db_get(key, str(default)))
    except ValueError:
        return default


def db_get_price() -> float:
    """Текущая цена за 1 ключ (меняется через админку)."""
    try:
        p = float(db_get("item_price", str(ITEM_PRICE)))
        return p if p > 0 else ITEM_PRICE
    except (ValueError, TypeError):
        return ITEM_PRICE


def db_get_min_qty() -> int:
    return max(1, db_get_int("min_qty", DEFAULT_MIN_QTY))


def is_maintenance() -> bool:
    return db_get("site_maintenance", "0") == "1"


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
            f.write(f"{now} | user={user_id} | {c}\n")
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
        async with ClientSession(timeout=ClientTimeout(total=15)) as session:
            async with session.post(f"{CRYPTO_PAY_API}/createInvoice", headers=headers, json=payload) as r:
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
        async with ClientSession(timeout=ClientTimeout(total=15)) as session:
            async with session.get(
                f"{CRYPTO_PAY_API}/getInvoices", headers=headers, params={"invoice_ids": str(invoice_id)}
            ) as r:
                data = await r.json()
                if data.get("ok") and data["result"].get("items"):
                    return (data["result"]["items"][0].get("status") or "active").strip().lower()
    except Exception as e:
        logging.error(f"CryptoPay getInvoices error: {e}")
    return "error"


# ================= FSM СОСТОЯНИЯ =================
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
    min_qty = State()
    price = State()          # ← цена
    crypto_addr = State()
    send_token = State()
    send_manual = State()


# ================= ГЛАВНОЕ МЕНЮ =================
def home_text(uid: int) -> str:
    u = db_get_user(uid)
    return tr(
        u["lang"], "home",
        price=db_get_price(), min_qty=db_get_min_qty(),
        bal=u["balance"], stock=db_get_int("stock", DEFAULT_STOCK),
    )


def home_kb(lang: str) -> InlineKeyboardMarkup:
    min_qty = db_get_min_qty()
    price = db_get_price()
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=tr(lang, "b_buy", min_qty=min_qty, price=price), callback_data="product")],
        [
            InlineKeyboardButton(text=tr(lang, "b_wallet"), callback_data="wallet"),
            InlineKeyboardButton(text=tr(lang, "b_topup"), callback_data="deposit"),
        ],
        [
            InlineKeyboardButton(text=tr(lang, "b_ref"), callback_data="referral"),
            InlineKeyboardButton(text=tr(lang, "b_sup"), callback_data="support"),
        ],
        [InlineKeyboardButton(text=tr(lang, "b_lang"), callback_data="lang")],
    ])


# ================= ОБРАБОТЧИКИ ПОЛЬЗОВАТЕЛЕЙ =================
@router.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject, state: FSMContext):
    await state.clear()
    ref_id = int(command.args) if command.args and command.args.isdigit() else None
    db_upsert_user(message.from_user.id, message.from_user.username, ref_id)
    lang = db_lang(message.from_user.id)
    await message.answer(home_text(message.from_user.id), reply_markup=home_kb(lang), disable_web_page_preview=True)


@router.callback_query(F.data == "main_menu")
async def cb_home(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    lang = db_lang(cb.from_user.id)
    await cb.message.edit_text(home_text(cb.from_user.id), reply_markup=home_kb(lang), disable_web_page_preview=True)
    await cb.answer()


@router.callback_query(F.data == "product")
async def cb_product(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    lang = db_lang(cb.from_user.id)
    min_qty = db_get_min_qty()
    price = db_get_price()
    txt = tr(
        lang, "card",
        title=ITEM_TITLE, price=price,
        min_qty=min_qty, min_total=min_qty * price,
        stock=db_get_int("stock", DEFAULT_STOCK),
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=tr(lang, "b_checkout"), callback_data="buy_start")],
        [InlineKeyboardButton(text=tr(lang, "b_back"), callback_data="main_menu")],
    ])
    await cb.message.edit_text(txt, reply_markup=kb)
    await cb.answer()


@router.callback_query(F.data == "buy_start")
async def cb_buy_start(cb: CallbackQuery, state: FSMContext):
    lang = db_lang(cb.from_user.id)
    min_qty = db_get_min_qty()
    stock = db_get_int("stock", DEFAULT_STOCK)
    if stock < min_qty:
        await cb.answer(tr(lang, "no_stock"), show_alert=True)
        return
    await state.set_state(OrderState.qty)
    await cb.message.edit_text(
        tr(lang, "ask_qty", price=db_get_price(), stock=stock, min_qty=min_qty),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=tr(lang, "b_cancel"), callback_data="product")]]),
    )
    await cb.answer()


@router.message(OrderState.qty)
async def msg_order_qty(message: Message, state: FSMContext):
    lang = db_lang(message.from_user.id)
    min_qty = db_get_min_qty()
    raw = (message.text or "").strip()
    if not raw.isdigit():
        await message.answer(tr(lang, "err_int", min_qty=min_qty))
        return
    qty, stock = int(raw), db_get_int("stock", DEFAULT_STOCK)
    if qty < min_qty:
        await message.answer(tr(lang, "err_min", min_qty=min_qty))
        return
    if qty > stock:
        await message.answer(tr(lang, "err_max", stock=stock))
        return

    total = round(qty * db_get_price(), 2)
    u = db_get_user(message.from_user.id)
    await state.update_data(qty=qty, total=total)

    btns = [
        [InlineKeyboardButton(text=tr(lang, "b_send"), callback_data="opay:send")],
        [InlineKeyboardButton(text=tr(lang, "b_crypto"), callback_data="opay:crypto")],
    ]
    if u["balance"] >= total:
        btns.append([InlineKeyboardButton(text=tr(lang, "b_bal_pay", bal=u["balance"]), callback_data="opay:balance")])
    btns.append([InlineKeyboardButton(text=tr(lang, "b_cancel"), callback_data="product")])
    await message.answer(tr(lang, "confirm", title=ITEM_TITLE, qty=qty, total=total), reply_markup=InlineKeyboardMarkup(inline_keyboard=btns))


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
            cur = conn.execute(
                "UPDATE users SET balance = balance - ? WHERE user_id = ? AND balance >= ?",
                (total, cb.from_user.id, total),
            )
            if cur.rowcount == 0:
                conn.rollback()
                await cb.answer(tr(lang, "low_bal"), show_alert=True)
                return
            oid = conn.execute(
                "INSERT INTO orders (user_id, qty, amount, pay_method, payment_proof, status, created_at) VALUES (?, ?, ?, 'balance', 'Списано с баланса', 'pending', ?)",
                (cb.from_user.id, qty, total, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
            ).lastrowid
            conn.commit()
        await state.clear()
        await notify_admins_order(bot, oid, cb.from_user, qty, total, "balance", "Списано с баланса")
        await cb.message.edit_text(
            tr(lang, "bal_ok", total=total),
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=tr(lang, "b_home"), callback_data="main_menu")]]),
        )
        await cb.answer()
        return

    if method == "send" and db_get("send_token").strip():
        inv = await send_create_invoice(total, f"{qty}x {ITEM_TITLE}")
        if not inv:
            await cb.answer(tr(lang, "inv_err"), show_alert=True)
            return
        inv_id, inv_url = inv
        await state.update_data(inv_id=inv_id, pay_method="send")
        await state.set_state(OrderState.send_wait)
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=tr(lang, "b_open_send", total=total), url=inv_url)],
            [InlineKeyboardButton(text=tr(lang, "b_chk_send"), callback_data="chk_ord_send")],
            [InlineKeyboardButton(text=tr(lang, "b_cancel"), callback_data="product")],
        ])
        await cb.message.edit_text(tr(lang, "send_api", total=total), reply_markup=kb)
        await cb.answer()
        return

    await state.update_data(pay_method=method)
    await state.set_state(OrderState.proof)
    txt = tr(lang, "send_man", total=total, manual=html.escape(db_get("send_manual"))) if method == "send" else tr(lang, "crypto_pay", total=total, addr=html.escape(db_get("crypto_addr")))
    await cb.message.edit_text(
        txt,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=tr(lang, "b_cancel"), callback_data="product")]]),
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
        await cb.answer(tr(lang, "not_paid"), show_alert=True)
        return
    proof = "@send API [ОПЛАЧЕНО]"
    with sqlite3.connect(DB_FILE) as conn:
        oid = conn.execute(
            "INSERT INTO orders (user_id, qty, amount, pay_method, payment_proof, status, created_at) VALUES (?, ?, ?, 'send', ?, 'pending', ?)",
            (cb.from_user.id, qty, total, proof, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        ).lastrowid
        conn.commit()
    await state.clear()
    await notify_admins_order(bot, oid, cb.from_user, qty, total, "send", proof)
    await cb.message.edit_text(
        tr(lang, "sent_rev", qty=qty, total=total),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=tr(lang, "b_home"), callback_data="main_menu")]]),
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
        tr(lang, "sent_rev", qty=qty, total=total),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=tr(lang, "b_home"), callback_data="main_menu")]]),
    )


async def notify_admins_order(bot: Bot, oid: int, user, qty: int, total: float, method: str, proof: str):
    uname = f"@{user.username}" if user.username else "без username"
    txt = (
        f"🔔 <b>Новая заявка на покупку</b>\n\n"
        f"👤 Клиент: {html.escape(uname)} (ID: <code>{user.id}</code>)\n"
        f"📦 Объём: <b>{qty} шт.</b> · 💵 <b>${total:.2f}</b>\n"
        f"💳 Способ: <b>{html.escape(METHOD_RU.get(method, method))}</b>\n"
        f"📝 Подтверждение: <code>{html.escape(proof)}</code>"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"✅ Подтвердить и выдать ({qty} шт.)", callback_data=f"a_ok_o:{oid}")],
        [InlineKeyboardButton(text="❌ Отклонить", callback_data=f"a_no_o:{oid}")],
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
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=tr(lang, "b_back"), callback_data="main_menu")]]),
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
        [InlineKeyboardButton(text=tr(lang, "b_send"), callback_data="dpay:send")],
        [InlineKeyboardButton(text=tr(lang, "b_crypto"), callback_data="dpay:crypto")],
        [InlineKeyboardButton(text=tr(lang, "b_cancel"), callback_data="main_menu")],
    ])
    await message.answer(tr(lang, "dep_pick", amt=amt), reply_markup=kb)


@router.callback_query(F.data.startswith("dpay:"))
async def cb_dep_pay(cb: CallbackQuery, state: FSMContext):
    lang = db_lang(cb.from_user.id)
    method = cb.data.split(":")[1]
    amt = (await state.get_data()).get("amt")
    if not amt:
        await cb.answer(tr(lang, "expired"), show_alert=True)
        return
    if method == "send" and db_get("send_token").strip():
        inv = await send_create_invoice(amt, f"Wallet top-up ${amt:.2f}")
        if not inv:
            await cb.answer(tr(lang, "inv_err"), show_alert=True)
            return
        inv_id, inv_url = inv
        await state.update_data(inv_id=inv_id, pay_method="send")
        await state.set_state(DepositState.send_wait)
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=tr(lang, "b_open_send", total=amt), url=inv_url)],
            [InlineKeyboardButton(text=tr(lang, "b_chk_send"), callback_data="chk_dep_send")],
            [InlineKeyboardButton(text=tr(lang, "b_cancel"), callback_data="main_menu")],
        ])
        await cb.message.edit_text(tr(lang, "send_api", total=amt), reply_markup=kb)
        await cb.answer()
        return

    await state.update_data(pay_method=method)
    await state.set_state(DepositState.proof)
    txt = tr(lang, "send_man", total=amt, manual=html.escape(db_get("send_manual"))) if method == "send" else tr(lang, "crypto_pay", total=amt, addr=html.escape(db_get("crypto_addr")))
    await cb.message.edit_text(
        txt,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=tr(lang, "b_cancel"), callback_data="main_menu")]]),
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
        await cb.answer(tr(lang, "not_paid"), show_alert=True)
        return
    proof = "@send API [ОПЛАЧЕНО]"
    with sqlite3.connect(DB_FILE) as conn:
        did = conn.execute(
            "INSERT INTO deposits (user_id, amount, pay_method, payment_proof, status, created_at) VALUES (?, ?, 'send', ?, 'pending', ?)",
            (cb.from_user.id, amt, proof, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        ).lastrowid
        conn.commit()
    await state.clear()
    await notify_admins_dep(bot, did, cb.from_user, amt, "send", proof)
    await cb.message.edit_text(
        tr(lang, "dep_rev", amt=amt),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=tr(lang, "b_home"), callback_data="main_menu")]]),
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
        tr(lang, "dep_rev", amt=amt),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=tr(lang, "b_home"), callback_data="main_menu")]]),
    )


async def notify_admins_dep(bot: Bot, did: int, user, amt: float, method: str, proof: str):
    uname = f"@{user.username}" if user.username else "без username"
    txt = (
        f"💰 <b>Заявка на пополнение баланса</b>\n\n"
        f"👤 Клиент: {html.escape(uname)} (ID: <code>{user.id}</code>)\n"
        f"💵 Сумма: <b>${amt:.2f}</b> · {html.escape(METHOD_RU.get(method, method))}\n"
        f"📝 Данные: <code>{html.escape(proof)}</code>"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=f"✅ Зачислить ${amt:.2f}", callback_data=f"a_ok_d:{did}"),
        InlineKeyboardButton(text="❌ Отклонить", callback_data=f"a_no_d:{did}"),
    ]])
    for aid in ADMIN_IDS:
        try:
            await bot.send_message(aid, txt, reply_markup=kb)
        except Exception as e:
            logging.error(f"Deposit notify error: {e}")


# ---------- КОШЕЛЁК, ПАРТНЁРКА (1%), ПОДДЕРЖКА, ЯЗЫКИ ----------
@router.callback_query(F.data == "wallet")
async def cb_wallet(cb: CallbackQuery):
    u = db_get_user(cb.from_user.id)
    lang = u["lang"]
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=tr(lang, "b_topup"), callback_data="deposit")],
        [InlineKeyboardButton(text=tr(lang, "b_back"), callback_data="main_menu")],
    ])
    await cb.message.edit_text(tr(lang, "wallet", bal=u["balance"], spent=u["spent"], ref=u["ref_earned"]), reply_markup=kb)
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
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=tr(lang, "b_back"), callback_data="main_menu")]]),
        disable_web_page_preview=True,
    )
    await cb.answer()


@router.callback_query(F.data == "support")
async def cb_support(cb: CallbackQuery):
    lang = db_lang(cb.from_user.id)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=tr(lang, "b_back"), callback_data="main_menu")],
    ])
    await cb.message.edit_text(tr(lang, "sup_info", sup=SUPPORT_CONTACT), reply_markup=kb, disable_web_page_preview=True)
    await cb.answer()


@router.callback_query(F.data == "lang")
async def cb_lang(cb: CallbackQuery):
    lang = db_lang(cb.from_user.id)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🇬🇧 EN", callback_data="slang:en"),
            InlineKeyboardButton(text="🇮🇳 हिन्दी", callback_data="slang:hi"),
            InlineKeyboardButton(text="🇨🇳 中文", callback_data="slang:zh"),
        ],
        [InlineKeyboardButton(text=tr(lang, "b_back"), callback_data="main_menu")],
    ])
    await cb.message.edit_text(tr(lang, "lang_pick"), reply_markup=kb)
    await cb.answer()


@router.callback_query(F.data.startswith("slang:"))
async def cb_set_lang(cb: CallbackQuery):
    nl = cb.data.split(":")[1]
    if nl not in TEXTS:
        nl = DEFAULT_LANG
    with sqlite3.connect(DB_FILE) as conn:
        conn.execute("UPDATE users SET lang = ? WHERE user_id = ?", (nl, cb.from_user.id))
        conn.commit()
    await cb.message.edit_text(home_text(cb.from_user.id), reply_markup=home_kb(nl), disable_web_page_preview=True)
    await cb.answer(tr(nl, "lang_ok"))


# ================= АДМИН-ПАНЕЛЬ В TELEGRAM =================
def is_admin(uid: int) -> bool:
    return uid in ADMIN_IDS


def admin_text() -> str:
    status = "🔴 Тех. перерыв (закрыт)" if is_maintenance() else "🟢 Открыт для клиентов"
    return (
        f"🛠 <b>Панель управления</b>\n"
        f"🌐 Портал: {SITE_URL}\n"
        f"💰 Цена за ключ: <b>${db_get_price():.2f}</b>\n"
        f"Статус сайта: <b>{status}</b>"
    )


def admin_kb() -> InlineKeyboardMarkup:
    m_btn = "🟢 Открыть сайт" if is_maintenance() else "🔴 Закрыть сайт (тех. перерыв)"
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏳ Заявки на проверку", callback_data="a_pend")],
        [InlineKeyboardButton(text=m_btn, callback_data="a_maint")],
        [InlineKeyboardButton(text="🌐 Веб-панель оператора", url=f"{SITE_URL}/admin")],
        [InlineKeyboardButton(text="💰 Цена", callback_data="a_price"),
         InlineKeyboardButton(text="🔢 Мин. покупка", callback_data="a_min_qty")],
        [InlineKeyboardButton(text="📦 Сток", callback_data="a_stock"),
         InlineKeyboardButton(text="💳 Адреса", callback_data="a_crypto")],
        [InlineKeyboardButton(text="🤖 @send", callback_data="a_send"),
         InlineKeyboardButton(text="📊 Сводка", callback_data="a_stats")],
        [InlineKeyboardButton(text="📄 Коды (.txt)", callback_data="a_exp")],
    ])


def send_settings_view() -> tuple[str, InlineKeyboardMarkup]:
    token = db_get("send_token").strip()
    manual = html.escape(db_get("send_manual"))
    mode = f"🟢 Crypto Pay API (<code>{html.escape(token[:10])}...</code>)" if token else "🟡 Ручной перевод"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔑 Указать API Token", callback_data="a_send_tok")],
        [InlineKeyboardButton(text="🗑 Сбросить токен", callback_data="a_send_clr")],
        [InlineKeyboardButton(text="📝 Ручные реквизиты", callback_data="a_send_man")],
        [InlineKeyboardButton(text="← Назад", callback_data="a_menu")],
    ])
    return f"🤖 <b>Настройки @send</b>\n\nРежим: {mode}\nРучные реквизиты: <code>{manual}</code>", kb


@router.message(Command("admin"))
async def cmd_admin(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    await state.clear()
    await message.answer(admin_text(), reply_markup=admin_kb(), disable_web_page_preview=True)


@router.callback_query(F.data == "a_menu")
async def cb_a_menu(cb: CallbackQuery, state: FSMContext):
    if not is_admin(cb.from_user.id):
        return
    await state.clear()
    await cb.message.edit_text(admin_text(), reply_markup=admin_kb(), disable_web_page_preview=True)
    await cb.answer()


@router.callback_query(F.data == "a_maint")
async def cb_a_maint(cb: CallbackQuery):
    if not is_admin(cb.from_user.id):
        return
    new_val = "0" if is_maintenance() else "1"
    db_set("site_maintenance", new_val)
    await cb.message.edit_text(admin_text(), reply_markup=admin_kb(), disable_web_page_preview=True)
    await cb.answer("Сайт закрыт на тех. перерыв!" if new_val == "1" else "Сайт снова открыт!", show_alert=True)


# ---------- ИЗМЕНЕНИЕ ЦЕНЫ ----------
@router.callback_query(F.data == "a_price")
async def cb_a_price(cb: CallbackQuery, state: FSMContext):
    if not is_admin(cb.from_user.id):
        return
    await state.set_state(AdminState.price)
    await cb.message.edit_text(
        f"💰 <b>Цена за 1 ключ</b>\n\n"
        f"Текущая: <b>${db_get_price():.2f}</b>\n\n"
        f"Отправьте новую цену в USD (например <code>0.50</code> или <code>1.25</code>):",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="← Назад", callback_data="a_menu")]]
        ),
    )
    await cb.answer()


@router.message(AdminState.price)
async def msg_a_price(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    try:
        p = round(float((message.text or "").replace(",", ".").strip()), 2)
        if p <= 0:
            raise ValueError
    except ValueError:
        await message.answer("❌ Отправьте положительное число (например <code>0.50</code>):")
        return
    db_set("item_price", str(p))
    await state.clear()
    await message.answer(f"✅ Цена обновлена: <b>${p:.2f}</b>", reply_markup=admin_kb())


@router.callback_query(F.data == "a_min_qty")
async def cb_a_min_qty(cb: CallbackQuery, state: FSMContext):
    if not is_admin(cb.from_user.id):
        return
    await state.set_state(AdminState.min_qty)
    await cb.message.edit_text(
        f"🔢 <b>Минимальная покупка</b>\n\nТекущий минимум: <b>{db_get_min_qty()} шт.</b>\nОтправьте новое целое число (от 1 и выше):",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="← Назад", callback_data="a_menu")]]),
    )
    await cb.answer()


@router.message(AdminState.min_qty)
async def msg_a_min_qty(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    raw = (message.text or "").strip()
    if not raw.isdigit() or int(raw) < 1:
        await message.answer("❌ Отправьте целое число от 1 и выше:")
        return
    db_set("min_qty", str(int(raw)))
    await state.clear()
    await message.answer(f"✅ Минимальная покупка обновлена: <b>{int(raw)} шт.</b>", reply_markup=admin_kb())


@router.callback_query(F.data == "a_crypto")
async def cb_a_crypto(cb: CallbackQuery, state: FSMContext):
    if not is_admin(cb.from_user.id):
        return
    await state.set_state(AdminState.crypto_addr)
    await cb.message.edit_text(
        f"💳 <b>Текущие адреса:</b>\n\n<code>{html.escape(db_get('crypto_addr'))}</code>\n\nОтправьте новые адреса одним сообщением:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="← Назад", callback_data="a_menu")]]),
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
    await message.answer(f"✅ <b>Адреса обновлены</b>\n\n<code>{html.escape(val)}</code>", reply_markup=admin_kb())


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
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="← Назад", callback_data="a_send")]]),
    )
    await cb.answer()


@router.message(AdminState.send_token)
async def msg_a_send_tok(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    db_set("send_token", (message.text or "").strip())
    await state.clear()
    await message.answer("✅ <b>Токен @send сохранён</b>", reply_markup=admin_kb())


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
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="← Назад", callback_data="a_send")]]),
    )
    await cb.answer()


@router.message(AdminState.send_manual)
async def msg_a_send_man(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    db_set("send_manual", (message.text or "").strip())
    await state.clear()
    await message.answer("✅ <b>Реквизиты обновлены</b>", reply_markup=admin_kb())


@router.callback_query(F.data == "a_pend")
async def cb_a_pend(cb: CallbackQuery):
    if not is_admin(cb.from_user.id):
        return
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        orders = conn.execute("SELECT * FROM orders WHERE status = 'pending' ORDER BY id DESC LIMIT 10").fetchall()
    if not orders:
        await cb.message.edit_text(
            "✅ Нет заявок на проверке.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="← Назад", callback_data="a_menu")]]),
        )
        await cb.answer()
        return
    lines, btns = ["⏳ <b>Заявки на проверке:</b>\n"], []
    for o in orders:
        lines.append(f"• ID <code>{o['user_id']}</code> | <b>{o['qty']} шт.</b> (${o['amount']:.2f}) | <code>{html.escape(o['payment_proof'])}</code>")
        btns.append([
            InlineKeyboardButton(text=f"✅ Выдать ({o['qty']} шт · ${o['amount']:.2f})", callback_data=f"a_ok_o:{o['id']}"),
            InlineKeyboardButton(text="❌ Отклонить", callback_data=f"a_no_o:{o['id']}"),
        ])
    btns.append([InlineKeyboardButton(text="← Назад", callback_data="a_menu")])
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

    new_stock = max(0, db_get_int("stock", DEFAULT_STOCK) - o["qty"])
    restocked_note = ""
    if new_stock <= RESTOCK_THRESHOLD:
        new_stock = RESTOCK_TARGET
        restocked_note = f"\n🔄 Сток опустился до порога {RESTOCK_THRESHOLD} и автоматически пополнен до <b>{RESTOCK_TARGET}</b>."
    db_set("stock", str(new_stock))
    db_set("sold", str(db_get_int("sold", 0) + o["qty"]))

    codes = gen_codes(oid, o["user_id"], o["qty"])
    ctext = "\n".join(codes)

    bl = db_lang(o["user_id"])
    portal_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=tr(bl, "b_portal"), url=SITE_URL)]
    ])
    try:
        hdr = tr(bl, "ord_ok", title=ITEM_TITLE, cnt=len(codes), site=SITE_URL)
        await bot.send_message(
            o["user_id"],
            f"{hdr}<pre>{ctext}</pre>" if len(codes) <= 80 else f"{hdr}{tr(bl, 'in_file')}",
            reply_markup=portal_kb,
            disable_web_page_preview=True,
        )
        await bot.send_document(o["user_id"], BufferedInputFile(ctext.encode(), filename="activation_keys_G3.txt"))
    except Exception as e:
        logging.error(f"Send codes error: {e}")

    if ref_id and ref_bonus > 0:
        try:
            await bot.send_message(ref_id, tr(db_lang(ref_id), "ref_bonus", bonus=ref_bonus))
        except Exception:
            pass

    extra = f"\n🎁 Партнёрский бонус (1%) для <code>{ref_id}</code>: <b>+${ref_bonus:.2f}</b>" if ref_id and ref_bonus > 0 else ""
    await cb.message.edit_text(
        f"✅ <b>Оплата подтверждена</b>\n"
        f"Выдано <b>{len(codes)} кодов</b> пользователю <code>{o['user_id']}</code> (ссылка на сайт отправлена)."
        f"{extra}{restocked_note}"
    )
    await cb.answer("Коды отправлены!")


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
        await bot.send_message(o["user_id"], tr(db_lang(o["user_id"]), "ord_no", sup=SUPPORT_CONTACT))
    except Exception:
        pass
    await cb.message.edit_text(f"❌ Заявка пользователя <code>{o['user_id']}</code> отклонена.")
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
        await bot.send_message(d["user_id"], tr(db_lang(d["user_id"]), "dep_ok", amt=d["amount"]))
    except Exception:
        pass
    await cb.message.edit_text(f"✅ Зачислено <b>${d['amount']:.2f}</b> пользователю <code>{d['user_id']}</code>.")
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
        await bot.send_message(d["user_id"], tr(db_lang(d["user_id"]), "dep_no"))
    except Exception:
        pass
    await cb.message.edit_text(f"❌ Пополнение для <code>{d['user_id']}</code> отклонено.")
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
        wt = conn.execute("SELECT COUNT(*) FROM activation_requests WHERE status = 'in_progress'").fetchone()[0]
        st = conn.execute("SELECT COUNT(*) FROM support_tickets WHERE status = 'open'").fetchone()[0]
    m_st = "🔴 Тех. перерыв" if is_maintenance() else "🟢 Открыт"
    await cb.message.edit_text(
        f"📊 <b>Сводка</b>\n\n"
        f"🌐 Сайт: <b>{m_st}</b>\n"
        f"💰 Цена за ключ: <b>${db_get_price():.2f}</b>\n"
        f"👥 Пользователей: <b>{u}</b>\n"
        f"⏳ На проверке (бот): <b>{p}</b>\n"
        f"📋 В работе на сайте: <b>{wt}</b> | Тикетов: <b>{st}</b>\n"
        f"🔑 Выдано кодов: <b>{c}</b>\n"
        f"💵 Выручка: <b>${rev:.2f}</b> | 🎁 Партнёрам (1%): <b>${ref:.2f}</b>\n"
        f"📦 Сток: <b>{db_get_int('stock', DEFAULT_STOCK)}</b> (автопополнение при ≤ {RESTOCK_THRESHOLD})\n"
        f"🔢 Мин. покупка: <b>{db_get_min_qty()} шт.</b> | 📈 Продано: <b>{db_get_int('sold', 0)}</b>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="← Назад", callback_data="a_menu")]]),
    )
    await cb.answer()


@router.callback_query(F.data == "a_stock")
async def cb_a_stock(cb: CallbackQuery, state: FSMContext):
    if not is_admin(cb.from_user.id):
        return
    await state.set_state(AdminState.stock)
    await cb.message.edit_text(
        f"📦 Текущий сток: <b>{db_get_int('stock', DEFAULT_STOCK)}</b>\n"
        f"Порог автопополнения: <b>≤ {RESTOCK_THRESHOLD}</b> → <b>{RESTOCK_TARGET}</b>\n\n"
        f"Отправьте новое число стока:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="← Назад", callback_data="a_menu")]]),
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
        rows = conn.execute("SELECT created_at, user_id, claimed, code FROM issued_codes ORDER BY id DESC").fetchall()
    if not rows:
        await cb.answer("Кодов ещё нет.", show_alert=True)
        return
    txt = "\n".join(f"{r[0]} | user={r[1]} | {'USED' if r[2] else 'FREE'} | {r[3]}" for r in rows)
    await cb.message.answer_document(BufferedInputFile(txt.encode(), filename="all_G3_keys.txt"), caption=f"📄 Всего ключей: {len(rows)}")
    await cb.answer()
# ================= ВСТРОЕННЫЙ САЙТ (ENGLISH PUBLIC + RU ADMIN) =================
def calc_eta(created_ts: int, status: str) -> dict:
    if status == "completed":
        return {"label": "Completed", "next_step_min": 0}
    if status == "cancelled":
        return {"label": "Cancelled", "next_step_min": 0}
    elapsed_h = max(0.0, (time.time() - created_ts) / 3600)
    rem_min = max(0, SLA_MIN_HOURS - elapsed_h)
    rem_max = max(0, SLA_MAX_HOURS - elapsed_h)
    step_sec = STEP_HOURS * 3600
    next_min = max(1, int((step_sec - ((time.time() - created_ts) % step_sec)) // 60))
    if rem_min > 0:
        label = f"~{int(rem_min)}–{int(rem_max)}h"
    elif rem_max > 0:
        label = f"Up to {int(rem_max)}h"
    else:
        label = "Finalizing by operator"
    return {"label": label, "next_step_min": next_min}


def fmt_dt(ts: int) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def web_check_admin(request: web.Request) -> bool:
    return request.headers.get("X-Admin-Token", "") in ADMIN_SESSIONS


async def read_json(request: web.Request) -> dict:
    try:
        return await request.json()
    except Exception:
        return {}


def maint_json() -> web.Response:
    return web.json_response(
        {"ok": False, "detail": "The portal is currently under scheduled maintenance. Please try again later."},
        status=503,
    )


async def w_page_index(request: web.Request) -> web.Response:
    if is_maintenance():
        return web.Response(text=HTML_MAINTENANCE, content_type="text/html", status=503)
    return web.Response(text=HTML_INDEX, content_type="text/html")


async def w_page_admin(request: web.Request) -> web.Response:
    return web.Response(text=HTML_ADMIN, content_type="text/html")


async def w_page_privacy(request: web.Request) -> web.Response:
    return web.Response(text=HTML_PRIVACY, content_type="text/html")


async def w_page_terms(request: web.Request) -> web.Response:
    return web.Response(text=HTML_TERMS, content_type="text/html")


async def w_api_verify(request: web.Request) -> web.Response:
    if is_maintenance():
        return maint_json()
    token = ((await read_json(request)).get("token") or "").strip()
    if not token.startswith(CODE_PREFIX):
        return web.json_response({"ok": False, "detail": f"Expected key format: {CODE_EXAMPLE}"})
    with sqlite3.connect(DB_FILE) as conn:
        row = conn.execute("SELECT claimed FROM issued_codes WHERE code = ?", (token,)).fetchone()
    if not row:
        return web.json_response({"ok": False, "detail": "Key not found"})
    if row[0]:
        return web.json_response({"ok": False, "detail": "Key has already been activated"})
    return web.json_response({"ok": True})


async def w_api_activate(request: web.Request) -> web.Response:
    if is_maintenance():
        return maint_json()
    data = await read_json(request)
    if not data.get("consent"):
        return web.json_response({"ok": False, "detail": "Please agree to the Privacy Policy and Terms of Service"}, status=400)
    token = (data.get("token") or "").strip()
    contact = (data.get("contact") or "").strip()
    details = (data.get("details") or "").strip()
    if not token.startswith(CODE_PREFIX) or len(contact) < 2:
        return web.json_response({"ok": False, "detail": "Please check your G3-... key and contact details"}, status=400)

    now = int(time.time())
    with sqlite3.connect(DB_FILE) as conn:
        cur = conn.execute("UPDATE issued_codes SET claimed = 1 WHERE code = ? AND claimed = 0", (token,))
        if cur.rowcount == 0:
            return web.json_response({"ok": False, "detail": "Key is invalid or already used"}, status=409)
        conn.execute(
            """INSERT INTO activation_requests
               (claim_token, contact, details, consent_at, status, created_at, updated_at)
               VALUES (?, ?, ?, ?, 'in_progress', ?, ?)""",
            (token, contact, details, now, now, now),
        )
        conn.commit()

    await ping_admins(
        f"🌐 <b>Новая заявка на активацию с сайта</b>\n"
        f"🔑 Ключ: <code>{html.escape(token)}</code>\n"
        f"👤 Контакт: <code>{html.escape(contact)}</code>\n"
        f"📝 Комментарий: {html.escape(details or '—')}\n"
        f"🛠 Панель: {SITE_URL}/admin"
    )
    return web.json_response({"ok": True, "token": token, "eta": calc_eta(now, "in_progress")})


async def w_api_track(request: web.Request) -> web.Response:
    if is_maintenance():
        return maint_json()
    token = request.match_info["token"].strip()
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM activation_requests WHERE claim_token = ?", (token,)).fetchone()
    if not row:
        return web.json_response({"ok": False, "detail": "No activation found for this key"}, status=404)
    return web.json_response({
        "token": row["claim_token"],
        "status": row["status"],
        "operator_note": row["operator_note"],
        "created_at": fmt_dt(row["created_at"]),
        "eta": calc_eta(row["created_at"], row["status"]),
    })


async def w_api_create_support(request: web.Request) -> web.Response:
    if is_maintenance():
        return maint_json()
    data = await read_json(request)
    if not data.get("consent"):
        return web.json_response({"ok": False, "detail": "Consent to data processing is required"}, status=400)
    subject = (data.get("subject") or "").strip()
    body = (data.get("message") or "").strip()
    contact = (data.get("contact") or "").strip()
    claim_ref = (data.get("claim_ref") or "").strip()
    if len(subject) < 2 or len(body) < 2:
        return web.json_response({"ok": False, "detail": "Please enter a subject and message"}, status=400)

    now = int(time.time())
    access_code = "SUP-" + secrets.token_hex(3).upper()
    with sqlite3.connect(DB_FILE) as conn:
        tid = conn.execute(
            "INSERT INTO support_tickets (access_code, claim_ref, contact, subject, status, created_at) VALUES (?, ?, ?, ?, 'open', ?)",
            (access_code, claim_ref, contact, subject, now),
        ).lastrowid
        conn.execute(
            "INSERT INTO support_messages (ticket_id, sender, body, created_at) VALUES (?, 'user', ?, ?)",
            (tid, body, now),
        )
        conn.commit()

    await ping_admins(
        f"💬 <b>Новое обращение в поддержку ({access_code})</b>\n"
        f"📌 Тема: {html.escape(subject)}\n"
        f"👤 Контакт: <code>{html.escape(contact)}</code>\n"
        f"📝 {html.escape(body)}\n"
        f"🛠 Ответить: {SITE_URL}/admin"
    )
    return web.json_response({"ok": True, "access_code": access_code})


async def w_api_get_support(request: web.Request) -> web.Response:
    if is_maintenance():
        return maint_json()
    code = request.match_info["code"].strip()
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        t = conn.execute("SELECT * FROM support_tickets WHERE access_code = ?", (code,)).fetchone()
        if not t:
            return web.json_response({"ok": False, "detail": "Ticket not found"}, status=404)
        msgs = conn.execute(
            "SELECT sender, body, created_at FROM support_messages WHERE ticket_id = ? ORDER BY id ASC",
            (t["id"],),
        ).fetchall()
    return web.json_response({
        "access_code": t["access_code"],
        "subject": t["subject"],
        "status": t["status"],
        "messages": [{"sender": m["sender"], "body": m["body"], "at": fmt_dt(m["created_at"])} for m in msgs],
    })


async def w_api_user_reply(request: web.Request) -> web.Response:
    if is_maintenance():
        return maint_json()
    code = request.match_info["code"].strip()
    body = ((await read_json(request)).get("message") or "").strip()
    if not body:
        return web.json_response({"ok": False, "detail": "Message cannot be empty"}, status=400)
    with sqlite3.connect(DB_FILE) as conn:
        t = conn.execute("SELECT id FROM support_tickets WHERE access_code = ?", (code,)).fetchone()
        if not t:
            return web.json_response({"ok": False, "detail": "Ticket not found"}, status=404)
        conn.execute(
            "INSERT INTO support_messages (ticket_id, sender, body, created_at) VALUES (?, 'user', ?, ?)",
            (t[0], body, int(time.time())),
        )
        conn.execute("UPDATE support_tickets SET status = 'open' WHERE id = ?", (t[0],))
        conn.commit()
    await ping_admins(
        f"💬 Новое сообщение в обращении <b>{html.escape(code)}</b>:\n{html.escape(body)}\n🛠 {SITE_URL}/admin"
    )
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
        reqs = conn.execute("SELECT * FROM activation_requests ORDER BY id DESC LIMIT 100").fetchall()
        tickets = conn.execute("SELECT * FROM support_tickets ORDER BY id DESC LIMIT 100").fetchall()
        out_reqs = [{
            "row_id": r["id"],
            "claim_token": r["claim_token"],
            "contact": r["contact"],
            "details": r["details"],
            "status": r["status"],
            "operator_note": r["operator_note"],
            "created_at": fmt_dt(r["created_at"]),
            "eta": calc_eta(r["created_at"], r["status"]),
        } for r in reqs]
        out_tickets = []
        for t in tickets:
            msgs = conn.execute(
                "SELECT sender, body, created_at FROM support_messages WHERE ticket_id = ? ORDER BY id ASC",
                (t["id"],),
            ).fetchall()
            out_tickets.append({
                "access_code": t["access_code"],
                "claim_ref": t["claim_ref"],
                "contact": t["contact"],
                "subject": t["subject"],
                "status": t["status"],
                "messages": [{"sender": m["sender"], "body": m["body"], "at": fmt_dt(m["created_at"])} for m in msgs],
            })
    return web.json_response({"maintenance": is_maintenance(), "requests": out_reqs, "tickets": out_tickets})


async def w_api_admin_toggle_maint(request: web.Request) -> web.Response:
    if not web_check_admin(request):
        return web.json_response({"ok": False, "detail": "Unauthorized"}, status=401)
    new_val = "0" if is_maintenance() else "1"
    db_set("site_maintenance", new_val)
    return web.json_response({"ok": True, "maintenance": new_val == "1"})


async def w_api_admin_update_req(request: web.Request) -> web.Response:
    if not web_check_admin(request):
        return web.json_response({"ok": False, "detail": "Unauthorized"}, status=401)
    rid = int(request.match_info["rid"])
    data = await read_json(request)
    status = data.get("status", "")
    if status not in ("in_progress", "completed", "cancelled"):
        return web.json_response({"ok": False, "detail": "Неверный статус"}, status=400)
    with sqlite3.connect(DB_FILE) as conn:
        conn.execute(
            "UPDATE activation_requests SET status = ?, operator_note = ?, updated_at = ? WHERE id = ?",
            (status, (data.get("operator_note") or "").strip(), int(time.time()), rid),
        )
        conn.commit()
    return web.json_response({"ok": True})


async def w_api_admin_reply(request: web.Request) -> web.Response:
    if not web_check_admin(request):
        return web.json_response({"ok": False, "detail": "Unauthorized"}, status=401)
    code = request.match_info["code"].strip()
    body = ((await read_json(request)).get("message") or "").strip()
    if not body:
        return web.json_response({"ok": False, "detail": "Пустой ответ"}, status=400)
    with sqlite3.connect(DB_FILE) as conn:
        t = conn.execute("SELECT id FROM support_tickets WHERE access_code = ?", (code,)).fetchone()
        if not t:
            return web.json_response({"ok": False, "detail": "Обращение не найдено"}, status=404)
        conn.execute(
            "INSERT INTO support_messages (ticket_id, sender, body, created_at) VALUES (?, 'operator', ?, ?)",
            (t[0], body, int(time.time())),
        )
        conn.execute("UPDATE support_tickets SET status = 'answered' WHERE id = ?", (t[0],))
        conn.commit()
    return web.json_response({"ok": True})


# ================= HTML СТРАНИЦЫ =================
BASE_CSS = r"""<style>
  :root {
    --bg:#090a0d; --surf:#13151b; --surf2:#191c24; --line:#262a35;
    --accent:#f59e0b; --accent-soft:rgba(245,158,11,.13);
    --text:#f3f4f6; --muted:#94a3b8;
  }
  * { box-sizing:border-box; }
  body { margin:0; background:var(--bg); color:var(--text); font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif; line-height:1.5; }
  .shell { max-width:1040px; margin:0 auto; padding:28px 18px 64px; }
  header { display:flex; justify-content:space-between; align-items:center; gap:14px; flex-wrap:wrap; margin-bottom:28px; }
  .logo { display:flex; align-items:center; gap:12px; font-weight:800; font-size:19px; letter-spacing:-.02em; }
  .logo-mark { width:34px; height:34px; border-radius:9px; background:var(--accent); color:#0b0c0f; display:grid; place-items:center; font-weight:900; font-size:14px; }
  .nav { display:flex; gap:6px; background:var(--surf); padding:5px; border-radius:11px; border:1px solid var(--line); }
  .nav button { background:transparent; border:none; color:var(--muted); padding:9px 15px; border-radius:8px; font-weight:600; font-size:13px; cursor:pointer; }
  .nav button.active { background:var(--accent); color:#0b0c0f; }
  .grid { display:grid; grid-template-columns:1.55fr 1fr; gap:20px; align-items:start; }
  @media (max-width:780px) { .grid { grid-template-columns:1fr; } }
  .panel { background:var(--surf); border:1px solid var(--line); border-radius:16px; padding:24px; }
  .side-card { background:var(--surf2); border:1px solid var(--line); border-radius:16px; padding:20px; margin-bottom:16px; }
  h1 { margin:0 0 8px; font-size:24px; letter-spacing:-.02em; }
  h3 { margin:0 0 10px; font-size:15px; }
  .sub { margin:0 0 18px; font-size:14px; color:var(--muted); }
  label { display:block; font-size:12px; font-weight:600; text-transform:uppercase; letter-spacing:.04em; color:var(--muted); margin:16px 0 6px; }
  input, textarea, select { width:100%; background:#0c0e13; border:1px solid var(--line); color:var(--text); padding:12px 13px; border-radius:10px; font-size:14px; outline:none; }
  input:focus, textarea:focus, select:focus { border-color:var(--accent); }
  .mono { font-family:ui-monospace,SFMono-Regular,Menlo,monospace; }
  .inline { display:flex; gap:10px; }
  .btn { background:var(--accent); color:#0b0c0f; border:none; padding:12px 20px; border-radius:10px; font-weight:700; font-size:14px; cursor:pointer; white-space:nowrap; }
  .btn.ghost { background:#202430; color:var(--text); }
  .check { display:flex; gap:10px; align-items:flex-start; margin-top:16px; font-size:13px; color:var(--muted); text-transform:none; letter-spacing:0; font-weight:400; }
  .check input { width:auto; margin-top:3px; }
  .alert { padding:13px 14px; border-radius:10px; margin-top:14px; font-size:14px; }
  .alert.ok { background:rgba(34,197,94,.12); border:1px solid rgba(34,197,94,.4); color:#bbf7d0; }
  .alert.err { background:rgba(239,68,68,.12); border:1px solid rgba(239,68,68,.4); color:#fecaca; }
  .timer-card { margin-top:16px; padding:18px; border-radius:12px; background:var(--accent-soft); border:1px solid rgba(245,158,11,.35); }
  .timer-big { font-size:28px; font-weight:800; color:var(--accent); margin:4px 0; }
  .step-list { list-style:none; padding:0; margin:0; font-size:13px; color:var(--muted); }
  .step-list li { padding:8px 0; border-bottom:1px solid var(--line); }
  .step-list li:last-child { border-bottom:none; }
  .bubble { padding:11px 13px; border-radius:10px; margin:8px 0; background:#0e1016; border:1px solid var(--line); font-size:14px; }
  .bubble.op { border-color:rgba(245,158,11,.45); background:rgba(245,158,11,.07); }
  .pill { display:inline-block; padding:3px 9px; border-radius:99px; font-size:12px; font-weight:700; background:var(--accent-soft); color:var(--accent); }
  a { color:var(--accent); text-decoration:none; }
  footer { margin-top:36px; padding-top:18px; border-top:1px solid var(--line); display:flex; justify-content:space-between; flex-wrap:wrap; gap:12px; font-size:13px; color:var(--muted); }
</style>"""

HTML_MAINTENANCE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>G3 Key Hub — Scheduled Maintenance</title>__CSS__</head><body>
<div class="shell" style="max-width:620px;padding-top:90px">
  <div class="panel" style="text-align:center;padding:38px 26px">
    <div class="logo-mark" style="margin:0 auto 16px;width:46px;height:46px;font-size:18px">G3</div>
    <h1>Scheduled Maintenance</h1>
    <p class="sub" style="margin-bottom:20px">The activation portal is temporarily closed for technical maintenance. Existing keys and requests remain safe — please check back shortly.</p>
    <span class="pill">Maintenance in progress</span>
  </div>
</div></body></html>""".replace("__CSS__", BASE_CSS)

HTML_INDEX = r"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>G3 Key Hub — Activation Portal</title>__CSS__</head><body>
<div class="shell">
  <header>
    <div class="logo"><div class="logo-mark">G3</div>G3 Key Hub</div>
    <nav class="nav">
      <button class="active" onclick="go('claim', this)">Activate</button>
      <button onclick="go('track', this)">Status & ETA</button>
      <button onclick="go('support', this)">Support</button>
    </nav>
  </header>

  <div class="grid">
    <main>
      <section id="v-claim" class="panel">
        <h1>Submit Key for Activation</h1>
        <p class="sub">Enter your one-time <b>G3-</b> claim key issued by our Telegram bot. An operator will process your request manually.</p>
        <label>Claim Key</label>
        <div class="inline">
          <input id="c-token" class="mono" placeholder="__EXAMPLE__">
          <button class="btn ghost" type="button" onclick="verifyKey()">Verify</button>
        </div>
        <div id="v-msg"></div>
        <label>Contact (Telegram @username or Email)</label>
        <input id="c-contact" placeholder="@username or name@domain.com">
        <label>Note (do not enter passwords or 2FA codes)</label>
        <textarea id="c-details" rows="3" placeholder="Optional note for the operator..."></textarea>
        <label class="check">
          <input type="checkbox" id="c-consent">
          <span>I agree to the <a href="/privacy" target="_blank">Privacy Policy</a> and <a href="/terms" target="_blank">Terms of Service</a>.</span>
        </label>
        <div style="margin-top:18px"><button class="btn" onclick="submitClaim()">Submit Activation</button></div>
        <div id="c-res"></div>
      </section>

      <section id="v-track" class="panel" style="display:none">
        <h1>Track Activation Status</h1>
        <p class="sub">Enter your submitted <b>G3-...</b> key to check current status and estimated remaining time.</p>
        <label>Your G3 Key</label>
        <div class="inline">
          <input id="t-token" class="mono" placeholder="__EXAMPLE__">
          <button class="btn" onclick="trackKey()">Check</button>
        </div>
        <div id="t-res"></div>
      </section>

      <section id="v-support" class="panel" style="display:none">
        <h1>Support Tickets</h1>
        <p class="sub">Open a new support ticket or resume an existing thread using your ticket code.</p>
        <div class="inline">
          <input id="s-code" class="mono" placeholder="Ticket code (SUP-XXXXXX)">
          <button class="btn ghost" onclick="openTicket()">Open Thread</button>
        </div>
        <div id="s-chat" style="margin-top:12px"></div>
        <hr style="border:0;border-top:1px solid var(--line);margin:22px 0">
        <h3>New Ticket</h3>
        <label>G3 Key (optional)</label>
        <input id="s-ref" class="mono" placeholder="__EXAMPLE__">
        <label>Contact</label>
        <input id="s-contact" placeholder="@username or email">
        <label>Subject</label>
        <input id="s-subj" placeholder="Briefly describe your question">
        <label>Message</label>
        <textarea id="s-body" rows="3"></textarea>
        <label class="check">
          <input type="checkbox" id="s-consent">
          <span>I agree to the <a href="/privacy" target="_blank">Privacy Policy</a></span>
        </label>
        <div style="margin-top:14px"><button class="btn" onclick="sendTicket()">Create Ticket</button></div>
        <div id="s-res"></div>
      </section>
    </main>

    <aside>
      <div class="side-card">
        <h3>Processing Policy</h3>
        <div class="pill">Manual fulfillment · ~30–37h</div>
        <ul class="step-list" style="margin-top:12px">
          <li><b>1. Key Verification</b> — Each key is validated against our bot registry and can only be claimed once.</li>
          <li><b>2. Live ETA Timer</b> — The estimated window updates automatically every 2 hours from submission.</li>
          <li><b>3. Completion</b> — An operator marks your request completed manually and may attach a note.</li>
        </ul>
      </div>
      <div class="side-card">
        <h3>Security Notice</h3>
        <p class="sub" style="margin:0">We never ask for or store passwords, backup codes, or 2FA secrets for third-party accounts.</p>
      </div>
    </aside>
  </div>

  <footer>
    <span>© G3 Key Hub</span>
    <div style="display:flex;gap:16px">
      <a href="/privacy">Privacy Policy</a>
      <a href="/terms">Terms of Service</a>
      <a href="/admin">Operator</a>
    </div>
  </footer>
</div>

<script>
const esc = s => String(s||'').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let ACTIVE_TICKET = '';

function go(id, btn) {
  ['claim','track','support'].forEach(v => document.getElementById('v-'+v).style.display = v===id?'block':'none');
  document.querySelectorAll('.nav button').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
}

async function verifyKey() {
  const token = document.getElementById('c-token').value.trim();
  const box = document.getElementById('v-msg');
  box.innerHTML = '<div class="sub" style="margin-top:8px">Checking key...</div>';
  const r = await fetch('/api/verify', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({token})});
  const d = await r.json();
  box.innerHTML = d.ok ? '<div class="alert ok">Key verified and ready for activation.</div>' : '<div class="alert err">' + esc(d.detail) + '</div>';
}

async function submitClaim() {
  const box = document.getElementById('c-res');
  const payload = {
    token: document.getElementById('c-token').value.trim(),
    contact: document.getElementById('c-contact').value.trim(),
    details: document.getElementById('c-details').value.trim(),
    consent: document.getElementById('c-consent').checked,
  };
  const r = await fetch('/api/activate', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)});
  const d = await r.json();
  if (r.ok && d.ok) {
    box.innerHTML = '<div class="alert ok">Activation request submitted.<br>Estimated time: <b>' + esc(d.eta.label) + '</b><br>Track progress under «Status & ETA» using your key <code>' + esc(d.token) + '</code>.</div>';
    document.getElementById('t-token').value = d.token;
  } else {
    box.innerHTML = '<div class="alert err">' + esc(d.detail || 'Error') + '</div>';
  }
}

async function trackKey() {
  const tok = document.getElementById('t-token').value.trim();
  const box = document.getElementById('t-res');
  if (!tok) return;
  const r = await fetch('/api/track/' + encodeURIComponent(tok));
  const d = await r.json();
  if (!r.ok) { box.innerHTML = '<div class="alert err">' + esc(d.detail) + '</div>'; return; }
  const st = {in_progress:'In progress', completed:'Completed', cancelled:'Cancelled'}[d.status] || d.status;
  let timer = '';
  if (d.status === 'in_progress') {
    timer = '<div class="timer-card"><div class="sub" style="margin:0">Estimated remaining time</div><div class="timer-big">' + esc(d.eta.label) + '</div><div class="sub" style="margin:0">Decreases every 2 hours (next update in ~' + d.eta.next_step_min + ' min)</div></div>';
  }
  box.innerHTML = '<div class="alert ok"><b>Status:</b> ' + esc(st) + '<br><b>Submitted:</b> ' + esc(d.created_at) + (d.operator_note ? '<br><b>Operator note:</b> ' + esc(d.operator_note) : '') + '</div>' + timer;
}

async function sendTicket() {
  const box = document.getElementById('s-res');
  const payload = {
    claim_ref: document.getElementById('s-ref').value.trim(),
    contact: document.getElementById('s-contact').value.trim(),
    subject: document.getElementById('s-subj').value.trim(),
    message: document.getElementById('s-body').value.trim(),
    consent: document.getElementById('s-consent').checked,
  };
  const r = await fetch('/api/support', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)});
  const d = await r.json();
  if (r.ok && d.ok) {
    box.innerHTML = '<div class="alert ok">Ticket created. Save your thread code: <b>' + esc(d.access_code) + '</b></div>';
    document.getElementById('s-code').value = d.access_code;
    openTicket();
  } else {
    box.innerHTML = '<div class="alert err">' + esc(d.detail) + '</div>';
  }
}

async function openTicket() {
  const code = document.getElementById('s-code').value.trim();
  const box = document.getElementById('s-chat');
  if (!code) return;
  const r = await fetch('/api/support/' + encodeURIComponent(code));
  const d = await r.json();
  if (!r.ok) { box.innerHTML = '<div class="alert err">' + esc(d.detail) + '</div>'; return; }
  ACTIVE_TICKET = d.access_code;
  let h = '<div class="sub" style="margin-bottom:8px"><b>' + esc(d.subject) + '</b> · <span class="pill">' + esc(d.status) + '</span></div>';
  d.messages.forEach(m => {
    h += '<div class="bubble ' + (m.sender==='operator'?'op':'') + '"><b>' + (m.sender==='operator'?'Operator':'You') + '</b> <span style="color:var(--muted);font-size:12px">' + esc(m.at) + '</span><div>' + esc(m.body) + '</div></div>';
  });
  h += '<div class="inline" style="margin-top:10px"><input id="s-rep" placeholder="Write a reply..."><button class="btn ghost" onclick="replyTicket()">Send</button></div>';
  box.innerHTML = h;
}

async function replyTicket() {
  const msg = document.getElementById('s-rep').value.trim();
  if (!msg || !ACTIVE_TICKET) return;
  await fetch('/api/support/' + encodeURIComponent(ACTIVE_TICKET) + '/reply', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({message:msg})});
  openTicket();
}
</script></body></html>""".replace("__CSS__", BASE_CSS).replace("__EXAMPLE__", CODE_EXAMPLE)

HTML_ADMIN = r"""<!doctype html><html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>G3 Key Hub — Панель оператора</title>__CSS__</head><body>
<div class="shell">
  <header>
    <div class="logo"><div class="logo-mark">G3</div>Панель оператора</div>
    <a href="/">← На сайт</a>
  </header>

  <div id="login-box" class="panel" style="max-width:460px">
    <h1 style="font-size:20px">Вход оператора</h1>
    <label>Пароль (ADMIN_PASSWORD)</label>
    <div class="inline">
      <input id="adm-pass" type="password" placeholder="Введите пароль">
      <button class="btn" onclick="admLogin()">Войти</button>
    </div>
    <div id="adm-err"></div>
  </div>

  <div id="adm-panel" style="display:none">
    <div class="inline" style="margin-bottom:16px;flex-wrap:wrap">
      <button class="btn ghost" onclick="loadAdmin()">🔄 Обновить список</button>
      <button id="maint-btn" class="btn" onclick="toggleMaint()">...</button>
    </div>
    <div class="grid">
      <div>
        <h3 style="margin-bottom:12px">Заявки на активацию</h3>
        <div id="adm-reqs"></div>
      </div>
      <div>
        <h3 style="margin-bottom:12px">Обращения поддержки</h3>
        <div id="adm-tickets"></div>
      </div>
    </div>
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
  else document.getElementById('adm-err').innerHTML = '<div class="alert err">' + esc(d.detail) + '</div>';
}

async function toggleMaint() {
  await fetch('/api/admin/maintenance', {method:'POST', headers:{'X-Admin-Token':TOKEN}});
  loadAdmin();
}

async function loadAdmin() {
  const r = await fetch('/api/admin/data', {headers:{'X-Admin-Token':TOKEN}});
  if (!r.ok) { sessionStorage.removeItem('adm_tok'); return; }
  const d = await r.json();
  document.getElementById('login-box').style.display = 'none';
  document.getElementById('adm-panel').style.display = 'block';
  document.getElementById('maint-btn').textContent = d.maintenance ? '🟢 Открыть сайт (сейчас тех. перерыв)' : '🔴 Закрыть сайт на тех. перерыв';

  document.getElementById('adm-reqs').innerHTML = d.requests.map(o => `
    <div class="side-card">
      <div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap">
        <code class="mono" style="color:var(--accent)">${esc(o.claim_token)}</code>
        <span class="pill">${esc(o.eta.label)}</span>
      </div>
      <div class="sub" style="margin:8px 0 4px">Контакт: <b>${esc(o.contact)}</b> · ${esc(o.created_at)}</div>
      <div class="sub" style="margin:0 0 10px">Комментарий: ${esc(o.details || '—')}</div>
      <div class="inline">
        <select id="st-${o.row_id}">
          <option value="in_progress" ${o.status==='in_progress'?'selected':''}>В работе</option>
          <option value="completed" ${o.status==='completed'?'selected':''}>Выполнено</option>
          <option value="cancelled" ${o.status==='cancelled'?'selected':''}>Отменено</option>
        </select>
        <input id="nt-${o.row_id}" value="${esc(o.operator_note)}" placeholder="Заметка клиенту">
        <button class="btn" onclick="saveReq(${o.row_id})">ОК</button>
      </div>
    </div>`).join('') || '<div class="sub">Заявок пока нет</div>';

  document.getElementById('adm-tickets').innerHTML = d.tickets.map(t => `
    <div class="side-card">
      <div><b>${esc(t.subject)}</b> · <span class="pill">${esc(t.status)}</span></div>
      <div class="sub" style="margin:4px 0 8px">Чат: <code>${esc(t.access_code)}</code> · Ключ: <code>${esc(t.claim_ref||'—')}</code> · ${esc(t.contact)}</div>
      ${t.messages.map(m => `<div class="bubble ${m.sender==='operator'?'op':''}"><b>${m.sender==='operator'?'Оператор':'Клиент'}:</b> ${esc(m.body)}</div>`).join('')}
      <div class="inline" style="margin-top:8px">
        <input id="rep-${esc(t.access_code)}" placeholder="Ответ клиенту...">
        <button class="btn" onclick="sendReply('${esc(t.access_code)}')">Ответить</button>
      </div>
    </div>`).join('') || '<div class="sub">Обращений пока нет</div>';
}

async function saveReq(rid) {
  await fetch('/api/admin/requests/' + rid, {
    method:'POST', headers:{'Content-Type':'application/json','X-Admin-Token':TOKEN},
    body:JSON.stringify({status:document.getElementById('st-'+rid).value, operator_note:document.getElementById('nt-'+rid).value})
  });
  loadAdmin();
}

async function sendReply(code) {
  const msg = document.getElementById('rep-'+code).value.trim();
  if (!msg) return;
  await fetch('/api/admin/support/' + encodeURIComponent(code) + '/reply', {
    method:'POST', headers:{'Content-Type':'application/json','X-Admin-Token':TOKEN},
    body:JSON.stringify({message:msg})
  });
  loadAdmin();
}
</script></body></html>""".replace("__CSS__", BASE_CSS)

HTML_PRIVACY = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Privacy Policy — G3 Key Hub</title>__CSS__</head><body>
<div class="shell"><div class="panel">
  <h1>Privacy Policy</h1>
  <p>1. We only process information necessary to fulfill your activation request and provide support: your one-time <code>G3-...</code> claim key, contact details, optional comment, and submission timestamp.</p>
  <p>2. We <b>never request or store</b> passwords, 2FA secrets, or backup codes for any third-party accounts.</p>
  <p>3. Submitted details are used solely by the operator to handle your request and communicate with you, and are not shared with third parties.</p>
  <p>4. You may request deletion of your support tickets at any time through the Support section.</p>
  <a href="/">← Back to Portal</a>
</div></div></body></html>""".replace("__CSS__", BASE_CSS)

HTML_TERMS = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Terms of Service — G3 Key Hub</title>__CSS__</head><body>
<div class="shell"><div class="panel">
  <h1>Terms of Service</h1>
  <p>1. Each <code>G3-...</code> claim key is single-use and binds to one activation request upon submission.</p>
  <p>2. Requests are handled manually by an operator. The estimated turnaround time is 30–37 hours and is displayed on the Status & ETA tab.</p>
  <p>3. By submitting a form, you confirm that your contact information is accurate and that you accept our Privacy Policy.</p>
  <a href="/">← Back to Portal</a>
</div></div></body></html>""".replace("__CSS__", BASE_CSS)


# ================= ВЕБ-СЕРВЕР + ЗАПУСК =================
async def start_web_server():
    app = web.Application()
    app.router.add_get("/", w_page_index)
    app.router.add_get("/admin", w_page_admin)
    app.router.add_get("/privacy", w_page_privacy)
    app.router.add_get("/terms", w_page_terms)
    app.router.add_get("/health", lambda _: web.Response(text="OK"))

    app.router.add_post("/api/verify", w_api_verify)
    app.router.add_post("/api/activate", w_api_activate)
    app.router.add_get("/api/track/{token}", w_api_track)
    app.router.add_post("/api/support", w_api_create_support)
    app.router.add_get("/api/support/{code}", w_api_get_support)
    app.router.add_post("/api/support/{code}/reply", w_api_user_reply)

    app.router.add_post("/api/admin/login", w_api_admin_login)
    app.router.add_get("/api/admin/data", w_api_admin_data)
    app.router.add_post("/api/admin/maintenance", w_api_admin_toggle_maint)
    app.router.add_post("/api/admin/requests/{rid}", w_api_admin_update_req)
    app.router.add_post("/api/admin/support/{code}/reply", w_api_admin_reply)

    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.getenv("PORT", "10000"))
    await web.TCPSite(runner, "0.0.0.0", port).start()


async def keep_alive_loop():
    if "example.com" in SITE_URL:
        return
    url = f"{SITE_URL}/health"
    timeout = ClientTimeout(total=15)
    while True:
        await asyncio.sleep(600)
        try:
            async with ClientSession(timeout=timeout) as session:
                async with session.get(url) as r:
                    logging.info(f"Keep-alive ping {url} -> {r.status}")
        except Exception as e:
            logging.warning(f"Keep-alive error: {e}")


async def main():
    global BOT_INSTANCE
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN is not set!")
    init_db()
    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    BOT_INSTANCE = bot
    await start_web_server()
    asyncio.create_task(keep_alive_loop())
    await bot.delete_webhook(drop_pending_updates=True)
    dp = Dispatcher()
    dp.include_router(router)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
