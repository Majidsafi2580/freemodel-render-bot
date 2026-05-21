import os
import base64
import mimetypes
import tempfile
import requests
import fitz  # PyMuPDF
import docx

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
)

BOT_TOKEN = os.getenv("BOT_TOKEN")
FREEMODEL_KEY = os.getenv("FREEMODEL_KEY")

API_URL = "https://api.freemodel.dev/v1/chat/completions"

MODELS = {
    "claude-t0": "Claude T0",
    "claude-t1": "Claude T1",
    "openai-t1-sg": "OpenAI T1 SG",
    "openai-t2-sg": "OpenAI T2 SG",
}

DEFAULT_MODEL = "openai-t1-sg"


def get_user_model(context: ContextTypes.DEFAULT_TYPE) -> str:
    return context.user_data.get("model", DEFAULT_MODEL)


def models_keyboard():
    buttons = []
    for model_id, name in MODELS.items():
        buttons.append([InlineKeyboardButton(name, callback_data=f"model:{model_id}")])
    return InlineKeyboardMarkup(buttons)


def call_ai_text(model: str, user_text: str) -> str:
    headers = {
        "Authorization": f"Bearer {FREEMODEL_KEY}",
        "Content-Type": "application/json",
    }

    payload = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": (
                    "أنت مساعد ذكي. جاوب بالعربية أو الدارجة الجزائرية حسب لغة المستخدم. "
                    "نظم الجواب بنقاط واضحة."
                ),
            },
            {
                "role": "user",
                "content": user_text,
            },
        ],
        "max_tokens": 1000,
    }

    r = requests.post(API_URL, headers=headers, json=payload, timeout=90)
    data = r.json()

    if "choices" in data:
        return data["choices"][0]["message"]["content"]

    return f"❌ خطأ من API:\n{data}"


def call_ai_image(model: str, prompt: str, image_path: str) -> str:
    mime_type, _ = mimetypes.guess_type(image_path)
    if not mime_type:
        mime_type = "image/jpeg"

    with open(image_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("utf-8")

    image_data_url = f"data:{mime_type};base64,{b64}"

    headers = {
        "Authorization": f"Bearer {FREEMODEL_KEY}",
        "Content-Type": "application/json",
    }

    payload = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": "أنت مساعد يحلل الصور ويجاوب بالعربية بطريقة واضحة.",
            },
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": prompt or "حلل هذه الصورة واشرح محتواها.",
                    },
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": image_data_url
                        },
                    },
                ],
            },
        ],
        "max_tokens": 1000,
    }

    r = requests.post(API_URL, headers=headers, json=payload, timeout=120)
    data = r.json()

    if "choices" in data:
        return data["choices"][0]["message"]["content"]

    return (
        "❌ الموديل هذا ربما لا يدعم الصور أو صيغة الصور غير مدعومة.\n\n"
        f"رد API:\n{data}"
    )


def extract_text_from_txt(path: str) -> str:
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        return f.read()


def extract_text_from_pdf(path: str) -> str:
    text = ""
    pdf = fitz.open(path)
    for page in pdf:
        text += page.get_text() + "\n"
    return text


def extract_text_from_docx(path: str) -> str:
    document = docx.Document(path)
    paragraphs = [p.text for p in document.paragraphs]
    return "\n".join(paragraphs)


def extract_file_text(path: str, filename: str) -> str:
    name = filename.lower()

    if name.endswith(".txt"):
        return extract_text_from_txt(path)

    if name.endswith(".pdf"):
        return extract_text_from_pdf(path)

    if name.endswith(".docx"):
        return extract_text_from_docx(path)

    return ""


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    model = get_user_model(context)

    await update.message.reply_text(
        f"مرحبا 👋\n\n"
        f"أنا بوت AI.\n"
        f"الموديل الحالي: `{model}`\n\n"
        f"الأوامر:\n"
        f"/models - اختيار الموديل\n"
        f"/current - عرض الموديل الحالي\n\n"
        f"تقدر تبعثلي نص، صورة، أو ملف PDF/TXT/DOCX.",
        parse_mode="Markdown",
    )


async def show_models(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "اختار الموديل لي تحب تستعملو:",
        reply_markup=models_keyboard(),
    )


