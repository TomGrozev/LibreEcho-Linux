#!/usr/bin/env bash
# Replay the LibreEcho series onto the latest stable release of the next LTS
# and report which commits apply cleanly.  If every commit applies, also try
# to build the production defconfig.
#
# Our commits are the non-merge commits not reachable from the upstream
# stable tag the tree is on (v6.18.SUBLEVEL from the Makefile), from the
# branch point, or from the retired 6.1 line, so stable merges and the
# merges of our own pull requests are both handled.  Subtree squash commits
# (git-subtree-dir: trailer) are skipped: their paths are relative to the
# subtree, and the connectivity repository has its own canary.
#
# The tree moved from 6.1 to 6.18 by a merge that kept the 6.18 tree and
# recorded the old 6.1 line as its second parent (RETIRED_LINE).  That
# line's commits are reachable from HEAD but are not part of the 6.18
# series, so they are excluded too.
#
# NEXT_LTS is a series such as 7.4, or "latest" (the default) for the
# newest stable series: until the next LTS is announced, the newest stable
# release is the best predictor of what the next port will meet.
#
#   libreecho/next_lts_canary.sh [--strict] [NEXT_LTS]    (default latest)
#   libreecho/next_lts_canary.sh --list-series   (print the series and exit)
#
# Writes a Markdown report to stdout (and to $GITHUB_STEP_SUMMARY when set).
# Exits non-zero on infrastructure errors; with --strict, also when a commit
# does not apply or the build fails.
set -euo pipefail

STRICT=0
LIST_ONLY=0
case "${1:-}" in
--strict) STRICT=1; shift ;;
--list-series) LIST_ONLY=1; shift ;;
esac
NEXT_LTS=${1:-latest}
BRANCH_POINT=${BRANCH_POINT:-v6.18.58}
# The release/0.15.0 head on the 6.1 line when it was replaced by 6.18.
RETIRED_LINE=${RETIRED_LINE-9661ed7b5c8a67a10780d1f5f6b76cde5343e286}
STABLE_URL=${STABLE_URL:-https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git}
WORK=${WORK:-$(mktemp -d)}

root=$(git rev-parse --show-toplevel)
cd "$root"

if ! git rev-parse -q --verify "refs/tags/$BRANCH_POINT" >/dev/null; then
	git fetch -q --depth 1 "$STABLE_URL" "refs/tags/$BRANCH_POINT:refs/tags/$BRANCH_POINT"
fi
# The stable release this tree has been merged up to.  Fetch its history back
# to the branch point so that rev-list can exclude every upstream commit.
base=$(make -s -C "$root" kernelversion | sed -E 's/^([0-9]+\.[0-9]+\.[0-9]+).*/v\1/')
if [ "$base" != "$BRANCH_POINT" ] &&
	! git rev-parse -q --verify "refs/tags/$base" >/dev/null; then
	git fetch -q --shallow-exclude="$BRANCH_POINT" "$STABLE_URL" "refs/tags/$base:refs/tags/$base"
fi

exclude=("^$BRANCH_POINT" "^$base")
if [ -n "$RETIRED_LINE" ]; then
	# Fail closed: without it the whole 6.1 line would be replayed.
	git rev-parse -q --verify "$RETIRED_LINE^{commit}" >/dev/null ||
		{ echo "retired line $RETIRED_LINE is not in this clone" >&2; exit 2; }
	exclude+=("^$RETIRED_LINE")
fi
mapfile -t series < <(git rev-list --reverse --topo-order --no-merges \
	--invert-grep --grep='^git-subtree-dir:' HEAD "${exclude[@]}")
[ "${#series[@]}" -gt 0 ] || { echo "no LibreEcho commits since $base" >&2; exit 2; }
if [ "$LIST_ONLY" -eq 1 ]; then
	printf '%s\n' "${series[@]}"
	exit 0
fi

if [ "$NEXT_LTS" = latest ]; then
	pattern='v*'
else
	pattern="v$NEXT_LTS.*"
fi
tag=$(git ls-remote --tags --refs "$STABLE_URL" "$pattern" |
	awk -F/ '{print $3}' | grep -E '^v[0-9]+\.[0-9]+(\.[0-9]+)?$' |
	sort -V | tail -1)
[ -n "$tag" ] || { echo "no $NEXT_LTS stable tag found" >&2; exit 2; }
git fetch -q --depth 1 "$STABLE_URL" "refs/tags/$tag:refs/tags/$tag"

tree="$WORK/tree"
git worktree add -q --detach "$tree" "$tag"
trap 'git -C "$root" worktree remove --force "$tree" >/dev/null 2>&1 || true' EXIT

report="$WORK/report.md"
applied=0
failed=0
{
	echo "## LibreEcho series on $tag"
	echo
	echo "| Result | Commit | Conflicting files |"
	echo "|---|---|---|"
} > "$report"

for c in "${series[@]}"; do
	subject=$(git log -1 --format=%s "$c" | sed 's/|/\\|/g')
	short=$(git rev-parse --short=12 "$c")
	if git -C "$tree" -c user.name=canary -c user.email=canary@invalid \
		cherry-pick --allow-empty "$c" >/dev/null 2>&1; then
		applied=$((applied + 1))
		echo "| ok | \`$short\` $subject | |" >> "$report"
	else
		files=$(git -C "$tree" diff --name-only --diff-filter=U | sed 's/^/`/; s/$/`/' | paste -sd ' ')
		git -C "$tree" cherry-pick --abort
		failed=$((failed + 1))
		echo "| **conflict** | \`$short\` $subject | $files |" >> "$report"
	fi
done

{
	echo
	echo "$applied of ${#series[@]} commits apply cleanly; $failed need porting."
	echo "A commit is applied on top of the ones above that applied, so a"
	echo "conflict can come from an earlier commit that did not."
} >> "$report"

build_failed=0
if [ "$failed" -eq 0 ]; then
	out="$WORK/out"
	kmake() {
		make -C "$tree" O="$out" ARCH=arm CROSS_COMPILE=arm-linux-gnueabihf- \
			LD=arm-linux-gnueabihf-ld.bfd "$@"
	}
	if kmake mt8163_arm32_defconfig >"$WORK/build.log" 2>&1 &&
		kmake olddefconfig >>"$WORK/build.log" 2>&1 &&
		kmake -j"$(nproc)" zImage dtbs modules >>"$WORK/build.log" 2>&1; then
		echo "Build of mt8163_arm32_defconfig: **ok**." >> "$report"
	else
		build_failed=1
		{
			echo "Build of mt8163_arm32_defconfig: **failed**."
			echo
			echo '```'
			grep -E ' error: |Error [0-9]' "$WORK/build.log" | head -50
			echo '```'
		} >> "$report"
	fi
fi

cat "$report"
if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
	cat "$report" >> "$GITHUB_STEP_SUMMARY"
fi

if [ "$STRICT" -eq 1 ] && { [ "$failed" -ne 0 ] || [ "$build_failed" -ne 0 ]; }; then
	exit 1
fi
