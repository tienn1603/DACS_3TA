# Script chạy FastAPI gợi ý món ăn trên cổng 8000
$py = Join-Path $PSScriptRoot "..\.venv\Scripts\python.exe"
& $py -m uvicorn main:app --app-dir $PSScriptRoot --reload --reload-dir $PSScriptRoot --host 127.0.0.1 --port 8000
