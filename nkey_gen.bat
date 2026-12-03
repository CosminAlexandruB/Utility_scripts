@echo off
set "SETTINGS=%~dp0project_settings.tcl"
if not exist "%SETTINGS%" (
    echo ERROR: %SETTINGS% not found
    exit /b 1
)
set "DEVICE="
for /f "usebackq delims=" %%D in (`powershell -NoProfile -Command "if ((Get-Content -LiteralPath '%SETTINGS%' -Raw) -match '(?m)^\s*set\s+PART\s+[\x22]?(xc\d*[a-z]+\d+[tp]?)') { $matches[1] }"`) do set "DEVICE=%%D"
if not defined DEVICE (
    echo ERROR: Could not extract device from PART in %SETTINGS%
    exit /b 1
)
for /f %%A in ('openssl rand -hex 32') do set "AES=%%A"
for /f %%A in ('openssl rand -hex 16') do set "CBC=%%A"
for /f %%A in ('openssl rand -hex 32') do set "HMAC=%%A"
(
echo Device %DEVICE%;
echo Key 0 %AES%;
echo Key StartCBC %CBC%;
echo Key HMAC %HMAC%;
) > ..\rtl\encr_key.nky
echo Wrote ..\rtl\encr_key.nky
type ..\rtl\encr_key.nky
