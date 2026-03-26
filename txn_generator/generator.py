"""
Transaction Generator — Production Grade
=========================================
Uniqueness strategy:
  - id               : atomic counter (monotonic, never repeats)
  - rrn_number       : atomic counter, zero-padded to 12 digits (never repeats)
  - stan             : atomic counter mod 999999, wraps but stays correct ISO 8583
  - auth_code        : atomic counter encoded base-36, 6 chars, never repeats
  - transaction_uuid : uuid4 (RFC-4122, astronomically unique)
  - transaction_number: atomic counter with prefix, never repeats
  - pan_encrypted    : SHA-256(bin + last4 + uuid_salt), unique per txn always
  - terminal_id      : random — intentionally CAN repeat (same terminal, many txns)
  - card_number      : random — intentionally CAN repeat (same card, many txns)
  - merchant_id/tid  : intentionally CAN repeat (same merchant, many txns)
"""

import random
import uuid
import hashlib
import time
import os
import json
from datetime import datetime, timezone, timedelta
from threading import Thread, Event, Lock
import sys


# ── Thread-safe atomic counter ───────────────────────────────────────────────

class AtomicCounter:
    def __init__(self, start: int = 1):
        self._val = start
        self._lock = Lock()

    def next(self) -> int:
        with self._lock:
            v = self._val
            self._val += 1
            return v


# ── Module-level counters — persist for entire process lifetime ──────────────
_id_ctr      = AtomicCounter(100_000_000)
_rrn_ctr     = AtomicCounter(1)
_stan_ctr    = AtomicCounter(1)
_auth_ctr    = AtomicCounter(1)
_txnnum_ctr  = AtomicCounter(1)


def _next_id() -> int:
    return _id_ctr.next()

def _next_rrn() -> str:
    return str(_rrn_ctr.next()).zfill(12)

def _next_stan() -> str:
    seq = _stan_ctr.next()
    return str(seq % 999999 or 999999).zfill(6)

def _next_auth() -> str:
    n = _auth_ctr.next()
    chars = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    result = []
    while n:
        result.append(chars[n % 36])
        n //= 36
    return "".join(reversed(result)).zfill(6)

def _next_txn_number() -> str:
    return f"BFDSPOS{str(_txnnum_ctr.next()).zfill(10)}"

def _make_pan_encrypted(bin_num: str, last4: str, salt: str) -> str:
    raw = f"{bin_num}{last4}{salt}"
    return "ENC" + hashlib.sha256(raw.encode()).hexdigest()[:20].upper()


# ── Unified Merchant Data — keyed by merchant_id ─────────────────────────────
# Each entry: name, category, mcc_code, mcc_desc, txn_ids (exactly 10)

