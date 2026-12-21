// Keep these local, exact filenames in sync with the packaged backend allowlist.
const ROOT="/api/v1/catalog/open-practice/assets/";
const files=[
  ["worksheet-1914-1923.pdf","g10-history-practice-post-imperial-continental-map","Скачать ученический лист 1914/1923 (PDF)"],
  ["africa-m49-scaffold.svg","g11-geography-practice-africa-un-statistical-subregions","Скачать карту субрегионов Африки (SVG)"],
  ["scaled-paper-spots.svg","g7-physics-advanced-practice-content-pixel-grain-repeats","Скачать масштабную схему пятен (SVG)"],
  ["physics-grade8-iv-curves.svg","g8-physics-practice-two-elements-iv-curves","Скачать график силы тока и напряжения (SVG)"],
  ["europe-cities-ne.geojson","g10-geography-advanced-practice-overlay-area-and-category","Скачать данные городов для ГИС (GeoJSON)"],
  ["ethnicity-contours.svg","g8-geography-practice-titular-ethnos-classed-grid","Скачать контурную карту (SVG)"],
] as const;

export const worksheetAttribution=ROOT+"worksheet-1914-1923-attribution.txt";

export function practiceAttachments(taskId:string,value:unknown){
  if(!Array.isArray(value))return [];
  return files.flatMap(([filename,id,label])=>{
    const href=ROOT+filename;
    return id===taskId&&value.includes(href)?[{href,filename,label,hasAttribution:filename==="worksheet-1914-1923.pdf"}]:[];
  });
}
