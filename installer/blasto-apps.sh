# Keep shell startup non-interactive. Never start APT from a login script.
case "$-" in
    *i*) if [ -t 0 ] && [ -t 1 ] && [ "$(id -un)" = blasto ]; then
            /usr/bin/blasto-apps --hint || :
         fi ;;
esac
