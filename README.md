# Kwork Agent
Local Windows agent for evaluating Kwork projects with Ollama, preparing and submitting offers, and sending Telegram notifications for active orders.

## Setup
Install Python, Chrome, and Ollama. From the repository root, create the environment next to the checkout:
```powershell
py -m venv ..\.venv
& ..\.venv\Scripts\python.exe -m pip install -r requirements.txt
ollama pull hf.co/bartowski/Qwen2.5-Coder-7B-Instruct-abliterated-GGUF:Q4_K_M
& ..\.venv\Scripts\python.exe kwork_cli.py login
```

## Run
```powershell
& ..\.venv\Scripts\python.exe -m unittest -v
& ..\.venv\Scripts\python.exe auto_kwork.py --limit 20
& ..\.venv\Scripts\python.exe telegram_orders.py setup
& ..\.venv\Scripts\python.exe telegram_orders.py test
& ..\.venv\Scripts\python.exe monitor_orders.py
```
Adding `--send` to `auto_kwork.py` submits real offers. The daily send limit is 20 in Moscow time. For scheduled execution on a new PC, register `run_auto.ps1` and `run_order_notifications.ps1` in Windows Task Scheduler. The local browser profile, SQLite state, logs, and Telegram credentials are created on each PC.
