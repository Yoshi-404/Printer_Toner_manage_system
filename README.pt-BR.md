# Printer Toner Management System

[English](README.md) | **Português** | [日本語](README.ja.md)

![Painel do Sistema de Gerenciamento de Toner](docs/screenshots/dashboard.png)

Sistema corporativo para monitoramento automatizado de impressoras de rede, leitura de níveis de suprimentos e contadores via SNMP (Printer MIB RFC 3805 e OIDs proprietárias), controle de estoque de cartuchos e previsão de consumo.

Desenvolvido em Python e Django, voltado para equipes de Tecnologia da Informação que necessitam de visibilidade centralizada, alertas preventivos e rastreamento de trocas de suprimentos.

---

## Recursos Principais

- **Monitoramento SNMP Multi-versão:** Suporte completo a SNMPv1, SNMPv2c e SNMPv3 (com autenticação e privacidade criptografada via SHA/AES/DES).
- **Segurança de Credenciais:** As comunidades e senhas SNMP são gravadas criptografadas no banco de dados com cifra simétrica AES-128 via Fernet (chave derivada ou customizada).
- **Segurança por Padrão:** Configuração com `DEBUG=0` obrigatório por padrão, exigência estrita de `SECRET_KEY` e `ALLOWED_HOSTS` explícito em ambiente produtivo.
- **Painel em Tempo Real:** Visão consolidada de todas as impressoras cadastradas, níveis percentuais de suprimentos com código de cores e identificação imediata de dispositivos críticos ou offline.
- **Painel Modo TV (NOC):** Interface dedicada em `/tv/` para televisores e monitores de operação, em tema escuro, sem barra de rolagem e com atualização via JSON (`/tv/dados/`) a cada 30 segundos.
- **Detecção Automática de Trocas:** Identifica aumentos súbitos de nível de toner e efetua a baixa automática correspondente no estoque cadastrado.
- **Previsão de Autonomia:** Estimativa de dias restantes de uso para cada cartucho com base no histórico real de consumo dos últimos 30 dias.
- **Coleta Periódica Automatizada:** Execução programada via serviço daemon em Docker ou cron corporativo.
- **Cobertura de Testes e CI:** Bateria completa de testes unitários e de integração mockando consultas SNMP, executada via GitHub Actions em múltiplas versões do Python.

---

## Arquitetura e Tecnologias

- **Linguagem:** Python 3.10+
- **Framework Web:** Django 5.x
- **Servidor WSGI:** Gunicorn
- **Comunicação de Rede:** Net-SNMP (`snmpwalk`)
- **Criptografia:** Cryptography (Fernet)
- **Containerização:** Docker e Docker Compose
- **Testes & CI:** Django Test Suite, GitHub Actions

### Fluxo de Coleta e Atualização do Painel

```mermaid
flowchart LR
    A["coletor_daemon.py / cron"] -->|snmpwalk v1/v2c/v3| B["Impressoras na Rede"]
    B -->|Níveis e contadores| C["Banco de Dados (Django ORM)"]
    C -->|Render inicial| D["GET /tv/"]
    C -->|Polling a cada 30s| E["GET /tv/dados/ (JSON)"]
    D --> F["Painel Modo TV (NOC)"]
    E -->|Atualização sem reload| F
```

### Rotas da Aplicação

| Rota | Descrição |
| :--- | :--- |
| `/` | Painel principal com filtros por setor, busca de críticos e coleta manual |
| `/tv/` | Painel Modo TV (NOC) em tela cheia sem rolagem |
| `/tv/dados/` | Endpoint JSON consumido pelo Modo TV a cada 30 segundos |
| `/impressora/<id>/` | Detalhes da impressora, histórico de leituras e registro de trocas |
| `/estoque/` | Controle de estoque de modelos de toner e alertas de reposição |
| `/coletar/` | Disparo manual da coleta SNMP em segundo plano |

---

## Painel Modo TV (NOC)

