#!/usr/bin/env python3
"""Independent MeteoScope-TR Instagram Stories worker."""
import hashlib, json, logging, os, subprocess, sys, time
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
    if os.getenv("GITHUB_ACTIONS")!="true":return
    subprocess.run(["git","config","user.name","github-actions[bot]"],check=True)
    subprocess.run(["git","config","user.email","41898282+github-actions[bot]@users.noreply.github.com"],check=True)
    subprocess.run(["git","add",*paths],cwd=ROOT,check=True)
    if subprocess.run(["git","diff","--cached","--quiet"],cwd=ROOT).returncode==0:return
    subprocess.run(["git","commit","-m",message],cwd=ROOT,check=True)
    subprocess.run(["git","push","origin",f"HEAD:{BRANCH}"],cwd=ROOT,check=True)

def publish(path,key,state):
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

def monitor_routes(data,state):
    cfg=json.loads((ROOT/"instagram_routes.json").read_text(encoding="utf-8"))
    routes=cfg.get("routes",[])
    if not routes:
        LOG.info("İzlenecek güzergâh tanımlanmamış; rota yayını beklemede.")
        return
    headers={"User-Agent":"MeteoScope-TR weather route monitor"}
    for route in routes:
        if not route.get("enabled",True):continue
        rid=str(route.get("id","")).strip()
        origin=str(route.get("origin","")).strip();destination=str(route.get("destination","")).strip()
        mode=str(route.get("mode","Özel araç")).strip()
        if not rid or not origin or not destination:raise GateError("Rota kaydında id, origin ve destination alanları zorunludur.")
        if mode not in ("Özel araç","Otobüs"):
            LOG.warning("%s: şu an otomatik yol geometrisi yalnızca karayolu rotalarında etkin.",rid);continue
        def geocode(q):
            r=requests.get("https://nominatim.openstreetmap.org/search",params={"q":q,"format":"jsonv2","limit":1,"countrycodes":"tr"},headers=headers,timeout=25)
            r.raise_for_status();items=r.json()
            if not items:raise GateError(f"Rota konumu bulunamadı: {q}")
            return float(items[0]["lat"]),float(items[0]["lon"])
        lat1,lon1=geocode(origin);time.sleep(1.1);lat2,lon2=geocode(destination)
        r=requests.get(f"https://router.project-osrm.org/route/v1/driving/{lon1},{lat1};{lon2},{lat2}",
            params={"overview":"full","geometries":"geojson"},headers=headers,timeout=30)
        r.raise_for_status();payload=r.json()
        if payload.get("code")!="Ok" or not payload.get("routes"):raise GateError(f"{rid}: karayolu güzergâhı bulunamadı.")
        coords=payload["routes"][0]["geometry"]["coordinates"]
        # Uniformly sample points along the returned road geometry.
        coords=[(float(x[1]),float(x[0])) for x in coords]
        lengths=[((coords[i+1][0]-coords[i][0])**2+(coords[i+1][1]-coords[i][1])**2)**.5 for i in range(len(coords)-1)]
        total=sum(lengths)
        if total<=0:raise GateError(f"{rid}: rota geometrisi geçersiz.")
        count=max(5,min(9,int(payload["routes"][0].get("distance",0)/1000/150)+2))
        points=[]
        for j in range(count):
            target=total*j/(count-1);walk=0;chosen=coords[-1]
            for i,seg in enumerate(lengths):
                if walk+seg>=target or i==len(lengths)-1:
                    ratio=0 if seg==0 else (target-walk)/seg
                    chosen=(coords[i][0]+(coords[i+1][0]-coords[i][0])*ratio,coords[i][1]+(coords[i+1][1]-coords[i][1])*ratio);break
                walk+=seg
            points.append(chosen)
        params={"latitude":",".join(f"{p[0]:.4f}" for p in points),"longitude":",".join(f"{p[1]:.4f}" for p in points),
            "hourly":"temperature_2m,precipitation,snowfall,wind_gusts_10m,visibility","forecast_days":7,
            "timezone":"Europe/Istanbul","wind_speed_unit":"kmh","precipitation_unit":"mm"}
        forecasts=get_json(API,params)
        if isinstance(forecasts,dict):forecasts=[forecasts]
        if len(forecasts)!=len(points):raise GateError(f"{rid}: rota tahmin noktaları eksik.")
        daily_risks={}
        for idx,item in enumerate(forecasts,1):
            hourly=item.get("hourly") or {};times=hourly.get("time") or []
            if not times:raise GateError(f"{rid}: saatlik tahmin verisi eksik.")
            for day in sorted({str(t)[:10] for t in times}):
                ix=[k for k,t in enumerate(times) if str(t)[:10]==day]
                def vals(key):
                    arr=hourly.get(key) or []
                    return [arr[k] for k in ix if k<len(arr) and arr[k] is not None]
                temp=vals("temperature_2m");rain=vals("precipitation");snow=vals("snowfall")
                gust=vals("wind_gusts_10m");vis=vals("visibility");risk=[]
                if temp and min(temp)<=0 and ((rain and sum(rain)>0) or (snow and sum(snow)>0)):risk.append("Don ve buzlanma ihtimali")
                if snow and sum(snow)>=1:risk.append(f"Kar yağışı: {sum(snow):.1f} cm/gün")
                if rain and sum(rain)>=20:risk.append(f"Yoğun yağış: {sum(rain):.1f} mm/gün")
                elif rain and sum(rain)>=10:risk.append(f"Kuvvetli yağış: {sum(rain):.1f} mm/gün")
                if gust and max(gust)>=50:risk.append(f"Kuvvetli rüzgâr hamlesi: {max(gust):.0f} km/sa")
                if vis and min(vis)<1000:risk.append(f"Düşük görüş: {min(vis):.0f} m")
                if risk:
                    daily_risks.setdefault(day,[]).append({"point":f"Rota kesimi {idx}/{len(points)}",
                        "description":"; ".join(risk),"time":day})
        for day,risks in daily_risks.items():
            signature="|".join(sorted({x["description"] for x in risks}))
            digest=hashlib.sha256((rid+"|"+day).encode()).hexdigest()[:20]
            event_key=f"route:{digest}"
            if "route-post:"+event_key in state["published"] or "route-story:"+event_key in state["published"] or event_key in state["unknown"]:continue
            postdata={"date":day,"updated":data["updated"]}
            path=route_image({"id":rid,"origin":origin,"destination":destination,"mode":mode},risks,postdata)
            commit([str(path.relative_to(ROOT))],"MeteoScope güzergâh uyarı görseli")
            caption=(f"⚠️ GÜZERGÂH HAVA UYARISI\n{origin} → {destination}\nTarih: {day}\n\n"+
                "\n".join(f"• {x['point']}: {x['description']}" for x in risks[:4])+
                "\n\nMeteoScope-TR rota koridoru tahminidir.\n#MeteoScopeTR #YolDurumu #HavaDurumu")
            publish_route_post_and_story(path,event_key,state,caption)