MERCHANT_DATA = {
    "HITMPBPIJBKYH": {
        "name": "Reliance Retail",
        "category": "Retail Store",
        "mcc_code": "5411",
        "mcc_desc": "Grocery Stores",
        "txn_ids": [
            "HTX0168SE552GPPY11GC", "HTX2FYVK0D5E6U8MGJCE", "HTX3E5BTCAAR0QU6FW1Z",
            "HTX3KNDSYATITU0WLUQ9", "HTXCNC3PKEXR589U0SPA", "HTXPFKSQG0XH7JWUNNO1",
            "HTXPPVOD9O0YFDG03B2D", "HTXW5716G3UBPRXN9A8F", "HTXX1BZ0E17SITDJ73C0",
            "HTXZP0T5Y7SG6CICD0XY"
        ]
    },
    "HITMMKQ75QKJV": {
        "name": "Tata Electronics",
        "category": "Electronics",
        "mcc_code": "5732",
        "mcc_desc": "Electronics Stores",
        "txn_ids": [
            "HTX1J84DR472OZSS86ZK", "HTX88YS257S5KM88G23F", "HTX8RYQWW48XO1T6UOKH",
            "HTX9L1WCAP35BIYKWE3E", "HTXID6PDH17F8ZU3NMA5", "HTXKO6STO609LTLJW57L",
            "HTXQ63V7VLXYUXP2RUQJ", "HTXQ7AH08I2GJGV0OIGA", "HTXTEPG4ADKDSQE2FDE0",
            "HTXTGVH2BPGWVF798X8S"
        ]
    },
    "HITMGDVAS99KI": {
        "name": "Swiggy Foods",
        "category": "Food Delivery",
        "mcc_code": "5812",
        "mcc_desc": "Eating Places",
        "txn_ids": [
            "HTX1UU4U2L2NEDX07H39", "HTXBTSD899EXH59F0RPZ", "HTXCX62NHF31KZ826K2D",
            "HTXFQDEDZD3SBY1L30JK", "HTXIWFHKCO8M45FTNZN9", "HTXIWG6APNH53CUB4L01",
            "HTXJDRM0WEOSUF8IPAFI", "HTXMTH63RF17HUPTRN66", "HTXUYAST2P9XW45I3FR5",
            "HTXZCTYOATA80YQAMMX5"
        ]
    },
    "HITM2XF89MQ7F": {
        "name": "Zomato Services",
        "category": "Food Delivery",
        "mcc_code": "5812",
        "mcc_desc": "Eating Places",
        "txn_ids": [
            "HTX0ZHY1BOPS203TE3R1", "HTX1Z1K570RMAKX0MGCK", "HTX21KFSGVVCJBKCLULP",
            "HTXD294NJ31MASN9VD48", "HTXJIW45FHLTILCJ23ZH", "HTXJKKHMAB5FQ7TUGOW0",
            "HTXK1B97UIJ4WECGZZSW", "HTXKMYSJGJWM6IU6AUK9", "HTXMBWK91C55CS4CK2Y6",
            "HTXRK6TWZHXI0W6L5PYR"
        ]
    },
    "HITMNQ7SHMDKM": {
        "name": "Croma Store",
        "category": "Electronics",
        "mcc_code": "5732",
        "mcc_desc": "Electronics Stores",
        "txn_ids": [
            "HTX29ZJOLHJRA7WT3QHL", "HTX3OUE51GXGVOET0J60", "HTX3UVU1JFL62492VYCC",
            "HTX6VN2GR90QQIVKLPQD", "HTXAWYIGZOSCN30K4TUO", "HTXBKE1KU9Q631PSRLM6",
            "HTXDWDHIG1U9GLTOS0B2", "HTXJ34ICGDPU9N89FPBF", "HTXN5GIN3TQENU61M6UF",
            "HTXXRUB168BE2M8Q4LKN"
        ]
    },
    "HITMKD8TLKUNB": {
        "name": "Flipkart Online",
        "category": "Ecommerce",
        "mcc_code": "5942",
        "mcc_desc": "Book Stores",
        "txn_ids": [
            "HTX09PC8EE9YMZR5I7IC", "HTX0NXD2NS1GBYZ4C6LG", "HTX1R72J95TABIAW4JGB",
            "HTX3NOXJRI3W470XQTDC", "HTX7C4I7GMTDHGM34XRP", "HTXDBF0E244XM9VXTJSP",
            "HTXIX3VOUX0Z3DEUQ5JJ", "HTXLSTAFDV22QHIPBGDC", "HTXNN5T5U8YRCN58KIS0",
            "HTXNQ9AP5GQPYU0HMFJ2"
        ]
    },
    "HITMHT92Y6KGH": {
        "name": "Amazon Seller",
        "category": "Ecommerce",
        "mcc_code": "5942",
        "mcc_desc": "Book Stores",
        "txn_ids": [
            "HTX2KARV0F2TR8HQ2WXE", "HTX3GXODYR7R6Z177LH8", "HTXDQ6G19NI0L9HFAZD0",
            "HTXEY4OSIV0J3MC46NLD", "HTXG0K5RYKJJN3C65GI3", "HTXRB73WCF1APSWU0500",
            "HTXRKZTFM2UGRFAU1J2M", "HTXRZ5PQZ8Y52U00VC9L", "HTXTV8IEJJ2PVVE9GEU2",
            "HTXZWAXLEQT5X46KWTKG"
        ]
    },
    "HITMIZ0DQK370": {
        "name": "BigBasket Grocery",
        "category": "Grocery",
        "mcc_code": "5411",
        "mcc_desc": "Grocery Stores",
        "txn_ids": [
            "HTX6UW9GAU5E90B9ZL9R", "HTX7LAW0F3PQ93HJ0UYV", "HTXCGYVP9N7YZN0M3XJQ",
            "HTXCJ0YYWJ8XKBKFKEKZ", "HTXJ8OREPTCZN91M1LW1", "HTXLEG09M2RCOALQAG0I",
            "HTXRP4KOM5YPKOYVGLQR", "HTXTY89WUK8Z4NXKXNWC", "HTXUN936LI43HNZV9DRI",
            "HTXVDYWS7XCHWSTHPY9B"
        ]
    },
    "HITMMU9OBD3RA": {
        "name": "DMart Retail",
        "category": "Supermarket",
        "mcc_code": "5411",
        "mcc_desc": "Grocery Stores",
        "txn_ids": [
            "HTX2Y8199EILS172DTH7", "HTX3HEQ02RLDRPQN80T1", "HTX4ZKT9F32PIF8X91TC",
            "HTX9EGE8H9NF30CJRO6A", "HTXADUSMPMWMJAVM9X9N", "HTXB593HY4VAAAV1QEK7",
            "HTXBOZDXJPM9FJ5OEYDG", "HTXBW4XBJW65FPISAHER", "HTXDU6GE963J5SJG522V",
            "HTXP4VRT6U0DV86C6JKB"
        ]
    },
    "HITM0XRO6X2AB": {
        "name": "Nykaa Beauty",
        "category": "Beauty",
        "mcc_code": "5977",
        "mcc_desc": "Cosmetic Stores",
        "txn_ids": [
            "HTX1QBSQTQ3V5S998IZV", "HTX3D6JSAG4D90BF6517", "HTX60DJNQQU0XYNSA6P0",
            "HTXF5IY4Z4KGCGA86C6Y", "HTXHOF1JUXMYB46GLLDO", "HTXKRMWE2STUTRE6GGB9",
            "HTXLPIRDVKGRGTMZ56J1", "HTXSNQ1Q4L561B540HRZ", "HTXX9R7V40HSXUDLZ0N1",
            "HTXXEM4I08BWTD3U3Z3O"
        ]
    },
}

