import os
from flask import Flask
import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

app = Flask(__name__)

# আসল API এন্ডপয়েন্ট লিংকসমূহ (অবশ্যই পুরো লিংক থাকতে হবে)
BALANCE_URL = "https://alaapcloud.gov.bd"
MINUTE_URL = "https://alaapcloud.gov.bd"
PARTNER_ID = 1788

# Render-এর Environment Variables থেকে টোকেন নেবে
TOKEN = os.environ.get("ALAAP_TOKEN", "")

@app.route('/')
def get_alaap_status():
    if not TOKEN:
        return "Token Missing", 400

    headers = {
        "accept": "*/*",
        "authorization": f"Bearer {TOKEN}",
        "content-type": "application/json",
        "origin": "https://alaapcloud.gov.bd",
        "referer": "https://alaapcloud.gov.bd",
        "user-agent": "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36"
    }
    payload = {"idPartner": PARTNER_ID}

    try:
        # ১. অবশিষ্ট মিনিট (Talktime) সংগ্রহ
        min_res = requests.post(MINUTE_URL, json=payload, headers=headers, timeout=10, verify=False)
        min_data = min_res.json()
        
        remaining_min = 0.0
        if isinstance(min_data, list):
            for item in min_data:
                if item.get("uom") == "TF_min":
                    remaining_min += float(item.get("balanceAfter", 0))

        # ২. টাকার ব্যালেন্স (TopUp) সংগ্রহ
        bal_res = requests.post(BALANCE_URL, json=payload, headers=headers, timeout=10, verify=False)
        bal_data = bal_res.json()
        
        bdt_balance = 0.0
        if isinstance(bal_data, dict):
            bdt_balance = float(bal_data.get("balance", bal_data.get("amount", 0)))
        elif isinstance(bal_data, (int, float)):
            bdt_balance = float(bal_data)

        # Groundwire অ্যাপে দেখানোর ফরম্যাট
        return f"{remaining_min:.2f} Min | {bdt_balance:.2f} BDT", 200

    except Exception as e:
        return "Token Expired / Error", 500

if __name__ == '__main__':
    port = int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port)