O endereço `/tv/` foi projetado para exibição contínua em televisores ou monitores de TI sem necessidade de interação manual:

- **Topo:** Exibe o total de impressoras ativas, quantidade em estado crítico, quantidade offline, relógio e botão para tela cheia.
- **Coluna Esquerda (Atenção):** Lista apenas impressoras offline, críticas ou em alerta, ordenadas por prioridade (`offline` -> `crítico` -> `atenção`), exibindo somente os suprimentos abaixo do normal com estimativa de dias restantes.
- **Coluna Direita (Mosaico):** Grade compacta com todas as impressoras ativas, mostrando nome, setor e o menor percentual atual (ou `OFF` quando sem resposta).
- **Rodapé:** Exibe os modelos de toner com estoque baixo, horário da última coleta e horário da última sincronização da tela.

### Regras de Classificação de Status

Considerando `L = TONER_LIMITE_ALERTA` (padrão `15`):

| Status | Condição | Exibição no Modo TV |
| :--- | :--- | :--- |
| `off` | `online == False` | Destacado na coluna Atenção e marcado como `OFF` no mosaico |
| `crit` | `online == True` e menor nível `<= L` | Destacado na coluna Atenção e em vermelho no mosaico |
| `warn` | `online == True` e `L < menor nível <= 2 * L` | Listado na coluna Atenção e em amarelo no mosaico |
| `ok` | `online == True` e menor nível `> 2 * L` | Exibido apenas no mosaico em tom neutro |
| `nd` | Sem leitura de suprimentos disponível | Exibido no mosaico como `n/d` |

---

## Como Rodar

### Opção 1: Usando Docker Compose (Recomendado)

O projeto inclui configuração pronta para executar a aplicação web e o serviço de coleta periódica em contêineres isolados, persistindo o banco de dados em volume dedicado.

1. **Clonar o repositório:**
   ```bash
   git clone https://github.com/Yoshi-404/Printer_Toner_manage_system.git
   cd Printer_Toner_manage_system
   ```

2. **Configurar as variáveis de ambiente:**
   ```bash
   cp .env.example .env
   ```
   Abra o arquivo `.env` e ajuste `DJANGO_SECRET_KEY` e `DJANGO_ALLOWED_HOSTS`.

3. **Subir os serviços:**
   ```bash
   docker compose up -d --build
   ```

4. **Criar o usuário administrador:**
   ```bash
   docker compose exec web python manage.py createsuperuser
   ```

5. **Acessar a aplicação:**
   - Painel de Monitoramento: `http://localhost:8000/`
   - Painel Modo TV (NOC): `http://localhost:8000/tv/`
   - Painel Administrativo: `http://localhost:8000/admin/`

6. **Acompanhar os logs da coleta periódica:**
   ```bash
   docker compose logs -f coletor
   ```

---

### Opção 2: Execução Manual / Ambiente Virtual

#### Pré-requisitos do Sistema Operacional

Instale o utilitário `snmpwalk` no sistema operacional do servidor:
- **Ubuntu/Debian:**
  ```bash
  sudo apt update && sudo apt install -y snmp
  ```
- **Red Hat/CentOS/Fedora:**
  ```bash
  sudo dnf install -y net-snmp-utils
  ```
- **macOS:**
  ```bash
  brew install net-snmp
  ```
- **Windows:** Instale os binários do Net-SNMP e adicione a pasta `bin` ao `PATH` do sistema.

#### Passo a Passo

1. **Criar e ativar o ambiente virtual:**
   ```bash
   python3 -m venv venv
   source venv/bin/activate  # No Windows: venv\Scripts\activate
   ```

2. **Instalar dependências:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Configurar as variáveis de ambiente:**
   ```bash
   cp .env.example .env
   ```
   Para testes locais, você pode definir `DJANGO_DEBUG=1` ou preencher uma chave em `DJANGO_SECRET_KEY`.

4. **Aplicar migrações:**
   ```bash
   python manage.py migrate
   ```

