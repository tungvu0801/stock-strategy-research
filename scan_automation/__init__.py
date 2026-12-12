"""Train 2 scan automation: the producer that saves one market scan document and its status file.

T2_API_CONTRACT r1, section 2.5. Run by the operating system's scheduled task (scripts/install_market_scan_task.ps1),
never inside the API process; it reaches no order, account, broker or network module.
"""
