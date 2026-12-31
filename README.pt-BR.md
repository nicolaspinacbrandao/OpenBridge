# OpenBridge 0.4.0

**Seu workspace de engenharia de software com IA, usando NVIDIA Nemotron e GitHub.**

A versão 0.4.0 adiciona uma fábrica de projetos Minecraft para gerar plugins Paper e mods Fabric por descrição, criar o repositório na conta GitHub do usuário e compilar JARs no GitHub Actions. Mantém contas individuais, histórico por usuário, credenciais GitHub criptografadas, operações supervisionadas em vários arquivos e instalação PWA da 0.3.0. A análise de repositórios, conversa com contexto, plano de correção e criação de Pull Requests da 0.2.0 continuam presentes.

## Novidades

- Cadastro e login por e-mail e senha. Cada conta possui projetos, sessões, limites de uso e credenciais GitHub isolados.
- Senhas armazenadas com hash scrypt. Sessões usam tokens aleatórios opacos, armazenados no banco somente como SHA-256, cookies `HttpOnly`, `SameSite=Lax` e proteção CSRF.
- Tokens GitHub criptografados em repouso com Fernet derivado de `SECRET_KEY`. Eles não são enviados ao Nemotron nem ficam no JavaScript do navegador.
- PostgreSQL para persistir contas, sessões, projetos, credenciais GitHub e contadores de uso. SQLite é destinado somente ao desenvolvimento local.
- Análise técnica, histórico dos projetos, chat por streaming e correções supervisionadas. O scanner também verifica sintaxe de Python e estrutura de JSON/TOML/XML sem executar código do projeto, além de sinalizar padrões de risco em Python como `shell=True`, `eval`/`exec` e desativação da verificação TLS.
- A IA pode propor criação, atualização e exclusão de arquivos, além de criar/remover diretórios. Cada plano é limitado a oito operações, validado contra a árvore analisada, inspecionado em busca de credenciais e exibido para revisão.
- A publicação cria uma branch separada e um Pull Request. A branch padrão não é alterada diretamente. O commit-base é conferido antes e depois da publicação.
- Limites diários por usuário, limitação de tentativas de cadastro/login, cabeçalhos de segurança e interface responsiva com animações.
- Instalação PWA por navegador compatível, além de opções Docker e Render.

## Fábrica Minecraft: criar plugins e mods por descrição

Na seção **Criar plugin / mod**, o usuário escolhe Paper (plugin) ou Fabric (mod), informa o nome do repositório, a versão do Minecraft, Java, visibilidade e descreve o que deseja. O OpenBridge usa o Nemotron para gerar as classes e recursos do projeto, prepara os arquivos Gradle e o workflow de build, cria o repositório na conta GitHub conectada e envia os arquivos em um commit.

- Paper: gera `plugin.yml`, projeto Gradle Kotlin DSL, classe Java principal e classes/recursos adicionais.
- Fabric: consulta as versões compatíveis do Loader, Loom, Yarn (quando aplicável) e Fabric API nos serviços oficiais do ecossistema, depois gera `fabric.mod.json`, Gradle e código Java.
- O GitHub Actions executa `gradle --no-daemon clean build` num runner isolado (incluindo os testes JUnit gerados) e publica o JAR principal como Artifact por 30 dias. Abra a aba **Actions**, selecione a execução mais recente e baixe o artifact. O workflow não inclui o `-sources.jar` para não confundir o arquivo instalável.
- Os repositórios são privados por padrão. A visibilidade pública exige escolha explícita.
- A compilação não ocorre dentro do servidor web OpenBridge. O workflow gerado tem apenas `contents: read` e não recebe as chaves da NVIDIA nem tokens salvos no OpenBridge.

