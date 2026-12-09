@echo off
setlocal
REM === Adjust these paths for your setup ===
set KOBOLDCPP_DIR=D:\LLM
REM Qwen4-35B-A3B (UD-IQ4_XS), a split GGUF: KoboldCpp loads part 1 and finds
REM part 2 (…-00002-of-00002.gguf) automatically. Matches config B of
REM C:\SSD_LLM\QWEN_4.bat — the owner's usual launcher. Do NOT run both: they
REM bind the same port.
set MODEL_PATH=C:\SSD_LLM\QWEN4_35B\Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf
set KOBOLD_PORT=5001
set ORG_DIR=D:\LLM\LLM_Organization

echo Checking prerequisites...
if not exist "%MODEL_PATH%" (
    echo Model not found: %MODEL_PATH%
    pause
    exit /b 1
)
if not exist "%KOBOLDCPP_DIR%\koboldcpp.exe" (
    echo koboldcpp.exe not found in %KOBOLDCPP_DIR%
    pause
    exit /b 1
)

REM Stop any running KoboldCpp first (same as QWEN_4.bat): both launchers bind
REM port 5001, and a stale server with different settings would otherwise pass
REM the wait check below while the new instance fails to bind.
echo Stopping any running KoboldCpp...
taskkill /IM koboldcpp.exe /F >nul 2>&1
timeout /t 3 >nul

echo Starting KoboldCpp server...
REM Launch via cmd /k so the window STAYS OPEN if the server crashes — a bare
REM start closes the window instantly on exit, which previously made a failed
REM startup look like a silent hang at the wait loop below. No nested quotes
REM here (the old bug was a nested-quoted start line corrupting cmd's batch
REM position tracking, breaking "goto waitloop"); none of these paths contain
REM spaces, so cmd /k with bare arguments is safe.
REM Flags match QWEN_4.bat config B: --usecuda (not --usecublas), --quantkv
REM q8_0 (not q4_0), 262K context, --moecpu 12 (MoE weights of the first 12
REM layers stay on CPU), all other layers on GPU.
if not exist D:\LLM\tmp mkdir D:\LLM\tmp
set TEMP=D:\LLM\tmp
set TMP=D:\LLM\tmp
start "KoboldCpp Server" /d %KOBOLDCPP_DIR% cmd /k koboldcpp.exe --model %MODEL_PATH% --usecuda --gpulayers 99 --contextsize 262144 --flashattention --quantkv q8_0 --jinja --jinjatools --port %KOBOLD_PORT% --moecpu 12

echo Waiting for the model to finish loading - this can take a few minutes on
echo a cold boot, a ~20GB model loading into VRAM...
set /a TRIES=0
:waitloop
powershell -NoProfile -Command "try { Invoke-RestMethod -Uri 'http://localhost:%KOBOLD_PORT%/v1/models' -TimeoutSec 2 | Out-Null; exit 0 } catch { exit 1 }"
if not errorlevel 1 goto ready
set /a TRIES+=1
if %TRIES% GEQ 200 (
    echo Server did not come up in about 13 minutes. Check the KoboldCpp
    echo window - if it shows an error, the server failed to start.
    pause
    exit /b 1
)
REM Heartbeat so a slow load is visibly progress, not a frozen window.
set /a REM10=TRIES %% 10
if %REM10% EQU 0 echo   ... still loading - %TRIES%/200 checks so far
timeout /t 3 >nul
goto waitloop

:ready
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
