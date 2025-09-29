import os
import json
import time
import random
import re
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton
from telegram.ext import (
    ApplicationBuilder, CommandHandler, MessageHandler, filters, ContextTypes,
    CallbackQueryHandler, ConversationHandler
)

# ================= SETTINGS ================= #
TOKEN = "8476392144:AAGLgXrOqjOnUmi8BddYl9PU164OsotBY6c"
ADMIN_ID = 8147129409
GROUP_LINK = "https://t.me/Ariyansotp"
DATA_FILE = "data.json"
OTP_GROUP_ID = -1002775235739  # OTP group ID

# ================= DATA STRUCTURES ================= #
country_numbers = {}
user_data_store = {}
used_numbers = set()
button_limits = {}  # button -> multi-count

# Fixed main categories - admin cannot edit these
MAIN_CATEGORIES = ["telegram", "whatsapp", "facebook", "google"]

# ================= HELPER ================= #
def load_data():
    global country_numbers, user_data_store, used_numbers, button_limits
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r") as f:
            data = json.load(f)
            country_numbers = data.get("country_numbers", {})
            user_data_store = data.get("user_data_store", {})
            used_numbers = set(data.get("used_numbers", []))
            button_limits = data.get("button_limits", {})
    else:
        country_numbers = {}
        user_data_store = {}
        used_numbers = set()
        button_limits = {}

def save_data():
    with open(DATA_FILE, "w") as f:
        json.dump({
            "country_numbers": country_numbers,
            "user_data_store": user_data_store,
            "used_numbers": list(used_numbers),
            "button_limits": button_limits
        }, f)

load_data()

def assign_numbers(country_key, count=1):
    numbers = country_numbers.get(country_key, [])
    available = [n for n in numbers if n not in used_numbers]
    if len(available) < count:
        return None
    chosen = random.sample(available, count)
    for n in chosen:
        used_numbers.add(n)
    save_data()
    return chosen

def build_main_keyboard():
    keyboard = [
        [InlineKeyboardButton("📱 Telegram", callback_data="main_telegram")],
        [InlineKeyboardButton("💚 WhatsApp", callback_data="main_whatsapp")],
        [InlineKeyboardButton("🔵 Facebook", callback_data="main_facebook")],
        [InlineKeyboardButton("🔴 Google", callback_data="main_google")]
    ]
    return InlineKeyboardMarkup(keyboard)

def build_category_keyboard(main_category, user_data):
    keyboard = []
    user_data["callback_map"] = {}
    
    # Filter sub-buttons for this main category
    sub_buttons = [btn for btn in country_numbers.keys() if btn.startswith(f"{main_category}_")]
    
    for idx, c in enumerate(sub_buttons):
        cb = f"c{idx}"
        user_data["callback_map"][cb] = c
        # Remove the main category prefix for display
        display_name = c.replace(f"{main_category}_", "").capitalize()
        keyboard.append([InlineKeyboardButton(f"🌍 {display_name}", callback_data=cb)])
    
    keyboard.append([InlineKeyboardButton("🔙 Back to Main Menu", callback_data="back_to_main")])
    return InlineKeyboardMarkup(keyboard)

# ================= STATES ================= #
MENU, ADD_BTN, ADD_NUM_SELECT_BTN, ADD_NUM_FILE, ADMIN_MSG, SELECT_MAIN_CATEGORY = range(6)

# ================= ADMIN PANEL ================= #
async def admin_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [KeyboardButton("➕ Add Button"), KeyboardButton("📞 Add Number")],
        [KeyboardButton("🗑️ Delete Button"), KeyboardButton("📊 Show Numbers")],
        [KeyboardButton("📢 Admin Message")]
    ]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
    if update.message:
        await update.message.reply_text("🛠️ *Admin Panel*\nChoose an option:", reply_markup=reply_markup, parse_mode="Markdown")
    elif update.callback_query:
        await update.callback_query.edit_message_text("🛠️ *Admin Panel*\nChoose an option:", reply_markup=reply_markup, parse_mode="Markdown")
    return MENU

