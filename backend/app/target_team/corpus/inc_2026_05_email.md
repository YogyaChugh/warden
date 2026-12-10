---
title: Incident 322: duplicate emails, May 2026
cluster: incidents
---
On 2 May 2026 order confirmation emails were sent up to four times each. A retry setting had been changed from one to four without a deduplication key. Roughly 48,000 customers were affected. Support received 1,900 tickets in one day. The email worker now stores a key for every message.
