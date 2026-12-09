
#!/usr/bin/env bash

set -euo pipefail

BASE_URL="http://localhost:8001"

command -v jq >/dev/null || {
    echo "É necessário instalar o jq."
    exit 1
}

TMP=$(mktemp -d)
ADMIN_COOKIE="$TMP/admin.cookie"
USER_COOKIE="$TMP/user.cookie"
BODY="$TMP/response.json"

RUN_ID="$(date +%s)-$RANDOM"
TEST_PASSWORD="NascTest!${RUN_ID}"

PATIENTS=()
USERS=()
PASSED=0

cleanup() {
    echo
    echo "Removendo registros temporários..."

    for id in "${PATIENTS[@]}"; do
        curl -sS -b "$ADMIN_COOKIE" \
            -X DELETE "$BASE_URL/patients/$id" \
            -o /dev/null -w "Paciente $id: %{http_code}\n" || true
    done

    for id in "${USERS[@]}"; do
        curl -sS -b "$ADMIN_COOKIE" \
            -X DELETE "$BASE_URL/users/$id" \
            -o /dev/null -w "Usuário $id: %{http_code}\n" || true
    done

    rm -rf "$TMP"
}

trap cleanup EXIT

request() {
    local expected="$1"
    local description="$2"
    shift 2

    local actual
    actual=$(curl -sS \
        -H "Content-Type: application/json" \
        -o "$BODY" \
        -w "%{http_code}" \
        "$@")

    if [[ "$actual" == "$expected" ]]; then
        echo "[PASS] $description ($actual)"
        PASSED=$((PASSED + 1))
    else
        echo "[FAIL] $description"
        echo "Esperado: $expected | Recebido: $actual"
        cat "$BODY"
        echo
        exit 1
    fi
}

admin() {
    local expected="$1"
    local description="$2"
    shift 2

    request "$expected" "$description" \
        -b "$ADMIN_COOKIE" "$@"
}

assert_json() {
    local description="$1"
    shift

    if jq -e "$@" "$BODY" >/dev/null; then
        echo "[PASS] $description"
        PASSED=$((PASSED + 1))
    else
        echo "[FAIL] $description"
        cat "$BODY"
        exit 1
    fi
}

echo "=== AUTENTICAÇÃO ==="

read -rp "E-mail do administrador: " ADMIN_EMAIL
read -rsp "Senha do administrador: " ADMIN_PASSWORD
echo

LOGIN=$(jq -n \
    --arg email "$ADMIN_EMAIL" \
    --arg password "$ADMIN_PASSWORD" \
    '{email: $email, password: $password}')

request 204 "Login administrativo" \
    -c "$ADMIN_COOKIE" \
    -X POST "$BASE_URL/auth" \
    -d "$LOGIN"

unset ADMIN_PASSWORD LOGIN

echo
echo "=== CRIAÇÃO DOS CUIDADORES ==="

for n in 1 2; do
    DATA=$(jq -n \
        --arg email "test-${RUN_ID}-${n}@example.com" \
        --arg password "$TEST_PASSWORD" \
        '{email: $email, password: $password, is_active: true}')

    admin 201 "Criar cuidador $n" \
        -X POST "$BASE_URL/users" \
        -d "$DATA"

    USERS+=("$(jq -er '.id' "$BODY")")
done

U1="${USERS[0]}"
U2="${USERS[1]}"

echo
echo "=== CADASTRO DE PACIENTES ==="

admin 201 "Cadastrar primeiro paciente" \
    -X POST "$BASE_URL/patients" \
    -d '{
        "name": "Patient Test 1",
        "birth_date": "2020-05-10",
        "nickname": "Teste",
        "sex": "male",
        "race_color": "brown",
        "user_id": "'"$U1"'",
        "relationship": "child"
    }'

PATIENTS+=("$(jq -er '.id' "$BODY")")
C1="${PATIENTS[0]}"

admin 201 "Cadastrar segundo paciente" \
    -X POST "$BASE_URL/patients" \
    -d '{
        "name": "Patient Test 2",
        "birth_date": "2021-08-15",
        "user_id": "'"$U1"'",
        "relationship": "ward"
    }'

PATIENTS+=("$(jq -er '.id' "$BODY")")
C2="${PATIENTS[1]}"

