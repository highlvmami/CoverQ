import sys

if len(sys.argv) >= 2 and sys.argv[1] == "--self-test":
    from installer.selftest import run

    raise SystemExit(run(sys.argv[2:]))

from installer.wizard import main

raise SystemExit(main())
