import os
from flask import Flask, Response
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

def get_headers():
    return {
        "accept": "*/*",
        "authorization": f"Bearer {TOKEN}",
        "content-type": "application/json",
        "origin": "https://" + SUB + DOMAIN + ":5174",
        "referer": "https://" + SUB + DOMAIN + ":5174/",
        "user-agent": "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36"
    }

def find_values(obj, key):
    results = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == key and v is not None:
                results.append(float(v))
            else:
                results.extend(find_values(v, key))
    elif isinstance(obj, list):
        for item in obj:
            results.extend(find_values(item, key))
    return results

@app.route('/')
def get_alaap_status():
    if not TOKEN:
        xml_err = '<?xml version="1.0" encoding="utf-8"?><response><error>1</error><balanceString>Token Missing</balanceString></response>'
        return Response(xml_err, mimetype='text/xml')

    payload = {"idPartner": PARTNER_ID}
    try:
        min_res = requests.post(MINUTE_URL, json=payload, headers=get_headers(), timeout=15, verify=False)
        min_data = min_res.json()
        
        mins = find_values(min_data, "balanceAfter")
        remaining_min = sum(m for m in mins if m > 0)

        bal_res = requests.post(BALANCE_URL, json=payload, headers=get_headers(), timeout=15, verify=False)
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
