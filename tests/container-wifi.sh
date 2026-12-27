# Sourced from the local Docker and isolated archive smoke tests.
# Use identical synthetic observations in each runtime. Never probe the host.
check_adviser() {
    local adviser=( "$@" /usr/lib/blasto/adviser )
    "${adviser[@]}" present open passed unknown | grep -Fx '[scanned] Wi-Fi scan passed. Internet access is unverified.'
    "${adviser[@]}" present disabled untested unknown | grep -Fx '[disabled] Wi-Fi is turned off in software. Check Wi-Fi and airplane mode in the network settings.'
    "${adviser[@]}" present blocked untested unknown | grep -Fx '[switch] Wi-Fi is hardware blocked. Check the radio switch or airplane mode key.'
    "${adviser[@]}" radio disabled untested unknown | grep -Fx '[disabled] No Wi-Fi interface detected. Wi-Fi is turned off in software. Check Wi-Fi and airplane mode in the network settings.'
    "${adviser[@]}" radio blocked untested unknown | grep -Fx '[switch] No Wi-Fi interface detected. Wi-Fi is hardware blocked. Check the radio switch or airplane mode key.'
    "${adviser[@]}" radio open untested unknown | grep -Fx '[absent] No Wi-Fi interface detected. Hardware support is unknown.'
    "${adviser[@]}" radio open passed unknown | grep -Fx '[conflict] Unknown. Conflicting observations. Repeat the checks for one adapter.'
}