def main():
    now=datetime.now(TZ);daily_due=(now.hour==8 and now.minute<20) or os.getenv("GITHUB_EVENT_NAME")=="workflow_dispatch"
    LOG.info("Worker başladı: %s",now.isoformat())
    data=fetch_national();alerts=scan_alerts(data);verified=verify_alerts(alerts)
    LOG.info("81/81 il hazır; olay=%d, çoklu model desteği=%d",len(alerts),len(verified))
    state=load_state()
    if daily_due:
        imgs=daily_images(data,verified);commit([str(p.relative_to(ROOT)) for p in imgs],"MeteoScope günlük Instagram gönderi görselleri")
        caption=(f"🇹🇷 TÜRKİYE HAVA DURUMU | {datetime.now(TZ).strftime('%d.%m.%Y')}\n\n"
                 "81 il merkezinin üç günlük meteorolojik görünümü: sıcaklık, yağış, kar, rüzgâr ve erken uyarı analizi.\n\n"
                 "Kaydırarak tüm sayfaları inceleyin. Veriler model tahminidir; resmî MGM uyarısı yerine geçmez.\n\n"
                 "#MeteoScopeTR #HavaDurumu #Meteoroloji #Türkiye")
        publish_carousel(imgs,f"daily:{data['date']}:carousel",state,caption)
    new=[]
    for a in verified:
        eid=hashlib.sha256((a["il"]+"|"+a["tip"]+"|"+str(a["zaman"])[:10]).encode()).hexdigest()[:20]
        key="alert:"+eid
        if key not in state["published"] and key not in state["unknown"]:new.append((key,a))
    if new:
        path=critical_image([x[1] for x in new[:4]],data);commit([str(path.relative_to(ROOT))],"MeteoScope kritik uyarı görseli")
        key="critical:"+hashlib.sha256("|".join(x[0] for x in new[:4]).encode()).hexdigest()[:20]
        if publish(path,key,state):
            for event,_ in new[:4]:state["published"][event]={"status":"included_in_story","at":datetime.now(TZ).isoformat()}
            STATE.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding="utf-8");commit(["instagram_state.json"],"Kritik olay tekilleştirme")
    else:LOG.info("Yeni doğrulanmış kritik olay yok.")
    monitor_routes(data,state)
    state["last_run"]=datetime.now(TZ).isoformat();STATE.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding="utf-8")
    commit(["instagram_state.json"],"Instagram otomasyon çalışma kaydı")
    LOG.info("Tamamlandı.")

if __name__=="__main__":
    try:main()
    except Exception:
        LOG.exception("Veri/yayın güvenlik kontrolü nedeniyle durduruldu.");sys.exit(1)
