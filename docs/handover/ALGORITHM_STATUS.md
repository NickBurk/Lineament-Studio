# Научный срез

[Каталог](ALGORITHM_CATALOG.json) привязан к исходному SHA. inventory_id — индекс документа. Точная операция и версия только в worker_profiles → profiles. Модули без версии не получают искусственный номер. Версия конвейера может отличаться от версии его этапа. executor не использует IPC. Поля run — объединение маршрутов. Не посылать их одновременно. Условия и единицы вложенных полей в engineering_parameters, диапазоны формы в qt_controls и method_settings. Нет default — не подставлять произвольное число. Стартовые настройки не являются научными рекомендациями.

| Метод | Основание | Desktop | Профили Worker | Ограничения |
|---|---|---|---|---|
| hillshade | Horn и освещение, DEM → рельефная тень | run | hillshade@2.0.1 | 315°/45°, z=1, 512 px. Ошибка при неверном пересчёте высоты |
| multidirectional | Взвешенное среднее положительной ламбертовой освещённости DEM | run | multidirectional_hillshade@1.0.0 | 8 направлений через 45°, высота 45°, z=1, равные веса, 512 px. Не эквивалент GDAL |
| slope | Horn 3×3 в физической метрике, DEM → градусы | run | slope@1.0.0 | 1024 px, halo 1, контроль ≤1e-5° на плоскости, dem/source см. KNOWN_ISSUES |
| curvature | Физический лапласиан DEM → знаковая кривизна | run | curvature_laplacian@1.0.0 | 1/м, не профильная кривизна |
| tpi | Высота относительно соседей DEM | run | tpi@1.0.0 | Радиус в м >0, начальный 0 требует ввода |
| lrm | Остаток после квадратичного тренда DEM | run | local_relief@1.0.0 | Радиус м >0, достаточно валидных соседей для определения поверхности |
| canny | Градиент, подавление немаксимумов, гистерезис → границы для Hough | run | canny_hough@1.0.0, canny_hough@1.1.0, canny_hough@1.2.0, canny_hough@1.3.0, canny_hough@1.4.0, canny_hough@1.5.0 | σ 1 px, 20/60 окно, 20/80 глобально. Mixed только 1.4/1.5. Окно ≤1 млн px |
| log | Лапласиан гауссиана и нулевые переходы → границы для Hough | run | log_hough@1.0.0, log_hough@1.1.0 | σ 1.2 px в [0.5,16], порог 0.02 >0. Только валидное окно |
| lsd | Прямой поиск сегментов LSD на окне DEM | run | lsd@1.0.0 | Минимум 20 px, без Hough |
| edlines | Edge Drawing → отрезки | run | edlines@1.0.0 | Минимум 20 px, без Hough |
| hough | Голосование ρ/θ и восстановление сегментов → проектная геометрия | run | canny_hough@1.0.0, canny_hough@1.1.0, canny_hough@1.2.0, canny_hough@1.3.0, canny_hough@1.4.0, canny_hough@1.5.0, log_hough@1.0.0, log_hough@1.1.0 | Окно 1 px, π/180 рад, 20 голосов, 20 px, разрыв 2 px. Глобально 180 углов, 0 в UI значит 20 м. Не сшивать независимые Hough |
| multiscale | Полные блоки DEM → агрегированная сетка для детекции | run | canny_hough@1.3.0 | 0 отключает, 1…16 px. Не совмещать с refine |
| ensemble | Сопоставление линий по расстоянию, углу и перекрытию → GeoJSON | ensemble | — | distance_m >0, 15°, доля 0.5, один источник |
| standard | Отмывки 8×3 → сопоставленные линии | standard_ensemble | standard_ensemble_export@1.0.0 | 1/2/4, окно 96…512 px, не глобальная серия |
| postprocessing | Метрическая фильтрация, слияние и устранение дубликатов | run | canny_hough@1.2.0 | До 2000, разрыв 0.2 м, смещение 0.1 м, дубли 0.15 м, угол 8° |
| lsm_dem | Пространственная, направленная, масштабная и морфометрическая поддержка → ZIP карт | support | — | σ и отсечение в м >0, 0 требует ввода, полный режим по запросу, не вероятность разлома |
| structure | Проектные линии → длина, прямолинейность, осевая роза | statistics | — | м, modulo 180°, 18 интервалов, до 2000 линий |
| density | Равномерное дисковое ядро в наблюдаемой области → плотность | density | — | Радиус м >0, ≤10⁶ px и ≤2000 линий |
| nodes | Пересечения и сближения → кандидаты узлов | nodes | — | 15°, сближение и объединение 0 м, ≤4000 событий |
| geometric_rank | Средние ранги длины и прямолинейности → относительный балл | statistics | — | м и доля, зависит от когорты |
| user_rank | Взвешенные метрики линий по профилю → пользовательский балл | custom_rank | — | JSON schema_version 1, ≤16384 байт, м, градусы, °/м, без неявного профиля |
| geological_order | Экспертная атрибуция линии → ревизия решения | review_snapshot | expert_review_snapshot@1.1.0 | Порядок отдельно от ранга. Уверенность 1…5, 0 в UI не назначено |
| smart_tuning | Окно DEM → сравнение настроек | tuning_preview | dem_tuning_preview@1.0.0 | Канал 1, локальный совет без автоматической замены |
| smart_label_qa | Снимок и когорта → порядок проверки и QA | review_advice | review_candidate_advice@1.0.0 | Расстояние м, исходное решение сохраняется |
| random_forest | Аннотированные данные → ансамбль деревьев RF | forest_train | train_review_forest@1.0.0 | Seed и правила разделения см. параметры, не переносить метрики на новый регион |
| extra_trees | Случайные разбиения деревьев → модель | forest_train | train_review_extra_trees@1.0.0 | Проверить территориальное разделение и seed |
| gradient_boost | Последовательная коррекция ансамбля → модель | forest_train | train_review_gradient_boost@1.0.0 | Проверить независимую выборку и seed |

