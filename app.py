import os
from flask import Flask
import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

app = Flask(__name__)

SUB = "ippbx."
DOMAIN = "alaapcloud.gov.bd"
BASE_URL = "https://" + SUB + DOMAIN

BALANCE_URL = BASE_URL + "/FREESWITCHREST/user/DashBoard/getBalance"
MINUTE_URL = BASE_URL + "/FREESWITCHREST/package/getPurchaseForPartner"
PARTNER_ID = 1788

TOKEN = os.environ.get("ALAAP_TOKEN", "").strip()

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
        min_res = requests.post(MINUTE_URL, json=payload, headers=headers, timeout=15, verify=False)
        min_data = min_res.json()
        
        remaining_min = 0.0
        # যদি সরাসরি লিস্ট হয় অথবা ডিকশনারির ভেতরে লিস্ট থাকে
        items = min_data if isinstance(min_data, list) else (min_data.get("data") or min_data.get("content") or [])
        
        if isinstance(items, list):
            for item in items:
                if isinstance(item, dict) and "balanceAfter" in item:
                    val = float(item.get("balanceAfter", 0))
                    if val > 0:
                        remaining_min += val

        # ২. টাকার ব্যালেন্স (TopUp) সংগ্রহ
        bal_res = requests.post(BALANCE_URL, json=payload, headers=headers, timeout=15, verify=False)
        bal_data = bal_res.json()
        
        bdt_balance = 0.0
        if isinstance(bal_data, dict):
            bdt_balance = float(bal_data.get("balance", bal_data.get("amount", bal_data.get("data", 0))))
        elif isinstance(bal_data, (int, float)):
            bdt_balance = float(bal_data)

        return f"{remaining_min:.2f} Min | {bdt_balance:.2f} BDT", 200

    except Exception as e:
        return f"Error: {str(e)}", 500

if __name__ == '__main__':
    port = int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port)