5. **Criar usuário administrador:**
   ```bash
   python manage.py createsuperuser
   ```

6. **Iniciar o servidor de desenvolvimento:**
   ```bash
   python manage.py runserver 0.0.0.0:8000
   ```

---

## Coleta Automatizada no Servidor

Para servidores sem Docker, configure uma tarefa agendada no `cron` para executar a leitura a cada 3 horas:

```bash
0 */3 * * * cd /caminho/do/projeto && /caminho/do/projeto/venv/bin/python manage.py coletar_toner >> /var/log/toner_coleta.log 2>&1
```

Ou execute a coleta avulsa a qualquer momento via terminal:
```bash
python manage.py coletar_toner
```

---

## Modo de Demonstração (Demo)

Caso queira avaliar o sistema sem dispositivos físicos na rede, utilize os dados fictícios:

```bash
# Popula o banco com impressoras simuladas e histórico
python manage.py popular_demo

# Executa em modo de demonstração
TONER_DEMO=1 python manage.py runserver
```

---

## Executando os Testes Automatizados

O sistema conta com suíte de testes unitários e de integração que validam:
- Criptografia e decriptografia de credenciais SNMP
- Montagem de parâmetros e chamadas SNMPv1, SNMPv2c e SNMPv3
- Parser de OIDs da Printer MIB e regras de suprimentos Brother
- Coleta paralela, tratamento de erros e falhas de conexão
- Classificação de níveis de alerta, estimativa de dias e baixa de estoque
- Renderização do painel Modo TV (`/tv/`), ordenação de ocorrências e resposta JSON (`/tv/dados/`)

Para executar a suíte de testes:
```bash
DJANGO_DEBUG=1 python manage.py test toner --verbosity=2
```

---

## Configurações e Variáveis de Ambiente (.env)

| Variável | Padrão | Descrição |
| :--- | :--- | :--- |
| `DJANGO_DEBUG` | `0` | Modo de depuração (`0` para produção, `1` para dev) |
| `DJANGO_SECRET_KEY` | *(Obrigatório em produção)* | Chave criptográfica única da aplicação |
| `DJANGO_ALLOWED_HOSTS` | *(Obrigatório em produção)* | Lista de domínios/IPs permitidos separados por vírgula |
| `DJANGO_DB_PATH` | `db.sqlite3` | Caminho do arquivo SQLite (ou volume Docker) |
| `TONER_DEMO` | `0` | Se `1`, simula dados sem consultar a rede |
| `TONER_LIMITE_ALERTA` | `15` | Percentual mínimo que dispara nível crítico e e-mails |
| `TONER_SALTO_TROCA` | `30` | Variação percentual para registrar troca automática |
| `SNMP_ENCRYPTION_KEY` | *(Derivada de SECRET_KEY)* | Chave Fernet de 32 bytes base64 para credenciais SNMP |
| `COLETA_INTERVALO_SEGUNDOS` | `10800` | Intervalo do daemon no Docker (10800s = 3 horas) |

---

## Configuração do Repositório no GitHub

Ao publicar o repositório no GitHub:

1. **Descrição e Tópicos:**
   - Na página inicial do repositório no GitHub, clique no ícone de engrenagem ao lado de **About** (canto superior direito).
   - **Description:** `Sistema corporativo em Django para monitoramento e gestão de níveis de toner de impressoras via SNMP com suporte a Docker e SNMPv3.`
   - **Topics:** adicione as tags: `django`, `python`, `snmp`, `snmpv3`, `printer-management`, `toner-monitoring`, `docker`, `devops`.
2. **Licença:** O arquivo `LICENSE` no modelo MIT está incluído na raiz do projeto.
3. **Continuous Integration:** O workflow `.github/workflows/django.yml` executa automaticamente os testes em cada push ou pull request na branch `main`.

---

## Licença

Distribuído sob a licença MIT. Consulte o arquivo [LICENSE](LICENSE) para obter mais informações.
