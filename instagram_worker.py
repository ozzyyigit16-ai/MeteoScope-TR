#!/usr/bin/env python3
"""Independent MeteoScope-TR Instagram Stories worker."""
import hashlib, json, logging, math, os, subprocess, sys, time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import requests
from PIL import Image, ImageDraw, ImageFont

TZ=ZoneInfo("Europe/Istanbul")
ROOT=Path(__file__).resolve().parent
MEDIA=ROOT/"instagram-media"
STATE=ROOT/"instagram_state.json"
IG_ID=os.getenv("IG_USER_ID","").strip()
TOKEN=os.getenv("IG_ACCESS_TOKEN","").strip()
GENERATION_ONLY=os.getenv("GENERATION_ONLY","true").strip().lower()=="true"
VERSION=os.getenv("META_API_VERSION","v27.0")
REPO=os.getenv("GITHUB_REPOSITORY","ozzyyigit16-ai/MeteoScope-TR")
BRANCH=os.getenv("GITHUB_REF_NAME","main")
GRAPH=f"https://graph.instagram.com/{VERSION}"
API="https://api.open-meteo.com/v1/forecast"
LOG=logging.getLogger("meteoscope")
logging.basicConfig(level=logging.INFO,format="%(asctime)s %(levelname)s %(message)s")

PROVINCES={
"Adana":(37.0000,35.3213),"Adıyaman":(37.7648,38.2786),"Afyonkarahisar":(38.7507,30.5567),"Ağrı":(39.7191,43.0506),
"Aksaray":(38.3687,34.0370),"Amasya":(40.6539,35.8330),"Ankara":(39.9334,32.8597),"Antalya":(36.8969,30.7133),
"Ardahan":(41.1105,42.7022),"Artvin":(41.1828,41.8183),"Aydın":(37.8560,27.8416),"Balıkesir":(39.6484,27.8826),
"Bartın":(41.6344,32.3375),"Batman":(37.8812,41.1351),"Bayburt":(40.2552,40.2249),"Bilecik":(40.0567,30.0665),
"Bingöl":(38.8847,40.4939),"Bitlis":(38.4006,42.1095),"Bolu":(40.7395,31.6082),"Burdur":(37.7203,30.2908),
"Bursa":(40.1885,29.0610),"Çanakkale":(40.1553,26.4142),"Çankırı":(40.6013,33.6134),"Çorum":(40.5506,34.9556),
"Denizli":(37.7765,29.0864),"Diyarbakır":(37.9144,40.2306),"Düzce":(40.8438,31.1565),"Edirne":(41.6818,26.5623),
"Elazığ":(38.6810,39.2264),"Erzincan":(39.7500,39.5000),"Erzurum":(39.9043,41.2679),"Eskişehir":(39.7767,30.5206),
"Gaziantep":(37.0662,37.3833),"Giresun":(40.9128,38.3895),"Gümüşhane":(40.4603,39.4814),"Hakkari":(37.5744,43.7408),
"Hatay":(36.2021,36.1600),"Iğdır":(39.9237,44.0450),"Isparta":(37.7648,30.5566),"İstanbul":(41.0082,28.9784),
"İzmir":(38.4192,27.1287),"Kahramanmaraş":(37.5753,36.9228),"Karabük":(41.2061,32.6204),"Karaman":(37.1759,33.2287),
"Kars":(40.6013,43.0975),"Kastamonu":(41.3766,33.7765),"Kayseri":(38.7312,35.4787),"Kırıkkale":(39.8468,33.5153),
"Kırklareli":(41.7333,27.2167),"Kırşehir":(39.1458,34.1639),"Kilis":(36.7184,37.1212),"Kocaeli":(40.7654,29.9408),
"Konya":(37.8746,32.4932),"Kütahya":(39.4167,29.9833),"Malatya":(38.3552,38.3095),"Manisa":(38.6191,27.4289),
"Mardin":(37.3212,40.7245),"Mersin":(36.8121,34.6415),"Muğla":(37.2153,28.3636),"Muş":(38.9462,41.7539),
"Nevşehir":(38.6244,34.7239),"Niğde":(37.9698,34.6766),"Ordu":(40.9839,37.8764),"Osmaniye":(37.0742,36.2478),
"Rize":(41.0201,40.5234),"Sakarya":(40.6940,30.4358),"Samsun":(41.2867,36.3300),"Siirt":(37.9333,41.9500),
"Sinop":(42.0268,35.1551),"Sivas":(39.7477,37.0179),"Şanlıurfa":(37.1674,38.7955),"Şırnak":(37.5164,42.4611),
"Tekirdağ":(40.9780,27.5110),"Tokat":(40.3167,36.5500),"Trabzon":(41.0015,39.7178),"Tunceli":(39.1079,39.5401),
"Uşak":(38.6823,29.4082),"Van":(38.5012,43.3730),"Yalova":(40.6500,29.2667),"Yozgat":(39.8181,34.8147),"Zonguldak":(41.4564,31.7987)}
MODELS={"ECMWF IFS":"ecmwf_ifs025","GFS":"ncep_gfs_seamless","ICON":"icon_seamless"}
DAILY=["temperature_2m_max","temperature_2m_min","precipitation_sum","precipitation_probability_max","snowfall_sum","wind_gusts_10m_max","weather_code"]
HOURLY=["precipitation","wind_gusts_10m","snowfall","temperature_2m","cape"]

class GateError(RuntimeError): pass

def get_json(url,params):
    last=None
    for n in range(3):
        try:
            r=requests.get(url,params=params,timeout=22)
            if r.status_code==429 or r.status_code>=500: raise RuntimeError(f"HTTP {r.status_code}")
            r.raise_for_status()
            data=r.json()
            if isinstance(data,dict) and data.get("error"): raise RuntimeError(data.get("reason","API error"))
            return data
        except Exception as e:
            last=e
            if n<2: time.sleep(1+n)
    raise RuntimeError(f"API isteği başarısız: {last}")

