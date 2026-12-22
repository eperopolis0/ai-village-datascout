# Shared by fire_pilot.sh / fire_main.sh / dryrun.sh / e2e_mock.sh.
# Runner: ./reps-src, a local clone of the rating harness with the campaign
# commits. The app is built with --argstr repsRev <HEAD>, so every REPS run records fetch_ref = that commit; a dirty
# tree is refused. THE SWITCH for what runs = TAG (one frozen job list, written by freeze_campaign.py).
C=CAMPAIGN_DIR
TAG=${TAG:-tc36def-org-allrooms-peers14-selfkeep-ipipyes-retest30-cacheanthropic}  # 12-07 org-allrooms: definitions + pronoun line + "Organizer" label + every qualifying room, 600 logs + mt_top fit; was tc36def-peers14-...
J=$C/frozen/jobs-$TAG.json
[ -e "$J" ] || { echo "REFUSED: no job list $J (freeze_campaign.py)"; exit 9; }
JSHA=$(sha256sum $J | cut -d' ' -f1)
cd $C/reps-src
[ -z "$(git status --porcelain)" ] || { echo "REFUSED: reps-src has uncommitted changes (one commit for every call)"; git status --short; exit 9; }
REV=$(git rev-parse HEAD)
grep -q "HARD_CAP_USD = 2000" lib/reps-experiment/reps_experiment/spend.py || { echo "REFUSED: hard cap line changed"; exit 9; }
export PATH=/nix/var/nix/profiles/default/bin:$PATH
APP=$(nix-build --no-out-link -A exec.village-rater --argstr repsRev $REV)
grep -q "REPS_FETCH_REF=.*$REV" $(readlink -f $APP) || { echo "REFUSED: the app does not record fetch_ref $REV"; exit 9; }
SWEEP=$(dirname $(grep -oP 'REPS_EXPERIMENT_BIN=\K\S+' $APP))/village-rater-sweep
E=experiments/village-rater
echo "$(date -u +%FT%TZ) campaign TAG=$TAG jobs_sha256=$JSHA reps_commit=$REV app=$APP"
COMMON="--app $APP --jobs $J --jobs-sha256 $JSHA --cell-source $E/launch/cell-source.json --scope everything --parts old14,peers4 --data-dir $C/data --spend-rates $E/launch/rates-openrouter.json --provider-pins $E/launch/provider-pins.json --spend-max-attempts 3"
# worker switches (do not raise without approval): defaults = the 12-06 refire
WORKERS=${WORKERS:-8}; WORKERS_MAX=${WORKERS_MAX:-8}; PER_PROVIDER=${PER_PROVIDER:-'{"anthropic": 4, "openai": 4, "google-ai-studio": 6, "xai": 4, "siliconflow": 2, "moonshotai": 4}'}