Результаты [CI и JUnit](CURRENT_STATUS.md) дают инженерное покрытие перечисленных модулей. Полнорастровый синтетический benchmark см. [#69](https://github.com/NickBurk/Lineament-Studio/pull/69). Его нельзя приписать другим методам или итоговой сборке. Числа без воспроизводимой привязки к машине, корпусу и версии не включены. Следующий шаг для каждой строки — [валидация](../../09_SCIENCE_AND_QA/SCIENTIFIC_VALIDATION.md) и [корпус](../../09_SCIENCE_AND_QA/BENCHMARK_DATASETS.md), раздельные территории обучения и проверки, точность и чувствительность в физических единицах, покрытие NoData и границ. Ни один индекс не доказывает тектоническую природу линии.

## PRE-003 / NFR-PERF-001 · инженерная проверка Slope 1.0.0

[Windows Worker из Portable #119](../../V1_RELEASE_COMPLETION.md#slope-119) проверен на 1k–20k. В каталоге указаны отдельные Windows и Linux измерения. Время внешнего процесса со всеми проверками и время ядра напрямую не сравнивать. В Windows дополнительно проверены тип маски и конечность каждого валидного отсчёта.

Срез ad6370b4ad26d4a6d15d30fd41c1e6fd038916c3. Linux, Xeon Platinum 8573C, cgroup 2 CPU и 8 GiB, CPython 3.11.18, Rasterio 1.4.4, GDAL 3.10.3, NumPy 2.4.6. По одному процессу на размер. Время wall и CPU относятся только к slope.run, peak RSS включает подготовку входа. Промежуточные размеры файлов измерялись в progress, без кэша ОС и без входного DEM. Это нижняя граница необходимого места. Хеши входа и результата для каждого запуска в JSON.

| Сторона, px | Секунды | CPU, с | RSS, KiB | Выход, байт | Валидные px | max ошибка, ° |
|---:|---:|---:|---:|---:|---:|---:|
| 1000 | 0.388 | 0.388 | 149988 | 10344 | 995995 | 3.788720341901808e-07 |
| 5000 | 6.067 | 6.043 | 275824 | 169547 | 24979995 | 3.788720341901808e-07 |
| 10000 | 24.492 | 24.361 | 294952 | 568055 | 99959995 | 3.788720341901808e-07 |
| 20000 | 94.439 | 94.167 | 292156 | 2138728 | 399919995 | 3.788720341901808e-07 |

Внутренность плоскости проверена независимо по arctan(hypot(0.2,0.3)). Внешняя рамка и 3×3 вокруг пропуска должны быть невалидны, включая пересечение шва. Проверены float32, -1, внутренняя маска, CRS, affine, единицы, монотонный прогресс. Плоскость сильно сжимается. Нельзя экстраполировать на реальные ЦМР, полную цепочку Worker, точный пик временного диска, GUI или Windows. OQ-20/OQ-31 открыты.

Для повторения на этом SHA сохраните блок в slope_bench.py вне дерева. Запустите из корня на Linux с PYTHONPATH=$PWD/src, GDAL_CACHEMAX=128 и OPENBLAS_NUM_THREADS=1, отдельным .venv/bin/python для каждого аргумента 1000, 5000, 10000 и 20000. Установите зависимости по lock. Не повторяйте без изменения условий.

```python
import hashlib,json,math,resource,sys,time,tempfile
from pathlib import Path
import numpy as np,rasterio
from rasterio.transform import from_origin
from lineament_core.science import slope

assert Path(slope.__file__).resolve().is_relative_to(Path.cwd())
n=int(sys.argv[1])
def digest(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()
def xy(w):
    y,x=np.ogrid[int(w.row_off):int(w.row_off+w.height),int(w.col_off):int(w.col_off+w.width)]
    return y,x

with tempfile.TemporaryDirectory() as d:
    src,out=Path(d)/'dem.tif',Path(d)/'slope.tif'
    tr=from_origin(400000,6000000,10,10)
    r=min(1024,n//2 if n<1026 else 1024)
    with rasterio.open(src,'w',driver='GTiff',dtype='float32',width=n,height=n,
            count=1,nodata=-9999,transform=tr,crs='EPSG:32633',tiled=True,
            blockxsize=256,blockysize=256,compress='deflate',predictor=3) as ds:
        ds.set_band_unit(1,'m')
        for _,w in ds.block_windows(1):
            y,x=xy(w)
            z=(2*x+3*y+75).astype('float32')
            z[(x==r)&(y==r)]=-9999
            ds.write(z,1,window=w)
    samples=[];progress=[]
    def tick(v):
        progress.append(v)
        samples.append(sum(p.stat().st_size for p in Path(d).rglob('*') if p.is_file() and p!=src))
    start=time.monotonic();cpu=time.process_time()
    slope.run(src,out,slope.SlopeParameters(1),tile=1024,progress=tick)
    wall=time.monotonic()-start;cpu=time.process_time()-cpu
    rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    assert progress[-1]==1 and progress==sorted(progress)
    target=math.degrees(math.atan(math.hypot(.2,.3)))
    err=0;valid=0
    with rasterio.open(out) as ds:
        assert ds.nodata==-1 and ds.transform==tr and ds.crs.to_epsg()==32633
        assert ds.dtypes==('float32',) and ds.units==('degree',) and len(ds.files)==1
        for _,w in ds.block_windows(1):
            y,x=xy(w)
            expected=(x>0)&(x<n-1)&(y>0)&(y<n-1)&((abs(x-r)>1)|(abs(y-r)>1))
            v=ds.read(1,window=w)
            assert np.array_equal(ds.read_masks(1,window=w)>0,expected)
            assert np.all(v[~expected]==-1)
            err=max(err,float(np.max(abs(v[expected].astype(float)-target),initial=0)))
            valid+=int(expected.sum())
    assert err<=1e-5 and valid==(n-2)**2-9
    print(json.dumps(dict(size=n,sec=round(wall,3),cpu_sec=round(cpu,3),rss_KiB=rss,
        sampled_output_bytes=max(samples),output_bytes=out.stat().st_size,valid=valid,
        max_error_deg=err,source=digest(src),output=digest(out))))
```