async def current_model(update: Update, context: ContextTypes.DEFAULT_TYPE):
    model = get_user_model(context)
    await update.message.reply_text(f"الموديل الحالي: `{model}`", parse_mode="Markdown")


async def model_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    model_id = query.data.replace("model:", "")

    if model_id not in MODELS:
        await query.edit_message_text("❌ موديل غير معروف.")
        return

    context.user_data["model"] = model_id

    await query.edit_message_text(
        f"✅ تم اختيار الموديل:\n`{model_id}`",
        parse_mode="Markdown",
    )


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    model = get_user_model(context)
    user_text = update.message.text

    wait_msg = await update.message.reply_text(f"⏳ راني نخدم بالموديل: {model}")

    try:
        answer = call_ai_text(model, user_text)

        if len(answer) > 4000:
            answer = answer[:4000] + "\n\n... تم اختصار الجواب"

        await wait_msg.edit_text(answer)

    except Exception as e:
        await wait_msg.edit_text(f"❌ صار خطأ:\n{e}")


async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    model = get_user_model(context)

    wait_msg = await update.message.reply_text(f"📷 وصلت الصورة. راني نحللها بـ {model}...")

    try:
        photo = update.message.photo[-1]
        file = await context.bot.get_file(photo.file_id)

        with tempfile.NamedTemporaryFile(delete=False, suffix=".jpg") as tmp:
            image_path = tmp.name

        await file.download_to_drive(image_path)

        caption = update.message.caption or "حلل هذه الصورة واشرح محتواها."
        answer = call_ai_image(model, caption, image_path)

        if len(answer) > 4000:
            answer = answer[:4000] + "\n\n... تم اختصار الجواب"

        await wait_msg.edit_text(answer)

    except Exception as e:
        await wait_msg.edit_text(f"❌ صار خطأ في تحليل الصورة:\n{e}")


async def handle_document(update: Update, context: ContextTypes.DEFAULT_TYPE):
    model = get_user_model(context)

    document = update.message.document
    filename = document.file_name or "file"

    wait_msg = await update.message.reply_text(f"📄 وصلت الملف: {filename}\nراني نعالجو...")

    try:
        file = await context.bot.get_file(document.file_id)

        suffix = os.path.splitext(filename)[1] or ".file"

        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            file_path = tmp.name

        await file.download_to_drive(file_path)

        mime_type = document.mime_type or ""

        if mime_type.startswith("image/") or filename.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
            prompt = update.message.caption or "حلل هذه الصورة واشرح محتواها."
            answer = call_ai_image(model, prompt, file_path)

        else:
            extracted_text = extract_file_text(file_path, filename)

            if not extracted_text.strip():
                await wait_msg.edit_text(
                    "❌ هذا النوع من الملفات غير مدعوم حاليا.\n\n"
                    "المدعوم:\n"
                    "- PDF\n"
                    "- TXT\n"
                    "- DOCX\n"
                    "- Images"
                )
                return

            if len(extracted_text) > 12000:
                extracted_text = extracted_text[:12000]

            user_prompt = update.message.caption or "لخص هذا الملف واستخرج أهم النقاط منه."

            final_prompt = (
                f"{user_prompt}\n\n"
                f"اسم الملف: {filename}\n\n"
                f"محتوى الملف:\n"
                f"{extracted_text}"
            )

            answer = call_ai_text(model, final_prompt)

        if len(answer) > 4000:
            answer = answer[:4000] + "\n\n... تم اختصار الجواب"

        await wait_msg.edit_text(answer)

    except Exception as e:
        await wait_msg.edit_text(f"❌ صار خطأ في معالجة الملف:\n{e}")


def main():
    if not BOT_TOKEN:
        print("❌ BOT_TOKEN غير موجود")
        return

    if not FREEMODEL_KEY:
        print("❌ FREEMODEL_KEY غير موجود")
        return

    app = ApplicationBuilder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("models", show_models))
    app.add_handler(CommandHandler("current", current_model))
    app.add_handler(CallbackQueryHandler(model_callback, pattern="^model:"))

    app.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    app.add_handler(MessageHandler(filters.Document.ALL, handle_document))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))

    print("✅ Bot is running...")
    app.run_polling()


if __name__ == "__main__":
    main()