def fetch_national():
    names=list(PROVINCES); rows=[]; errors=[]
    for start in range(0,len(names),9):
        batch=names[start:start+9]; coords=[PROVINCES[x] for x in batch]
        p={"latitude":",".join(f"{x[0]:.4f}" for x in coords),"longitude":",".join(f"{x[1]:.4f}" for x in coords),
           "daily":",".join(DAILY),"hourly":",".join(HOURLY),"forecast_days":3,"timezone":"Europe/Istanbul",
           "wind_speed_unit":"kmh","precipitation_unit":"mm"}
        try:
            payload=get_json(API,p)
            if isinstance(payload,dict): payload=[payload]
            if not isinstance(payload,list) or len(payload)!=len(batch): raise GateError("Koordinat yanıt sayısı uyuşmuyor")
            for city,item in zip(batch,payload):
                daily=item.get("daily") or {}; hourly=item.get("hourly") or {}; dates=daily.get("time") or []
                if len(dates)<3: raise GateError(f"{city}: üç günlük veri eksik")
                row={"il":city,"date":str(dates[0]),"hourly":hourly,"daily_by_date":{}}
                for field in DAILY:
                    v=daily.get(field) or []; row[field]=v[0] if v and v[0] is not None else None
                for i,day in enumerate(dates):
                    row["daily_by_date"][str(day)]={f:((daily.get(f) or [])[i] if i<len(daily.get(f) or []) else None) for f in DAILY}
                rows.append(row)
        except Exception as e: errors.append((batch,str(e)))
    rows.sort(key=lambda x:x["il"]); now=datetime.now(TZ)
    if errors or len(rows)!=81: raise GateError(f"81 il veri kontrolü başarısız: {len(rows)}/81, hata grubu={len(errors)}")
    if any(x["date"]!=now.date().isoformat() for x in rows): raise GateError("Tahmin tarihi Türkiye yerel tarihiyle eşleşmiyor")
    if any(x["temperature_2m_max"] is None or x["temperature_2m_min"] is None for x in rows):
        raise GateError("Temel sıcaklık verisi eksik")
    return {"rows":rows,"date":now.date().isoformat(),"updated":now.strftime("%d.%m.%Y %H:%M")}

def scan_alerts(data):
    out=[]
    for r in data["rows"]:
        h=r["hourly"]; rain=h.get("precipitation") or []; gust=h.get("wind_gusts_10m") or []
        snow=h.get("snowfall") or []; temp=h.get("temperature_2m") or []; times=h.get("time") or []
        best={}
        for i,t in enumerate(times):
            p=rain[i] if i<len(rain) else None; g=gust[i] if i<len(gust) else None
            s=snow[i] if i<len(snow) else None; te=temp[i] if i<len(temp) else None
            events=[]
            if p is not None and p>=8: events.append(("Kuvvetli saatlik yağış",float(p),"mm/saat","Yüksek",t))
            if g is not None and g>=70: events.append(("Çok kuvvetli rüzgâr hamlesi",float(g),"km/sa","Yüksek",t))
            elif g is not None and g>=50: events.append(("Kuvvetli rüzgâr hamlesi",float(g),"km/sa","Orta",t))
            if s is not None and s>=1: events.append(("Kar yağışı",float(s),"cm/saat","Orta",t))
            if te is not None and te<=0 and ((p is not None and p>=.5) or (s is not None and s>0)):
                events.append(("Don eşliğinde yağış / buzlanma",float(te),"°C","Yüksek",t))
            for e in events:
                if e[0] not in best or e[1]>best[e[0]][1]: best[e[0]]=e
        for typ,val,unit,level,stamp in best.values():
            out.append({"il":r["il"],"tip":typ,"deger":val,"birim":unit,"seviye":level,"zaman":stamp})
        for window,threshold,high in ((3,30,50),(6,50,80)):
            vals=[float(x) if x is not None else 0 for x in rain]
            if len(vals)>=window:
                sums=[sum(vals[i:i+window]) for i in range(len(vals)-window+1)]
                ix=max(range(len(sums)),key=lambda i:sums[i]); amount=sums[ix]
                if amount>=threshold:
                    out.append({"il":r["il"],"tip":f"Birikimli yoğun yağış ({window} saat)","deger":amount,
                                "birim":f"mm/{window} saat","seviye":"Yüksek" if amount>=high else "Orta",
                                "zaman":times[ix+window-1] if ix+window-1<len(times) else r["date"]})
        if r["precipitation_sum"] is not None and r["precipitation_sum"]>=50:
            out.append({"il":r["il"],"tip":"Yüksek günlük yağış toplamı","deger":float(r["precipitation_sum"]),
                        "birim":"mm/gün","seviye":"Yüksek","zaman":r["date"]+" 00:00"})
    return out

def verify_alerts(alerts):
    high=[a for a in alerts if a["seviye"]=="Yüksek"]
    if not high:return []
    cities=sorted({a["il"] for a in high}); model_data={m:{} for m in MODELS}
    for label,model in MODELS.items():
        for start in range(0,len(cities),15):
            batch=cities[start:start+15]; coords=[PROVINCES[x] for x in batch]
            p={"latitude":",".join(f"{x[0]:.4f}" for x in coords),"longitude":",".join(f"{x[1]:.4f}" for x in coords),
               "daily":",".join(DAILY),"forecast_days":3,"timezone":"Europe/Istanbul","wind_speed_unit":"kmh",
               "precipitation_unit":"mm","models":model}
            try:
                payload=get_json(API,p)
                if isinstance(payload,dict):payload=[payload]
                if len(payload)!=len(batch):continue
                for city,item in zip(batch,payload):
                    d=item.get("daily") or {}; dates=d.get("time") or []; model_data[label][city]={}
                    for i,day in enumerate(dates):
                        model_data[label][city][str(day)]={f:((d.get(f) or [])[i] if i<len(d.get(f) or []) else None) for f in DAILY}
            except Exception as e: LOG.warning("%s model doğrulaması alınamadı: %s",label,e)
    verified=[]
    for a in high:
        typ=a["tip"].lower()
        if "don" in typ or "buz" in typ: field,threshold,lower="temperature_2m_min",0,True
        elif "kar" in typ: field,threshold,lower="snowfall_sum",.1,False
        elif "rüzgâr" in typ or "rüzgar" in typ: field,threshold,lower="wind_gusts_10m_max",50,False
        elif "günlük yağış" in typ: field,threshold,lower="precipitation_sum",20,False
        else: continue
        day=str(a["zaman"])[:10]; comparable=[]; support=[]
        for label in MODELS:
            values=model_data[label].get(a["il"],{}).get(day,{})
            value=values.get(field) if values else None
            if value is None:continue
            comparable.append(label)
            if (value<=threshold if lower else value>=threshold):support.append(label)
        if len(comparable)>=2 and len(support)>=2:
            item=dict(a); item["model_support"]=support; verified.append(item)
    return verified

def font(size,bold=False):
    path="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    return ImageFont.truetype(path,size) if Path(path).exists() else ImageFont.load_default()