_MERCHANT_KEYS = list(MERCHANT_DATA.keys())

CARD_NETWORKS  = ["VISA", "MASTERCARD", "RUPAY", "AMEX"]
CARD_PRODUCTS  = ["CLASSIC", "PLATINUM", "GOLD"]
RESPONSE_DESCS = ["Approved", "Transaction Approved", "Approved by Issuer", "Success", "Authorized"]
INTL_COUNTRIES = ["US", "GB", "AE", "SG", "AU", "DE", "FR", "JP", "CA", "NL"]
INDIAN_ZIPS    = [
    "110001","400001","560001","600001","700001","500001","380001","411001",
    "302001","226001","781007","641001","800001","201301","462001","682001",
    "440001","160017","248001","302017"
]

COLUMNS = [
    "id","created_at","created_by","modified_at","modified_by","card_type","auth_code","bin",
    "card_country","card_network","card_number","card_product","credit_debit","hold_date",
    "mcc_code","mcc_desc","merchant_category","merchant_id","merchant_name","mti","pan_encrypted",
    "pin_flag","plastic_type","pos_entry_description","pos_entry_mode","processing_code",
    "release_date","response_code","response_desc","reversal_status","rrn_number",
    "settlement_date","terminal_id","transaction_amount","transaction_currency","transaction_id",
    "transaction_number","transaction_type","transaction_uuid","txn_date_time","zip_code",
    "bank_name","batch_id","fallback_ind","sponsor_bank","stan","time","date","org_type",
    "country_currencies","exchange_rate","local_txn_amount","local_txn_currency","tran_amt",
    "updated_at","alert_action","alert_count","alert_status","fallback_status","issuing_bank",
    "remarks","rule_category","txn_status","user_id","failure_reason","acquirer_country_code",
    "payer_account_number","payer_account_type","payer_ifsc","payer_vpa","tran_data_req",
    "tip_amount","is_fraud_processed","fraud_process_updated_at"
]


