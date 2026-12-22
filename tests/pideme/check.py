import json,re,sys,unicodedata
R=json.load(open(sys.argv[1]));v='-v' in sys.argv
nz=lambda s:''.join(c for c in unicodedata.normalize('NFD',s.lower()) if not unicodedata.combining(c))
CM={'cafe':'Café','ocio':'Ocio','tapas':'Bar/Cerv','asia':'Asiá','ita':'Italiana','mex':'Mexicana','carne':'Carnes','burger':'Hamburg','esp':'Española','roof':'Rooftop','cock':'Coctel','shisha':'Shisha','disco':'Discoteca'}
bad=0
def chk(x):
    e,r=x['e'],x['r'];F=[]
    if r.get('fallo'):return ['CUELGUE '+r['fallo']]
    if r['errs']:F.append('JS '+r['errs'][0][:90])
    w=r['w'];it=[i for i in r['it'] if not i['paseo']];evonly=r['evn'] and not it
    ismode='E' if r['evn'] else {'lista':'L','plan':'P'}.get(r['mode'],'?')
    m=e.get('m','')
    ok= (r['evn'] and 'E' in m) or ({'lista':'L','plan':'P'}.get(r['mode']) in m and not evonly) 
    if m and not ok:F.append(f'modo {ismode}/{r["mode"]} esperaba {m}')
    if 'w' in e and not evonly:
        good=False
        alts=e['w'].split(',')
        if '>' in e['w']:
            for a in alts:
                if a.split('>')==w or (a.count('>') and [q for q in w]==a.split('>')):good=True
                # subsecuencia
        else: good= set(w)<=set(alts) and len(w)>0 if 'P' not in m else set(alts)&set(w)!=set()
        if not good:F.append(f'tipos {w} esperaba {e["w"]}')
    if 'pl' in e:
        got=' '.join([r['pl']]+[a or '' for a in r['wpl']]+(r.get('zl') or [])+[r['city']])
        if not any(nz(a) in nz(got) for a in e['pl'].split('|')):F.append(f'zona "{got.strip()}" esperaba {e["pl"]}')
    for k,g in (('q','qty'),('eur','eur'),('g','g')):
        if k in e and r.get(g)!=int(e[k]):F.append(f'{g}={r.get(g)} esperaba {e[k]}')
    if 't' in e:
        h,mm=e['t'].split(':')
        if r.get('t') is None or r.get('t')%1440!=int(h)*60+int(mm):F.append(f'hora={r["t"] and divmod(r["t"],60)} esperaba {e["t"]}')
    for k in('meal','day','price'):
        if k in e and r.get(k)!=e[k] and not (k=='day' and f'({e[k]} ' in str(r.get(k))):F.append(f'{k}={r.get(k)} esperaba {e[k]}')
    if e.get('pricenot') and r['price']==e['pricenot']:F.append('precio al revés: '+r['price'])
    for k,g in(('kids','kids'),('dog','dog'),('in','ind'),('near','near')):
        if k in e and not r.get(g):F.append('no entiende '+k)
    if 'ex' in e and not any(e['ex'] in a for a in r.get('ex',[])):F.append(f'exclusión {r["ex"]}')
    if e.get('city') and nz(e['city']) not in nz(r['city']+r['pl']):F.append('ciudad '+r['city'])
    if r['evn'] and m=='E' and r['ev']==0:F.append('sin eventos')
    if not it and not r['ev']:F.append('SIN RESULTADOS')
    if 'must' in e and it and not evonly:
        n=[i for i in it if re.search(e['must'],i['hay'])]
        if len(n)<len(it)*.6:F.append(f'encajan {len(n)}/{len(it)}: '+', '.join(i['n']+' ['+(i.get('cd') or '')+']' for i in it if i not in n)[:230])
    if 'noitem' in e:
        n=[i['n'] for i in it if re.search(e['noitem'],i['hay'])]
        if n:F.append('sale lo excluido: '+', '.join(n))
    if 'eur' in e:
        n=[f"{i['n']} {i.get('p')}" for i in it if i.get('pr') and i.get('pr')>int(e['eur'])*1.15]
        if n:F.append('pasa de precio: '+', '.join(n))
    if 'pl' in e and r['pl'] and r['mode']=='lista':
        lim=max(1.6,(r.get('plr') or 1)*1.6);far=[f"{i['n']} {i.get('km'):.1f}km" for i in it if i.get('km') and i.get('km')>lim]
        if len(far)>len(it)*.4:F.append(f'lejos {len(far)}/{len(it)}: '+', '.join(far)[:140])
    if 'maxkm' in e:
        far=[i['n'] for i in it if i.get('km') and i.get('km')>float(e['maxkm'])]
        if far:F.append('lejos '+str(far))
    if 'q' in e and len(it)<int(e['q']):F.append(f'da {len(it)} de {e["q"]}')
    if r['mode']=='lista' and it and len(it)<3 and not evonly:F.append(f'solo {len(it)}')
    if any('Cerrado' in (i.get('e') or '') for i in it):F.append('cerrado: '+str([i['n'] for i in it if 'Cerrado' in (i.get('e') or '')]))
    if len({i['n'] for i in it})<len(it):F.append('repetidos')
    if r['mode']=='plan' and not evonly:
        s=[i for i in r['it'] if i.get('s') is not None]
        if any(b.get('s')<a.get('s') for a,b in zip(s,s[1:])):F.append('horas desordenadas')
        if len(r['it'])<len(w):F.append(f'plan con {len(r["it"])} de {len(w)} paradas')
    if r['ms']>9000:F.append(f'lento {r["ms"]}ms')
    return F
for x in R:
    F=chk(x)
    if F:
        bad+=1;print('✘',x['q'],'→',' | '.join(F))
        if v:print('     ',x['r'].get('w'),x['r'].get('mode'),x['r'].get('subs'),[(i['n'],i.get('cd'),i['src'],i.get('km') and round(i.get('km'),1)) for i in x['r'].get('it',[])][:8],'\n      N:',x['r'].get('notes','')[:400],x['r'].get('evt',[])[:3])
print(f'\n{len(R)-bad}/{len(R)} bien')
