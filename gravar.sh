#!/usr/bin/env bash
# Grava no repositório o que a execução produziu. uso: bash gravar.sh <autor> "<mensagem>" arquivos ou pastas...
# LEU=nao (a fonte não respondeu): grava só a situação da coleta; dado pela metade nunca entra.
# SEMPRE="pasta": o que pode ser gravado mesmo sem a leitura completa (parte já fechada, que a próxima tentativa aproveita).
set -u
autor="$1"; mensagem="$2"; shift 2
git config user.name "$autor"; git config user.email "$autor@users.noreply.github.com"
if [ "${LEU-sim}" = "sim" ]; then
  for f in "$@"; do if [ -e "$f" ]; then git add -A -- "$f"; fi; done
else
  mensagem="$mensagem (fonte sem resposta)"
fi
for f in ${SEMPRE-} dados/situacao_coletas; do if [ -e "$f" ]; then git add -A -- "$f"; fi; done
if git diff --cached --quiet; then echo "nada mudou"; exit 0; fi
git commit -q -m "$mensagem"
git stash push -q -u 2>/dev/null || true      # o que não é para gravar não pode impedir a atualização
for i in 1 2 3 4 5 6; do
  if git pull -q --rebase -X theirs origin main && git push -q origin HEAD:main; then echo "gravado: $mensagem"; exit 0; fi
  git rebase --abort 2>/dev/null || true
  sleep $((8 + RANDOM % 20))
done
echo "::warning title=Gravação::não foi possível gravar agora; a próxima execução lê e grava de novo"
exit 1
