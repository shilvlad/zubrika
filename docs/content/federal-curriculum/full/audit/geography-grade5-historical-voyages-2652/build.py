from pathlib import Path
import math, json,subprocess
from xml.sax.saxutils import escape
D=Path(__file__).parent.resolve()
extent=(-88,-45,88,49)
w,s,e,n=extent
left,top,S=52,98,5.75
X=lambda lon:left+(lon-w)*S
Y=lambda lat:top+(n-lat)*S
out=[]
def emit(s):out.append(s)
def xy(lon,lat):return f'{X(lon):.2f} {Y(lat):.2f}'
def text(lon,lat,s,k='geo',a='middle'):
 emit(f'<text x="{X(lon):.2f}" y="{Y(lat):.2f}" text-anchor="{a}" class="{k}">{escape(s)}</text>')
def pixel(px,py,s,k='note'):
 emit(f'<text x="{px}" y="{py}" class="{k}">{escape(s)}</text>')
def circle(lon,lat,r,k):
 emit(f'<circle cx="{X(lon):.2f}" cy="{Y(lat):.2f}" r="{r}" class="{k}"/>')
def line(a,b,k):
 emit(f'<path d="M {xy(*a)} L {xy(*b)}" class="{k}"/>')
def path(segs,k):
 emit('<path class="'+k+'" d="'+' '.join(c+' '+' '.join(xy(*p) for p in points) for c,points in segs)+'"/>')
emit('''<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="847" viewBox="0 0 1120 847" role="img" aria-labelledby="title description">
<title id="title">Две экспедиции в поисках пути из Европы в Азию</title>
<desc id="description">Учебная историческая схема на современной физической основе: поход Колумба от Палоса до района Багамских островов и поход Васко да Гамы от Лиссабона в район Каликута через юг Африки.</desc>
<defs><clipPath id="frame"><rect x="52" y="98" width="1012" height="540.5"/></clipPath></defs>
<style>
text{font-family:"DejaVu Sans",Arial,sans-serif;fill:#173549}.title{font-size:29px;font-weight:bold}.sub{font-size:14px}.geo{font-size:16px;font-weight:bold;fill:#2c5361}.sea{font-size:17px;font-style:italic;fill:#426778}.place{font-size:13px;font-weight:bold;paint-order:stroke;stroke:#f9f8ef;stroke-width:3px;stroke-linejoin:round}.equator-label{font-size:12px;fill:#546975;paint-order:stroke;stroke:#ecf4f7;stroke-width:3px}.note{font-size:13px}.tiny{font-size:11.5px}
.land{fill:#ece8cf;stroke:#698287;stroke-width:.7;fill-rule:evenodd}.ocean{fill:#e9f4f7;stroke:#647e88;stroke-width:1.2}.equator{fill:none;stroke:#556e7a;stroke-width:1.2;stroke-dasharray:6 4}.border{fill:none;stroke:#647e88;stroke-width:1.2}
.col{fill:none;stroke:#a74d31;stroke-width:3.3;stroke-linecap:round;stroke-dasharray:8 6}.gam{fill:none;stroke:#27658c;stroke-width:3.3;stroke-linecap:round;stroke-dasharray:2 6}.ch{fill:#a74d31}.gh{fill:#27658c}.ch,.gh{stroke:white;stroke-width:1}.cp{fill:#a74d31;stroke:white;stroke-width:1}.gp{fill:#27658c;stroke:white;stroke-width:1}.guide{fill:none;stroke:#456370;stroke-width:1}.zone{fill:#ad5c3a;fill-opacity:.09;stroke:#a74d31;stroke-width:1.3;stroke-dasharray:4 4}.scale-note{font-size:12px;fill:#3e5863}
</style>''')
pixel(53,50,'Две экспедиции в поисках пути из Европы в Азию','title')
pixel(54,75,'Показаны только отдельные этапы первых плаваний на пути из Европы. Обратных маршрутов нет.','sub')
emit('<rect x="52" y="98" width="1012" height="540.5" class="ocean"/><g clip-path="url(#frame)">')
features=json.loads(subprocess.check_output(['ogr2ogr','-f','GeoJSON','/vsistdout/','/vsizip/'+str(D/'ne-50m-land.zip'),'-spat',*map(str,extent),'-clipsrc',*map(str,extent)]))['features']
def ringpath(q):
 # Round to 0.01 SVG units; original coast retains true geometry; use no image/external path.
 return 'M '+' L '.join(xy(*p[:2]) for p in q)+' Z'
for t in features:
 g=t['geometry']
 polys=[g['coordinates']] if g['type']=='Polygon' else g['coordinates']
 for poly in polys:
  emit('<path class="land" d="'+' '.join(ringpath(r) for r in poly)+'"/>')
