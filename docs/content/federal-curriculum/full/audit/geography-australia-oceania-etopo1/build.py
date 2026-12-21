from pathlib import Path
import math,subprocess,json
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap,BoundaryNorm
from matplotlib.patches import Patch
from matplotlib import patheffects as pe
D=Path(__file__).parent.resolve()
coast=D/'ne-50m-coastline.zip'
places=D/'ne-50m-populated-places.zip'
def ogr(path,*args):
 return json.loads(subprocess.check_output(['ogr2ogr','-f','GeoJSON','/vsistdout/','/vsizip/'+str(path),*args]))['features']
def lines(bounds):
 for f in ogr(coast,'-spat',*[str(x) for x in bounds]):
  g=f['geometry']
  for c in ([g['coordinates']] if g['type']=='LineString' else g['coordinates']):
   p=np.array(c);yield p[:,0],p[:,1]
def outline(ax,bounds):
 # Explicit source split only at source longitude convention, not a drawn boundary.
 w,s,e,n=bounds
 for x,y in lines((w,s,min(180,e),n)): ax.plot(x,y,c='#344a5b',lw=.8,zorder=3)
 if e>180:
  for x,y in lines((-180,s,e-360,n)): ax.plot(x+360,y,c='#344a5b',lw=.8,zorder=3)
p=np.loadtxt(D/'etopo1-australasia.csv',skiprows=2,delimiter=',')
y=np.unique(p[:,0]); x=np.unique(p[:,1]); z=p[:,2].reshape(y.size,x.size)
assert [len(y),len(x)]==[169,293] and (p[::293,0]==y).all()
# Negative inland surfaces use the lowest land shade, not a marine depth shade.
from matplotlib.path import Path as VectorPath
flat=np.column_stack([np.tile(x,len(y)),np.repeat(y,len(x))])
scar=(z.ravel()<0)
is_land=np.zeros(len(flat),bool)
for bnd,sh in [((110,-48,180,-6),0),((-180,-48,-177,-6),360)]:
 for ftr in ogr(D/'ne-50m-land.zip','-spat',*map(str,bnd)):
  geom=ftr['geometry']
  for poly in ([geom['coordinates']] if geom['type']=='Polygon' else geom['coordinates']):
   vv=np.array(poly[0]);vv[:,0]+=sh
   mask=scar & (flat[:,0]>=vv[:,0].min()) & (flat[:,0]<=vv[:,0].max()) & (flat[:,1]>=vv[:,1].min()) & (flat[:,1]<=vv[:,1].max())
   if np.any(mask): is_land[mask] |= VectorPath(vv).contains_points(flat[mask])
plotz=z.copy();plotz.ravel()[scar & is_land]=0
assert np.any(scar & is_land)

f=plt.figure(figsize=(12,13),dpi=165,facecolor='white')
ax=f.add_axes([.09,.523,.865,.395])
colors=['#9dc9dd','#cee7f0','#c3dca1','#e0dc9f','#e5be8e','#ac815c']
ax.pcolormesh(x,y,plotz,cmap=ListedColormap(colors),norm=BoundaryNorm([-12000,-1000,0,200,500,1000,9000],len(colors)),shading='nearest',zorder=1,rasterized=True)
outline(ax,(110,-48,183,-6))
ax.set(xlim=(110,183),ylim=(-48,-6))
xt=range(110,181,10); yt=range(-45,-9,5)
ax.set_xticks(list(xt),[f'{n}° в. д.' if n<180 else '180°' for n in xt])
ax.set_yticks(list(yt),[f'{-n}° ю. ш.' for n in yt]);ax.tick_params(labelsize=9.4)
ax.grid(c='#31556b',ls='--',alpha=.5,lw=.58,zorder=2)
def note(ax,x,y,t,n=10):
 return ax.text(x,y,t,color='#243a52',fontsize=n,ha='center',va='center',zorder=8,path_effects=[pe.withStroke(linewidth=2.7,foreground='#f8fcfc')])
