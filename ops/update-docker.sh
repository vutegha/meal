#!/bin/bash
# Mise à jour automatique du serveur depuis GitHub (à lancer par cron, ex. toutes les 15 min) :
#   cp /home/traceo/app/ops/update-docker.sh /home/traceo/update-docker.sh   (copie hors du dépôt :
#   bash lit le script pendant que git le remplacerait)
#   */15 * * * * /home/traceo/update-docker.sh
# - Ne déploie que si GitHub a un commit plus récent que le dernier déploiement RÉUSSI
#   (noté dans $STATE_FILE) : un build raté est retenté au passage suivant.
# - S'arrête (sans rien casser) si un fichier suivi par git a été modifié sur le serveur.
# - Sauvegarde la base avant les migrations ; les migrations Alembic sont lancées par le
#   service « migrate » de docker compose (pas de commande à part).
# - Un seul passage à la fois (verrou) ; tout est écrit dans $LOG_FILE.
set -uo pipefail
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin

REPO_DIR="${REPO_DIR:-/home/traceo/app}"
BRANCH="${BRANCH:-main}"
LOG_FILE="${LOG_FILE:-/home/traceo/deploy.log}"
STATE_FILE="${STATE_FILE:-/home/traceo/.deployed-commit}"
# Profils docker compose en plus (ex. COMPOSE_PROFILES=demo pour la démonstration).
export COMPOSE_PROFILES="${COMPOSE_PROFILES:-}"

# Clé SSH de déploiement seulement si elle existe (le dépôt public se lit sans clé).
if [ -f /home/traceo/.ssh/github_deploy ]; then
  export GIT_SSH_COMMAND="ssh -i /home/traceo/.ssh/github_deploy -o IdentitiesOnly=yes"
fi

exec 9>/tmp/update-docker.lock
flock -n 9 || exit 0

log() { echo "$(date '+%F %T'): $*" >> "$LOG_FILE"; }
fail() { log "ÉCHEC : $*"; exit 1; }

cd "$REPO_DIR" || fail "dossier $REPO_DIR introuvable"

git fetch --quiet origin "$BRANCH" >> "$LOG_FILE" 2>&1 || fail "git fetch"
REMOTE=$(git rev-parse FETCH_HEAD)
DEPLOYED=$(cat "$STATE_FILE" 2>/dev/null || echo none)
[ "$REMOTE" = "$DEPLOYED" ] && exit 0

log "========================================"
log "Nouvelle version ${REMOTE:0:7} (déployée : ${DEPLOYED:0:7})"

# 0. Un fichier suivi par git modifié à la main sur le serveur bloquerait la mise à jour :
#    on s'arrête avec un message clair. Les réglages propres au serveur (ports derrière Apache…)
#    vont dans docker-compose.override.yml, non suivi, que docker compose lit tout seul.
if ! git diff --quiet || ! git diff --cached --quiet; then
  fail "fichiers modifiés sur le serveur : $(git diff --name-only | tr '\n' ' ')— déplacer ces réglages dans docker-compose.override.yml puis git checkout -- <fichier>"
fi

# 1. Sauvegarde avant migration (service backup, sinon copie brute de la base).
mkdir -p /home/traceo/backups
find /home/traceo/backups -name "meal-*.dump" -mtime +14 -delete
if ! docker compose run --rm backup now >> "$LOG_FILE" 2>&1; then
  docker compose exec -T db pg_dump -U meal -d meal -Fc \
    > "/home/traceo/backups/meal-$(date +%Y%m%d-%H%M%S).dump" 2>> "$LOG_FILE" \
    || fail "sauvegarde de la base"
fi

# 2. Code.
git checkout --quiet "$BRANCH" >> "$LOG_FILE" 2>&1 || fail "git checkout $BRANCH"
git merge --ff-only FETCH_HEAD >> "$LOG_FILE" 2>&1 || fail "git merge (historique divergent sur le serveur)"

# 3. Build + redémarrage ; le service migrate applique les migrations avant l'API.
docker compose up -d --build --remove-orphans >> "$LOG_FILE" 2>&1 || fail "docker compose up --build"
[ "$(docker compose ps -a migrate --format '{{.ExitCode}}' 2>/dev/null | tail -1)" = "0" ] \
  || fail "migrations (docker compose logs migrate)"

docker image prune -f >> "$LOG_FILE" 2>&1
echo "$REMOTE" > "$STATE_FILE"
log "Déploiement de ${REMOTE:0:7} terminé avec succès."
