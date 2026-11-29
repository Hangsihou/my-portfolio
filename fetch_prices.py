import os,sys,json,re,base64,datetime as dt,urllib.request as ur,urllib.parse as up
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes
UA={"User-Agent":"Mozilla/5.0"}
NOW=dt.datetime.now(dt.timezone(dt.timedelta(hours=8)))
def get(u): return json.load(ur.urlopen(ur.Request(u,headers=UA),timeout=30))
def fl(x):
    try: return float(str(x).replace(",","").strip())
    except ValueError: return None
def key(pw,s): return PBKDF2HMAC(hashes.SHA256(),32,s,200000).derive(pw.encode())
def enc(o,pw):
    s,i=os.urandom(16),os.urandom(12)
    c=AESGCM(key(pw,s)).encrypt(i,json.dumps(o,ensure_ascii=False).encode(),None)
    return {k:base64.b64encode(v).decode() for k,v in zip("sic",(s,i,c))}
def dec(b,pw):
    b={k:base64.b64decode(v) for k,v in b.items()}
    return json.loads(AESGCM(key(pw,b["s"])).decrypt(b["i"],b["c"],None))
def iso(d):
    s=re.sub(r"\D","",str(d))
    if len(s)==7: return f"{int(s[:3])+1911}-{s[3:5]}-{s[5:]}"
    if len(s)==8: return f"{s[:4]}-{s[4:6]}-{s[6:]}"
    return NOW.date().isoformat()
def tw():  # 官方收盤資料：上市(TWSE)、上櫃(TPEx)
    q={}
    for url,ck,cc,dk in (("https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL","Code","ClosingPrice","Date"),
                         ("https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes","SecuritiesCompanyCode","Close","Date")):
        try:
            for r in get(url):
                c,g=fl(r.get(cc)),fl(r.get("Change"))
                if c and g is not None: q.setdefault(r[ck].strip(),(c,c-g,iso(r.get(dk))))
        except Exception as e: print("來源失敗",url,e)
    return q
def yahoo(sym):  # 回傳 (最新價, 前一日價, 資料日期)
    r=get("https://query1.finance.yahoo.com/v8/finance/chart/"+up.quote(sym)+"?range=10d&interval=1d")["chart"]["result"][0]
    p=[(t,c) for t,c in zip(r["timestamp"],r["indicators"]["quote"][0]["close"]) if c]
    return p[-1][1],p[-2][1],dt.datetime.fromtimestamp(p[-1][0],dt.timezone.utc).date().isoformat()
def fund_sym(isin):
    return get("https://query2.finance.yahoo.com/v1/finance/search?quotesCount=5&q="+isin)["quotes"][0]["symbol"]
def main():
    pw=os.environ["SITE_PASSWORD"]; hold=json.loads(os.environ["HOLDINGS_JSON"])
    prev={}
    try: prev=dec(json.load(open("docs/data.enc")),pw)
    except Exception: pass
    old={h["id"]:h for h in prev.get("holdings",[]) if not h.get("err")}
    q=tw(); out=[]; bad=0
    for h in hold:
        hid=h.get("code") or h["isin"]; r=dict(h,id=hid)
        try:
            if h["type"]=="stock":
                qty,rate=h["shares"],1
                if hid in q: px,pv,d=q[hid]
                else:
                    try: px,pv,d=yahoo(hid+".TW")
                    except Exception: px,pv,d=yahoo(hid+".TWO")
            else:
                qty,cur=h["units"],h.get("currency","TWD")
                rate=1 if cur=="TWD" else yahoo(cur+"TWD=X")[0]
                px,pv,d=yahoo(h.get("symbol") or fund_sym(hid))
            v=qty*px*rate
            r.update(px=px,pv=pv,d=d,val=v,day=qty*(px-pv)*rate,pl=v-h["cost"])
        except Exception as e:
            print("抓取失敗",hid,e); o=old.get(hid)
            if o: r.update({k:o[k] for k in ("px","pv","d","val")},day=0,pl=o["val"]-h["cost"],stale=True)
            else: bad+=1; r.update(px=0,pv=0,d="",val=0,day=0,pl=0,err=True)
        out.append(r)
    tot={"val":sum(x["val"] for x in out),"day":sum(x["day"] for x in out),"cost":sum(x["cost"] for x in out)}
    today=NOW.date().isoformat()
    hist=[x for x in prev.get("hist",[]) if x["d"]!=today]+[{"d":today,"v":round(tot["val"]),"c":round(tot["cost"])}]
    json.dump(enc({"updated":NOW.isoformat(),"total":tot,"holdings":out,"hist":hist},pw),open("docs/data.enc","w"))
    print("完成",tot,"失敗",bad); sys.exit(1 if bad else 0)
main()
