"""O auxiliar do link de verdade, com um Tailscale de mentira que fica no ar."""

import sys

from services import funnel

funnel._program = lambda: sys.executable
FAKE = (
    "import sys, time; print('https://pc.exemplo.ts.net:8443/', flush=True); time.sleep(120)"
)
_popen = funnel.subprocess.Popen
funnel.subprocess.Popen = lambda command, **kwargs: _popen([sys.executable, "-c", FAKE], **kwargs)

if __name__ == "__main__":
    funnel.main()
