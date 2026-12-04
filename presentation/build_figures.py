"""Render the local, read-only cartographic snapshot with GDAL, matplotlib and pyproj."""
from pathlib import Path
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap, LinearSegmentedColormap
from matplotlib.patches import Polygon, Patch, Circle
from matplotlib.lines import Line2D
import numpy as np
from osgeo import gdal
from pyproj import Transformer

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE / "assets"
OUT.mkdir(exist_ok=True)
PAPER, INK, TEAL, WATER, PALE = "#f5f3eb", "#193941", "#077f80", "#076879", "#e3e6dd"
OCHRE, MISSING = "#a55529", "#bdb9ae"
project = Transformer.from_crs(4326, 32644, always_xy=True)
plt.rcParams.update({"font.family":"DejaVu Sans", "font.size":14, "text.color":INK,
                     "axes.labelcolor":INK, "axes.facecolor":PAPER, "figure.facecolor":PAPER,
                     "axes.titlecolor":INK, "axes.edgecolor":"#bcc7bf", "savefig.dpi":185})
gdal.UseExceptions()

def read(name):
    return json.loads((ROOT/name).read_text(encoding="utf-8"))

def raster(name):
    ds = gdal.Open(str(ROOT/name))
    band = ds.GetRasterBand(1)
    values = band.ReadAsArray()
    x, dx, rx, y, ry, dy = ds.GetGeoTransform()
    assert rx == ry == 0 and dx > 0 and dy < 0
    return np.ma.masked_equal(values, band.GetNoDataValue()), [x,x+dx*ds.RasterXSize,y+dy*ds.RasterYSize,y]

def xy(coords):
    pts = np.asarray(coords)
    return np.column_stack(project.transform(pts[:,0],pts[:,1]))

def page(ax, ext):
    ax.set_xlim(ext[:2])
    ax.set_ylim(ext[2:])
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])

def scale(ax, length, label, side="left"):
    x0,x1 = ax.get_xlim()
    y0,y1 = ax.get_ylim()
    start = x0 + .045*(x1-x0) if side=="left" else x1 - .055*(x1-x0) - length
    y = y0 + .06*(y1-y0)
    ax.plot([start,start+length],[y,y],color=PAPER,lw=5.5,solid_capstyle="butt",zorder=8)
    ax.plot([start,start+length],[y,y],color=INK,lw=2.2,solid_capstyle="butt",zorder=9)
    ax.annotate(label,(start+length/2,y),xytext=(0,4),textcoords="offset points",ha="center",
                fontsize=11,bbox={"fc":PAPER,"ec":"none","pad":1},zorder=9)

def north(ax):
    ax.annotate("N ↑",(.965,.96),xycoords="axes fraction",ha="right",va="top",fontsize=12,
                bbox={"fc":PAPER,"ec":"none","pad":2},zorder=10)

def save(fig, name):
    fig.savefig(OUT/f"{name}.png",facecolor=PAPER)
    plt.close(fig)

def draw_geo_lines(ax, path, **kwargs):
    for f in read(path)["features"]:
        g=f["geometry"]
        for line in g["coordinates"] if g["type"]=="MultiLineString" else [g["coordinates"]]:
            ax.plot(*xy(line).T,**kwargs)

def ways(reach):
    for way in read(f"reaches/{reach}/river-source.json")["elements"]:
        tags=way.get("tags",{})
        names=" ".join(tags.get(k,"").casefold() for k in ["name","name:en","name:hi","official_name"])
        kind=next((k for k,a in [("Yamuna",["yamuna","यमुना"]),("Betwa",["betwa","बेतवा"])] if any(s in names for s in a)),None)
        if kind and tags.get("waterway")=="river" and way.get("geometry"):
            yield kind, xy([(p["lon"],p["lat"]) for p in way["geometry"]])

