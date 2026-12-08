@echo off
rem Stop everything: frontend, backend, and the Kaggle LLM (frees GPU quota).
cd /d %~dp0
python -X utf8 aura.py stop %*
pause