def wrap(draw,text,x,y,fnt,fill,width=900):
    words=str(text).split(); line=""
    for word in words:
        test=(line+" "+word).strip()
        if draw.textbbox((0,0),test,font=fnt)[2]>width:
            draw.text((x,y),line,font=fnt,fill=fill); y+=fnt.size+14; line=word
        else:line=test
    if line:draw.text((x,y),line,font=fnt,fill=fill); y+=fnt.size+14
    return y

def base():
    im=Image.new("RGB",(1080,1920),(7,25,48)); d=ImageDraw.Draw(im)
    d.rounded_rectangle((32,32,1048,1888),radius=40,outline=(38,120,154),width=3)
    d.text((76,70),"METEOSCOPE-TR",font=font(34,True),fill=(105,218,231))
    d.text((76,122),"TÜRKİYE METEOROLOJİ BÜLTENİ",font=font(22),fill=(190,220,235))
    return im,d

def footer(d,updated):
    d.line((76,1790,1004,1790),fill=(45,92,121),width=2)
    d.text((76,1810),f"Veri: Open-Meteo | Güncelleme: {updated}",font=font(19),fill=(169,198,215))
    d.text((76,1845),"İl merkezi tahminidir; yerel farklılıklar görülebilir.",font=font(18),fill=(142,176,196))

def save(im,path):
    path.parent.mkdir(parents=True,exist_ok=True); im.save(path,"JPEG",quality=91,optimize=True)
    if path.stat().st_size>7_500_000:raise RuntimeError("Story görseli 7.5 MB sınırını aştı")
    return path

def base_feed():
    im=Image.new("RGB",(1080,1350),(7,25,48)); d=ImageDraw.Draw(im)
    d.rounded_rectangle((28,28,1052,1322),radius=36,outline=(38,120,154),width=3)
    d.text((72,58),"METEOSCOPE-TR",font=font(32,True),fill=(105,218,231))
    d.text((72,106),"TÜRKİYE METEOROLOJİ BÜLTENİ",font=font(20),fill=(190,220,235))
    return im,d

def feed_footer(d,updated):
    d.line((72,1260,1008,1260),fill=(45,92,121),width=2)
    d.text((72,1274),f"Veri: Open-Meteo | Güncelleme: {updated}",font=font(16),fill=(169,198,215))
    d.text((72,1302),"İl merkezi tahminidir; yerel farklılıklar görülebilir.",font=font(15),fill=(142,176,196))

def daily_images(data,alerts):
    rows=data["rows"]; folder=MEDIA/data["date"].replace("-","")
    hot=max(rows,key=lambda r:r["temperature_2m_max"]); cold=min(rows,key=lambda r:r["temperature_2m_min"])
    wet=sorted(rows,key=lambda r:r.get("precipitation_sum") or 0,reverse=True)
    snow=sorted(rows,key=lambda r:r.get("snowfall_sum") or 0,reverse=True)
    wind=sorted(rows,key=lambda r:r.get("wind_gusts_10m_max") or 0,reverse=True)
    imgs=[]
    im,d=base_feed(); d.text((72,205),"BUGÜN TÜRKİYE'DE",font=font(48,True),fill="white")
    d.text((72,275),datetime.now(TZ).strftime("%d.%m.%Y"),font=font(30),fill=(105,219,231))
    d.rounded_rectangle((72,365,1008,650),radius=28,fill=(14,57,86),outline=(44,133,160),width=2)
    d.text((112,410),"81 İL MERKEZİ TARANDI",font=font(27,True),fill=(177,225,239))
    d.text((112,475),f"{cold['temperature_2m_min']:.0f}° — {hot['temperature_2m_max']:.0f}°C",font=font(62,True),fill="white")
    d.text((112,565),f"En düşük: {cold['il']} | En yüksek: {hot['il']}",font=font(22),fill=(196,224,235))
    d.text((72,720),"EN YÜKSEK YAĞIŞ TAHMİNİ",font=font(25,True),fill=(105,219,231))
    for i,r in enumerate(wet[:5]):
        y=780+i*70; d.text((100,y),r["il"],font=font(26,True),fill="white")
        d.text((760,y),f"{r['precipitation_sum'] or 0:.1f} mm",font=font(25),fill=(177,225,239))
    feed_footer(d,data["updated"]); imgs.append(save(im,folder/"slide-01.jpg"))

    im,d=base_feed(); d.text((72,205),"YAĞIŞ & KAR GÖRÜNÜMÜ",font=font(43,True),fill="white")
    d.text((72,315),"YAĞIŞ BEKLENTİSİ",font=font(25,True),fill=(105,219,231))
    y=380
    for r in wet[:7]:
        d.text((100,y),r["il"],font=font(25,True),fill="white")
        d.text((760,y),f"{(r['precipitation_sum'] or 0):.1f} mm",font=font(24),fill=(177,225,239)); y+=62
    y+=24; d.text((72,y),"KAR BEKLENTİSİ",font=font(25,True),fill=(105,219,231)); y+=58
    snowy=[r for r in snow if (r.get("snowfall_sum") or 0)>0]
    if snowy:
        for r in snowy[:4]:
            d.text((100,y),r["il"],font=font(24,True),fill="white")
            d.text((760,y),f"{r['snowfall_sum']:.1f} cm",font=font(23),fill=(177,225,239)); y+=54
    else:wrap(d,"İl merkezlerinde belirgin kar birikimi sinyali yok.",100,y,font(23),"white")
    feed_footer(d,data["updated"]); imgs.append(save(im,folder/"slide-02.jpg"))

    im,d=base_feed(); d.text((72,205),"SICAKLIK & RÜZGÂR",font=font(47,True),fill="white")
    y=330; d.text((72,y),"EN YÜKSEK SICAKLIKLAR",font=font(25,True),fill=(255,183,120)); y+=62
    for r in sorted(rows,key=lambda x:x["temperature_2m_max"],reverse=True)[:6]:
        d.text((100,y),r["il"],font=font(24,True),fill="white")
        d.text((760,y),f"{r['temperature_2m_max']:.0f}°C",font=font(24),fill=(255,208,169)); y+=58
    y+=30; d.text((72,y),"KUVVETLİ RÜZGÂR HAMLELERİ",font=font(24,True),fill=(105,219,231)); y+=58
    for r in wind[:5]:
        d.text((100,y),r["il"],font=font(23,True),fill="white")
        d.text((760,y),f"{(r['wind_gusts_10m_max'] or 0):.0f} km/sa",font=font(22),fill=(177,225,239)); y+=52
    feed_footer(d,data["updated"]); imgs.append(save(im,folder/"slide-03.jpg"))

    im,d=base_feed(); d.text((72,205),"ERKEN UYARI TARAMASI",font=font(42,True),fill="white")
    d.text((72,270),"En az iki modelin desteklediği kritik sinyaller",font=font(21),fill=(105,219,231))
    if alerts:
        y=350
        for a in alerts[:4]:
            d.rounded_rectangle((72,y,1008,y+175),radius=22,fill=(73,37,42),outline=(218,106,94),width=2)
            d.text((100,y+22),f"{a['il']} · {a['tip']}",font=font(21,True),fill=(255,226,218))
            d.text((100,y+75),f"{a['deger']:.1f} {a['birim']} | {str(a['zaman'])[:16]}",font=font(19),fill="white")
            d.text((100,y+120),f"Model desteği: {len(a['model_support'])}/3",font=font(18),fill=(255,191,171)); y+=190
    else:wrap(d,"Bu taramada en az iki bağımsız tahmin modelinin desteklediği kritik eşik sinyali tespit edilmedi.",82,420,font(27),(232,248,245))
    wrap(d,"Bu içerik MeteoScope-TR model analizidir; MGM tarafından yayımlanmış resmî uyarı değildir.",82,1120,font(18),(184,208,220),900)
    feed_footer(d,data["updated"]); imgs.append(save(im,folder/"slide-04.jpg"))
    return imgs

