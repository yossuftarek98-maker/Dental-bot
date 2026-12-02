# -*- coding: utf-8 -*-
"""
شات بوت واتساب بسيط لعيادة أسنان
WhatsApp Cloud API (Meta) + Flask
"""
import os
import csv
import ssl
import smtplib
from email.message import EmailMessage
from datetime import datetime

import requests
from flask import Flask, request
from dotenv import load_dotenv

load_dotenv()

# ====== الإعدادات (من ملف .env) ======
TOKEN = os.getenv("WHATSAPP_TOKEN")
PHONE_NUMBER_ID = os.getenv("PHONE_NUMBER_ID")
VERIFY_TOKEN = os.getenv("VERIFY_TOKEN", "my_secret_verify_token")
# إشعارات تليجرام (الأسهل ومجانية، وبتشتغل على Render المجاني)
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

# إعدادات الإيميل (اختياري - مش هيشتغل على Render المجاني لأنه بيقفل بورتات SMTP)
EMAIL_USER = os.getenv("EMAIL_USER")          # إيميل Gmail اللي هيبعت الإشعار
EMAIL_PASSWORD = os.getenv("EMAIL_PASSWORD")  # App Password من Google (مش باسورد الإيميل العادي)
DOCTOR_EMAIL = os.getenv("DOCTOR_EMAIL")      # الإيميل اللي هيستقبل الإشعارات

# ====== بيانات العيادة (عدّلها براحتك) ======
CLINIC_NAME = "عيادة د. أحمد لطب الأسنان"

WELCOME = f"""أهلاً بيك في {CLINIC_NAME} 🦷
اختار رقم من القايمة:

1️⃣ مواعيد العمل
2️⃣ الأسعار
3️⃣ العنوان
4️⃣ حجز موعد
5️⃣ التواصل مع السكرتارية"""

HOURS = "🕐 مواعيد العمل:\nمن السبت للخميس: 12 ظهراً - 9 مساءً\nالجمعة: إجازة"

PRICES = """💰 الأسعار:
• كشف: 200 جنيه
• حشو عادي: 400 جنيه
• علاج عصب: 1200 جنيه
• تنظيف جير: 300 جنيه
• تبييض: 2500 جنيه"""

ADDRESS = "📍 العنوان:\n15 شارع التحرير، الدقي، الجيزة\nhttps://maps.google.com/?q=your+clinic+location"

SECRETARY = "📞 كلّم السكرتارية على: 01001234567"

BOOKINGS_FILE = "bookings.csv"

app = Flask(__name__)

# حالة كل عميل (في الذاكرة). لو السيرفر اتعمله restart بتتصفّر.
sessions = {}


# ====== أدوات مساعدة ======
def normalize(text: str) -> str:
    """يحوّل الأرقام العربية (١٢٣) لإنجليزي ويشيل المسافات."""
    table = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
    return text.translate(table).strip()


def send(to: str, text: str):
    url = f"https://graph.facebook.com/v21.0/{PHONE_NUMBER_ID}/messages"
    headers = {"Authorization": f"Bearer {TOKEN}"}
    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "text",
        "text": {"body": text},
    }
    r = requests.post(url, json=payload, headers=headers, timeout=10)
    if r.status_code != 200:
        print("خطأ في الإرسال:", r.status_code, r.text)


def send_email(subject: str, body: str):
    """يبعت إيميل للدكتور. لو فشل، بيطبع الخطأ بس ومبيوقفش البوت."""
    if not (EMAIL_USER and EMAIL_PASSWORD and DOCTOR_EMAIL):
        return
    try:
        msg = EmailMessage()
        msg["From"] = EMAIL_USER
        msg["To"] = DOCTOR_EMAIL
        msg["Subject"] = subject
        msg.set_content(body)
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context()) as server:
            server.login(EMAIL_USER, EMAIL_PASSWORD)
            server.send_message(msg)
    except Exception as e:
        print("خطأ في إرسال الإيميل:", e)


def notify_doctor(subject: str, body: str):
    """يبعت إشعار الحجز للدكتور: تليجرام لو متظبط، وإيميل لو متظبط."""
    if TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID:
        try:
            requests.post(
                f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage",
                json={"chat_id": TELEGRAM_CHAT_ID, "text": f"{subject}\n\n{body}"},
                timeout=10,
            )
        except Exception as e:
            print("خطأ في إرسال تليجرام:", e)
    send_email(subject, body)


def save_booking(phone, name, when):
    new_file = not os.path.exists(BOOKINGS_FILE)
    with open(BOOKINGS_FILE, "a", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        if new_file:
            w.writerow(["الوقت", "الاسم", "الموبايل", "الموعد المطلوب"])
        w.writerow([datetime.now().strftime("%Y-%m-%d %H:%M"), name, phone, when])


# ====== منطق البوت ======
def handle_message(phone: str, raw_text: str):
    text = normalize(raw_text)
    state = sessions.get(phone, {})

    # --- لو العميل في نص الحجز ---
    if state.get("step") == "ask_name":
        sessions[phone] = {"step": "ask_when", "name": text}
        send(phone, "تمام يا " + text + " 👍\nعايز تحجز يوم وساعة كام؟ (مثال: الأحد 5 مساءً)")
        return

    if state.get("step") == "ask_when":
        name = state["name"]
        save_booking(phone, name, text)
        sessions.pop(phone, None)
        send(phone, f"✅ تم تسجيل طلب الحجز\nالاسم: {name}\nالموعد: {text}\n\nهنتواصل معاك قريب لتأكيد الموعد. شكراً ليك 🙏")
        notify_doctor(
            "🔔 طلب حجز جديد - " + name,
            f"الاسم: {name}\nالموبايل: {phone}\nالموعد المطلوب: {text}\n\nكلّم المريض على واتساب لتأكيد الموعد.",
        )
        return

    # --- القايمة الرئيسية ---
    if text == "1":
        send(phone, HOURS)
    elif text == "2":
        send(phone, PRICES)
    elif text == "3":
        send(phone, ADDRESS)
    elif text == "4":
        sessions[phone] = {"step": "ask_name"}
        send(phone, "حاضر، نبدأ الحجز 📅\nاسمك إيه؟")
    elif text == "5":
        send(phone, SECRETARY)
    else:
        send(phone, WELCOME)


# ====== Webhook ======
@app.route("/health")
def health():
    # بنستخدمه مع UptimeRobot عشان السيرفر المجاني ميفضلش نايم
    return "ok", 200


@app.route("/webhook", methods=["GET"])
def verify():
    # Meta بتبعت الطلب ده مرة واحدة وقت ربط الـ webhook
    if (request.args.get("hub.mode") == "subscribe"
            and request.args.get("hub.verify_token") == VERIFY_TOKEN):
        return request.args.get("hub.challenge"), 200
    return "forbidden", 403


@app.route("/webhook", methods=["POST"])
def receive():
    data = request.get_json(silent=True) or {}
    try:
        value = data["entry"][0]["changes"][0]["value"]
        messages = value.get("messages")
        if messages:
            msg = messages[0]
            phone = msg["from"]
            if msg["type"] == "text":
                handle_message(phone, msg["text"]["body"])
            else:
                send(phone, "ممكن تبعتلي رسالة نصية بس؟ 🙏\n\n" + WELCOME)
    except Exception as e:
        print("خطأ:", e)
    return "ok", 200  # لازم دايماً نرجع 200


if __name__ == "__main__":
    app.run(port=5000, debug=True)