note(ax,132,-26,'Австралия',14)
note(ax,175,-46,'Новая Зеландия',11)
note(ax,174,-20,'Тихий океан',13)
note(ax,119,-42,'Индийский океан',11)
note(ax,154,-17,'Коралловое море',10)
note(ax,143,-8.7,'Новая Гвинея',10)
note(ax,168.8,-39,'Тасманово море',11)
ax.scatter([162.5],[-37.5],s=45,c='#193c5e',edgecolors='white',linewidths=1.1,zorder=9)
note(ax,161.9,-39.4,'Т',12)
f.text(.09,.932,'А.  Юго-запад Тихого океана и соседняя суша',fontsize=15,weight='bold',color='#17364f')
leg=[Patch(fc=c,ec='#476170',lw=.4) for c in colors]
f.legend(leg,['глубже 1 000 м','до 1 000 м глубины','суша ниже 200 м','200–499 м','500–999 м','от 1 000 м'],loc='lower center',bbox_to_anchor=(.52,.46),ncol=6,frameon=False,fontsize=9.9)
f.text(.51,.452,'Синие классы: глубина; зелёные, жёлтые и коричневые: высота. Т — ориентир в море, не его граница.',ha='center',fontsize=9.5,color='#294e62')
f.text(.045,.964,'Австралия и соседние острова',fontsize=23,weight='bold',color='#17364f')
# Inset B: spherical azimuthal equidistant centered on Alice Springs.
ps=ogr(places,'-where',"NAME IN ('Alice Springs','Sydney') AND ADM0NAME = 'Australia'")
xy={q['properties']['NAME']:q['geometry']['coordinates'][:2] for q in ps}
assert len(xy)==2
origin=xy['Alice Springs']
R=6371.0088
def project(x,y):
 lon0,lat0=np.deg2rad(origin); xx,yy=np.deg2rad(x)-lon0,np.deg2rad(y)
 dot=np.sin(lat0)*np.sin(yy)+np.cos(lat0)*np.cos(yy)*np.cos(xx)
 c=np.arccos(np.clip(dot,-1,1))
 k=np.divide(c,np.sin(c),out=np.ones_like(c),where=np.abs(c)>1e-10)
 return R*k*np.cos(yy)*np.sin(xx),R*k*(np.cos(lat0)*np.sin(yy)-np.sin(lat0)*np.cos(yy)*np.cos(xx))
b=f.add_axes([.058,.152,.425,.246],facecolor='#e9f4f9')
for xx,yy in lines((110,-46,155,-9)):
 X,Y=project(xx,yy); b.plot(X,Y,c='#5b737b',lw=.9,zorder=2)
b.set(xlim=(-2850,2550),ylim=(-2450,1750),aspect='equal'); b.set_xticks([]);b.set_yticks([])
sx,sy=project(*xy['Sydney']); dist=math.hypot(sx,sy)
assert 2000<dist<2050,dist
b.plot([0,sx],[0,sy],c='#174f78',lw=1.6,zorder=5)
b.scatter([0,sx],[0,sy],s=35,c='#174f78',edgecolors='white',lw=.8,zorder=6)
note(b,-10,240,'Алис-Спрингс',11);note(b,sx-30,sy-245,'Сидней',11)
for n in range(3): b.add_patch(plt.Rectangle((-2600+n*500,-1950),500,70,fc='#27384b' if n%2==0 else 'white',ec='#27384b',lw=.7,zorder=12))
for n in range(4): note(b,-2600+n*500,-2150,str(n*500),9)
note(b,-715,-2150,'км',9)
f.text(.062,.416,'Б.  Карта для измерения расстояния',fontsize=13.7,weight='bold',color='#17364f')
f.text(.066,.124,'Линейный масштаб в километрах. На этой врезке',fontsize=9.2,color='#294e62')
f.text(.066,.106,'измеряй расстояния по прямой от Алис-Спрингса.',fontsize=9.2,color='#294e62')
# Inset C: blank Australian outline and graticule for tracing, no elevation or answer label.
cax=f.add_axes([.547,.152,.408,.246],facecolor='white')
outline(cax,(111,-45,155,-9))
cax.set(xlim=(111,155),ylim=(-45,-9))
cax.set_xticks([115,125,135,145,155],['115° в.д.','125°','135°','145°','155°'])
cax.set_yticks([-40,-30,-20,-10],['40° ю.ш.','30°','20°','10°'])
cax.tick_params(labelsize=9.1);cax.grid(alpha=.42,lw=.65,ls='--')
f.text(.547,.416,'В.  Контурная карта Австралии',fontsize=13.7,weight='bold',color='#17364f')
f.text(.55,.124,'Рамка для подписей и отметок по условию.',fontsize=9.2,color='#294e62')
f.text(.55,.106,'Карты А и В нельзя использовать как линейки.',fontsize=9.2,color='#294e62')
f.text(.50,.065,'Рельеф и глубины: NOAA ETOPO1 (2009), выборка 0,25°. Берег: Natural Earth 1:50 млн; города: Natural Earth.',ha='center',fontsize=9,color='#294e62')
f.text(.50,.046,'Сетка на обзоре А: 5° × 10°. Б — равноудалённая проекция от Алис-Спрингса. Государственные границы не показаны.',ha='center',fontsize=9,color='#294e62')
f.savefig(D/'australia-oceania-physical-worksheet.jpg',format='jpg',pil_kwargs={'quality':94,'subsampling':0})
print('nodes',len(p),'places',xy,'radial_km',dist)