def critical_image(alerts,data):
    folder=MEDIA/data["date"].replace("-",""); im,d=base()
    d.text((76,250),"KRİTİK HAVA RİSKİ",font=font(51,True),fill="white")
    d.text((76,330),datetime.now(TZ).strftime("%d.%m.%Y %H:%M"),font=font(28),fill=(105,219,231))
    y=450
    for a in alerts[:5]:
        d.rounded_rectangle((76,y,1004,y+220),radius=25,fill=(77,35,42),outline=(230,106,93),width=2)
        d.text((110,y+28),a["il"],font=font(34,True),fill="white")
        wrap(d,a["tip"],110,y+82,font(26,True),(255,220,210),830)
        d.text((110,y+157),f"{a['deger']:.1f} {a['birim']} | {str(a['zaman'])[:16]}",font=font(21),fill="white")
        d.text((780,y+157),f"{len(a['model_support'])}/3 model",font=font(18,True),fill=(255,190,171)); y+=245
    wrap(d,"MeteoScope-TR model analizi. MGM resmî uyarısı değildir. Yerel koşulları ve resmî duyuruları takip edin.",82,1600,font(22),(190,215,226))
    footer(d,data["updated"])
    return save(im,folder/f"critical-{datetime.now(TZ).strftime('%H%M')}.jpg")

def load_state():
    if not STATE.exists():return {"published":{},"unknown":{}}
    try:
        s=json.loads(STATE.read_text(encoding="utf-8"))
        if not isinstance(s,dict):raise ValueError("state formatı hatalı")
        s.setdefault("published",{});s.setdefault("unknown",{});return s
    except Exception as e:raise RuntimeError(f"Yayın kayıt dosyası okunamadı; paylaşım durduruldu: {e}")

def commit(paths,message):
    # İçerik üretim modunda ana dala commit/push yapılmaz; Streamlit dağıtımı tetiklenmez.
    if GENERATION_ONLY:return
    if os.getenv("GITHUB_ACTIONS")!="true":return
    subprocess.run(["git","config","user.name","github-actions[bot]"],check=True)
    subprocess.run(["git","config","user.email","41898282+github-actions[bot]@users.noreply.github.com"],check=True)
    subprocess.run(["git","add",*paths],cwd=ROOT,check=True)
    if subprocess.run(["git","diff","--cached","--quiet"],cwd=ROOT).returncode==0:return
    subprocess.run(["git","commit","-m",message],cwd=ROOT,check=True)
    subprocess.run(["git","push","origin",f"HEAD:{BRANCH}"],cwd=ROOT,check=True)

def publish(path,key,state):
    if GENERATION_ONLY:
        note=("METEOSCOPE-TR | INSTAGRAM STORY HAZIR\n\n"
              "Bu görsel otomatik hazırlanmıştır. Instagram hesabına yükleme ve paylaşım kullanıcı tarafından yapılacaktır.\n")
        path.with_suffix(".story.txt").write_text(note,encoding="utf-8")
        LOG.info("Story görseli hazırlandı; otomatik paylaşım kapalı: %s",path.name)
        return False
    if not IG_ID or not TOKEN:
        LOG.warning("IG_USER_ID / IG_ACCESS_TOKEN secret eksik; gerçek paylaşım yapılmadı.")
        return False
    if key in state["published"] or key in state["unknown"]:
        LOG.info("Tekrar paylaşım engellendi: %s",key);return False
    url=f"https://raw.githubusercontent.com/{REPO}/{BRANCH}/{path.relative_to(ROOT).as_posix()}"
    probe=None
    for attempt in range(5):
        probe=requests.get(url,timeout=25)
        if probe.status_code==200 and probe.headers.get("Content-Type","").lower().startswith("image/"):
            break
        if attempt<4:time.sleep(3)
    if probe is None or probe.status_code!=200 or not probe.headers.get("Content-Type","").lower().startswith("image/"):
        raise RuntimeError(f"Story görsel URL kontrolü başarısız: HTTP {probe.status_code if probe else 'yanıt yok'}")
    state["published"][key]={"status":"preparing","at":datetime.now(TZ).isoformat()}
    STATE.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding="utf-8");commit(["instagram_state.json"],"Instagram yayın hazırlığı")
    container=None
    try:
        r=requests.post(f"{GRAPH}/{IG_ID}/media",data={"image_url":url,"media_type":"STORIES","access_token":TOKEN},timeout=45)
        data=r.json()
        if r.status_code>=400 or not data.get("id"):
            state["published"].pop(key,None);STATE.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding="utf-8")
            commit(["instagram_state.json"],"Instagram medya oluşturma hatası");raise RuntimeError(f"Meta medya hatası: {data}")
        container=data["id"]
        status={}
        for attempt in range(10):
            check=requests.get(f"{GRAPH}/{container}",params={"fields":"status_code","access_token":TOKEN},timeout=30)
            status=check.json()
            if check.status_code>=400 or status.get("status_code") in ("ERROR","EXPIRED"):
                state["published"].pop(key,None);STATE.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding="utf-8")
                commit(["instagram_state.json"],"Instagram konteyner hatası");raise RuntimeError(f"Meta konteyner hatası: {status}")
            if status.get("status_code")=="FINISHED":
                break
            time.sleep(3)
        else:
            state["published"].pop(key,None);STATE.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding="utf-8")
            commit(["instagram_state.json"],"Instagram konteyner zaman aşımı");raise RuntimeError(f"Meta konteyneri zamanında hazır olmadı: {status}")
        r=requests.post(f"{GRAPH}/{IG_ID}/media_publish",data={"creation_id":container,"access_token":TOKEN},timeout=60)
        data=r.json()
        if r.status_code>=400 or not data.get("id"):
            state["published"].pop(key,None);STATE.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding="utf-8")
            commit(["instagram_state.json"],"Instagram yayın başarısız");raise RuntimeError(f"Meta yayın hatası: {data}")
        state["published"][key]={"status":"published","media_id":data["id"],"at":datetime.now(TZ).isoformat()}
        STATE.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding="utf-8");commit(["instagram_state.json"],"Instagram Story yayın kaydı")
        LOG.info("Story yayımlandı: %s",key);return True
    except requests.RequestException as e:
        if container:
            state["published"].pop(key,None);state["unknown"][key]={"container":container,"reason":str(e)[:200],"at":datetime.now(TZ).isoformat()}
            STATE.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding="utf-8");commit(["instagram_state.json"],"Belirsiz Instagram sonucu - tekrar kilidi")
        raise

