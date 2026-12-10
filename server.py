# server.py - lead capture: saves leads, emails you, confirms to the customer
import csv, json, os, smtplib, datetime
from email.message import EmailMessage
from flask import Flask, request, jsonify, send_from_directory

# ================ SETTINGS (edit these) ================
BUSINESS_NAME  = "Gray Exteriors.Ltd"
YOUR_EMAIL     = "gbj2182@gmail.com"       # where leads get sent
GMAIL_APP_PASS = "kgsw qlst fgsh zilf" # 16-char Gmail app password
YOUR_PHONE     = "403 479 4305"        # shown in emails
SEND_CUSTOMER_EMAIL = True             # confirmation to the customer
USE_TWILIO     = False                 # set True once you have Twilio
TWILIO_SID     = ""                    # only if using Twilio
TWILIO_TOKEN   = ""
TWILIO_FROM    = "+14035550123"
TWILIO_TO      = "+14035550124"        # your mobile
LEADS_FILE     = "leads.csv"
# ======================================================

HERE = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__)

SERVICE_LABELS = {
    "windows_ext": "Windows — outside only", "windows_inout": "Windows — inside and out",
    "gutters": "Gutter cleaning", "bundle": "Windows + gutters", "snow": "Snow contract",
    "lights": "Christmas lights",
}
STOREY_LABELS = {"1": "1 — bungalow", "2": "2 — two storey", "3": "3 or more"}

def log(msg):
    line = f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S}  {msg}"
    print(line)
    with open(os.path.join(HERE, "leads.log"), "a") as f:
        f.write(line + "\n")

def save_lead(d):
    """Append to leads.csv, and flag likely duplicates by phone."""
    path = os.path.join(HERE, LEADS_FILE)
    new = not os.path.exists(path)
    dup = False
    if not new:
        with open(path, newline="") as f:
            for row in csv.DictReader(f):
                if row.get("phone") == d["phone"]:
                    dup = True
    with open(path, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["when", "status", "name", "phone", "email", "address", "service",
                        "storeys", "windows", "gutters", "notes", "quote_low", "quote_high",
                        "duplicate_phone"])
        w.writerow([d["when"], "New", d["name"], d["phone"], d["email"], d["address"],
                    SERVICE_LABELS.get(d["service"], d["service"]),
                    STOREY_LABELS.get(d["storeys"], d["storeys"]),
                    d["windows"], d["gutters"], d["notes"], d["quote_low"], d["quote_high"],
                    "YES" if dup else ""])
    return dup

def email(to, subject, body):
    if not GMAIL_APP_PASS or "xxxx" in GMAIL_APP_PASS:
        log("Email skipped: no Gmail app password set")
        return
    try:
        m = EmailMessage()
        m["From"] = f"{BUSINESS_NAME} <{YOUR_EMAIL}>"
        m["To"] = to
        m["Subject"] = subject
        m.set_content(body)
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as s:
            s.login(YOUR_EMAIL, GMAIL_APP_PASS.replace(" ", ""))
            s.send_message(m)
        log(f"Email sent to {to}: {subject}")
    except Exception as e:
        log(f"EMAIL FAILED to {to}: {type(e).__name__} {e}")

def sms(body):
    if not USE_TWILIO:
        log("SMS skipped: USE_TWILIO is False")
        return
    try:
        import requests
        r = requests.post(
            f"https://api.twilio.com/2010-04-01/Accounts/{TWILIO_SID}/Messages.json",
            auth=(TWILIO_SID, TWILIO_TOKEN),
            data={"From": TWILIO_FROM, "To": TWILIO_TO, "Body": body}, timeout=15)
        log(f"Twilio: {r.status_code}")
    except Exception as e:
        log(f"SMS FAILED: {type(e).__name__} {e}")

@app.route("/")
def home():
    return send_from_directory(HERE, "form.html")

@app.route("/lead", methods=["POST"])
def lead():
    d = request.get_json(force=True, silent=True) or {}
    required = ["name", "phone", "address", "service"]
    missing = [k for k in required if not str(d.get(k, "")).strip()]
    if missing:
        return jsonify(error="missing " + ", ".join(missing)), 400

    # strip anything odd and cap the length so the file stays clean
    for k, v in list(d.items()):
        d[k] = str(v).strip()[:500] if isinstance(v, str) else v
    d["when"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

    dup = save_lead(d)
    log(f"NEW LEAD {d['name']} {d['phone']} {SERVICE_LABELS.get(d['service'])} "
        f"${d['quote_low']}-${d['quote_high']}{' DUPLICATE PHONE' if dup else ''}")

    summary = (f"Quoted estimate: ${d['quote_low']} - ${d['quote_high']}\n"
               f"Service: {SERVICE_LABELS.get(d['service'], d['service'])}\n"
               f"Property: {STOREY_LABELS.get(d['storeys'], d['storeys'])}, "
               f"{d['windows']} windows, {d['gutters']} ft gutters\n"
               f"Address: {d['address']}\n"
               f"Phone: {d['phone']}\nEmail: {d['email'] or '-'}\n"
               f"Notes: {d['notes'] or '-'}\n\n"
               f"Reply within 15 minutes — that is what wins the job.\n"
               f"Next: text them the firm price and offer two time slots.")

    email(YOUR_EMAIL, f"LEAD: {d['name']} — ${d['quote_low']}-${d['quote_high']}", summary)
    sms(f"LEAD {d['name']} ${d['quote_low']}-${d['quote_high']} "
        f"{SERVICE_LABELS.get(d['service'], d['service'])}\n{d['phone']}\n{d['address']}")

    if SEND_CUSTOMER_EMAIL and d["email"]:
        email(d["email"], f"Your {BUSINESS_NAME} quote",
              f"Hi {d['name']},\n\nThanks for the details. Based on what you sent, the estimate is "
              f"${d['quote_low']} - ${d['quote_high']}.\n\n"
              f"I'll confirm the firm price and text you two time slots shortly.\n\n"
              f"{BUSINESS_NAME}\n{YOUR_PHONE}")

    return jsonify(ok=True, quote_low=d["quote_low"], quote_high=d["quote_high"])

if __name__ == "__main__":
    log("Quote funnel started on http://localhost:5000")
    app.run(host="0.0.0.0", port=5000)

