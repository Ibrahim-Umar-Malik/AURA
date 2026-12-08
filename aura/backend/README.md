---
title: AURA Backend
emoji: 💬
colorFrom: gray
colorTo: yellow
sdk: docker
app_port: 7860
pinned: false
---

# AURA backend

FastAPI backend for AURA, the customer-support assistant of the AURA Wear demo store:
intent and sentiment models, RAG over the store's knowledge base, live order/stock/cart/return
answers from the store database, admin analytics, live human takeover and voice.

Configuration comes from the Space's **Settings → Variables and secrets** (see `DEPLOYMENT.md` in the
project repository). Health check: `/api/health`. API docs: `/docs`.