def wait_container(container):
    status={}
    for attempt in range(12):
        check=requests.get(f"{GRAPH}/{container}",params={"fields":"status_code","access_token":TOKEN},timeout=30)
        status=check.json()
        if check.status_code>=400 or status.get("status_code") in ("ERROR","EXPIRED"):
            raise RuntimeError(f"Meta konteyner hatası: {status}")
        if status.get("status_code")=="FINISHED":return
        time.sleep(5)
    raise RuntimeError(f"Meta konteyneri zamanında hazır olmadı: {status}")

def publish_carousel(paths,key,state,caption):
    if GENERATION_ONLY:
        folder=paths[0].parent
        lines=["METEOSCOPE-TR | INSTAGRAM GÖNDERİSİ HAZIR","",caption,"","Görseller:"]
        lines.extend(f"- {p.name}" for p in paths)
        (folder/"daily-caption.txt").write_text("\n".join(lines)+"\n",encoding="utf-8")
        LOG.info("Günlük carousel ve açıklaması hazırlandı; otomatik paylaşım kapalı.")
        return False
    if not IG_ID or not TOKEN:
        LOG.warning("IG_USER_ID / IG_ACCESS_TOKEN secret eksik; carousel yayınlanmadı.")
        return False
    if key in state["published"] or key in state["unknown"]:
        LOG.info("Tekrar paylaşım engellendi: %s",key);return False
    urls=[]
    for path in paths:
        url=f"https://raw.githubusercontent.com/{REPO}/{BRANCH}/{path.relative_to(ROOT).as_posix()}"
        probe=None
        for attempt in range(5):
            probe=requests.get(url,timeout=25)
            if probe.status_code==200 and probe.headers.get("Content-Type","").lower().startswith("image/"):break
            if attempt<4:time.sleep(3)
        if probe is None or probe.status_code!=200 or not probe.headers.get("Content-Type","").lower().startswith("image/"):
            raise RuntimeError(f"Carousel görsel URL kontrolü başarısız: {path.name}")
        urls.append(url)
    state["published"][key]={"status":"preparing","at":datetime.now(TZ).isoformat()}
    STATE.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding="utf-8");commit(["instagram_state.json"],"Instagram carousel hazırlığı")
    containers=[]
    try:
        for url in urls:
            r=requests.post(f"{GRAPH}/{IG_ID}/media",data={"image_url":url,"is_carousel_item":"true","access_token":TOKEN},timeout=45)
            data=r.json()
            if r.status_code>=400 or not data.get("id"):raise RuntimeError(f"Carousel alt görsel hatası: {data}")
            containers.append(data["id"])
        for container in containers:wait_container(container)
        r=requests.post(f"{GRAPH}/{IG_ID}/media",data={"media_type":"CAROUSEL","children":",".join(containers),
            "caption":caption,"access_token":TOKEN},timeout=45)
        data=r.json()
        if r.status_code>=400 or not data.get("id"):raise RuntimeError(f"Carousel ana konteyner hatası: {data}")
        parent=data["id"];wait_container(parent)
        r=requests.post(f"{GRAPH}/{IG_ID}/media_publish",data={"creation_id":parent,"access_token":TOKEN},timeout=60)
        data=r.json()
        if r.status_code>=400 or not data.get("id"):raise RuntimeError(f"Carousel yayın hatası: {data}")
        state["published"][key]={"status":"published","media_id":data["id"],"at":datetime.now(TZ).isoformat()}
        STATE.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding="utf-8");commit(["instagram_state.json"],"Instagram günlük gönderi yayın kaydı")
        LOG.info("Günlük kaydırmalı gönderi yayımlandı: %s",data["id"]);return True
    except requests.RequestException as e:
        state["published"].pop(key,None)
        state["unknown"][key]={"reason":str(e)[:200],"at":datetime.now(TZ).isoformat()}
        STATE.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding="utf-8");commit(["instagram_state.json"],"Belirsiz carousel yayın sonucu - tekrar kilidi")
        raise
    except Exception:
        state["published"].pop(key,None)
        STATE.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding="utf-8");commit(["instagram_state.json"],"Carousel yayın hatası")
        raise

