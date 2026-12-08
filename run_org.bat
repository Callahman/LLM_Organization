@echo off
setlocal
REM === Adjust these paths for your setup ===
set KOBOLDCPP_DIR=D:\LLM
REM Qwen4-35B-A3B (UD-IQ4_XS), a split GGUF: KoboldCpp loads part 1 and finds
REM part 2 (…-00002-of-00002.gguf) automatically. Matches config A of
REM C:\SSD_LLM\QWEN_4.bat — the owner's usual launcher. Do NOT run both: they
REM bind the same port.
set MODEL_PATH=C:\SSD_LLM\QWEN4_35B\Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf
set KOBOLD_PORT=5001
set ORG_DIR=D:\LLM\LLM_Organization

echo Starting KoboldCpp server...
REM Launch koboldcpp.exe directly (start /d sets the working directory). No
REM cmd /k wrapper and no nested quotes: a nested-quoted start line corrupts
REM cmd's batch-file position tracking, which makes the "goto waitloop" below
REM fail with "The system cannot find the batch label specified".
REM Flags match QWEN_4.bat config A: --usecuda (not --usecublas), --quantkv
REM q8_0 (not q4_0), 100K context, all layers on GPU.
start "KoboldCpp Server" /d %KOBOLDCPP_DIR% koboldcpp.exe --model %MODEL_PATH% --usecuda --gpulayers 99 --contextsize 100000 --flashattention --quantkv q8_0 --jinja --jinjatools --port %KOBOLD_PORT%

echo Waiting for the model to finish loading...
:waitloop
powershell -NoProfile -Command "try { Invoke-RestMethod -Uri 'http://localhost:%KOBOLD_PORT%/v1/models' -TimeoutSec 2 | Out-Null; exit 0 } catch { exit 1 }"
if errorlevel 1 (
    timeout /t 3 >nul
    goto waitloop
)

echo Server ready. Launching the Organization pipeline...
cd /d %ORG_DIR%

REM === Observability dashboard (read-only; third window) ===
echo Starting the observability dashboard (http://127.0.0.1:8090)...
start "Observability Dashboard" cmd /k "cd /d %ORG_DIR% && .venv\Scripts\python observability\dashboard.py --port 8090"
timeout /t 2 >nul

REM === The pipeline runs in THIS window, so you can interact with it ===
REM --interactive flow: (1) you are prompted for the initial prompt (your
REM request to spin up the org), (2) the Leader iterates the Phase 1 intake
REM until it is confident in the goal, (3) it drafts MISSION.md from the
REM intake and you approve it, (4) the org is bootstrapped and runs. To run
REM unattended (auto-answer / auto-approve), remove the --interactive flag.
.venv\Scripts\python run_session.py --interactive

echo.
echo Organization run ended. The KoboldCpp server window is still running separately.
pause
