# TXN Generator

Generates realistic transaction data at a configurable TPS with a live web UI.

## Setup

1. Install Python dependencies:
```
pip install flask flask-cors
```

2. Run the server:
```
cd txn_generator
python server.py
```

3. Open your browser at:
```
http://localhost:5000
```

## Usage

- Enter any TPS value (e.g. 30, 360, 1000) in the input box
- Click **Start** — generation begins immediately
- Use **Update TPS** to change the rate while running (no restart needed)
- Click **Stop** to halt — the program will NOT stop on its own
- Each run creates a NEW file in the `output/` folder named:
  `transactions_YYYYMMDD_HHMMSS.txt`

## Output Format

Pipe-delimited (`|`) text file.
First line is the header row with all column names.
Each subsequent line is one transaction.

## File Structure

```
txn_generator/
├── generator.py       ← Core transaction generation logic
├── server.py          ← Flask API server
├── requirements.txt   ← Python dependencies
├── static/
│   └── index.html     ← Live web UI
└── output/            ← Generated transaction files (auto-created)
```

## Notes

- `tran_data_req` is always empty
- `bank_name`, `issuing_bank`, `sponsor_bank` are always SBI / STATE BANK OF INDIA
- `merchant_id` and `transaction_id` are always picked as a pair from the provided 10×10 list
- `card_type` drives currency: Domestic → INR, International → USD
- `settlement_date` and `batch_id` always reflect the current run date