def publish_feed_image(path,key,state,caption):
    if GENERATION_ONLY:
        path.with_suffix(".caption.txt").write_text(
            "METEOSCOPE-TR | INSTAGRAM GÖNDERİSİ HAZIR\n\n"+caption+"\n\nOtomatik paylaşım kapalıdır; Instagram yüklemesi kullanıcı tarafından yapılır.\n",
            encoding="utf-8")
        LOG.info("Rota gönderisi görseli ve açıklaması hazırlandı: %s",path.name)
        return False
    if not IG_ID or not TOKEN:
        LOG.warning("Instagram kimlik bilgileri eksik; gönderi yayımlanmadı.")
        return False
    if key in state["published"] or key in state["unknown"]:return False
    url=f"https://raw.githubusercontent.com/{REPO}/{BRANCH}/{path.relative_to(ROOT).as_posix()}"
    probe=None
    for attempt in range(5):
        probe=requests.get(url,timeout=25)
        if probe.status_code==200 and probe.headers.get("Content-Type","").lower().startswith("image/"):break
        if attempt<4:time.sleep(3)
    if probe is None or probe.status_code!=200 or not probe.headers.get("Content-Type","").lower().startswith("image/"):
        raise RuntimeError(f"Güzergâh gönderisi görseli erişilemiyor: {path.name}")
    state["published"][key]={"status":"preparing","at":datetime.now(TZ).isoformat()}
    STATE.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding="utf-8");commit(["instagram_state.json"],"Güzergâh gönderisi hazırlığı")
    try:
        r=requests.post(f"{GRAPH}/{IG_ID}/media",data={"image_url":url,"caption":caption,"access_token":TOKEN},timeout=45)
        payload=r.json()
        if r.status_code>=400 or not payload.get("id"):raise RuntimeError(f"Güzergâh gönderi konteyner hatası: {payload}")
        container=payload["id"];wait_container(container)
        r=requests.post(f"{GRAPH}/{IG_ID}/media_publish",data={"creation_id":container,"access_token":TOKEN},timeout=60)
        payload=r.json()
        if r.status_code>=400 or not payload.get("id"):raise RuntimeError(f"Güzergâh gönderisi yayımlanamadı: {payload}")
        state["published"][key]={"status":"published","media_id":payload["id"],"at":datetime.now(TZ).isoformat()}
        STATE.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding="utf-8");commit(["instagram_state.json"],"Güzergâh gönderisi yayın kaydı")
        return True
    except requests.RequestException as e:
        state["published"].pop(key,None);state["unknown"][key]={"reason":str(e)[:200],"at":datetime.now(TZ).isoformat()}
        STATE.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding="utf-8");commit(["instagram_state.json"],"Belirsiz güzergâh gönderisi sonucu")
        raise
    except Exception:
        state["published"].pop(key,None);STATE.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding="utf-8")
        commit(["instagram_state.json"],"Güzergâh gönderisi hatası");raise

def publish_route_post_and_story(path,event_key,state,caption):
    if GENERATION_ONLY:
        path.with_suffix(".caption.txt").write_text(
            "METEOSCOPE-TR | ROTA GÖNDERİSİ + STORY HAZIR\n\n"+caption+
            "\n\nAynı görseli gönderi ve Story olarak kullanabilirsiniz. Otomatik paylaşım kapalıdır.\n",
            encoding="utf-8")
        LOG.info("Rota gönderisi ve Story içeriği hazırlandı: %s",path.name)
        return False
    # First publish the route warning as a feed post. Only after success, publish its Story version.
    post_key="route-post:"+event_key
    story_key="route-story:"+event_key
    if post_key not in state["published"]:
        feed_ok=publish_feed_image(path,post_key,state,caption)
        if not feed_ok and post_key not in state["published"]:return False
    if story_key not in state["published"]:
        story_ok=publish(path,story_key,state)
        if not story_ok:LOG.error("Güzergâh gönderisi yayımlandı ancak Story paylaşımı tamamlanmadı: %s",event_key)
    return True

def route_image(route,risks,data):
    folder=MEDIA/data["date"].replace("-","")
    im,d=base_feed()
    d.text((72,205),"GÜZERGÂH HAVA UYARISI",font=font(39,True),fill=(255,220,210))
    d.text((72,275),route["origin"]+" → "+route["destination"],font=font(24,True),fill="white")
    d.text((72,330),f"{route['mode']} | {data['date']}",font=font(21),fill=(105,219,231))
    y=410
    for risk in risks[:4]:
        d.rounded_rectangle((72,y,1008,y+175),radius=22,fill=(73,37,42),outline=(218,106,94),width=2)
        d.text((100,y+22),risk["point"],font=font(20,True),fill=(255,226,218))
        wrap(d,risk["description"],100,y+65,font(20),"white",850)
        d.text((100,y+128),risk["time"],font=font(18),fill=(255,191,171));y+=190
    wrap(d,"Rota koridoru boyunca örneklenen hava tahminidir. Yolculuk öncesinde güncel koşulları yeniden kontrol edin.",82,1120,font(18),(184,208,220),900)
    feed_footer(d,data["updated"])
    return save(im,folder/f"route-{route['id']}-{data['date']}.jpg")

# İlk aşama: Türkiye ana karayolu koridorları. Şehir merkezleri arasındaki
# bağlantılar OSRM/OSM gerçek yol geometrisiyle alınır; düz çizgi üretilmez.
MAIN_ROAD_CORRIDORS = [
    {"id":"marmara-ankara","name":"Marmara–Ankara ana koridoru","cities":["İstanbul","Kocaeli","Sakarya","Düzce","Bolu","Ankara"]},
    {"id":"istanbul-izmir","name":"İstanbul–İzmir otoyol koridoru","cities":["İstanbul","Kocaeli","Yalova","Bursa","Balıkesir","Manisa","İzmir"]},
    {"id":"istanbul-samsun","name":"İstanbul–Samsun Karadeniz koridoru","cities":["İstanbul","Sakarya","Düzce","Bolu","Çankırı","Kastamonu","Sinop","Samsun"]},
    {"id":"ankara-mersin","name":"Ankara–Adana–Mersin güney koridoru","cities":["Ankara","Aksaray","Pozantı","Adana","Mersin"]},
    {"id":"ankara-antalya","name":"Ankara–Konya–Antalya koridoru","cities":["Ankara","Konya","Seydişehir","Akseki","Antalya"]},
    {"id":"ege-akdeniz","name":"İzmir–Aydın–Denizli–Antalya koridoru","cities":["İzmir","Aydın","Denizli","Acıpayam","Antalya"]},
    {"id":"ankara-erzurum","name":"Ankara–Sivas–Erzurum doğu koridoru","cities":["Ankara","Kırıkkale","Yozgat","Sivas","Erzincan","Erzurum"]},
    {"id":"guneydogu","name":"Adana–Gaziantep–Şanlıurfa–Diyarbakır koridoru","cities":["Adana","Osmaniye","Gaziantep","Şanlıurfa","Diyarbakır"]},
]
ROUTE_MODELS = {"ECMWF IFS":"ecmwf_ifs025","GFS":"ncep_gfs_seamless"}
ROUTE_DAILY_FIELDS = ["temperature_2m_min","precipitation_sum","snowfall_sum","wind_gusts_10m_max"]

# Ana koridorlardaki önemli ilçe/geçit ara noktaları (WGS84).
ROAD_WAYPOINTS = {
    "Pozantı": (37.4267, 34.8714),
    "Seydişehir": (37.4193, 31.8453),
    "Akseki": (37.0486, 31.7908),
    "Acıpayam": (37.4230, 29.3494),
}

