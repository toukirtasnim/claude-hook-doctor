#!/bin/sh
# Fixture hook: prints invalid JSON on stdout.
printf '%s' '{not json'
exit 0
