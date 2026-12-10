---
title: Incident 298: login failures, January 2026
cluster: incidents
---
On 18 January 2026 a third of login attempts failed for 70 minutes. An expired signing certificate on the session service was the cause. Latency on the login page rose to 2.1 seconds. Checkout was not affected because existing sessions stayed valid. Certificates are now renewed automatically 30 days before they expire.