def _route_geometry(corridor):
    coords=[]
    for city in corridor["cities"]:
        point=PROVINCES.get(city) or ROAD_WAYPOINTS.get(city)
        if point is None:
            raise GateError(f"{corridor['name']}: ara nokta koordinatı eksik ({city}).")
        coords.append(point)
    if len(coords)<2:
        raise GateError(f"{corridor['name']}: yeterli yol noktası yok.")
    path=";".join(f"{lon:.5f},{lat:.5f}" for lat,lon in coords)
    response=requests.get(
        f"https://router.project-osrm.org/route/v1/driving/{path}",
        params={"overview":"full","geometries":"geojson","steps":"false"},
        headers={"User-Agent":"MeteoScope-TR national road weather monitor"},
        timeout=35,
    )
    response.raise_for_status()
    payload=response.json()
    if payload.get("code")!="Ok" or not payload.get("routes"):
        raise GateError(f"{corridor['name']}: gerçek karayolu geometrisi alınamadı.")
    points=payload["routes"][0].get("geometry",{}).get("coordinates",[])
    if len(points)<2:
        raise GateError(f"{corridor['name']}: yol geometrisi eksik.")
    return [(float(p[1]),float(p[0])) for p in points]

def _sample_road(points,count=5):
    # Yol çizgisi üzerinde yaklaşık eşit aralıklı örnekler.
    lengths=[]
    for i in range(len(points)-1):
        lat1,lon1=points[i];lat2,lon2=points[i+1]
        mean_lat=math.radians((lat1+lat2)/2)
        lengths.append(math.hypot(lat2-lat1,(lon2-lon1)*math.cos(mean_lat)))
    total=sum(lengths)
    if total<=0:raise GateError("Karayolu örnekleme geometrisi geçersiz.")
    sampled=[]
    for j in range(count):
        target=total*j/(count-1);walk=0.0;chosen=points[-1]
        for i,seg in enumerate(lengths):
            if walk+seg>=target or i==len(lengths)-1:
                ratio=0.0 if seg<=0 else max(0.0,min(1.0,(target-walk)/seg))
                a,b=points[i],points[i+1]
                chosen=(a[0]+(b[0]-a[0])*ratio,a[1]+(b[1]-a[1])*ratio)
                break
            walk+=seg
        sampled.append(chosen)
    return sampled

def _route_model_batch(points,model):
    payloads=[]
    for offset in range(0,len(points),8):
        batch=points[offset:offset+8]
        params={
            "latitude":",".join(f"{p[0]:.4f}" for p in batch),
            "longitude":",".join(f"{p[1]:.4f}" for p in batch),
            "daily":",".join(ROUTE_DAILY_FIELDS),
            "forecast_days":3,"timezone":"Europe/Istanbul",
            "wind_speed_unit":"kmh","precipitation_unit":"mm","models":model,
        }
        result=get_json(API,params)
        if isinstance(result,dict):result=[result]
        if not isinstance(result,list) or len(result)!=len(batch):
            raise GateError(f"{model}: karayolu tahmin noktaları eksik döndü.")
        payloads.extend(result)
    return payloads

def _route_point_events(model_payloads,dates):
    results={}
    for index,item in enumerate(model_payloads):
        daily=item.get("daily") or {}
        times=daily.get("time") or []
        for day in dates:
            if day not in times:continue
            i=times.index(day)
            def value(field):
                values=daily.get(field) or []
                return values[i] if i<len(values) else None
            temp=value("temperature_2m_min")
            rain=value("precipitation_sum")
            snow=value("snowfall_sum")
            gust=value("wind_gusts_10m_max")
            events=[]
            if temp is not None and temp<=0 and ((rain is not None and rain>=1) or (snow is not None and snow>0)):
                events.append(("Don/buzlanma ihtimali",float(temp),"°C",True))
            if snow is not None and snow>=1:
                events.append(("Kar yağışı",float(snow),"cm/gün",snow>=5))
            if rain is not None and rain>=20:
                events.append(("Yoğun yağış",float(rain),"mm/gün",rain>=50))
            if gust is not None and gust>=50:
                events.append(("Kuvvetli rüzgâr hamlesi",float(gust),"km/sa",gust>=80))
            results.setdefault((index,day),{})[model]=events
    return results

def _nearest_province(point):
    lat,lon=point
    best_name=None;best_distance=float("inf")
    for name,(plat,plon) in PROVINCES.items():
        mean_lat=math.radians((lat+plat)/2)
        distance=math.hypot(lat-plat,(lon-plon)*math.cos(mean_lat))
        if distance<best_distance:
            best_name=name;best_distance=distance
    return best_name or "yakın çevre"

