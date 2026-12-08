@echo off
rem Start everything: Kaggle LLM, RAG index, backend, frontend.
cd /d %~dp0
python -X utf8 aura.py start %*
pause
