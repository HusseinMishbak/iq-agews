"""v3 مقابل v2 وERA5-Land، ومقابل سنوات الجفاف المنشورة، والأولي مقابل النهائي."""
import json,os,sys,statistics as st
sys.path.insert(0,os.getcwd())
from agews import chirps as C,indicators as I,cropmask
cfg=json.load(open('config/hazards.json')); b=cfg['base_period']; mm=cfg['hazards']['drought']['min_clim_mm']
G=json.load(open('config/governorates.json'))['governorates']; S3=C.monthly_series(); dry=set(cfg['hazards']['drought']['reference_droughts']['station_study']['driest_years'])
spi=lambda m:I.standardized_index(m,'p',3,b,mm)
R=[];wet=[];season={k:{} for k in('v2','v3','era5')}
for g in G:
    a=json.load(open(f"data/cache/archive_era5land_{g['id']}.json")); e=spi(I.monthly_precip(a))
    m2=I.monthly_precip(json.load(open(f"data/cache/chirps_{g['id']}.json"))); m3=S3[g['id']]
    s2,s3=spi(m2),spi(m3); x2,x3,x23=I.series_agreement(e,s2),I.series_agreement(e,s3),I.series_agreement(s2,s3)
    k=[x for x in m2 if m2[x]['complete'] and x in m3 and '1991'<=x[:4]<='2020']; wet.append(sum(m3[x]['p'] for x in k)/sum(m2[x]['p'] for x in k))
    R.append((g['id'],x2['r'],x3['r'],x2['drought_agreement'],x3['drought_agreement'],x23['r'],x23['drought_agreement'],round(wet[-1],2)))
    for n,m in(('v2',m2),('v3',m3),('era5',I.monthly_precip(a))):
        for y in range(2000,2023):
            ks=[f'{y-1}-{q:02d}' for q in(10,11,12)]+[f'{y}-{q:02d}' for q in range(1,6)]
            if all(q in m and m[q]['complete'] for q in ks): season[n].setdefault(g['id'],{})[y]=sum(m[q]['p'] for q in ks)
print('gov, r v2, r v3, dr v2, dr v3, v2~v3 r, v2~v3 dr, رطوبة v3/v2')
for r in R: print(*r)
print('متوسط',[round(st.mean(r[i] for r in R),2) for i in range(1,8)])
auc=lambda p,n:round(sum((a>c)+.5*(a==c) for a in p for c in n)/(len(p)*len(n)),2)
for n,d in season.items():
    idx={y:st.mean(1-sum(v<=d[g][y] for v in d[g].values())/len(d[g]) for g in d) for y in range(2000,2023)}
    top=sorted(idx,key=idx.get,reverse=True)[:7]; print(n,'AUC سنوات الجفاف',auc([idx[y] for y in dry],[v for y,v in idx.items() if y not in dry]),'أعلى 7',sorted(top),'إصابات',len(dry&set(top)))
