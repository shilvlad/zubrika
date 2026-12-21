#!/usr/bin/python3
import concurrent.futures, hashlib, io, json, os, urllib.request
from pathlib import Path
from statistics import median
import numpy as np
from osgeo import gdal,osr,ogr
from pyproj import CRS,Transformer
from PIL import Image
os.environ['MPLCONFIGDIR']='/tmp/zub-geo-chelsa-matplotlib'
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import BoundaryNorm,ListedColormap
from matplotlib.collections import LineCollection
from matplotlib.patches import Rectangle
from matplotlib.patheffects import withStroke

ROOT=Path(__file__).resolve().parent
SOURCES=ROOT/'source-manifest.json'
WORKSHEET='chelsa-russia-climate-five-panels.jpg'
RASTER='climate-chelsa-1981-2010-grade8.tif'
gdal.UseExceptions()
for k,v in {'GDAL_DISABLE_READDIR_ON_OPEN':'EMPTY_DIR','CPL_VSIL_CURL_USE_HEAD':'NO','GTIFF_SRS_SOURCE':'EPSG','GDAL_HTTP_TIMEOUT':'45','GDAL_HTTP_MAX_RETRY':'2','GDAL_CACHEMAX':'96'}.items():gdal.SetConfigOption(k,v)
PROJ='+proj=laea +lat_0=60 +lon_0=95 +datum=WGS84 +units=m +no_defs +type=crs'
TR=Transformer.from_crs('EPSG:4326',PROJ,always_xy=True)
INV=Transformer.from_crs(PROJ,'EPSG:4326',always_xy=True)
XMIN,XMAX,YMIN,YMAX=-5060000,5260000,-1880000,3700000
NX,NY=516,279
DX=(XMAX-XMIN)/NX; DY=(YMAX-YMIN)/NY
GT=(XMIN,DX,0,YMAX,0,-DY)
ys,xs=np.ogrid[:NY,:NX]
mx,my=np.broadcast_arrays(XMIN+(xs+.5)*DX,YMAX-(ys+.5)*DY)
mlon,mlat=INV.transform(mx,my)
DAYS=(31,28+7/30,31,30,31,30,31,31,30,31,30,31)
PLACES={'А':('Окрестности Петрозаводска',34.10,61.78),'Б':('Астрахань',48.04,46.35),'В':('Красноярск',92.87,56.01),'Г':('Якутск',129.73,62.03),'Д':('Марково',170.42,64.68)}
BASE='https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson/'
LAYERS={'ne_50m_land.geojson':'e874b27a51d146452be360cafb3cc50c86001074a67d534113e6534682f9826b','ne_50m_coastline.geojson':'271f1c4c1908312bac6b29d158ea1356544beafc129f260005300913aa5ea283','ne_50m_lakes.geojson':'d350b75978b26fe839b797c2c529b2fb8f47fb3983c03f4964e36d5df9378a52'}
def sha(data): return hashlib.sha256(data).hexdigest()

def acquire(obj):
    u=obj['url']; expected=obj['asset_metadata']
    with urllib.request.urlopen(urllib.request.Request(u,headers={'Range':'bytes=0-63'}),timeout=30) as r:
        content=r.read()
        assert r.status==206 and r.headers['ETag']==expected['ETag'] and r.headers['Content-Range'].split('/')[-1]==expected['Size'] and len(content)==64,u
    ds=gdal.Open('/vsicurl/'+u)
    gt=ds.GetGeoTransform()
    assert np.allclose(gt,obj['grid']['affine'],rtol=0,atol=1e-10)
    declared=ds.GetMetadata()
    assert declared['datetime']=='1981-2010' and declared['version']=='2.1' and declared['variable']==obj['variable']
    b=ds.GetRasterBand(1); over=b.GetOverview(3)
    assert (over.XSize,over.YSize)==(2700,1305),u
    raw=over.ReadAsArray()
    ii=np.floor((mlon-gt[0])/(gt[1]*ds.RasterXSize/over.XSize)).astype(int)
    jj=np.floor((mlat-gt[3])/(gt[5]*ds.RasterYSize/over.YSize)).astype(int)
    good=(ii>=0)&(ii<over.XSize)&(jj>=0)&(jj<over.YSize)
    out=np.full((NY,NX),np.nan)
    z=raw[jj[good],ii[good]].astype(float)
    z[z==b.GetNoDataValue()]=np.nan
    out[good]=z*(1 if b.GetScale() is None else b.GetScale())+(b.GetOffset() or 0)
    return (obj['variable'],obj['month']),out

