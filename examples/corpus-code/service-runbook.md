# Reporting Service Runbook (sample)

## Section 1. Installation

1.1. The reporting service is installed with the script below. Run it from the root of the repository.

```bash
# Install dependencies and start the service
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
if [ -f .env ]; then
    ./start.sh --no-model
fi
```

1.2. The service listens on the port set in the configuration file `service.toml`. The default port is 8000.

```toml
[web]
host = "127.0.0.1"
port = 8000
```

## Section 2. Daily export

2.1. The daily export of reports is started by the operator with the following query. It returns the reports accepted during the previous day.

```sql
SELECT trade_id, reported_at
FROM reports
WHERE reported_at >= CURRENT_DATE - 1
ORDER BY reported_at;
```

2.2. The result of the export is stored for 90 days and then deleted.

## Section 3. Report submission flow

3.1. A report passes three participants. The counterparty sends the report to the reporting service. The reporting service validates the report and forwards it to the trade repository. The trade repository returns an acknowledgement to the reporting service, and the reporting service passes the acknowledgement back to the counterparty.

3.2. A report that fails validation is not forwarded: the reporting service returns it to the counterparty together with the reason for the rejection.

## Section 4. Incident handling

4.1. An incident is escalated in the order shown in the diagram below.

```mermaid
flowchart LR
    A[On-call engineer] --> B[Team lead]
    B --> C[Head of operations]
```

4.2. The on-call engineer must acknowledge an incident within 15 minutes.
