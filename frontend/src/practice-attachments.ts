// Keep these local, exact filenames in sync with the packaged backend allowlist.
const ROOT="/api/v1/catalog/open-practice/assets/";
const files=[
  ["worksheet-1914-1923.pdf","g10-history-practice-post-imperial-continental-map","Скачать ученический лист 1914/1923 (PDF)"],
  ["africa-m49-scaffold.svg","g11-geography-practice-africa-un-statistical-subregions","Скачать карту субрегионов Африки (SVG)"],
  ["scaled-paper-spots.svg","g7-physics-advanced-practice-content-pixel-grain-repeats","Скачать масштабную схему пятен (SVG)"],
  ["physics-grade8-iv-curves.svg","g8-physics-practice-two-elements-iv-curves","Скачать график силы тока и напряжения (SVG)"],
  ["europe-cities-ne.geojson","g10-geography-advanced-practice-overlay-area-and-category","Скачать данные городов для ГИС (GeoJSON)"],
  ["ethnicity-contours.svg","g8-geography-practice-titular-ethnos-classed-grid","Скачать контурную карту (SVG)"],
  ["world-map-worksheet.svg", "g5-geography-practice-next-source-map-directions", "Скачать контурную карту мира (SVG)"],
  ["world-map-worksheet.svg", "g5-geography-practice-next-source-map-symbols", "Скачать контурную карту мира (SVG)"],
  ["world-map-worksheet.svg", "g5-geography-practice-next-source-locate-continents", "Скачать контурную карту мира (SVG)"],
  ["world-map-worksheet.svg", "g5-geography-practice-next-source-locate-oceans", "Скачать контурную карту мира (SVG)"],
  ["senior-physics-acoustics-graphs.svg", "g11-physics-advanced-practice-next-senior-sound-record-spectrum-room", "Скачать графики акустических сигналов (SVG)"],
  ["senior-physics-equilibrium-support.svg", "g10-physics-advanced-practice-next-senior-shelf-threshold-centre-gravity", "Скачать схему опор и равновесия (SVG)"],
  ["senior-physics-grating-readout.svg", "g11-physics-advanced-practice-next-senior-grating-photo-measurement", "Скачать шкалу дифракционных углов (SVG)"],
  ["senior-physics-polarisation-readings.svg", "g11-physics-advanced-practice-next-senior-polaroid-two-rotations", "Скачать сравнительную схему поляризации (SVG)"],
  ["senior-physics-thin-film-paths.svg", "g11-physics-advanced-practice-next-senior-coating-phase-bookkeeping", "Скачать схему оптических путей (SVG)"],
  ["senior-physics-wien-normalised.svg", "g11-physics-advanced-practice-next-senior-wien-peaks-two-curves", "Скачать графики теплового излучения (SVG)"],
  ["math-grade6-reading-line-chart.svg", "g6-mathematics-practice-mixed-next-reading-slope-chart-grid", "Скачать линейную диаграмму (SVG)"],
  ["grade9-broken-line-domain-range.svg", "g9-mathematics-advanced-practice-algebra-probability-broken-line-domain-range", "Скачать график ломаной (SVG)"],
  ["amur-cluster-grade9.svg", "g9-geography-practice-far-east-cluster-railway-ports", "Скачать схему Амурского кластера (SVG)"],
  ["physical-hemispheres.png", "g6-geography-practice-next-source-hemisphere-location", "Скачать физическую карту полушарий (PNG)"],
  ["south-america-srtm-nasa-pia03388.jpg", "g7-geography-practice-next-source-spatial-relief-patterns", "Скачать карту рельефа Южной Америки (JPEG)"],
  ["grade8-minitest-score-scatter.svg", "g8-mathematics-advanced-practice-1129-reading-score-scatter", "Скачать диаграмму рассеивания (SVG)"],
  ["vermeer-milkmaid-sk-a-2344.jpg", "g7-history-practice-written1542-vermeer-search-pouring", "Скачать репродукцию «Молочница» (Rijksmuseum, JPEG)"],
  ["chelsa-russia-climate-five-panels.jpg", "g8-geography-practice-russia-five-climate-layers", "Скачать пять климатических карт России (CHELSA, JPEG)"],
  ["south-america-relief.jpg", "g5-geography-practice-next-map-andes-elevation-bands", "Скачать карту рельефа Южной Америки (NOAA ETOPO1, JPEG)"],
  ["south-america-relief.jpg", "g5-geography-practice-next-map-point-to-large-relief-areas", "Скачать карту рельефа Южной Америки (NOAA ETOPO1, JPEG)"],
  ["south-america-relief.jpg", "g7-geography-practice-next-map-place-lake-titicaca-on-continent", "Скачать карту рельефа Южной Америки (NOAA ETOPO1, JPEG)"],
  ["south-atlantic-10s-profile.jpg", "g5-geography-practice-next-map-read-south-atlantic-seafloor-profile", "Скачать профиль дна Южной Атлантики (NOAA ETOPO1, JPEG)"],
  ["siberia-rivers-lakes-relief.jpg", "g6-geography-practice-next-map-locate-lena-delta-physical", "Скачать физическую карту рек и озёр Сибири (JPEG)"],
  ["siberia-rivers-lakes-relief.jpg", "g7-geography-practice-next-map-compare-siberian-river-courses", "Скачать физическую карту рек и озёр Сибири (JPEG)"],
  ["siberia-rivers-lakes-relief.jpg", "g8-geography-practice-next-map-point-to-ob-and-yenisey", "Скачать физическую карту рек и озёр Сибири (JPEG)"],
  ["siberia-rivers-lakes-relief.jpg", "g8-geography-practice-next-map-point-to-baikal-and-taymyr", "Скачать физическую карту рек и озёр Сибири (JPEG)"],
  ["australia-oceania-physical-worksheet.jpg", "g5-geography-practice-next-map-measure-alice-sydney", "Скачать физическую карту Австралии и Океании (JPEG)"],
  ["australia-oceania-physical-worksheet.jpg", "g5-geography-practice-next-map-draw-two-australian-relief-regions", "Скачать физическую карту Австралии и Океании (JPEG)"],
  ["australia-oceania-physical-worksheet.jpg", "g6-geography-practice-next-map-locate-tasman-sea-chart", "Скачать физическую карту Австралии и Океании (JPEG)"],
  ["australia-oceania-physical-worksheet.jpg", "g7-geography-practice-next-map-mainland-versus-oceania", "Скачать физическую карту Австралии и Океании (JPEG)"],
  ["kneeling-donor-met.jpg", "g6-history-practice-written2550-donor-kneeling-image", "Скачать изображение из коллекции Метрополитен-музея (JPEG)"],
  ["abbot-seal-met.jpg", "g6-history-practice-written2550-abbey-seal-circle-meaning", "Скачать изображение из коллекции Метрополитен-музея (JPEG)"],
  ["dedication-leaf-met.jpg", "g6-history-practice-written2550-dedication-leaf-visual-position", "Скачать изображение из коллекции Метрополитен-музея (JPEG)"],
  ["math2550-cumulative-books.svg", "g7-mathematics-practice-2550-cup-deliveries-plateau-text-plot", "Скачать график накопленного числа книг (SVG)"],
  ["egypt-scarab-met.jpg", "g5-history-practice-written2550-scarab-protection-symbol", "Скачать изображение из коллекции Метрополитен-музея (JPEG)"],
  ["chicago-basin-smithsonian-401356.jpg", "g9-history-practice-written2550-chicago-illustrated-account", "Скачать изображение из коллекции Смитсоновского института (JPEG)"],
  ["physics2599-orbit.svg", "g9-physics-practice-2599-cloth-and-orbit", "Скачать схему орбиты (SVG)"],
  ["physics2599-oscillograms.svg", "g9-physics-practice-2599-three-oscillation-records", "Скачать три осциллограммы (SVG)"],
  ["lugh-school-locality-plan.svg", "g5-geography-practice-next-plan-three-leg-route-instructions", "Скачать учебный план местности (SVG)"],
  ["lugh-school-locality-plan.svg", "g5-geography-practice-next-plan-use-cardinal-directions-from-park-gate", "Скачать учебный план местности (SVG)"],
  ["lugh-school-locality-plan.svg", "g5-geography-practice-next-plan-determine-clockwise-azimuth-to-k", "Скачать учебный план местности (SVG)"],
  ["lugh-school-locality-plan.svg", "g5-geography-practice-next-plan-follow-elevation-up-the-hill", "Скачать учебный план местности (SVG)"],
  ["lugh-school-locality-plan.svg", "g5-geography-practice-next-plan-read-three-plan-symbols", "Скачать учебный план местности (SVG)"],
  ["columbus-gama-first-voyages.svg", "g5-geography-practice-next-map-compare-first-columbus-gama-voyages", "Скачать карту первых путешествий Колумба и Васко да Гамы (SVG)"],
  ["history-g8-hogarth-looms-met.jpg", "g8-history-practice-visual3047-hogarth-workshop", "Скачать: Гравюра Уильяма Хогарта, лист 1 серии о двух учениках, 1747. (The Met, JPEG)"],
  ["history-g8-rowlandson-tea-met.jpg", "g8-history-practice-visual3047-three-tea-source-types", "Скачать: А. Офорт Томаса Роулендсона по Сэмюэлу Коллингсу, 1786. (The Met, JPEG)"],
  ["history-g8-export-teacup-met.jpg", "g8-history-practice-visual3047-three-tea-source-types", "Скачать: Б. Музейная фотография фарфоровой чашки, 1785–1800. (The Met, JPEG)"],
  ["g7-canada-climate-worksheet.jpg", "g7-geography-practice-map3047-compare-january-july-canadian-transect", "Скачать карту и климатический профиль юга Канады (JPEG)"],
  ["g7-canada-climate-worksheet.jpg", "g7-geography-practice-map3047-climate-map-climatogram-two-canadian-airports", "Скачать карту и климатический профиль юга Канады (JPEG)"],
  ["g7-pacific-seismic-volcano-worksheet.jpg", "g7-geography-practice-map3047-read-cascadia-and-japan-seismic-pairs", "Скачать карты сейсмичности и вулканов Каскадии и Японии (JPEG)"],
  ["history-g8-erie-canal-williams-1826-loc.jpg", "g8-history-practice-map3337-erie-transport-change", "Скачать карту канала Эри 1826 года (Библиотека Конгресса, JPEG)"],
  ["g6-north-atlantic-water-maps.jpg", "g6-geography-practice-map3445-north-atlantic-three-water-layers", "Скачать карты вод Северной Атлантики (NOAA, JPEG)"],
  ["g8-river-drainage-maps.jpg", "g8-geography-practice-map3505-five-rivers-drainage", "Скачать карту бассейнов рек (Natural Earth, JPEG)"],
  ["math-g5-stacked-cube-model.svg", "g5-mathematics-practice-3508-dimensions-of-a-stacked-cube-model", "Скачать схему блока из кубиков (SVG)"],
] as const;

export const worksheetAttribution=ROOT+"worksheet-1914-1923-attribution.txt";

export function practiceAttachments(taskId:string,value:unknown){
  if(!Array.isArray(value))return [];
  return files.flatMap(([filename,id,label])=>{
    const href=ROOT+filename;
    return id===taskId&&value.includes(href)?[{href,filename,label,hasAttribution:filename==="worksheet-1914-1923.pdf"}]:[];
  });
}
