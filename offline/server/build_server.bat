@echo off
REM Builds the EASYTALLY BOOKS offline API server into server\dist\easybooks-server\
cd /d %~dp0
python -m venv .venv
call .venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements-offline.txt pyinstaller
set HIDDEN=--hidden-import bcrypt --hidden-import email_validator --hidden-import pymupdf --hidden-import reportlab
for %%f in (..\..\backend\*.py) do call set HIDDEN=%%HIDDEN%% --hidden-import %%~nf
pyinstaller --noconfirm --onedir --name easybooks-server --paths ..\..\backend --collect-all uvicorn --collect-submodules motor --collect-submodules pymongo --collect-submodules cryptography --copy-metadata razorpay --collect-all rapidocr_onnxruntime --collect-all onnxruntime --collect-all pdfplumber --collect-all pymupdf --add-data "..\..\backend\assets;assets" %HIDDEN% offline_server.py
echo.
echo Done. Output: %~dp0dist\easybooks-server\easybooks-server.exe
