#!/usr/bin/env bash
# Вся кімната з нуля: ./build.sh МАТЕРІАЛИ РОБОЧА_ПАПКА   (перед цим — кроки з README)
set -euo pipefail
cd "$(dirname "$0")"
SRC=$1 W=$2 ROOM=../../frontend/src/demo/room
mkdir -p "$W"
[ -d "$W/tex" ] || python tex.py "$SRC/diff" "$W/tex"          # малюнки: дуб, вагонка, тканини, картини на стіні
[ -d "$W/lite" ] || node lite.mjs ../../frontend/src/demo/models "$W/lite" # полегшені товари
python room.py "$SRC/ph" "$W/tex" "$W/lite" "$W/out"                  # геометрія й розстановка
python nrm.py "$W/out"                                            # вивернута поверхня вийшла б чорною
SAMPLES=${SAMPLES:-64} python bake.py "$W/out"                    # світло: 4 ядра — приблизно пів години
node pack.mjs "$W/out" "$ROOM" hi & node pack.mjs "$W/out" "$ROOM" lo & wait
rm -f "$ROOM/things.json"
python scene.py "$W/out" "$ROOM"                                  # room.json: де лежать речі й скільки важать файли