def study():
    fig,ax=plt.subplots(figsize=(8.1,5.25))
    fig.subplots_adjust(left=.02,right=.98,top=.98,bottom=.13)
    ring=read("regional/yamuna-lower.geojson")["features"][0]["geometry"]["coordinates"][0]
    ax.add_patch(Polygon(xy(ring),facecolor="#e5e7d9",edgecolor="#a4ac99",lw=.9))
    for p in ["pilot-data/agra-yamuna-distance-reference.geojson","regional/kalpi-yamuna-distance-reference.geojson"]:
        draw_geo_lines(ax,p,color=WATER,lw=1.1)
    for reach in ["bateshwar","etawah","auraiya","hamirpur"]:
        for kind,line in ways(reach):
            ax.plot(*line.T,color=WATER if kind=="Yamuna" else "#658f91",lw=1.1)
    offsets={"agra":(12,9),"bateshwar":(9,11),"etawah":(-13,-16),"auraiya":(6,13),
             "kalpi":(-14,-15),"hamirpur":(-8,-15)}
    all_pts=[]
    for reach,(mx,my) in offsets.items():
        j=read(f"frontend/public/data/reaches/{reach}.json")
        outline=xy(np.asarray(j["utm_outline"])[:,::-1])
        all_pts.extend(outline)
        ax.add_patch(Polygon(outline,facecolor="#e4a96f" if reach=="agra" else "#c2dad2",edgecolor=INK,lw=1.4,zorder=4))
        ax.annotate(reach.capitalize(),outline[:-1].mean(axis=0),xytext=(mx,my),textcoords="offset points",
                    ha="left" if mx>0 else "right",va="center",fontsize=14,fontweight="bold",zorder=5)
    xx,yy=np.array(all_pts).T
    page(ax,[xx.min()-19000,xx.max()+23000,yy.min()-18000,yy.max()+17000])
    scale(ax,50000,"50 km"); north(ax)
    ax.legend(handles=[Patch(fc="#e4a96f",ec=INK,label="Training window"),Patch(fc="#c2dad2",ec=INK,label="Transfer windows"),
                  Patch(fc="#e5e7d9",ec="#a4ac99",label="Yamuna Lower sub-basin")],loc="upper center",
                  bbox_to_anchor=(.5,-.025),ncol=3,fontsize=11,frameon=False,columnspacing=1,handlelength=1)
    save(fig,"study")

def radar():
    fig,axes=plt.subplots(1,3,figsize=(14,4.5))
    fig.subplots_adjust(left=.012,right=.988,bottom=.18,top=.87,wspace=.035)
    cm=plt.get_cmap("gray").copy(); cm.set_bad(MISSING)
    colors=ListedColormap([PALE,TEAL]);colors.set_bad(MISSING)
    files=["kalpi-20230617-radar-db.tif","kalpi-20230711-radar-db.tif","kalpi-possible-new-water.tif"]
    for i,(ax,f,t) in enumerate(zip(axes,files,["17 June 2023   /   Before","11 July 2023   /   During","Possible new water"])):
        a,e=raster("regional/"+f)
        ax.imshow(a,extent=e,cmap=colors if i==2 else cm,vmin=0 if i==2 else -25,
                  vmax=1 if i==2 else -5,interpolation="nearest")
        page(ax,e);ax.set_title(t,fontsize=16,fontweight="bold",loc="left",pad=9)
        if i==0: scale(ax,2000,"2 km")
        if i==2: north(ax)
    cb=fig.add_axes([.055,.095,.275,.032])
    bar=fig.colorbar(plt.cm.ScalarMappable(norm=plt.Normalize(-25,-5),cmap=cm),cax=cb,orientation="horizontal",ticks=[-25,-15,-5])
    bar.ax.tick_params(labelsize=11)
    fig.text(.35,.11,"VV backscatter (dB)",fontsize=13,va="center")
    fig.legend(handles=[Patch(fc=TEAL,label="Detected"),Patch(fc=PALE,ec="#9dab9d",label="No change"),Patch(fc=MISSING,label="Missing")],
               loc="center right",bbox_to_anchor=(.995,.11),ncol=3,fontsize=12,frameon=False,columnspacing=.8,handlelength=1)
    save(fig,"radar")

