@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Surf Analyzer

if not exist requirements.txt (
  echo Este arquivo precisa ficar junto com os outros do projeto.
  echo Se voce abriu de dentro do zip, clique com o botao direito no zip, escolha "Extrair tudo" e abra de la.
  pause
  exit /b 1
)

rem Sem Python instalado, o Windows tem um "python" falso que so abre a loja. Por isso o teste roda algo.
python -c "import venv" >nul 2>nul
if errorlevel 1 (
  echo Falta instalar o Python. Baixe em https://www.python.org/downloads/
  echo Na instalacao, marque a opcao "Add python.exe to PATH". Depois abra este arquivo de novo.
  pause
  exit /b 1
)

if not exist ".venv\pronto.txt" (
  echo Preparando pela primeira vez. Pode levar varios minutos e precisa de internet.
  python -m venv .venv || goto erro
  ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt || goto erro
  echo ok> ".venv\pronto.txt"
)

".venv\Scripts\python.exe" abrir_tela.py || goto erro
exit /b 0

:erro
echo.
echo Algo deu errado. Copie as mensagens acima e mande para o Claude.
pause
exit /b 1
