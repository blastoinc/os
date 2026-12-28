"""Catch VirtIO display warnings while a Desktop test guest powers off."""
import re

# systemd normally prints the first message. The kernel may be the only
# source if console logging is limited. Other architectures can omit both.
STOP = re.compile(rb"systemd-shutdown\[1\]: Powering off\.|reboot: Power down")
WARNING = re.compile(rb"WARNING: CPU:[^\r\n]{0,512}(?:drivers/gpu/drm/virtio/|\[virtio_gpu\])")


class Poweroff:
    """Inspect streamed serial data without keeping a second copy of the log."""

    def __init__(self):
        self.stopping = False
        self.tail = b""

    def observe(self, block):
        data = self.tail + block
        if not self.stopping:
            notice = STOP.search(data)
            if not notice:
                self.tail = data[-64:]
                return
            self.stopping = True
            data = data[notice.end():]
        if WARNING.search(data):
            raise RuntimeError("VirtIO GPU warning during guest shutdown")
        # One complete warning fits in this window. Reads can split any word.
        self.tail = data[-640:]
