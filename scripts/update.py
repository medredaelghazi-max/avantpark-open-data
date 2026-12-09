import json, pathlib, urllib.request, concurrent.futures, zipfile, io, xml.etree.ElementTree as ET
from datetime import datetime, timezone
import holidays
D=pathlib.Path('data'); D.mkdir(exist_ok=True)
NOW=datetime.now(timezone.utc).isoformat(); BASE='https://verkehr.autobahn.de/o/autobahn/'
def get(url):
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Avantpark-OpenData/2.0'}),timeout=45) as r: return r.read()
def save(name,obj):
    p=D/(name+'.json'); tmp=p.with_suffix('.tmp'); tmp.write_text(json.dumps(obj,ensure_ascii=False,separators=(',',':')),encoding='utf8'); tmp.replace(p)
def traffic():
    roads=json.loads(get(BASE)).get('roads',[])
    if not roads: raise ValueError('Keine Autobahnliste')
    def one(pair):
        road,kind=pair
        try:
            items=json.loads(get(BASE+road+'/services/'+kind))[kind]
            return kind,[dict(x,road=road) for x in items],None
        except Exception: return kind,[],road
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(one,[(r,k) for r in roads for k in ('warning','roadworks','closure')]))
    for kind,name in [('warning','traffic'),('roadworks','roadworks'),('closure','closures')]:
        rows=[x for k,items,e in results if k==kind for x in items]; errors=[e for k,items,e in results if k==kind and e]
        if len(errors)==len(roads): raise RuntimeError('Quelle nicht erreichbar: '+kind)
        save(name,{'updated':NOW,'source':'Die Autobahn GmbH des Bundes','failed_roads':errors,'items':rows})
def weather():
    url='https://opendata.dwd.de/weather/local_forecasts/mos/MOSMIX_L/all_stations/kml/MOSMIX_L_LATEST.kmz'
    with zipfile.ZipFile(io.BytesIO(get(url))) as z:
        with z.open(next(n for n in z.namelist() if n.endswith('.kml'))) as f:
            times=[]; stations=[]
            for _,e in ET.iterparse(f,events=('end',)):
                tag=e.tag.split('}')[-1]
                if tag=='TimeStep': times.append(e.text)
                if tag=='Placemark':
                    coords=e.findtext('.//{*}coordinates'); name=e.findtext('{*}name')
                    if coords:
                        lon,lat,*_=map(float,coords.strip().split(','))
                        if 47<=lat<=56 and 5<=lon<=16:
                            fields={}
                            for v in e.findall('.//{*}Forecast'):
                                key=next((x for k,x in v.attrib.items() if k.endswith('elementName')),None)
                                if key in ('TTT','RR1c','FX1'):
                                    fields[key]=[None if x=='-' else float(x) for x in (v.findtext('{*}value') or '').split()]
                            stations.append({'id':name,'lat':lat,'lon':lon,'fields':fields})
                    if tag=='Placemark': e.clear()
    if not times or not stations: raise ValueError('DWD leer')
    save('weather',{'updated':NOW,'source':'DWD MOSMIX-L','times':times,'stations':stations})
def holiday_data():
    y=datetime.now().year; save('holidays',{'updated':NOW,'states':{s:{str(d):n for d,n in holidays.Germany(subdiv=s,years=[y-1,y,y+1]).items()} for s in ['BW','BY','BE','BB','HB','HH','HE','MV','NI','NW','RP','SL','SN','ST','SH','TH']}})
if __name__=='__main__':
    import sys
    tasks={'traffic':traffic,'weather':weather,'holidays':holiday_data}; errors={}
    for name in sys.argv[1:] or tasks:
        try: tasks[name]()
        except Exception as e: errors[name]=str(e); print(name,type(e).__name__,str(e))
    save('status',{'attempted':NOW,'errors':errors})
    if errors: sys.exit(1)
