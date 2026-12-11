import os
import time
from datetime import datetime, timezone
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
    res = requests.post(
        LOGIN_URL,
        json={"email": EMAIL, "password": PASSWORD},
        headers=login_headers,
        timeout=15,
        verify=False
    )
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


def find_values(obj, key):
    results = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == key and v is not None:
                try:
                    cleaned = str(v).replace("৳", "").replace("BDT", "").replace(",", "").strip()
                    results.append(float(cleaned))
                except ValueError:
                    pass
            else:
                results.extend(find_values(v, key))
    elif isinstance(obj, list):
        for item in obj:
            results.extend(find_values(item, key))
    return results


def find_raw_values(obj, keys):
    results = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in keys and v is not None:
                results.append(v)
            else:
                results.extend(find_raw_values(v, keys))
    elif isinstance(obj, list):
        for item in obj:
            results.extend(find_raw_values(item, keys))
    return results


def format_validity(data_obj):
    date_keys = [
        "expireDate", "expiresAt", "expiryDate", "validTill",
        "endDate", "expirationDate", "expires_at", "expire_date"
    ]
    for raw_val in find_raw_values(data_obj, date_keys):
        s = str(raw_val).strip()
        if not s:
            continue
        for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d", "%d %b %Y", "%d-%m-%Y", "%Y/%m/%d"):
            try:
                dt = datetime.strptime(s[:19], fmt)
                today_bd = datetime.now(timezone.utc).astimezone().date()
                days_left = (dt.date() - today_bd).days
                if days_left > 0:
                    return f"{days_left}d left"
                elif days_left == 0:
                    return "Exp today"
                return f"Exp {dt.strftime('%d %b')}"
            except ValueError:
                continue
        return f"Exp {s[:10]}"

    return None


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

        min_res = requests.post(
            MINUTE_URL,
            json=payload,
            headers=get_headers(token),
            timeout=15,
            verify=False
        )

        if min_res.status_code != 200:
            token = get_valid_token(force_refresh=True)
            min_res = requests.post(
                MINUTE_URL,
                json=payload,
                headers=get_headers(token),
                timeout=15,
                verify=False
            )

        min_data = min_res.json()
        mins = find_values(min_data, "balanceAfter")

        valid_mins = [m for m in mins if m > 0]
        remaining_min = max(valid_mins) if valid_mins else 0.0

        bal_res = requests.post(
            BALANCE_URL,
            json=payload,
            headers=get_headers(token),
            timeout=15,
            verify=False
        )
        bal_data = bal_res.json()

        bdt_balance = 0.0
        if isinstance(bal_data, (int, float)):
            bdt_balance = float(bal_data)
        else:
            candidate_keys = [
                "topUpBalance",
                "topupBalance",
                "top_up_balance",
                "balance",
                "amount",
                "walletBalance",
                "credit"
            ]
            for key in candidate_keys:
                vals = find_values(bal_data, key)
                if vals:
                    bdt_balance = vals[0]
                    break

        validity_text = format_validity(min_data) or format_validity(bal_data)

        if validity_text:
            status_text = f"{remaining_min:.2f} Min | {bdt_balance:.2f} BDT | {validity_text}"
        else:
            status_text = f"{remaining_min:.2f} Min | {bdt_balance:.2f} BDT"

        xml_output = f'<?xml version="1.0" encoding="utf-8"?><response><error>0</error><balanceString>{status_text}</balanceString></response>'
        return Response(xml_output, mimetype='text/xml')

    except Exception:
        xml_err = '<?xml version="1.0" encoding="utf-8"?><response><error>1</error><balanceString>Error</balanceString></response>'
        return Response(xml_err, mimetype='text/xml')


if __name__ == '__main__':
    port = int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port)