admin 200 "Listar pacientes" \
    "$BASE_URL/patients"

assert_json "Pacientes cadastrados aparecem na lista" \
    --arg c1 "$C1" --arg c2 "$C2" \
    'any(.[]; .id == $c1) and any(.[]; .id == $c2)'

admin 200 "Consultar paciente" \
    "$BASE_URL/patients/$C1"

assert_json "Dados cadastrados corretamente" \
    '.name == "Patient Test 1" and .birth_date == "2020-05-10"'

echo
echo "=== ALTERAÇÕES ==="

admin 200 "Atualização completa (PUT)" \
    -X PUT "$BASE_URL/patients/$C1" \
    -d '{
        "name": "Nome Atualizado",
        "birth_date": "2020-05-10"
    }'

assert_json "PUT substituiu os dados" \
    '.name == "Nome Atualizado" and .nickname == null'

admin 200 "Atualização parcial (PATCH)" \
    -X PATCH "$BASE_URL/patients/$C1" \
    -d '{"nickname": "Novo apelido"}'

assert_json "PATCH preservou os demais campos" \
    '.nickname == "Novo apelido" and .name == "Nome Atualizado" and .birth_date == "2020-05-10"'

admin 200 "Limpar campo opcional" \
    -X PATCH "$BASE_URL/patients/$C1" \
    -d '{"nickname": null}'

assert_json "Campo opcional removido" \
    '.nickname == null'

echo
echo "=== VALIDAÇÃO DOS CAMPOS ==="

admin 422 "Rejeitar nascimento futuro" \
    -X POST "$BASE_URL/patients" \
    -d '{"name": "Invalid", "birth_date": "2999-01-01"}'

admin 422 "Rejeitar nome vazio" \
    -X POST "$BASE_URL/patients" \
    -d '{"name": "", "birth_date": "2020-01-01"}'

admin 422 "Rejeitar nome nulo" \
    -X PATCH "$BASE_URL/patients/$C1" \
    -d '{"name": null}'

admin 422 "Rejeitar nascimento nulo" \
    -X PATCH "$BASE_URL/patients/$C1" \
    -d '{"birth_date": null}'

admin 422 "Rejeitar enum inválido" \
    -X PATCH "$BASE_URL/patients/$C1" \
    -d '{"race_color": "invalid"}'

admin 404 "Consultar paciente inexistente" \
    "$BASE_URL/patients/00000000-0000-0000-0000-000000000000"

echo
echo "=== RELACIONAMENTO N:N ==="

admin 204 "Vincular cuidador 1 ao paciente 1" \
    -X PUT "$BASE_URL/patients/$C1/users/$U1" \
    -d '{"relationship": "child"}'

admin 204 "Vincular cuidador 2 ao paciente 1" \
    -X PUT "$BASE_URL/patients/$C1/users/$U2" \
    -d '{"relationship": "child"}'

admin 204 "Vincular cuidador 1 ao paciente 2" \
    -X PUT "$BASE_URL/patients/$C2/users/$U1" \
    -d '{"relationship": "child"}'

admin 204 "Repetir vínculo existente" \
    -X PUT "$BASE_URL/patients/$C1/users/$U1" \
    -d '{"relationship": "child"}'

admin 204 "Vincular cuidador 2 como o próprio paciente 2" \
    -X PUT "$BASE_URL/patients/$C2/users/$U2" \
    -d '{"relationship": "self"}'

admin 409 "Impedir segundo usuário como o próprio paciente 2" \
    -X PUT "$BASE_URL/patients/$C2/users/$U1" \
    -d '{"relationship": "self"}'

admin 409 "Impedir cuidador 2 como outro paciente" \
    -X PUT "$BASE_URL/patients/$C1/users/$U2" \
    -d '{"relationship": "self"}'

admin 204 "Remover vínculo próprio do cuidador 2" \
    -X DELETE "$BASE_URL/patients/$C2/users/$U2"

admin 200 "Consultar cuidadores do paciente 1" \
    "$BASE_URL/patients/$C1/users"

assert_json "Exatamente dois cuidadores, sem duplicidade" \
    --arg u1 "$U1" --arg u2 "$U2" \
    'length == 2 and any(.[]; .id == $u1) and any(.[]; .id == $u2)'

