@echo off
setlocal
pushd "%~dp0..\..\backend" || exit /b 1
uv run --no-sync python "%~dp0run.py" %*
set "result=%errorlevel%"
popd
exit /b %result%