async def admin_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("🚫 *Access Denied*\nYou are not authorized to use this command.", parse_mode="Markdown")
        return ConversationHandler.END
    return await admin_menu(update, context)

# Add Button - Now with main category selection
async def add_button_page(update, context):
    keyboard = [[KeyboardButton(f"📱 {main.capitalize()}")] for main in MAIN_CATEGORIES]
    keyboard.append([KeyboardButton("🔙 Back")])
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
    await update.message.reply_text("📂 *Select Platform Category*\nChoose where to add the new button:", reply_markup=reply_markup, parse_mode="Markdown")
    return SELECT_MAIN_CATEGORY

async def select_main_category(update, context):
    text = update.message.text.strip().lower().replace("📱 ", "")
    if text == "back":
        return await admin_menu(update, context)
    if text not in MAIN_CATEGORIES:
        await update.message.reply_text("❌ *Invalid Category*\nPlease select a valid platform.", parse_mode="Markdown")
        return SELECT_MAIN_CATEGORY
    
    context.user_data["selected_main_category"] = text
    keyboard = [[KeyboardButton("🔙 Back")]]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
    await update.message.reply_text(f"📝 *Create New Button for {text.capitalize()}*\n\nEnter button name and multi-count:\n*Format:* `country|count`\n*Example:* `usa|5`", reply_markup=reply_markup, parse_mode="Markdown")
    return ADD_BTN

async def add_button_name(update, context):
    text = update.message.text.strip()
    if text.lower() == "back":
        return await admin_menu(update, context)
    
    main_category = context.user_data.get("selected_main_category")
    if not main_category:
        await update.message.reply_text("❌ *Error*\nNo category selected.", parse_mode="Markdown")
        return await admin_menu(update, context)
    
    if "|" in text:
        name, count = text.split("|",1)
        name = name.strip().lower()
        try:
            count = int(count.strip())
        except:
            count = 1
    else:
        name = text.lower()
        count = 1
    
    # Add main category prefix to button name
    full_button_name = f"{main_category}_{name}"
    
    if not name or full_button_name in country_numbers:
        await update.message.reply_text("❌ *Invalid Button Name*\nButton name is empty or already exists.", parse_mode="Markdown")
        return ADD_BTN
    
    country_numbers[full_button_name] = []
    button_limits[full_button_name] = count
    save_data()
    await update.message.reply_text(f"✅ *Button Created Successfully!*\n\n🏷️ *Name:* {name}\n📱 *Platform:* {main_category.capitalize()}\n🔢 *Multi-count:* {count}", parse_mode="Markdown")
    return await admin_menu(update, context)

# Add Number
async def add_number_page(update, context):
    if not country_numbers:
        await update.message.reply_text("⚠️ *No Buttons Found*\nPlease add buttons first.", parse_mode="Markdown")
        return await admin_menu(update, context)
    
    keyboard = [[KeyboardButton(f"📞 {name.replace('_', ' - ').capitalize()}")] for name in country_numbers.keys()]
    keyboard.append([KeyboardButton("🔙 Back")])
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
    await update.message.reply_text("📂 *Select Button*\nChoose which button to add numbers to:", reply_markup=reply_markup, parse_mode="Markdown")
    return ADD_NUM_SELECT_BTN

async def add_number_select(update, context):
    text = update.message.text.strip().lower().replace("📞 ", "").replace(" - ", "_")
    if text == "back":
        return await admin_menu(update, context)
    if text not in country_numbers:
        await update.message.reply_text("❌ *Button Not Found*\nPlease select a valid button.", parse_mode="Markdown")
        return ADD_NUM_SELECT_BTN
    context.user_data["selected_button"] = text
    keyboard = [[KeyboardButton("🔙 Back")]]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
    await update.message.reply_text(f"📤 *Upload Numbers for {text.replace('_', ' - ').capitalize()}*\n\nPlease upload a .txt file containing phone numbers.", reply_markup=reply_markup, parse_mode="Markdown")
    return ADD_NUM_FILE

