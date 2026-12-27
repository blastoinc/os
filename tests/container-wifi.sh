# Sourced from the local Docker and isolated archive smoke tests.
# Use identical synthetic observations in each runtime. Never probe the host.
# Compare the entire reply, including its final newline. Both callers set pipefail.
expect_adviser_reply() {
    local reply=$1
    shift
    if ! "$@" | cmp -s - <(printf '%s\n' "$reply"); then
        printf 'Unexpected adviser result for %s\n' "$reply" >&2
        return 1
    fi
    printf '%s\n' "$reply"
}

check_adviser() {
    local adviser=( "$@" /usr/lib/blasto/adviser )
    expect_adviser_reply '[scanned] Wi-Fi scan passed. Internet access is unverified.' \
        "${adviser[@]}" present open passed unknown || return 1
    expect_adviser_reply '[disabled] Wi-Fi is turned off in software. Check Wi-Fi and airplane mode in the network settings.' \
        "${adviser[@]}" present disabled untested unknown || return 1
    expect_adviser_reply '[switch] Wi-Fi is hardware blocked. Check the radio switch or airplane mode key.' \
        "${adviser[@]}" present blocked untested unknown || return 1
    expect_adviser_reply '[disabled] No Wi-Fi interface detected. Wi-Fi is turned off in software. Check Wi-Fi and airplane mode in the network settings.' \
        "${adviser[@]}" radio disabled untested unknown || return 1
    expect_adviser_reply '[switch] No Wi-Fi interface detected. Wi-Fi is hardware blocked. Check the radio switch or airplane mode key.' \
        "${adviser[@]}" radio blocked untested unknown || return 1
    expect_adviser_reply '[absent] No Wi-Fi interface detected. Hardware support is unknown.' \
        "${adviser[@]}" radio open untested unknown || return 1
    expect_adviser_reply '[conflict] Unknown. Conflicting observations. Repeat the checks for one adapter.' \
        "${adviser[@]}" radio open passed unknown || return 1
}