def ahp():
    fig,(ax,b)=plt.subplots(1,2,figsize=(8.1,5),gridspec_kw={"width_ratios":[1,1.05]})
    fig.subplots_adjust(left=.025,right=.98,top=.88,bottom=.16,wspace=.12)
    a,e=raster("susceptibility/agra/ahp-five-levels.tif")
    cc=["#f0ecdc","#d1dccb","#8dbdaf","#498f89","#075565"]
    ax.imshow(a,extent=e,cmap=ListedColormap(cc),vmin=.5,vmax=5.5,interpolation="nearest")
    page(ax,e);north(ax);scale(ax,3000,"3 km")
    ax.set_title("Agra overlay",loc="left",fontweight="bold",fontsize=17)
    wt=read("susceptibility/agra/results.json")["weights"]
    names=["River distance","Elevation","Slope","Wetness","Flow magnitude"]
    b.set_title("Factor weights",loc="left",fontsize=17,fontweight="bold")
    for i,(label,w) in enumerate(zip(names,wt.values())):
        y=4-i
        b.text(0,y+.18,label,fontsize=14)
        b.barh(y-.10,w,height=.14,color=TEAL)
        b.text(w+.008,y-.10,f"{w:.1%}",fontsize=12,va="center")
    b.set_xlim(0,.51);b.set_ylim(-.42,4.65);b.axis("off")
    fig.legend(handles=[Patch(fc=c,ec="#9aa99d",label=s) for c,s in zip(cc,["Very low","Low","Moderate","High","Very high"])],
               loc="lower center",bbox_to_anchor=(.5,.008),ncol=5,fontsize=11.5,frameon=False,columnspacing=.8,handlelength=.85)
    save(fig,"ahp")

def hamirpur():
    fig,ax=plt.subplots(figsize=(6.2,5.25))
    fig.subplots_adjust(left=.025,right=.975,top=.975,bottom=.105)
    a,e=raster("reaches/hamirpur/hamirpur-possible-new-water.tif")
    cm=ListedColormap([PALE,OCHRE]);cm.set_bad(MISSING)
    ax.imshow(a,extent=e,cmap=cm,vmin=0,vmax=1,interpolation="nearest")
    for kind,line in ways("hamirpur"):
        ax.plot(*line.T,color=WATER if kind=="Yamuna" else "#4067a3",lw=1.7)
    page(ax,e);north(ax);scale(ax,2000,"2 km")
    ax.legend(handles=[Patch(fc=OCHRE,label="Radar change"),Line2D([0],[0],color=WATER,lw=2.5,label="Yamuna"),
                  Line2D([0],[0],color="#4067a3",lw=2.5,label="Betwa")],loc="upper center",bbox_to_anchor=(.5,-.016),
                  ncol=3,fontsize=12,frameon=False,handlelength=1,columnspacing=1)
    save(fig,"hamirpur")

