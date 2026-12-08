# NASC — Simulador local de canais

> Esta pasta contém o **build** do painel administrativo React (`admin-frontend/`). Não edite `index.html` ou `assets/` aqui: altere o código em `admin-frontend/` e rode `npm run build`. O simulador HTML original descrito abaixo continua em `/frontend/legacy.html`; o painel React reproduz os mesmos fluxos nas telas "Chat direto" e "Chat via canal".

Interface HTML/JavaScript para testar o FastAPI local, sem dependências externas.

## Inicialização

No Git Bash, em C:/projects/NASC/backend:

```bash
uv run uvicorn app.main:app 2>&1 | tee -a app.log
```

Abra http://127.0.0.1:8000/frontend/ e faça login. Use Ctrl+F5 após alterações no HTML. Para acompanhar a pipeline, configure PIPELINE_LOG_LEVEL=DEBUG no .env e reinicie a API. DEBUG pode registrar dados pessoais; use dados de teste.

## Chat Web

Login via POST /auth. Mensagens via POST /chat, com message e conversation_id. Nova conversa envia conversation_id null. O painel Debug permite copiar ou retomar um UUID existente.

## Telegram simulado

POST /channel-messages, com X-Channel-API-Key. Informe a CHANNEL_API_KEY local no campo de senha; ela não é persistida. O login web não define a identidade Telegram: o vínculo no banco local determina o usuário. Use external_user_id e external_chat_id iguais, por exemplo 900000001.

### Vinculação local

1. Como administrador local, em /docs, execute POST /users/{user_id}/channels/telegram/link.
2. Extraia o token do parâmetro start do link retornado.
3. Na aba Telegram, informe a chave e os IDs fictícios.
4. Envie /start TOKEN com o token obtido.
5. Após sucesso, envie uma nova mensagem. Se o timestamp for anterior ao vínculo, aguarde um segundo e tente com novo ID.

Não abra o link no Telegram real. GET /users/{user_id}/channels lista vínculos; DELETE /users/{user_id}/channels/telegram remove o vínculo temporário. Não remova vínculos preexistentes sem confirmação.

### Payload

```json
{
  "channel": "telegram",
  "external_user_id": "900000001",
  "external_chat_id": "900000001",
  "external_message_id": "teste-001",
  "message_date": 1796371200,
  "message_type": "text",
  "message": "Quantas crianças estão vinculadas à minha conta?"
}
```

O timestamp é ilustrativo: a interface gera o horário atual em segundos Unix. ID vazio gera um ID novo; ID manual permanece até ser alterado. A conversa Telegram é definida pelo vínculo e chat externo no backend, sem seleção manual de UUID.

## Teste de deduplicação

1. Deixe o ID vazio e envie uma pergunta que exige ferramenta, como a contagem de crianças vinculadas.
2. Confira a resposta e os logs PIPELINE_CLASSIFICATION e LIST_CHILDREN.
3. Clique em Reenviar ultimo payload: repete exatamente o corpo anterior, inclusive ID e timestamp.
4. Esperado: CACHED_RESPONSE_SUPPRESSED, sem nova execução da pipeline ou ferramentas.
5. Digite outra mensagem, deixe o ID vazio e clique em Enviar duas vezes simultaneamente. São duas requisições concorrentes com o mesmo payload. Esperado: uma execução e uma supressão.
6. Confira os dois resultados no painel Debug e os logs do servidor. Chamadas repetidas de ferramentas dentro de uma única pipeline não comprovam duplicação de mensagens.

## Debug e limitações

O painel mostra endpoint, request, response, status HTTP, duração e conversation_id. As abas preservam separadamente as mensagens visíveis durante a sessão da página. A chave não aparece no painel de request. Recarregar a página perde o estado visual, mas não apaga conversas no banco.

Somente texto está implementado. O simulador não envia mensagens ao Telegram real, não testa áudio, webhook, Lambda, SQS ou entrega externa. A validação inicial foi de sintaxe JavaScript e git diff --check; testes funcionais no navegador ainda precisam ser executados.

## Contexto para novos chats com ChatGPT

O projeto está em C:/projects/NASC, backend em C:/projects/NASC/backend. O simulador está em backend/frontend/index.html. O banco local é independente do AWS. Para investigar, leia este README, o HTML, app/routers/channel_messages.py, app/services/channel_message.py, app/services/chat.py, app/repositories/channel_conversation.py e app.log. A pipeline está em app/pipeline. Use o Windows MCP para inspecionar o ambiente local quando disponível. Não exponha chaves, não altere AWS e não faça commit ou migração sem solicitação. Confirme resultados pelos logs, distinguindo execução da pipeline de chamadas individuais de ferramentas.
