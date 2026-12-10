---
title: Performance dashboard notes, Q1 2026
cluster: engineering
---
How to read the checkout board. The March spike shows a p95 of 780 ms against a normal 310 ms, and the database wait panel accounts for 440 ms of the extra time. Application time did not change. Error rate stayed at 0.2 percent, so alerts based on errors never fired. A latency alert at 500 ms was added on 9 March.