def _random_past_datetime() -> datetime:
    """Return a random datetime within the last 30 days (UTC)."""
    now = datetime.now(timezone.utc)
    seconds_in_30_days = 30 * 24 * 3600
    offset = random.randint(0, seconds_in_30_days)
    return now - timedelta(seconds=offset)


def generate_transaction() -> str:
    # Random datetime in last 30 days — used for all date/time fields
    txn_dt    = _random_past_datetime()
    ts_main   = txn_dt.strftime("%Y-%m-%d %H:%M:%S.%f")[:-1]
    ts_fraud  = txn_dt.strftime("%Y-%m-%d %H:%M:%S.%f")
    today_str = txn_dt.strftime("%Y-%m-%d")
    batch_id  = txn_dt.strftime("%Y%m%d_000000")

    # Unique per transaction — counter-backed
    rec_id     = _next_id()
    rrn        = _next_rrn()
    stan       = _next_stan()
    auth_code  = _next_auth()
    txn_number = _next_txn_number()
    txn_uuid   = str(uuid.uuid4())

    # Merchant — all fields from unified map
    merchant_id   = random.choice(_MERCHANT_KEYS)
    merchant      = MERCHANT_DATA[merchant_id]
    txn_id        = random.choice(merchant["txn_ids"])
    merchant_name = merchant["name"]
    mcc_code      = merchant["mcc_code"]
    mcc_desc      = merchant["mcc_desc"]
    merch_cat     = merchant["category"]

    # Card
    card_type    = random.choice(["Domestic", "International"])
    card_network = random.choice(CARD_NETWORKS)
    bin_num      = str(random.randint(400000, 699999))
    last4        = str(random.randint(1000, 9999))
    card_number  = f"{bin_num}******{last4}"
    card_country = "IN" if card_type == "Domestic" else random.choice(INTL_COUNTRIES)
    card_product = random.choice(CARD_PRODUCTS)
    credit_debit = random.choice(["Credit", "Debit"])

    pan_enc     = _make_pan_encrypted(bin_num, last4, txn_uuid[:8])
    terminal_id = str(random.randint(10000000, 99999999))
    currency    = "INR" if card_type == "Domestic" else "USD"
    amount      = random.randint(100, 100000)
    local_amt   = amount * 100
    txn_status  = random.choice(["Success", "Failure"])
    resp_desc   = random.choice(RESPONSE_DESCS)
    zip_code    = random.choice(INDIAN_ZIPS)

    row = {
        "id": rec_id, "created_at": ts_main, "created_by": "", "modified_at": ts_main,
        "modified_by": "", "card_type": card_type, "auth_code": auth_code, "bin": bin_num,
        "card_country": card_country, "card_network": card_network, "card_number": card_number,
        "card_product": card_product, "credit_debit": credit_debit, "hold_date": "",
        "mcc_code": mcc_code, "mcc_desc": mcc_desc, "merchant_category": merch_cat,
        "merchant_id": merchant_id, "merchant_name": merchant_name, "mti": "0200",
        "pan_encrypted": pan_enc, "pin_flag": "Online PIN", "plastic_type": "EMV",
        "pos_entry_description": "EMV Chip", "pos_entry_mode": "051",
        "processing_code": "000000", "release_date": "", "response_code": "00",
        "response_desc": resp_desc, "reversal_status": "Non Reversal", "rrn_number": rrn,
        "settlement_date": today_str, "terminal_id": terminal_id,
        "transaction_amount": amount, "transaction_currency": currency,
        "transaction_id": txn_id, "transaction_number": txn_number,
        "transaction_type": "Sale", "transaction_uuid": txn_uuid,
        "txn_date_time": ts_main, "zip_code": zip_code, "bank_name": "SBI",
        "batch_id": batch_id, "fallback_ind": "N", "sponsor_bank": "STATE BANK OF INDIA",
        "stan": stan, "time": "", "date": "", "org_type": "POS",
        "country_currencies": "", "exchange_rate": "", "local_txn_amount": local_amt,
        "local_txn_currency": currency, "tran_amt": amount, "updated_at": ts_main,
        "alert_action": "", "alert_count": "", "alert_status": "",
        "fallback_status": "Non-Fallback", "issuing_bank": "SBI", "remarks": "",
        "rule_category": "", "txn_status": txn_status, "user_id": "", "failure_reason": "",
        "acquirer_country_code": "356", "payer_account_number": "", "payer_account_type": "",
        "payer_ifsc": "", "payer_vpa": "", "tran_data_req": "", "tip_amount": "",
        "is_fraud_processed": "t", "fraud_process_updated_at": ts_fraud,
    }

    return " | ".join(str(row[c]) for c in COLUMNS)