line((-88,0),(88,0),'equator')
text(-76,1.35,'экватор (0°)','equator-label')
text(-15,-16,'Атлантический океан','sea')
text(60,-24,'Индийский океан','sea')
text(-70,-9,'Южная Америка')
text(-72,44,'Северная Америка')
text(22,16,'Африка')
text(20,46,'Европа')
text(76,25,'Индия')
emit(f'<ellipse cx="{X(-76):.2f}" cy="{Y(24.6):.2f}" rx="{4.4*S:.2f}" ry="{2.5*S:.2f}" class="zone"/>')
# Dashed connectors are intentionally cartographic relationships among stops, not reconstructed sea tracks.
c=[('M',[(-6.9,37.2)]),('Q',[(-12,33),(-17.2,28.2)]),('C',[(-29,27),(-53,24.3),(-71.6,24.6)])]
g=[('M',[(-9.2,38.7)]),('C',[(-22,38),(-25.5,23),(-23.6,14.9)]),('C',[(-31,5),(-34,-26),(-13,-34)]),('Q',[(7,-39),(18.5,-35.4)]),('C',[(33,-34),(43,-20),(40.1,-3.2)]),('C',[(48,1),(57,11.5),(75.6,11.2)])]
path(c,'col'); path(g,'gam')
def arrow(lon,lat,dx,dy,k):
 a=math.atan2(-dy,dx); px,py=X(lon),Y(lat)
 coords=[(px,py),(px-13*math.cos(a-.48),py-13*math.sin(a-.48)),(px-13*math.cos(a+.48),py-13*math.sin(a+.48))]
 emit('<polygon class="'+k+'" points="'+' '.join(f'{u:.2f},{v:.2f}' for u,v in coords)+'"/>')
def routearrow(seq,i,t,kind):
 start=seq[i-1][1][-1]
 p=[start,*seq[i][1]]
 deg=len(p)-1
 def coeff(n,j):return math.comb(n,j)*t**j*(1-t)**(n-j)
 coords=[sum(p[j][k]*coeff(deg,j) for j in range(deg+1)) for k in (0,1)]
 slopes=[deg*sum((p[j+1][k]-p[j][k])*coeff(deg-1,j) for j in range(deg)) for k in (0,1)]
 arrow(*coords,*slopes,kind)
routearrow(c,2,.56,'ch');routearrow(c,2,1,'ch')
for i,t in [(2,.51),(3,.54),(4,.52),(5,.5)]:routearrow(g,i,t,'gh')
for a,l in [((-6.9,37.2),(-2.2,33.25)),((-9.2,38.7),(-14.65,44.2)),((-17.2,28.2),(-21.8,30.9)),((-23.6,14.9),(-30.2,12.7)),((18.5,-34.35),(17,-27.25)),((40.1,-3.2),(34.5,-6.8)),((75.6,11.2),(74.2,7.1))]:
 line(a,l,'guide')
for a in [(-6.9,37.2),(-17.2,28.2)]:circle(*a,4.0,'cp')
for a in [(-9.2,38.7),(-23.6,14.9),(40.1,-3.2),(75.6,11.2)]:circle(*a,4.0,'gp')
# Cape is a landmark, not a stop or exact track coordinate.
emit(f'<polygon class="gp" points="{xy(18.5,-33.5)} {xy(17.6,-35.0)} {xy(19.4,-35.0)}"/>')
text(-.9,32.4,'Палос','place')
text(-17.2,43.95,'Лиссабон','place')
text(-22,31.0,'Канарские о-ва','place','end')
text(-30.4,12.15,'о-ва Зелёного Мыса','place','end')
text(-30.4,9.5,'(Кабо-Верде)','place','end')
text(16.6,-26.4,'мыс Доброй Надежды','place')
text(34,-8.55,'Малинди','place')
text(74.2,5.75,'район Каликута','place')
text(-75,19.1,'район Багамских','place')
text(-75,16.3,'островов','place')
emit('</g><rect x="52" y="98" width="1012" height="540.5" class="border"/>')
emit('<path d="M 60 671 H 119" class="col"/><path d="M 60 702 H 119" class="gam"/>')
pixel(135,676,'Христофор Колумб, 1492: от Палоса до первого подхода к островам Карибского региона.')
pixel(135,707,'Васко да Гама, 1497–1498: от Лиссабона до района Каликута (ныне Кожикоде).')
pixel(55,742,'Точки — выборочные исторические места, треугольник — мыс, овал — примерный район первого подхода Колумба.')
pixel(55,766,'Стрелки и пунктир показывают порядок и общее направление, а не точный курс, повороты или расстояния.','scale-note')
pixel(55,791,'Современные очертания суши: Natural Earth 1:50 млн. Источники маршрутов: Библиотека Конгресса США,','tiny')
pixel(55,809,'Museo Galileo, Музей природы Флориды, журнал первого плавания Васко да Гамы, музей Mariners’ Museum.','tiny')
emit('</svg>')
(D/'columbus-gama-first-voyages.svg').write_text('\n'.join(out)+'\n')
# Check source-defined endpoint regions, not the geometry of uncertain sea courses.
assert all(p[1]>0 for _,p0 in c for p in p0)
assert g[0][1][0][1]>0 and g[3][1][-1][1]<0 and g[-1][1][-1][1]>0