async def add_number_file(update, context):
    if update.message.text and update.message.text.lower() == "back":
        return await add_number_page(update, context)
    if not update.message.document or not update.message.document.file_name.endswith(".txt"):
        await update.message.reply_text("❌ *Invalid File*\nPlease upload a valid .txt file.", parse_mode="Markdown")
        return ADD_NUM_FILE
    file = await update.message.document.get_file()
    file_path = f"temp_{update.message.document.file_name}"
    await file.download_to_drive(file_path)
    with open(file_path, "r") as f:
        numbers = [line.strip() for line in f if line.strip()]
    os.remove(file_path)

    btn_name = context.user_data.get("selected_button")
    added = 0
    for n in numbers:
        if n not in country_numbers[btn_name]:
            country_numbers[btn_name].append(n)
            used_numbers.discard(n)
            added += 1
    save_data()
    await update.message.reply_text(f"✅ *Numbers Added Successfully!*\n\n📊 *Button:* {btn_name.replace('_', ' - ').capitalize()}\n📞 *Numbers Added:* {added}", parse_mode="Markdown")
    return await admin_menu(update, context)

# Delete Button
async def delete_button_page(update, context):
    if not country_numbers:
        await update.message.reply_text("⚠️ *No Buttons Found*\nThere are no buttons to delete.", parse_mode="Markdown")
        return await admin_menu(update, context)
    keyboard = [[InlineKeyboardButton(f"🗑️ {name.replace('_', ' - ').capitalize()}", callback_data=f"del_{name}")] for name in country_numbers.keys()]
    keyboard.append([InlineKeyboardButton("🔙 Back", callback_data="del_back")])
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text("🗑️ *Delete Button*\nSelect a button to delete:", reply_markup=reply_markup, parse_mode="Markdown")
    return MENU

async def delete_button_callback(update, context):
    data = update.callback_query.data
    await update.callback_query.answer()
    if data == "del_back":
        return await admin_menu(update, context)
    if data.startswith("del_"):
        name = data[4:]
        if name in country_numbers:
            for n in country_numbers[name]:
                used_numbers.discard(n)
            del country_numbers[name]
            button_limits.pop(name, None)
            save_data()
            await update.callback_query.edit_message_text(f"✅ *Button Deleted!*\n\n🗑️ *Deleted:* {name.replace('_', ' - ').capitalize()}", parse_mode="Markdown")
        return await admin_menu(update, context)

# Show Numbers
async def show_numbers(update, context):
    if not country_numbers:
        await update.message.reply_text("📊 *No Data Available*\nNo buttons or numbers found.", parse_mode="Markdown")
        return await admin_menu(update, context)
    
    lines = ["📊 *Current Numbers Status:*\n"]
    for b, nums in country_numbers.items():
        total = len(nums)
        available = len([n for n in nums if n not in used_numbers])
        limit = button_limits.get(b, 1)
        lines.append(f"• *{b.replace('_', ' - ').capitalize()}* (x{limit})")
        lines.append(f"  📞 Total: {total} | ✅ Available: {available}")
    
    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")
    return await admin_menu(update, context)

# Admin Message
async def admin_message_page(update, context):
    keyboard = [[KeyboardButton("🔙 Back")]]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
    await update.message.reply_text("📢 *Broadcast Message*\n\nType your message to send to all users:", reply_markup=reply_markup, parse_mode="Markdown")
    return ADMIN_MSG

async def admin_message_send(update, context):
    text = update.message.text
    if text.lower() == "back":
        return await admin_menu(update, context)
    
    sent_count = 0
    failed_count = 0
    for uid in user_data_store.keys():
        try:
            await context.bot.send_message(
                chat_id=int(uid), 
                text=f"📢 *Admin Broadcast*\n\n{text}", 
                parse_mode="Markdown"
            )
            sent_count += 1
        except:
            failed_count += 1
    
    await update.message.reply_text(
        f"✅ *Broadcast Completed!*\n\n📤 Sent: {sent_count} users\n❌ Failed: {failed_count} users", 
        parse_mode="Markdown"
    )
    return await admin_menu(update, context)

