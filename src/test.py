import json
import yaml
import os
import requests
from datetime import datetime, timedelta

# ====================== CONFIG ======================
script_dir = os.path.dirname(os.path.abspath(__file__))
PATH_credential = os.path.join(script_dir, 'loginDetails.yml')

# Load credentials
with open(PATH_credential, 'r') as f:
    conf = yaml.safe_load(f)          # safer than FullLoader

credentials = conf['credentials']
apiusername   = credentials['apiusername']
apipass       = credentials['apipass']
apiclientid   = credentials['apiclientid']
apiloginurl   = credentials['apiloginurl']
apiisloginurl = credentials['apiisloginurl']
apiregisterurl = credentials['apiregisterurl']
apitrendurl   = credentials['apitrendurl']

print(f"✅ Credentials loaded from: {PATH_credential}")

# ====================== HELPER ======================
def convert_datetime(input_str):
    """Convert yyyymmddHHMM to ISO format with correct timezone (CET/CEST)"""
    if len(input_str) == 12:
        dt = datetime.strptime(input_str, "%Y%m%d%H%M")
    elif len(input_str) == 8:
        dt = datetime.strptime(input_str, "%Y%m%d")
    else:
        return input_str

    # Simple DST check for Sweden (last Sunday March → last Sunday October)
    year = dt.year
    dst_start = datetime(year, 3, 31) - timedelta(days=dt.weekday() - 6 if dt.weekday() >= 6 else 7)
    while dst_start.weekday() != 6:
        dst_start -= timedelta(days=1)
    dst_end = datetime(year, 10, 31) - timedelta(days=dt.weekday() - 6 if dt.weekday() >= 6 else 7)
    while dst_end.weekday() != 6:
        dst_end -= timedelta(days=1)

    tz_offset = 2 if dst_start <= dt <= dst_end else 1   # +02:00 or +01:00
    return dt.strftime(f"%Y-%m-%dT%H:%M:00.000000+0{tz_offset}:00")

# ====================== API FUNCTIONS ======================
def api_login():
    payload = json.dumps({
        "clientId": apiclientid,
        "userName": apiusername,
        "password": apipass
    })
    headers = {'Content-Type': 'application/json'}

    r = requests.post(apiloginurl, headers=headers, data=payload, timeout=15, verify=False)
    r.raise_for_status()
    data = r.json()
    return data['SecurityToken'], data['SessionID']


def islogin(security_token, session_id):
    payload = json.dumps({"securityToken": security_token, "millisecondsTimeOut": 200})
    headers = {
        'x-clientID': apiclientid,
        'x-sessionID': session_id,
        'x-securityToken': security_token,
        'Content-Type': 'application/json'
    }
    r = requests.post(apiisloginurl, headers=headers, data=payload, timeout=10, verify=False)
    return r.text.strip().lower() == "true"


def register(security_token, session_id, signals):
    payload = json.dumps({
        "clientId": apiclientid,
        "sessionId": session_id,
        "securityToken": security_token,
        "signalNames": signals
    })
    headers = {
        'x-clientID': apiclientid,
        'x-sessionID': session_id,
        'x-securityToken': security_token,
        'Content-Type': 'application/json'
    }
    r = requests.post(apiregisterurl, headers=headers, data=payload, timeout=10, verify=False)
    r.raise_for_status()
    values = r.json().get('values', [])
    extracted = [{'key': v['key'], 'value': v['value'], 'unit': v.get('unit')} for v in values]
    return json.dumps(extracted, indent=2, ensure_ascii=False)


def trend_data(security_token, session_id, signals, startdate, enddate, maxresult=20):
    payload = json.dumps({
        "securityToken": security_token,
        "TagNames": signals,
        "StartDate": convert_datetime(startdate),
        "EndDate": convert_datetime(enddate),
        "MaxResult": maxresult
    })
    headers = {
        'x-clientID': apiclientid,
        'x-sessionID': session_id,
        'x-securityToken': security_token,
        'Content-Type': 'application/json; charset=utf-8',
        'Cache-Control': 'no-cache'
    }
    r = requests.post(apitrendurl, headers=headers, data=payload, timeout=15, verify=False)
    r.raise_for_status()
    return r.json()   # return as dict for easier debugging



# ====================== SIMPLE TEST ======================
if __name__ == "__main__":
    print("=== Styrportalen API Connection Test ===\n")

    try:
        print("1. Logging in...")
        security_token, session_id = api_login()
        print("✅ Login successful")
        print(f"   Session ID : {session_id[:40]}...")

        print("\n2. Checking islogin...")
        if islogin(security_token, session_id):
            print("✅ Still logged in")
        else:
            print("⚠️  islogin returned False")

        # === CHANGE THESE TO REAL SIGNAL NAMES FROM YOUR SYSTEM ===
        test_signals = ["KTH_A0043032_RU350_350_GT101_MV", "KTH_A0043032_RU350_350_GQ101_MV"]   # ← Put your actual sensor names here

        print(f"\n3. Getting current values for: {test_signals}")
        current_values = register(security_token, session_id, test_signals)
        print("Current register values:")
        print(current_values)

        print("\n4. Getting trend data (last 6 hours)")
        end_str = datetime.now().strftime("%Y%m%d%H%M")
        start_str = (datetime.now() - timedelta(hours=6)).strftime("%Y%m%d%H%M")

        trend_result = trend_data(security_token, session_id, test_signals, start_str, end_str, maxresult=50)
        print(f"✅ Received trend data for {len(trend_result)} sensor(s)")

        # Optional: save to file for inspection
        with open("trend_test.json", "w", encoding="utf-8") as f:
            json.dump(trend_result, f, indent=2, ensure_ascii=False)
        print("   → Saved to trend_test.json")

    except requests.exceptions.Timeout:
        print("❌ Timeout: Could not connect to the API server (super8.styrportalen.se)")
        print("   → Most likely a proxy / firewall / WSL networking issue")
    except requests.exceptions.ConnectionError:
        print("❌ Connection Error: Cannot reach super8.styrportalen.se")
    except requests.exceptions.HTTPError as e:
        print(f"❌ HTTP Error: {e.response.status_code} - {e.response.text[:300]}")
    except KeyError as e:
        print(f"❌ Missing key in response or YAML: {e}")
    except Exception as e:
        print(f"❌ Unexpected error: {e}")