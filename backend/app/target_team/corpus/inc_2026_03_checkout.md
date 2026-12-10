---
title: Incident 311: slow checkout, March 2026
cluster: incidents
---
On 4 March 2026 checkout pages began to slow. The p95 checkout latency rose from 310 ms to 780 ms within an hour of the weekly release. Customers saw a spinner on the payment step. The on-call engineer ruled out the payment provider, whose response times were normal throughout. Service was restored on 6 March after the database team restored a missing index.
