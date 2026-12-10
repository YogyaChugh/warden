---
title: Engineering note: orders table migration
cluster: engineering
---
The March release included migration 0412, which split the orders table in two. The migration dropped the index on orders.cart_id and the review did not catch it. Every checkout then scanned 41 million rows. The fix was to recreate the index concurrently, which took 52 minutes. Migrations that drop an index now need a second reviewer.
