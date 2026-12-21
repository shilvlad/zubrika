from pathlib import Path
import struct, zipfile, shutil
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap, BoundaryNorm
from matplotlib.patches import Patch
from matplotlib import patheffects as pe

here=Path(__file__).resolve().parent
def read(n):
    return np.loadtxt(here/n,delimiter=',',skiprows=2)
def shape(n,bbox):
    with zipfile.ZipFile(here/n) as z:
        a=z.read(next(x for x in z.namelist() if x.endswith('.shp')))
    k=100
    while k<len(a):
        l=2*struct.unpack_from('>2i',a,k)[1]; b=a[k+8:k+8+l]; k+=8+l
        if not b or struct.unpack_from('<i',b)[0] not in (3,5): continue
        x0,y0,x1,y1,np_,nv=struct.unpack_from('<4d2i',b,4)
        w,s,e,n_=bbox
        if x1<w or x0>e or y1<s or y0>n_: continue
        ix=list(struct.unpack_from(f'<{np_}i',b,44))+[nv]
        coords=np.frombuffer(b,dtype='<f8',offset=44+4*np_,count=2*nv).reshape((-1,2))
        for i,j in zip(ix,ix[1:]): yield coords[i:j]

a=read('etopo1-samerica.csv')
lat=np.unique(a[:,0]); lon=np.unique(a[:,1]); alt=a[:,2].reshape(len(lat),len(lon))
assert len(lat)==361 and len(lon)==276 and (a[::len(lon),0]==lat).all()
fig,ax=plt.subplots(figsize=(8,10),dpi=185)
fig.subplots_adjust(left=.10,right=.965,top=.90,bottom=.17)
colors=['#e9f4fa','#78aa64','#b6c982','#eed58e','#c28b56','#814632']
bounds=[-11000,0,200,500,1500,3000,9000]
ax.pcolormesh(lon,lat,alt,cmap=ListedColormap(colors),norm=BoundaryNorm(bounds,len(colors)),shading='nearest',rasterized=True)
coast='#315866'
for c in shape('ne-50m-coastline.zip',(-85,-58,-30,14)): ax.plot(*c.T,c=coast,lw=.60,zorder=3)
for c in shape('ne-50m-lakes.zip',(-71,-18,-67,-14)):
    if c[:,0].min()>-71 and c[:,0].max()<-67 and c[:,1].min()>-18 and c[:,1].max()<-14:
        ax.fill(*c.T,facecolor='#246f9c',edgecolor='#134867',lw=.45,zorder=5)
ax.set(xlim=(-85,-30),ylim=(-58,14),aspect='equal')
ax.set_xticks(np.arange(-80,-29,10),[f'{abs(x)}° з. д.' for x in np.arange(-80,-29,10)])
ys=np.arange(-50,11,10)
ax.set_yticks(ys,[f'{abs(y)}° '+('ю. ш.' if y<0 else 'с. ш.') if y else '0°' for y in ys])
ax.tick_params(labelsize=9,colors='#203950')
ax.grid(color='#314659',lw=.55,alpha=.49,ls='--',zorder=6)
ax.axhline(0,color='#273e54',lw=.8,zorder=6)
def txt(x,y,s,**kw):
    return ax.text(x,y,s,color='#203950',fontsize=10,ha='center',va='center',zorder=7,path_effects=[pe.withStroke(linewidth=2.7,foreground='#f8fcff')],**kw)
txt(-79,-36,'Тихий\nокеан'); txt(-40,-39,'Атлантический\nокеан')
ax.annotate('Т',xy=(-69.35,-15.86),xytext=(-64.8,-19.2),fontsize=12,weight='bold',color='#173654',zorder=10,
            bbox=dict(boxstyle='circle,pad=.23',fc='white',ec='#173654',lw=.9),arrowprops=dict(arrowstyle='->',color='#173654',lw=1.2))
fig.text(.53,.956,'Южная Америка: высота поверхности',color='#19364f',ha='center',weight='bold',fontsize=17)
labels=['ниже 200','200–499','500–1 499','1 500–2 999','от 3 000']
fig.legend([Patch(facecolor=c,edgecolor='#3f5060',linewidth=.45) for c in colors[1:]],labels,ncol=5,loc='lower center',bbox_to_anchor=(.52,.083),title='Высота суши и поверхностей внутренних вод над уровнем моря, м',fontsize=9.7,title_fontsize=10,frameon=False)
fig.text(.52,.051,'Светло-синий: океан; тёмно-синий у стрелки Т: озеро. Сетка 10°. Государственных границ нет.',ha='center',fontsize=8,color='#324e60')
fig.text(.52,.032,'Рельеф: NOAA ETOPO1 (2009), выборка 0,2°. Берег и озеро: Natural Earth 1:50 млн.',ha='center',fontsize=8,color='#324e60')
fig.savefig(here/"south-america-relief.jpg",format="jpg",pil_kwargs={"quality":94,"subsampling":0}); plt.close(fig)
p=read('etopo1-10s.csv'); assert len(p)==841 and (p[:,0]==-10).all()
fig,ax=plt.subplots(figsize=(9,5.2),dpi=185)
fig.subplots_adjust(left=.11,right=.965,top=.82,bottom=.24)
x,z=p[:,1],p[:,2]
ax.fill_between(x,0,z,where=z<0,interpolate=True,color='#dceaf0')
ax.fill_between(x,0,z,where=z>=0,interpolate=True,color='#a5bd87')
ax.plot(x,z,c='#263b52',lw=1.4); ax.axhline(0,c='#34749c',lw=1.05)
ax.grid(alpha=.3); ax.set(xlim=(-40,16),ylim=(-6500,1700)); ax.set_ylabel('Высота / глубина, м')
xt=[-40,-30,-20,-10,0,10,16]
ax.set_xticks(xt,[f'{abs(v)}° '+('з. д.' if v<0 else 'в. д.') if v else '0°' for v in xt])
ax.set_yticks([-6000,-4000,-2000,0],['−6 000','−4 000','−2 000','0'])
for l,v,depth in [('А',-35.,-1200),('Б',-26.,-4000),('В',-13.,-1000)]:
    ax.annotate(l,xy=(v,np.interp(v,x,z)),xytext=(v,depth),ha='center',fontsize=12,color='#173654',weight='bold',
        bbox=dict(boxstyle='circle,pad=.22',fc='white',ec='#173654',lw=.9),arrowprops=dict(arrowstyle='->',color='#173654',lw=1.2))
ax.text(-39.8,1370,'Южная Америка',ha='left',va='top',fontsize=9,color='#19364f')
ax.text(14.9,1370,'Африка',ha='right',va='top',fontsize=9,color='#19364f')
fig.text(.53,.93,'Южная Атлантика: профиль рельефа по 10° ю. ш.',ha='center',fontsize=16,weight='bold',color='#19364f')
fig.text(.53,.12,'Слева запад, справа восток. Сплошная синяя линия: уровень моря (0 м).',ha='center',fontsize=9,color='#324e60')
fig.text(.53,.084,'Источник: NOAA ETOPO1 (2009), выборка через 4′ долготы. Вертикальный масштаб увеличен.',ha='center',fontsize=9,color='#324e60')
fig.savefig(here/'south-atlantic-10s-profile.jpg',format='jpg',pil_kwargs={'quality':94,'subsampling':0}); plt.close(fig)
print([(l,float(np.interp(l,x,z))) for l in (-35,-26,-13)])
