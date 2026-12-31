# OpenBridge

**Plataforma open source de engenharia de software assistida por IA, usando NVIDIA Nemotron 3 Ultra.**

O OpenBridge conecta repositórios do GitHub ao Nemotron para analisar código, conversar sobre o projeto e preparar correções supervisionadas que podem virar Pull Requests.

> Versão 0.2.0 — MVP funcional de análise e reparo supervisionado. A IA não faz merge nem altera a branch principal.

## Funcionalidades

- Interface web responsiva, utilizável pelo celular.
- Leitura de repositórios públicos e privados do GitHub.
- Análise técnica e verificações heurísticas de CI, testes, README, wrappers e possíveis credenciais.
- Chat com contexto do repositório analisado.
- Correção assistida pelo Nemotron: descrição do problema, geração de proposta, diff para revisão e criação de Pull Request.
- Cada proposta só pode substituir até quatro arquivos de texto que fizeram parte da análise atual.
- Arquivos de segredos, binários e `.github/workflows` são bloqueados para edição automática.
- O OpenBridge cria uma branch `openbridge/fix/...`, cria um commit e abre um PR. A branch principal não é modificada.
- A branch base é conferida novamente antes do commit; se mudou desde a análise, o fluxo para e pede nova análise.
- Os testes configurados no GitHub Actions podem rodar no PR. O OpenBridge não executa código do repositório no servidor.
- Proteção opcional da instância por `OPENBRIDGE_ACCESS_TOKEN`.
- Docker, Render Blueprint e GitHub Actions CI.

## Requisitos

- Python 3.12+ para executar localmente.
- Uma chave NVIDIA para o endpoint Nemotron.
- GitHub Fine-grained Personal Access Token para ler repositórios privados e/ou abrir Pull Requests.

## Como iniciar localmente

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

Configure `NVIDIA_API_KEY` em `.env` e inicie:

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Abra `http://127.0.0.1:8000`.

## NVIDIA Nemotron

Configuração padrão:

```dotenv
NVIDIA_BASE_URL=https://integrate.api.nvidia.com/v1
NVIDIA_MODEL=nvidia/nemotron-3-ultra-550b-a55b
NVIDIA_MAX_TOKENS=8192
NVIDIA_TEMPERATURE=0.6
NVIDIA_ENABLE_THINKING=true
```

A integração usa o SDK Python `openai` com `AsyncOpenAI`. Respostas de chat e análise são transmitidas em streaming. Propostas de correção pedem JSON na instrução e validam a resposta com Pydantic antes de permitir o PR. O campo interno `reasoning_content` não é mostrado ao usuário. A chave NVIDIA fica exclusivamente no servidor.

## GitHub: permissões necessárias

Para repositórios públicos, a leitura pode ser feita sem token. Para repositórios privados, use um token Fine-grained limitado ao repositório necessário, com `Metadata: Read-only` e `Contents: Read-only`.

Para abrir Pull Requests, o token precisa das permissões adicionais:

- `Contents: Read and write`
- `Pull requests: Read and write`
- `Metadata: Read-only`

O token é enviado pelo navegador via HTTPS nas solicitações necessárias e não é persistido pelo OpenBridge, não é incluído no prompt do modelo e não é guardado nos snapshots. Não o cole em README, código ou issues. Use um token com acesso somente aos repositórios que deseja administrar.

## Fluxo de correção e Pull Request

1. Analise um repositório.
2. Na seção **Correção automática**, descreva o erro e o resultado esperado.
3. O Nemotron prepara um plano estruturado. O servidor valida os caminhos, limita os arquivos e bloqueia possíveis segredos.
4. Revise o diff apresentado na interface.
5. Informe um Fine-grained token com as permissões de escrita e confirme **Criar Pull Request**.
6. O OpenBridge cria uma branch isolada, gera um commit e abre o PR.
7. O GitHub Actions executa os testes definidos no workflow. Revise o diff e o resultado dos checks antes de fazer merge.

A versão 0.2.0 não executa Gradle, Maven, npm, scripts Python ou qualquer código vindo do repositório. A validação automática do projeto acontece nos workflows do próprio GitHub, sujeita às permissões e configurações do repositório. O modelo pode errar; o PR é uma proposta que exige revisão humana.

## Deploy no Render

1. Importe o repositório no Render usando **New → Blueprint**.
2. O Render lerá `render.yaml` e construirá o Docker.
3. Defina `NVIDIA_API_KEY` e um valor forte para `OPENBRIDGE_ACCESS_TOKEN` nas configurações secretas.
4. Mantenha `APP_ENV=production` e publique usando HTTPS.

Nunca publique uma instância na internet sem `OPENBRIDGE_ACCESS_TOKEN`, controle de acesso adicional e limites de uso adequados. O token compartilhado é um bloqueio simples, não um sistema multiusuário completo.

## Testes

```bash
python -m compileall -q app tests
python -m pip install pytest ruff
ruff check app tests
pytest
```

O GitHub Actions executa compile, lint, testes e build da imagem Docker em pushes e Pull Requests para a branch principal.

## Limitações conhecidas

- O contexto de análise e os planos de correção ficam em memória por tempo limitado (padrão de 30 minutos); reiniciar o serviço os apaga.
- Repositórios grandes são amostrados conforme os limites de arquivos e contexto.
- A IA só pode alterar arquivos de texto já analisados e permitidos pelo validador; no máximo quatro por plano.
- Arquivos de workflow do GitHub, segredos, binários e arquivos não incluídos na análise não podem ser editados pelo fluxo automático.
- A análise de segredos é heurística, não uma garantia. Revogue credenciais expostas.
- A API NVIDIA, disponibilidade do modelo, cotas e preços dependem da NVIDIA.

## Licença

O código do OpenBridge é distribuído sob licença MIT. A API e o modelo NVIDIA Nemotron são serviços separados e seguem os termos da NVIDIA.
