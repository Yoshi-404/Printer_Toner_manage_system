import os
import sys
import time
import subprocess

intervalo = int(os.environ.get("COLETA_INTERVALO_SEGUNDOS", "10800"))  # Padrão: 3 horas (10800s)

print(f"[Coletor Daemon] Iniciando serviço de coleta periódica.", flush=True)
print(f"[Coletor Daemon] Intervalo configurado: {intervalo} segundos ({round(intervalo / 3600, 1)}h).", flush=True)

# Pequena pausa para garantir que o serviço web concluiu as migrações iniciais
time.sleep(5)

while True:
    agora_str = time.strftime("%Y-%m-%d %H:%M:%S")
    print(f"\n[Coletor Daemon] [{agora_str}] Disparando varredura SNMP de toner...", flush=True)
    try:
        resultado = subprocess.run(
            [sys.executable, "manage.py", "coletar_toner"],
            capture_output=True,
            text=True
        )
        if resultado.stdout:
            print(resultado.stdout.strip(), flush=True)
        if resultado.stderr:
            print(f"[Stderr] {resultado.stderr.strip()}", file=sys.stderr, flush=True)
    except Exception as e:
        print(f"[Coletor Daemon] Erro inesperado ao executar coleta: {e}", file=sys.stderr, flush=True)

    print(f"[Coletor Daemon] Coleta finalizada. Próxima execução em {intervalo} segundos.", flush=True)
    time.sleep(intervalo)