def response():
    fig,(ax,ax2)=plt.subplots(1,2,figsize=(10.2,4.85),gridspec_kw={"width_ratios":[1,1.06]})
    fig.subplots_adjust(left=.02,right=.985,top=.90,bottom=.14,wspace=.08)
    r=read("frontend/public/data/response/kalpi-2023.json")
    site=next(s for s in r["sites"] if s["id"]=="geonames-10489037")
    g=read("frontend/public/data/response-geom/kalpi-2023.json")["sites"][site["id"]]
    x,y=g["utm_center"]
    a,e=raster("regional/kalpi-possible-new-water.tif")
    cm=ListedColormap([PALE,TEAL]);cm.set_bad(MISSING)
    ax.imshow(a,extent=e,cmap=cm,vmin=0,vmax=1,interpolation="nearest")
    has_crop_road=False
    for edge in r["access_network"]["edges"]:
        pts=xy(np.array(edge["coords"])[:,::-1])
        if np.any((pts[:,0]>=x-940)&(pts[:,0]<=x+940)&(pts[:,1]>=y-750)&(pts[:,1]<=y+750)):
            has_crop_road=True
        ax.plot(*pts.T,color="#7c7165",lw=1.2)
    ring=xy(g["search_circle"]["coordinates"][0])
    ax.add_patch(Polygon(ring,fill=False,edgecolor=INK,lw=2,ls=(0,(5,3))))
    ax.scatter([x],[y],s=52,c=OCHRE,edgecolors="white",lw=1.2,zorder=5)
    ax.annotate("Rasūlpur\n(27 cells · 1.5 overlap)",(x,y),xytext=(10,8),textcoords="offset points",fontsize=11.5,fontweight="bold",
                bbox={"fc":PAPER,"ec":"#c2ccc4","pad":2.5,"alpha":.92},zorder=6)
    page(ax,[x-940,x+940,y-750,y+750]);north(ax);scale(ax,300,"300 m")
    ax.set_title("A · 500 m settlement search zone",loc="left",fontsize=13.5,fontweight="bold",pad=7)
    leg=[Patch(fc=TEAL,label="Radar change (2.43 ha)"),Line2D([0],[0],color=INK,ls="--",label="500 m UTM circle")]
    if has_crop_road:
        leg.append(Line2D([0],[0],color="#7c7165",label="Mapped road"))
    ax.legend(handles=leg,loc="upper center",bbox_to_anchor=(.5,-.02),ncol=len(leg),fontsize=10.5,frameon=False,columnspacing=.8,handlelength=1)

    route=r["routing"]
    for edge in r["access_network"]["edges"]:
        ax2.plot(*xy(np.array(edge["coords"])[:,::-1]).T,color="#c4c7bd",lw=.8)
    for feat in route["baseline_route"]["features"]:
        ax2.plot(*xy(feat["geometry"]["coordinates"]).T,color=WATER,lw=2.5)
    all_pts=[]
    for feat in route["network_gaps"]["features"]:
        pts=xy(feat["geometry"]["coordinates"])
        ax2.plot(*pts.T,color=OCHRE,lw=2.2,ls=(0,(2,2)))
        all_pts.extend(pts)
    for st in r["sites"]:
        if st["id"] in ["tari-bulanda","kalpi-tehsil"]:
            sx,sy=project.transform(*st["center"][::-1])
            ax2.scatter(sx,sy,c=INK,s=36,edgecolors="white",lw=1.0,zorder=9)
            lbl="Tari Bulanda\n(641 m gap)" if st["id"]=="tari-bulanda" else "Kalpi Tehsil\n(671 m gap)"
            ax2.annotate(lbl,(sx,sy),xytext=(-12,18) if st["id"]=="tari-bulanda" else (-14,-10),
                         textcoords="offset points",ha="right",fontsize=11,fontweight="bold",
                         bbox={"fc":PAPER,"ec":"#c2ccc4","pad":2,"alpha":.94})
    pts=[xy(feat["geometry"]["coordinates"]) for feat in route["baseline_route"]["features"]]
    xx,yy=np.concatenate(pts+[np.array(all_pts)]).T
    page(ax2,[xx.min()-700,xx.max()+1200,yy.min()-420,yy.max()+450]);north(ax2);scale(ax2,1000,"1 km")
    ax2.set_title("B · Baseline evacuation path (7.65 km)",loc="left",fontsize=13.5,fontweight="bold",pad=7)
    ax2.legend(handles=[Line2D([0],[0],color=WATER,lw=2.2,label="OSM graph path"),
                        Line2D([0],[0],color=OCHRE,ls=":",lw=2.2,label="Unmapped gap"),
                        Line2D([0],[0],color="#c4c7bd",lw=1.2,label="Local roads")],
               loc="upper center",bbox_to_anchor=(.5,-.02),ncol=3,fontsize=10.5,frameon=False,columnspacing=.8,handlelength=1.1)
    save(fig,"response")

