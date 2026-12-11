import os
import time
from flask import Flask, Response
import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

app = Flask(__name__)

AUTH_DOMAIN = "www.alaapcloud.gov.bd"
LOGIN_URL = "https://" + AUTH_DOMAIN + "/AUTHENTICATION/auth/login"

PBX_DOMAIN = "ippbx.alaapcloud.gov.bd"
BALANCE_URL = "https://" + PBX_DOMAIN + "/FREESWITCHREST/user/DashBoard/getBalance"
MINUTE_URL = "https://" + PBX_DOMAIN + "/FREESWITCHREST/package/getPurchaseForPartner"

PARTNER_ID = 1788

EMAIL = os.environ.get("ALAAP_EMAIL", "").strip()
PASSWORD = os.environ.get("ALAAP_PASSWORD", "").strip()

cached_token = {"token": None, "expiry": 0}

def get_valid_token(force_refresh=False):
    now = time.time()
    if not force_refresh and cached_token["token"] and now < cached_token["expiry"]:
        return cached_token["token"]

    login_headers = {
        "Accept": "application/json, text/plain, */*",
        "Content-Type": "application/json",
        "Origin": "https://" + AUTH_DOMAIN,
        "Referer": "https://" + AUTH_DOMAIN + "/en/login",
        "User-Agent": "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36"
    }
    res = requests.post(LOGIN_URL, json={"email": EMAIL, "password": PASSWORD}, headers=login_headers, timeout=15, verify=False)
    data = res.json()
    token = data.get("token")
    if token:
        cached_token["token"] = token
        cached_token["expiry"] = now + (23 * 3600)
    return token

def get_headers(token):
    return {
        "accept": "*/*",
        "authorization": f"Bearer {token}",
        "content-type": "application/json",
        "origin": "https://" + PBX_DOMAIN + ":5174",
        "referer": "https://" + PBX_DOMAIN + ":5174/",
        "user-agent": "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36"
    }

def extract_active_minutes(obj):
    # লিস্ট আকারে প্যাকেজগুলো থাকলে কেবল ACTIVE বা সর্বশেষ প্যাকেজটি নেওয়া
    items = obj if isinstance(obj, list) else (obj.get("data") or obj.get("content") or [])
    if isinstance(items, list):
        active_total = 0.0
        found_active = False
        for item in items:
            if isinstance(item, dict) and item.get("uom") == "TF_min":
                status = str(item.get("status", "")).upper()
                val = float(item.get("balanceAfter", 0) or 0)
                if status == "ACTIVE":
                    active_total += val
                    found_active = True
        if found_active:
            return active_total
        # যদি status ফিল্ড না থাকে, তবে প্রথম (সর্বশেষ কেনা) TF_min প্যাকেজটি নেওয়া
        for item in items:
            if isinstance(item, dict) and item.get("uom") == "TF_min":
                val = float(item.get("balanceAfter", 0) or 0)
                if val > 0:
                    return val
    return 0.0

@app.route('/')
def get_alaap_status():
    if not EMAIL or not PASSWORD:
        xml_err = '<?xml version="1.0" encoding="utf-8"?><response><error>1</error><balanceString>Credentials Missing</balanceString></response>'
        return Response(xml_err, mimetype='text/xml')

    payload = {"idPartner": PARTNER_ID}
    try:
        token = get_valid_token()
        if not token:
            raise Exception("Login Failed")

        min_res = requests.post(MINUTE_URL, json=payload, headers=get_headers(token), timeout=15, verify=False)
        
        if min_res.status_code != 200:
            token = get_valid_token(force_refresh=True)
            min_res = requests.post(MINUTE_URL, json=payload, headers=get_headers(token), timeout=15, verify=False)

        min_data = min_res.json()
        remaining_min = extract_active_minutes(min_data)

        bal_res = requests.post(BALANCE_URL, json=payload, headers=get_headers(token), timeout=15, verify=False)
        bal_data = bal_res.json()
        
        bdt_balance = 0.0
        if isinstance(bal_data, dict):
            bdt_balance = float(bal_data.get("balance", bal_data.get("amount", 0)) or 0)
        elif isinstance(bal_data, (int, float)):
            bdt_balance = float(bal_data)

        status_text = f"{remaining_min:.2f} Min | {bdt_balance:.2f} BDT"
        xml_output = f'<?xml version="1.0" encoding="utf-8"?><response><error>0</error><balanceString>{status_text}</balanceString></response>'
        return Response(xml_output, mimetype='text/xml')

    except Exception as e:
        xml_err = '<?xml version="1.0" encoding="utf-8"?><response><error>1</error><balanceString>Error</balanceString></response>'
        return Response(xml_err, mimetype='text/xml')

if __name__ == '__main__':
    port = int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port)