Para criar repositórios e enviar o workflow, o Fine-grained Personal Access Token precisa de **Repository creation: Read and write** (ou **Administration: Read and write**), **Contents: Read and write**, **Workflows: Read and write** e metadados de leitura. Limite o token à sua conta/recursos que realmente precisam de acesso e mantenha-o criptografado em **Integrações**. Documentação: [permissões para criar repositórios](https://docs.github.com/en/rest/repos/repos#create-a-repository-for-the-authenticated-user) e [permissões dos Fine-grained tokens](https://docs.github.com/en/rest/authentication/permissions-required-for-fine-grained-personal-access-tokens).

A primeira edição suporta Paper e Fabric. Forge e NeoForge ainda não estão incluídos. A geração por IA não garante que toda ideia complexa compile na primeira tentativa: o status real é o resultado do workflow. Quando um build falha, revise o log do Actions e corrija a proposta antes de distribuir o JAR.

## Migração da versão 0.2.0

A versão 0.3.0 introduziu contas individuais e substituiu o token global `OPENBRIDGE_ACCESS_TOKEN` por cadastro e login individuais. Depois da atualização, remova essa variável antiga das configurações do Render; ela não é mais usada. Configure `DATABASE_URL` com PostgreSQL persistente e mantenha `SECRET_KEY` estável para preservar a capacidade de descriptografar tokens GitHub já salvos. Como a 0.3.0 cria novas tabelas, o banco pode começar vazio sem afetar o código antigo.

**Segurança da chave NVIDIA:** se uma chave foi compartilhada em conversa, issue ou commit, revogue-a no painel NVIDIA e crie outra. Configure somente a nova chave no ambiente privado do servidor.

## Limites e segurança

O OpenBridge não executa código do repositório no servidor. Não roda comandos Gradle, Maven, npm, shell ou Python recebidos do projeto. As operações são propostas pela IA, validadas no servidor e mostradas ao usuário; só são publicadas quando o usuário solicita a criação do Pull Request. Revise o diff e todos os checks do GitHub Actions antes de fazer merge.

O contexto dos arquivos e os planos de alteração ficam temporariamente na memória do servidor (padrão de uma hora). Dados da conta e metadados do projeto ficam persistidos no PostgreSQL, mas uma recarga de página ou reinício do serviço pode exigir uma nova análise antes de continuar conversando ou gerar alterações. O histórico guarda o relatório concluído, não uma cópia integral dos arquivos do repositório.

O cadastro ainda não envia e-mail de verificação nem oferece recuperação de senha por e-mail. Antes de tratar o serviço como SaaS público gerenciado, configure um provedor transacional de e-mail e um fluxo de recuperação. A limitação de tentativas de login é por processo; instalações maiores também devem usar gateway/WAF e rate limit compartilhado.

O scanner é heurístico e não garante que o projeto esteja seguro, correto ou compilável. A IA pode errar. Inferência, cotas e custos dependem da conta configurada na NVIDIA.

## Requisitos

- Python 3.12+ para execução direta, ou Docker.
- Chave NVIDIA válida com acesso ao modelo Nemotron configurado.
- PostgreSQL persistente para hospedagem pública multiusuário.
- Token Fine-grained do GitHub opcional para repositórios privados e publicação de Pull Requests.

## Executar localmente

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

Coloque uma chave NVIDIA nova no `.env` e inicie:

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Abra `http://127.0.0.1:8000`. O SQLite local cria `openbridge.db` na pasta de execução. Não use esse banco local para hospedar o serviço publicamente.

## Instalar no Android/celular

O aplicativo é uma PWA, não um APK nativo. Publique em HTTPS e abra o endereço no Chrome do Android. Use o botão **Instalar** no topo do OpenBridge ou o menu `⋮` do Chrome → **Instalar app** / **Adicionar à tela inicial** (o texto varia conforme o navegador). O app ganha um ícone na tela inicial e abre em uma janela própria. A disponibilidade do prompt depende do navegador.

## Docker

```bash
docker build -t openbridge:0.4.0 .
docker run --rm -p 8000:8000 \
  -e NVIDIA_API_KEY="$NVIDIA_API_KEY" \
  -e SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')" \
  -e DATABASE_URL="postgresql+psycopg://USUARIO:SENHA@HOST:5432/openbridge" \
  -e APP_ENV=production \
  openbridge:0.4.0
```

O PostgreSQL precisa existir e estar acessível ao container. Guarde os segredos na plataforma de hospedagem, não na imagem nem no repositório.

## Render

1. Crie ou escolha um banco PostgreSQL persistente no Render ou em outro provedor confiável.
2. Importe o repositório no Render em **New → Blueprint**.
3. Nas variáveis do serviço web, configure `DATABASE_URL` com a URL de conexão do PostgreSQL (prefira a URL interna/privada do provedor quando disponível).
4. Configure `NVIDIA_API_KEY` com uma chave NVIDIA nova e válida. Mantenha `SECRET_KEY` gerada pelo Render; não a troque sem planejamento, pois os tokens GitHub salvos foram criptografados com ela.
5. Confirme `APP_ENV=production`, publique e abra o endereço HTTPS.

O Blueprint não cria automaticamente um banco pago. Sem `DATABASE_URL` ou com SQLite em produção, o serviço interrompe a inicialização em vez de salvar contas em um disco efêmero. Uma instância web gratuita pode dormir quando fica ociosa; disponibilidade e tempo de retomada dependem do plano do provedor.

## NVIDIA

Configuração padrão:

```dotenv
NVIDIA_BASE_URL=https://integrate.api.nvidia.com/v1
NVIDIA_MODEL=nvidia/nemotron-3-ultra-550b-a55b
NVIDIA_MAX_TOKENS=12288
NVIDIA_TEMPERATURE=0.35
NVIDIA_ENABLE_THINKING=true
```

O servidor envia ao navegador somente o conteúdo normal da resposta, não os campos internos de raciocínio. A chave da NVIDIA permanece no servidor.

## GitHub

Conecte um Fine-grained Personal Access Token em **Integrações**. Conceda acesso somente aos repositórios necessários:

- Metadados do repositório: somente leitura.
- Contents: somente leitura para analisar.
- Contents: leitura e escrita para criar branches/commits de PR.
- Pull requests: leitura e escrita para abrir PRs.
- Repository creation: leitura e escrita para criar repositórios pessoais.
- Workflows: leitura e escrita para instalar o workflow de compilação na nova origem.

Os tokens são individuais e criptografados em repouso. O usuário pode desconectar/remover o token nas configurações. Não use o token de importação do repositório como token de integração de cada pessoa.

## Variáveis principais

- `NVIDIA_API_KEY`: necessária para as funções de IA.
- `DATABASE_URL`: SQLite local; PostgreSQL em produção.
- `SECRET_KEY`: segredo único, com 32+ caracteres em produção; também protege os tokens GitHub armazenados.
- `SESSION_DAYS`: duração da sessão (1–30 dias).
- `DAILY_AI_LIMIT`: máximo de chamadas por ferramenta por usuário em janela móvel de 24 horas.
- `DAILY_GLOBAL_AI_LIMIT`: limite total aproximado de chamadas de IA da instância em 24 horas, para conter abuso e proteger a cota do administrador.
- `MAX_REPO_FILES`, `MAX_FILE_BYTES`, `MAX_CONTEXT_CHARS`: limites da análise do repositório.
- `SNAPSHOT_TTL_SECONDS`: duração do contexto do repositório e dos planos na memória.

## Testes

```bash
python -m compileall -q app tests
python -m pip install pytest
pytest
```

Após importar a atualização no GitHub, o workflow de CI executa compilação, lint, testes e build Docker. O Render está configurado para publicar somente depois de os checks do CI passarem, desde que o serviço esteja conectado à branch correta e a sincronização do Blueprint tenha aplicado essa configuração.

## Licença

MIT. APIs/modelos da NVIDIA e serviços do GitHub são produtos separados e seguem seus próprios termos.
