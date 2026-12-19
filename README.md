<div align="center">

#  UPI Sentinel

**Risk analyzer for UPI transactions**

*The system flags and explains. The analyst decides.*

`FastAPI` · `React` · `PostgreSQL` · `scikit-learn` · `Docker`

</div>

---

## Overview

UPI Sentinel is an investigation workbench, not a fraud predictor. It ranks suspicious transactions by urgency, shows exactly **why** each one was flagged, and keeps a tamper-evident record of every analyst decision.

> It Runs on **synthetic data only**. A risk score means "look at this first", never "this is fraud".

## Working Principle:


Transaction → Features → Rules + Anomaly model → Risk score + reasons
            → Alert (score ≥ 40) → Analyst review → Decision → Audit trail

           
<div>

            
| Step | What happens |
|---|---|
| **1. Detect** | 14 transparent rules plus an Isolation Forest model look for unusual amounts, new payees or devices, odd hours, bursts, mule cash-outs and repeated collect requests |
| **2. Score** | Each transaction gets 0–100. Alerts start at 40, High priority at 70 |
| **3. Explain** | Every case lists each triggered indicator, the evidence and its points, so the score is fully traceable |
| **4. Investigate** | Analysts work cases through *New → Under review → Confirmed / False positive / Escalated*, with a required note |
| **5. Audit** | Every action is logged with who, what, when, why and rule version, and hash-chained with SHA-256 so edits can be detected |

Each transaction is scored using only what was known **before** it happened, so no future data leaks in.
</div>
<div>

## User Guide:

1. **Sign in** as Analyst or Supervisor. Wrong password? Click *Forgot password?* to see it.
2. **Alert queue** lists suspicious transactions, highest score first. Click a row to open a case.
3. **Read the evidence table** to see which indicators triggered the alert and how many points each added.
4. **Analyst:** Start review, then escalate or close the case with a written note (15+ characters).
5. **Supervisor:** decides escalated cases as Confirmed suspicious or False positive.
6. **Audit trail** records every decision. Use *Verify* to check the chain is intact.
 
</div>            
<div>  

## Features:

-  Alert queue with filters and search
-  Case page: evidence table, account profile, linked accounts
-  Two roles: **Analyst** reviews and escalates, **Supervisor** decides escalated cases
-  Evaluation of precision, recall and alert load against planted fraud
-  One-click audit chain verification
</div>

<div>

## Sign in:

Choose **Analyst** or **Supervisor** and enter the password set by author. After a wrong attempt, **Forgot password?** shows it on screen.

- _**WORKFLOW**_:
1. **Sign in** as Analyst or Supervisor. Wrong password? Click *Forgot password?* to see it.
2. **Alert queue** lists suspicious transactions, highest score first. Click a row to open a case.
3. **Read the evidence table** to see which indicators triggered the alert and how many points each added.
4. **Analyst:** Start review, then escalate or close the case with a written note (15+ characters).
5. **Supervisor:** decides escalated cases as Confirmed suspicious or False positive.
6. **Audit trail** records every decision. Use *Verify* to check the chain is intact.
</div>

<div>
            
## Run it:
TRY LIVE:** https://upi-sentinel-qnr4.onrender.com/
```bash
# Backend
cd backend && pip install -r requirements-dev.txt
uvicorn app.main:app --reload

# Frontend (second terminal)
cd frontend && npm install && npm run dev
```
</div>
