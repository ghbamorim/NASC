# NASC — Admin Frontend

Painel administrativo em React (Vite) para a API NASC. O build é servido pelo FastAPI em `/frontend/`.

## Funcionalidades

| Tela | Endpoints |
| --- | --- |
| Login / logout | `POST /auth`, `DELETE /auth` (cookie httpOnly) |
| Painel | `GET /health`, contagens de usuários e pacientes |
| Usuários | `GET/POST /users`, `GET/PATCH/DELETE /users/{id}` |
| Detalhe do usuário | `GET /users/{id}/patients`, `PUT/DELETE /patients/{patient_id}/users/{user_id}`, `GET /users/{id}/channels`, `POST .../channels/telegram/link`, `DELETE .../channels/{channel}/token`, `DELETE .../channels/{channel}` |
| Pacientes | `GET/POST /patients`, `GET/PATCH/DELETE /patients/{id}`, `GET /patients/{id}/users`, `GET /patients/{id}/conditions`, `PUT/DELETE /patients/{id}/conditions/{condition_id}` |
| Chat direto | `POST /chat` (usuário autenticado, retomada por `conversation_id`) |
| Chat via canal | `POST /channel-messages` com `X-Channel-API-Key`, reenvio do último payload, envio duplo concorrente, vínculo `/start TOKEN` gerado a partir de um usuário |
| Áudio | `POST /audio/synthesize` (retorna `audio/ogg`) |

Um painel de debug mostra método, rota, status, duração, request e response das últimas 50 chamadas. A chave de canal fica só em memória.

Sem endpoint `/me`, a sessão é detectada por `GET /users`: 401 = deslogado, 403 = usuário comum (vê apenas chats e áudio).

O simulador HTML anterior continua disponível em `/frontend/legacy.html` (fonte em `public/legacy.html`).

## Desenvolvimento

Com a API rodando em `127.0.0.1:8000` (veja `backend/frontend/README.md`):

```bash
npm install
npm run dev        # http://localhost:5173/frontend/ (proxy para a API)
```

Outra URL de API: `NASC_API_URL=http://host:porta npm run dev`.

## Build

```bash
npm run build
```

Gera `index.html`, `assets/`, `favicon.svg` e `legacy.html` em `backend/frontend/`. O `README.md` dessa pasta é preservado (`scripts/clean-dist.mjs` remove apenas os artefatos gerados). Acesse em http://127.0.0.1:8000/frontend/.
