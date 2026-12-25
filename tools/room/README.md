# Комната школьника

Комната построена кодом в Blender, свет и тени рассчитаны заранее и лежат в картинках. Сайт показывает готовый результат.

- `room.py` — геометрия, свет, расстановка товаров, запекание. `goods.json` — где лежит каждый товар
  (`at` — центр и высота опоры, `top` — точка подвеса, `rot` — повороты по очереди). 1 единица = 10 см.
- `pack.mjs` — сжимает комнату и собирает облегчённые модели товаров в один файл.
- Камеры — `frontend/src/demo/room/views.json` (общие для Blender и сайта).

```
pip install bpy==4.5.18 numpy opencv-python-headless      # Python 3.11
python room.py ../../frontend/src/demo/models out preview all   # быстрый кадр
SAMPLES=48 python room.py ../../frontend/src/demo/models out bake   # около 6 минут на 4 ядрах
npm i @gltf-transform/core @gltf-transform/functions @gltf-transform/extensions meshoptimizer sharp
node pack.mjs out/room_raw.glb ../../frontend/src/demo/models ../../frontend/src/demo/room
cp out/places.json ../../frontend/src/demo/room/
```

Передвинули или добавили товар — свет нужно запечь заново: тени товаров нарисованы на парте и стене.
Новый товар также вписать в `ZONES` (`frontend/src/demo/room/view.ts`).