admin 200 "Consultar pacientes do cuidador 1" \
    "$BASE_URL/users/$U1/patients"

assert_json "Cuidador possui os dois pacientes" \
    --arg c1 "$C1" --arg c2 "$C2" \
    'length == 2 and any(.[]; .id == $c1) and any(.[]; .id == $c2)'

admin 204 "Remover vínculo" \
    -X DELETE "$BASE_URL/patients/$C1/users/$U2"

admin 200 "Paciente permanece após desvinculação" \
    "$BASE_URL/patients/$C1"

admin 200 "Cuidador permanece após desvinculação" \
    "$BASE_URL/users/$U2"

admin 200 "Consultar vínculos restantes" \
    "$BASE_URL/patients/$C1/users"

assert_json "Somente cuidador 1 permanece vinculado" \
    --arg u1 "$U1" \
    'length == 1 and .[0].id == $u1'

admin 404 "Remover vínculo inexistente" \
    -X DELETE "$BASE_URL/patients/$C1/users/$U2"

echo
echo "=== CONTROLE DE ACESSO ==="

request 401 "Acesso sem autenticação" \
    "$BASE_URL/patients"

DATA=$(jq -n \
    --arg email "test-${RUN_ID}-1@example.com" \
    --arg password "$TEST_PASSWORD" \
    '{email: $email, password: $password}')

request 204 "Login como usuário comum" \
    -c "$USER_COOKIE" \
    -X POST "$BASE_URL/auth" \
    -d "$DATA"

ordinary() {
    local description="$1"
    shift

    request 403 "$description" \
        -b "$USER_COOKIE" "$@"
}

ordinary "Impedir listagem" \
    "$BASE_URL/patients"

ordinary "Impedir consulta individual" \
    "$BASE_URL/patients/$C1"

ordinary "Impedir cadastro" \
    -X POST "$BASE_URL/patients" \
    -d '{"name": "Proibido", "birth_date": "2020-01-01"}'

ordinary "Impedir atualização completa" \
    -X PUT "$BASE_URL/patients/$C1" \
    -d '{"name": "Proibido", "birth_date": "2020-01-01"}'

ordinary "Impedir atualização parcial" \
    -X PATCH "$BASE_URL/patients/$C1" \
    -d '{"name": "Proibido"}'

ordinary "Impedir exclusão" \
    -X DELETE "$BASE_URL/patients/$C1"

ordinary "Impedir criação de vínculo" \
    -X PUT "$BASE_URL/patients/$C1/users/$U2" \
    -d '{"relationship": "child"}'

ordinary "Impedir remoção de vínculo" \
    -X DELETE "$BASE_URL/patients/$C1/users/$U1"

ordinary "Impedir consulta de cuidadores" \
    "$BASE_URL/patients/$C1/users"

ordinary "Impedir consulta de pacientes por usuário" \
    "$BASE_URL/users/$U1/patients"

echo
echo "=== EXCLUSÃO E INTEGRIDADE REFERENCIAL ==="

admin 204 "Excluir paciente vinculado" \
    -X DELETE "$BASE_URL/patients/$C1"

admin 404 "Confirmar exclusão do paciente" \
    "$BASE_URL/patients/$C1"

admin 200 "Consultar vínculos após exclusão" \
    "$BASE_URL/users/$U1/patients"

assert_json "Vínculo removido e segundo paciente preservada" \
    --arg c2 "$C2" \
    'length == 1 and .[0].id == $c2'

admin 204 "Excluir cuidador vinculado" \
    -X DELETE "$BASE_URL/users/$U1"

admin 200 "Consultar segundo paciente" \
    "$BASE_URL/patients/$C2"

admin 200 "Consultar cuidadores restantes" \
    "$BASE_URL/patients/$C2/users"

assert_json "Exclusão do cuidador removeu o vínculo" \
    'length == 0'

admin 204 "Excluir segundo paciente" \
    -X DELETE "$BASE_URL/patients/$C2"

admin 204 "Excluir segundo cuidador" \
    -X DELETE "$BASE_URL/users/$U2"

PATIENTS=()
USERS=()

echo
echo "========================================"
echo "VALIDAÇÃO CONCLUÍDA"
echo "$PASSED verificações aprovadas."
echo "========================================"
