#!/bin/sh
# Fixture hook: blocks with exit 2.
echo "blocked by fixture" >&2
exit 2
