@echo off
REM Steam Launch Options wrapper (Windows).
REM Cole em Steam -> Valheim -> Propriedades -> Opções de inicialização:
REM   "C:\caminho\steam-intercept.bat" %%command%%
set "ROOT=%~dp0.."
set "PYTHONPATH=%ROOT%\src%PYTHONPATH%;"
python -m vmms steam-intercept %*
