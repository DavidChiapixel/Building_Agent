import json
import time
import requests
import yaml
import os
from dataclasses import dataclass
from datetime import datetime, timezone

@dataclass
class ScadaSession:
    security_token: str | None = None
    session_id: str | None = None
    last_login_utc: datetime | None = None


class NordomaticClient:
    def __init__(
        self,
        client_id,
        username,
        password,
        login_url,
        islogin_url,
        register_url,
        read_url=None,
        trend_url=None,
        verify_ssl=False,
    ):
        self.client_id = client_id
        self.username = username
        self.password = password
        self.login_url = login_url
        self.islogin_url = islogin_url
        self.register_url = register_url
        self.read_url = read_url
        self.trend_url = trend_url
        self.verify_ssl = verify_ssl
        self.session = ScadaSession()

    def _headers(self):
        if not self.session.security_token or not self.session.session_id:
            raise RuntimeError("Not logged in")

        return {
            "x-clientID": self.client_id,
            "x-sessionID": self.session.session_id,
            "x-securityToken": self.session.security_token,
            "Content-Type": "application/json",
            "Cache-Control": "no-cache",
        }

    def login(self):
        payload = {
            "clientId": self.client_id,
            "userName": self.username,
            "password": self.password,
        }

        r = requests.post(
            self.login_url,
            headers={"Content-Type": "application/json"},
            data=json.dumps(payload),
            timeout=15,
            verify=self.verify_ssl,
        )
        r.raise_for_status()

        data = r.json()
        self.session.security_token = data["SecurityToken"]
        self.session.session_id = data["SessionID"]
        self.session.last_login_utc = datetime.now(timezone.utc)

        return self.session

    def is_logged_in(self):
        if not self.session.security_token or not self.session.session_id:
            return False

        payload = {
            "securityToken": self.session.security_token,
            "millisecondsTimeOut": 200,
        }

        try:
            r = requests.post(
                self.islogin_url,
                headers=self._headers(),
                data=json.dumps(payload),
                timeout=10,
                verify=self.verify_ssl,
            )
            r.raise_for_status()
            return r.text.strip().lower() == "true"
        except requests.RequestException:
            return False

    def ensure_login(self):
        if not self.is_logged_in():
            self.login()

    def register_signals(self, signal_names):
        self.ensure_login()

        payload = {
            "clientId": self.client_id,
            "sessionId": self.session.session_id,
            "securityToken": self.session.security_token,
            "signalNames": signal_names,
        }

        r = requests.post(
            self.register_url,
            headers=self._headers(),
            data=json.dumps(payload),
            timeout=15,
            verify=self.verify_ssl,
        )
        r.raise_for_status()

        values = r.json().get("values", [])
        return [
            {
                "key": v.get("key"),
                "value": v.get("value"),
                "rawvalue": v.get("rawvalue"),
                "unit": v.get("unit"),
                "quality": v.get("quality"),
                "formatter": v.get("formatter"),
            }
            for v in values
        ]
    def trend_data(self, signal_names, start_str, end_str, max_results=50):
        self.ensure_login()
        payload = {
            "securityToken": self.session.security_token,
            "TagNames": signal_names,
            "StartDate": self._convert_datetime(start_str),
            "EndDate": self._convert_datetime(end_str),
            "MaxResult": max_results,
        }
        r = requests.post(
            self.trend_url,
            headers=self._headers(),
            data=json.dumps(payload),
            timeout=30,
            verify=self.verify_ssl,
        )
        r.raise_for_status()
        return r.json()
    
# Load config (can still use yaml.safe_load)
conf = yaml.safe_load(open("loginDetails.yml"))
creds = conf["credentials"]

client = NordomaticClient(
    client_id=creds["apiclientid"],
    username=creds["apiusername"],
    password=creds["apipass"],
    login_url=creds["apiloginurl"],
    islogin_url=creds["apiisloginurl"],
    register_url=creds["apiregisterurl"],
    trend_url=creds["apitrendurl"],
)

current = client.register_signals(["KTH_A004...MV", "KTH_A004...MV"])
print(current)

trend = client.trend_data(
    signal_names=["KTH_A0043032_AS101_120_GT301_MV"],
    start_str="202604260000",
    end_str="202604270000",
)
