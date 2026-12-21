from pathlib import Path
import subprocess,json
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap, BoundaryNorm
from matplotlib.patches import Patch
from matplotlib.lines import Line2D
from matplotlib import patheffects as pe
d=Path(__file__).resolve().parent
extent=(60,47,143,81)
def features(n):
    v='/vsizip/'+str(d/n)
    return json.loads(subprocess.check_output(['ogr2ogr','-f','GeoJSON','/vsistdout/',v,'-spat',*map(str,extent)]))['features']
def pts(g):
    if g['type']=='LineString': yield np.array(g['coordinates'])
    elif g['type'] in ('MultiLineString','Polygon'):
        for x in g['coordinates']: yield np.array(x)
    elif g['type']=='MultiPolygon':
        for poly in g['coordinates']:
            for x in poly: yield np.array(x)
    else: raise ValueError(g['type'])
rows=np.loadtxt(d/'etopo1-siberia.csv',skiprows=2,delimiter=',')
y=np.unique(rows[:,0]); x=np.unique(rows[:,1]); z=rows[:,2].reshape(y.size,x.size)
assert [len(y),len(x)]==[137,333] and (rows[::333,0]==y).all()
fig,ax=plt.subplots(figsize=(11.1,10.1),dpi=160)
fig.subplots_adjust(left=.101,right=.965,top=.9,bottom=.18)
c=['#e6f4f8','#c5dcac','#e2ddb1','#ecd1a3','#cfab85','#b98d77']
ax.pcolormesh(x,y,z,cmap=ListedColormap(c),norm=BoundaryNorm([-12000,0,200,500,1000,2000,9000],len(c)),shading='nearest',zorder=0)
ax.set(xlim=(60,143),ylim=(47,81),aspect=2.15)
ax.set_xticks(np.arange(60,141,10),[f'{g}° в. д.' for g in np.arange(60,141,10)])
ax.set_yticks(np.arange(50,81,5),[f'{g}° с. ш.' for g in np.arange(50,81,5)])
ax.grid(color='#53646f',ls='--',lw=.48,alpha=.43,zorder=1)
ax.tick_params(labelsize=9)
for f in features('ne-50m-coastline.zip'):
    for p in pts(f['geometry']): ax.plot(*p.T[:2],lw=.63,c='#566571',zorder=3)
rv=features('ne-50m-rivers.zip')
main={'Ob','Yenisey','Lena'}
rpoints={x:[] for x in main}
for f in rv:
    label=f['properties'].get('name_en')
    if f['properties'].get('featurecla','').lower()=='lake centerline': continue
    for p in pts(f['geometry']):
        major=label in main
        ax.plot(*p.T[:2],lw=1.7 if major else .4,c='#174b79' if major else '#608a9d',alpha=1 if major else .62,zorder=4 if major else 2)
        if major: rpoints[label].append(p[:,:2])
lakes={}
for f in features('ne-50m-lakes.zip'):
    name=f['properties'].get('name_en')
    for p in pts(f['geometry']):
        ax.fill(*p.T[:2],facecolor='#4f87a8',edgecolor='#2a5b74',linewidth=.28,zorder=5)
        if name in ('Baikal','Taymyr'): lakes.setdefault(name,[]).append(p[:,:2])
assert len(lakes)==2
def ring(label,xy,at):
    ax.annotate(label,xy,xytext=at,color='#17364f',weight='bold',fontsize=12,ha='center',va='center',zorder=12,
     bbox=dict(boxstyle='circle,pad=.22',fc='white',ec='#17364f',lw=1.0),arrowprops=dict(arrowstyle='->',color='#17364f',lw=1.05))
def anchor(label,exact_id,hint,where,src):
    p=np.concatenate(src[exact_id]); t=p[np.argmin(np.sum((p-np.array(hint))**2,axis=1))]
    print(label,exact_id,*t)
    ring(label,t,where)
anchor('2','Ob',(69,61.3),(62.3,61.7),rpoints)
anchor('3','Yenisey',(90,60.9),(97,58.4),rpoints)
anchor('1','Lena',(126,63.4),(133,64.7),rpoints)
anchor('А','Taymyr',(102,74.55),(109,72.7),lakes)
anchor('Б','Baikal',(107,53.35),(114,52.4),lakes)
def text(x,y,s,size=10):
    ax.text(x,y,s,ha='center',va='center',color='#25475d',fontsize=size,
            path_effects=[pe.withStroke(linewidth=2.9,foreground='#f6fbfb')],zorder=9)
text(77,76,'Карское\nморе'); text(123,77,'море Лаптевых'); ax.annotate('Ленская\nдельта',xy=(128.35,72.7),xytext=(136,74.55),fontsize=9.5,ha='center',va='center',color='#25475d',zorder=11,path_effects=[pe.withStroke(linewidth=2.7,foreground='#f6fbfb')],arrowprops=dict(arrowstyle='->',color='#25475d',lw=1))
fig.text(.53,.955,'Реки, озёра и рельеф Сибири',ha='center',color='#17364f',fontsize=20,weight='bold')
cls=['ниже 200','200–499','500–999','1 000–1 999','от 2 000']
fig.legend([Patch(fc=i,ec='#53646f',lw=.4) for i in c[1:]],cls,loc='lower center',bbox_to_anchor=(.54,.103),ncol=5,frameon=False,title='Высота поверхности над уровнем моря, м',fontsize=10,title_fontsize=10)
fig.legend([Line2D([0],[0],color='#174b79',lw=1.7),Line2D([0],[0],color='#608a9d',lw=.8),Patch(fc='#4f87a8',ec='#2a5b74',lw=.4)],
 ['три выделенные реки','другие реки','озёра и водохранилища'],loc='lower center',bbox_to_anchor=(.54,.076),ncol=3,frameon=False,fontsize=9.7)
fig.text(.54,.054,'Бледно-голубой фон: моря. Сетка 5° × 10°; измерять расстояния линейкой по этому листу нельзя.',ha='center',color='#324c61',fontsize=9)
fig.text(.54,.033,'Рельеф: NOAA ETOPO1 (2009), выборка 0,25°. Воды и берег: Natural Earth 1:50 млн. Политических границ нет.',ha='center',color='#324c61',fontsize=9)
fig.savefig(d/'siberia-rivers-lakes-relief.jpg',format='jpg',pil_kwargs={'quality':94,'subsampling':0})