def header_line() -> str:
    return " | ".join(COLUMNS)


class TxnGenerator:
    def __init__(self, output_dir: str = "output"):
        self.output_dir   = output_dir
        self.tps          = 0
        self._stop_event  = Event()
        self._thread      = None
        self.current_file = None
        self.total_count  = 0
        self.running      = False
        os.makedirs(output_dir, exist_ok=True)

    def _new_file(self) -> str:
        ts   = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(self.output_dir, f"transactions_{ts}.txt")
        self.current_file = path
        with open(path, "w") as f:
            f.write(header_line() + "\n")
        return path

    def _write_status(self, path: str, running: bool):
        status = {
            "running": running, "tps": self.tps, "total": self.total_count,
            "file": os.path.basename(path) if path else "",
            "ts": datetime.now().isoformat()
        }
        tmp = os.path.join(self.output_dir, "status.json.tmp")
        dst = os.path.join(self.output_dir, "status.json")
        with open(tmp, "w") as sf:
            json.dump(status, sf)
        os.replace(tmp, dst)

    def _run(self):
        path = self._new_file()
        self.total_count = 0

        while not self._stop_event.is_set():
            tps = self.tps
            if tps <= 0:
                time.sleep(0.05)
                continue

            tick_start = time.perf_counter()

            batch = [generate_transaction() for _ in range(tps)
                     if not self._stop_event.is_set()]

            if batch:
                with open(path, "a", buffering=65536) as f:
                    f.write("\n".join(batch) + "\n")
                self.total_count += len(batch)
                self._write_status(path, running=True)

            elapsed = time.perf_counter() - tick_start
            sleep_for = 1.0 - elapsed
            if sleep_for > 0:
                time.sleep(sleep_for)

        self._write_status(path, running=False)

    def start(self, tps: int):
        if self.running:
            return
        self.tps = tps
        self._stop_event.clear()
        self._thread = Thread(target=self._run, daemon=True, name="txn-gen")
        self._thread.start()
        self.running = True

    def set_tps(self, tps: int):
        self.tps = tps

    def stop(self):
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=5)
        self.running = False


if __name__ == "__main__":
    tps = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    gen = TxnGenerator()
    gen.start(tps)
    print(f"Generating at {tps} TPS. Ctrl+C to stop.")
    try:
        while True:
            time.sleep(1)
            print(f"  Total: {gen.total_count:,}  |  File: {gen.current_file}")
    except KeyboardInterrupt:
        gen.stop()
        print(f"\nStopped. Total: {gen.total_count:,} transactions.")