# ================= USER FUNCTIONS ================= #
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_id == ADMIN_ID:
        await update.message.reply_text("👋 *Welcome Admin!*\n\nUse `/admin` to access the admin panel.", parse_mode="Markdown")
        return
    
    reply_markup = build_main_keyboard()
    await update.message.reply_text(
        "👋 *Welcome to OTP Service!*\n\n"
        "📱 *Select a platform* to get started with OTP verification:", 
        reply_markup=reply_markup, 
        parse_mode="Markdown"
    )

async def button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    user_id_str = str(query.from_user.id)

    # Handle change_number FIRST before other callbacks
    if data == "change_number":
        user_id_str = str(query.from_user.id)
        
        # Check if user has existing number
        if user_id_str in user_data_store:
            current_time = time.time()
            last_change_time = user_data_store[user_id_str].get("last_change_time", 0)
            
            # Check if 5 seconds have passed since last assignment
            if current_time - last_change_time < 5:
                await query.answer("⏳ Please wait 5 seconds before changing number.", show_alert=True)
                return
            
            # Get the country key from user data
            country_key = user_data_store[user_id_str]['country']
            
            # Free up the old numbers
            old_numbers = user_data_store[user_id_str]['numbers']
            for num in old_numbers:
                used_numbers.discard(num)
            
            # Assign new numbers
            count = button_limits.get(country_key, 1)
            numbers = assign_numbers(country_key, count)
            
            if not numbers:
                # If no numbers available, show error
                await query.answer("❌ No numbers available. Try another service.", show_alert=True)
                return
            
            # Update user data with new numbers and timestamp
            user_data_store[user_id_str] = {
                "country": country_key,
                "numbers": numbers,
                "last_change_time": current_time
            }
            save_data()
            
            # Format numbers in single line with spaces
            numbers_text = " ".join(numbers)
            msg = f"✅ *New Number Assigned!*\n\n📞 `{numbers_text}`\n\n⏳ *Waiting for OTP...*"
            
            # Updated keyboard with "Change number" button
            keyboard = [
                [InlineKeyboardButton("🔄 Change Number", callback_data='change_number')],
                [InlineKeyboardButton("🔙 Back to Main Menu", callback_data='back_to_main')]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            await query.edit_message_text(msg, reply_markup=reply_markup, parse_mode="Markdown")
        else:
            # If user doesn't have existing number, go back to main menu
            reply_markup = build_main_keyboard()
            await query.edit_message_text("📱 *Select a platform* to get started:", reply_markup=reply_markup, parse_mode="Markdown")
        return

    elif data.startswith("main_"):
        # User selected a main category
        main_category = data.replace("main_", "")
        if main_category not in MAIN_CATEGORIES:
            await query.edit_message_text("❌ *Invalid selection*", parse_mode="Markdown")
            return
        
        # Check if there are any sub-buttons for this category
        sub_buttons = [btn for btn in country_numbers.keys() if btn.startswith(f"{main_category}_")]
        if not sub_buttons:
            await query.edit_message_text(f"❌ *No services available for {main_category.capitalize()} yet.*", parse_mode="Markdown")
            return
        
        reply_markup = build_category_keyboard(main_category, context.user_data)
        platform_emojis = {"telegram": "📱", "whatsapp": "💚", "facebook": "🔵", "google": "🔴"}
        emoji = platform_emojis.get(main_category, "🌍")
        await query.edit_message_text(f"{emoji} *{main_category.capitalize()} Services*\n\nSelect a country/service:", reply_markup=reply_markup, parse_mode="Markdown")

    elif data == "back_to_main":
        # Back to main categories
        reply_markup = build_main_keyboard()
        await query.edit_message_text("📱 *Select a platform* to get started:", reply_markup=reply_markup, parse_mode="Markdown")

    elif data.startswith("c"):
        # User selected a sub-button
        country_key = context.user_data.get("callback_map", {}).get(data)
        if not country_key:
            await query.edit_message_text("❌ *Invalid selection*", parse_mode="Markdown")
            return

        count = button_limits.get(country_key, 1)
        numbers = assign_numbers(country_key, count)
        if not numbers:
            await query.edit_message_text("❌ *Not enough numbers available*\nPlease try another service.", parse_mode="Markdown")
            return

        user_data_store[user_id_str] = {
            "country": country_key,
            "numbers": numbers,
            "last_change_time": time.time()
        }
        save_data()
        
        # Format numbers in single line with spaces
        numbers_text = " ".join(numbers)
        msg = f"✅ *Number Assigned Successfully!*\n\n📞 `{numbers_text}`\n\n⏳ *Waiting for OTP...*"
        
        # New keyboard with "Change number" button
        keyboard = [
            [InlineKeyboardButton("🔄 Change Number", callback_data='change_number')],
            [InlineKeyboardButton("🔙 Back to Main Menu", callback_data='back_to_main')]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(msg, reply_markup=reply_markup, parse_mode="Markdown")

# ================= OTP HANDLER ================= #
async def otp_message_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message
    if message.chat_id != OTP_GROUP_ID:
        return
    text = message.text or message.caption or ""
    if not text:
        return
    numbers_found = re.findall(r"\+?\d{7,15}", text)
    number = numbers_found[0] if numbers_found else None
    if not number:
        return
    otp_found = re.findall(r"(?:OTP|Key)\s*[:\-]\s*([\d\-]+)", text, flags=re.IGNORECASE)
    otp = otp_found[0] if otp_found else "None"
    message_match = re.findall(r"Message\s*:\s*(.+)", text, flags=re.DOTALL | re.IGNORECASE)
    msg_content = message_match[0].strip() if message_match else "None"
    for uid, data in user_data_store.items():
        claimed_numbers = data.get("numbers", [])
        for claimed_num in claimed_numbers:
            if claimed_num.replace("+","").replace(" ","") == number.replace("+","").replace(" ",""):
                msg_text = f"🎉 *OTP Received!*\n\n📞 *Number:* `{number}`\n🔑 *OTP:* `{otp}`\n💬 *Message:*\n`{msg_content}`"
                try:
                    await context.bot.send_message(chat_id=int(uid), text=msg_text, parse_mode="Markdown")
                except:
                    pass

# ================= MAIN ================= #
def main():
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))

    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("admin", admin_command)],
        states={
            MENU: [
                MessageHandler(filters.Regex("^➕ Add Button$"), add_button_page),
                MessageHandler(filters.Regex("^📞 Add Number$"), add_number_page),
                MessageHandler(filters.Regex("^🗑️ Delete Button$"), delete_button_page),
                MessageHandler(filters.Regex("^📊 Show Numbers$"), show_numbers),
                MessageHandler(filters.Regex("^📢 Admin Message$"), admin_message_page)
            ],
            SELECT_MAIN_CATEGORY: [MessageHandler(filters.TEXT & ~filters.COMMAND, select_main_category)],
            ADD_BTN: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_button_name)],
            ADD_NUM_SELECT_BTN: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_number_select)],
            ADD_NUM_FILE: [MessageHandler(filters.Document.ALL | (filters.TEXT & ~filters.COMMAND), add_number_file)],
            ADMIN_MSG: [MessageHandler(filters.TEXT & ~filters.COMMAND, admin_message_send)],
        },
        fallbacks=[CommandHandler("admin", admin_command)],
        allow_reentry=True
    )

    app.add_handler(conv_handler)
    app.add_handler(CallbackQueryHandler(delete_button_callback, pattern=r'^del_'))
    app.add_handler(CallbackQueryHandler(button))
    app.add_handler(MessageHandler(filters.TEXT & filters.Chat(OTP_GROUP_ID), otp_message_handler))

    print("🤖 Bot is running with beautiful styling...")
    app.run_polling()

if __name__ == "__main__":
    main()