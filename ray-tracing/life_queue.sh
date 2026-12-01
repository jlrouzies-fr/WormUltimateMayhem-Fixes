#!/bin/sh
# Wait (at most MAXWAIT s, default 5400) until the game slot is given to fx-light, or is free
# with fx-light first in the queue (or an empty queue); then run the life batches: a day level
# with an explosion, then Grave Danger (night) without one. The slot is given back at the end.
cd "$(dirname "$0")"
T0=$(date +%s)
while :; do
  s=$(sh stream.sh slot 2>&1)
  head=$(echo "$s" | sed -n 's/^queue: //p' | cut -d, -f1 | tr -d ' ')
  if echo "$s" | grep -q "given to fx-light"; then break; fi
  if echo "$s" | grep -q "^slot: free" && { [ "$head" = "fx-light" ] || [ "$head" = "(empty)" ]; }; then break; fi
  [ $(( $(date +%s) - T0 )) -lt ${MAXWAIT:-5400} ] || { echo "gave up waiting $(date +%T)"; echo "$s"; exit 3; }
  sleep 10
done
echo "slot for fx-light $(date +%T)"
sh stream.sh slot take fx-light 15 || exit 3
NOSLOT=1 KEEP=1 LEVEL="Apple Core" WAITMAX=240 sh life_test.sh lday2
NOSLOT=1 KEEP=1 NOBOOM=1 LEVEL="Grave Danger" sh life_test.sh lnight2
sh stream.sh slot give
echo "done $(date +%T)"
