#!/bin/sh
# EPL 승부예측 대시보드 — 수집·예측·게시를 한 번에.
#
#   sh publish.sh            # 갱신 + 커밋 + push (main · gh-pages)
#   sh publish.sh --dry-run  # 파이프라인만 돌리고 push는 하지 않음
#
# 성공하면 마지막 줄에 "PUBLISHED ..." 또는 "NOCHANGE ..." 를 출력한다.
set -eu

REPO_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$REPO_DIR"

# LightGBM 은 이 환경에서 libgomp 가 필요하다(있으면 경로만 추가).
if [ -f /workspace/epl-model/lib/libgomp.so.1 ]; then
  LD_LIBRARY_PATH=/workspace/epl-model/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}
  export LD_LIBRARY_PATH
fi

EPL_AUTO=1
export EPL_AUTO

echo "[1/3] 파이프라인 실행"
python3 -m pipeline.run

echo "[2/3] 변경 확인"
git add -A
if git diff --cached --quiet; then
  echo "NOCHANGE $(date -u +%Y-%m-%dT%H:%MZ)"
  exit 0
fi

if [ "${1:-}" = "--dry-run" ]; then
  echo "DRYRUN 변경 있음(커밋 생략)"
  git reset -q
  exit 0
fi

echo "[3/3] 커밋 & push (main · gh-pages)"
git -c user.name="epl-forecast-bot" -c user.email="actions@users.noreply.github.com" \
    commit -q -m "chore: EPL 승부예측 갱신 ($(date -u +%Y-%m-%dT%H:%MZ))"

i=1
while [ "$i" -le 5 ]; do
  if git pull --rebase --autostash -X theirs origin main >/dev/null 2>&1 \
     && git push origin HEAD:main HEAD:gh-pages >/dev/null 2>&1; then
    echo "PUBLISHED $(git rev-parse --short HEAD) $(date -u +%Y-%m-%dT%H:%MZ)"
    exit 0
  fi
  echo "push 재시도 $i"
  sleep $((i * 4))
  i=$((i + 1))
done

echo "push 실패 — 커밋은 로컬에 남아 있음" >&2
exit 1