def monitor_national_corridors(data,state):
    """Ana karayolu ağını tarar; özel rota listesi bu aşamada kullanılmaz."""
    LOG.info("Türkiye ana karayolu koridorları taraması başlıyor (%d koridor).",len(MAIN_ROAD_CORRIDORS))
    built=[];all_points=[]
    for corridor in MAIN_ROAD_CORRIDORS:
        try:
            geometry=_route_geometry(corridor)
            samples=_sample_road(geometry,5)
            built.append((corridor,samples))
            all_points.extend(samples)
            LOG.info("%s: gerçek yol geometrisi ve %d örnek nokta hazır.",corridor["name"],len(samples))
        except Exception as exc:
            LOG.warning("%s atlandı; yol geometrisi doğrulanamadı: %s",corridor["name"],exc)
    if not built:
        LOG.error("Ana karayolu koridorlarından hiçbiri doğrulanamadı; risk yok sonucu üretilmedi.")
        return
    model_payloads={}
    for label,model in ROUTE_MODELS.items():
        try:
            model_payloads[label]=_route_model_batch(all_points,model)
        except Exception as exc:
            LOG.warning("%s koridor tahmini alınamadı: %s",label,exc)
    if len(model_payloads)<2:
        LOG.error("En az iki bağımsız model verisi alınamadı; ulusal rota uyarısı yayımlanmayacak.")
        return
    dates=sorted(set((model_payloads[next(iter(model_payloads))][0].get("daily") or {}).get("time") or []))
    if not dates:
        LOG.error("Ana karayolu tahmin tarihleri eksik; paylaşım yapılmadı.")
        return
    by_model={}
    for label,payloads in model_payloads.items():
        by_model[label]=_route_point_events(payloads,dates)
    offset=0
    for corridor,samples in built:
        point_events=[]
        for local_index,point in enumerate(samples):
            global_index=offset+local_index
            point_events.append((global_index,point))
        offset+=len(samples)
        for day in dates:
            risk_points=[]
            for global_index,point in point_events:
                model_events=[by_model[label].get((global_index,day),[]) for label in model_payloads]
                if len(model_events)<2:continue
                common=[]
                for event_name,value,unit,severe in model_events[0]:
                    support=[]
                    for label in model_payloads:
                        candidates=by_model[label].get((global_index,day),[])
                        if any(x[0]==event_name for x in candidates):support.append(label)
                    if len(support)>=2:
                        values=[x[1] for events in model_events for x in events if x[0]==event_name]
                        severe_flag=any(x[3] for events in model_events for x in events if x[0]==event_name)
                        common.append((event_name,max(values),unit,severe_flag))
                if common:
                    descriptions="; ".join(f"{name}: {val:.1f} {unit}" for name,val,unit,_ in common)
                    nearby=_nearest_province(point)
                    risk_points.append({
                        "point":f"{nearby} çevresi · yol kesimi {len(risk_points)+1}",
                        "description":descriptions,
                        "time":day,
                        "severe":any(x[3] for x in common),
                    })
            # Tek bir sıradan örnek nokta gürültüsünü paylaşma; en az iki kesim
            # desteklemeli. Çok şiddetli, iki modelce doğrulanmış olay tek noktada yeterli.
            if len(risk_points)<2 and not any(x["severe"] for x in risk_points):
                continue
            event_key=f"national-road:{corridor['id']}:{day}"
            post_key="route-post:"+event_key
            story_key="route-story:"+event_key
            if post_key in state["published"] or post_key in state["unknown"]:
                if story_key in state["published"]:continue
                # Feed gönderisi varsa yalnızca eksik Story adımı yeniden denenir.
            if story_key in state["published"] and post_key in state["published"]:continue
            route={"id":corridor["id"],"origin":corridor["cities"][0],
                   "destination":corridor["cities"][-1],"mode":"Ana karayolu koridoru"}
            postdata={"date":day,"updated":data["updated"]}
            path=route_image(route,risk_points,postdata)
            commit([str(path.relative_to(ROOT))],"MeteoScope ulusal karayolu uyarı görseli")
            caption=(f"⚠️ TÜRKİYE ANA KARAYOLU HAVA UYARISI\n{corridor['name']}\nTarih: {day}\n\n"+
                "\n".join(f"• {x['point']}: {x['description']}" for x in risk_points[:4])+
                "\n\nUyarı, koridor üzerindeki örnek yol noktalarında en az iki modelin ortak sinyaline dayanır. "
                "Bu bir yol kapanma/ trafik bildirimi değildir; yolculuk öncesi güncel koşulları kontrol edin.\n"
                "#MeteoScopeTR #YolHavaDurumu #Meteoroloji")
            publish_route_post_and_story(path,event_key,state,caption)
    LOG.info("Türkiye ana karayolu koridor taraması tamamlandı.")

def main():
    now=datetime.now(TZ);daily_due=(now.hour==7 and now.minute<20) or os.getenv("GITHUB_EVENT_NAME")=="workflow_dispatch"
    if not GENERATION_ONLY:
        raise RuntimeError("Bu depo sürümünde otomatik Instagram yayını güvenlik gereği kapalıdır. GENERATION_ONLY=true olmalıdır.")
    LOG.info("Worker başladı: %s",now.isoformat())
    data=fetch_national();alerts=scan_alerts(data);verified=verify_alerts(alerts)
    LOG.info("81/81 il hazır; olay=%d, çoklu model desteği=%d",len(alerts),len(verified))
    state=load_state()
    if daily_due:
        imgs=daily_images(data,verified);commit([str(p.relative_to(ROOT)) for p in imgs],"MeteoScope günlük Instagram gönderi görselleri")
        caption=(f"🇹🇷 TÜRKİYE HAVA DURUMU | {datetime.now(TZ).strftime('%d.%m.%Y')}\n\n"
                 "81 il merkezinin günlük meteorolojik görünümü: sıcaklık, yağış, kar, rüzgâr ve erken uyarı analizi.\n\n"
                 "Kaydırarak tüm sayfaları inceleyin. Veriler model tahminidir; resmî MGM uyarısı yerine geçmez.\n\n"
                 "#MeteoScopeTR #HavaDurumu #Meteoroloji #Türkiye")
        carousel_key=f"daily:{data['date']}:carousel"
        story_key=f"daily-story:{data['date']}"
        publish_carousel(imgs,carousel_key,state,caption)
        if GENERATION_ONLY:
            (imgs[0].with_suffix(".story.txt")).write_text(
                "METEOSCOPE-TR | GÜNLÜK ÖZET STORY\n\n"
                "Günlük dört sayfalık gönderinin ilk sayfası Story olarak da kullanılabilir.\n"
                "Otomatik paylaşım kapalıdır; Instagram yüklemesi kullanıcı tarafından yapılır.\n",
                encoding="utf-8")
            state["published"][carousel_key]={"status":"prepared","at":datetime.now(TZ).isoformat()}
            state["published"][story_key]={"status":"prepared","at":datetime.now(TZ).isoformat()}
        elif carousel_key in state["published"] and story_key not in state["published"] and story_key not in state["unknown"]:
            publish(imgs[0],story_key,state)
    new=[]
    for a in verified:
        eid=hashlib.sha256((a["il"]+"|"+a["tip"]+"|"+str(a["zaman"])[:10]).encode()).hexdigest()[:20]
        key="alert:"+eid
        if key not in state["published"] and key not in state["unknown"]:new.append((key,a))
    if new:
        path=critical_image([x[1] for x in new[:4]],data);commit([str(path.relative_to(ROOT))],"MeteoScope kritik uyarı görseli")
        key="critical:"+hashlib.sha256("|".join(x[0] for x in new[:4]).encode()).hexdigest()[:20]
        if GENERATION_ONLY or publish(path,key,state):
            for event,_ in new[:4]:state["published"][event]={"status":"prepared","at":datetime.now(TZ).isoformat()}
            state["published"][key]={"status":"prepared","at":datetime.now(TZ).isoformat()}
            STATE.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding="utf-8");commit(["instagram_state.json"],"Kritik olay tekilleştirme")
    else:LOG.info("Yeni doğrulanmış kritik olay yok.")
    monitor_national_corridors(data,state)
    state["last_run"]=datetime.now(TZ).isoformat();STATE.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding="utf-8")
    commit(["instagram_state.json"],"Instagram otomasyon çalışma kaydı")
    LOG.info("Tamamlandı.")

if __name__=="__main__":
    try:main()
    except Exception:
        LOG.exception("Veri/yayın güvenlik kontrolü nedeniyle durduruldu.");sys.exit(1)
