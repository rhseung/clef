#!/bin/sh
exec vpx "$(dirname "$0")/src/cli/main.ts" "$@"