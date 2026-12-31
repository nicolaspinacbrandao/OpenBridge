# Instalar o OpenBridge pelo Android — sem PC e sem Termux

Este método usa a interface do GitHub. Você envia o ZIP do source; o GitHub Actions extrai os arquivos, instala a árvore completa do projeto na raiz e remove o ZIP depois da importação.

## Primeira configuração (uma única vez)

1. Crie um repositório vazio em https://github.com/new. Nome sugerido: `OpenBridge`.
2. No repositório, use **Add file → Create new file**.
3. No nome, informe `.github/workflows/import-openbridge.yml`.
4. Abra o arquivo `OPENBRIDGE-IMPORT-WORKFLOW.yml` fornecido com este pacote, copie todo o conteúdo e cole no editor do GitHub. Faça commit na branch principal.
5. Em **Settings → Actions → General → Workflow permissions**, selecione **Read and write permissions** e salve. Isso permite que o `GITHUB_TOKEN` do workflow faça o commit dos arquivos extraídos.

## Importar o source

6. Volte à raiz do repositório e escolha **Add file → Upload files**.
7. Envie `OpenBridge-0.2.0-source.zip` para a raiz. Não extraia o ZIP no celular.
8. Faça commit do upload. O workflow será iniciado automaticamente, extrairá o ZIP no próprio runner e preparará a árvore completa do projeto.
9. O Action executa compilação sintática, Ruff, os testes automatizados e o build Docker. Só depois dessas etapas ele faz commit do source na raiz. Abra **Actions → Import OpenBridge source from ZIP** para acompanhar. Quando terminar, a raiz deve conter `app/`, `tests/`, `.github/workflows/ci.yml`, `requirements.txt`, `Dockerfile` e `render.yaml`. O ZIP de importação será removido pelo workflow.

Se o workflow não iniciar automaticamente, abra **Actions → Import OpenBridge source from ZIP → Run workflow**. A execução manual também procura o ZIP na raiz.

## Publicar o site

10. No Render, escolha **New → Blueprint** e conecte o repositório `OpenBridge`.
11. Configure `NVIDIA_API_KEY` com uma chave NVIDIA nova e `OPENBRIDGE_ACCESS_TOKEN` com uma senha longa e aleatória. Não coloque segredos no GitHub, no ZIP ou no código.
12. Faça o deploy e abra a URL HTTPS. Informe o token de acesso na primeira tela.

## Ativar criação de Pull Requests

Para analisar repositórios privados, você pode usar um Fine-grained Personal Access Token com `Metadata: Read-only` e `Contents: Read-only`.

Para criar PRs, use um token limitado ao repositório e com:

- `Contents: Read and write`
- `Pull requests: Read and write`
- `Metadata: Read-only`

Cole o token no campo **GITHUB TOKEN** da interface. Ele fica somente na página atual e é enviado ao servidor para as chamadas GitHub por HTTPS; o OpenBridge não o persiste. Nunca publique o token em arquivo, comentário ou issue.

Depois de analisar o repositório, descreva a correção, revise o diff e confirme a criação do PR. A branch principal não será alterada. O GitHub Actions executará os testes configurados no repositório; revise o resultado antes de fazer merge.

## Segurança da chave NVIDIA

Uma chave NVIDIA enviada em conversa pública ou commit deve ser considerada comprometida. Revogue-a e gere outra no painel NVIDIA. Configure a nova chave apenas como variável secreta `NVIDIA_API_KEY` no Render.