def natural():
    data={}
    for name,pin in LAYERS.items():
        local=ROOT/name
        if not local.exists():local.write_bytes(urllib.request.urlopen(BASE+name,timeout=35).read())
        raw=local.read_bytes();assert sha(raw)==pin,name
        data[name]=json.loads(raw)
    return data

def runs(points, limit=430000):
    lon,lat=np.array(points).T[:2]
    xp,yp=TR.transform(lon,lat);coords=np.column_stack([xp,yp])
    finite=np.isfinite(coords).all(axis=1)
    cuts=np.where((np.hypot(*np.diff(coords,axis=0).T)>limit)|~finite[1:]|~finite[:-1])[0]+1
    return [s for s in np.split(coords,cuts) if len(s)>1 and np.isfinite(s).all()
       and s[:,0].max()>XMIN and s[:,0].min()<XMAX and s[:,1].max()>YMIN and s[:,1].min()<YMAX]

def lines_of(g):
    if g['type']=='LineString':yield g['coordinates']
    if g['type'] in ('MultiLineString','Polygon'):yield from g['coordinates']
    if g['type']=='MultiPolygon':
        for y in g['coordinates']:yield from y

def land_mask():
    # Physical mask, not a country/political mask. Point-centre assignment.
    src=gdal.GetDriverByName('MEM').Create('',5400,2610,1,gdal.GDT_Byte)
    geo=osr.SpatialReference();geo.ImportFromEPSG(4326);src.SetProjection(geo.ExportToWkt())
    src.SetGeoTransform((-180.,360./5400,0.,84.,0.,-174./2610))
    land=ogr.Open(str(ROOT/'ne_50m_land.geojson')); lakes=ogr.Open(str(ROOT/'ne_50m_lakes.geojson'))
    gdal.RasterizeLayer(src,[1],land.GetLayer(),burn_values=[1])
    gdal.RasterizeLayer(src,[1],lakes.GetLayer(),burn_values=[0])
    mask=src.ReadAsArray()
    ii=np.clip(((mlon+180.)/(360./5400)).astype(int),0,5399)
    jj=np.clip(((84.-mlat)/(174./2610)).astype(int),0,2609)
    return (mask[jj,ii]!=0)&(mlat<=84.)&(mlat>=-90.)

