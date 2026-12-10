---
title: Architecture overview
cluster: engineering
---
The shop runs as six services: catalogue, search, cart, checkout, accounts and email. All use one Postgres cluster with two read replicas. Checkout calls the payment provider Solvio directly. Events flow through a queue. A plan to split the database by service is on the 2027 roadmap.
