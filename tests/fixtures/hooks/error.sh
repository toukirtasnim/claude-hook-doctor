#!/bin/sh
# Fixture hook: non-blocking error with exit 1.
echo "something went wrong" >&2
exit 1