def make(arrays):
    n=natural()
    m=land_mask()
    arrays={k:np.where(m,v,np.nan) for k,v in arrays.items()}
    fields=[
       ('1. Солнечная радиация','МДж/м² за год','solar',sum(arrays['rsds',i]*DAYS[i-1]*.0864 for i in range(1,13)),[0,2400,2900,3400,3900,4400,4900],['#f5f4db','#f7e794','#ffd268','#f6a440','#dc6b31','#a73f25']),
       ('2. Средняя температура января','°C','jan',arrays['tas',1]-273.15,[-60,-40,-30,-20,-10,0,10,20,30,40],['#402169','#57469a','#587ac2','#6fb0dc','#b5dded','#fff0bc','#f9c664','#eb8d40','#b94b33']),
       ('3. Средняя температура июля','°C','jul',arrays['tas',7]-273.15,[-60,-40,-30,-20,-10,0,10,20,30,40],['#402169','#57469a','#587ac2','#6fb0dc','#b5dded','#fff0bc','#f9c664','#eb8d40','#b94b33']),
       ('4. Годовое количество осадков','мм за год','pr',sum(arrays['pr',i] for i in range(1,13)),[0,250,400,600,800,1100,1600],['#f7eddb','#dce9c7','#aed9b9','#6ebbc7','#3a87b0','#234b8c']),
       ('5. Испаряемость','мм за год','pet',sum(arrays['pet',i] for i in range(1,13)),[0,350,500,650,800,1000,1300],['#f6eddc','#eed9ba','#e3b584','#ce8e60','#b6644d','#873744']),
    ]
    lc={k:[s for x in v['features'] for z in lines_of(x['geometry']) for s in runs(z)] for k,v in n.items() if not k.endswith('_land.geojson')}
    lat=[s for a in range(40,81,10) for s in runs([(b,a) for b in np.linspace(-180.,180.,721)])]
    lon=[s for b in range(-180,180,20) for s in runs([(b,a) for a in np.linspace(27.,86.,200)])]
    plt.rcParams.update({'font.family':'DejaVu Sans','axes.unicode_minus':True,'font.size':10,'hatch.linewidth':.3})
    fig=plt.figure(figsize=(16.5,12),dpi=185,facecolor='#f6f7fa')
    fig.text(.028,.970,'Климат России на пяти картах',fontsize=28,weight='bold',color='#18283c',va='top')
    fig.text(.030,.924,'8 класс   •   Климатический период 1981–2010   •   Северная Евразия, точки сравнения в России',fontsize=12,color='#304665')
    coords=[(.035,.530,.298,.355),(.350,.530,.298,.355),(.665,.530,.298,.355),(.035,.124,.298,.355),(.350,.124,.298,.355)]
    stats={}
    for (title,unit,k,z,bins,colors),(l,bot,ww,hh) in zip(fields,coords):
        ax=fig.add_axes((l,bot+.064,ww,hh-.078)); ax.set_facecolor('#e7eef1')
        cm=ListedColormap(colors); cm.set_bad((0,0,0,0)); norm=BoundaryNorm(bins,cm.N,clip=True)
        im=ax.imshow(z,extent=(XMIN,XMAX,YMIN,YMAX),origin='upper',cmap=cm,norm=norm,interpolation='nearest')
        ax.add_collection(LineCollection(lat+lon,colors='#233044',linewidths=.35,alpha=.27,zorder=2))
        ax.add_collection(LineCollection(lc['ne_50m_coastline.geojson'],colors='#2b4758',linewidths=.48,alpha=.78,zorder=3))
        ax.add_collection(LineCollection(lc['ne_50m_lakes.geojson'],colors='#263d51',linewidths=.40,alpha=.70,zorder=3))
        dct={};finite=np.isfinite(z)
        assert 10000<finite.sum()<105000, (k,finite.sum())
        if k not in ('jan','jul'): assert np.nanmin(z)>=0
        for code,(name,lo,la) in PLACES.items():
            xx,yy=TR.transform(lo,la);col=int((xx-XMIN)//DX);row=int((YMAX-yy)//DY);v=float(z[row,col]);assert np.isfinite(v),(k,name)
            j=int(norm(v));interval=['<'+str(bins[1]) if j==0 else (str(bins[-2])+' и выше' if j==len(colors)-1 else f'{bins[j]}–<{bins[j+1]}')][0]
            dct[code]={'name':name,'lon':lo,'lat':la,'row':row,'column':col,'value':v,'legend_class':interval}
            ax.scatter([xx],[yy],s=19,facecolors='none',edgecolors='white',linewidths=1.35,zorder=4)
            ax.scatter([xx],[yy],s=19,facecolors='none',edgecolors='#173247',linewidths=.55,zorder=5)
            ax.annotate(code,(xx,yy),xytext=(5,4),textcoords='offset points',fontsize=9.4,color='#122239',weight='bold',zorder=5,path_effects=[withStroke(linewidth=2.1,foreground='white')])
        stats[k]={'units':unit,'finite_cells':int(finite.sum()),'range':[float(np.nanmin(z)),float(np.nanmax(z))],'legend':bins,'sample_worksheet_cells':dct}
        ax.set(xlim=(XMIN,XMAX),ylim=(YMIN,YMAX),xticks=[],yticks=[])
        for sp in ax.spines.values():sp.set(color='#aebdcc',linewidth=.65)
        fig.text(l,bot+.344,title,fontsize=15.3,weight='bold',color='#18283c')
        cax=fig.add_axes((l,bot+.065+(hh-.078-(ww*16.5/12)*(YMAX-YMIN)/(XMAX-XMIN))/2-.047,ww,.016))
        fig.colorbar(im,cax=cax,orientation='horizontal',boundaries=bins,ticks=bins[1:-1],spacing='uniform')
        cax.tick_params(axis='x',length=2,labelsize=9,pad=3);cax.spines[:].set_visible(False)
        fig.text(l,bot+.028,unit,fontsize=8.8,color='#334d67',va='center')
        # Real nearest-cell excerpts, not coloured keys or synthetic points.
        # White underlay + thin black bracket follows the cell boundary, leaving its full interior visible.
        for idx,(code,mark) in enumerate(dct.items()):
            row,col=mark['row'],mark['column']
            box=z[row-2:row+3,col-2:col+3]
            assert box.shape==(5,5) and np.isfinite(box[2,2])
            x0=l+.029+idx*(ww-.061)/4
            zax=fig.add_axes((x0-.018,bot-.027,.036,.049))
            zax.set_facecolor('#e7eef1')
            zax.imshow(box,origin='upper',cmap=cm,norm=norm,interpolation='nearest')
            zax.add_patch(Rectangle((1.5,1.5),1,1,fill=False,lw=2.1,edgecolor='white'))
            zax.add_patch(Rectangle((1.5,1.5),1,1,fill=False,lw=.85,edgecolor='#162f40'))
            zax.set(xticks=[],yticks=[])
            for sp in zax.spines.values():sp.set(color='#9caebd',linewidth=.45)
            fig.text(x0,bot-.031,code,ha='center',va='top',fontsize=8.6,color='#18283c',weight='bold')
    l=.685; col='#1e3854'
    fig.text(l,.445,'Точки на каждой карте',fontsize=15.7,weight='bold',color=col)
    for i,(label,(name,_,__)) in enumerate(PLACES.items()):
        fig.text(l,.413-i*.023,label+'   '+name,fontsize=11.2,color=col)
    fig.text(l,.287,'Как читать шкалу',fontsize=14,weight='bold',color=col)
    fig.text(l,.261,'Под каждой шкалой — увеличенные\nфрагменты вокруг точек А–Д. Читай\nцвет центральной клетки в рамке.\nСеро-голубой фон: нет данных.',fontsize=10.4,color=col,linespacing=1.36,va='top')
    fig.text(l,.145,'Испаряемость здесь — потенциальная\nэвапотранспирация при достатке воды,\nа не фактическая потеря воды.',fontsize=10,color=col,linespacing=1.32,va='top')
    fig.text(.031,.073,'Данные: WSL CHELSA v2.1, 1981–2010, CC0  •  doi:10.16904/envidat.228.v2.1  •  методика PET и радиации: doi:10.5194/essd-14-5573-2022',fontsize=9.2,color=col)
    fig.text(.031,.052,'Модельные климатические оценки, не показания метеостанций. Ближайшая ячейка обзорной сетки CHELSA (~0,13°), без сглаживания при отрисовке.',fontsize=9.2,color=col)
    fig.text(.031,.031,'Единая равновеликая проекция (центр 60° с. ш., 95° в. д.). Берега, озёра и маска суши: Natural Earth 1:50 млн, v5.1.2, public domain.',fontsize=9.2,color=col)
    dst=gdal.GetDriverByName('GTiff').Create(str(ROOT/RASTER),NX,NY,len(fields),gdal.GDT_Float32,options=['COMPRESS=DEFLATE','PREDICTOR=3','TILED=YES'])
    sr=osr.SpatialReference();sr.ImportFromProj4(PROJ);dst.SetProjection(sr.ExportToWkt());dst.SetGeoTransform(GT)
    dst.SetMetadata({'source':'WSL CHELSA climatologies V2.1', 'reference_period':'1981-2010', 'resampling':'nearest source COG overview index 3'})
    for i,(_,unit,key,z,_,_) in enumerate(fields,1):
        band=dst.GetRasterBand(i);band.SetNoDataValue(-9999); band.SetDescription(key);band.SetUnitType(unit);band.WriteArray(np.where(np.isfinite(z),z,-9999).astype('float32'))
    dst=None
    buf=io.BytesIO();fig.savefig(buf,format='png',dpi=185);buf.seek(0)
    Image.open(buf).convert('RGB').save(ROOT/WORKSHEET,format='JPEG',quality=94,optimize=True,subsampling=0)
    (ROOT/'display-cell-values.json').write_text(json.dumps(stats,ensure_ascii=False,indent=2)+'\n')

if __name__=='__main__':
    manifest=json.loads(SOURCES.read_text()); assert len(manifest['source_files'])==38
    with concurrent.futures.ThreadPoolExecutor(5) as pool:
        arrays=dict(pool.map(acquire,manifest['source_files']))
    make(arrays)
    for f in (SOURCES,ROOT/WORKSHEET,ROOT/RASTER,ROOT/'display-cell-values.json',Path(__file__)):
        print(sha(f.read_bytes()),f.name)
