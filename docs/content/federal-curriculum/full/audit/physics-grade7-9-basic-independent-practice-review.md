# Independent audit — basic physics practice, grades 7–9
Inputs: базовый пакет задач по физике 7–9 and b9d836457d729095f5bf51315c68e51a427c680f, official numbered scope https://fgosreestr.edsoo.ru/api/files/foop/33 . Exact validate_practice accepted 12/12, each candidate resolves at the stated section, grade, level and kind. Numerical keys independently reproduced using exact rational arithmetic; no errors found. PASS here means whole candidate demonstrated to an editor, not recorded reviewed evidence. Do not copy this audit to the ledger for unchanged REVISE rows.

## PASS (5)
- g7-physics-practice-same-shelf-work-two-speeds — equal 14.4 J and 4.8 vs 2.4 W; follow-up 21.6 J and 3.6 W; the contrast directly demonstrates the atom.
- g7-physics-practice-group-measure-squared-notes — two independent alignments, a direct comparison, correct division and limitation. Suggested nonblocking emphasis: use identical pre-cut paper pieces with straight edges; no stacking and no cutting required.
- g8-physics-practice-model-belt-temperature-plateau — 2–6 min and +3 °C/min on both adjacent portions; latent heat explanation covers the candidate.
- g8-physics-practice-room-water-mix-data — 25 °C model, −0.5 °C observed offset and uncertainty in causal inference. A fully digital, ordinary classroom data task; no need to have students reproduce it.
- g9-physics-practice-cart-collision-signed-pair — +0.12 − 0.06 = +0.06 kg·m/s, +0.10 m/s; reasoning about the system boundary covers the atom.

## REVISE (7) — paste-ready amendments
### g7-physics-practice-library-trolley-distance-graph
Add to prompt: «Укажи, на каких участках движение равномерное и можно ли считать его равномерным на всём интервале». Add rubric: «Движение равномерно отдельно на 0–4 и 4–10 с; на всём интервале неравномерно, поскольку наклоны участков и скорости различны». The source asks distinguish the regimes, not just calculate slopes.

### g7-physics-practice-foam-block-two-faces
Replace the last sentence of the prompt: «Теперь брусок стоит меньшей гранью на мягком коврике. Считай, что из-за неплотного прилегания фактическая площадь контакта действительно меньше 20 см², другие грани не касаются коврика, а сила давления осталась прежней. Как теперь изменилось среднее давление относительно расчёта для всей меньшей грани? Назови отдельно, что произошло с силой». Rubric 1 should say «при переходе с большей грани на меньшую давление увеличилось в 4 раза», not just that it changed. Add «Сила осталась 2,4 Н; фраза “давление выросло” не означает роста силы». A lifted corner alone on a soft support does not determine the complete real contact area.

### g8-physics-practice-two-elements-iv-curves
Candidate explicitly includes reading a circuit and using a provided graph. Add a self-contained fixed-width diagram to prompt and present table as already-measured coordinates that can be plotted (do not represent an unrendered graph as provided):
«На учебной схеме условный элемент X включён так:
```
+ источника ──(A)──●──[X]──●── − источника
                  └──(V)──┘
```
Назови приборы A и V, объясни, какой включён последовательно с X, какой параллельно X, и какой столбец их показаний означает U, какой I.» Add rubric «A — амперметр, включён последовательно с X и показывает I; V — вольтметр, включён параллельно X и показывает U». Also attach a ready-made I(U) chart based on the givens or use a text grid plotted at 0.01 A increments with exact point labels and axis units; then ask to read I at U=1,3,4 from chart, not only build it. Specify that U/I is undefined at (0,0). If another written atom covers chart-only, it is preferable to relink rather than add the diagram and extra artifact; do not retain the present broad candidate without both checks.

### g8-physics-practice-room-evaporation-area-pair
Add quantitative controls to prompt: «Измерь/оцени открытую площадь каждой поверхности, используй одинаковые по материалу открытые ёмкости существенно разной ширины; запиши условия и длительность. Учитель заранее подбирает разрешение весов и интервал (например, взвешивания в начале и конце учебного дня на устойчивом подносе), дублирует каждый отсчёт, сушит внешнюю поверхность до исходного взвешивания и исключает долив/пролив. Если саму убыль не видно на фоне погрешности, сохрани численные записи и явно укажи “испарение этой установкой не зарегистрировано”». Rubric: «Записаны открытые площади или размеры, подтверждающие разницу, и обе разности масс; различимость сравнивается не с одним делением, а с погрешностью разности двух потерь: для каждого отсчёта неопределённость учитывается, а при идеальном округлении с шагом d консервативная граница — 2d для сравнения двух потерь (четыре отсчёта по d/2)». Candidate link only when actual loss is distinguishable in at least one vessel; comparing the effect of area can stay inconclusive.

### g9-physics-practice-trolley-acceleration-piecewise
Add «Назови тип движения на каждом участке. Что в школьной модели называют свободным падением, куда направлено его ускорение у поверхности Земли и чем пренебрегают?» Rubric: «Первый участок — равноускоренное движение, второй — равномерное; при свободном падении в модели действует только тяжесть (сопротивлением воздуха пренебрегают), ускорение направлено вертикально вниз, у поверхности Земли примерно постоянно. Одной формы v(t) недостаточно для установления причины». Avoid claiming that only vertical trajectories can be free fall. Include correct axes and plotted points in one criterion.

### g9-physics-practice-pendulum-sampled-peaks
Add «Опиши, где у нитеобразного маятника потенциальная энергия больше и где больше кинетическая. Сравни его с грузом, колеблющимся на горизонтальной пружине по гладкой направляющей: какая потенциальная энергия меняется у каждого и где её максимум относительно равновесия?» Rubric: «Для нитеобразного маятника меняется гравитационная энергия (выше в крайних положениях); у пружинного горизонтального — упругая (больше при наибольшем по модулю отклонении от равновесия). В идеализированных моделях у равновесия скорость и кинетическая энергия максимальны, у крайнего положения — скорость нулевая». Include correct graph axes, marks and periodic shape; sampled points alone do not mandate a unique smooth curve between samples.

### g9-physics-practice-mirror-grid-image-distance
Replace «приложи к линиям наблюдения линейку» by a reproducible sighting: «Для каждой линии наблюдения выбери взгляд сбоку; не двигая голову, попроси одноклассника поставить два лёгких бумажных указателя на листе со стороны предмета так, чтобы их верхние метки и видимое отражение метки проецировались в одно горизонтальное направление. Отметьте основания указателей, проведите по ним прямую линейкой и продолжите пунктиром за зеркало. Для второй линии сместитесь в сторону, чтобы прямые пересеклись под заметным углом. Положение отражающей плоскости отметьте на листе заранее; выберите расстояния, например 3 и 5 клеток, и запишите измеренное расстояние до каждого пересечения». Teacher criterion: two marked points per line, paper-only materials, no sharp pins or directed light, and actual quantitative comparison; failure to obtain equality within realistic accuracy merits troubleshooting, not invented data. Accept equivalent teacher-demonstrated sighting using safely mounted vertical paper pointers and same-height tips.


## Интеграция

Пять неизменённых задач связаны с проверенными требованиями. Семь задач уточнены; их изменённые версии ждут повторной проверки.
