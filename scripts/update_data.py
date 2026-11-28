"""Collect candidate public feeds. Publish only after verifying redistribution rights."""
import json, math, os, pathlib, datetime
import pandas as pd
import akshare as ak
ROOT=pathlib.Path(__file__).resolve().parents[1]
OUT=ROOT/"data"
OUT.mkdir(exist_ok=True)
TODAY=datetime.date.today()
CODES=["H30269","000922","000300","SPCNLOVHD5","SPX","NDX"]
def num(v):
    try:
        x=float(v)
        return x if math.isfinite(x) else None
    except (ValueError,TypeError):
        return None
def date(v):
    return pd.to_datetime(str(v)).strftime("%Y-%m-%d")
def getcol(df, candidates):
    for c in candidates:
        if c in df.columns:return c
    raise ValueError("Expected columns "+str(candidates)+"; got "+str(list(df.columns)))
def load(code):
    p=OUT/(code+".json")
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"rows":[],"source":"尚未接入"}
def save(code,d):
    p=OUT/(code+".json")
    tmp=p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d,ensure_ascii=False,allow_nan=False,separators=(",",":")),encoding="utf-8")
    tmp.replace(p)
def fred(series):
    df=pd.read_csv("https://fred.stlouisfed.org/graph/fredgraph.csv?id="+series)
    return {date(r.iloc[0]):num(r.iloc[1]) for _,r in df.iterrows()}
def china_bond():
    df=ak.bond_china_yield(start_date=(TODAY-datetime.timedelta(days=360)).strftime("%Y%m%d"),end_date=TODAY.strftime("%Y%m%d"))
    df=df[df[getcol(df,["曲线名称"])].eq("中债国债收益率曲线")]
    return {date(r[getcol(df,["日期"])]):num(r[getcol(df,["10年"])]) for _,r in df.iterrows()}
def csi(code, bonds):
    df=ak.stock_zh_index_value_csindex(symbol=code)
    cols={k:getcol(df,c) for k,c in {"date":["日期","交易日期"],"pe1":["市盈率1","市盈率1(倍)"],"pe2":["市盈率2","市盈率2(倍)"],"dp1":["股息率1","股息率1(%)"],"dp2":["股息率2","股息率2(%)"]}.items()}
    old=load(code)
    rows={r["date"]:r for r in old["rows"]}
    for _,r in df.iterrows():
        day=date(r[cols["date"]])
        new=dict(rows.get(day,{}),date=day)
        for k in ("pe1","pe2","dp1","dp2"):
            v=num(r[cols[k]])
            if v is not None:new[k]=v
        if bonds.get(day) is not None:new["bond"]=bonds[day]
        if new.get("bond") is not None:
            if (new.get("pe2") or 0)>0:new["erp_pe"]=100/new["pe2"]-new["bond"]
            if new.get("dp2") is not None:new["erp_dp"]=new["dp2"]-new["bond"]
        rows[day]=new
    if not rows:raise ValueError("Empty CSI response")
    return {"source":"中证指数估值 / 中债（经 AkShare）","rows":sorted(rows.values(),key=lambda r:r["date"])}
def us(code,bonds):
    prices=fred({"SPX":"SP500","NDX":"NASDAQ100"}[code])
    rows={r["date"]:r for r in load(code)["rows"]}
    for day,p in prices.items():
        if p is None:continue
        rows[day]=dict(rows.get(day,{}),date=day,close=p,bond=bonds.get(day))
    if not rows:raise ValueError("Empty price series")
    return {"source":"FRED 指数点位 / 美国国债；历史估值待接入","rows":sorted(rows.values(),key=lambda r:r["date"])}
def main():
    # Explicit opt-in: data providers may restrict public republication.
    if os.getenv("PUBLISH_LICENSED_DATA")!="yes":
        print("Public redistribution not enabled. Set PUBLISH_LICENSED_DATA=yes only after confirming rights.")
        for code in CODES:
            if not (OUT/(code+".json")).exists():save(code,load(code))
        return
    failures=[]
    try:cb=china_bond()
    except Exception as e:cb={};failures.append("China bonds: "+str(e))
    try:ub=fred("DGS10")
    except Exception as e:ub={};failures.append("US bonds: "+str(e))
    for code in CODES:
        try:
            if code in CODES[:3]:save(code,csi(code,cb))
            elif code in ("SPX","NDX"):save(code,us(code,ub))
            else:
                if not (OUT/(code+".json")).exists():save(code,load(code))
        except Exception as e:failures.append(code+": "+str(e))
    if failures:raise RuntimeError("; ".join(failures))
if __name__=="__main__":main()