def title_image():
    a,e=raster("pilot-data/agra-20230719-radar-db.tif")
    cm=LinearSegmentedColormap.from_list("river",["#041920","#194e58","#608f88","#d5d0ae"])
    cm.set_bad("#e9e7d7")
    plt.imsave(OUT/"title.png",a,cmap=cm,vmin=-25,vmax=-3)

def model_map():
    fig,ax=plt.subplots(figsize=(6.4,4.7))
    fig.subplots_adjust(left=.045,right=.955,bottom=.20,top=.98)
    a,e=raster("regional/kalpi-random-forest-prob.tif")
    cm=LinearSegmentedColormap.from_list("score",[PAPER,"#95c0ae","#448e8b","#08505e"])
    cm.set_bad(MISSING)
    mesh=ax.imshow(a,extent=e,cmap=cm,vmin=0,vmax=1,interpolation="nearest")
    page(ax,e);north(ax);scale(ax,2000,"2 km")
    cax=fig.add_axes([.20,.105,.6,.025])
    cb=fig.colorbar(mesh,cax=cax,orientation="horizontal",ticks=[0,.5,1]);cb.ax.tick_params(labelsize=11)
    fig.text(.5,.013,"Agra-trained Random Forest score  ·  Kalpi",ha="center",fontsize=12)
    save(fig,"ml")

def route_map():
    fig,ax=plt.subplots(figsize=(6.25,5.25))
    fig.subplots_adjust(left=.015,right=.985,bottom=.11,top=.98)
    r=read("frontend/public/data/response/kalpi-2023.json")
    route=r["routing"]
    for edge in r["access_network"]["edges"]:
        ax.plot(*xy(np.array(edge["coords"])[:,::-1]).T,color="#c4c7bd",lw=.8)
    for feat in route["baseline_route"]["features"]:
        ax.plot(*xy(feat["geometry"]["coordinates"]).T,color=WATER,lw=2.5)
    all_pts=[]
    for feat in route["network_gaps"]["features"]:
        pts=xy(feat["geometry"]["coordinates"])
        ax.plot(*pts.T,color=OCHRE,lw=2,ls=(0,(2,2)))
        all_pts.extend(pts)
    for site in r["sites"]:
        if site["id"] in ["tari-bulanda","kalpi-tehsil"]:
            x,y=project.transform(*site["center"][::-1])
            ax.scatter(x,y,c=INK,s=28,zorder=9)
            ax.annotate("Tari Bulanda" if site["id"]=="tari-bulanda" else "Kalpi Tehsil",(x,y),
                        xytext=(8,5),textcoords="offset points",ha="left",fontsize=13,fontweight="bold",
                        bbox={"fc":PAPER,"ec":"none","pad":1})
    pts=[xy(feat["geometry"]["coordinates"]) for feat in route["baseline_route"]["features"]]
    xx,yy=np.concatenate(pts+[np.array(all_pts)]).T
    page(ax,[xx.min()-800,xx.max()+1250,yy.min()-450,yy.max()+450]);north(ax);scale(ax,1000,"1 km")
    ax.legend(handles=[Line2D([0],[0],color=WATER,lw=2,label="Baseline road route"),Line2D([0],[0],color=OCHRE,ls=":",lw=2,label="Unmapped approach gap")],
              loc="upper center",bbox_to_anchor=(.5,-.015),ncol=2,fontsize=11,frameon=False,columnspacing=1,handlelength=1.2)
    save(fig,"route")

if __name__ == "__main__":
    study();radar();ahp();hamirpur();response();title_image();model_map();route_map()
